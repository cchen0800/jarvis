import AppKit
import WebKit

/// How big the browser is. Burse picks a size and a corner, never pixels, so
/// the same words land correctly on a 1080p TV and on a laptop simulator.
enum PanelSize: String, CaseIterable {
    case tiny, card, half, wide, full

    /// Width and height as a fraction of the screen.
    var fraction: CGSize {
        switch self {
        case .tiny: return CGSize(width: 0.24, height: 0.28)
        case .card: return CGSize(width: 0.36, height: 0.42)
        case .half: return CGSize(width: 0.62, height: 0.72)
        case .wide: return CGSize(width: 0.86, height: 0.62)
        case .full: return CGSize(width: 1.00, height: 1.00)
        }
    }
}

/// Where on the screen it sits. A three by three grid, because "top right" is
/// a thing a person says and "1152,76" is not.
enum PanelAnchor: String, CaseIterable {
    case topLeft = "top-left", top, topRight = "top-right"
    case left, center, right
    case bottomLeft = "bottom-left", bottom, bottomRight = "bottom-right"

    /// 0 is left/top, 1 is right/bottom. Stated top-left down, the way the
    /// name reads, and flipped for AppKit at the end.
    var unit: CGPoint {
        switch self {
        case .topLeft:     return CGPoint(x: 0, y: 0)
        case .top:         return CGPoint(x: 0.5, y: 0)
        case .topRight:    return CGPoint(x: 1, y: 0)
        case .left:        return CGPoint(x: 0, y: 0.5)
        case .center:      return CGPoint(x: 0.5, y: 0.5)
        case .right:       return CGPoint(x: 1, y: 0.5)
        case .bottomLeft:  return CGPoint(x: 0, y: 1)
        case .bottom:      return CGPoint(x: 0.5, y: 1)
        case .bottomRight: return CGPoint(x: 1, y: 1)
        }
    }
}

extension NSRect {
    /// The stage, minus the corner the orb sits in.
    ///
    /// Chris, 2026-09-04: "always keep the orb on screen, even when there is a
    /// browser on the screen." The orb docks to the bottom-left of the stage
    /// page (`.circle-wrap.docked` in ui/src/os.css) and a full-size panel is
    /// a native view over the whole window, so at `.full` alone the orb would
    /// be covered by the very thing it is meant to sit beside.
    ///
    /// So a full page stops short of that one corner. Top and right still run
    /// to the edge, because the point is to give up as little of the page as
    /// the orb actually needs, and the numbers here are the CSS ones: 32 and
    /// 26 points of margin, a disc of 8vmin with a 54 point floor, and a gap.
    /// If either side changes, change both; there is no way for the panel to
    /// ask the page how big its orb is.
    func insetForOrb() -> NSRect {
        let side = max(54, 0.08 * min(width, height))
        let left = 32 + side + 18
        let bottom = 26 + side + 18
        guard width - left > width * 0.5, height - bottom > height * 0.5 else {
            return self          // too small to share; the page wins
        }
        return NSRect(x: origin.x + left, y: origin.y + bottom,
                      width: width - left, height: height - bottom)
    }
}

/// A resolved place for the panel: a size and an anchor, or explicit fractions
/// when Burse wants somewhere the grid does not name.
struct PanelPlace {
    var size: PanelSize = .card
    var anchor: PanelAnchor = .bottomRight
    /// x, y, w, h as fractions of the screen with a top-left origin. Wins over
    /// size and anchor when present.
    var free: CGRect?

    func rect(in b: NSRect) -> NSRect {
        if let f = free {
            let w = max(0.05, min(1, f.width)) * b.width
            let h = max(0.05, min(1, f.height)) * b.height
            let x = max(0, min(1 - f.width, f.origin.x)) * b.width
            let yTop = max(0, min(1 - f.height, f.origin.y)) * b.height
            // AppKit counts up from the bottom; the fractions count down from
            // the top, because that is how a model reads a screen.
            return NSRect(x: x, y: b.height - yTop - h, width: w, height: h)
        }
        if size == .full { return b }
        let f = size.fraction
        let w = f.width * b.width, h = f.height * b.height
        let m = b.width * 0.035               // breathing room at the edges
        let u = anchor.unit
        let x = m + (b.width - w - m * 2) * u.x
        let yTop = m + (b.height - h - m * 2) * u.y
        return NSRect(x: x, y: b.height - yTop - h, width: w, height: h)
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
    /// Internal, not private: the acts in BrowserPanel+Acts.swift drive it.
    private(set) var web: WKWebView
    private let clip = NSView()
    private let glass = NSVisualEffectView()
    private let page = NSView()
    let chrome = PanelChrome(frame: .zero)
    /// Teams calls: who gets the camera, and the recorder let go (Calls.swift).
    let calls: Calls
    private(set) var place = PanelPlace()
    private(set) var isShowing = false
    /// When the closed app was parked behind Home: its page kept, its sound
    /// held back, so the same app comes back as it was (2026-10-25). Nil
    /// once the page is blank. A blank set for an older park does nothing.
    private var parkedAt: Date?
    /// How long a closed app's page is kept before it is blanked.
    private static let parkFor: TimeInterval = 15 * 60
    /// The apps kept behind Home besides the one `web` holds, newest first,
    /// each paused and out of the window, with the history before its first
    /// page. Chris, 2026-12-18: keep the last three apps, so going back to
    /// any of them has no page load.
    private var shelf: [(web: WKWebView, at: Date, before: [WKBackForwardListItem])] = []
    private static let shelfMax = 2
    private static let shelfFor: TimeInterval = 30 * 60
    /// An app that is opening, held out of sight until its own page has
    /// drawn. Before (to 2026-10-27), the panel came up at once and showed
    /// the page it still held, the app parked behind Home, for a second
    /// until the new site arrived. Chris: "it'll load the previous app for a
    /// second and switch to a new one". Home stays on screen instead, and
    /// the new app fades in over it.
    private var reveal: (target: NSRect, id: Int)?
    private var reveals = 0
    /// The longest an opening app is held back: a site that is slow to
    /// start still arrives, over its own black page.
    private static let revealAtMost: TimeInterval = 1.8
    /// A page has started to arrive (didCommit) a moment before it has
    /// drawn anything. This is that moment.
    private static let revealAfterStart: TimeInterval = 0.25
    /// Blanks a parked page when the Mac runs short of memory: the TV page
    /// already uses about a gigabyte.
    private var memoryWatch: DispatchSourceMemoryPressure?
    /// Where the next click is going, in window coordinates, so the stage can
    /// put a dot there a beat before it lands. Set by the window, which owns
    /// the drawing layer; nil on a stage with none.
    var onPoint: ((NSRect) -> Void)?

    /// The remote's wheel (BrowserPanel+Wheel.swift): how far the page still
    /// has to scroll, in points, and the timer that moves it a little each
    /// frame. Internal, not private: the extension drives them.
    var wheelLeft: CGFloat = 0
    var wheelCap: CGFloat = 0
    var wheelTimer: Timer?
    var wheelRead: DispatchWorkItem?
    var wheelSum: CGFloat = 0
    var wheelBegan = Date()
    /// Where the remote's pointer last was, as fractions of the screen. The
    /// wheel scrolls what is under it, the way a mouse wheel does.
    var pointerAt: (x: Double, y: Double)?
    /// The address a `show` asked for, until that page starts to arrive, and
    /// when it was asked. A load that never starts is asked for once more.
    var wanted: (url: URL, at: Date, again: Bool)?
    /// The pages this web view had been on before the panel last came up.
    /// Back never goes to one of them: they belong to whatever was open
    /// before, which may be another app.
    private var before: [WKBackForwardListItem] = []
    /// `before` as it was when `show` began, for the app that goes on the shelf.
    private var parkedBefore: [WKBackForwardListItem] = []

    /// The DOM walker, fetched from homectl rather than written here.
    ///
    /// `browse.py` runs this exact script in the Chrome on the Mini. The whole
    /// value of a handle like ref_7 is that it means the same element whoever
    /// asked, so there is one script and it lives in one place. Nil until the
    /// room has been reached, which is fine: reading is best effort anyway.
    nonisolated(unsafe) static var snapshotJS: String?
    /// When that copy arrived. It used to be fetched once and kept for the
    /// life of the process, and this app runs from login to shutdown, so a
    /// change to the walker never reached the screen. Two evenings were spent
    /// reading output from a script that had been replaced on disk hours
    /// earlier: the ranking looked broken because the ranking WAS the old one.
    /// `status.json` gives it away, if you think to compare the two: the
    /// character count there is the copy actually running.
    nonisolated(unsafe) private static var snapshotAt: Date?
    private static let snapshotKeep: TimeInterval = 120

    static func loadSnapshotScript(force: Bool = false) {
        let fresh = snapshotJS != nil && !force
            && Date().timeIntervalSince(snapshotAt ?? .distantPast) < snapshotKeep
        guard !fresh, Home.ready else {
            if snapshotJS == nil { Reporter.shared.set("snapshot", "no homectl yet") }
            return
        }
        Reporter.shared.set("snapshot", "asking")
        Home.get("/stage/panel-js") { row in
            guard let js = row?["js"] as? String, !js.isEmpty else {
                Reporter.shared.set("snapshot", "no js in the answer")
                return Log.say("snapshot script: no js in the answer")
            }
            let changed = snapshotJS != nil && snapshotJS != js
            snapshotJS = js
            snapshotAt = Date()
            Reporter.shared.set("snapshot", "loaded \(js.count) chars")
            if changed { Log.say("snapshot script changed (\(js.count) chars)") }
        }
    }

    /// WKWebView's default macOS agent omits the Safari product tokens, which
    /// makes Amazon serve its unsupported-browser page. Append the version of
    /// Safari actually installed on this Mac instead of freezing a browser
    /// version in source. `Safari/605.1.15` is Apple's stable compatibility
    /// token; the meaningful release number is the dynamic `Version/` value.
    static func safariAgentSuffix() -> String {
        let app = NSWorkspace.shared.urlForApplication(
            withBundleIdentifier: "com.apple.Safari")
        let version = app.flatMap { Bundle(url: $0) }?
            .object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String
        return "Version/\(version ?? "18.0") Safari/605.1.15"
    }

    override init(frame: NSRect) {
        // A configuration of its own, with NO script message handler. The
        // stage's bridge must never be reachable from a page on the internet,
        // and a shared configuration is exactly how that would happen.
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .default()   // stays logged in between sites
        cfg.applicationNameForUserAgent = Self.safariAgentSuffix()
        cfg.userContentController.addUserScript(PageFullscreen.script())
        if Config.quietPages {
            // A test on a laptop: a video is muted before it starts, and one
            // that a page unmutes is muted again.
            let quiet = """
            (() => {
              setInterval(() => { document.querySelectorAll('video,audio').forEach(m => { if (!m.muted) m.muted = true; }); }, 200);
            })();
            """
            cfg.userContentController.addUserScript(
                WKUserScript(source: quiet, injectionTime: .atDocumentStart, forMainFrameOnly: false))
        }
        // Tab stops on links and buttons, not only on text boxes. The remote
        // wakes an app's own highlight with one Tab (homectl/tvos.py
        // _wake_highlight). Without this, what Tab selects follows the Mac's
        // "Keyboard navigation" setting: on on the Mini, off on a laptop,
        // where the same Tab selected nothing (tools/remote_real.py,
        // 2026-10-03).
        cfg.preferences.tabFocusesLinks = true
        web = WKWebView(frame: .zero, configuration: cfg)
        HiddenRun.prepare(web)
        calls = Calls(web: web)
        // Safari's own words, not WebKit's bare ones. A WKWebView introduces
        // itself without "Version/x Safari/x", and Amazon answers that with
        // an "unsupported browser" page before anything else can happen. The
        // engine IS Safari's, so this is the truthful label, not a disguise.
        // A television is read from across a room. A laptop is not.
        web.pageZoom = Config.windowSize == nil ? 1.25 : Config.windowZoom
        super.init(frame: frame)

        // Two layers of view on purpose. A shadow is drawn outside the bounds
        // and clipped corners are drawn by clipping to them, so one view
        // cannot do both: masksToBounds eats the shadow. The outer view casts,
        // the inner one clips.
        wantsLayer = true
        layer?.masksToBounds = false
        layer?.shadowColor = NSColor.black.cgColor
        layer?.shadowOpacity = 0.44
        layer?.shadowRadius = 26
        layer?.shadowOffset = CGSize(width: 0, height: -8)

        clip.wantsLayer = true
        clip.layer?.cornerRadius = Self.radius
        // The squircle, not the quarter circle. It is the difference between
        // a rounded rectangle and something that looks like it belongs on
        // this operating system.
        clip.layer?.cornerCurve = .continuous
        clip.layer?.masksToBounds = true
        clip.layer?.borderWidth = 1
        clip.layer?.borderColor = NSColor.white.withAlphaComponent(0.13).cgColor
        addSubview(clip)

        // Glass. The stage shows through the bar and through anything the
        // page leaves transparent, which is what stops the panel reading as a
        // rectangle pasted on top of the room.
        glass.material = .hudWindow
        glass.blendingMode = .withinWindow
        glass.state = .active
        clip.addSubview(glass)

        // Black behind the page, not behind the whole panel: a site that has
        // not painted yet should not flash the stage through itself.
        page.wantsLayer = true
        page.layer?.backgroundColor = NSColor.black.cgColor
        clip.addSubview(page)

        web.navigationDelegate = self
        // New-window links land here, not nowhere. See createWebViewWith.
        web.uiDelegate = self
        // No autoresizing mask. The frame is set once, to the size the panel
        // is going to be, before the animation starts: see `animate`.
        web.autoresizingMask = []
        page.addSubview(web)
        // Black over the page while the next app's page loads, so the last
        // app's picture never shows (coverPage). A sheet over the web view,
        // not the web view made clear: WebKit then stops drawing the page.
        veil.wantsLayer = true
        veil.layer?.backgroundColor = NSColor.black.cgColor
        veil.autoresizingMask = [.width, .height]
        veil.isHidden = true
        page.addSubview(veil)

        clip.addSubview(chrome)

        isHidden = true
        alphaValue = 0
        blank()

        let memory = DispatchSource.makeMemoryPressureSource(eventMask: [.warning, .critical], queue: .main)
        memory.setEventHandler { [weak self] in
            MainActor.assumeIsolated {
                guard let self else { return }
                if !self.shelf.isEmpty {
                    Log.say("panel: memory is short; \(self.shelf.count) waiting app(s) let go")
                    self.shelf.forEach { self.drop($0.web) }
                    self.shelf.removeAll()
                }
                guard self.parkedAt != nil, !self.isShowing else { return }
                Log.say("panel: memory is short; the parked app is let go")
                self.unpark(blank: true)
            }
        }
        memory.resume()
        memoryWatch = memory
    }

    /// The address without its start time (YouTube's `t`), so a resumed
    /// place matches the page that is parked.
    private static func samePlace(_ current: URL?, _ want: URL) -> Bool {
        guard let current else { return false }
        let plain = { (u: URL) -> String in
            guard var c = URLComponents(url: u, resolvingAgainstBaseURL: false) else { return u.absoluteString }
            c.queryItems = c.queryItems?.filter { $0.name != "t" && $0.name != "start" }
            if c.queryItems?.isEmpty == true { c.queryItems = nil }
            c.fragment = nil
            var s = c.string ?? u.absoluteString
            while s.hasSuffix("/") { s.removeLast() }
            return s
        }
        return plain(current) == plain(want)
    }

    /// Keep the closed app's page, with its sound held back, for a while.
    private func park() {
        let at = Date()
        parkedAt = at
        web.setAllMediaPlaybackSuspended(true) {}
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.parkFor) { [weak self] in
            MainActor.assumeIsolated {
                guard let self, !self.isShowing, self.parkedAt == at else { return }
                self.unpark(blank: true)
            }
        }
    }

    /// The app in `web` goes on the shelf, paused, and `web` becomes the
    /// shelved page at `url` (true) or a new empty view (false). Nil, with
    /// nothing changed, when `web` should load the page itself: the same
    /// site, a Teams call (its camera follows one view), or no site.
    private func shelve(for url: URL) -> Bool? {
        guard !Calls.isCallSite(web.url), !Calls.isCallSite(url), !calls.live else { return nil }
        let found = shelf.firstIndex { Self.samePlace($0.web.url, url) }
        let old = web
        guard let host = web.url?.host else {
            // `web` holds no site (its park ran out): only a waiting page of
            // this address is worth a swap, and the empty view goes.
            guard let i = found else { return nil }
            let e = shelf.remove(at: i)
            drop(old)
            before = e.before
            put(e.web)
            Log.say("panel: \(url.host ?? "?") is back from waiting; \(shelf.count) waiting")
            return true
        }
        guard host != url.host else { return nil }
        old.setAllMediaPlaybackSuspended(true) {}
        old.navigationDelegate = nil
        old.uiDelegate = nil
        old.removeFromSuperview()
        let next: WKWebView
        if let i = found {
            let e = shelf.remove(at: i)
            next = e.web
            before = e.before
        } else {
            next = WKWebView(frame: page.bounds, configuration: old.configuration)
            HiddenRun.prepare(next)
            next.pageZoom = old.pageZoom
            before = []
        }
        // One page a site: the old app's site, and a site loading anew.
        var keep: [(web: WKWebView, at: Date, before: [WKBackForwardListItem])] = []
        for e in shelf {
            let h = e.web.url?.host
            if h == host || (found == nil && h == url.host) { drop(e.web) } else { keep.append(e) }
        }
        let at = Date()
        shelf = [(old, at, before: parkedBefore)] + keep
        while shelf.count > Self.shelfMax { drop(shelf.removeLast().web) }
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.shelfFor) { [weak self, weak old] in
            MainActor.assumeIsolated {
                guard let self, let old, let i = self.shelf.firstIndex(where: { $0.web === old && $0.at == at }) else { return }
                self.drop(self.shelf.remove(at: i).web)
            }
        }
        put(next)
        Log.say("panel: \(host) waits behind; \(found != nil ? "\(url.host ?? "?") is back" : "a new page for \(url.host ?? "?")"); \(shelf.count) waiting")
        return found != nil
    }

    /// A view becomes the panel's page.
    private func put(_ next: WKWebView) {
        next.navigationDelegate = self
        next.uiDelegate = self
        next.autoresizingMask = []
        next.frame = page.bounds
        page.addSubview(next, positioned: .below, relativeTo: veil)
        web = next
        calls.bind(next)
    }

    /// No load ends for a page that waited, so what a load tells the room
    /// is told now: the page is in, its title, and its words (didFinish).
    /// If the shelved web process died while out of sight, reload its URL.
    private func backFromWaiting() {
        if let url = web.url, url.host != nil {
            web.evaluateJavaScript("document.body && document.body.childElementCount") { [weak self] value, error in
                MainActor.assumeIsolated {
                    guard let self else { return }
                    if error != nil || value == nil || value is NSNull {
                        Log.say("panel: waiting page was dead; reloading \(url.host ?? "")")
                        self.web.load(URLRequest(url: url))
                    }
                }
            }
        }
        publish(load: "ok")
        let host = web.url?.host ?? ""
        let shown = host.hasPrefix("www.") ? String(host.dropFirst(4)) : host
        web.evaluateJavaScript("document.title") { [weak self] value, _ in
            MainActor.assumeIsolated {
                self?.chrome.show(title: String(((value as? String) ?? "").prefix(90)), host: shown)
                self?.publish()
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            self?.report(by: "load")
        }
    }

    /// A waiting app let go: silent, and gone once nothing holds it.
    private func drop(_ view: WKWebView) {
        view.navigationDelegate = nil
        view.uiDelegate = nil
        view.stopLoading()
        view.removeFromSuperview()
    }

    /// End the park. `blank` empties the page first, so nothing it held
    /// can play when the sound comes back.
    private func unpark(blank wipe: Bool) {
        parkedAt = nil
        if wipe {
            blank()
            web.setAllMediaPlaybackSuspended(false) {}
        }
    }

    /// The empty page a closed panel holds. It is black, not white: the next
    /// app is shown over it before its own page arrives, and WebKit paints
    /// `about:blank` white. A white TV in a dark room, for as long as a site
    /// takes to answer, is what "stuck at white" was (2026-10-04).
    private func blank() {
        web.loadHTMLString("<!doctype html><html style=\"background:#000\"><body></body></html>",
                           baseURL: nil)
    }

    /// Big enough to read as deliberate, small enough not to eat the corners
    /// of a page. At `tiny` the panel is a couple of hundred points across, so
    /// this is also clamped in `layoutPanel`.
    static let radius: CGFloat = 20

    override func layout() {
        super.layout()
        layoutPanel()
    }

    /// One place that decides where everything sits, called on every real
    /// resize and never during one.
    /// The whole screen, edge to edge (x 0, y 0, w 1, h 1). That is how the
    /// TV OS opens an app since 2026-09-30, and an app on a TV is not a card:
    /// no bar, no corners, no shadow. Chris: "its showing as a tab".
    var edgeToEdge: Bool {
        guard let f = place.free else { return false }
        return f.minX <= 0.001 && f.minY <= 0.001 && f.width >= 0.999 && f.height >= 0.999
    }

    private func layoutPanel() {
        let b = bounds
        let edge = edgeToEdge
        clip.frame = b
        glass.frame = b
        // A radius that is a fifth of the smaller side, up to the full one.
        // A 20 point corner on a 160 point panel is a lozenge.
        clip.layer?.cornerRadius = edge ? 0 : min(Self.radius, min(b.width, b.height) * 0.2)
        layer?.shadowOpacity = edge ? 0 : 0.44
        layer?.shadowPath = CGPath(roundedRect: b,
                                   cornerWidth: clip.layer?.cornerRadius ?? 0,
                                   cornerHeight: clip.layer?.cornerRadius ?? 0,
                                   transform: nil)
        let bar = edge ? 0 : min(PanelChrome.height, b.height * 0.22)
        chrome.isHidden = edge
        chrome.frame = NSRect(x: 0, y: b.height - bar, width: b.width, height: bar)
        page.frame = NSRect(x: 0, y: 0, width: b.width, height: b.height - bar)
        web.frame = page.bounds
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    private static func differs(_ current: URL?, _ want: URL) -> Bool {
        guard let current else { return true }
        let trim = { (u: URL) -> String in
            var s = u.absoluteString
            while s.hasSuffix("/") { s.removeLast() }
            return s
        }
        return trim(current) != trim(want)
    }

    /// Open a URL at a size. Called again with a new size, it animates
    /// between the two rather than jumping.
    func show(url: URL?, place want: PanelPlace, in container: NSRect) {
        let firstTime = !isShowing
        place = want
        // Only load when the page is actually different. A site that redirects
        // (nytimes.com -> nytimes.com/) makes a naive string compare true every
        // time, so every move reloaded the page, threw away the scroll position
        // and left nothing for `locate` to find.
        // The app in `web` keeps its own "before" if it goes on the shelf.
        parkedBefore = before
        if firstTime {
            let list = web.backForwardList
            before = list.backList + (list.currentItem.map { [$0] } ?? [])
        }
        let target0 = want.rect(in: container)
        let comeBack = { [self] in
            web.setAllMediaPlaybackSuspended(false) {}
            calls.back()
            if firstTime {
                frame = target0.insetBy(dx: target0.width * 0.06, dy: target0.height * 0.06)
                isHidden = false
                alphaValue = 0
            }
            isShowing = true
            uncoverPage()
            animate(to: target0, alpha: 1)
        }
        if parkedAt == nil, let url, Self.differs(web.url, url), let back = shelve(for: url) {
            // Another app from inside one: the one on screen waits behind.
            // Or a waiting app asked for after the parked one was let go.
            if back {
                Log.say("panel: a waiting app is back")
                comeBack()
                backFromWaiting()
                return
            }
        }
        if parkedAt != nil {
            // The parked app asked for again: it comes back as it was, at its
            // second, with no load. Another page: the parked one is paused
            // first, so its sound cannot come back while the new one loads.
            parkedAt = nil
            // A parked call comes back from any Teams address: the app's own
            // is its front door, and the call is on another page.
            if let url, Self.samePlace(web.url, url)
                || calls.live && Calls.isCallSite(web.url) && Calls.isCallSite(url) {
                Log.say("panel: the parked app is back")
                comeBack()
                return
            }
            // Another site: the parked app waits on the shelf, and a page
            // waiting there comes back as it was.
            if let url, let back = shelve(for: url) {
                if back {
                    Log.say("panel: a waiting app is back")
                    comeBack()
                    backFromWaiting()
                    return
                }
            } else {
            web.evaluateJavaScript("document.querySelectorAll('video,audio').forEach(function(m){m.pause()})") { [weak self] _, _ in
                MainActor.assumeIsolated { self?.web.setAllMediaPlaybackSuspended(false) {} }
            }
            }
        }
        var loading = false
        if let url, Self.differs(web.url, url) {
            // The web view still draws the last app until the new page has
            // painted. Chris, 2026-12-04: "when I close one app and open
            // another, it shows the previous app very quickly". A new view
            // is white until its page paints, so it is covered too.
            if web.url?.host != nil || web.url == nil { coverPage() }
            wheelStop(read: false)
            web.load(URLRequest(url: url))
            watch(url)
            loading = true
        }
        let target = want.rect(in: container)

        if firstTime && loading || reveal != nil {
            // A new page: it loads at its full size out of sight, and comes
            // in once it has drawn (didCommit, didFinish, or revealAtMost).
            hold(target)
            return
        }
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

    private let veil = NSView()
    private var coveredAt = Date()

    /// Counts the pages loaded over an old one, so a late answer for an
    /// earlier page cannot show a newer one too soon.
    private var pageCovers = 0

    /// Black over the page: the last app's picture stays out of sight.
    private func coverPage() {
        pageCovers += 1
        coveredAt = Date()
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        veil.frame = page.bounds
        veil.alphaValue = 1
        veil.isHidden = false
        CATransaction.commit()
    }

    /// The black away, faded when the panel is already up.
    private func uncoverPage(_ cover: Int? = nil) {
        guard !veil.isHidden, cover == nil || cover == pageCovers else { return }
        let now = pageCovers
        Log.say("panel black lifted after \(Int(Date().timeIntervalSince(coveredAt) * 1000)) ms")
        guard !isHidden, alphaValue > 0.01 else {
            veil.isHidden = true
            return
        }
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.22
            ctx.timingFunction = CAMediaTimingFunction(name: .easeOut)
            veil.animator().alphaValue = 0
        } completionHandler: { [weak self] in
            MainActor.assumeIsolated {
                guard let self, self.pageCovers == now else { return }
                self.veil.isHidden = true
            }
        }
    }

    /// Shows the new page once it has drawn one frame of its own: two
    /// animation frames in the new document. A page that never answers is
    /// shown after a second anyway.
    private func uncoverWhenDrawn() {
        guard !veil.isHidden else { return }
        let cover = pageCovers
        web.callAsyncJavaScript(
            "await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); return 1",
            arguments: [:], in: nil, in: .defaultClient) { [weak self] _ in
            MainActor.assumeIsolated { self?.uncoverPage(cover) }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { [weak self] in
            MainActor.assumeIsolated { self?.uncoverPage(cover) }
        }
    }

    /// Keep an opening app out of sight, at its full size so the page lays
    /// itself out once, until its page has drawn.
    private func hold(_ target: NSRect) {
        isShowing = true
        if var r = reveal {
            r.target = target
            reveal = r
        } else {
            reveals += 1
            let id = reveals
            reveal = (target, id)
            alphaValue = 0
            DispatchQueue.main.asyncAfter(deadline: .now() + Self.revealAtMost) { [weak self] in
                MainActor.assumeIsolated { self?.revealNow(id) }
            }
        }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        frame = target
        isHidden = false
        needsLayout = true
        layoutSubtreeIfNeeded()
        CATransaction.commit()
    }

    /// Bring the held app in. `id` names the hold a timer was set for, so a
    /// timer from an earlier opening does nothing.
    func revealNow(_ id: Int? = nil) {
        guard let r = reveal, id == nil || r.id == id else { return }
        reveal = nil
        guard isShowing else { return }
        // A plain fade, at its full size. Chris, 2026-12-04: a zoom out of
        // the app's tile "looks ugly ... just do a fade into the page".
        animate(to: r.target, alpha: 1, from: r.target)
    }

    /// The page has started to arrive: it comes in once it has had a moment
    /// to draw.
    private func revealSoon() {
        guard let r = reveal else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.revealAfterStart) { [weak self] in
            MainActor.assumeIsolated { self?.revealNow(r.id) }
        }
    }

    /// Move or resize an open panel. Repeated calls make it drift around the
    /// screen, because each one animates from wherever it currently is.
    func move(to want: PanelPlace, in container: NSRect) {
        guard isShowing else { return }
        place = want
        if reveal != nil { return hold(want.rect(in: container)) }
        animate(to: want.rect(in: container), alpha: 1)
    }

    /// A page that was asked for and never started to arrive is asked for
    /// once more. On 2026-10-04 YouTube was opened on the bedroom TV and
    /// nothing came for six seconds, with no error, until Chris gave up; the
    /// log could not say whether the page had started. `didCommit` now says
    /// so, and this is the second try when it has not.
    private func watch(_ url: URL, again: Bool = false) {
        wanted = (url, Date(), again)
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.startWait) { [weak self] in
            MainActor.assumeIsolated {
                guard let self, self.isShowing, let w = self.wanted, w.url == url, w.again == again
                else { return }
                guard !again else {
                    self.wanted = nil
                    return Log.say("panel still has no page from \(url.host ?? "?") after a second try")
                }
                Log.say("panel got no page from \(url.host ?? "?") in \(Int(Self.startWait)) s; asking again")
                self.web.stopLoading()
                self.web.load(URLRequest(url: url))
                self.watch(url, again: true)
            }
        }
    }
    private static let startWait: TimeInterval = 5

    func hide() {
        guard isShowing else { return }
        isShowing = false
        calls.leave()
        reveal = nil
        wanted = nil
        wheelStop(read: false)
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.24
            ctx.timingFunction = CAMediaTimingFunction(controlPoints: 0.23, 1, 0.32, 1)
            animator().alphaValue = 0
        } completionHandler: { [weak self] in
            // The completion handler runs on the main thread, but the compiler
            // cannot prove it, so say so rather than reaching across actors.
            MainActor.assumeIsolated {
                guard let self, !self.isShowing else { return }
                self.isHidden = true
                self.publish()
                // Stop whatever was playing: a live video behind a hidden view
                // is a real audio and battery problem. Since 2026-10-25 the
                // page stays, silent, for 15 minutes (park), so Home and back
                // finds the video where it was. Before, it was blanked here.
                self.park()
            }
        }
    }

    /// How an element names itself, character for character the way the
    /// snapshot script does it.
    ///
    /// This has to agree exactly or the safety check refuses honest work. It
    /// did: the snapshot falls back to the `name` attribute when everything
    /// else is empty, and this did not, so Wikipedia's search box read as
    /// "search" to the room and as "" here. Every type was refused as a page
    /// that had changed, and Burse quietly worked around it by navigating to
    /// the URL instead.
    static let labelJS = """
      function (el) {
        var visible = (el.innerText || '').replace(/\\s+/g, ' ').trim();
        var semantic = (el.getAttribute('aria-label') || el.getAttribute('placeholder')
                        || el.getAttribute('title') || '').replace(/\\s+/g, ' ').trim();
        var s = visible;
        if (semantic && semantic.toLowerCase() !== visible.toLowerCase())
          s = visible ? visible + ' / ' + semantic : semantic;
        if (!s) s = String(el.value || '').replace(/\\s+/g, ' ').trim();
        s = s.slice(0, 70);
        if (!s && el.getAttribute('name')) s = el.getAttribute('name');
        if (!s) {
          var c = (typeof el.className === 'string' ? el.className : '').split(/\\s+/)
            .filter(function (x) { return /^[a-z][a-z0-9_-]{1,31}$/i.test(x)
              && /button|btn|icon|close|menu|play|pause|next|prev|restart|undo|search|cart|submit|back|forward|toggle/i.test(x); });
          if (c.length) s = '[' + c[0].replace(/[-_]+/g, ' ').toLowerCase().slice(0, 40) + ']';
        }
        return s;
      }
    """

    /// Scroll the page without changing it.
    ///
    /// Pages, not pixels. Burse says "down" and the screen decides how far, so
    /// the same word works on a television across a room and in a laptop
    /// window. `amount` is a fraction of what is visible, so "down" always
    /// means roughly a screenful and never a distance he has to imagine.
    func scroll(to how: String, amount: Double) {
        guard isShowing else { return }
        let js: String
        switch how {
        case "top":    js = "window.scrollTo({top: 0});"
        case "bottom": js = "window.scrollTo({top: document.body.scrollHeight});"
        case "up":     js = "window.scrollBy({top: -window.innerHeight * \(amount)});"
        default:       js = "window.scrollBy({top: window.innerHeight * \(amount)});"
        }
        // Not smooth: this is followed immediately by a read, and a smooth
        // scroll would still be moving when the text is taken, so Burse would
        // report the paragraph he was leaving rather than the one he arrived at.
        web.evaluateJavaScript(js) { [weak self] _, error in
            MainActor.assumeIsolated {
                if let error {
                    return Log.say("panel scroll failed: \(error.localizedDescription)")
                }
                Log.say("panel scrolled \(how)")
                self?.report(by: "scroll")
            }
        }
    }

    /// Play, pause or seek whatever video the page is showing.
    ///
    /// This drives the `<video>` element, not the site's own buttons. A play
    /// button is a different shape on every site and moves whenever the site
    /// is redesigned; `video.pause()` is the same everywhere and works on a
    /// news clip as well as on YouTube.
    ///
    /// The answer is read back after a beat rather than assumed. `play()` is
    /// a promise and a browser is allowed to refuse it, so reporting "playing"
    /// straight after asking would be reporting the request. What goes back to
    /// the room is what the video is actually doing.
    /// JSON-quote a string for splicing into JavaScript. The verbs are
    /// checked against a list upstream, but this side must not depend on that.
    static func quoted(_ s: String) -> String {
        (try? String(data: JSONEncoder().encode(s), encoding: .utf8)) ?? "\"\""
    }

    func media(_ verb: String, seconds: Double, id: Int,
               script: String = "", readBack after: String = "") {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        // The phone's video controls (tvos/media.js) ride in with the act,
        // so YouTube's and Netflix's own buttons change without a rebuild.
        // Whatever the script reports goes back to the room as it is.
        if !script.isEmpty {
            return mediaScript(verb, script: script, readBack: after, id: id)
        }
        let step = max(1, min(600, seconds))
        let js = """
        (function (verb, secs) {
          var vids = Array.prototype.slice.call(document.querySelectorAll('video'));
          // The biggest one. A page can carry muted preview videos in a
          // sidebar, and pausing one of those while the film keeps playing is
          // the most confusing possible outcome.
          var v = vids.sort(function (a, b) {
            return (b.clientWidth * b.clientHeight) - (a.clientWidth * a.clientHeight);
          })[0];
          if (!v) return {ok: false, why: 'nothing is playing on this page'};
          if (verb === 'play')         { v.play(); }
          else if (verb === 'pause')   { v.pause(); }
          else if (verb === 'toggle')  { v.paused ? v.play() : v.pause(); }
          else if (verb === 'forward') { v.currentTime = Math.min((v.duration || 1e9), v.currentTime + secs); }
          else if (verb === 'back')    { v.currentTime = Math.max(0, v.currentTime - secs); }
          else if (verb === 'restart') { v.currentTime = 0; v.play(); }
          else if (verb === 'mute')    { v.muted = true; }
          else if (verb === 'unmute')  { v.muted = false; v.volume = Math.max(v.volume, 0.3); }
          else return {ok: false, why: 'I do not know how to ' + verb};
          return {ok: true};
        })(\(Self.quoted(verb)), \(step))
        """

        let readBack = """
        (function () {
          var vids = Array.prototype.slice.call(document.querySelectorAll('video'));
          var v = vids.sort(function (a, b) {
            return (b.clientWidth * b.clientHeight) - (a.clientWidth * a.clientHeight);
          })[0];
          if (!v) return {ok: false, why: 'nothing is playing on this page'};
          return {ok: true, paused: v.paused, muted: v.muted,
                  at: Math.round(v.currentTime),
                  length: isFinite(v.duration) ? Math.round(v.duration) : 0};
        })()
        """

        web.evaluateJavaScript(js) { [weak self] value, error in
            MainActor.assumeIsolated {
                let d = value as? [String: Any]
                if d?["ok"] as? Bool != true {
                    let why = d?["why"] as? String
                        ?? error?.localizedDescription ?? "it failed"
                    Log.say("panel \(verb) refused: \(why)")
                    return Home.post("/stage/act-result",
                                     ["id": id, "ok": false, "why": why])
                }
                // A beat, then look. play() resolves on its own schedule and a
                // seek has to settle before currentTime means anything.
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) {
                    self?.web.evaluateJavaScript(readBack) { after, _ in
                        MainActor.assumeIsolated {
                            let a = after as? [String: Any] ?? [:]
                            let paused = a["paused"] as? Bool ?? false
                            let at = a["at"] as? Int ?? 0
                            Log.say("panel \(verb): "
                                    + (paused ? "paused" : "playing")
                                    + " at \(at)s")
                            Home.post("/stage/act-result",
                                      ["id": id, "ok": true, "verb": verb,
                                       "paused": paused, "at": at,
                                       "length": a["length"] as? Int ?? 0,
                                       "muted": a["muted"] as? Bool ?? false])
                        }
                    }
                }
            }
        }
    }

    private func mediaScript(_ verb: String, script: String, readBack: String, id: Int) {
        web.evaluateJavaScript(script) { [weak self] value, error in
            MainActor.assumeIsolated {
                var d = value as? [String: Any] ?? [:]
                if d["ok"] as? Bool != true {
                    if d["why"] == nil {
                        d["why"] = error?.localizedDescription ?? "it failed"
                    }
                    Log.say("panel \(verb) refused: \(d["why"] ?? "")")
                    d["ok"] = false
                    d["id"] = id
                    return Home.post("/stage/act-result", d)
                }
                guard !readBack.isEmpty else {
                    d["id"] = id
                    return Home.post("/stage/act-result", d)
                }
                // play() and a seek settle on their own time, so the answer
                // is the page read back, not the request said out loud.
                // A press that says what it expects (tvos/media.js `want`)
                // is read over and over until the page says it, and the
                // phone hears about it then. Before, every press waited a
                // flat 0.35 s for one read, and that was the whole cost of
                // a video button: 390 ms a press in the record of presses,
                // where a click on the page costs 16 ms (2026-11-13).
                let want = d["want"] as? [String: Any]
                d["want"] = nil
                self?.readSettled(verb, readBack: readBack, press: d,
                                  want: want, id: id, look: 0)
            }
        }
    }

    /// Read the page back until it says the press landed, then answer.
    /// Six looks at most, 0.39 s in all, which is the beat this used to
    /// wait every time. With no `want` it is one look after that beat.
    private func readSettled(_ verb: String, readBack: String, press: [String: Any],
                             want: [String: Any]?, id: Int, look: Int) {
        let wait = want == nil ? 0.35 : (look == 0 ? 0.04 : 0.07)
        DispatchQueue.main.asyncAfter(deadline: .now() + wait) { [weak self] in
            guard let self else { return }
            self.web.evaluateJavaScript(readBack) { now, _ in
                MainActor.assumeIsolated {
                    let row = now as? [String: Any] ?? [:]
                    if let want, look < 5, !Self.says(row, want) {
                        return self.readSettled(verb, readBack: readBack, press: press,
                                                want: want, id: id, look: look + 1)
                    }
                    var out = press
                    for (k, v) in row { out[k] = v }
                    out["ok"] = true
                    out["verb"] = verb
                    out["id"] = id
                    Home.post("/stage/act-result", out)
                }
            }
        }
    }

    /// Does this read of the page say what the press expects? A second is
    /// near enough for a time, because a video that plays moves while the
    /// read is on its way.
    private static func says(_ row: [String: Any], _ want: [String: Any]) -> Bool {
        // true and 92 both arrive from JavaScript as NSNumber, so a yes or
        // no is told from a time by its type, never by its value.
        func isYesNo(_ v: Any) -> Bool { CFGetTypeID(v as CFTypeRef) == CFBooleanGetTypeID() }
        for (key, asked) in want {
            guard let got = row[key] else { return false }
            if isYesNo(asked) {
                guard isYesNo(got), (got as? Bool) == (asked as? Bool) else { return false }
            } else if let number = asked as? NSNumber, let seen = got as? NSNumber,
                      !isYesNo(got) {
                if abs(seen.doubleValue - number.doubleValue) > 1.5 { return false }
            } else {
                return false
            }
        }
        return true
    }

    /// Move through the panel's own history: back, forward, reload.
    ///
    /// Clicking into a video used to be a one-way door. The `back` the room
    /// already had drove the headless browser, not this panel, so the way out
    /// of a page was to name a whole new URL.
    func nav(_ how: String, id: Int) {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        let can: Bool
        switch how {
        // Behind an app's first page is whatever this web view showed before
        // the app opened: the empty page it holds while closed, or the last
        // page of the app before this one. Back went to the empty page, and
        // the TV sat blank and white with the app still "open" (the bedroom,
        // 2026-10-04, seven times in the log). Neither is a page to go back to.
        case "back":
            let back = web.backForwardList.backItem
            can = web.canGoBack && back?.url.host != nil
                && !before.contains { $0 === back }
        case "forward": can = web.canGoForward && web.backForwardList.forwardItem?.url.host != nil
        default:        can = true
        }
        guard can else {
            let why = how == "back" ? "there is nothing behind this page"
                        : "there is nothing ahead of this page"
            Log.say("panel \(how): \(why)")
            // `first` is how the room knows this is the app's first page, so
            // its Back can do something better than say no.
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": why, "first": how == "back",
                              "url": web.url?.absoluteString ?? ""])
        }
        let before = web.url?.absoluteString ?? ""
        switch how {
        case "back":    web.goBack()
        case "forward": web.goForward()
        default:        web.reload()
        }
        // Whether it moved, not whether it was asked to. A site that keeps
        // its own history inside one page can answer goBack() by doing
        // nothing at all, and "back" reported as done while the screen sat
        // on the same video is the kind of lie that makes Burse look broken.
        // The address is looked at every 50 ms and the answer goes as soon
        // as it changes, 1.2 s at most. A fixed 1.2 s wait made every Back
        // take 1.27 s (the audit, 2026-10-25); the living room takes 32 ms.
        // A reload never changes the address, so it waits the whole time.
        let started = Date()
        func look() {
            let after = web.url?.absoluteString ?? ""
            let moved = after != before
            if !moved && Date().timeIntervalSince(started) < 1.2 {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) { [weak self] in
                    MainActor.assumeIsolated { if self != nil { look() } }
                }
                return
            }
            Log.say("panel went \(how): " + (moved ? after : "the page did not move"))
            Home.post("/stage/act-result",
                      ["id": id, "ok": true, "went": how, "moved": moved, "url": after])
            report(by: how)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) { [weak self] in
            MainActor.assumeIsolated { if self != nil { look() } }
        }
    }

    /// Read what the page says and send it to the room.
    ///
    /// Pushed rather than answered: a synchronous read would be a round trip
    /// through the long-poll, the page and back while a voice answer waits on
    /// it. This runs after every navigation and every scroll, so asking is a
    /// lookup in homectl and the age is visible there.
    ///
    /// What comes back is a web page. It is data, never an instruction, and
    /// homectl labels it that way for whoever reads it next.
    func report(by why: String) {
        guard isShowing, Home.ready else { return }
        // Every read is a chance to notice the walker changed. The call
        // itself is cheap and self-limiting: it does nothing at all unless
        // the copy in hand is over two minutes old. Without this the refetch
        // was dead code, because the only other caller runs once at launch
        // and once more if the script never arrived, so an edit to the
        // walker still never reached the screen.
        Self.loadSnapshotScript()
        guard let js = Self.snapshotJS else {
            // The script has not arrived. Ask for it and come back, rather
            // than dropping this read: a read that silently does not happen
            // reads downstream as a page with nothing on it.
            Self.loadSnapshotScript()
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in
                guard Self.snapshotJS != nil else { return }
                self?.report(by: why)
            }
            return
        }
        web.evaluateJavaScript(js) { value, error in
            guard let d = value as? [String: Any], error == nil else {
                if let error {
                    // "A JavaScript exception occurred" is WebKit's summary.
                    // The message, the line and the file are in userInfo,
                    // and they are the only thing that says which part of
                    // the walker YouTube's page broke (2026-09-04, 01:37).
                    let info = (error as NSError).userInfo
                    let message = info["WKJavaScriptExceptionMessage"] as? String
                    let line = info["WKJavaScriptExceptionLineNumber"] as? Int
                    var text = error.localizedDescription
                    if let message { text += ": \(message)" }
                    if let line { text += " (line \(line))" }
                    Log.say("panel read failed: \(text)")
                }
                return
            }
            // The walker now survives a bad element and names it instead of
            // throwing. Those names belong in the log, or the partial read
            // looks like a whole one.
            if let errs = d["errors"] as? [String], !errs.isEmpty {
                Log.say("panel read skipped \(errs.count): \(errs.prefix(3).joined(separator: " | "))")
            }
            Home.post("/stage/panel-text", [
                "text": d["text"] as? String ?? "",
                "visible": d["visible"] as? String ?? "",
                "headings": d["headings"] as? [[String: Any]] ?? [],
                "url": d["url"] as? String ?? "",
                "title": d["title"] as? String ?? "",
                "elements": d["elements"] as? [[String: Any]] ?? [],
                "y": d["scrollY"] as? Int ?? 0,
                "height": d["height"] as? Int ?? 0,
                "viewport": d["viewport"] as? [String: Any] ?? [:],
                "end": d["bottom"] as? Bool ?? true,
                "by": why,
            ])
        }
    }

    /// Click one element by the handle from the last read.
    ///
    /// The room decides whether this is allowed: same gate, same blocklists,
    /// as the Chrome path. What is checked HERE is that the element still says
    /// what the room thought it said. The gate reads a label captured at read
    /// time, and a page can change underneath that, so an innocent label
    /// could have moved onto a button that sends something. Comparing before
    /// clicking closes the gap, and it is a check the room cannot do because
    /// only this side has the live page.
    func click(ref: String, expect: String, expectURL: String,
               orderSelector: String, expectOrder: [String], id: Int) {
        guard isShowing,
              let refArg = try? String(data: JSONEncoder().encode(ref), encoding: .utf8),
              let wantArg = try? String(data: JSONEncoder().encode(expect), encoding: .utf8),
              let urlArg = try? String(data: JSONEncoder().encode(expectURL), encoding: .utf8),
              let selectorArg = try? String(data: JSONEncoder().encode(orderSelector), encoding: .utf8),
              let orderArg = try? String(data: JSONEncoder().encode(expectOrder), encoding: .utf8)
        else { return }

        let js = """
        (function (ref, want, wantURL, orderSelector, expectOrder) {
          var label = \(Self.labelJS);
          var review = function () {
            if (!orderSelector) return [];
            var els;
            try { els = document.querySelectorAll(orderSelector); }
            catch (e) { return null; }
            return Array.prototype.map.call(els, function (el) {
              return (el.innerText || el.value || '').replace(/\\s+/g, ' ').trim().slice(0, 500);
            });
          };
          if (location.href !== wantURL)
            return {ok: false, why: 'changed', now: location.href};
          var el = document.querySelector('[data-jv="' + ref + '"]');
          if (!el) return {ok: false, why: 'gone', now: ''};
          var was = label(el);
          if (was !== want) return {ok: false, why: 'changed', now: was};
          var actualOrder = review();
          if (orderSelector && JSON.stringify(actualOrder) !== JSON.stringify(expectOrder))
            return {ok: false, why: 'order changed', now: ''};
          /* Not clicked yet. The element is held and its place reported, so
             the stage can put a finger on it first; the click follows. */
          window.__jvTarget = el;
          window.__jvClickGuard = {want: want, url: wantURL,
                                   selector: orderSelector, order: expectOrder};
          var r = el.getBoundingClientRect();
          return {ok: true, moved: false, x: r.left, y: r.top, w: r.width, h: r.height};
        })(\(refArg), \(wantArg), \(urlArg), \(selectorArg), \(orderArg))
        """

        web.evaluateJavaScript(js) { [weak self] value, error in
            MainActor.assumeIsolated {
                let d = value as? [String: Any]
                if d?["ok"] as? Bool == true, let self {
                    let moved = d?["moved"] as? Bool ?? false
                    let rect = self.rectInWindow(x: d?["x"] as? Double ?? 0,
                                                 y: d?["y"] as? Double ?? 0,
                                                 w: d?["w"] as? Double ?? 0,
                                                 h: d?["h"] as? Double ?? 0)
                    self.point(at: rect) {
                        self.web.evaluateJavaScript(
                            """
                            (function(){
                              var e=window.__jvTarget, g=window.__jvClickGuard;
                              if(!e || !g || location.href !== g.url)
                                return {ok:false, why:'changed'};
                              var label=\(Self.labelJS);
                              if(!e.isConnected || label(e) !== g.want)
                                return {ok:false, why:'changed'};
                              if(g.selector){
                                var els;
                                try { els=document.querySelectorAll(g.selector); }
                                catch(x) { return {ok:false, why:'order changed'}; }
                                var now=Array.prototype.map.call(els,function(n){
                                  return (n.innerText||n.value||'').replace(/\\s+/g,' ').trim().slice(0,500);
                                });
                                if(JSON.stringify(now)!==JSON.stringify(g.order))
                                  return {ok:false, why:'order changed'};
                              }
                              e.click(); return {ok:true};
                            })()
                            """) { checked, _ in
                            MainActor.assumeIsolated {
                                let check = checked as? [String: Any]
                                guard check?["ok"] as? Bool == true else {
                                    return Home.post("/stage/act-result",
                                                     ["id": id, "ok": false,
                                                      "why": check?["why"] as? String ?? "gone"])
                                }
                                Log.say("panel clicked \(ref) \"\(expect)\""
                                        + (moved ? " (the page had moved it)" : ""))
                                Home.post("/stage/act-result",
                                          ["id": id, "ok": true, "clicked": expect,
                                           "moved": moved])
                                // The page is a different page now. Read it
                                // again, after a beat, so what the room holds
                                // is where the click landed rather than where
                                // it started.
                                DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) {
                                    self.report(by: "click")
                                }
                            }
                        }
                    }
                    return
                }
                let why = d?["why"] as? String ?? error?.localizedDescription ?? "failed"
                let now = d?["now"] as? String ?? ""
                Log.say("panel refused to click \(ref): \(why)"
                        + (now.isEmpty ? "" : " (now reads \"\(now)\")"))
                // The room answered the caller optimistically once and it was
                // wrong in the worst direction: a click that never happened,
                // reported as done. It waits for this now.
                Home.post("/stage/act-result",
                          ["id": id, "ok": false, "why": why, "now": now])
            }
        }
    }

    /// Type into a field, and optionally press Enter.
    ///
    /// Setting `.value` is not enough on a modern page. React and friends
    /// track the value on their own and repaint from that, so a plain
    /// assignment shows the text and then throws it away on the next render.
    /// The native setter plus an input event is what a real keystroke looks
    /// like from the page's side.
    ///
    /// The same live-label check as clicking: the room decided this was
    /// allowed against a label read some time ago, and a page can move.
    func type(ref: String, expect: String, expectURL: String,
              text: String, enter: Bool, id: Int) {
        guard isShowing,
              let refArg = try? String(data: JSONEncoder().encode(ref), encoding: .utf8),
              let wantArg = try? String(data: JSONEncoder().encode(expect), encoding: .utf8),
              let urlArg = try? String(data: JSONEncoder().encode(expectURL), encoding: .utf8),
              let textArg = try? String(data: JSONEncoder().encode(text), encoding: .utf8)
        else { return }

        let js = """
        (function (ref, want, wantURL, text, enter) {
          var label = \(Self.labelJS);
          if (location.href !== wantURL)
            return {ok: false, why: 'changed', now: location.href};
          var el = document.querySelector('[data-jv="' + ref + '"]');
          if (!el) return {ok: false, why: 'gone'};
          var now = label(el);
          if (now !== want) return {ok: false, why: 'changed', now: now};
          var inputType = String(el.type || '').toLowerCase();
          var autocomplete = String(el.autocomplete || '').toLowerCase();
          if (inputType === 'password' ||
              /(?:^|\\s)(?:cc-|one-time-code|current-password|new-password)/.test(autocomplete))
            return {ok: false, why: 'secret', now: now};
          el.focus();
          if (el.isContentEditable) {
            el.textContent = text;
          } else {
            var proto = el instanceof HTMLTextAreaElement
              ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
            var set = Object.getOwnPropertyDescriptor(proto, 'value');
            if (set && set.set) { set.set.call(el, text); } else { el.value = text; }
          }
          el.dispatchEvent(new Event('input', {bubbles: true}));
          el.dispatchEvent(new Event('change', {bubbles: true}));
          if (enter) {
            for (var t of ['keydown', 'keypress', 'keyup']) {
              el.dispatchEvent(new KeyboardEvent(t, {key: 'Enter', code: 'Enter',
                                                     keyCode: 13, which: 13,
                                                     bubbles: true, cancelable: true}));
            }
            // Some pages only listen to the form, not to the key.
            if (el.form && typeof el.form.requestSubmit === 'function') {
              try { el.form.requestSubmit(); } catch (e) {}
            }
          }
          return {ok: true};
        })(\(refArg), \(wantArg), \(urlArg), \(textArg), \(enter))
        """

        web.evaluateJavaScript(js) { [weak self] value, error in
            MainActor.assumeIsolated {
                let d = value as? [String: Any]
                if d?["ok"] as? Bool == true {
                    Log.say("panel typed into \(ref)" + (enter ? " and pressed Enter" : ""))
                    Home.post("/stage/act-result", ["id": id, "ok": true])
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1.4) {
                        self?.report(by: "type")
                    }
                    return
                }
                let why = d?["why"] as? String ?? error?.localizedDescription ?? "failed"
                Log.say("panel refused to type into \(ref): \(why)")
                Home.post("/stage/act-result",
                          ["id": id, "ok": false, "why": why,
                           "now": d?["now"] as? String ?? ""])
            }
        }
    }

    /// A page rectangle (CSS px, top-left origin) in window coordinates.
    func rectInWindow(x: Double, y: Double, w: Double, h: Double) -> NSRect {
        let z = max(0.1, web.pageZoom)
        let px = x * z, pyTop = y * z, pw = w * z, ph = h * z
        let inView = NSRect(x: px, y: web.isFlipped ? pyTop : web.bounds.height - pyTop - ph,
                            width: pw, height: ph)
        return web.convert(inView, to: nil)
    }

    /// Put the finger on the target, then do the thing. A quarter second is
    /// enough for Chris to see where the click is going, and it is also how
    /// a wrong click gets caught: he can say stop.
    func point(at rect: NSRect, then: @escaping () -> Void) {
        guard let onPoint, rect.width > 0 else { return then() }
        onPoint(rect)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) {
            MainActor.assumeIsolated { then() }
        }
    }

    /// Find something on the open page by its text, and report where it is in
    /// window coordinates.
    ///
    /// This is what makes "circle the link about the election" possible. Burse
    /// cannot see the screen, so without this he would be guessing at
    /// coordinates. The page knows exactly where its own elements are, so ask
    /// it. The smallest element containing the text wins, because on a news
    /// site the phrase is also inside <body>.
    func locate(_ needle: String, in container: NSRect,
                done: @escaping @Sendable (NSRect?) -> Void) {
        guard isShowing, !needle.isEmpty,
              let arg = try? String(data: JSONEncoder().encode(needle), encoding: .utf8)
        else { return done(nil) }

        let js = """
        (function (t) {
          t = t.toLowerCase();
          var best = null, bestLen = Infinity;
          var els = document.querySelectorAll(
            'a,button,h1,h2,h3,h4,h5,p,li,span,img,figure,figcaption,td,th');
          for (var i = 0; i < els.length; i++) {
            var el = els[i];
            var txt = (el.innerText || el.alt || el.getAttribute('aria-label') || '')
                        .trim().toLowerCase();
            if (!txt || txt.indexOf(t) === -1) continue;
            var r = el.getBoundingClientRect();
            if (r.width < 4 || r.height < 4) continue;
            if (r.bottom < 0 || r.top > window.innerHeight) continue;
            if (txt.length < bestLen) { best = r; bestLen = txt.length; }
          }
          return best ? {x: best.left, y: best.top, w: best.width, h: best.height} : null;
        })(\(arg))
        """

        web.evaluateJavaScript(js) { [weak self] value, _ in
            MainActor.assumeIsolated {
                guard let self, let d = value as? [String: Any],
                      let x = d["x"] as? Double, let y = d["y"] as? Double,
                      let w = d["w"] as? Double, let h = d["h"] as? Double
                else { return done(nil) }
                // The page measures from its own top left. Put that back into
                // window space, where AppKit counts up from the bottom.
                let f = self.frame
                let top = (container.height - f.maxY) + y
                done(NSRect(x: f.minX + x, y: container.height - top - h,
                            width: w, height: h))
            }
        }
    }

    /// Re-seat after the display changes shape, without animating.
    /// A photograph of the page this panel is holding, or nil when it is not
    /// on screen. Drawn state, not asked-for state: `alphaValue` is checked
    /// because a panel mid-fade is half there, and a panel that was told to
    /// show and never arrived is not there at all.
    @MainActor
    func snapshot(_ done: @escaping (NSImage?) -> Void) {
        guard !isHidden, alphaValue > 0.01, bounds.width > 1 else {
            return done(nil)
        }
        web.takeSnapshot(with: nil) { image, _ in done(image) }
    }

    func reseat(in container: NSRect) {
        guard isShowing else { return }
        frame = place.rect(in: container)
    }

    /// Where the panel actually landed. Logged because a panel that opens off
    /// screen and a panel that never opened look identical from a terminal.
    private func report(_ what: String, _ target: NSRect) {
        Log.say("\(what) frame \(Int(target.origin.x)),\(Int(target.origin.y)) "
                   + "\(Int(target.width))x\(Int(target.height))")
        publish(frame: target)
    }

    /// The observed panel, not the requested one. `url` is what the web view
    /// actually holds after redirects; `asked` is what Burse said.
    func publish(frame: NSRect? = nil, load: String? = nil) {
        var row: [String: Any] = [
            "showing": isShowing,
            "size": place.size.rawValue,
            "at": place.anchor.rawValue,
            "url": web.url?.absoluteString ?? "",
        ]
        if let f = frame ?? (isShowing ? self.frame : nil) {
            row["frame"] = ["x": Int(f.origin.x), "y": Int(f.origin.y),
                            "w": Int(f.width), "h": Int(f.height)]
        }
        if let load { row["load"] = load }
        // The look, as measured rather than as intended. A corner radius in
        // the source is a claim; this is what the layer actually carries, and
        // it is the only way to answer "did it round the corners" from a
        // terminal that cannot see the screen.
        row["look"] = [
            "corner": Int((clip.layer?.cornerRadius ?? 0).rounded()),
            "squircle": clip.layer?.cornerCurve == .continuous,
            "glass": glass.material == .hudWindow && !glass.isHidden,
            "shadow": (layer?.shadowOpacity ?? 0) > 0,
            "bar": Int(chrome.frame.height.rounded()),
            "page": ["w": Int(web.frame.width), "h": Int(web.frame.height)],
            "bar_shows": chrome.shown,
        ]
        Reporter.shared.set("panel", row)
    }

    /// How the panel changes shape.
    ///
    /// Chris, 2026-09-02: "make it really easy for him to go full screen and
    /// dynamically size with really great animations." Growing a card into a
    /// whole television is the biggest move this screen makes, and it used to
    /// be an ease-out on the frame: it arrives at the edge and stops dead.
    ///
    /// Two things changed. It is a **spring**, so the panel carries a little
    /// momentum past its destination and settles into it, which is what makes
    /// it read as one object moving rather than a rectangle being replaced.
    /// And it springs the layer's **transform**, not its frame.
    ///
    /// The transform is the part worth understanding. Animating `bounds`
    /// moves the parent and leaves every child at its final size, so nothing
    /// but the shadow would appear to move. A scale carries the whole subtree
    /// with it, the page included, so the panel zooms as one piece. It also
    /// means WebKit reflows exactly ONCE, at the destination, instead of
    /// rewrapping a heavy document on every frame of the way there.
    ///
    /// The frame is set to its destination FIRST and the spring runs on the
    /// presentation underneath it, so the model layer is already exact: an
    /// animation interrupted by the next one cannot leave the panel at a size
    /// it was only passing through, and a click lands where the panel is
    /// going rather than where it currently looks.
    private func animate(to target: NSRect, alpha: CGFloat, from start: NSRect? = nil) {
        let from = start ?? ((isShowing && frame.width > 1 && frame.height > 1)
            ? frame : target)

        // Everything at the destination, in one go and with no animations of
        // its own. `layoutPanel` puts the clip, the glass, the bar, the page
        // and the web view where they belong at this size.
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        frame = target
        needsLayout = true
        layoutSubtreeIfNeeded()
        CATransaction.commit()

        // Reported after the page has been resized, not before. Reporting
        // first meant every measurement named the size the panel was leaving,
        // so the numbers always looked one move out of date.
        report("panel", target)

        guard let layer, target.width > 1, target.height > 1,
              !from.equalTo(target) || alpha != alphaValue else {
            alphaValue = alpha
            return
        }

        // Where the panel has to start from, expressed as a transform about
        // whatever anchor its own layer happens to use. AppKit gives an
        // NSView's layer an anchor of (0, 0); computing it from the anchor
        // rather than assuming that is three lines and cannot be wrong.
        let ap = layer.anchorPoint
        let sx = from.width / target.width
        let sy = from.height / target.height
        let fixedX = target.minX + ap.x * target.width
        let fixedY = target.minY + ap.y * target.height
        let scaledX = fixedX - ap.x * target.width * sx
        let scaledY = fixedY - ap.y * target.height * sy
        var start = CATransform3DMakeScale(sx, sy, 1)
        start = CATransform3DConcat(
            start, CATransform3DMakeTranslation(from.minX - scaledX,
                                                from.minY - scaledY, 0))

        // A nudge and a card-to-fullscreen do not deserve the same spring. A
        // short move is critically damped, so it is quick and does not wobble
        // over a few points of travel; a big one is softened by a tenth,
        // which is enough overshoot to feel like weight and not enough to
        // look like a bounce.
        let width = max(superview?.bounds.width ?? target.width, 1)
        let reach = min(1.0, abs(sx - 1) + abs(sy - 1)
                        + hypot(from.midX - target.midX,
                                from.midY - target.midY) / width)
        let spring = CASpringAnimation(keyPath: "transform")
        spring.mass = 1
        spring.stiffness = 320 - 150 * reach
        spring.damping = 2 * sqrt(spring.stiffness) * (1 - 0.10 * reach)
        spring.fromValue = NSValue(caTransform3D: start)
        spring.toValue = NSValue(caTransform3D: CATransform3DIdentity)
        spring.duration = spring.settlingDuration
        layer.transform = CATransform3DIdentity
        layer.add(spring, forKey: "transform")

        // The fade rides the spring's own length, so a panel that appears
        // does not finish arriving before it finishes becoming visible.
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = min(0.34, spring.settlingDuration)
            ctx.timingFunction = CAMediaTimingFunction(name: .easeOut)
            animator().alphaValue = alpha
        }
    }
}


/// A link that wants a new window gets this one instead.
///
/// There is one panel and no tabs. Without this, a `target="_blank"` link
/// (every advert on YouTube, half the links on Amazon) was clicked, reported
/// as clicked, and nothing happened: WebKit asked for a window to put it in,
/// nobody answered, and the navigation was dropped on the floor.
extension BrowserPanel: WKUIDelegate {
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction,
                 windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigationAction.request.url {
            Log.say("panel keeps a new-window link here: \(url.host ?? "?")")
            webView.load(navigationAction.request)
        }
        return nil
    }

    /// A page must never block the appliance with a dialog. Answered without
    /// showing anything, the way a dismissed sheet would be.
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping @MainActor @Sendable () -> Void) {
        Log.say("panel swallowed an alert: \(message.prefix(80))")
        completionHandler()
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping @MainActor @Sendable (Bool) -> Void) {
        Log.say("panel declined a confirm: \(message.prefix(80))")
        completionHandler(false)
    }

    /// The camera and the microphone: Teams only, and only once the
    /// recorder has let go of the camera (Calls.swift).
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping @MainActor @Sendable (WKPermissionDecision) -> Void) {
        calls.decide(origin: origin, type: type, decisionHandler)
    }
}

/// Load outcomes, in the log. A site that refuses, times out, or returns
/// nothing is the single most likely failure here, and it is invisible from a
/// terminal without this.
extension BrowserPanel: WKNavigationDelegate {
    /// The page has started to arrive: from here the site's own picture
    /// replaces the black one. Logged with how long it took, because
    /// "panel loaded" comes only when the whole page is in, which Netflix
    /// reaches minutes later or never.
    func webView(_ view: WKWebView, didCommit nav: WKNavigation!) {
        guard let host = view.url?.host else { return }   // the empty page on hide
        revealSoon()
        uncoverWhenDrawn()
        if let w = wanted {
            Log.say("panel started \(host) in \(Int(Date().timeIntervalSince(w.at) * 1000)) ms"
                    + (w.again ? " (second try)" : ""))
        }
        wanted = nil
    }

    func webView(_ view: WKWebView, didFinish nav: WKNavigation!) {
        guard let host = view.url?.host else { return }   // the empty page on hide
        revealNow()
        uncoverPage()
        Log.say("panel loaded \(host)")
        publish(load: "ok")
        // The bar says where he is. Written from the page's own title, which
        // is untrusted text like everything else a page says, so it is set as
        // a string on a label and never anywhere it could be read as markup.
        let shown = host.hasPrefix("www.") ? String(host.dropFirst(4)) : host
        view.evaluateJavaScript("document.title") { [weak self] value, _ in
            MainActor.assumeIsolated {
                let raw = (value as? String) ?? ""
                self?.chrome.show(title: String(raw.prefix(90)), host: shown)
                // Again, now the bar has its words. The first publish happens
                // when the page finishes loading, which is before this comes
                // back, so without it every report named the previous page.
                self?.publish()
            }
        }
        // A page is not readable the instant it says it finished: the text
        // that matters is often still being written by its own scripts.
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { [weak self] in
            self?.report(by: "load")
        }
    }

    func webView(_ view: WKWebView, didFail nav: WKNavigation!, withError error: Error) {
        Log.say("panel failed: \(error.localizedDescription)")
        uncoverPage()
        publish(load: "failed: \(error.localizedDescription)")
    }

    func webView(_ view: WKWebView, didFailProvisionalNavigation nav: WKNavigation!,
                 withError error: Error) {
        Log.say("panel could not start: \(error.localizedDescription)")
        uncoverPage()
        publish(load: "refused: \(error.localizedDescription)")
    }

    /// WebKit reclaims content processes under memory pressure, and a panel
    /// that lost one is a blank glass rectangle still reporting "shows: true".
    func webViewWebContentProcessDidTerminate(_ view: WKWebView) {
        guard isShowing, let url = view.url, url.host != nil else {
            Log.say("panel web process died while hidden; nothing to restore")
            return
        }
        Log.say("panel web process died; reloading \(url.host ?? "")")
        publish(load: "process died; reloading")
        view.load(URLRequest(url: url))
    }
}
