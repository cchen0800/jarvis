import AppKit
import WebKit

// A WKWebView set up like BurseStage's browser panel, to try a real site the
// way the bedroom TV runs it, on this laptop, with no TV involved. It uses
// the TV app's own full screen script (PageFullscreen.swift) and the repo's
// video script (tvos/media.js). Steps come from a JSON file; each step
// prints one JSON line. A small window opens and closes by itself.
//
//   swiftc -O tools/panel_probe/main.swift \
//       BurseStage/Sources/BurseStage/PageFullscreen.swift -o /tmp/panel_probe
//   /tmp/panel_probe <url> <steps.json> <outdir> tvos/media.js
//
//   /tmp/panel_probe "https://www.youtube.com/" tools/panel_probe/youtube-full-screen.json /tmp/shots tvos/media.js
//   /tmp/panel_probe "https://www.youtube.com/watch?v=aqz-KE-bpKQ" tools/panel_probe/youtube-playback.json /tmp/shots tvos/media.js
//   /tmp/panel_probe "https://www.youtube.com/watch?v=jNQXAC9IVRw" tools/panel_probe/youtube-captions.json /tmp/shots tvos/media.js
//
// Steps: {"wait": s}, {"load": url}, {"until": js, "timeout": s}, {"js": js},
// {"measure": name}, {"media": verb, "arg": {}}, {"shot": name},
// {"click": [fx, fy]}, {"dblclick": [fx, fy]}, {"move": [fx, fy]}, {"key": "f"}
// (also "left", "right", "up", "down", "enter"), and
// {"define": "tvos/videosync.js", "as": "name"}: a script of the repo's as
// a function on window, for the steps after it, and
// {"wheel": [fx, fy, points, frames]}: real wheel events at a point, so many
// points down the page, spread over so many frames (1 when left out). It is
// the event the TV app's scroll sends (BrowserPanel+Wheel.swift). A wheel at
// a point moves the list under that point when it has one of its own.
//
// The window is 960x540 at zoom 0.625, so the page sees 1536x864, the same
// as the TV's 1920x1080 at zoom 1.25. Every video is muted.
// Written 2026-10-02 for "full screen doesn't work sometimes for YouTube":
// YouTube's own full screen worked here in all 11 cases, so the fault was
// the remote's second Full screen button, not the page.
//
// PROBE_SHOT_S=3 also takes the TV app's own photo of the page every 3
// seconds, the way Snapshot.swift does (snapshot, join, JPEG, write), and
// prints what each one cost. glide.json scrolls a page 4 px a frame for 21
// seconds and counts the late frames:
//
//   PROBE_SHOT_S=3 /tmp/panel_probe "https://www.youtube.com/results?search_query=skateboarding" tools/panel_probe/glide.json /tmp/shots tvos/media.js
//
// Measured 2026-10-03 on an M5 laptop: 0 and 2 freezes over 50 ms with the
// photo off, 8 and 9 with it on, one every 3 seconds, 65 to 97 ms each.
//
// glide-any.json is the same measure for any app. It waits for the page,
// then scrolls down and back up, 4 px a frame for 21 seconds. It also says
// on how many frames the page moved (`moved`): 0 means a box over the page
// stopped the scroll, so the count is of frozen frames on a still page.
//
//   PROBE_SHOT_S=3 /tmp/panel_probe "https://www.hbomax.com/" tools/panel_probe/glide-any.json /tmp/shots tvos/media.js
//
// Measured 2026-10-04, signed out, same laptop. HBO Max's front page: 1
// and 2 freezes with the photo off (at the same two places in the page), 10
// with it on. Apple TV's front page (its sign-up box stops the scroll): 0
// and 14. With the photo on, one group every 3 seconds each time, so the
// photo cost every app the same, not YouTube alone.

//
// videosync.json reads a playing YouTube video 20 times a second with
// tvos/videosync.js, the way the TV app does for the strip, and says what a
// read cost and whether the video dropped a frame:
//
//   /tmp/panel_probe "https://www.youtube.com/watch?v=aqz-KE-bpKQ" tools/panel_probe/videosync.json /tmp/shots tvos/media.js
//
// Measured 2026-10-24 on the M5 laptop, a 720p video: 5 to 7 ms a read,
// no frame dropped, and the film kept time. Reading the pixels back is 3 ms
// of that, and the canvas's 'medium' smoothing adds 1 to 2 ms more. The
// video's own frame count moves up and down with or without the reads, so
// it says nothing either way. Keep the screen awake (caffeinate -u): with
// the display idle, WebKit ran the page's timer about once a second and the
// video dropped frames, read or not.
//
// screensaver.json watches the screensaver come up and go away
// (tvos/standby.js) on its test page, which a small server must hand out:
//
//   python3 -m http.server 18190 --bind 127.0.0.1 &
//   PROBE_SEEN=1 /tmp/panel_probe "http://127.0.0.1:18190/tests/fixtures/pages/standby-home.html" tools/panel_probe/screensaver.json /tmp/shots tvos/media.js
//
// What must show: the big clock sits on the home clock at the first frame
// of coming up and at the last frame of going away (it is at its full size
// at the first frame of going away, so "false" is right there). At each
// first frame every part is paused, none has a delay, and none has an end
// left out. Then, every 200 ms: the picture's number climbs or falls
// steadily, each card's number passes through values between 0 and 1 (in
// the fault of 2026-10-05 each card stayed at 0 and then was 1), and no
// move ever has hold of an app.
// WebKit shows faults here that Chrome hides, so this is the check that
// counts for the bedroom TV.
//
// theme-watchdog.json runs the screensaver's watchdog (tvos/standby.js)
// over a theme in WebKit: the theme beats and its pixels are read, a lost
// WebGL picture comes back in place, one that stays lost is reloaded, a dark
// theme by design is left alone, and a black or silent theme is reloaded
// and then the flow of light stands in. Its test themes are in
// tests/fixtures/themes, so the server is the test's own:
//
//   .venv/bin/python -c "import functools,http.server;from tests.test_a_black_theme_heals_itself import Themes,ROOT;http.server.ThreadingHTTPServer(('127.0.0.1',18191),functools.partial(Themes,directory=str(ROOT))).serve_forever()" &
//   PROBE_SEEN=1 /tmp/panel_probe "http://127.0.0.1:18191/tests/fixtures/pages/theme-watchdog.html?beat=400&silent=2500" tools/panel_probe/theme-watchdog.json /tmp/shots tvos/media.js
//
// Measured 2026-11-04 on the M5 laptop: every case as above, and 30 frames
// a second. Without PROBE_SEEN on a locked screen the page is hidden, its
// beats say run: false, and the watchdog rightly finds no fault.

// x-feed.json presses X's videos as a feed (tvos/xfeed.js) on a pretend X:
// next and previous, an ad and a GIF passed over, like and save, the end of
// the list, and nothing left behind after it closes. About 40 seconds.
//
//   python3 -m http.server 18196 --bind 127.0.0.1 &
//   PROBE_SEEN=1 /tmp/panel_probe "http://127.0.0.1:18196/tests/fixtures/pages/x-feed.html" tools/panel_probe/x-feed.json /tmp/shots tvos/media.js

let SOFT = ProcessInfo.processInfo.environment["PROBE_SOUND"] == "soft"
// Muted by default. "soft" leaves the sound on at 1 percent, to try a play
// that WebKit may only allow for a silent video.
let QUIET = SOFT ? """
(() => { setInterval(() => { document.querySelectorAll('video,audio').forEach(m => { if (m.volume > 0.011) m.volume = 0.01; }); }, 100); })();
""" : """
(() => { setInterval(() => { document.querySelectorAll('video,audio').forEach(m => { if (!m.muted) m.muted = true; }); }, 200); })();
"""

let MEASURE = """
(() => {
  const mp = document.querySelector('#movie_player');
  const v = document.querySelector('video.html5-main-video') || document.querySelector('video');
  const r = e => { if (!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)]; };
  const fe = document.fullscreenElement;
  return {url: location.pathname + location.search, vw: innerWidth, vh: innerHeight,
    fsEl: fe ? (fe.id || fe.tagName) : null,
    ytpFull: !!(mp && mp.classList.contains('ytp-fullscreen')),
    player: r(mp), video: r(v), paused: v ? v.paused : null, t: v ? Math.round(v.currentTime) : null,
    ready: v ? v.readyState : null,
    ad: !!(mp && mp.classList.contains('ad-showing')), btn: !!document.querySelector('.ytp-fullscreen-button'),
    theater: !!document.querySelector('ytd-watch-flexy[theater]'), scrollY: Math.round(scrollY)};
})()
"""

@MainActor final class Probe: NSObject, WKNavigationDelegate {
    let web: WKWebView
    let win: NSWindow
    let steps: [[String: Any]]
    let out: URL
    let media: String

    init(steps: [[String: Any]], out: URL, media: String) {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .default()
        let safari = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.apple.Safari")
            .flatMap { Bundle(url: $0) }?.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String
        cfg.applicationNameForUserAgent = "Version/\(safari ?? "18.0") Safari/605.1.15"
        cfg.userContentController.addUserScript(PageFullscreen.script())
        cfg.userContentController.addUserScript(
            WKUserScript(source: QUIET, injectionTime: .atDocumentStart, forMainFrameOnly: false))
        let size = NSSize(width: 960, height: 540)
        web = WKWebView(frame: NSRect(origin: .zero, size: size), configuration: cfg)
        web.pageZoom = 0.625
        // PROBE_SEEN=1: the page counts as on screen even when this Mac's
        // screen is locked or off. Without it such a page is "hidden": it
        // draws no frames, and a page that skips its animations while
        // hidden (tvos/standby.js) shows nothing to measure.
        if ProcessInfo.processInfo.environment["PROBE_SEEN"] == "1" {
            let sel = Selector(("_setWindowOcclusionDetectionEnabled:"))
            if web.responds(to: sel) {
                typealias Fn = @convention(c) (AnyObject, Selector, Bool) -> Void
                unsafeBitCast(web.method(for: sel), to: Fn.self)(web, sel, false)
            }
        }
        // PROBE_UA: the browser name the site sees, to try a page a site
        // keeps for TVs (youtube.com/tv). Unset, it is the TV app's own.
        if let ua = ProcessInfo.processInfo.environment["PROBE_UA"], !ua.isEmpty { web.customUserAgent = ua }
        let screen = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        win = NSWindow(contentRect: NSRect(x: screen.maxX - size.width - 12, y: screen.minY + 12,
                                           width: size.width, height: size.height),
                       styleMask: [.titled], backing: .buffered, defer: false)
        win.title = "Jarvis test window (closes by itself)"
        win.level = .floating
        win.contentView = web
        self.steps = steps; self.out = out; self.media = media
        super.init()
        web.navigationDelegate = self
        win.orderFrontRegardless()
        win.makeFirstResponder(web)
    }

    // The TV app's own photo of the page, on a timer (PROBE_SHOT_S).
    var shotBusy = false
    var shotTimer: Timer?
    func startShots(every: Double) {
        guard every > 0 else { return }
        let t = Timer(timeInterval: every, repeats: true) { _ in
            Task { @MainActor in self.takePeriodicShot() }
        }
        RunLoop.main.add(t, forMode: .common)
        shotTimer = t
    }
    func takePeriodicShot() {
        guard !shotBusy else { print("{\"shot\":\"skipped, one is in flight\"}"); fflush(stdout); return }
        shotBusy = true
        let t0 = Date()
        web.takeSnapshot(with: nil) { image, _ in
            let t1 = Date()
            defer { self.shotBusy = false }
            guard let image else { print("{\"shot\":\"no image\"}"); fflush(stdout); return }
            // The stage underneath and the panel over it, as StageWindow.snapshot draws them.
            let out = NSImage(size: image.size)
            out.lockFocus()
            image.draw(in: NSRect(origin: .zero, size: image.size))
            image.draw(in: NSRect(origin: .zero, size: image.size))
            out.unlockFocus()
            guard let tiff = out.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
                  let data = rep.representation(using: .jpeg, properties: [.compressionFactor: 0.6]) else { return }
            try? data.write(to: self.out.appendingPathComponent("periodic-shot.jpg"), options: .atomic)
            let t2 = Date()
            print("{\"shot\":{\"page_ms\":\(Int(t1.timeIntervalSince(t0) * 1000)),\"app_ms\":\(Int(t2.timeIntervalSince(t1) * 1000)),\"w\":\(rep.pixelsWide),\"h\":\(rep.pixelsHigh),\"kb\":\(data.count / 1024)}}")
            fflush(stdout)
        }
    }

    func js(_ source: String) async -> Any? {
        await withCheckedContinuation { (c: CheckedContinuation<Any?, Never>) in
            web.evaluateJavaScript("JSON.stringify(\(source))") { value, error in
                if let error { c.resume(returning: ["error": String(describing: error).prefix(300)]) ; return }
                guard let s = value as? String, let d = s.data(using: .utf8),
                      let obj = try? JSONSerialization.jsonObject(with: d, options: [.fragmentsAllowed])
                else { c.resume(returning: nil); return }
                c.resume(returning: obj)
            }
        }
    }

    func say(_ i: Int, _ kind: String, _ result: Any?) {
        let row: [String: Any] = ["step": i, "kind": kind, "result": result ?? NSNull()]
        if let d = try? JSONSerialization.data(withJSONObject: row, options: [.sortedKeys]),
           let s = String(data: d, encoding: .utf8) { print(s); fflush(stdout) }
    }

    func mouse(_ kind: NSEvent.EventType, fx: Double, fy: Double, clicks: Int = 1) {
        let b = web.bounds
        let loc = web.convert(NSPoint(x: b.width * fx, y: b.height * (web.isFlipped ? fy : 1 - fy)), to: nil)
        guard let ev = NSEvent.mouseEvent(with: kind, location: loc, modifierFlags: [],
            timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: win.windowNumber, context: nil,
            eventNumber: 0, clickCount: clicks, pressure: kind == .leftMouseDown ? 1 : 0) else { return }
        switch kind {
        case .mouseMoved: web.mouseMoved(with: ev)
        case .leftMouseDown: web.mouseDown(with: ev)
        case .leftMouseUp: web.mouseUp(with: ev)
        default: win.sendEvent(ev)
        }
    }

    func wheel(fx: Double, fy: Double, dy: Double) {
        let b = web.bounds
        let at = web.convert(NSPoint(x: b.width * fx, y: b.height * (web.isFlipped ? fy : 1 - fy)), to: nil)
        guard let cg = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 1,
                               wheel1: Int32(-dy.rounded()), wheel2: 0, wheel3: 0) else { return }
        // An event made this way has no window. AppKit then gives its place
        // on the screen as its place "in the window", and WebKit reads that
        // as a point in the window. So the point in the window is written
        // as if it were on the screen. Setting the window on the event
        // (fields 91 and 92) does not carry over, and the true place on the
        // screen scrolls the page but never the list under the pointer
        // (both tried here, 2026-10-04).
        let top = NSScreen.screens.first?.frame.maxY ?? 0
        cg.location = CGPoint(x: at.x, y: top - at.y)
        guard let ev = NSEvent(cgEvent: cg) else { return }
        web.scrollWheel(with: ev)
    }

    func key(_ chars: String, code: UInt16) {
        for kind in [NSEvent.EventType.keyDown, .keyUp] {
            guard let ev = NSEvent.keyEvent(with: kind, location: .zero, modifierFlags: [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: win.windowNumber, context: nil,
                characters: chars, charactersIgnoringModifiers: chars, isARepeat: false, keyCode: code) else { continue }
            if kind == .keyDown { web.keyDown(with: ev) } else { web.keyUp(with: ev) }
        }
    }

    func shot(_ name: String) async -> String {
        await withCheckedContinuation { (c: CheckedContinuation<String, Never>) in
            web.takeSnapshot(with: nil) { image, _ in
                guard let image, let tiff = image.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
                      let png = rep.representation(using: .png, properties: [:]) else { c.resume(returning: "no picture"); return }
                let to = self.out.appendingPathComponent(name + ".png")
                try? png.write(to: to)
                c.resume(returning: to.path)
            }
        }
    }

    func run() async {
        for (i, s) in steps.enumerated() {
            if let n = s["wait"] as? Double {
                try? await Task.sleep(nanoseconds: UInt64(n * 1e9)); continue
            }
            if let u = s["load"] as? String, let url = URL(string: u) {
                web.load(URLRequest(url: url)); say(i, "load", u); continue
            }
            if let cond = s["until"] as? String {
                let limit = (s["timeout"] as? Double) ?? 20
                let t0 = Date(); var ok = false
                while Date().timeIntervalSince(t0) < limit {
                    if (await js("!!(\(cond))")) as? Bool == true { ok = true; break }
                    try? await Task.sleep(nanoseconds: 250_000_000)
                }
                say(i, "until", ["ok": ok, "s": (Date().timeIntervalSince(t0) * 10).rounded() / 10, "what": (s["what"] as? String) ?? cond]); continue
            }
            if let src = s["js"] as? String { say(i, (s["as"] as? String) ?? "js", await js(src)); continue }
            if let path = s["define"] as? String, let name = s["as"] as? String {
                // A script of the repo's as a function on window, for the
                // next steps to call (tvos/videosync.js in videosync.json).
                let file = (try? String(contentsOfFile: path, encoding: .utf8)) ?? ""
                say(i, "define " + name, file.isEmpty ? "no file at \(path)" : await js("(window[\(String(reflecting: name))] = (\n\(file)\n), true)"))
                continue
            }
            if s["measure"] != nil { say(i, (s["measure"] as? String) ?? "measure", await js(MEASURE)); continue }
            if let verb = s["media"] as? String {
                let arg = (s["arg"] as? [String: Any]) ?? [:]
                let a = String(data: (try? JSONSerialization.data(withJSONObject: arg)) ?? Data("{}".utf8), encoding: .utf8) ?? "{}"
                say(i, "media " + verb, await js("(\n\(media)\n)(\"\(verb)\",\(a))")); continue
            }
            if let name = s["shot"] as? String { say(i, "shot", await shot(name)); continue }
            if let p = s["click"] as? [Double], p.count == 2 {
                mouse(.mouseMoved, fx: p[0], fy: p[1]); mouse(.leftMouseDown, fx: p[0], fy: p[1]); mouse(.leftMouseUp, fx: p[0], fy: p[1])
                say(i, "click", p); continue
            }
            if let p = s["dblclick"] as? [Double], p.count == 2 {
                mouse(.mouseMoved, fx: p[0], fy: p[1])
                for n in 1...2 { mouse(.leftMouseDown, fx: p[0], fy: p[1], clicks: n); mouse(.leftMouseUp, fx: p[0], fy: p[1], clicks: n) }
                say(i, "dblclick", p); continue
            }
            if let p = s["move"] as? [Double], p.count == 2 { mouse(.mouseMoved, fx: p[0], fy: p[1]); say(i, "move", p); continue }
            if let w = s["wheel"] as? [Double], w.count >= 3 {
                let frames = w.count > 3 ? max(1, Int(w[3])) : 1
                for _ in 0..<frames {
                    wheel(fx: w[0], fy: w[1], dy: w[2] / Double(frames))
                    if frames > 1 { try? await Task.sleep(nanoseconds: 16_000_000) }
                }
                say(i, "wheel", w); continue
            }
            if let k = s["key"] as? String {
                let codes: [String: (String, UInt16)] = ["f": ("f", 3), "t": ("t", 17), "escape": ("\u{1b}", 53), "space": (" ", 49), "i": ("i", 34), "k": ("k", 40),
                    // The arrows as AppKit sends them (BrowserPanel+Acts.swift), and Enter.
                    "left": ("\u{F702}", 123), "right": ("\u{F703}", 124), "down": ("\u{F701}", 125), "up": ("\u{F700}", 126), "enter": ("\r", 36)]
                if let c = codes[k] { key(c.0, code: c.1) }
                say(i, "key", k); continue
            }
        }
    }
}

let args = CommandLine.arguments
guard args.count >= 5, let url = URL(string: args[1]),
      let raw = try? Data(contentsOf: URL(fileURLWithPath: args[2])),
      let steps = try? JSONSerialization.jsonObject(with: raw) as? [[String: Any]],
      let media = try? String(contentsOfFile: args[4], encoding: .utf8)
else { FileHandle.standardError.write(Data("usage: probe <url> <steps.json> <outdir> <media.js>\n".utf8)); exit(2) }
let outDir = URL(fileURLWithPath: args[3])
try? FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
MainActor.assumeIsolated {
    let probe = Probe(steps: steps, out: outDir, media: media.trimmingCharacters(in: .whitespacesAndNewlines))
    probe.web.load(URLRequest(url: url))
    probe.startShots(every: Double(ProcessInfo.processInfo.environment["PROBE_SHOT_S"] ?? "") ?? 0)
    Task { @MainActor in
        await probe.run()
        exit(0)
    }
}
app.run()
