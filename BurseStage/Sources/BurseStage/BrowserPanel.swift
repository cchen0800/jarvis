import AppKit
import WebKit

/// Where the browser sits on the stage. Burse picks an intent, never pixels,
/// for the same reason he sends cards and not CSS: the room owns its layout.
enum PanelSize: String, CaseIterable {
    case card, half, full

    func rect(in b: NSRect) -> NSRect {
        switch self {
        case .full:
            return b
        case .half:
            let w = b.width * 0.62, h = b.height * 0.72
            return NSRect(x: (b.width - w) / 2, y: (b.height - h) / 2, width: w, height: h)
        case .card:
            // Bottom right, so it never covers the headline the stage is
            // already showing. AppKit's origin is bottom left, so y is the
            // margin rather than height minus the margin.
            let m = b.width * 0.04
            let w = b.width * 0.36, h = b.height * 0.42
            return NSRect(x: b.width - w - m, y: m, width: w, height: h)
        }
    }
}

/// The browser panel: a second web view that Burse can open on any site and
/// grow from a card to the whole screen.
///
/// This is the reason the stage is a native app rather than a web page. An
/// iframe asks the site for permission and most sites say no, and a separate
/// Chrome window cannot be animated. A `WKWebView` is an ordinary `NSView`, so
/// it navigates at top level *and* its frame can be animated like any other.
final class BrowserPanel: NSView {
    private let web: WKWebView
    private(set) var size: PanelSize = .card
    private(set) var isShowing = false

    override init(frame: NSRect) {
        // A configuration of its own, with NO script message handler. The
        // stage's bridge must never be reachable from a page on the internet,
        // and a shared configuration is exactly how that would happen.
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .default()   // stays logged in between sites
        web = WKWebView(frame: .zero, configuration: cfg)
        super.init(frame: frame)

        wantsLayer = true
        layer?.backgroundColor = NSColor.black.cgColor
        layer?.cornerRadius = 8
        layer?.masksToBounds = true
        web.autoresizingMask = [.width, .height]
        web.frame = bounds
        web.navigationDelegate = self
        addSubview(web)

        isHidden = true
        alphaValue = 0
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    /// Open a URL at a size. Called again with a new size, it animates
    /// between the two rather than jumping.
    func show(url: URL?, size want: PanelSize, in container: NSRect) {
        let firstTime = !isShowing
        size = want
        if let url, web.url?.absoluteString != url.absoluteString {
            web.load(URLRequest(url: url))
        }
        let target = want.rect(in: container)

        if firstTime {
            // Arrive from slightly small, never from scale zero: something
            // that grows out of nothing reads as a glitch rather than an
            // entrance. 6% is enough to feel like movement.
            frame = target.insetBy(dx: target.width * 0.06, dy: target.height * 0.06)
            isHidden = false
            alphaValue = 0
        }
        isShowing = true
        animate(to: target, alpha: 1)
    }

    func resize(to want: PanelSize, in container: NSRect) {
        guard isShowing else { return }
        size = want
        animate(to: want.rect(in: container), alpha: 1)
    }

    func hide() {
        guard isShowing else { return }
        isShowing = false
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.28
            ctx.timingFunction = CAMediaTimingFunction(controlPoints: 0.23, 1, 0.32, 1)
            animator().alphaValue = 0
        } completionHandler: { [weak self] in
            // The completion handler runs on the main thread, but the compiler
            // cannot prove it, so say so rather than reaching across actors.
            MainActor.assumeIsolated {
                guard let self, !self.isShowing else { return }
                self.isHidden = true
                // Stop whatever was playing. A hidden panel still runs its
                // page, and a live video behind a hidden view is a real audio
                // and battery problem.
                self.web.load(URLRequest(url: URL(string: "about:blank")!))
            }
        }
    }

    /// Re-seat after the display changes shape, without animating.
    func reseat(in container: NSRect) {
        guard isShowing else { return }
        frame = size.rect(in: container)
    }

    /// Where the panel actually landed. Logged because a panel that opens off
    /// screen and a panel that never opened look identical from a terminal.
    private func report(_ what: String, _ target: NSRect) {
        Log.say("\(what) frame \(Int(target.origin.x)),\(Int(target.origin.y)) "
                   + "\(Int(target.width))x\(Int(target.height))")
    }

    private func animate(to target: NSRect, alpha: CGFloat) {
        report("panel", target)
        NSAnimationContext.runAnimationGroup { ctx in
            // Ease out, so the panel leaves fast and settles gently. Ease-in
            // on an entrance reads as hesitation.
            ctx.duration = 0.42
            ctx.timingFunction = CAMediaTimingFunction(controlPoints: 0.23, 1, 0.32, 1)
            animator().frame = target
            animator().alphaValue = alpha
        }
    }
}


/// Load outcomes, in the log. A site that refuses, times out, or returns
/// nothing is the single most likely failure here, and it is invisible from a
/// terminal without this.
extension BrowserPanel: WKNavigationDelegate {
    func webView(_ view: WKWebView, didFinish nav: WKNavigation!) {
        guard let host = view.url?.host else { return }   // about:blank on hide
        Log.say("panel loaded \(host)")
    }

    func webView(_ view: WKWebView, didFail nav: WKNavigation!, withError error: Error) {
        Log.say("panel failed: \(error.localizedDescription)")
    }

    func webView(_ view: WKWebView, didFailProvisionalNavigation nav: WKNavigation!,
                 withError error: Error) {
        Log.say("panel could not start: \(error.localizedDescription)")
    }
}
