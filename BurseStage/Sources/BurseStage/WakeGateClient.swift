import Foundation

/// The link to the wake gate.
///
/// `ears.py` already speaks this: connect, say hello, then send 16 kHz mono
/// Int16 as binary frames. The phone page has spoken it for months, so the app
/// joins as one more client rather than replacing anything. A phone can still
/// borrow the microphone and hand it back.
///
/// Audio leaves this machine only after the wake word fires. That is not a
/// nicety: an always-open realtime session costs real money per minute, and
/// this gate is the only thing between an idle room and a running meter.
/// Unchecked because `lock` guards every mutable field, which is the standard
/// pattern the compiler cannot verify. Audio arrives on a real-time thread and
/// the socket completes on URLSession's queue, so the lock is load-bearing.
final class WakeGateClient: NSObject, @unchecked Sendable {
    private let url: URL
    private var task: URLSessionWebSocketTask?
    private lazy var session = URLSession(configuration: .default,
                                          delegate: self, delegateQueue: nil)
    private let lock = NSLock()
    private var pending = 0
    // A silent drop here is indistinguishable from a silent microphone, so
    // count both sides of the guard.
    private var sentFrames = 0
    private var droppedFrames = 0
    private var connected = false
    private var retry = 1.0

    /// Audio arrives faster than a stalled socket drains. Past this many
    /// unacknowledged frames the newest are dropped, because a backlog of old
    /// microphone audio is worthless and unbounded growth is not.
    private static let maxPending = 24

    var onState: (@Sendable (String) -> Void)?

    init(url: URL) {
        self.url = url
        super.init()
    }

    func connect() {
        lock.lock(); defer { lock.unlock() }
        guard task == nil else { return }
        let t = session.webSocketTask(with: url)
        task = t
        t.resume()
        receive()
        hello()
    }

    private func hello() {
        // mic: true claims the room's own microphone, the way the docked phone
        // does. The stage is the appliance, so it is the default holder.
        let body: [String: Any] = ["hello": ["id": Config.micDeviceID,
                                             "name": Config.micDeviceName,
                                             "mic": true]]
        guard let data = try? JSONSerialization.data(withJSONObject: body),
              let text = String(data: data, encoding: .utf8) else { return }
        task?.send(.string(text)) { [weak self] error in
            if let error { self?.fail("hello failed: \(error.localizedDescription)") }
            else {
                self?.lock.lock(); self?.connected = true; self?.retry = 1.0; self?.lock.unlock()
                Log.say("wake gate connected")
                Reporter.shared.set("gate", "connected")
            }
        }
    }

    /// Called from the audio thread for every converted chunk.
    func send(_ frames: Data) {
        lock.lock()
        guard connected, let t = task, pending < Self.maxPending else {
            // Already inside the lock. Taking it again here deadlocks the
            // audio thread on a non-recursive NSLock, which is silent and
            // total: the room simply stops hearing.
            droppedFrames += 1
            lock.unlock(); return
        }
        pending += 1
        sentFrames += 1
        lock.unlock()
        t.send(.data(frames)) { [weak self] error in
            guard let self else { return }
            self.lock.lock(); self.pending -= 1; self.lock.unlock()
            if let error { self.fail("send failed: \(error.localizedDescription)") }
        }
    }

    /// What the socket has actually carried, for `/tv/report`.
    var stats: [String: Any] {
        lock.lock(); defer { lock.unlock() }
        return ["sent": sentFrames, "dropped": droppedFrames,
                "pending": pending, "connected": connected]
    }

    private func receive() {
        task?.receive { [weak self] result in
            guard let self else { return }
            switch result {
            case .failure(let error):
                self.fail("read failed: \(error.localizedDescription)")
            case .success(let message):
                if case .string(let text) = message,
                   let data = text.data(using: .utf8),
                   let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let state = obj["state"] as? String {
                    self.onState?(state)
                }
                self.receive()
            }
        }
    }

    /// One path out of every failure: drop the socket and come back. Backoff
    /// caps at 30 s so a wake gate that is simply not running yet does not
    /// spin, and a restart of it is picked up without touching the app.
    private func fail(_ why: String) {
        lock.lock()
        guard task != nil else { lock.unlock(); return }
        task?.cancel(with: .goingAway, reason: nil)
        task = nil
        connected = false
        pending = 0
        let wait = retry
        retry = min(retry * 2, 30)
        lock.unlock()
        Log.say("wake gate lost (\(why)); retrying in \(Int(wait))s")
        Reporter.shared.set("gate", "retrying: \(why)")
        DispatchQueue.global().asyncAfter(deadline: .now() + wait) { [weak self] in
            self?.connect()
        }
    }
}

extension WakeGateClient: URLSessionWebSocketDelegate {
    func urlSession(_ session: URLSession, webSocketTask: URLSessionWebSocketTask,
                    didCloseWith code: URLSessionWebSocketTask.CloseCode,
                    reason: Data?) {
        fail("closed \(code.rawValue)")
    }
}
