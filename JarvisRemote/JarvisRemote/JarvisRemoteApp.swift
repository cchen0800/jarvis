import SwiftUI

/// Jarvis on the iPhone: the phone remote (web/remote.html) in a native app.
///
/// The remote itself stays one page, served by the Mini, so a fix to the page
/// reaches the app with no rebuild. The app adds what a page cannot do on its
/// own: real haptics, a screen with no browser bars, a sign-in that stays,
/// the volume buttons for the TV, and the TV from Siri, the Control Center,
/// the Lock Screen and the share sheet.
@main
struct JarvisRemoteApp: App {
    init() {
        // Siri, the Control Center buttons and the share sheet read the
        // phone's key from the Keychain group they share with the app.
        Vault.moveIn()
    }

    var body: some Scene {
        WindowGroup {
            RemoteScreen()
                .ignoresSafeArea()
                .background(Color(red: 5 / 255, green: 7 / 255, blue: 12 / 255))
                .preferredColorScheme(.dark)
                .statusBarHidden(false)
        }
    }
}
