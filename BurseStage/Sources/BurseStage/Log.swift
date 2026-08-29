import Foundation

/// One log, reachable from any thread.
///
/// This started life on `Bridge`, which conforms to `WKScriptMessageHandler`
/// and is therefore main-actor isolated. The audio thread cannot call that, and
/// the compiler was right to say so: a logger the microphone path cannot reach
/// is the wrong logger. stderr, because launchd already routes it to stage.log.
enum Log {
    private static let lock = NSLock()

    static func say(_ msg: String) {
        guard let data = "BurseStage: \(msg)\n".data(using: .utf8) else { return }
        lock.lock(); defer { lock.unlock() }
        FileHandle.standardError.write(data)
    }
}
