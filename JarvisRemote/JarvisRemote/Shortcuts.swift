import AppIntents

/// What Siri hears without any setup: "Pause the TV with Jarvis", "Open
/// Netflix on the TV with Jarvis". The same actions show in the Shortcuts
/// app, in Spotlight and on the Action button. Every phrase has to name the
/// app; that is Siri's rule, not ours.
struct JarvisShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: PlayPauseTV(), phrases: [
            "Pause the TV with \(.applicationName)",
            "Play the TV with \(.applicationName)",
            "Play or pause with \(.applicationName)",
        ], shortTitle: "Play or pause", systemImageName: "playpause.fill")
        AppShortcut(intent: OpenAppOnTV(), phrases: [
            "Open \(\.$app) on the TV with \(.applicationName)",
            "Put on \(\.$app) with \(.applicationName)",
            "Open an app on the TV with \(.applicationName)",
        ], shortTitle: "Open an app", systemImageName: "tv")
        AppShortcut(intent: TVHome(), phrases: [
            "TV home with \(.applicationName)",
            "Close the app on the TV with \(.applicationName)",
        ], shortTitle: "TV home", systemImageName: "house.fill")
        AppShortcut(intent: TVVolume(), phrases: [
            "Turn the TV \(\.$way) with \(.applicationName)",
            "TV volume \(\.$way) with \(.applicationName)",
        ], shortTitle: "TV volume", systemImageName: "speaker.wave.2.fill")
        AppShortcut(intent: TVScreensaver(), phrases: [
            "Start the TV screensaver with \(.applicationName)",
        ], shortTitle: "Screensaver", systemImageName: "moon.fill")
        AppShortcut(intent: OpenLinkOnTV(), phrases: [
            "Open a link on the TV with \(.applicationName)",
        ], shortTitle: "Open a link", systemImageName: "link")
    }
}
