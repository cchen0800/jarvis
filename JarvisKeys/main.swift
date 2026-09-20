import AppKit
import Carbon

/// JarvisKeys: the room's looks on the laptop keyboard.
///
/// ctrl+option+1 through 9 put on the looks from the phone's grid, in the
/// order the phone shows them: Deep Work, Trading, Wind Down, Movie, Workout,
/// Evening, Sleep, Night, and whatever Chris saves next. The numbers come
/// from the room itself (GET /keys), so this file knows nothing about which
/// look is which, and a look added or dragged to a new place on the phone
/// needs no change here.
///
/// ctrl+option+X is good night. A letter because a number would wander: Night
/// is 8 only because it is eighth in the grid, and good night is a thing you
/// reach for in the dark. This file claims the chord and sends the letter;
/// homectl/keys.py decides what the letter means, the same split as the
/// numbers.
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

/// A press. The room decides what the key means and reports which look it
/// put on; the log line is that report, never the intent.
func press(_ key: Any, called chord: String) {
    room("POST", "/keys/press", body: ["key": key]) { reply in
        guard let reply else { return log("\(chord): the room did not answer") }
        let label = reply["label"] as? String ?? reply["name"] as? String ?? "?"
        var line = "\(chord) -> \(label)"
        if let glow = reply["glow"] as? String { line += " (TV glow \(glow))" }
        if let missed = reply["missed"] as? [String], !missed.isEmpty {
            line += " (\(missed.joined(separator: ", ")) did not take it)"
        } else if reply["ok"] as? Bool != true {
            line += " (a light did not take it)"
        }
        log(line)
    }
}

// Which number is which, said once at launch so the log answers the question
// before anyone has to ask it. The room may be asleep when this starts; a
// press still works later, since every press asks the room afresh.
// The route answers a bare list, which room() would not unwrap, so this
// reads the raw shape itself.
func sayKeys() {
    guard let url = URL(string: base + "/keys") else { return }
    var req = URLRequest(url: url)
    req.timeoutInterval = 6
    if !token.isEmpty { req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization") }
    URLSession.shared.dataTask(with: req) { data, response, error in
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard let data, error == nil, code < 400,
              let keys = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]]
        else { return log("could not read the keys from \(base) (\(code)); presses still ask the room") }
        let words = keys.map { "\($0["key"] ?? "?") \($0["label"] ?? $0["name"] ?? "?")" }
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

// Letters, sent as letters. Ids start at 100 so a press can be told from a
// number without a second table. What "x" does is the room's business.
let letterKeys: [(UInt32, UInt32, String)] = [
    (100, UInt32(kVK_ANSI_X), "x"),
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
    if let letter = letterKeys.first(where: { $0.0 == id.id }) {
        press(letter.2, called: "ctrl+option+\(letter.2)")
    } else {
        press(Int(id.id), called: "ctrl+option+\(id.id)")
    }
    return noErr
}, 1, &pressed, nil, nil)

var taken: [String] = []
for (n, code) in numberRow {
    var ref: EventHotKeyRef?
    let status = RegisterEventHotKey(code, modifiers,
                                     EventHotKeyID(signature: signature, id: n),
                                     GetEventDispatcherTarget(), 0, &ref)
    if status == noErr {
        claimed.append(ref)
        taken.append(String(n))
    } else {
        // Another app owns that chord. Say which, and carry on with the rest.
        log("could not claim ctrl+option+\(n) (status \(status))")
    }
}
for (hotId, code, letter) in letterKeys {
    var ref: EventHotKeyRef?
    let status = RegisterEventHotKey(code, modifiers,
                                     EventHotKeyID(signature: signature, id: hotId),
                                     GetEventDispatcherTarget(), 0, &ref)
    if status == noErr {
        claimed.append(ref)
        taken.append(letter)
    } else {
        log("could not claim ctrl+option+\(letter) (status \(status))")
    }
}

log("listening for ctrl+option+" + taken.joined(separator: "/") + " -> \(base)")

// A run loop that the window server can deliver hot keys into. No window, no
// menu bar, no Dock icon: accessory is the policy a menu-bar app uses, and
// this has even less than that.
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
app.run()
