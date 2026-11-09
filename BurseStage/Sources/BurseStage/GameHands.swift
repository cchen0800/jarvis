import AppKit
import CoreGraphics
import Foundation
import Network

/// The phone's Minecraft pad, turned into keys and a mouse for the game.
///
/// Chris, 2026-11-06: "can we make minecraft one of the apps?", then "maybe
/// i can use my phone as a remote?". Minecraft (Java) is a Mac app, not a
/// page, so the web panel cannot reach it. The server (homectl/mcpad.py)
/// sends each press here as one small JSON datagram on this Mac's loopback,
/// and this file makes the key or the mouse move.
///
/// Keys go to one process, the game's (or its launcher's), with
/// `postToPid`. The mouse cannot: on the Mini on 2026-11-08 the game and the
/// launcher both ignored a click sent that way and took the same click sent
/// as a real mouse (`deliver`). Either way nothing reaches another app:
/// when Minecraft is not the app in front, a press is dropped. macOS 26
/// asks for the Accessibility grant for both ("BurseStage would like to
/// control this computer"); without it no press lands.
///
/// A held key must never stay held. The phone sends a beat while a finger
/// is down, and every key and button lets go when the beat stops for
/// `quietS`, when the phone lets go of all, and when Minecraft is left.
final class GameHands: @unchecked Sendable {
    static let shared = GameHands()
    /// The server's side of this is homectl/mcpad.py, PORT there.
    static let port: UInt16 = 18152
    private let quietS = 1.2

    private var listener: NWListener?
    private let queue = DispatchQueue(label: "gamehands")
    private var held = Set<CGKeyCode>()
    private var buttons = Set<String>()
    private var lastHeard = Date.distantPast
    private var flags: CGEventFlags = []

    /// Minecraft's own keys, by the names the phone sends (mcpad.KEYS).
    private let keys: [String: CGKeyCode] = [
        "w": 13, "a": 0, "s": 1, "d": 2, "space": 49, "shift": 56, "control": 59,
        "e": 14, "q": 12, "f": 3, "escape": 53, "f5": 96,
        "1": 18, "2": 19, "3": 20, "4": 21, "5": 23, "6": 22, "7": 26, "8": 28, "9": 25,
    ]
    private let modifiers: [CGKeyCode: CGEventFlags] = [56: .maskShift, 59: .maskControl]

    func start() {
        let params = NWParameters.udp
        params.requiredLocalEndpoint = NWEndpoint.hostPort(
            host: "127.0.0.1", port: NWEndpoint.Port(rawValue: Self.port)!)
        params.allowLocalEndpointReuse = true
        guard let l = try? NWListener(using: params) else {
            Log.say("game hands: no listener on \(Self.port)")
            return
        }
        l.newConnectionHandler = { [weak self] c in
            c.start(queue: self?.queue ?? .main)
            self?.read(c)
        }
        l.start(queue: queue)
        listener = l
        Log.say("game hands on 127.0.0.1:\(Self.port)")
        tickQuiet()
        DispatchQueue.main.async { self.watchForQuit() }
    }

    private func read(_ c: NWConnection) {
        c.receiveMessage { [weak self] data, _, _, err in
            guard let self else { return }
            if let data, let msg = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                self.take(msg)
            }
            if err == nil { self.read(c) } else { c.cancel() }
        }
    }

    /// Lets go of everything when the phone has gone quiet with a key down.
    private func tickQuiet() {
        queue.asyncAfter(deadline: .now() + 0.3) { [weak self] in
            guard let self else { return }
            if (!self.held.isEmpty || !self.buttons.isEmpty),
               Date().timeIntervalSince(self.lastHeard) > self.quietS {
                Log.say("game hands: the phone went quiet, letting go")
                self.letGo()
            }
            self.tickQuiet()
        }
    }

    // MARK: - one message

    private func take(_ msg: [String: Any]) {
        lastHeard = Date()
        if let what = msg["do"] as? String {
            switch what {
            case "open": DispatchQueue.main.async { self.open() }
            case "leave":
                letGo()
                DispatchQueue.main.async { self.leave() }
            case "let_go": letGo()
            default: break
            }
            return
        }
        if msg["beat"] != nil { return }
        guard let pid = target() else { return }
        if let name = msg["key"] as? String, let code = keys[name] {
            key(code, down: (msg["down"] as? Bool) ?? false, pid: pid)
        } else if let b = msg["button"] as? String, b == "left" || b == "right" {
            button(b, down: (msg["down"] as? Bool) ?? false, pid: pid)
        } else if let look = msg["look"] as? [Double], look.count == 2 {
            glide(dx: look[0], dy: look[1], pid: pid)
        }
    }

    // MARK: - which app

    /// The game, else its launcher, and only when it is the app in front.
    private func target() -> pid_t? {
        var pid: pid_t?
        DispatchQueue.main.sync {
            if let front = NSWorkspace.shared.frontmostApplication, Self.isMinecraft(front) {
                pid = front.processIdentifier
            }
        }
        return pid
    }

    static func isGame(_ a: NSRunningApplication) -> Bool {
        // The launcher runs the game on its own Java, kept under
        // ~/Library/Application Support/minecraft/runtime.
        // Only that: a name check took "Minecraft Launcher" for the game on
        // 2026-11-08, embedded the launcher, and hid the TV app.
        (a.executableURL?.path ?? "").contains("/minecraft/runtime/")
    }

    static func isMinecraft(_ a: NSRunningApplication) -> Bool {
        // The launcher's first run updates itself in a helper of its own
        // ("nativeUpdater"), from inside the same bundle.
        isGame(a) || a.bundleIdentifier == "com.mojang.minecraftlauncher"
            || (a.executableURL?.path ?? "").hasPrefix("/Applications/Minecraft.app/")
    }

    /// True while the TV app has stepped down for Minecraft.
    @MainActor private var aside = false

    @MainActor private func stepAside(_ on: Bool) {
        aside = on
        for case let w as StageWindow in NSApp.windows { w.stepAside(on) }
    }

    @MainActor private var embedding = false

    /// The game has the keys: bring this app back over it without taking
    /// them, and show the game's window inside it (GameScreen). With no
    /// screen recording grant the game plays in its own window instead.
    @MainActor private func embed(_ game: NSRunningApplication) {
        guard aside, !embedding, !GameScreen.shared.showing, !game.isTerminated,
              let stage = NSApp.windows.first(where: { $0 is StageWindow }) else { return }
        embedding = true
        NSApp.unhideWithoutActivation()
        stepAside(false)
        aside = true                       // still the game's turn
        Task { @MainActor in
            let ok = await GameScreen.shared.show(pid: game.processIdentifier, in: stage)
            self.embedding = false
            guard self.aside else { await GameScreen.shared.hide(); return }   // Home came first
            if !ok {
                for case let w as StageWindow in NSApp.windows { w.stepAside(true) }
                NSApp.hide(nil)
            }
        }
    }

    /// When the last Minecraft process quits, the TV app takes the screen
    /// back, so a closed game never leaves the TV on the Mac's desktop.
    @MainActor private func watchForQuit() {
        // The game started from the launcher, or got the screen back: once
        // its window is up, draw it inside this app.
        NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
        ) { [weak self] note in
            guard let app = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication,
                  Self.isGame(app) else { return }
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { self?.embed(app) }
        }
        NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didTerminateApplicationNotification, object: nil, queue: .main
        ) { [weak self] note in
            let gone = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
            MainActor.assumeIsolated {
                // The game quitting is enough: the launcher stays open after
                // it, and the TV was left showing the launcher.
                let game = gone.map(Self.isGame) ?? false
                guard let self, game || (self.aside
                      && !NSWorkspace.shared.runningApplications.contains(where: Self.isMinecraft)) else { return }
                self.leave()
                // The room still shows Minecraft's "Opening on this Mac"
                // page; with the game gone, the TV goes Home.
                if game { Home.post("/tvos/api/actions", ["actions": [["type": "home"]]]) }
                Log.say("game hands: Minecraft quit, the TV is back")
            }
        }
    }

    /// Stops or starts the game's process: stopped, it makes no sound,
    /// draws nothing and costs nothing, and starts again where it was.
    static func freeze(_ app: NSRunningApplication, _ on: Bool) {
        let pid = app.processIdentifier
        guard pid > 0 else { return }
        kill(pid, on ? SIGSTOP : SIGCONT)
        Log.say("game hands: the game \(on ? "frozen" : "running again")")
    }

    /// Minecraft's own record of whether it plays full screen (F11 flips
    /// it and the game writes it down).
    static func fullScreen() -> Bool {
        let f = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/minecraft/options.txt")
        guard let text = try? String(contentsOf: f, encoding: .utf8) else { return false }
        return text.split(separator: "\n").contains("fullscreen:true")
    }

    /// F11, Minecraft's full screen key. It lands only while the game is
    /// the active app, like every other key here.
    private func f11(_ pid: pid_t) {
        for down in [true, false] {
            CGEvent(keyboardEventSource: nil, virtualKey: 103, keyDown: down)?.postToPid(pid)
        }
    }

    // How the game and the TV app trade the screen (2026-11-08, found by
    // trying on the Mini). macOS would not let this app bring the game
    // forward: activate() said yes and the game stayed behind. A full
    // screen game also lives on a Space of its own, where this app's
    // window cannot go. What does work: hiding apps, hiding this app (macOS
    // then gives the screen to the next visible app), and keys reaching
    // the game while it is the active app. So the game plays in a window
    // the size of the TV (options.txt fullscreen:false, set on the Mini),
    // waits under this window on Home, and gets the screen back when this
    // app hides. A game found full screen leaves it on Home with F11, if
    // it is active, or is hidden.

    @MainActor private func open() {
        stepAside(true)
        let apps = NSWorkspace.shared.runningApplications
        if let game = apps.first(where: Self.isGame) {
            Self.freeze(game, false)
            for app in apps where app != game && app != .current && app.activationPolicy == .regular {
                app.hide()
            }
            game.unhide()
            game.activate(options: [.activateAllWindows])
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                NSApp.hide(nil)
                Log.say("game hands: back to the game")
            }
            // The game is active now (the observer usually embeds it first).
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in self?.embed(game) }
            return
        }
        let launcher = URL(fileURLWithPath: "/Applications/Minecraft.app")
        NSWorkspace.shared.openApplication(at: launcher, configuration: .init()) { _, err in
            Log.say("game hands: opened the launcher" + (err.map { " (\($0.localizedDescription))" } ?? ""))
        }
    }

    /// The TV app in front again. The game keeps running behind it, so
    /// Minecraft on the phone comes back to the same world.
    @MainActor private func leave() {
        // The server sends this on every Home and every app, so it acts
        // only while Minecraft runs, in front or not.
        let running = NSWorkspace.shared.runningApplications.filter(Self.isMinecraft)
        guard aside || !running.isEmpty else { return }
        Task { await GameScreen.shared.hide() }
        let game = running.first(where: Self.isGame)
        if let game, game.isActive, Self.fullScreen() {
            f11(game.processIdentifier)
            Log.say("game hands: the game leaves full screen")
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in self?.backToTV() }
        } else {
            backToTV()
        }
    }

    @MainActor private func backToTV() {
        for app in NSWorkspace.shared.runningApplications where Self.isMinecraft(app) {
            // Hidden, the game pauses and no key reaches it; a full screen
            // one also loses its Space. The tile unhides it.
            app.hide()
            // Frozen too: Minecraft plays its music in the pause menu, and
            // there is no way to mute one app from outside (2026-11-08: "the
            // Minecraft music plays in the background").
            if Self.isGame(app) { Self.freeze(app, true) }
        }
        NSApp.unhide(nil)             // open() hid this app to give the game the screen
        stepAside(false)
        NSApp.activate(ignoringOtherApps: true)
        Log.say("game hands: back to the TV")
    }

    // MARK: - the keys and the mouse

    private func key(_ code: CGKeyCode, down: Bool, pid: pid_t) {
        if down == held.contains(code) { return }      // a repeat changes nothing
        if down { held.insert(code) } else { held.remove(code) }
        guard let e = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down) else { return }
        if let f = modifiers[code] {
            if down { flags.insert(f) } else { flags.remove(f) }
            e.type = .flagsChanged
        }
        e.flags = flags
        e.postToPid(pid)
    }

    private func here() -> CGPoint { CGEvent(source: nil)?.location ?? .zero }

    private func button(_ b: String, down: Bool, pid: pid_t) {
        if down == buttons.contains(b) { return }
        if down { buttons.insert(b) } else { buttons.remove(b) }
        let left = b == "left"
        let type: CGEventType = left ? (down ? .leftMouseDown : .leftMouseUp)
                                     : (down ? .rightMouseDown : .rightMouseUp)
        guard let e = CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: here(),
                              mouseButton: left ? .left : .right) else { return }
        e.setIntegerValueField(.mouseEventClickState, value: 1)
        e.flags = flags
        deliver(e, pid: pid)
    }

    /// A mouse event as a real mouse while Minecraft is in front, which is
    /// the only way it lands; straight to the process otherwise (a let-go
    /// for a game behind the TV app must not click anything else).
    private func deliver(_ e: CGEvent, pid: pid_t) {
        if NSWorkspace.shared.frontmostApplication?.processIdentifier == pid {
            e.post(tap: .cghidEventTap)
        } else {
            e.postToPid(pid)
        }
    }

    /// One look from the phone, spread over four small moves 12 ms apart.
    /// The phone sends at most 20 a second, and one jump per send stutters.
    private func glide(dx: Double, dy: Double, pid: pid_t) {
        let steps = 3                      // over 12 ms, inside the phone's 20 ms gap
        var sentX = 0, sentY = 0
        for i in 1...steps {
            let x = Int((dx * Double(i) / Double(steps)).rounded()) - sentX
            let y = Int((dy * Double(i) / Double(steps)).rounded()) - sentY
            sentX += x; sentY += y
            queue.asyncAfter(deadline: .now() + .milliseconds(6 * (i - 1))) { [weak self] in
                self?.move(dx: x, dy: y, pid: pid)
            }
        }
    }

    private func move(dx: Int, dy: Int, pid: pid_t) {
        if dx == 0 && dy == 0 { return }
        // The cursor moves too, so a menu in the game (the inventory) has
        // a pointer to follow. While Minecraft holds the mouse, it reads
        // the deltas and puts the cursor back itself.
        let bounds = CGDisplayBounds(CGMainDisplayID())
        let at = here()
        let to = CGPoint(x: min(max(at.x + CGFloat(dx), bounds.minX), bounds.maxX - 1),
                         y: min(max(at.y + CGFloat(dy), bounds.minY), bounds.maxY - 1))
        CGWarpMouseCursorPosition(to)
        let type: CGEventType = buttons.contains("left") ? .leftMouseDragged
            : buttons.contains("right") ? .rightMouseDragged : .mouseMoved
        guard let e = CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: to,
                              mouseButton: buttons.contains("right") ? .right : .left) else { return }
        e.setIntegerValueField(.mouseEventDeltaX, value: Int64(dx))
        e.setIntegerValueField(.mouseEventDeltaY, value: Int64(dy))
        e.flags = flags
        deliver(e, pid: pid)
    }

    /// Every key and button up, sent to whatever Minecraft is running, in
    /// front or not, so nothing stays held behind the TV app.
    private func letGo() {
        var pid: pid_t?
        DispatchQueue.main.sync {
            pid = NSWorkspace.shared.runningApplications.first(where: Self.isMinecraft)?.processIdentifier
            if let front = NSWorkspace.shared.frontmostApplication, Self.isMinecraft(front) {
                pid = front.processIdentifier
            }
        }
        guard let pid else { held.removeAll(); buttons.removeAll(); flags = []; return }
        for code in held { key(code, down: false, pid: pid) }
        for b in buttons { button(b, down: false, pid: pid) }
        held.removeAll(); buttons.removeAll(); flags = []
    }
}
