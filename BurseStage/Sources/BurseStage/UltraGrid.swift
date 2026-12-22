import AppKit
import WebKit

/// Ultra scroll: one to ten TikTok or Reels feeds side by side.
///
/// Chris, 2026-10-02: start with one TikTok or one Reels page and go all the
/// way up to ten. Both sites refuse to load inside another page, so each feed
/// is a web view of its own, laid out in a grid over the stage. The feeds
/// share the panel's sign-ins (the default data store), so signing in to
/// TikTok once in the ordinary panel signs in every feed.
///
/// Every feed plays its own sound, all at once, by Chris's choice. The
/// remote moves one feed or all of them to the next video with the arrow
/// keys, which both sites take as "next" and "previous".
///
/// Every page stays one size, `page`, for as long as it is up. A feed that
/// is added or taken away only moves and scales the pictures of the others,
/// which the graphics chip does for nothing. The first version resized every
/// web view instead, so each added Reel made Instagram lay out every page
/// again and restart every video: that was the lag Chris saw (2026-10-02).
///
/// Chris, 2026-10-25: "the whole entire thing is not cropped properly, i
/// just want to see the video only", "when i add reels or toks it takes too
/// long, i want to make it instant", and "when i add multiple they all lag
/// and start on the same one". So, since then:
///
/// - **Only the video shows.** tvos/ultra.js, run in each feed twice a
///   second, says where the video sits in the page. The feed's holder shows
///   that box and nothing else, the way a scroll view zooms. A sheet over
///   the page (comments, a sign-in) shows the whole page, so it can be read.
/// - **An added feed is there at once.** Up to three spare feeds wait loaded,
///   with their sound held back (`setAllMediaPlaybackSuspended`). A tap on
///   + brings a spare on screen and plays it, in well under a second. A feed
///   taken away waits as a spare, so - then + puts it back where it was.
/// - **No two feeds play the same video.** Each feed says which video it is
///   on. A feed that lands on a video another feed showed first moves on to
///   the next one, a few times at most. On 2026-10-25 four fresh TikTok
///   feeds all opened on the same video at the same second.
@MainActor
final class UltraGrid: NSView, WKNavigationDelegate {
    /// One feed: its page and the holder that places it on the screen.
    private final class Feed {
        let web: WKWebView
        let holder: NSView
        let born = Date()
        /// The video's box in the page (from the top left), once two readings
        /// in a row agree, so a video in the middle of a swipe is not taken.
        var crop: NSRect?
        var lastRead: NSRect?
        /// A sheet is over the page, so the whole page shows.
        var open = false
        var video = ""
        /// Where the video is and whether it plays, as last read.
        var at: Double?
        var playing = false
        var dropped = 0
        var frames = 0
        var skips = 0
        var skippedAt = Date.distantPast
        var backAt = Date.distantPast
        var reading = false
        var spare = false
        init(web: WKWebView, holder: NSView) { self.web = web; self.holder = holder }
    }

    private var feeds: [Feed] = []
    private var spares: [Feed] = []
    private var src: URL?
    /// tvos/ultra.js, handed over by the bridge with each grid.
    private var script = ""
    /// Which feed showed each video first.
    private var owner: [String: ObjectIdentifier] = [:]
    private var ticker: Timer?
    private var sparing: DispatchWorkItem?
    private let world = WKContentWorld.world(name: "jarvis-ultra")
    /// The size every feed page lays out at: a full height 9:16 column, the
    /// shape of the grid's cells. TikTok still gives its desktop page here,
    /// with the video 430 by 765 (measured 2026-10-25). The living room
    /// uses the same size (livingroom/browser.mjs ULTRA_PAGE).
    static let page = NSSize(width: 608, height: 1080)
    /// Spares wait loaded; never more web views than eleven in all. Three,
    /// because he taps + three or four times in a row (2026-10-10, 1 to 4
    /// in 1.2 seconds), and with two the fourth feed loaded from nothing.
    private static let spareMost = 3
    private static let viewMost = 11

    var isShowing: Bool { !feeds.isEmpty }

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.backgroundColor = NSColor.black.cgColor
        isHidden = true
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    /// Show `count` feeds of `url`. Feeds already up stay where they are, on
    /// the video they are playing. A new one is a spare when there is one,
    /// and loads only when there is not. A different site starts again.
    func show(url: URL, count: Int, script: String = "") {
        if !script.isEmpty { self.script = script }
        let n = max(1, min(10, count))
        let fresh = src != url || feeds.isEmpty
        if src != url { hide(); src = url }
        while feeds.count > n { retire(feeds.removeLast()) }
        while feeds.count < n {
            let feed: Feed
            if let i = spares.firstIndex(where: { $0.crop != nil }) ?? spares.indices.first {
                feed = spares.remove(at: i)
            } else {
                feed = make(url)
            }
            feeds.append(feed)
            bringOn(feed)
        }
        isHidden = false
        place(animated: true)
        if ticker == nil {
            let t = Timer(timeInterval: 0.5, repeats: true) { _ in
                MainActor.assumeIsolated { [weak self] in self?.tick() }
            }
            RunLoop.main.add(t, forMode: .common)
            ticker = t
        }
        // The first feed loads alone; after that a used spare is replaced soon.
        spareSoon(after: fresh ? 1.2 : 0.5)
        Log.say("ultra: \(feeds.count) feed(s) of \(url.host ?? "?"), \(spares.count) spare")
    }

    func hide() {
        sparing?.cancel()
        ticker?.invalidate()
        ticker = nil
        for feed in feeds + spares { destroy(feed) }
        feeds = []
        spares = []
        owner = [:]
        src = nil
        isHidden = true
        Reporter.shared.set("ultra", nil)
    }

    // MARK: feeds coming and going

    private func make(_ url: URL, spare: Bool = false) -> Feed {
        let web = Self.makeWeb()
        web.navigationDelegate = self
        web.frame = NSRect(origin: .zero, size: Self.page)
        let holder = NSView(frame: NSRect(x: 0, y: 0, width: Self.page.width / 4, height: Self.page.height / 4))
        holder.wantsLayer = true
        holder.clipsToBounds = true
        holder.bounds = NSRect(origin: .zero, size: Self.page)
        holder.addSubview(web)
        // A new feed shows once its video is there, not as a blank page.
        holder.alphaValue = 0
        addSubview(holder, positioned: .below, relativeTo: nil)
        let feed = Feed(web: web, holder: holder)
        feed.spare = spare
        if spare {
            // Held back before the page starts, so no sound ever leaks.
            web.setAllMediaPlaybackSuspended(true) { web.load(URLRequest(url: url)) }
        } else {
            web.load(URLRequest(url: url))
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 6) { [weak self, weak web] in
            MainActor.assumeIsolated {
                guard let self, let web, let f = self.feeds.first(where: { $0.web === web }) else { return }
                self.reveal(f)
            }
        }
        return feed
    }

    /// A spare comes on screen: its sound back, its video playing.
    private func bringOn(_ feed: Feed) {
        addSubview(feed.holder, positioned: .above, relativeTo: nil)
        guard feed.spare else { return }
        feed.spare = false
        feed.web.setAllMediaPlaybackSuspended(false) { [weak self, weak feed] in
            MainActor.assumeIsolated {
                guard let self, let feed else { return }
                self.call(feed, "go")
                if feed.crop != nil || feed.open { self.reveal(feed) }
            }
        }
        // A spare whose page never found its video still shows, as a new
        // feed does after 6 seconds.
        DispatchQueue.main.asyncAfter(deadline: .now() + 4) { [weak self, weak feed] in
            MainActor.assumeIsolated {
                guard let self, let feed, self.feeds.contains(where: { $0 === feed }) else { return }
                self.reveal(feed)
            }
        }
    }

    /// A feed taken away waits as a spare when there is room, so + brings
    /// it back at once, on the video it was showing.
    private func retire(_ feed: Feed) {
        guard spares.count < Self.spareMost, src != nil else { return destroy(feed) }
        feed.spare = true
        feed.web.setAllMediaPlaybackSuspended(true) {}
        feed.holder.alphaValue = 0
        addSubview(feed.holder, positioned: .below, relativeTo: nil)
        spares.insert(feed, at: 0)
    }

    private func destroy(_ feed: Feed) {
        // A blank page first, so its sound stops at once.
        feed.web.loadHTMLString("", baseURL: nil)
        feed.web.navigationDelegate = nil
        feed.holder.removeFromSuperview()
    }

    /// Keep the spares topped up, one new page at a time, so a page loading
    /// never lands on top of another.
    private func spareSoon(after s: TimeInterval) {
        sparing?.cancel()
        let work = DispatchWorkItem { [weak self] in
            MainActor.assumeIsolated {
                guard let self, let src = self.src, !self.feeds.isEmpty else { return }
                let want = max(0, min(Self.spareMost, Self.viewMost - self.feeds.count))
                while self.spares.count > want { self.destroy(self.spares.removeLast()) }
                guard self.spares.count < want else { return }
                self.spares.append(self.make(src, spare: true))
                self.spareSoon(after: 1.0)
            }
        }
        sparing = work
        DispatchQueue.main.asyncAfter(deadline: .now() + s, execute: work)
    }

    func webView(_ view: WKWebView, didFinish nav: WKNavigation!) {
        // With no ultra.js (an old bridge), a beat after the page says it
        // finished, so its first video frame is there too.
        guard script.isEmpty else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { [weak self, weak view] in
            MainActor.assumeIsolated {
                guard let self, let view, let f = self.feeds.first(where: { $0.web === view }) else { return }
                self.reveal(f)
            }
        }
    }

    private func reveal(_ feed: Feed) {
        guard !feed.spare, feed.holder.alphaValue < 1 else { return }
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.3
            feed.holder.animator().alphaValue = 1
        }
    }

    // MARK: reading each feed

    private func call(_ feed: Feed, _ verb: String) {
        // A reading still on its way is skipped; "go" never is.
        guard !script.isEmpty, verb == "go" || !feed.reading else { return }
        feed.reading = true
        let js = "(\n\(script)\n)(\(BrowserPanel.quoted(verb)), \(Config.quietPages))"
        feed.web.evaluateJavaScript(js, in: nil, in: world) { [weak self, weak feed] result in
            MainActor.assumeIsolated {
                guard let self, let feed else { return }
                feed.reading = false
                if case .success(let value) = result, let d = value as? [String: Any] { self.read(feed, d) }
            }
        }
    }

    private func tick() {
        for feed in feeds + spares { call(feed, "tick") }
        report()
    }

    /// What each feed shows, as read, for /stage/report: its video, the box
    /// of the page on screen, and whether it is on screen yet.
    private func report() {
        func row(_ f: Feed) -> [String: Any] {
            let c = f.crop.map { [$0.minX, $0.minY, $0.width, $0.height].map { Int($0) } }
            return ["video": f.video, "crop": c as Any, "open": f.open, "t": f.at as Any, "playing": f.playing,
                    "dropped": f.dropped, "frames": f.frames,
                    "shown": f.holder.alphaValue >= 1, "skips": f.skips,
                    "age": Int(Date().timeIntervalSince(f.born))]
        }
        Reporter.shared.set("ultra", feeds.isEmpty ? nil
            : ["feeds": feeds.map(row), "spares": spares.map(row), "script": !script.isEmpty])
    }

    private func read(_ feed: Feed, _ d: [String: Any]) {
        guard feeds.contains(where: { $0 === feed }) || spares.contains(where: { $0 === feed }) else { return }
        var moved = false
        let open = d["open"] as? Bool ?? false
        if open != feed.open { feed.open = open; moved = true }
        if let r = d["rect"] as? [NSNumber], r.count == 4 {
            let rect = NSRect(x: r[0].doubleValue, y: r[1].doubleValue,
                              width: r[2].doubleValue, height: r[3].doubleValue)
            let whole = NSRect(origin: .zero, size: Self.page).insetBy(dx: -1, dy: -1)
            if rect.width > 100, rect.height > 100, whole.contains(rect),
               let last = feed.lastRead, Self.same(last, rect),
               feed.crop.map({ !Self.same($0, rect) }) ?? true {
                feed.crop = rect
                moved = true
            }
            feed.lastRead = rect
        }
        feed.at = (d["t"] as? NSNumber)?.doubleValue
        feed.playing = d["playing"] as? Bool ?? false
        feed.dropped = (d["dropped"] as? NSNumber)?.intValue ?? 0
        feed.frames = (d["frames"] as? NSNumber)?.intValue ?? 0
        follow(feed, video: d["id"] as? String ?? "")
        if moved && !feed.spare { place(animated: false) }
        if feed.crop != nil || feed.open { reveal(feed) }
    }

    private static func same(_ a: NSRect, _ b: NSRect) -> Bool {
        abs(a.minX - b.minX) < 3 && abs(a.minY - b.minY) < 3
            && abs(a.width - b.width) < 3 && abs(a.height - b.height) < 3
    }

    /// No two feeds on the same video: a feed on a video that another feed
    /// showed first moves on. Not straight after a press of "previous" on
    /// it (that video is wanted), and six times at most in a row.
    private func follow(_ feed: Feed, video: String) {
        guard !video.isEmpty else { return }
        let me = ObjectIdentifier(feed)
        if video != feed.video {
            feed.video = video
            if owner[video] == nil || owner[video] == me { feed.skips = 0 }
        }
        guard let first = owner[video], first != me else {
            owner[video] = me
            return
        }
        let now = Date()
        guard now.timeIntervalSince(feed.backAt) > 4, feed.skips < 6,
              now.timeIntervalSince(feed.skippedAt) > 1.2 else { return }
        feed.skips += 1
        feed.skippedAt = now
        if feed.skips == 1, let n = feeds.firstIndex(where: { $0 === feed }) {
            Log.say("ultra: feed \(n + 1) was on the video another feed showed, moved it on")
        }
        key(feed.web, "next")
    }

    // MARK: the grid

    /// The rows and columns that make each 9:16 video the widest. Ten feeds
    /// on a 16:9 screen is two rows of five, and four is one row of four.
    static func grid(_ n: Int, in size: CGSize) -> (rows: Int, cols: Int) {
        var best = (rows: 1, cols: max(1, n))
        var widest: CGFloat = 0
        for rows in 1...3 {
            let cols = Int((Double(n) / Double(rows)).rounded(.up))
            if (rows - 1) * cols >= n { continue }
            let w = size.width / CGFloat(cols), h = size.height / CGFloat(rows)
            let video = min(w, h * 9 / 16)
            if video > widest + 0.5 { best = (rows, cols); widest = video }
        }
        return best
    }

    /// What of a feed's page shows: the video's box, or the whole page while
    /// a sheet is over it or before the video is found. From the top left.
    private static func shown(_ feed: Feed) -> NSRect {
        (feed.open ? nil : feed.crop) ?? NSRect(origin: .zero, size: page)
    }

    /// Where each feed goes: its cell in the grid, then what shows of its
    /// page, shrunk to fit the cell and centred in it.
    private func place(animated: Bool) {
        guard !feeds.isEmpty, bounds.width > 1 else { return }
        let g = Self.grid(feeds.count, in: bounds.size)
        let w = bounds.width / CGFloat(g.cols), h = bounds.height / CGFloat(g.rows)
        for (i, feed) in feeds.enumerated() {
            let row = i / g.cols, col = i % g.cols
            // A short last row sits in the middle, not against the left edge.
            let inRow = row == g.rows - 1 ? feeds.count - row * g.cols : g.cols
            let x0 = (bounds.width - CGFloat(inRow) * w) / 2
            let cell = NSRect(x: x0 + CGFloat(col) * w,
                              y: bounds.height - CGFloat(row + 1) * h, width: w, height: h)
            let show = Self.shown(feed)
            let scale = min(w / show.width, h / show.height)
            let size = NSSize(width: show.width * scale, height: show.height * scale)
            let target = NSRect(x: cell.midX - size.width / 2, y: cell.midY - size.height / 2,
                                width: size.width, height: size.height).integral
            // The holder's own coordinates are the shown box of the page (the
            // page's top is at the holder's 1080, as AppKit counts up).
            let inside = NSRect(x: show.minX, y: Self.page.height - show.maxY,
                                width: show.width, height: show.height)
            move(feed.holder, to: target, showing: inside, animated: animated && feed.holder.alphaValue > 0)
        }
    }

    /// The holder goes to `target` at once, so the model is always exact, and
    /// the page inside is drawn scaled to fit without ever changing its size.
    /// The way there is a spring on the holder's transform, the same one the
    /// browser panel uses, so feeds glide to their new places.
    private func move(_ holder: NSView, to target: NSRect, showing inside: NSRect, animated: Bool) {
        let from = holder.frame
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        holder.frame = target
        // The holder's own coordinates are a box of the page, so AppKit draws
        // its contents scaled, the way a scroll view zooms. WebKit still sees
        // the page as on screen and paints it; a plain layer scale on a
        // small holder left WebKit painting only the corner it thought was
        // on screen.
        holder.bounds = inside
        CATransaction.commit()
        guard animated, let layer = holder.layer, from.width > 1, !from.equalTo(target) else { return }
        let ap = layer.anchorPoint
        let sx = from.width / target.width, sy = from.height / target.height
        let fixedX = target.minX + ap.x * target.width, fixedY = target.minY + ap.y * target.height
        var start = CATransform3DMakeScale(sx, sy, 1)
        start = CATransform3DConcat(start, CATransform3DMakeTranslation(
            from.minX - (fixedX - ap.x * target.width * sx),
            from.minY - (fixedY - ap.y * target.height * sy), 0))
        let spring = CASpringAnimation(keyPath: "transform")
        spring.mass = 1
        spring.stiffness = 260
        spring.damping = 2 * sqrt(spring.stiffness)
        spring.fromValue = NSValue(caTransform3D: start)
        spring.toValue = NSValue(caTransform3D: CATransform3DIdentity)
        spring.duration = spring.settlingDuration
        layer.transform = CATransform3DIdentity
        layer.add(spring, forKey: "transform")
    }

    override func layout() {
        super.layout()
        place(animated: false)
    }

    // MARK: the remote

    /// A real arrow key to one page: both sites take Down as the next video.
    private func key(_ view: WKWebView, _ way: String) {
        guard let win = window else { return }
        let (code, chars): (UInt16, String) = way == "prev"
            ? (126, "\u{F700}") : (125, "\u{F701}")
        win.makeFirstResponder(view)
        let now = ProcessInfo.processInfo.systemUptime
        if let down = NSEvent.keyEvent(
               with: .keyDown, location: .zero, modifierFlags: [], timestamp: now,
               windowNumber: win.windowNumber, context: nil, characters: chars,
               charactersIgnoringModifiers: chars, isARepeat: false, keyCode: code),
           let up = NSEvent.keyEvent(
               with: .keyUp, location: .zero, modifierFlags: [], timestamp: now + 0.02,
               windowNumber: win.windowNumber, context: nil, characters: chars,
               charactersIgnoringModifiers: chars, isARepeat: false, keyCode: code) {
            view.keyDown(with: down)
            view.keyUp(with: up)
        }
    }

    /// Next or previous video, on one feed (1 to 10) or on all of them.
    /// One feed at a time, because a key goes to the view that has focus and
    /// the focus has to settle before the next press.
    func press(_ way: String, feed: Int?) {
        let targets: [Feed]
        if let feed {
            guard feeds.indices.contains(feed - 1) else { return }
            targets = [feeds[feed - 1]]
        } else {
            targets = feeds
        }
        let now = Date()
        for f in targets {
            f.skips = 0
            if way == "prev" { f.backAt = now }
        }
        func next(_ i: Int) {
            guard i < targets.count else { return }
            key(targets[i].web, way)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.04) {
                MainActor.assumeIsolated { next(i + 1) }
            }
        }
        next(0)
    }

    /// Like, comments, save or pause (tvos/feed.js, `script`) on one feed or
    /// all of them. Answers on /stage/act-result with the first feed's own
    /// words, and "on 3 feeds" when there were more.
    func run(_ script: String, feed: Int?, id: Int) {
        let targets: [WKWebView]
        if let feed {
            targets = feeds.indices.contains(feed - 1) ? [feeds[feed - 1].web] : []
        } else {
            targets = feeds.map(\.web)
        }
        guard !script.isEmpty, !targets.isEmpty else {
            return Home.post("/stage/act-result", ["id": id, "ok": false, "why": "There is no such feed."])
        }
        var said: [[String: Any]] = []
        var left = targets.count
        for view in targets {
            view.evaluateJavaScript(script) { value, _ in
                MainActor.assumeIsolated {
                    said.append(value as? [String: Any] ?? ["ok": false, "why": "The page did not answer."])
                    left -= 1
                    guard left == 0 else { return }
                    let good = said.filter { ($0["ok"] as? Bool) == true }
                    guard let first = good.first else {
                        let why = (said.first?["why"] as? String) ?? "The page did not answer."
                        return Home.post("/stage/act-result", ["id": id, "ok": false,
                                                               "why": why.prefix(1).uppercased() + why.dropFirst() + "."])
                    }
                    var say = (first["say"] as? String) ?? "Done"
                    if targets.count > 1 { say += " on \(good.count) feeds" }
                    Home.post("/stage/act-result", ["id": id, "ok": true, "say": say])
                }
            }
        }
    }

    /// The feeds drawn where they sit, for the stage's photograph of itself:
    /// each one only the part of its page that shows.
    func snapshot(_ done: @escaping ([(NSRect, NSImage)]) -> Void) {
        guard !isHidden, !feeds.isEmpty else { return done([]) }
        var out: [(NSRect, NSImage)] = []
        var left = feeds.count
        for feed in feeds {
            let rect = feed.holder.frame
            let cfg = WKSnapshotConfiguration()
            cfg.rect = Self.shown(feed)
            feed.web.takeSnapshot(with: cfg) { image, _ in
                MainActor.assumeIsolated {
                    if let image { out.append((rect, image)) }
                    left -= 1
                    if left == 0 { done(out) }
                }
            }
        }
    }

    // MARK: one page

    /// Sites mute a video that starts without a tap. Every feed plays its
    /// sound, so this turns it back on whenever a site mutes one.
    private static let unmute = WKUserScript(source: """
      setInterval(function () {
        document.querySelectorAll('video').forEach(function (v) {
          if (v.muted && !v.paused) v.muted = false;
        });
      }, 1000);
      """, injectionTime: .atDocumentEnd, forMainFrameOnly: true)

    /// A test on a laptop (BURSE_QUIET=1): every video muted, as in the panel.
    private static let quiet = WKUserScript(source: """
      setInterval(function () {
        document.querySelectorAll('video,audio').forEach(function (m) { if (!m.muted) m.muted = true; });
      }, 200);
      """, injectionTime: .atDocumentStart, forMainFrameOnly: false)

    private static func makeWeb() -> WKWebView {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .default()   // the panel's sign-ins
        cfg.applicationNameForUserAgent = BrowserPanel.safariAgentSuffix()
        cfg.mediaTypesRequiringUserActionForPlayback = []
        cfg.userContentController.addUserScript(Config.quietPages ? quiet : unmute)
        let view = WKWebView(frame: .zero, configuration: cfg)
        view.setValue(false, forKey: "drawsBackground")
        HiddenRun.prepare(view)
        let seen = Selector(("_setWindowOcclusionDetectionEnabled:"))
        if Config.alwaysVisible, view.responds(to: seen) {
            typealias Set = @convention(c) (AnyObject, Selector, Bool) -> Void
            unsafeBitCast(view.method(for: seen), to: Set.self)(view, seen, false)
        }
        return view
    }
}
