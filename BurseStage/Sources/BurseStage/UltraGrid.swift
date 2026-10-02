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
@MainActor
final class UltraGrid: NSView, WKNavigationDelegate {
    private(set) var feeds: [WKWebView] = []
    /// One holder per feed. It is the size the feed takes on the screen; the
    /// page inside keeps `page` and is drawn scaled down to fit.
    private var holders: [NSView] = []
    private var src: URL?
    /// The size every feed page lays out at: a full height 9:16 column, the
    /// shape of the grid's cells. TikTok still gives its desktop page here,
    /// with the video about 440 wide (measured 2026-10-02). The living room
    /// uses the same size (livingroom/browser.mjs ULTRA_PAGE).
    static let page = NSSize(width: 608, height: 1080)

    var isShowing: Bool { !feeds.isEmpty }

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.backgroundColor = NSColor.black.cgColor
        isHidden = true
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    /// Show `count` feeds of `url`. Feeds already up stay where they are, on
    /// the video they are playing; only the new ones load. A different site
    /// starts the grid again.
    func show(url: URL, count: Int) {
        let n = max(1, min(10, count))
        if src != url { hide(); src = url }
        while feeds.count > n { drop(at: feeds.count - 1) }
        while feeds.count < n {
            let feed = Self.makeFeed()
            feed.navigationDelegate = self
            feed.frame = NSRect(origin: .zero, size: Self.page)
            let holder = NSView(frame: .zero)
            holder.wantsLayer = true
            holder.addSubview(feed)
            // A new feed shows once its page has drawn, not as a blank
            // rectangle while Instagram loads (see didFinish).
            holder.alphaValue = 0
            addSubview(holder)
            feeds.append(feed)
            holders.append(holder)
            feed.load(URLRequest(url: url))
            DispatchQueue.main.asyncAfter(deadline: .now() + 4) { [weak holder] in
                MainActor.assumeIsolated { Self.reveal(holder) }
            }
        }
        isHidden = false
        place(animated: true)
        Log.say("ultra: \(feeds.count) feed(s) of \(url.host ?? "?")")
    }

    func hide() {
        while !feeds.isEmpty { drop(at: feeds.count - 1) }
        src = nil
        isHidden = true
    }

    private func drop(at i: Int) {
        let feed = feeds.remove(at: i), holder = holders.remove(at: i)
        // A blank page first, so its sound stops at once.
        feed.loadHTMLString("", baseURL: nil)
        feed.navigationDelegate = nil
        holder.removeFromSuperview()
    }

    override func layout() {
        super.layout()
        place(animated: false)
    }

    func webView(_ view: WKWebView, didFinish nav: WKNavigation!) {
        // A beat after the page says it finished, so its first video frame
        // is there too.
        let holder = view.superview
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { [weak holder] in
            MainActor.assumeIsolated { Self.reveal(holder) }
        }
    }

    private static func reveal(_ holder: NSView?) {
        guard let holder, holder.alphaValue < 1 else { return }
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.3
            holder.animator().alphaValue = 1
        }
    }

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

    /// Where each feed goes: its cell in the grid, then the page's own
    /// shape shrunk to fit the cell and centred in it.
    private func place(animated: Bool) {
        guard !feeds.isEmpty, bounds.width > 1 else { return }
        let g = Self.grid(feeds.count, in: bounds.size)
        let w = bounds.width / CGFloat(g.cols), h = bounds.height / CGFloat(g.rows)
        let page = Self.page
        let scale = min(w / page.width, h / page.height)
        let size = NSSize(width: page.width * scale, height: page.height * scale)
        for (i, holder) in holders.enumerated() {
            let row = i / g.cols, col = i % g.cols
            // A short last row sits in the middle, not against the left edge.
            let inRow = row == g.rows - 1 ? holders.count - row * g.cols : g.cols
            let x0 = (bounds.width - CGFloat(inRow) * w) / 2
            let cell = NSRect(x: x0 + CGFloat(col) * w,
                              y: bounds.height - CGFloat(row + 1) * h, width: w, height: h)
            let target = NSRect(x: cell.midX - size.width / 2, y: cell.midY - size.height / 2,
                                width: size.width, height: size.height).integral
            move(holder, to: target, animated: animated && holder.alphaValue > 0)
        }
    }

    /// The holder goes to `target` at once, so the model is always exact, and
    /// the page inside is drawn scaled to fit without ever changing its size.
    /// The way there is a spring on the holder's transform, the same one the
    /// browser panel uses, so feeds glide to their new places.
    private func move(_ holder: NSView, to target: NSRect, animated: Bool) {
        let from = holder.frame
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        holder.frame = target
        // The holder's own coordinates stay page sized, so AppKit draws its
        // contents scaled, the way a scroll view zooms. WebKit still sees the
        // whole page as visible and paints all of it; a plain layer scale on
        // a small holder left WebKit painting only the corner it thought was
        // on screen.
        holder.bounds = NSRect(origin: .zero, size: Self.page)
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

    /// Next or previous video, on one feed (1 to 10) or on all of them.
    /// A real arrow key, one feed at a time, because a key goes to the view
    /// that has focus and the focus has to settle before the next press.
    func press(_ way: String, feed: Int?) {
        guard let win = window else { return }
        let targets: [WKWebView]
        if let feed {
            guard (1...feeds.count).contains(feed) else { return }
            targets = [feeds[feed - 1]]
        } else {
            targets = feeds
        }
        let (code, chars): (UInt16, String) = way == "prev"
            ? (126, "\u{F700}") : (125, "\u{F701}")
        func next(_ i: Int) {
            guard i < targets.count else { return }
            let view = targets[i]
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
            targets = feeds.indices.contains(feed - 1) ? [feeds[feed - 1]] : []
        } else {
            targets = feeds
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

    /// The feeds drawn where they sit, for the stage's photograph of itself.
    func snapshot(_ done: @escaping ([(NSRect, NSImage)]) -> Void) {
        guard !isHidden, !feeds.isEmpty else { return done([]) }
        var out: [(NSRect, NSImage)] = []
        var left = feeds.count
        for (feed, holder) in zip(feeds, holders) {
            let rect = holder.frame
            feed.takeSnapshot(with: nil) { image, _ in
                MainActor.assumeIsolated {
                    if let image { out.append((rect, image)) }
                    left -= 1
                    if left == 0 { done(out) }
                }
            }
        }
    }

    // MARK: one feed

    /// Sites mute a video that starts without a tap. Every feed plays its
    /// sound, so this turns it back on whenever a site mutes one.
    private static let unmute = WKUserScript(source: """
      setInterval(function () {
        document.querySelectorAll('video').forEach(function (v) {
          if (v.muted && !v.paused) v.muted = false;
        });
      }, 1000);
      """, injectionTime: .atDocumentEnd, forMainFrameOnly: true)

    private static func makeFeed() -> WKWebView {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .default()   // the panel's sign-ins
        cfg.applicationNameForUserAgent = BrowserPanel.safariAgentSuffix()
        cfg.mediaTypesRequiringUserActionForPlayback = []
        cfg.userContentController.addUserScript(unmute)
        let view = WKWebView(frame: .zero, configuration: cfg)
        view.setValue(false, forKey: "drawsBackground")
        return view
    }
}
