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
    private var mutedFrames = 0
    private var connected = false
    private var retry = 1.0
    private var borrowing = false

    /// Audio arrives faster than a stalled socket drains. Past this many
    /// unacknowledged frames the newest are dropped, because a backlog of old
    /// microphone audio is worthless and unbounded growth is not.
    private static let maxPending = 24

    var onState: (@Sendable (String) -> Void)?

    /// An answer meant for this machine, to be said out loud here.
    ///
    /// ears.py sends this only to the client that asked, and only when that
    /// client is not the room. The room gets its answer on the room speaker
    /// through homectl instead, so exactly one of the two happens.
    var onSay: (@Sendable (String) -> Void)?

    /// Asked before every frame. True means this machine is talking, and its
    /// own voice must not be posted back as something it heard.
    var muted: (@Sendable () -> Bool)?

    /// His live voice, as raw 24 kHz mono Int16, arriving while he speaks.
    /// Binary frames were read and thrown away until this existed, which is
    /// why a live session on the laptop was completely silent.
    var onAudio: (@Sendable (Data) -> Void)?

    /// Barge-in: drop whatever is buffered but not yet played. Chris talked
    /// over him, so the rest of the sentence is answering a dead question.
    var onFlush: (@Sendable () -> Void)?

    /// He registered something Chris said. Fires about a second before the
    /// answer starts, which is the gap it exists to fill.
    var onEarcon: (@Sendable (String) -> Void)?

    /// Whether this machine wants the microphone right now, asked at every
    /// connect. A reconnect must not silently re-take a loan that was handed
    /// back while the socket was down.
    var wantsMic: (@Sendable () -> Bool)?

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
        startPinger()
    }

    /// A half-open socket after sleep-wake or a wifi flap looks connected
    /// forever while the mic is muted: no frames flow, so no send ever errors,
    /// and "gate: connected" in the report is a lie. The ping is the one probe
    /// that runs whether or not audio does.
    private var pinger: DispatchSourceTimer?

    private func startPinger() {
        pinger?.cancel()
        let t = DispatchSource.makeTimerSource(queue: .global())
        t.schedule(deadline: .now() + 20, repeating: 20)
        t.setEventHandler { [weak self] in
            guard let self else { return }
            self.lock.lock(); let task = self.task; self.lock.unlock()
            task?.sendPing { [weak self] error in
                if let error {
                    self?.fail("ping failed: \(error.localizedDescription)")
                }
            }
        }
        t.resume()
        pinger = t
    }

    private func hello() {
        // mic: true claims the room's own microphone permanently, the way the
        // docked phone does, because the stage IS the appliance. A laptop must
        // not: that pin outlives the connection, so a visiting machine would
        // keep the room's microphone after it left the house. It borrows
        // instead, and the loan ends by itself when this socket closes.
        //
        // room says which side of the answer split this machine is on. Without
        // it ears.py has to guess from the device id, which is a list of names
        // that this app can be launched under two of.
        let body: [String: Any] = ["hello": ["id": Config.micDeviceID,
                                             "name": Config.micDeviceName,
                                             "mic": Config.micIsDock,
                                             "borrow": wantsMic?() ?? Config.micBorrow,
                                             "room": Config.inRoom,
                                             // A remote ear refuses a hello
                                             // without the room token.
                                             "token": Config.token]]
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

    /// Take the microphone, or give it back, without dropping the socket.
    ///
    /// `ears.py` ranks a borrower above everything, including the room's own
    /// microphone and the pinned dock. That is right for a phone somebody
    /// picks up and puts down, because the loan ends when the page closes. An
    /// app that runs at login never closes, so a permanent borrow would leave
    /// the bedroom deaf with every signal reading healthy, which is a bug this
    /// house has already had once. The loan follows the window instead.
    func borrow(_ want: Bool) {
        lock.lock()
        guard connected, let t = task, want != borrowing else { lock.unlock(); return }
        borrowing = want
        lock.unlock()
        let body = ["mic": want ? "take" : "release"]
        guard let data = try? JSONSerialization.data(withJSONObject: body),
              let text = String(data: data, encoding: .utf8) else { return }
        t.send(.string(text)) { _ in }
        Log.say(want ? "microphone borrowed" : "microphone handed back")
    }

    /// Called from the audio thread for every converted chunk.
    func send(_ frames: Data) {
        // Before the lock, never inside it: `muted` is supplied by the caller
        // and calling out while holding a non-recursive NSLock is how the
        // audio thread freezes without a word.
        if muted?() == true {
            lock.lock(); mutedFrames += 1; lock.unlock()
            return
        }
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
                "muted": mutedFrames, "pending": pending, "connected": connected]
    }

    private func receive() {
        task?.receive { [weak self] result in
            guard let self else { return }
            switch result {
            case .failure(let error):
                self.fail("read failed: \(error.localizedDescription)")
            case .success(let message):
                switch message {
                case .data(let pcm):
                    self.onAudio?(pcm)
                case .string(let text):
                    if let data = text.data(using: .utf8),
                       let obj = try? JSONSerialization.jsonObject(
                        with: data) as? [String: Any] {
                        if let state = obj["state"] as? String { self.onState?(state) }
                        if let line = obj["say"] as? String, !line.isEmpty {
                            self.onSay?(line)
                        }
                        if obj["jarvis"] as? String == "flush" { self.onFlush?() }
                        if obj["jarvis"] as? String == "earcon" {
                            self.onEarcon?((obj["tone"] as? String) ?? "heard")
                        }
                    }
                @unknown default:
                    break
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
        borrowing = false     // the far end drops the loan when the socket goes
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
