import AppKit

/// BurseStage: Burse's presence in the bedroom.
///
/// The window opens fullscreen on the TV, shows the stage page, and holds the
/// browser panel that draws over it. Audio and the gateway node connection land
/// in later milestones, and each one is independently testable.
///
/// This runs as a LaunchAgent in Chris's login session, not over ssh. That is
/// not incidental: a GUI app needs the Aqua session, and macOS will only hold a
/// TCC grant (screen, later microphone) against a bundle identifier, which is
/// why this ships as BurseStage.app rather than a bare binary.
final class AppDelegate: NSObject, NSApplicationDelegate {
    private var window: StageWindow?
    private var audio: AudioEngine?
    private var gate: WakeGateClient?

    func applicationDidFinishLaunching(_ note: Notification) {
        let target = NSScreen.burseTarget()
        log("screen \(target.localizedName) \(Int(target.frame.width))x\(Int(target.frame.height))")
        Reporter.shared.set("screen", ["name": target.localizedName,
                                       "w": Int(target.frame.width),
                                       "h": Int(target.frame.height)])
        Reporter.shared.set("windowed", Config.windowSize != nil)
        Reporter.shared.start()

        let w = StageWindow(screen: target)
        w.load(Config.stageURL)
        w.makeKeyAndOrderFront(nil)
        window = w

        NSApp.activate(ignoringOtherApps: true)
        if Config.hideCursor { NSCursor.hide() }

        // A display can be re-arranged, unplugged, or wake up smaller than it
        // went to sleep. Re-seat the window rather than leaving it stranded at
        // an old frame on a screen that no longer exists.
        NotificationCenter.default.addObserver(
            forName: NSApplication.didChangeScreenParametersNotification,
            object: nil, queue: .main) { _ in
                // queue: .main runs this on the main thread, but the compiler
                // cannot prove that, so say so rather than silence it. Nothing
                // is captured: AppDelegate is not Sendable, and the window is
                // reachable through NSApp anyway.
                MainActor.assumeIsolated {
                    guard let w = NSApp.windows.compactMap({ $0 as? StageWindow }).first
                    else { return }
                    let t = NSScreen.burseTarget()
                    Log.say("screens changed; re-seating on \(t.localizedName)")
                    w.reseat(to: t.frame)
                }
        }

        startListening()
        log("ready at \(Config.stageURL.absoluteString)")
    }

    /// The microphone, and the local gate it feeds.
    ///
    /// Order matters: the socket connects first and retries on its own, so the
    /// app is not waiting on ears.py to be up. Audio simply goes nowhere until
    /// it is. A refused microphone is logged and survived; the stage is still
    /// worth showing without ears.
    private func startListening() {
        guard let url = Config.wakeGateURL else {
            Reporter.shared.set("mic", "disabled")
            return log("microphone disabled")
        }
        let gate = WakeGateClient(url: url)
        gate.onState = { state in Log.say("room \(state)") }
        gate.connect()
        self.gate = gate

        let audio = AudioEngine()
        audio.onFrames = { [weak gate] data in gate?.send(data) }
        // Nothing captured: AppDelegate is not Sendable, and the only thing
        // this needs to do is say what happened.
        audio.start { result in
            switch result {
            case .success:
                Log.say("microphone open, echo cancellation on")
                Reporter.shared.set("mic", "open")
            case .failure(let error):
                Log.say("microphone unavailable: \(error.localizedDescription)")
                Reporter.shared.set("mic", "unavailable: \(error.localizedDescription)")
            }
        }
        self.audio = audio

        // Publish what the microphone and the socket have actually done. "open"
        // and "connected" both proved to be claims rather than observations:
        // they were true while not one byte reached ears.py.
        Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak audio, weak gate] _ in
            if let audio { Reporter.shared.set("audio", audio.stats) }
            if let gate { Reporter.shared.set("gate_stats", gate.stats) }
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { false }

    private func log(_ msg: String) { Log.say(msg) }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
// .accessory, not .regular: no Dock icon and no menu bar for an appliance that
// nobody clicks. It still takes key status, so the web view stays live.
app.setActivationPolicy(.accessory)
app.run()
