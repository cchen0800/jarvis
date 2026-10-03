import AppIntents
import Foundation

// What Siri, the Shortcuts app, the Action button and the Control Center
// and Lock Screen buttons can ask of the TV. Each one sends the action the
// remote page sends for the same button (homectl/tvos.py validate), so the
// rooms needed no change. With no TV named, "the TV" is the room the remote
// was last on.

enum TVRoom: String, AppEnum {
    case bedroom, living

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "TV"
    static let caseDisplayRepresentations: [TVRoom: DisplayRepresentation] = [
        .bedroom: "Bedroom TV",
        .living: "Living room TV",
    ]

    /// The room's TV on the Mini (the living room's goes through the Mini to the P3).
    var api: String { self == .bedroom ? "/tvos/api" : "/living-room/api" }
    var name: String { self == .bedroom ? "bedroom TV" : "living room TV" }
}

/// The apps worth naming out loud. The ids are tvos.py's own.
enum TVApp: String, AppEnum {
    case netflix, youtube, hulu, hbo, disney, prime, apple, paramount, peacock
    case tiktok, instagram, spotify, applemusic, crunchyroll, tubi, twitch, plex, youtubetv

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "App"
    static let caseDisplayRepresentations: [TVApp: DisplayRepresentation] = [
        .netflix: "Netflix", .youtube: "YouTube", .hulu: "Hulu", .hbo: "HBO Max",
        .disney: "Disney+", .prime: "Prime Video", .apple: "Apple TV", .paramount: "Paramount+",
        .peacock: "Peacock", .tiktok: "TikTok", .instagram: "Instagram", .spotify: "Spotify",
        .applemusic: "Apple Music", .crunchyroll: "Crunchyroll", .tubi: "Tubi", .twitch: "Twitch",
        .plex: "Plex", .youtubetv: "YouTube TV",
    ]
}

enum TVVolumeWay: String, AppEnum {
    case up, down, mute

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Volume"
    static let caseDisplayRepresentations: [TVVolumeWay: DisplayRepresentation] = [
        .up: "Up", .down: "Down", .mute: "Mute",
    ]

    var key: String { self == .mute ? "mute" : "volume_" + rawValue }
}

struct PlayPauseTV: AppIntent {
    static let title: LocalizedStringResource = "Play or pause the TV"
    static let description = IntentDescription("Plays or pauses what is on the TV.")

    @Parameter(title: "TV") var room: TVRoom?

    init() {}
    init(room: TVRoom?) { self.room = room }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let said = try await Jarvis.send([["type": "key", "key": "play_pause"]], to: room ?? Vault.room)
        return .result(dialog: "\(said)")
    }
}

struct TVHome: AppIntent {
    static let title: LocalizedStringResource = "Go home on the TV"
    static let description = IntentDescription("Closes the app on the TV and shows the apps.")

    @Parameter(title: "TV") var room: TVRoom?

    init() {}
    init(room: TVRoom?) { self.room = room }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        try await Jarvis.send([["type": "home"]], to: room ?? Vault.room)
        return .result(dialog: "Home")
    }
}

struct TVVolume: AppIntent {
    static let title: LocalizedStringResource = "Change the TV's volume"
    static let description = IntentDescription("Turns the TV up or down, or mutes it.")

    @Parameter(title: "Volume", default: .up) var way: TVVolumeWay
    @Parameter(title: "TV") var room: TVRoom?

    init() {}
    init(way: TVVolumeWay, room: TVRoom?) { self.way = way; self.room = room }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let said = try await Jarvis.send([["type": "key", "key": way.key]], to: room ?? Vault.room)
        return .result(dialog: "\(said)")
    }
}

struct OpenAppOnTV: AppIntent {
    static let title: LocalizedStringResource = "Open an app on the TV"
    static let description = IntentDescription("Opens the app on the TV where it was left off.")

    @Parameter(title: "App") var app: TVApp
    @Parameter(title: "TV") var room: TVRoom?

    init() {}
    init(app: TVApp, room: TVRoom?) { self.app = app; self.room = room }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let said = try await Jarvis.send([["type": "launch", "service": app.rawValue, "resume": true]],
                                         to: room ?? Vault.room)
        return .result(dialog: "\(said)")
    }
}

struct OpenLinkOnTV: AppIntent {
    static let title: LocalizedStringResource = "Open a link on the TV"
    static let description = IntentDescription("Opens a web address on the TV, such as a YouTube video.")

    @Parameter(title: "Link") var link: URL
    @Parameter(title: "TV") var room: TVRoom?

    init() {}
    init(link: URL, room: TVRoom?) { self.link = link; self.room = room }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        // The room checks the link itself (tvos.checked_link) and refuses
        // anything that is not a public web page.
        let said = try await Jarvis.send([["type": "open", "url": link.absoluteString]], to: room ?? Vault.room)
        return .result(dialog: "\(said)")
    }
}

struct TVScreensaver: AppIntent {
    static let title: LocalizedStringResource = "Start the TV's screensaver"
    static let description = IntentDescription("Closes what is on the TV and starts its screensaver.")

    @Parameter(title: "TV") var room: TVRoom?

    init() {}
    init(room: TVRoom?) { self.room = room }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let here = room ?? Vault.room
        let action: [String: Any] = here == .bedroom ? ["type": "ambient"] : ["type": "standby", "scene": "auto"]
        let said = try await Jarvis.send([action], to: here)
        return .result(dialog: "\(said)")
    }
}

/// Opens the remote itself, for a button on the Lock Screen.
struct OpenRemote: AppIntent {
    static let title: LocalizedStringResource = "Open the remote"
    static let description = IntentDescription("Opens the Jarvis remote.")
    static let openAppWhenRun = true

    func perform() async throws -> some IntentResult { .result() }
}
