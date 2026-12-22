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
    /// Held for the life of the app: App Nap resumes the moment this is
    /// released, so it must not be a local.
    private var activity: NSObjectProtocol?

    private var window: StageWindow?
    private var audio: AudioEngine?
    private var gate: WakeGateClient?
    private var voice: Voice?
    private var speaker: Speaker?

    func applicationDidFinishLaunching(_ note: Notification) {
        // Before any web view: Netflix's saved keys come from a file, not the
        // keychain, so no rebuild puts a password dialog on the TV.
        WebCryptoKey.install()
        let target = NSScreen.burseTarget()
        log("screen \(target.localizedName) \(Int(target.frame.width))x\(Int(target.frame.height))")
        Reporter.shared.set("screen", ["name": target.localizedName,
                                       "w": Int(target.frame.width),
                                       "h": Int(target.frame.height)])
        Reporter.shared.set("windowed", Config.windowSize != nil)

        // Whether macOS thinks this window is on screen, always, not only in
        // the borrow posture below.
        //
        // WebKit throttles a page it believes nobody can see: timers slow and
        // CSS animations stop being given frames. That reads from the room as
        // "the animation freezes", while everything else keeps working,
        // because the state feed is a network read and does not need frames.
        // It is the one explanation that fits an appliance whose screen is
        // stuck and whose logs are perfectly healthy, and until now there was
        // no way to tell it apart from a slow machine.
        let sayVisible = { @Sendable in
            MainActor.assumeIsolated {
                Reporter.shared.set("occlusion",
                                    NSApp.occlusionState.contains(.visible)
                                        ? "visible" : "hidden")
            }
        }
        DispatchQueue.main.async(execute: sayVisible)
        NotificationCenter.default.addObserver(
            forName: NSApplication.didChangeOcclusionStateNotification,
            object: nil, queue: .main) { _ in sayVisible() }
        // Which machine this is, in the terms that change behaviour. Printed
        // because every question about the microphone so far has turned out to
        // be a question about which of these was wrong.
        Reporter.shared.set("role", ["id": Config.micDeviceID,
                                     "room": Config.inRoom,
                                     "dock": Config.micIsDock,
                                     "borrow": Config.micBorrow,
                                     "speak_here": Config.speakHere])
        log("role \(Config.micDeviceID): room=\(Config.inRoom) "
            + "dock=\(Config.micIsDock) borrow=\(Config.micBorrow) "
            + "speak_here=\(Config.speakHere)")
        Reporter.shared.start()
        // The phone's Minecraft pad (GameHands.swift, homectl/mcpad.py).
        GameHands.shared.start()

        let w = StageWindow(screen: target)
        w.load(Config.stageURL)
        if HiddenRun.on { w.orderFrontRegardless() } else { w.makeKeyAndOrderFront(nil) }
        window = w
        Shot.shared.start(w)
        // The strip behind the TV copies a video that plays in the panel.
        VideoSync.shared.start(w.panel)

        // Keep working while something covers the window.
        //
        // App Nap suspends timers and network activity in an app nobody is
        // looking at, and the stage page is a long poll: it managed exactly
        // one round trip after every launch and then stopped, while the
        // window stayed up, the log stayed clean and the status file stayed
        // fresh. Burse simply stopped obeying, with every visible sign of
        // health. This is the documented way to say the work is not idle.
        //
        // AllowingIdleSystemSleep on purpose. Plain .userInitiated also holds
        // the whole machine awake, which is wrong for a laptop that lives in
        // a bag; the room appliance on the Mini is plugged into a television
        // and never idles anyway.
        activity = ProcessInfo.processInfo.beginActivity(
            options: [.userInitiatedAllowingIdleSystemSleep],
            reason: "the stage holds a long poll for the room")

        if !HiddenRun.on { NSApp.activate(ignoringOtherApps: true) }
        CursorHider.start()

        // Where the window was last seated, so a notification that changes
        // nothing costs nothing. Boxed because the observer closure outlives
        // this scope and is not allowed to capture mutable state.
        let lastSeat = Text("")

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
                    // macOS sends this for changes that are none of our
                    // business: a menu bar redraw, a colour profile, another
                    // display waking. It arrived nineteen times in a row and
                    // buried every real line in the log. Re-seat and say so
                    // only when the screen this window lives on actually
                    // moved or resized.
                    let seat = "\(t.localizedName) \(NSStringFromRect(t.frame))"
                    guard seat != lastSeat.value else { return }
                    lastSeat.value = seat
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
        // Replaced below when the microphone is borrowed, which also needs to
        // know whether a conversation is open.
        gate.onState = { state in
            Log.say("room \(state)")
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    NSApp.windows.compactMap { $0 as? StageWindow }
                        .first?.panel.chrome.mood(state)
                }
            }
        }

        // Where the answer comes out. The room speaks through homectl on the
        // room's speaker; anywhere else the answer arrives here as text and
        // has to be said locally, or it is silently dropped and the machine
        // looks deaf while it is hearing perfectly.
        if Config.speakHere {
            // Two ways his voice arrives, and both end up on this speaker.
            // `say` is a finished sentence from the ask-and-answer path.
            // Binary frames are a live conversation, streaming as he talks.
            let voice = Voice()
            let speaker = Speaker()
            gate.onSay = { [weak voice] line in voice?.say(line) }
            gate.onAudio = { [weak speaker] pcm in speaker?.play(pcm) }
            gate.onFlush = { [weak speaker] in speaker?.flush() }
            gate.onEarcon = { [weak speaker] kind in speaker?.earcon(kind) }
            // The microphone stays shut while this machine talks, so its own
            // voice is never posted back as something it heard.
            gate.muted = { [weak voice, weak speaker] in
                (voice?.isSpeaking ?? false) || (speaker?.isPlaying ?? false)
            }
            self.voice = voice
            self.speaker = speaker
            Reporter.shared.set("voice", "local")
        } else {
            Reporter.shared.set("voice", "room")
        }

        // The microphone follows the window.
        //
        // A borrower outranks the room's own microphone in ears.py, and this
        // app runs at login, so borrowing for the life of the process would
        // take the bedroom's ear and never give it back. Hidden or minimised
        // means Chris is not looking at Burse, so Burse is not listening to
        // Chris. On the Mini none of this runs: the appliance IS the room and
        // holds the microphone outright.
        if Config.micBorrow {
            // Cached, not asked for on the spot.
            //
            // `wantsMic` is read inside the socket's hello, which runs on
            // URLSession's queue after a reconnect, and NSApp.occlusionState
            // is main-actor only. Reaching for it there with assumeIsolated
            // does not read the wrong value, it traps: the app died on every
            // wake-gate reconnect, launchd restarted it, and two instances
            // then raced over the same log and status file. Nothing came out
            // at all, so it looked like code that never ran.
            //
            // The notification arrives on the main queue, so that is the one
            // place allowed to touch AppKit. Everyone else reads the box.
            let visible = Flag(true)
            gate.wantsMic = { visible.value }

            // Settle before acting, and never let go mid-sentence.
            //
            // Occlusion fires while a window is still moving, so a drag past
            // the stage produced take, release, take, release inside three
            // seconds. Each one is a handover on the Mini, and one of them
            // landing mid-question takes the microphone away from Chris while
            // he is using it. Two things fix that: wait for the state to hold
            // still, and refuse to hand back while a conversation is open.
            // Taking the microphone is still immediate; only giving it back
            // waits, because being deaf is the expensive direction.
            let talking = Flag(false)
            gate.onState = { state in
                Log.say("room \(state)")
                talking.value = ["wake", "live", "listening"].contains(state)
                // Jarvis stays visible while he is showing something. Before
                // this, a page came up and he disappeared: the room stopped
                // looking like his and started looking like a browser
                // somebody left open.
                DispatchQueue.main.async {
                    MainActor.assumeIsolated {
                        NSApp.windows.compactMap { $0 as? StageWindow }
                            .first?.panel.chrome.mood(state)
                    }
                }
            }
            let settle = Pending()
            NotificationCenter.default.addObserver(
                forName: NSApplication.didChangeOcclusionStateNotification,
                object: nil, queue: .main) { [weak gate] _ in
                    MainActor.assumeIsolated {
                        let want = NSApp.occlusionState.contains(.visible)
                        visible.value = want
                        settle.cancel()
                        if want {
                            Reporter.shared.set("mic_wanted", true)
                            gate?.borrow(true)
                            return
                        }
                        let work = DispatchWorkItem {
                            guard !visible.value else { return }
                            if talking.value {
                                // Still mid-conversation. The window being
                                // covered is not a reason to stop listening
                                // to someone who is talking to you.
                                return Log.say("still talking; keeping the mic")
                            }
                            Reporter.shared.set("mic_wanted", false)
                            gate?.borrow(false)
                        }
                        settle.hold(work)
                        DispatchQueue.main.asyncAfter(deadline: .now() + 2.5,
                                                      execute: work)
                    }
            }
            Reporter.shared.set("mic_wanted", true)
        }

        gate.connect()
        self.gate = gate

        let audio = AudioEngine()
        audio.onFrames = { [weak gate] data in gate?.send(data) }
        // Nothing captured: AppDelegate is not Sendable, and the only thing
        // this needs to do is say what happened.
        audio.start { result in
            switch result {
            case .success:
                Log.say("microphone open, echo cancellation "
                        + (AudioEngine.voiceProcessing ? "on" : "off"))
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
        Timer.scheduledTimer(withTimeInterval: 5, repeats: true) {
            [weak audio, weak gate, weak voice = self.voice,
             weak speaker = self.speaker] _ in
            if let audio { Reporter.shared.set("audio", audio.stats) }
            if let gate { Reporter.shared.set("gate_stats", gate.stats) }
            if let voice { Reporter.shared.set("voice_stats", voice.stats) }
            if let speaker { Reporter.shared.set("speaker", speaker.stats) }
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { false }

    /// Clicking the Dock icon brings the stage back.
    ///
    /// The window is closable in windowed mode and the app keeps running, so
    /// without this Burse would be alive with no way to reach him short of
    /// unloading the LaunchAgent. It also matters for the microphone: the
    /// loan follows what is on screen, so getting the window back is how you
    /// get his ear back.
    func applicationShouldHandleReopen(_ app: NSApplication,
                                       hasVisibleWindows visible: Bool) -> Bool {
        if !visible, let w = window ?? NSApp.windows.compactMap({ $0 as? StageWindow }).first {
            w.makeKeyAndOrderFront(nil)
        }
        app.activate(ignoringOtherApps: true)
        return true
    }

    private func log(_ msg: String) { Log.say(msg) }
}

/// The one piece of work waiting to run, cancellable.
///
/// A plain `var` captured by an escaping closure is a data race the compiler
/// will not allow, and rightly: the notification can fire again while the
/// previous one is still in flight.
final class Pending: @unchecked Sendable {
    private let lock = NSLock()
    private var item: DispatchWorkItem?
    func hold(_ next: DispatchWorkItem) {
        lock.lock(); item = next; lock.unlock()
    }
    func cancel() {
        lock.lock(); let old = item; item = nil; lock.unlock()
        old?.cancel()
    }
}

/// One boolean, readable from any thread.
///
/// Exists because the alternative is asking AppKit from whatever queue happens
/// to be calling, and AppKit answers that with a trap rather than an answer.
final class Flag: @unchecked Sendable {
    private let lock = NSLock()
    private var stored: Bool
    init(_ value: Bool) { stored = value }
    var value: Bool {
        get { lock.lock(); defer { lock.unlock() }; return stored }
        set { lock.lock(); stored = newValue; lock.unlock() }
    }
}

/// One string, same reasoning as Flag: a closure that outlives its scope
/// needs somewhere to remember, and it cannot capture a `var`.
final class Text: @unchecked Sendable {
    private let lock = NSLock()
    private var stored: String
    init(_ value: String) { stored = value }
    var value: String {
        get { lock.lock(); defer { lock.unlock() }; return stored }
        set { lock.lock(); stored = newValue; lock.unlock() }
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
// The room appliance is furniture: no Dock icon and no menu bar, because
// nobody clicks it. A laptop window is not furniture. Without a Dock icon it
// cannot be brought back once something covers it, it is absent from Cmd-Tab,
// and since the microphone loan follows what is on screen, unreachable would
// also mean deaf.
app.setActivationPolicy(Config.windowSize == nil || Config.hidden ? .accessory : .regular)
app.run()
