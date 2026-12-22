import AppKit

/// Settings the appliance reads at launch.
///
/// Everything is overridable by environment so the LaunchAgent plist stays the
/// one place the room is configured, and so a laptop can run the same binary
/// against the Mini without editing code.
enum Config {
    /// Where the stage page lives. homectl serves it with the token baked in.
    static var stageURL: URL {
        let raw = env("BURSE_STAGE_URL") ?? "http://127.0.0.1:18130/stage"
        return URL(string: raw) ?? URL(string: "about:blank")!
    }

    /// Which display the appliance owns.
    ///
    /// The Mini drives the TV over HDMI and may also have a desk monitor, so
    /// "main screen" is the wrong answer: main follows whichever display holds
    /// the menu bar, which is not necessarily the TV. Match by name when we can,
    /// fall back to an index, and only then to main.
    static var screenName: String? { env("BURSE_SCREEN_NAME") }
    static var screenIndex: Int? { env("BURSE_SCREEN_INDEX").flatMap(Int.init) }

    /// The local wake gate: ears.py, holding Chris's voice-trained verifier.
    /// Audio goes here and nowhere else until the wake word fires, which is
    /// the only thing standing between an idle room and a metered cloud
    /// session. Set BURSE_MIC=0 to run the stage with no microphone at all.
    static var wakeGateURL: URL? {
        guard (env("BURSE_MIC") ?? "1") != "0" else { return nil }
        let raw = env("BURSE_WAKE_URL") ?? "ws://127.0.0.1:18132"
        return URL(string: raw)
    }

    /// How this appliance introduces itself to the wake gate. The id is the
    /// identity ears.py pins the microphone to, so it must not drift.
    static var micDeviceID: String { env("BURSE_MIC_ID") ?? "burse-stage" }
    static var micDeviceName: String { env("BURSE_MIC_NAME") ?? "Stage" }

    /// The room token, for a wake gate reached over the network. The Mini
    /// talks to its own ear on loopback and needs none; the laptop's hello is
    /// refused without it. laptop.sh reads it out of the repo's .env.
    static var token: String { env("BURSE_TOKEN") ?? "" }

    /// Whether this machine IS the room.
    ///
    /// One knob, because the three settings below always move together and
    /// getting them out of step is silent. The Mini is the room: it holds the
    /// microphone permanently and answers out loud on the room speaker. A
    /// laptop is a person carrying a device: it borrows the microphone, gives
    /// it back when it quits, and expects the answer to come back to it rather
    /// than being spoken into an empty bedroom.
    static var inRoom: Bool { (env("BURSE_ROOM") ?? "1") != "0" }

    /// Claim the permanent microphone pin, the way the docked phone does.
    /// A laptop must not: the pin outlives the connection, so a visiting
    /// machine would keep the room's microphone after it walked out the door.
    static var micIsDock: Bool { flag("BURSE_MIC_DOCK") ?? inRoom }

    /// Hold the microphone only while this app is open. The loan ends by
    /// itself on disconnect, which is what makes borrowing safe.
    static var micBorrow: Bool { flag("BURSE_MIC_BORROW") ?? !inRoom }

    /// Speak the answer through this machine's own speaker.
    ///
    /// The room answers on the room's speaker, through homectl, because that
    /// is where the person is. Anywhere else the answer arrives as text on the
    /// socket and would be silently dropped, which reads exactly like a dead
    /// microphone.
    static var speakHere: Bool { flag("BURSE_SPEAK_HERE") ?? !inRoom }

    /// A named macOS voice, if Chris wants a specific one. Absent, the system
    /// default for the user's language.
    static var voiceName: String? { env("BURSE_VOICE") }

    /// How often the stage photographs itself, in seconds. 0 turns it off.
    /// Three is a compromise: a trial wants the screen as it was a moment
    /// after the answer, and a 1080p snapshot is not free on an appliance
    /// whose real job is running the room.
    static var shotEvery: Double {
        Double(env("BURSE_SHOT_S") ?? "") ?? 3.0
    }

    /// Run in an ordinary window instead of owning a display.
    ///
    /// The appliance is borderless and fullscreen because it is furniture. On
    /// a laptop that is hostile: it covers the work. Set BURSE_WINDOW to a size
    /// like 1280x800 and it behaves like an app, which is what the simulator
    /// needs. Absent, it is furniture, as on the Mini.
    static var windowSize: NSSize? {
        guard let raw = env("BURSE_WINDOW") else { return nil }
        let parts = raw.lowercased().split(separator: "x")
        guard parts.count == 2, let w = Double(parts[0]), let h = Double(parts[1])
        else { return nil }
        return NSSize(width: w, height: h)
    }

    /// In a window: shrink an app's page by this much, and keep the window
    /// above the others, in a corner.
    ///
    /// For a test that opens a real site (tools/streaming_qa.py). A small
    /// window whose page still sees the TV's 1536 by 864 is BURSE_WINDOW=768x432
    /// with BURSE_ZOOM=0.5. BURSE_FRONT=1 keeps it in view: WebKit stops the
    /// clock of a page that is covered, and a feed that scrolls by animation
    /// then never moves (Instagram Reels, 2026-10-04). Both mean nothing on
    /// the Mini, where the app owns the whole display.
    static var windowZoom: Double {
        max(0.25, min(3.0, Double(env("BURSE_ZOOM") ?? "") ?? 1.0))
    }
    /// In a window nobody sees, for a test on a Mac in use (HiddenRun.swift).
    /// Only together with BURSE_WINDOW, so never on the Mini.
    static var hidden: Bool { windowSize != nil && (flag("BURSE_HIDDEN") ?? false) }
    static var windowFloats: Bool { flag("BURSE_FRONT") ?? false }
    /// Ultra scroll's feeds play even when nobody can see the window. For a
    /// test on a laptop whose screen is locked (tools/ultra_qa.py): macOS
    /// counts the window as covered, and WebKit pauses every video in it.
    /// Never on the Mini, where the TV is the window and is always seen.
    static var alwaysVisible: Bool { flag("BURSE_ALWAYS_VISIBLE") ?? false }

    /// Every page in the browser panel is muted, and stays muted.
    ///
    /// For a test on a laptop that opens the real YouTube or TikTok
    /// (tools/streaming_qa.py), which would otherwise play out loud. The
    /// room's `/stage/silence` is not this: it suspends all playback, so
    /// nothing the test presses could play. Absent, as on the Mini, a page
    /// keeps its own sound.
    static var quietPages: Bool { flag("BURSE_QUIET") ?? false }

    /// A room appliance has no cursor. Off by default; set to 0 while debugging.
    static var hideCursor: Bool {
        // Never in a window: it is not the only thing on the screen.
        windowSize == nil && (env("BURSE_HIDE_CURSOR") ?? "1") != "0"
    }

    /// The camera recorder's folder (guard.py's var/cam). A call writes
    /// `call` there so the recorder lets go of the camera (Calls.swift). A
    /// laptop has no recorder and no folder, so nothing is written.
    static var camDir: URL {
        if let dir = env("BURSE_CAM_DIR") { return URL(fileURLWithPath: dir) }
        return FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("apps/homectl/var/cam")
    }

    /// An explicitly set boolean, or nil to let the caller pick a default.
    /// Distinct from `env(...) != "0"` because "unset" and "set to false" are
    /// different answers when the default is not a constant.
    private static func flag(_ key: String) -> Bool? {
        guard let v = env(key) else { return nil }
        return v != "0" && v.lowercased() != "false"
    }

    private static func env(_ key: String) -> String? {
        guard let v = ProcessInfo.processInfo.environment[key], !v.isEmpty else { return nil }
        return v
    }
}
