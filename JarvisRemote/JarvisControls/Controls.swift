import AppIntents
import SwiftUI
import WidgetKit

/// Buttons for the Control Center, the Lock Screen and the Action button
/// (iOS 18 controls). Each one presses the TV with no app open: the press
/// goes straight to the Mini over the home Wi-Fi (Shared/Jarvis.swift).
/// Adding one asks which TV it is for.
@main
struct JarvisControls: WidgetBundle {
    var body: some Widget {
        PlayPauseControl()
        HomeControl()
        MuteControl()
        RemoteControl()
    }
}

/// The TV a button is for, picked when Chris adds the button.
struct PickTV: ControlConfigurationIntent {
    static let title: LocalizedStringResource = "TV"

    @Parameter(title: "TV", default: .bedroom) var room: TVRoom

    func perform() async throws -> some IntentResult { .result() }
}

struct PlayPauseControl: ControlWidget {
    var body: some ControlWidgetConfiguration {
        AppIntentControlConfiguration(kind: "com.chris.jarvisremote.playpause", intent: PickTV.self) { pick in
            ControlWidgetButton(action: PlayPauseTV(room: pick.room)) {
                Label("Play or pause", systemImage: "playpause.fill")
            }
        }
        .displayName("Play or pause the TV")
        .description("Plays or pauses what is on the TV.")
    }
}

struct HomeControl: ControlWidget {
    var body: some ControlWidgetConfiguration {
        AppIntentControlConfiguration(kind: "com.chris.jarvisremote.home", intent: PickTV.self) { pick in
            ControlWidgetButton(action: TVHome(room: pick.room)) {
                Label("TV home", systemImage: "house.fill")
            }
        }
        .displayName("TV home")
        .description("Closes the app on the TV and shows the apps.")
    }
}

struct MuteControl: ControlWidget {
    var body: some ControlWidgetConfiguration {
        AppIntentControlConfiguration(kind: "com.chris.jarvisremote.mute", intent: PickTV.self) { pick in
            ControlWidgetButton(action: TVVolume(way: .mute, room: pick.room)) {
                Label("Mute the TV", systemImage: "speaker.slash.fill")
            }
        }
        .displayName("Mute the TV")
        .description("Mutes the TV, or turns the sound back on.")
    }
}

struct RemoteControl: ControlWidget {
    var body: some ControlWidgetConfiguration {
        StaticControlConfiguration(kind: "com.chris.jarvisremote.remote") {
            ControlWidgetButton(action: OpenRemote()) {
                Label("Remote", systemImage: "appletvremote.gen4.fill")
            }
        }
        .displayName("Jarvis remote")
        .description("Opens the remote.")
    }
}
