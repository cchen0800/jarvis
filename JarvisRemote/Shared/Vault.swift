import Foundation
import Security

/// The phone's own key for the Mini, the Mini's Wi-Fi address and the room
/// the remote was last on. The app and its two extensions (the Control
/// Center buttons and the share sheet) all read them, so they live in one
/// Keychain group that each target names in its entitlements. None of them
/// leaves this phone except to the Mini.
enum Vault {
    private static let keyService = "com.chris.jarvisremote.device-key"
    private static let lanService = "com.chris.jarvisremote.lan"
    private static let roomService = "com.chris.jarvisremote.room"

    /// "TEAMID.com.chris.jarvisremote.shared" once Xcode signs the app with
    /// Chris's team. An unsigned build has no team and keeps to its own.
    static let group: String? = {
        guard let prefix = Bundle.main.object(forInfoDictionaryKey: "AppIdentifierPrefix") as? String,
              prefix.count > 1, prefix.hasSuffix(".") else { return nil }
        return prefix + "com.chris.jarvisremote.shared"
    }()

    /// This phone's key (homectl/devices.py). It is not the Mini's control
    /// token: forgetting the phone on the Mini shuts out this key only.
    static var deviceKey: String? {
        get { read(keyService) }
        set { write(keyService, newValue) }
    }

    /// Where the Mini is on the home Wi-Fi. The Mini says so at sign-in.
    static var lan: URL? {
        get { read(lanService).flatMap(URL.init(string:)) }
        set { write(lanService, newValue?.absoluteString) }
    }

    /// The room the remote was last on: what Siri and a button mean by "the TV".
    static var room: TVRoom {
        get { read(roomService).flatMap(TVRoom.init(rawValue:)) ?? .bedroom }
        set { if read(roomService) != newValue.rawValue { write(roomService, newValue.rawValue) } }
    }

    /// Before 2026-10-02 the app kept the key in its own Keychain group and
    /// the address in its settings, where the extensions cannot read them.
    /// This moves both into the shared group once.
    static func moveIn() {
        guard group != nil, !UserDefaults.standard.bool(forKey: "vault.shared") else { return }
        if let key = read(keyService) { write(keyService, key) }
        if let lan = UserDefaults.standard.url(forKey: "lan") { write(lanService, lan.absoluteString) }
        UserDefaults.standard.set(true, forKey: "vault.shared")
    }

    private static func query(_ service: String) -> [String: Any] {
        [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service]
    }

    private static func read(_ service: String) -> String? {
        var q = query(service)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess,
              let data = out as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    private static func write(_ service: String, _ value: String?) {
        // Every copy goes, in any group, so an old one never hides the new.
        SecItemDelete(query(service) as CFDictionary)
        guard let value else { return }
        var q = query(service)
        q[kSecValueData as String] = Data(value.utf8)
        // A Lock Screen button works while the phone is locked, after the
        // first unlock since it started.
        q[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        if let group { q[kSecAttrAccessGroup as String] = group }
        SecItemAdd(q as CFDictionary, nil)
    }
}
