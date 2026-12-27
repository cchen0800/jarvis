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
    let ultra = UltraGrid(frame: .zero)
    let doodle = DoodleLayer(frame: .zero)
    private let bridge = Bridge()
    /// The level the window keeps when nothing else needs the screen.
    private(set) var restLevel: NSWindow.Level = .normal

    /// Make room for a Mac app (Minecraft) or take the screen back.
    /// The window sits above the menu bar, so an app opened while it is
    /// there runs hidden underneath it (2026-11-08: the launcher opened and
    /// the TV still said "Opening on this Mac"). Aside, it drops to a
    /// normal window, still in front of every other app, so the app that
    /// is opened next rises over it and nothing else shows; back, it rises
    /// to where it was. Never orderBack: the Mini's other windows (Settings,
    /// Spotify) then showed around the launcher on the TV.
    func stepAside(_ aside: Bool) {
        level = aside ? .normal : restLevel
        orderFrontRegardless()
    }

    /// Where the window sits: the whole display, or a plain window on it.
    static func frame(on target: NSScreen) -> (NSRect, NSWindow.StyleMask) {
        guard let size = Config.windowSize else { return (target.frame, [.borderless]) }
        let v = target.visibleFrame
        let w = min(size.width, v.width), h = min(size.height, v.height)
        // A test window that floats sits in the bottom right corner, out of
        // the way of the work it floats over.
        let r = Config.windowFloats
            ? NSRect(x: v.maxX - w - 12, y: v.minY + 12, width: w, height: h)
            : NSRect(x: v.midX - size.width / 2, y: v.midY - size.height / 2, width: w, height: h)
        return (r, [.titled, .closable, .miniaturizable, .resizable])
    }

    init(screen target: NSScreen) {
        let cfg = WKWebViewConfiguration()
        cfg.suppressesIncrementalRendering = false
        // The stage page drives the native panel through this one channel.
        // The panel has a configuration of its own with no handler on it, so
        // a site Burse opens can never reach back and drive the appliance.
        cfg.userContentController.add(bridge, name: "burse")
        web = WKWebView(frame: .zero, configuration: cfg)
        web.setValue(false, forKey: "drawsBackground")   // no white flash on load
        HiddenRun.prepare(web)

        let (rect, style) = Self.frame(on: target)
        super.init(contentRect: rect, styleMask: style,
                   backing: .buffered, defer: false)

        isReleasedWhenClosed = false
        backgroundColor = .black
        let windowed = Config.windowSize != nil
        title = "Burse Stage"
        hasShadow = windowed
        isMovable = windowed
        if windowed {
            level = Config.windowFloats ? .floating : .normal
            if HiddenRun.on {
                level = HiddenRun.level
                ignoresMouseEvents = true
                collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
            }
        } else {
            // Above the menu bar and the Dock, which is the only way to be
            // rid of them here.
            //
            // The frame was already the whole display, menu bar strip and
            // all, but a .normal window is level 0 and the Dock and menu bar
            // are levels 20 and 24, so they simply drew on top: the TV showed
            // Jarvis with a Finder menu bar across the roof of it.
            //
            // A window level rather than NSApp.presentationOptions, because
            // presentation options only hold while this app is frontmost. An
            // appliance is not frontmost. Anything the Mini does in the
            // background would put the menu bar back, and the failure would
            // arrive hours later with nothing to connect it to.
            //
            // popUpMenu - 1 (100), not mainMenu + 1 (25). A pop-up that hangs
            // from a menu bar icon is level 25 too, and on a tie the newest
            // window wins: on 2026-12-21 a Malwarebytes card covered the
            // clock. Menus are 101 and stay above, because the list a web
            // page opens from a <select> in this app is one of them.
            // Not .screenSaver: it is level 1000 and would also sit over the
            // lock screen and the login window, which is a way to lock
            // yourself out of a machine in the next room.
            // Env knob because this is a suspect in any "the TV feels slow"
            // report: a window above the menu bar changes how the compositor
            // treats it, and a claim like that is worth being able to test in
            // one restart instead of a rebuild. BURSE_TOP_LEVEL=0 drops it
            // back under the menu bar, which brings the menu bar back too.
            let onTop = (ProcessInfo.processInfo.environment["BURSE_TOP_LEVEL"] ?? "1") != "0"
            level = onTop
                ? NSWindow.Level(rawValue: NSWindow.Level.popUpMenu.rawValue - 1)
                : .normal
            Log.say("stage window level: \(onTop ? "above the menu bar" : "normal")")
            // Furniture: on every Space, and never swept into a fullscreen
            // animation. A window on a laptop wants none of that.
            // .fullScreenAuxiliary: Minecraft goes full screen in a Space of
            // its own, and without it the window could not come back over
            // the game (2026-11-08: Home did nothing, the game stayed up).
            collectionBehavior = [.canJoinAllSpaces, .stationary, .fullScreenNone, .fullScreenAuxiliary]
        }
        restLevel = level

        // A plain container, so the panel is a sibling of the stage rather than
        // a subview of it. Adding views inside a WKWebView does not end well.
        let container = NSView(frame: NSRect(origin: .zero, size: rect.size))
        container.wantsLayer = true
        web.frame = container.bounds
        web.autoresizingMask = [.width, .height]
        container.addSubview(web)
        container.addSubview(panel, positioned: .above, relativeTo: web)
        // Ultra scroll covers the whole stage, over the panel it replaces.
        ultra.frame = container.bounds
        ultra.autoresizingMask = [.width, .height]
        container.addSubview(ultra, positioned: .above, relativeTo: panel)
        // Above the panel, so Burse can ring a link on a live page. It refuses
        // hit testing, so the page underneath still takes clicks.
        doodle.frame = container.bounds
        doodle.autoresizingMask = [.width, .height]
        container.addSubview(doodle, positioned: .above, relativeTo: ultra)
        contentView = container

        bridge.window = self
        setFrame(rect, display: true)
        // The finger: a dot where the next click is about to land.
        panel.onPoint = { [weak self] rect in
            self?.doodle.draw(.point, around: rect, hold: 1.0, label: nil)
        }
        // The remote's pointer. Drawn natively over everything, and passed
        // into the panel as a real mouse move, so hover works on the page.
        // The first position after a quiet second logs how far behind the
        // room's clock it arrived: that number is the lag Chris feels.
        feed.onPointer = { [weak self] x, y, n, at in
            guard let self else { return }
            let b = self.stageBounds
            self.doodle.pointer(to: NSPoint(x: x * b.width, y: (1 - y) * b.height))
            if self.panel.isShowing { self.panel.glide(fx: x, fy: y) }
            let now = Date().timeIntervalSince1970
            if at > 0, now - self.pointerLast > 1.0 {
                Log.say("pointer \(n): \(Int((now - at) * 1000)) ms behind the room")
            }
            self.pointerLast = now
        }
    }

    private var pointerLast: TimeInterval = 0

    /// Borderless windows refuse key status unless we say otherwise, and
    /// without key status the web view never gets keyboard or focus events.
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }

    func load(_ url: URL) {
        web.navigationDelegate = stageWatch
        web.load(URLRequest(url: url))
    }

    private let stageWatch = StageWatcher()
    /// The long poll, held natively. See StateFeed for why it is not
    /// in the page any more.
    lazy var feed = StateFeed(feeding: web)

    var stageBounds: NSRect { contentView?.bounds ?? .zero }

    /// What the two web views are drawing, composited the way the screen
    /// stacks them: the stage underneath, the browser panel over it at the
    /// frame it actually occupies.
    ///
    /// Composited here rather than photographed as one window because a
    /// WKWebView renders out of process, and the AppKit ways of capturing a
    /// view hierarchy (`cacheDisplay`, `bitmapImageRepForCachingDisplay`) come
    /// back with the web content blank. Two real snapshots drawn together are
    /// honest; one capture of the container would be a picture of nothing.
    @MainActor
    func snapshot(_ done: @escaping (NSImage?) -> Void) {
        web.takeSnapshot(with: nil) { [weak self] stage, _ in
            guard let self, let stage else { return done(nil) }
            self.panel.snapshot { panel in
                self.ultra.snapshot { feeds in
                    if panel == nil && feeds.isEmpty { return done(stage) }
                    let out = NSImage(size: stage.size)
                    out.lockFocus()
                    stage.draw(in: NSRect(origin: .zero, size: stage.size))
                    panel?.draw(in: self.panel.frame)
                    if !feeds.isEmpty {
                        NSColor.black.setFill()
                        NSRect(origin: .zero, size: stage.size).fill()
                        for (rect, image) in feeds { image.draw(in: rect) }
                    }
                    out.unlockFocus()
                    done(out)
                }
            }
        }
    }

    func reseat(to frame: NSRect) {
        // A window keeps whatever size the person gave it; only furniture is
        // re-seated onto the whole display.
        if Config.windowSize == nil { setFrame(frame, display: true) }
        panel.reseat(in: stageBounds)
    }
}

/// Reports what the stage web view actually did, rather than what it was
/// told, and never leaves it dead. The page used to be loaded exactly once at
/// launch: on a reboot the appliance can come up before the server, the one
/// load fails, and the TV is a black screen forever with the process healthy,
/// so KeepAlive never helps. Same story when WebKit kills the content process
/// weeks in: no handler meant a blank stage while `feed` kept reporting fresh.
final class StageWatcher: NSObject, WKNavigationDelegate {
    private var retry: TimeInterval = 2

    func webView(_ view: WKWebView, didFinish nav: WKNavigation!) {
        retry = 2
        Reporter.shared.set("stage", ["url": view.url?.absoluteString ?? "",
                                      "load": "ok"])
    }

    func webView(_ view: WKWebView, didFailProvisionalNavigation nav: WKNavigation!,
                 withError error: Error) {
        Reporter.shared.set("stage", ["url": view.url?.absoluteString ?? "",
                                      "load": "failed: \(error.localizedDescription)"])
        reload(view, why: error)
    }

    func webView(_ view: WKWebView, didFail nav: WKNavigation!, withError error: Error) {
        Reporter.shared.set("stage", ["url": view.url?.absoluteString ?? "",
                                      "load": "failed: \(error.localizedDescription)"])
        reload(view, why: error)
    }

    func webViewWebContentProcessDidTerminate(_ view: WKWebView) {
        Log.say("stage web process died; reloading")
        Reporter.shared.set("stage", ["load": "process died; reloading"])
        view.load(URLRequest(url: Config.stageURL))
    }

    private func reload(_ view: WKWebView, why error: Error) {
        // A cancelled navigation is the next load starting, not a failure.
        if (error as NSError).code == NSURLErrorCancelled { return }
        let wait = retry
        retry = min(retry * 2, 30)
        Log.say("stage load failed (\(error.localizedDescription)); "
                + "retrying in \(Int(wait))s")
        DispatchQueue.main.asyncAfter(deadline: .now() + wait) { [weak view] in
            view?.load(URLRequest(url: Config.stageURL))
        }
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
                let place = Self.place(from: body)
                let url = Self.safeURL(body["src"] as? String)
                Log.say("panel \(place.size.rawValue) \(place.anchor.rawValue) "
                        + (url?.absoluteString ?? "(no url)"))
                if window.panel.isShowing && url == nil {
                    window.panel.move(to: place, in: window.stageBounds)
                } else {
                    window.panel.show(url: url, place: place, in: window.stageBounds)
                }
            case "panelMove":
                Log.say("panel moving")
                window.panel.move(to: Self.place(from: body), in: window.stageBounds)
            case "panelHide":
                Log.say("panel hidden")
                window.panel.hide()

            case "ultra":
                guard let url = Self.safeURL(body["src"] as? String) else { break }
                if window.panel.isShowing { window.panel.hide() }
                window.ultra.show(url: url, count: (body["count"] as? Int) ?? 1,
                                  script: (body["script"] as? String) ?? "")
            case "ultraHide":
                if window.ultra.isShowing { Log.say("ultra: closed") }
                window.ultra.hide()
            case "ultraKey":
                window.ultra.press((body["way"] as? String) ?? "next",
                                   feed: body["feed"] as? Int)
            case "ultraDo":
                window.ultra.run((body["script"] as? String) ?? "",
                                 feed: body["feed"] as? Int, id: (body["id"] as? Int) ?? 0)

            case "doodle":
                let kind = Doodle(rawValue: (body["shape"] as? String) ?? "circle") ?? .circle
                let hold = (body["hold"] as? Double) ?? 6
                let label = body["label"] as? String
                let b = window.stageBounds
                if let text = body["text"] as? String, !text.isEmpty {
                    // Ask the page where the thing is, rather than making Burse
                    // guess at coordinates he cannot see.
                    let doodleView = window.doodle
                    window.panel.locate(text, in: b) { found in
                        MainActor.assumeIsolated {
                            guard let rect = found else {
                                return Log.say("doodle: could not find \"\(text)\"")
                            }
                            Log.say("doodle \(kind.rawValue) on \"\(text)\"")
                            doodleView.draw(kind, around: rect, hold: hold, label: label)
                        }
                    }
                } else {
                    let r = Self.rect(from: body, in: b)
                    Log.say("doodle \(kind.rawValue) at \(Int(r.origin.x)),\(Int(r.origin.y))")
                    window.doodle.draw(kind, around: r, hold: hold, label: label)
                }
            case "doodleClear":
                window.doodle.clear()

            case "panelScroll":
                let how = (body["to"] as? String) ?? "down"
                let amount = (body["amount"] as? Double) ?? 0.8
                // The remote's wheel asks for a glide: real wheel events, a
                // little each frame. Anything else is the jump it always was.
                if body["glide"] as? Bool == true, how == "up" || how == "down" {
                    window.panel.wheel(by: how == "up" ? -amount : amount,
                                       speed: (body["speed"] as? Double) ?? 4,
                                       hold: (body["hold"] as? Double) ?? 1.5)
                } else {
                    window.panel.scroll(to: how, amount: amount)
                }

            case "panelRead":
                window.panel.report(by: "asked")

            case "panelType":
                guard let ref = body["ref"] as? String else { break }
                window.panel.type(ref: ref,
                                  expect: (body["expect"] as? String) ?? "",
                                  expectURL: (body["expectURL"] as? String) ?? "",
                                  text: (body["text"] as? String) ?? "",
                                  enter: (body["enter"] as? Bool) ?? false,
                                  id: (body["id"] as? Int) ?? 0)

            case "panelClick":
                guard let ref = body["ref"] as? String else { break }
                window.panel.click(ref: ref,
                                   expect: (body["expect"] as? String) ?? "",
                                   expectURL: (body["expectURL"] as? String) ?? "",
                                   orderSelector: (body["orderSelector"] as? String) ?? "",
                                   expectOrder: (body["expectOrder"] as? [String]) ?? [],
                                   id: (body["id"] as? Int) ?? 0)

            case "trouble":
                // The page failing where nobody can see it is the failure
                // this whole line exists to end.
                Log.say("stage trouble in \((body["where"] as? String) ?? "?"): "
                        + ((body["why"] as? String) ?? ""))
                Reporter.shared.set("trouble", body["why"] as? String ?? "")

            case "panelMedia":
                window.panel.media((body["verb"] as? String) ?? "toggle",
                                   seconds: (body["seconds"] as? Double) ?? 30,
                                   id: (body["id"] as? Int) ?? 0,
                                   script: (body["script"] as? String) ?? "",
                                   readBack: (body["readBack"] as? String) ?? "")

            case "panelNav":
                window.panel.nav((body["how"] as? String) ?? "back",
                                 id: (body["id"] as? Int) ?? 0)

            // The hands (BrowserPanel+Acts.swift). Every one answers on
            // /stage/act-result with the id it was given.
            case "panelKey":
                window.panel.key((body["keys"] as? String) ?? "",
                                 text: (body["text"] as? String) ?? "",
                                 human: (body["human"] as? Bool) ?? false,
                                 id: (body["id"] as? Int) ?? 0)
            case "panelPeek":
                window.panel.peek(fx: (body["x"] as? Double) ?? 0.5,
                                  fy: (body["y"] as? Double) ?? 0.5,
                                  id: (body["id"] as? Int) ?? 0)
            case "panelClickAt":
                window.panel.clickAt(fx: (body["x"] as? Double) ?? 0.5,
                                     fy: (body["y"] as? Double) ?? 0.5,
                                     expect: (body["expect"] as? String) ?? "",
                                     expectURL: (body["expectURL"] as? String) ?? "",
                                     direct: (body["direct"] as? Bool) ?? false,
                                     id: (body["id"] as? Int) ?? 0)
            case "panelHover":
                window.panel.hover(fx: (body["x"] as? Double) ?? 0.5,
                                   fy: (body["y"] as? Double) ?? 0.5,
                                   id: (body["id"] as? Int) ?? 0)
            case "panelShot":
                window.panel.shot(width: (body["width"] as? Double) ?? 1280,
                                  id: (body["id"] as? Int) ?? 0)
            case "panelWait":
                window.panel.waitFor(text: (body["text"] as? String) ?? "",
                                     url: (body["url"] as? String) ?? "",
                                     seconds: (body["seconds"] as? Double) ?? 8,
                                     id: (body["id"] as? Int) ?? 0)
            case "panelFind":
                window.panel.find((body["text"] as? String) ?? "",
                                  id: (body["id"] as? Int) ?? 0)
            case "panelScrollTo":
                window.panel.scrollTo(ref: (body["ref"] as? String) ?? "",
                                      text: (body["text"] as? String) ?? "",
                                      id: (body["id"] as? Int) ?? 0)
            case "panelScrollRun":
                window.panel.scrollRun(rate: (body["rate"] as? Double) ?? 120,
                                       id: (body["id"] as? Int) ?? 0)
            case "panelScrollStop":
                window.panel.scrollStop(why: "asked", id: (body["id"] as? Int) ?? 0)
            case "panelZoom":
                window.panel.zoom((body["level"] as? Double) ?? 1.0,
                                  id: (body["id"] as? Int) ?? 0)
            case "panelNote":
                window.panel.note((body["text"] as? String) ?? "")
            case "panelDom":
                window.panel.dom(selector: (body["selector"] as? String) ?? "",
                                 id: (body["id"] as? Int) ?? 0)
            case "panelSelect":
                window.panel.select(ref: (body["ref"] as? String) ?? "",
                                    expect: (body["expect"] as? String) ?? "",
                                    expectURL: (body["expectURL"] as? String) ?? "",
                                    option: (body["option"] as? String) ?? "",
                                    id: (body["id"] as? Int) ?? 0)
            case "panelSilence":
                window.panel.silence((body["on"] as? Bool) ?? true,
                                     id: (body["id"] as? Int) ?? 0)
            case "panelHints":
                window.panel.hints(js: (body["js"] as? String) ?? "",
                                   on: (body["on"] as? Bool) ?? true,
                                   id: (body["id"] as? Int) ?? 0)

            case "hello":
                // The page was served by homectl with the token already in it,
                // so this is where the app learns how to talk back rather than
                // carrying a second copy in its plist.
                guard let base = body["base"] as? String else { break }
                Home.credit(base: base, token: (body["token"] as? String) ?? "")
                // The page has told us where the room is, so the app can hold
                // the long poll itself from here on. Idempotent: a reload of
                // the stage page says hello again and the feed carries on.
                window.feed.start()
                // Now, not at the first read. Fetching it inside the read that
                // needs it meant the first read after every panel opened
                // returned nothing, and nothing asked again until a scroll.
                BrowserPanel.loadSnapshotScript()

            default:
                Log.say("ignored action \(action)")
            }
        }
    }

    /// Read a place out of a message: a named size and corner, or explicit
    /// fractions when Burse wants somewhere the grid does not name.
    static func place(from body: [String: Any]) -> PanelPlace {
        var p = PanelPlace()
        p.size = PanelSize(rawValue: (body["size"] as? String) ?? "") ?? .card
        p.anchor = PanelAnchor(rawValue: (body["at"] as? String) ?? "") ?? .bottomRight
        if let x = body["x"] as? Double, let y = body["y"] as? Double,
           let w = body["w"] as? Double, let h = body["h"] as? Double {
            p.free = CGRect(x: x, y: y, width: w, height: h)
        }
        return p
    }

    /// Fractions with a top-left origin, into window coordinates. Defaults to
    /// the middle of the screen, so a malformed mark is visible rather than
    /// drawn off the edge where nobody learns it was wrong.
    static func rect(from body: [String: Any], in b: NSRect) -> NSRect {
        let x = (body["x"] as? Double) ?? 0.35
        let y = (body["y"] as? Double) ?? 0.4
        let w = (body["w"] as? Double) ?? 0.3
        let h = (body["h"] as? Double) ?? 0.2
        return NSRect(x: x * b.width, y: b.height - (y * b.height) - (h * b.height),
                      width: w * b.width, height: h * b.height)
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
