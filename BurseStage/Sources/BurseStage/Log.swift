import Foundation

/// One log, reachable from any thread.
///
/// This started life on `Bridge`, which conforms to `WKScriptMessageHandler`
/// and is therefore main-actor isolated. The audio thread cannot call that, and
/// the compiler was right to say so: a logger the microphone path cannot reach
/// is the wrong logger. stderr, because launchd already routes it to stage.log.
///
/// Every line carries the wall clock. On 2026-09-04 the panel clicked the
/// wrong element fifteen times and the log could not say when, so the morning
/// review could not put a click beside the sentence Chris heard about it.
/// `tools/audit.py` reads the stamp and merges the line onto the turn clock.
enum Log {
    private static let lock = NSLock()
    private static let clock: DateFormatter = {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH:mm:ss.SSS"
        return f
    }()

    static func say(_ msg: String) {
        let line = "\(clock.string(from: Date())) BurseStage: \(msg)\n"
        guard let data = line.data(using: .utf8) else { return }
        lock.lock(); defer { lock.unlock() }
        FileHandle.standardError.write(data)
    }
}
