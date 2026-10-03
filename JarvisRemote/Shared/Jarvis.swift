import Foundation

/// One press for a room's TV from outside the remote page: Siri, a Control
/// Center or Lock Screen button, the share sheet. It goes straight to the
/// Mini over the home Wi-Fi with this phone's key, the way the app's page
/// does at home, and takes about 20 ms. Away from home the only way in is
/// the Google sign-in, which lives in the app, so it says so instead.
enum Jarvis {
    enum Trouble: LocalizedError {
        case notPaired, away, refused(String)

        var errorDescription: String? {
            switch self {
            case .notPaired: return "Open Jarvis once at home, so this phone can pair with the Mac mini."
            case .away: return "Jarvis answers on the home Wi-Fi. Open the app to use it from here."
            case .refused(let why): return why
            }
        }
    }

    /// Sends the actions to the room's TV and returns what it said, such as
    /// "Opened Netflix". The same actions the remote page sends.
    @discardableResult
    static func send(_ actions: [[String: Any]], to room: TVRoom) async throws -> String {
        guard let key = Vault.deviceKey, let lan = Vault.lan else { throw Trouble.notPaired }
        var request = URLRequest(url: lan.appending(path: room.api + "/actions"), timeoutInterval: 8)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("1", forHTTPHeaderField: "X-Jarvis-Remote")
        request.setValue(key, forHTTPHeaderField: "X-Jarvis-Device")
        // The living room's gateway takes a press only from the remote's own
        // origin (homectl/livingroom_gateway.py), which on the Wi-Fi is the
        // Mini's address. A browser could never claim it; this app may.
        if let host = lan.host() {
            request.setValue("http://" + host + (lan.port.map { ":\($0)" } ?? ""), forHTTPHeaderField: "Origin")
        }
        request.httpBody = try JSONSerialization.data(withJSONObject: ["actions": actions])
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await URLSession.shared.data(for: request)
        } catch {
            throw Trouble.away
        }
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        let out = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:]
        if code == 401 { throw Trouble.notPaired }
        if code >= 400 || out["ok"] as? Bool == false {
            let why = (out["error"] ?? out["why"] ?? out["message"]) as? String
            throw Trouble.refused(why ?? "The TV did not take that.")
        }
        return (out["message"] as? String) ?? "Done"
    }
}
