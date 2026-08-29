import AppKit
import WebKit

/// The appliance window: one borderless window covering the TV, holding the
/// stage web view and the browser panel that draws over it.
///
/// Deliberately not a real fullscreen window. `toggleFullScreen` gives a Space
/// of its own, which macOS then animates in and out whenever anything else is
/// activated, and a room appliance must never slide away. A borderless window
/// pinned to the screen frame just sits there.
final class StageWindow: NSWindow {
    let web: WKWebView
    let panel = BrowserPanel(frame: .zero)
    private let bridge = Bridge()

    init(screen target: NSScreen) {
        let cfg = WKWebViewConfiguration()
        cfg.suppressesIncrementalRendering = false
        // The stage page drives the native panel through this one channel.
        // The panel has a configuration of its own with no handler on it, so
        // a site Burse opens can never reach back and drive the appliance.
        cfg.userContentController.add(bridge, name: "burse")
        web = WKWebView(frame: .zero, configuration: cfg)
        web.setValue(false, forKey: "drawsBackground")   // no white flash on load

        super.init(contentRect: target.frame,
                   styleMask: [.borderless],
                   backing: .buffered,
                   defer: false)

        isReleasedWhenClosed = false
        level = .normal
        backgroundColor = .black
        hasShadow = false
        isMovable = false
        // Show on every Space and never get swept into a fullscreen animation.
        collectionBehavior = [.canJoinAllSpaces, .stationary, .fullScreenNone]

        // A plain container, so the panel is a sibling of the stage rather than
        // a subview of it. Adding views inside a WKWebView does not end well.
        let container = NSView(frame: NSRect(origin: .zero, size: target.frame.size))
        container.wantsLayer = true
        web.frame = container.bounds
        web.autoresizingMask = [.width, .height]
        container.addSubview(web)
        container.addSubview(panel, positioned: .above, relativeTo: web)
        contentView = container

        bridge.window = self
        setFrame(target.frame, display: true)
    }

    /// Borderless windows refuse key status unless we say otherwise, and
    /// without key status the web view never gets keyboard or focus events.
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }

    func load(_ url: URL) { web.load(URLRequest(url: url)) }

    var stageBounds: NSRect { contentView?.bounds ?? .zero }

    func reseat(to frame: NSRect) {
        setFrame(frame, display: true)
        panel.reseat(in: stageBounds)
    }
}

/// The one way the page talks to the app.
///
/// `WKUserContentController` retains its handler, and the handler holds the
/// window, so this is a weak reference on purpose. Everything it accepts is
/// validated here: the page is trusted, but the state that reaches it comes
/// from Burse and from the internet, so "https or http, nothing else" is
/// enforced on this side of the bridge rather than upstream.
final class Bridge: NSObject, WKScriptMessageHandler {
    weak var window: StageWindow?

    func userContentController(_ controller: WKUserContentController,
                               didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any],
              let action = body["action"] as? String else { return }

        MainActor.assumeIsolated {
            guard let window else { return }
            switch action {
            case "panel":
                let size = PanelSize(rawValue: (body["size"] as? String) ?? "card") ?? .card
                let url = Self.safeURL(body["src"] as? String)
                Log.say("panel \(size.rawValue) \(url?.absoluteString ?? "(no url)")")
                window.panel.show(url: url, size: size, in: window.stageBounds)
            case "panelHide":
                Log.say("panel hidden")
                window.panel.hide()
            default:
                Log.say("ignored action \(action)")
            }
        }
    }

    /// http and https only. A `file:` or `javascript:` URL arriving here would
    /// be a page reading local disk or running script in the panel's context.
    static func safeURL(_ raw: String?) -> URL? {
        guard let raw, let url = URL(string: raw.trimmingCharacters(in: .whitespacesAndNewlines)),
              let scheme = url.scheme?.lowercased(),
              scheme == "https" || scheme == "http" else { return nil }
        return url
    }
}

extension NSScreen {
    /// The display the appliance should own.
    ///
    /// Name first (stable across reboots, readable in a plist), then index,
    /// then whatever is main. Logged at startup so a wrong TV is obvious.
    static func burseTarget() -> NSScreen {
        let all = NSScreen.screens
        if let want = Config.screenName {
            if let hit = all.first(where: { $0.localizedName.localizedCaseInsensitiveContains(want) }) {
                return hit
            }
            FileHandle.standardError.write(
                "BurseStage: no screen matching \"\(want)\"; have \(all.map(\.localizedName))\n".data(using: .utf8)!)
        }
        if let i = Config.screenIndex, all.indices.contains(i) { return all[i] }
        return NSScreen.main ?? all[0]
    }
}
