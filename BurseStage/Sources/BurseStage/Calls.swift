import Foundation
import WebKit

/// Calls on the bedroom TV, in Teams (2026-10-29). Chris: "I want to be able
/// to take calls on the TV. And you know, chat people."
///
/// Three rules, all kept here:
///
/// - **Only Teams gets the camera and the microphone.** Every other site is
///   refused, with no dialog: nobody can click one on a TV.
/// - **The recorder lets go of the camera first.** guard.py holds the
///   StreamCam all day, and the camera opens for one program at a time.
///   Before Teams gets it, this writes `var/cam/call` and waits until the
///   recorder has stopped. The file is written again every 15 seconds while
///   the call runs. If this app dies, the file goes stale and the recorder
///   takes the camera back a minute later.
/// - **A call holds the screen.** `call` in the report tells the server's
///   idle clock to leave the app alone (server.py `_sweep_once`).
///
/// Home during a call mutes the camera and the microphone. The page stays
/// parked for 15 minutes (BrowserPanel `park`), and Teams again in that time
/// brings the call back, unmuted.
@MainActor
final class Calls {
    /// The sites that may have the camera and the microphone: Teams for work
    /// at both its addresses, and Teams for a personal account. The same
    /// hosts are on Teams in tvos/apps.json.
    static let sites = ["teams.microsoft.com", "teams.cloud.microsoft", "teams.live.com"]

    /// How long a call stays a call after the camera and the microphone
    /// stop. Teams closes and opens them between the lobby and the call, and
    /// WebKit can reuse a grant for a call back with no question asked. In
    /// that time the recorder must stay off.
    static let grace: TimeInterval = 90
    /// The recorder takes up to five seconds to stop a stuck ffmpeg, and half
    /// a second to see the file. Past this, Teams gets the camera anyway.
    static let waitAtMost: TimeInterval = 9
    static let writeEvery: TimeInterval = 15

    private unowned var web: WKWebView
    private var watches: [NSKeyValueObservation] = []
    /// The call file is ours and kept fresh: the recorder is off.
    private var pausing = false
    private var writer: Timer?
    private var ending: DispatchWorkItem?
    private var since: Date?
    /// What Home muted, turned back on when the call comes back.
    private var muted: (camera: Bool, mic: Bool)?

    init(web: WKWebView) {
        self.web = web
        watch()
    }

    /// The panel's page view changed (BrowserPanel.shelve): watch the new one.
    func bind(_ web: WKWebView) {
        guard web !== self.web else { return }
        self.web = web
        watch()
    }

    private func watch() {
        watches = [
            web.observe(\.cameraCaptureState) { [weak self] _, _ in
                MainActor.assumeIsolated { self?.changed() }
            },
            web.observe(\.microphoneCaptureState) { [weak self] _, _ in
                MainActor.assumeIsolated { self?.changed() }
            },
        ]
    }

    static func isCallSite(_ url: URL?) -> Bool {
        guard let url, url.scheme == "https", let host = url.host?.lowercased() else { return false }
        return sites.contains { host == $0 || host.hasSuffix("." + $0) }
    }

    /// The camera or the microphone is on, or muted: a call.
    var live: Bool { web.cameraCaptureState != .none || web.microphoneCaptureState != .none }

    /// WebKit asks before a page gets the camera or the microphone.
    func decide(origin: WKSecurityOrigin, type: WKMediaCaptureType,
                _ answer: @escaping @MainActor @Sendable (WKPermissionDecision) -> Void) {
        let what = type == .microphone ? "microphone" : type == .camera ? "camera" : "camera and microphone"
        guard Self.isCallSite(URL(string: "\(origin.protocol)://\(origin.host)")) else {
            Log.say("panel refused the \(what) to \(origin.host)")
            answer(.deny)
            return
        }
        guard type != .microphone else {
            // The recorder takes no sound, so a voice call needs nothing of it.
            Log.say("panel gave the microphone to \(origin.host)")
            answer(.grant)
            return
        }
        pauseRecorder()
        let asked = Date()
        waitForRecorder(from: asked) { [self] letGo in
            Log.say("panel gave the \(what) to \(origin.host) after "
                    + "\(Int(Date().timeIntervalSince(asked) * 1000)) ms"
                    + (letGo ? "" : ", and the recorder had not let go"))
            answer(.grant)
            // A grant that no call follows still gives the camera back.
            settle()
        }
    }

    /// Home during a call. The other side sees him muted, and a page he
    /// cannot see does not hear the room.
    func leave() {
        guard live else { return }
        let m = (camera: web.cameraCaptureState == .active, mic: web.microphoneCaptureState == .active)
        muted = m
        if m.camera { web.setCameraCaptureState(.muted) {} }
        if m.mic { web.setMicrophoneCaptureState(.muted) {} }
        Log.say("panel: Home during a call, camera and microphone muted")
    }

    /// The parked call is on the screen again: what Home muted comes back.
    func back() {
        guard let m = muted else { return }
        muted = nil
        if m.camera { web.setCameraCaptureState(.active) {} }
        if m.mic { web.setMicrophoneCaptureState(.active) {} }
        Log.say("panel: the call is back")
    }

    private func changed() {
        if web.cameraCaptureState != .none && !pausing {
            // WebKit reused an older grant and asked nothing. The recorder
            // lets go now, and Teams may need its camera button pressed once.
            Log.say("panel: the camera came on with no question asked; the recorder lets go now")
            pauseRecorder()
        }
        if live {
            if since == nil { since = Date() }
            Reporter.shared.set("call", [
                "since": Int(since!.timeIntervalSince1970),
                "camera": Self.name(web.cameraCaptureState),
                "microphone": Self.name(web.microphoneCaptureState),
            ])
        }
        settle()
    }

    /// The call ends once nothing has been on for `grace`.
    private func settle() {
        ending?.cancel()
        ending = nil
        guard !live, pausing || since != nil else { return }
        let work = DispatchWorkItem { [weak self] in
            MainActor.assumeIsolated {
                guard let self, !self.live else { return }
                self.end()
            }
        }
        ending = work
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.grace, execute: work)
    }

    private func end() {
        writer?.invalidate()
        writer = nil
        if pausing {
            try? FileManager.default.removeItem(at: Config.camDir.appendingPathComponent("call"))
        }
        Log.say("panel: the call is over" + (pausing ? ", and the recorder has the camera back" : ""))
        pausing = false
        since = nil
        muted = nil
        Reporter.shared.set("call", nil)
    }

    private func pauseRecorder() {
        pausing = true
        writeCallFile()
        guard writer == nil else { return }
        let t = Timer(timeInterval: Self.writeEvery, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.writeCallFile() }
        }
        RunLoop.main.add(t, forMode: .common)
        writer = t
    }

    private func writeCallFile() {
        var folder: ObjCBool = false
        let dir = Config.camDir
        guard FileManager.default.fileExists(atPath: dir.path, isDirectory: &folder), folder.boolValue
        else { return }
        let stamp = ISO8601DateFormatter().string(from: Date()) + "\n"
        do {
            try Data(stamp.utf8).write(to: dir.appendingPathComponent("call"), options: .atomic)
        } catch {
            Log.say("calls: could not write the call file: \(error.localizedDescription)")
        }
    }

    private func waitForRecorder(from: Date, then done: @escaping @MainActor (Bool) -> Void) {
        if Self.recorderLetGo() { done(true); return }
        if Date().timeIntervalSince(from) > Self.waitAtMost { done(false); return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { [self] in
            MainActor.assumeIsolated { waitForRecorder(from: from, then: done) }
        }
    }

    /// guard.py's status says it runs no ffmpeg, or it is not running at all:
    /// no status, or none for half a minute (it writes one every 5 seconds,
    /// and at once when a call starts).
    static func recorderLetGo() -> Bool {
        let file = Config.camDir.appendingPathComponent("status.json")
        guard let at = (try? FileManager.default.attributesOfItem(atPath: file.path))?[.modificationDate] as? Date,
              Date().timeIntervalSince(at) < 30,
              let data = try? Data(contentsOf: file),
              let row = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
        else { return true }
        return row["ffmpeg_pid"] == nil || row["ffmpeg_pid"] is NSNull
    }

    private static func name(_ state: WKMediaCaptureState) -> String {
        switch state {
        case .active: return "on"
        case .muted: return "muted"
        default: return "off"
        }
    }
}
