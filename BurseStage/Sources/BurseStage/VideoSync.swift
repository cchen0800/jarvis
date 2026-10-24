import Foundation
import WebKit

/// The strip behind the TV copies the video in the panel.
///
/// Chris, 2026-10-24: "a similar effect as the Govee strips that mimic the
/// color on the screen". The room (homectl/videosync.py) says whether to do
/// it, and hands over the script that reads the picture (tvos/videosync.js)
/// with the strip's layout, so the reading changes with a push and no
/// rebuild. While the answer is yes and the panel shows a page, the script
/// runs in that page about 20 times a second. It runs in a script world of
/// this app's own: the site can neither see it nor call into it. What it
/// gives back goes to the room, which puts it on the strip.
///
/// With no app open nothing runs, and the room is not asked anything. A
/// read costs the page 5 to 7 ms on the laptop, and no frame of the video is
/// dropped (tools/panel_probe/videosync.json). How often to read is the
/// room's to say (`every_s`), so it changes with no rebuild.
@MainActor
final class VideoSync {
    static let shared = VideoSync()

    /// What the room said, in a form that may cross threads.
    struct Plan: Sendable {
        let on: Bool
        let script: String
        let version: String
        let layout: String      // the strips and lead_s, as JSON for the script
        let every: Double
    }

    /// How often the room is asked whether to read the video.
    private static let askEvery: TimeInterval = 5
    /// A state the page found is told again this often while it lasts, so
    /// the phone's line under the switch stays true.
    private static let sayEvery: TimeInterval = 5
    private static let reportEvery: TimeInterval = 3

    private let world = WKContentWorld.world(name: "jarvis-videosync")
    private weak var panel: BrowserPanel?
    private var plan: Plan?
    private var asking = false
    private var askedAt = Date.distantPast
    private var busy = false
    private var ranAt = Date.distantPast
    private var said = ""
    private var saidAt = Date.distantPast
    private var reportedAt = Date.distantPast
    private var sent = 0
    private var ms = 0.0

    func start(_ panel: BrowserPanel) {
        self.panel = panel
        let t = Timer(timeInterval: 0.05, repeats: true) { _ in
            MainActor.assumeIsolated { VideoSync.shared.tick() }
        }
        RunLoop.main.add(t, forMode: .common)
        Reporter.shared.set("videosync", ["state": "idle"])
    }

    private func tick() {
        guard let panel, panel.isShowing else { return rest() }
        let now = Date()
        if !asking && now.timeIntervalSince(askedAt) >= Self.askEvery { ask() }
        guard let plan, plan.on else { return rest() }
        guard !busy, now.timeIntervalSince(ranAt) >= plan.every - 0.01 else { return }
        busy = true
        ranAt = now
        // The script is put in the page once, and again when the room hands
        // over a new copy. Every other read is this one short line.
        let v = BrowserPanel.quoted(plan.version)
        // Not window.__jarvisVideoSync: the script keeps its own memory there.
        let call = "typeof window.__jarvisVideoSyncRun === 'function' && window.__jarvisVideoSyncCopy === \(v)"
            + " ? window.__jarvisVideoSyncRun(\(plan.layout)) : 'define'"
        panel.web.evaluateJavaScript(call, in: nil, in: world) { result in
            MainActor.assumeIsolated { VideoSync.shared.got(result, plan: plan) }
        }
    }

    private func got(_ result: Result<Any, Error>, plan: Plan) {
        busy = false
        // A page between two loads answers with an error. The next read
        // comes a twentieth of a second later. Said once, not 20 times.
        let value: Any
        switch result {
        case .success(let v): value = v
        case .failure(let error):
            if said != "error" { Log.say("video sync: the page did not answer: \(error.localizedDescription)") }
            said = "error"
            return
        }
        if value as? String == "define" {
            busy = true
            let js = "window.__jarvisVideoSyncRun = (\n\(plan.script)\n);"
                + " window.__jarvisVideoSyncCopy = \(BrowserPanel.quoted(plan.version)); true"
            panel?.web.evaluateJavaScript(js, in: nil, in: world) { result in
                MainActor.assumeIsolated {
                    VideoSync.shared.busy = false
                    if case .failure(let error) = result {
                        Log.say("video sync: the script did not load: \(error.localizedDescription)")
                    }
                }
            }
            return
        }
        guard let d = value as? [String: Any] else {
            return Log.say("video sync: the page answered \(type(of: value))")
        }
        let state = d["state"] as? String ?? "error"
        if state == "error" && said != "error" {
            Log.say("video sync: the script failed: \(d["why"] as? String ?? "no reason given")")
        }
        if let m = d["ms"] as? Double { ms = m }
        let now = Date()
        if d["send"] as? Bool == true, let strips = d["strips"] as? [String: Any] {
            Home.post("/tvos/api/videosync/frame", ["state": state, "strips": strips])
            sent += 1
            said = state
            saidAt = now
        } else if state != said || now.timeIntervalSince(saidAt) >= Self.sayEvery {
            Home.post("/tvos/api/videosync/frame", ["state": state])
            said = state
            saidAt = now
        }
        report(state)
    }

    /// Nothing to read: no app open, or the room said no. The room hears
    /// once that no video is being read, so the phone drops its line.
    private func rest() {
        guard !said.isEmpty else { return }
        if said != "none" { Home.post("/tvos/api/videosync/frame", ["state": "none"]) }
        said = ""
        report("idle")
    }

    private func ask() {
        asking = true
        askedAt = Date()
        Home.getRaw("/tvos/api/videosync/page", timeout: 4) { obj in
            let plan = VideoSync.plan(from: obj)
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    let sync = VideoSync.shared
                    sync.asking = false
                    if (plan != nil) != (sync.plan != nil) || plan?.version != sync.plan?.version {
                        Log.say(plan == nil ? "video sync: off" : "video sync: reading the video (\(plan?.version ?? ""))")
                    }
                    sync.plan = plan
                }
            }
        }
    }

    nonisolated static func plan(from obj: [String: Any]?) -> Plan? {
        guard let obj, obj["on"] as? Bool == true,
              let script = obj["script"] as? String, !script.isEmpty,
              let layout = obj["layout"],
              let data = try? JSONSerialization.data(withJSONObject: layout),
              let json = String(data: data, encoding: .utf8)
        else { return nil }
        let every = max(1.0 / 30, (obj["every_s"] as? Double) ?? 0.05)
        return Plan(on: true, script: script, version: obj["version"] as? String ?? "",
                    layout: json, every: every)
    }

    /// Into status.json, now and then: whether a video is being read, what
    /// a read costs the page, and how many frames went to the room.
    private func report(_ state: String) {
        let now = Date()
        guard state != (lastReported ?? "") || now.timeIntervalSince(reportedAt) >= Self.reportEvery
        else { return }
        lastReported = state
        reportedAt = now
        Reporter.shared.set("videosync", ["state": state, "ms": ms, "sent": sent,
                                          "at": now.timeIntervalSince1970])
    }
    private var lastReported: String?
}
