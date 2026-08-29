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

    /// A room appliance has no cursor. Off by default; set to 0 while debugging.
    static var hideCursor: Bool {
        // Never in a window: it is not the only thing on the screen.
        windowSize == nil && (env("BURSE_HIDE_CURSOR") ?? "1") != "0"
    }

    private static func env(_ key: String) -> String? {
        guard let v = ProcessInfo.processInfo.environment[key], !v.isEmpty else { return nil }
        return v
    }
}
