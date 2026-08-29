import AppKit

/// What the appliance is ACTUALLY showing, written down.
///
/// Every log line here says what was *asked for*. When the kiosk came back and
/// shoved this app aside, the logs still read perfectly: the requests were
/// fine, they just were not reaching the screen. A request and a result look
/// identical from a terminal, and it took a photograph of the television to
/// tell them apart.
///
/// So this reports observations, not intentions. The URL the web view really
/// holds, whether the load finished or failed, the frame the panel really
/// occupies. A file rather than a socket: no port to collide, no permission to
/// grant, and homectl serves it at /stage/report with a staleness verdict, so
/// a stopped app reads as stopped instead of as the last thing it managed.
final class Reporter: @unchecked Sendable {
    static let shared = Reporter()

    private let lock = NSLock()
    private var facts: [String: Any] = [:]
    private var timer: Timer?

    private static let path: URL = {
        let dir = ProcessInfo.processInfo.environment["BURSE_REPORT_DIR"]
            ?? FileManager.default.homeDirectoryForCurrentUser
                .appendingPathComponent("apps/homectl/BurseStage").path
        return URL(fileURLWithPath: dir).appendingPathComponent("status.json")
    }()

    func set(_ key: String, _ value: Any?) {
        lock.lock()
        if let value { facts[key] = value } else { facts.removeValue(forKey: key) }
        lock.unlock()
        write()
    }

    /// A heartbeat, so a stale file is obvious. Without it a crashed app leaves
    /// its last good report behind and reads as healthy forever.
    @MainActor func start() {
        write()
        let t = Timer(timeInterval: 3, repeats: true) { [weak self] _ in
            self?.write()
        }
        RunLoop.main.add(t, forMode: .common)
        timer = t
    }

    private func write() {
        // The directory is the Mini's by default and does not exist on a
        // laptop, where `write` would fail silently and the status file would
        // simply never appear. A missing report is supposed to mean the app is
        // not running, so it must not also mean the folder was not there.
        try? FileManager.default.createDirectory(
            at: Self.path.deletingLastPathComponent(),
            withIntermediateDirectories: true)
        lock.lock()
        var out = facts
        lock.unlock()
        out["at"] = Date().timeIntervalSince1970
        out["pid"] = ProcessInfo.processInfo.processIdentifier
        // The presence of a fresh report IS the answer to "is the native layer
        // hosting the stage", which is the question that would have caught the
        // kiosk sitting on top of this app.
        out["hosting"] = true
        guard let data = try? JSONSerialization.data(
            withJSONObject: out, options: [.prettyPrinted, .sortedKeys]) else { return }
        try? data.write(to: Self.path, options: .atomic)
    }
}
