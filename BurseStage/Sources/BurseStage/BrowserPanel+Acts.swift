import AppKit
import WebKit

/// The hands: the physical things the room can do to the page in the panel.
///
/// Every act here is dumb on purpose. It presses a key, clicks a point,
/// scrolls, photographs, waits. It does not know what the page is for. The
/// deciding lives in homectl (`pilot/`), and it decides from what these hands
/// report back, which is always an observation: the label under the point
/// that was clicked, the zoom the view actually holds, the photo it took.
///
/// Keys and clicks are real events, not JavaScript. A synthetic
/// `KeyboardEvent` cannot carry a `keyCode`, and 2048 reads `keyCode`; a
/// synthetic click is untrusted, and every video player and canvas game
/// ignores untrusted clicks. `kiosk.py` learned the second one on Chrome.
/// An `NSEvent` handed to the web view is indistinguishable from a person.
extension BrowserPanel {

    // MARK: keys

    /// macOS virtual key codes, with the characters WebKit expects for each.
    /// The arrows and the editing keys are the function-key code points AppKit
    /// uses; without those `KeyboardEvent.key` reads as "Unidentified".
    private static let keys: [String: (UInt16, String)] = [
        "arrowleft": (123, "\u{F702}"), "arrowright": (124, "\u{F703}"),
        "arrowdown": (125, "\u{F701}"), "arrowup": (126, "\u{F700}"),
        "left": (123, "\u{F702}"), "right": (124, "\u{F703}"),
        "down": (125, "\u{F701}"), "up": (126, "\u{F700}"),
        "enter": (36, "\r"), "return": (36, "\r"),
        "escape": (53, "\u{1B}"), "esc": (53, "\u{1B}"),
        "tab": (48, "\t"), "space": (49, " "),
        "backspace": (51, "\u{7F}"), "delete": (117, "\u{F728}"),
        "home": (115, "\u{F729}"), "end": (119, "\u{F72B}"),
        "pageup": (116, "\u{F72C}"), "pagedown": (121, "\u{F72D}"),
        "a": (0, "a"), "s": (1, "s"), "d": (2, "d"), "f": (3, "f"), "h": (4, "h"),
        "g": (5, "g"), "z": (6, "z"), "x": (7, "x"), "c": (8, "c"), "v": (9, "v"),
        "b": (11, "b"), "q": (12, "q"), "w": (13, "w"), "e": (14, "e"), "r": (15, "r"),
        "y": (16, "y"), "t": (17, "t"), "1": (18, "1"), "2": (19, "2"), "3": (20, "3"),
        "4": (21, "4"), "6": (22, "6"), "5": (23, "5"), "=": (24, "="), "9": (25, "9"),
        "7": (26, "7"), "-": (27, "-"), "8": (28, "8"), "0": (29, "0"), "]": (30, "]"),
        "o": (31, "o"), "u": (32, "u"), "[": (33, "["), "i": (34, "i"), "p": (35, "p"),
        "l": (37, "l"), "j": (38, "j"), "'": (39, "'"), "k": (40, "k"), ";": (41, ";"),
        "\\": (42, "\\"), ",": (43, ","), "/": (44, "/"), "n": (45, "n"), "m": (46, "m"),
        ".": (47, "."),
    ]

    /// One key, or a chord like "cmd+a" or "shift+tab". Nil for a name
    /// nobody here knows, which is a refusal rather than a guess.
    private static func chord(_ spec: String)
        -> (code: UInt16, chars: String, mods: NSEvent.ModifierFlags)? {
        var parts = spec.lowercased().split(separator: "+").map(String.init)
        guard let last = parts.popLast() else { return nil }
        var mods: NSEvent.ModifierFlags = []
        for m in parts {
            switch m {
            case "cmd", "command", "meta": mods.insert(.command)
            case "shift":                  mods.insert(.shift)
            case "alt", "option":          mods.insert(.option)
            case "ctrl", "control":        mods.insert(.control)
            default: return nil
            }
        }
        if let k = keys[last] {
            var chars = k.1
            if mods.contains(.shift), chars.count == 1, chars.first!.isLetter {
                chars = chars.uppercased()
            }
            return (k.0, chars, mods)
        }
        // A single character that is not in the table (an uppercase letter,
        // a symbol): WebKit inserts the characters and reads the code from
        // them, so an unknown code is fine for typing, if not for games.
        if last.count == 1 { return (0, last, mods) }
        return nil
    }

    /// Press keys the way a person at the keyboard would.
    ///
    /// `keys` is a space separated list of names ("ArrowLeft", "Enter",
    /// "cmd+a"); `text` is typed character by character. A short pause
    /// between presses, because a page that handles keydown by animating
    /// (2048 does) drops presses that arrive inside the animation.
    func key(_ keys: String, text: String, human: Bool = false, id: Int) {
        scrollStop(why: "key")
        guard isShowing, let win = window else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        var presses: [(UInt16, String, NSEvent.ModifierFlags)] = []
        for name in keys.split(separator: " ") where !name.isEmpty {
            guard let c = Self.chord(String(name)) else {
                return Home.post("/stage/act-result",
                                 ["id": id, "ok": false,
                                  "why": "I do not know a key called \(name)"])
            }
            presses.append((c.code, c.chars, c.mods))
        }
        for ch in text {
            let c = Self.chord(String(ch)) ?? (0, String(ch), [])
            presses.append((c.code, c.chars, c.mods))
        }
        guard !presses.isEmpty else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "nothing to press"])
        }
        win.makeFirstResponder(web)
        let box = Counter()
        let list = presses
        // Typing lands in whatever has focus, and the room cannot see what
        // that is. For AI/voice callers, a password or card field gets a flat
        // refusal. Chris typing on his own phone remote (`human == true`) may
        // sign into streaming apps.
        let focusedIsSecret = """
          (function () {
            var e = document.activeElement; if (!e) return false;
            var meta = ((e.getAttribute('aria-label')||'') + ' ' + (e.getAttribute('name')||'') + ' ' +
                        (e.getAttribute('type')||'') + ' ' + (e.getAttribute('placeholder')||'') + ' ' +
                        (e.getAttribute('autocomplete')||''));
            return /password|passcode|\\bpin\\b|card|cvv|cvc|ssn|routing|account number|one-time|otp/i.test(meta);
          })()
        """
        func next() {
            guard box.n < list.count else {
                Log.say("panel pressed \(list.count) key(s): \(keys) \(text.isEmpty ? "" : "+text")")
                Home.post("/stage/act-result",
                          ["id": id, "ok": true, "pressed": list.count])
                return
            }
            let (code, chars, mods) = list[box.n]
            box.n += 1
            self.press(code: code, chars: chars, mods: mods, in: win)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.06) {
                MainActor.assumeIsolated { next() }
            }
        }
        if human {
            return next()
        }
        // Named keys may themselves be printable characters, so the secret
        // check applies to every key request, not only the separate text field.
        web.evaluateJavaScript(focusedIsSecret) { value, _ in
            MainActor.assumeIsolated {
                if value as? Bool == true {
                    Log.say("panel refused to type: the focused field is secret")
                    return Home.post("/stage/act-result",
                                     ["id": id, "ok": false,
                                      "why": "that is a password, code or card field. "
                                             + "Chris types those himself, never me."])
                }
                next()
            }
        }
    }

    private func press(code: UInt16, chars: String,
                       mods: NSEvent.ModifierFlags, in win: NSWindow) {
        let now = ProcessInfo.processInfo.systemUptime
        guard let down = NSEvent.keyEvent(
                with: .keyDown, location: .zero, modifierFlags: mods, timestamp: now,
                windowNumber: win.windowNumber, context: nil, characters: chars,
                charactersIgnoringModifiers: chars.lowercased(), isARepeat: false,
                keyCode: code),
              let up = NSEvent.keyEvent(
                with: .keyUp, location: .zero, modifierFlags: mods, timestamp: now + 0.02,
                windowNumber: win.windowNumber, context: nil, characters: chars,
                charactersIgnoringModifiers: chars.lowercased(), isARepeat: false,
                keyCode: code)
        else { return }
        // Straight to the view, not through the window's event loop. The
        // window does not have to be key for this, which matters on a laptop
        // where the stage sits behind the editor.
        web.keyDown(with: down)
        web.keyUp(with: up)
    }

    // MARK: the pointer

    /// The page's own answer to "what is at this point". Reported with every
    /// click so the room hears what was hit, and asked on its own (`peek`)
    /// so the room can apply its gate BEFORE the click lands.
    private static let atPointJS = """
      (function (x, y) {
        var el = document.elementFromPoint(x, y);
        if (!el) return {label: '', tag: '', href: ''};
        var label = \(BrowserPanel.labelJS);
        var a = el.closest('a, button, [role="button"], [role="link"], input, select, textarea, summary');
        var t = a || el;
        var s = label(t);
        if (!s) s = (el.innerText || el.alt || '').replace(/\\s+/g, ' ').trim().slice(0, 70);
        return {label: s, tag: (t.tagName || '').toLowerCase(), url: location.href,
                href: (t.getAttribute && t.getAttribute('href') || '').slice(0, 200),
                secret: /password|passcode|\\bpin\\b|card|cvv|cvc|ssn|routing|account number/i
                          .test((t.getAttribute && ((t.getAttribute('aria-label')||'') + ' ' +
                                (t.getAttribute('name')||'') + ' ' + (t.getAttribute('type')||'') + ' ' +
                                (t.getAttribute('placeholder')||''))) || '')};
      })
    """

    /// A point in the page, given as fractions of what is visible, into the
    /// window's coordinates for an event and CSS pixels for the page.
    private func point(fx: Double, fy: Double) -> (window: NSPoint, css: (Double, Double)) {
        let w = web.bounds.width, h = web.bounds.height
        let x = max(0, min(1, fx)) * w
        let yTop = max(0, min(1, fy)) * h
        let inView = NSPoint(x: x, y: web.isFlipped ? yTop : h - yTop)
        let zoom = max(0.1, web.pageZoom)
        return (web.convert(inView, to: nil), (x / zoom, yTop / zoom))
    }

    /// What is under a point, without touching it.
    func peek(fx: Double, fy: Double, id: Int) {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        let p = point(fx: fx, fy: fy)
        web.evaluateJavaScript("\(Self.atPointJS)(\(p.css.0), \(p.css.1))") { value, _ in
            let d = value as? [String: Any] ?? [:]
            Home.post("/stage/act-result",
                      ["id": id, "ok": true,
                       "label": d["label"] as? String ?? "",
                       "tag": d["tag"] as? String ?? "",
                       "href": d["href"] as? String ?? "",
                       "secret": d["secret"] as? Bool ?? false])
        }
    }

    /// A point given as fractions of the whole screen (the remote's way of
    /// saying where its pointer is), in window coordinates, or nil when it
    /// is not over the panel. Edge to edge the two frames are the same; on a
    /// locked TV the panel is half the screen and they are not.
    func screenPoint(fx: Double, fy: Double) -> NSPoint? {
        guard isShowing, let container = superview else { return nil }
        let b = container.bounds
        let p = NSPoint(x: max(0, min(1, fx)) * b.width,
                        y: (1 - max(0, min(1, fy))) * b.height)
        guard frame.contains(p) else { return nil }
        return container.convert(p, to: nil)
    }

    /// The remote's pointer passed over this point. A real mouse move and
    /// nothing else: no answer, no read of the page. Menus and buttons that
    /// light up under a mouse light up, which a drawn dot never did.
    func glide(fx: Double, fy: Double) {
        pointerAt = (fx, fy)
        guard let win = window, let p = screenPoint(fx: fx, fy: fy) else { return }
        mouse(.mouseMoved, at: p, in: win)
    }

    /// Click a point. A real press and release, so a canvas, a video player
    /// and a page that only listens to trusted events all take it.
    ///
    /// `direct` is a person's own press on the remote. The checks below exist
    /// because the model cannot see the screen: it is told what is under the
    /// point, waits a quarter second with a finger on it, and looks again
    /// before the click lands. A person pointing at his own TV needs none of
    /// that, and the quarter second is most of what made the remote feel slow.
    func clickAt(fx: Double, fy: Double, expect: String, expectURL: String,
                 direct: Bool = false, id: Int) {
        scrollStop(why: "click")
        // The page stops where it is, so the click lands on what he sees.
        wheelStop()
        guard isShowing, let win = window else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        if direct {
            pointerAt = (fx, fy)
            guard let at = screenPoint(fx: fx, fy: fy) else {
                return Home.post("/stage/act-result",
                                 ["id": id, "ok": false, "why": "the pointer is not over the app"])
            }
            mouse(.mouseMoved, at: at, in: win)
            mouse(.leftMouseDown, at: at, in: win)
            mouse(.leftMouseUp, at: at, in: win)
            Home.post("/stage/act-result", ["id": id, "ok": true, "clicked": ""])
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { [weak self] in
                self?.report(by: "click")
            }
            return
        }
        let p = point(fx: fx, fy: fy)
        web.evaluateJavaScript("\(Self.atPointJS)(\(p.css.0), \(p.css.1))") { [weak self] value, _ in
            MainActor.assumeIsolated {
                guard let self else { return }
                let d = value as? [String: Any] ?? [:]
                let label = d["label"] as? String ?? ""
                let url = d["url"] as? String ?? ""
                guard label == expect && url == expectURL else {
                    return Home.post("/stage/act-result",
                                     ["id": id, "ok": false, "why": "changed",
                                      "now": label])
                }
                let spot = NSRect(x: p.window.x - 6, y: p.window.y - 6, width: 12, height: 12)
                self.point(at: spot) {
                    // The pointer animation deliberately waits a quarter
                    // second. Re-peek after it: a page may replace what is
                    // under the coordinate during that interval, and the
                    // old label must not authorise the new target.
                    self.web.evaluateJavaScript(
                        "\(Self.atPointJS)(\(p.css.0), \(p.css.1))") { finalValue, _ in
                        MainActor.assumeIsolated {
                            let final = finalValue as? [String: Any] ?? [:]
                            let finalLabel = final["label"] as? String ?? ""
                            let finalURL = final["url"] as? String ?? ""
                            guard finalLabel == expect && finalURL == expectURL else {
                                return Home.post("/stage/act-result",
                                                 ["id": id, "ok": false,
                                                  "why": "changed",
                                                  "now": finalLabel])
                            }
                            self.mouse(.mouseMoved, at: p.window, in: win)
                            self.mouse(.leftMouseDown, at: p.window, in: win)
                            self.mouse(.leftMouseUp, at: p.window, in: win)
                            Log.say("panel clicked at \(Int(fx * 100)),\(Int(fy * 100))% \"\(finalLabel)\"")
                            Home.post("/stage/act-result",
                                      ["id": id, "ok": true, "clicked": finalLabel,
                                       "tag": final["tag"] as? String ?? ""])
                            DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) {
                                self.report(by: "click")
                            }
                        }
                    }
                }
            }
        }
    }

    /// The pilot's status line on the bar. No answer: nothing waits on it.
    func note(_ text: String) {
        chrome.show(note: text)
        publish()
    }

    /// A read-only look at the page's own structure, for a skill that knows
    /// the site: every element matching a selector, with its classes, its
    /// words and its place. No script from the model runs here, only a
    /// selector, and nothing is changed.
    func dom(selector: String, id: Int) {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        let js = """
          (function (sel) {
            var out = [];
            var vw = Math.max(1, innerWidth), vh = Math.max(1, innerHeight);
            var els;
            // ":focus" is the room asking what the page has selected. As a
            // selector it matches nothing while this window does not have
            // the keyboard, though the page still has its selection, so the
            // page's own record answers instead.
            var on = document.activeElement;
            try {
              els = sel === ':focus'
                ? (on && on !== document.body && on !== document.documentElement ? [on] : [])
                : document.querySelectorAll(sel);
            } catch (e) { return {ok: false, why: 'bad selector'}; }
            for (var i = 0; i < els.length && out.length < 120; i++) {
              var el = els[i];
              var r = el.getBoundingClientRect();
              out.push({tag: el.tagName.toLowerCase(),
                        id: (el.id || '').slice(0, 120),
                        testid: (el.getAttribute('data-testid') || '').slice(0, 120),
                        cls: (typeof el.className === 'string' ? el.className : '').slice(0, 120),
                        text: (el.innerText || el.value || '').replace(/\\s+/g, ' ').trim().slice(0, 500),
                        box: {x: +(r.left / vw).toFixed(3), y: +(r.top / vh).toFixed(3),
                              w: +(r.width / vw).toFixed(3), h: +(r.height / vh).toFixed(3)}});
            }
            return {ok: true, found: out, of: els.length};
          })(\(Self.quoted(selector)))
        """
        web.evaluateJavaScript(js) { value, error in
            let d = value as? [String: Any] ?? [:]
            guard d["ok"] as? Bool == true else {
                return Home.post("/stage/act-result",
                                 ["id": id, "ok": false,
                                  "why": d["why"] as? String ?? error?.localizedDescription ?? "failed"])
            }
            Home.post("/stage/act-result",
                      ["id": id, "ok": true, "dom": d["found"] as? [[String: Any]] ?? [],
                       "of": d["of"] as? Int ?? 0])
        }
    }

    /// Stop page, video and WebAudio output while a spoken authorization is
    /// open. A page must not be able to play a recording into the room mic
    /// and thereby answer its own question.
    func silence(_ on: Bool, id: Int) {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        web.setAllMediaPlaybackSuspended(on) {
            Home.post("/stage/act-result",
                      ["id": id, "ok": true, "silent": on])
        }
    }

    /// A number on everything clickable, or none. The script arrives inside
    /// the act (homectl's `browse.HINTS_JS`), so there is no copy here to
    /// drift; the number it draws is the walker's own ref.
    func hints(js: String, on: Bool, id: Int) {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        guard !js.isEmpty else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no hints script in the act"])
        }
        web.evaluateJavaScript(js) { value, error in
            if let error = error {
                Log.say("panel hints failed: \(error.localizedDescription)")
                return Home.post("/stage/act-result",
                                 ["id": id, "ok": false,
                                  "why": error.localizedDescription])
            }
            let d = value as? [String: Any] ?? [:]
            let drawn = d["drawn"] as? Int ?? 0
            Log.say("panel hints \(on ? "on" : "off"): \(drawn) drawn")
            Home.post("/stage/act-result",
                      ["id": id, "ok": true, "on": on, "drawn": drawn])
        }
    }

    /// Move the pointer over a point, for menus and cards that open on hover.
    func hover(fx: Double, fy: Double, id: Int) {
        guard isShowing, let win = window else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        let p = point(fx: fx, fy: fy)
        mouse(.mouseMoved, at: p.window, in: win)
        Home.post("/stage/act-result", ["id": id, "ok": true])
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { [weak self] in
            self?.report(by: "hover")
        }
    }

    private func mouse(_ kind: NSEvent.EventType, at loc: NSPoint, in win: NSWindow) {
        guard let ev = NSEvent.mouseEvent(
            with: kind, location: loc, modifierFlags: [],
            timestamp: ProcessInfo.processInfo.systemUptime,
            windowNumber: win.windowNumber, context: nil, eventNumber: 0,
            clickCount: 1, pressure: kind == .leftMouseDown ? 1 : 0)
        else { return }
        // Straight to the view, the same as a key. Through the window
        // (`sendEvent`) the event was hit-tested and delivered and the page
        // did nothing with it: measured 2026-09-02 on a Wikipedia link and
        // a 2048 button, both named correctly by peek, neither clicked. The
        // view's own responder methods are what WebKit forwards to the page.
        switch kind {
        case .mouseMoved:    web.mouseMoved(with: ev)
        case .leftMouseDown: web.mouseDown(with: ev)
        case .leftMouseUp:   web.mouseUp(with: ev)
        default:             win.sendEvent(ev)
        }
    }

    // MARK: looking

    /// A photograph of the page, downscaled, handed to the room as JPEG.
    ///
    /// Everything else the room reads is words. A product grid, a game board
    /// and a price beside a badge mean nothing as a flat list, and this is how
    /// the pilot sees them. `takeSnapshot` needs no screen-recording grant.
    func shot(width: Double, id: Int) {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        let cfg = WKSnapshotConfiguration()
        cfg.snapshotWidth = NSNumber(value: max(320, min(1600, width)))
        let started = Date()
        web.takeSnapshot(with: cfg) { image, error in
            guard let image, let tiff = image.tiffRepresentation,
                  let rep = NSBitmapImageRep(data: tiff),
                  let jpeg = rep.representation(using: .jpeg,
                                                properties: [.compressionFactor: 0.62])
            else {
                return Home.post("/stage/act-result",
                                 ["id": id, "ok": false,
                                  "why": "no photo: " + (error?.localizedDescription ?? "blank")])
            }
            let ms = Int(Date().timeIntervalSince(started) * 1000)
            Log.say("panel photographed \(rep.pixelsWide)x\(rep.pixelsHigh), \(jpeg.count / 1024)KB in \(ms)ms")
            Home.post("/stage/act-result",
                      ["id": id, "ok": true, "jpeg": jpeg.base64EncodedString(),
                       "w": rep.pixelsWide, "h": rep.pixelsHigh, "ms": ms])
        }
    }

    /// Wait for the page to say something, to move, or to go quiet.
    ///
    /// Polled, not evented: load events fire before a single page app has
    /// painted anything, so the only honest signal is the page's own text.
    /// With no phrase and no URL this waits for the text to stop changing.
    func waitFor(text: String, url: String, seconds: Double, id: Int) {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        let deadline = Date().addingTimeInterval(max(0.5, min(30, seconds)))
        let started = Date()
        let probe = """
          (function (t, u) {
            var body = (document.body && document.body.innerText) || '';
            var hit = false;
            if (t && body.toLowerCase().indexOf(t.toLowerCase()) >= 0) hit = true;
            if (u && location.href.indexOf(u) >= 0) hit = true;
            return {hit: hit, len: body.length, ready: document.readyState, url: location.href};
          })(\(Self.quoted(text)), \(Self.quoted(url)))
        """
        let box = Counter()
        box.last = -1
        func tick() {
            web.evaluateJavaScript(probe) { [weak self] value, _ in
                MainActor.assumeIsolated {
                    let d = value as? [String: Any] ?? [:]
                    let len = d["len"] as? Int ?? 0
                    let ready = (d["ready"] as? String) == "complete"
                    let here = d["url"] as? String ?? ""
                    var done = d["hit"] as? Bool ?? false
                    if text.isEmpty && url.isEmpty {
                        box.n = (len == box.last && ready) ? box.n + 1 : 0
                        box.last = len
                        done = box.n >= 2
                    }
                    let waited = Date().timeIntervalSince(started)
                    if done {
                        Log.say("panel wait done after \(Int(waited * 1000))ms")
                        Home.post("/stage/act-result",
                                  ["id": id, "ok": true, "url": here,
                                   "waited": Int(waited * 1000)])
                        self?.report(by: "wait")
                        return
                    }
                    if Date() >= deadline {
                        Home.post("/stage/act-result",
                                  ["id": id, "ok": false, "url": here,
                                   "why": "timed out after \(Int(waited))s"])
                        return
                    }
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) {
                        MainActor.assumeIsolated { tick() }
                    }
                }
            }
        }
        tick()
    }

    /// Every element whose words contain a phrase, with the handles the last
    /// read would give them. Runs the walker so the handles are real.
    func find(_ text: String, id: Int) {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        Self.loadSnapshotScript()
        guard let js = Self.snapshotJS else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "the walker has not arrived yet"])
        }
        let needle = text.lowercased()
        web.evaluateJavaScript(js) { value, _ in
            let d = value as? [String: Any] ?? [:]
            let els = d["elements"] as? [[String: Any]] ?? []
            let hits = els.filter {
                (($0["label"] as? String) ?? "").lowercased().contains(needle)
            }.prefix(12).map { e -> [String: Any] in
                ["ref": e["ref"] as? String ?? "", "label": e["label"] as? String ?? "",
                 "kind": e["kind"] as? String ?? "", "onscreen": e["onscreen"] as? Bool ?? false,
                 "top": e["top"] as? Int ?? 0, "where": e["where"] as? String ?? ""]
            }
            Home.post("/stage/act-result",
                      ["id": id, "ok": true, "found": Array(hits), "of": els.count])
        }
    }

    // MARK: scrolling

    /// Scroll a handle or a phrase into the middle of the view.
    func scrollTo(ref: String, text: String, id: Int) {
        scrollStop(why: "scroll_to")
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        let js = """
          (function (ref, t) {
            var el = ref ? document.querySelector('[data-jv="' + ref + '"]') : null;
            if (!el && t) {
              t = t.toLowerCase();
              var best = null, bestLen = Infinity;
              var els = document.querySelectorAll('a,button,h1,h2,h3,h4,h5,p,li,span,td,th,label,summary,figcaption');
              for (var i = 0; i < els.length; i++) {
                var txt = (els[i].innerText || '').trim().toLowerCase();
                if (!txt || txt.indexOf(t) === -1) continue;
                var r = els[i].getBoundingClientRect();
                if (r.width < 4 || r.height < 4) continue;
                if (txt.length < bestLen) { best = els[i]; bestLen = txt.length; }
              }
              el = best;
            }
            if (!el) return {ok: false};
            el.scrollIntoView({block: 'center', inline: 'nearest'});
            return {ok: true};
          })(\(Self.quoted(ref)), \(Self.quoted(text)))
        """
        web.evaluateJavaScript(js) { [weak self] value, _ in
            MainActor.assumeIsolated {
                let ok = (value as? [String: Any])?["ok"] as? Bool ?? false
                guard ok else {
                    return Home.post("/stage/act-result",
                                     ["id": id, "ok": false,
                                      "why": "nothing on the page says that"])
                }
                Home.post("/stage/act-result", ["id": id, "ok": true])
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) {
                    self?.report(by: "scroll")
                }
            }
        }
    }

    /// Keep scrolling at a reading pace until told to stop, until the page
    /// ends, or until any other act needs the page still.
    func scrollRun(rate: Double, id: Int) {
        scrollStop(why: "restart")
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        let perTick = max(10, min(1500, rate)) / 30.0
        let ticks = Counter()
        let t = Timer(timeInterval: 1.0 / 30.0, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated {
                guard let self else { return }
                ticks.n += 1
                let js = "window.scrollBy(0, \(perTick));"
                    + "({y: Math.round(scrollY), end: (innerHeight + scrollY) >= (document.body.scrollHeight - 4)})"
                self.web.evaluateJavaScript(js) { value, _ in
                    MainActor.assumeIsolated {
                        let d = value as? [String: Any] ?? [:]
                        if d["end"] as? Bool == true {
                            self.scrollStop(why: "the end of the page")
                        }
                    }
                }
                // A read every few seconds, so the room knows what is in front
                // of him without asking.
                if ticks.n % 90 == 0 { self.report(by: "scroll") }
            }
        }
        RunLoop.main.add(t, forMode: .common)
        Self.runner = t
        Log.say("panel scrolling at \(Int(rate))px/s")
        Reporter.shared.set("scrolling", Int(rate))
        Home.post("/stage/act-result", ["id": id, "ok": true, "running": true])
    }

    /// Stop a running scroll. Safe to call when nothing is running.
    func scrollStop(why: String, id: Int? = nil) {
        let was = Self.runner != nil
        Self.runner?.invalidate()
        Self.runner = nil
        if was {
            Log.say("panel scroll stopped: \(why)")
            Reporter.shared.set("scrolling", 0)
            report(by: "scroll")
        }
        if let id {
            Home.post("/stage/act-result", ["id": id, "ok": true, "stopped": was])
        }
    }

    nonisolated(unsafe) private static var runner: Timer?

    /// A little mutable state a step closure can carry. Main-actor bound, so
    /// it is safe to hand to a dispatch block without a warning.
    @MainActor private final class Counter {
        var n = 0
        var last = -1
    }

    // MARK: the view itself

    /// How big the page draws. A television across a room wants more than a
    /// laptop on a desk, and "bigger text" is this, not a bigger panel.
    func zoom(_ level: Double, id: Int) {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        web.pageZoom = max(0.5, min(3.0, level))
        Log.say("panel zoom \(web.pageZoom)")
        Home.post("/stage/act-result", ["id": id, "ok": true, "zoom": web.pageZoom])
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { [weak self] in
            self?.report(by: "zoom")
        }
    }

    /// Choose an option in a select by its words.
    func select(ref: String, expect: String, expectURL: String,
                option: String, id: Int) {
        guard isShowing else {
            return Home.post("/stage/act-result",
                             ["id": id, "ok": false, "why": "no panel is open"])
        }
        let js = """
          (function (ref, expect, want, wantURL) {
            var label = \(BrowserPanel.labelJS);
            if (location.href !== wantURL) return {ok: false, why: 'changed'};
            var el = document.querySelector('[data-jv="' + ref + '"]');
            if (!el) return {ok: false, why: 'gone'};
            if (label(el) !== expect) return {ok: false, why: 'changed'};
            if (el.tagName !== 'SELECT') return {ok: false, why: 'not a select'};
            want = want.toLowerCase();
            var hit = null;
            for (var i = 0; i < el.options.length; i++) {
              var o = el.options[i];
              var t = (o.text || o.value || '').trim().toLowerCase();
              if (t === want) { hit = o; break; }
              if (!hit && t.indexOf(want) >= 0) hit = o;
            }
            if (!hit) return {ok: false, why: 'no option says that',
                              options: Array.prototype.map.call(el.options, function (o) { return o.text; }).slice(0, 20)};
            el.value = hit.value;
            el.dispatchEvent(new Event('input', {bubbles: true}));
            el.dispatchEvent(new Event('change', {bubbles: true}));
            return {ok: true, chose: hit.text};
          })(\(Self.quoted(ref)), \(Self.quoted(expect)), \(Self.quoted(option)),
             \(Self.quoted(expectURL)))
        """
        web.evaluateJavaScript(js) { [weak self] value, _ in
            MainActor.assumeIsolated {
                let d = value as? [String: Any] ?? [:]
                var out: [String: Any] = ["id": id, "ok": d["ok"] as? Bool ?? false]
                if let why = d["why"] as? String { out["why"] = why }
                if let chose = d["chose"] as? String { out["chose"] = chose }
                if let opts = d["options"] as? [String] { out["options"] = opts }
                Home.post("/stage/act-result", out)
                if out["ok"] as? Bool == true {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) {
                        self?.report(by: "select")
                    }
                }
            }
        }
    }
}
