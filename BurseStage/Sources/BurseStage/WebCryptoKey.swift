import Foundation
import WebKit

/// The key WebKit seals a site's saved WebCrypto keys with. Netflix keeps its
/// keys in IndexedDB, so the first Netflix load needs this key.
///
/// Left to itself, WebKit keeps that key in the login keychain, and macOS
/// asks for the keychain password before it hands it over. The app is signed
/// with no identity (`build.sh`, `codesign -s -`), so the keychain knows it
/// by its exact bytes: every rebuild is a new app, and "Always Allow" lasts
/// only until the next one. Chris typed the password on 2026-10-04, 10-10
/// and 10-26, each time on the first Netflix load after a rebuild, and the
/// TV sat behind the dialog until he did.
///
/// So the app keeps its own key in a file and hands it to WebKit, and the
/// keychain is never asked. `set_delegate:` and `webCryptoMasterKey:` are
/// WebKit's private names, checked on macOS 26.2 (the Mini) and 27 on
/// 2026-10-26. If Apple renames them, WebKit goes back to the keychain and
/// the pop-up returns. Nothing else breaks.
///
/// A new key cannot open what the keychain's key sealed, so Netflix may ask
/// to sign in once after this lands.
enum WebCryptoKey {
    static let file = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/BurseStage/webcrypto-master-key")

    /// 16 bytes, the size WebKit makes its own. Nil when the file cannot be
    /// written: a fresh key each launch would lose every saved key at every
    /// restart, which is worse than the pop-up.
    static let key: Data? = {
        if let saved = try? Data(contentsOf: file), saved.count == 16 {
            Log.say("webcrypto: key from \(file.path)")
            return saved
        }
        let made = Data((0..<16).map { _ in UInt8.random(in: .min ... .max) })
        try? FileManager.default.createDirectory(
            at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        guard FileManager.default.createFile(atPath: file.path, contents: made,
                                             attributes: [.posixPermissions: 0o600])
        else {
            Log.say("webcrypto: cannot write \(file.path), the keychain will ask")
            return nil
        }
        Log.say("webcrypto: made a new key at \(file.path)")
        return made
    }()

    /// WebKit holds its delegate weakly, so this one lives as long as the app.
    /// No state of its own, so any thread may call it.
    private final class Hook: NSObject, @unchecked Sendable {
        @objc(webCryptoMasterKey:)
        func webCryptoMasterKey(_ done: @escaping (Data?) -> Void) {
            done(WebCryptoKey.key)
        }
    }
    private static let hook = Hook()

    /// Call before the first web view. Every web view here uses the default
    /// data store, so this one hook covers the stage, the panel and Ultra
    /// scroll, and any page they open.
    @MainActor static func install() {
        let store = WKWebsiteDataStore.default()
        let set = NSSelectorFromString("set_delegate:")
        guard store.responds(to: set) else {
            Log.say("webcrypto: this WebKit has no key hook, the keychain will ask")
            return
        }
        _ = store.perform(set, with: hook)
    }
}
