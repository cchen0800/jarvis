import AppKit
import Carbon

/// JarvisKeys: the room's lights on the laptop keyboard.
///
/// ctrl+option+1, 2, 3 flip the bedroom lights in the order the room is laid
/// out from the desk (the bars behind the monitor, the strip behind the TV,
/// the lamp), and ctrl+option+4 flips all of them. The numbers come from the
/// room itself (GET /lights/keys), so this file knows nothing about which
/// light is which, and a bulb added later needs no change here.
///
/// Carbon's RegisterEventHotKey is used on purpose. It is the one way to own
/// a global shortcut on macOS that asks for no Accessibility or Input
/// Monitoring grant, so a rebuilt binary never loses a permission the way
/// BurseStage loses the microphone. It runs as a LaunchAgent in the login
/// session with no window and no Dock icon, and does nothing at all until a
/// key is pressed.
///
/// keys.sh builds this with swiftc and writes the plist. JARVIS_URL is the
/// room (the Mini over the tailnet, or 127.0.0.1 for a scratch server), and
/// JARVIS_TOKEN is HOMECTL_TOKEN, the same token every other door takes.

let env = ProcessInfo.processInfo.environment
let base: String = {
    var raw = env["JARVIS_URL"] ?? "http://127.0.0.1:18130"
    while raw.hasSuffix("/") { raw.removeLast() }
    return raw
}()
let token = env["JARVIS_TOKEN"] ?? ""

let clock: DateFormatter = {
    let f = DateFormatter()
    f.dateFormat = "yyyy-MM-dd HH:mm:ss"
    return f
}()

func log(_ line: String) {
    print("\(clock.string(from: Date())) \(line)")
    fflush(stdout)
}

/// One request to the room. The reply is handed back as a dictionary, or nil
/// with the reason logged, so a press that reaches nothing says so in the
/// log instead of vanishing.
func room(_ method: String, _ path: String, body: [String: Any]? = nil,
          done: @escaping @Sendable ([String: Any]?) -> Void) {
    guard let url = URL(string: base + path) else { return done(nil) }
    var req = URLRequest(url: url)
    req.httpMethod = method
    req.timeoutInterval = 6
    req.cachePolicy = .reloadIgnoringLocalCacheData
    if !token.isEmpty { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
    if let body {
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
    }
    URLSession.shared.dataTask(with: req) { data, response, error in
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        if let error {
            log("\(method) \(path): \(error.localizedDescription)")
            return done(nil)
        }
        let obj = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
        if code >= 400 {
            log("\(method) \(path) returned \(code): \(obj?["error"] as? String ?? "")")
            return done(nil)
        }
        done(obj)
    }.resume()
}

/// A press. The room decides what the number means and reports what it did;
/// the log line is that report, never the intent.
func press(_ n: Int) {
    room("POST", "/lights/toggle", body: ["key": n]) { reply in
        guard let reply else { return log("ctrl+option+\(n): the room did not answer") }
        let name = reply["name"] as? String ?? "?"
        let on = (reply["on"] as? Bool ?? false) ? "on" : "off"
        var line = "ctrl+option+\(n) -> \(name) \(on)"
        if let seen = reply["observed"] as? [String: Any], let really = seen["on"] as? Bool {
            if really != (reply["on"] as? Bool ?? false) {
                line += " (asked, but the light reads \(really ? "on" : "off"))"
            }
        }
        if reply["ok"] as? Bool != true { line += " (the room reported a failure)" }
        log(line)
    }
}

// Which number is which, said once at launch so the log answers the question
// before anyone has to ask it. The room may be asleep when this starts; a
// press still works later, since every press asks the room afresh.
// The route answers a bare list, which room() would not unwrap, so this
// reads the raw shape itself.
func sayKeys() {
    guard let url = URL(string: base + "/lights/keys") else { return }
    var req = URLRequest(url: url)
    req.timeoutInterval = 6
    if !token.isEmpty { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
    URLSession.shared.dataTask(with: req) { data, response, error in
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard let data, error == nil, code < 400,
              let keys = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]]
        else { return log("could not read the keys from \(base) (\(code)); presses still ask the room") }
        let words = keys.map { "\($0["key"] ?? "?") \($0["name"] ?? "?")" }
        log("keys at \(base): " + words.joined(separator: ", "))
    }.resume()
}
sayKeys()

// The hot keys. Carbon key codes for the number row are not in order (5 is
// 0x17 and 6 is 0x16), hence the table rather than an offset.
let numberRow: [(UInt32, UInt32)] = [
    (1, UInt32(kVK_ANSI_1)), (2, UInt32(kVK_ANSI_2)), (3, UInt32(kVK_ANSI_3)),
    (4, UInt32(kVK_ANSI_4)), (5, UInt32(kVK_ANSI_5)), (6, UInt32(kVK_ANSI_6)),
    (7, UInt32(kVK_ANSI_7)), (8, UInt32(kVK_ANSI_8)), (9, UInt32(kVK_ANSI_9)),
]
let modifiers = UInt32(controlKey | optionKey)
let signature = OSType(0x4A4B_4559)   // 'JKEY'
nonisolated(unsafe) var claimed: [EventHotKeyRef?] = []

var pressed = EventTypeSpec(eventClass: OSType(kEventClassKeyboard),
                            eventKind: UInt32(kEventHotKeyPressed))
InstallEventHandler(GetEventDispatcherTarget(), { _, event, _ -> OSStatus in
    var id = EventHotKeyID()
    let got = GetEventParameter(event, EventParamName(kEventParamDirectObject),
                                EventParamType(typeEventHotKeyID), nil,
                                MemoryLayout<EventHotKeyID>.size, nil, &id)
    guard got == noErr, id.signature == signature else { return OSStatus(eventNotHandledErr) }
    press(Int(id.id))
    return noErr
}, 1, &pressed, nil, nil)

var taken: [Int] = []
for (n, code) in numberRow {
    var ref: EventHotKeyRef?
    let status = RegisterEventHotKey(code, modifiers,
                                     EventHotKeyID(signature: signature, id: n),
                                     GetEventDispatcherTarget(), 0, &ref)
    if status == noErr {
        claimed.append(ref)
        taken.append(Int(n))
    } else {
        // Another app owns that chord. Say which, and carry on with the rest.
        log("could not claim ctrl+option+\(n) (status \(status))")
    }
}
log("listening for ctrl+option+" + taken.map(String.init).joined(separator: "/")
    + " -> \(base)")

// A run loop that the window server can deliver hot keys into. No window, no
// menu bar, no Dock icon: accessory is the policy a menu-bar app uses, and
// this has even less than that.
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
app.run()
