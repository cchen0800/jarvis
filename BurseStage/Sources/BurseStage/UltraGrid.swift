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
@MainActor
final class UltraGrid: NSView {
    private(set) var feeds: [WKWebView] = []
    private var src: URL?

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
        while feeds.count > n { drop(feeds.removeLast()) }
        while feeds.count < n {
            let feed = Self.makeFeed()
            addSubview(feed)
            feeds.append(feed)
            feed.load(URLRequest(url: url))
        }
        isHidden = false
        place()
        Log.say("ultra: \(feeds.count) feed(s) of \(url.host ?? "?")")
    }

    func hide() {
        for feed in feeds { drop(feed) }
        feeds = []
        src = nil
        isHidden = true
    }

    private func drop(_ feed: WKWebView) {
        // A blank page first, so its sound stops at once.
        feed.loadHTMLString("", baseURL: nil)
        feed.removeFromSuperview()
    }

    override func layout() {
        super.layout()
        place()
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

    private func place() {
        guard !feeds.isEmpty, bounds.width > 1 else { return }
        let g = Self.grid(feeds.count, in: bounds.size)
        let w = bounds.width / CGFloat(g.cols), h = bounds.height / CGFloat(g.rows)
        for (i, feed) in feeds.enumerated() {
            let row = i / g.cols, col = i % g.cols
            // A short last row sits in the middle, not against the left edge.
            let inRow = row == g.rows - 1 ? feeds.count - row * g.cols : g.cols
            let x0 = (bounds.width - CGFloat(inRow) * w) / 2
            feed.frame = NSRect(x: x0 + CGFloat(col) * w,
                                y: bounds.height - CGFloat(row + 1) * h,
                                width: w, height: h)
            // Each site lays out as if on a full height screen, then shrinks
            // to fit. A small window gets the phone page, which asks for the
            // app instead of playing.
            feed.pageZoom = max(0.4, min(1.0, h / 1000))
        }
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

    /// The feeds drawn where they sit, for the stage's photograph of itself.
    func snapshot(_ done: @escaping ([(NSRect, NSImage)]) -> Void) {
        guard !isHidden, !feeds.isEmpty else { return done([]) }
        var out: [(NSRect, NSImage)] = []
        var left = feeds.count
        for feed in feeds {
            let rect = feed.frame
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
