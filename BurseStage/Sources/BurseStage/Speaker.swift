import AVFoundation

/// Burse's live voice, played here.
///
/// In a live conversation ears.py streams his voice back down the microphone's
/// own socket as raw 24 kHz mono Int16, the same bytes the phone page has
/// played for months. Without this the frames arrive and are dropped, and the
/// symptom is the one Chris has now hit twice: the wake word fires, the room
/// goes live, and nothing ever comes out of the machine he is sitting at.
///
/// Separate from `Voice`, which says a finished sentence with the system
/// synthesiser. This one plays audio somebody else produced, as it arrives.
/// Unchecked because `lock` guards the counters; `play` is called from the
/// socket's queue and `stats` from a timer on the main thread.
final class Speaker: @unchecked Sendable {
    private let engine = AVAudioEngine()
    private let node = AVAudioPlayerNode()
    private let format: AVAudioFormat
    private let lock = NSLock()
    private var played = 0
    private var dropped = 0
    private var flushes = 0
    private var started = false
    private var lastError = ""
    /// When the queued audio runs out. Extended by each buffer's own duration
    /// rather than by a guess, and it lapses on its own, so a dropped session
    /// cannot leave the microphone shut.
    private var playingUntil = Date.distantPast

    /// What live.py produces. Not negotiable and not guessed: OUT_RATE in
    /// homectl/live.py, and the phone page builds its buffer at the same rate.
    private static let rate = 24000.0

    init?() {
        guard let f = AVAudioFormat(commonFormat: .pcmFormatInt16,
                                    sampleRate: Self.rate,
                                    channels: 1, interleaved: true)
        else { return nil }
        format = f
        engine.attach(node)
        // Through the main mixer rather than straight to the output node: the
        // mixer resamples to whatever the speaker actually runs at, so this
        // does not care that the hardware is at 48 kHz.
        engine.connect(node, to: engine.mainMixerNode, format: format)
    }

    /// Start on the first buffer, not at launch. An engine held open for a
    /// conversation that may never happen keeps the audio hardware awake for
    /// nothing, and a start failure at launch would be reported as a dead
    /// speaker before anyone had asked it to say anything.
    private func ensureStarted() -> Bool {
        if started { return true }
        do {
            engine.prepare()
            try engine.start()
            node.play()
            started = true
            Log.say("speaker open at \(Int(Self.rate)) Hz")
        } catch {
            lastError = error.localizedDescription
            Log.say("speaker failed: \(lastError)")
            return false
        }
        return true
    }

    /// Queue one chunk of his voice. Bytes are 16-bit little endian mono.
    func play(_ pcm: Data) {
        guard pcm.count >= 2 else { return }
        guard ensureStarted() else {
            lock.lock(); dropped += 1; lock.unlock(); return
        }
        let frames = AVAudioFrameCount(pcm.count / 2)
        guard let buf = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames),
              let dst = buf.int16ChannelData else {
            lock.lock(); dropped += 1; lock.unlock(); return
        }
        buf.frameLength = frames
        pcm.withUnsafeBytes { raw in
            guard let src = raw.baseAddress else { return }
            dst[0].withMemoryRebound(to: UInt8.self, capacity: pcm.count) { out in
                out.update(from: src.assumingMemoryBound(to: UInt8.self), count: pcm.count)
            }
        }
        lock.lock()
        played += 1
        let now = Date()
        let from = max(playingUntil, now)
        playingUntil = from.addingTimeInterval(Double(frames) / Self.rate)
        lock.unlock()
        node.scheduleBuffer(buf, completionHandler: nil)
    }

    /// Barge-in. Chris talked over him, so what is queued is already wrong:
    /// drop it rather than letting him finish a sentence nobody is listening
    /// to any more.
    /// The tone that says "heard you", made here rather than streamed.
    ///
    /// Two soft blips, the same shape homectl plays in the bedroom, so the
    /// machine sounds like one machine wherever the answer comes out. Chris
    /// speaks and the model needs about a second to start a reply; before
    /// this that second was silence, and silence is indistinguishable from
    /// not having been heard at all.
    /// `heard` rises, `working` falls. Two blips that mean different things
    /// have to sound different, or the second one reads as the first repeating
    /// and Chris waits for an answer that is still being fetched.
    func earcon(_ kind: String = "heard") {
        let rising = kind != "working"
        if Self.tones[kind] == nil {
            var pcm = [Int16]()
            let rate = 24000.0
            func blip(_ freq: Double, _ ms: Double, _ amp: Double) {
                let n = Int(rate * ms / 1000)
                for i in 0..<n {
                    // A short fade at both ends. A square-edged sine clicks,
                    // and a click reads as a fault rather than as an answer.
                    let edge = 0.012 * rate
                    let env = min(1.0, min(Double(i), Double(n - i)) / edge)
                    let v = sin(2 * .pi * freq * Double(i) / rate) * env * amp
                    pcm.append(Int16(max(-1, min(1, v)) * 32767))
                }
            }
            blip(rising ? 660 : 880, 70, 0.16)
            pcm.append(contentsOf: [Int16](repeating: 0, count: Int(rate * 0.035)))
            blip(rising ? 880 : 620, 90, 0.13)
            Self.tones[kind] = pcm.withUnsafeBufferPointer { Data(buffer: $0) }
        }
        if let tone = Self.tones[kind] { play(tone) }
    }

    nonisolated(unsafe) private static var tones: [String: Data] = [:]

    func flush() {
        lock.lock(); flushes += 1; playingUntil = Date(); lock.unlock()
        guard started else { return }
        node.stop()
        node.play()
        Log.say("speaker flushed")
    }

    /// Whether his voice is in the room right now.
    ///
    /// Without hardware echo cancellation the microphone hears this and posts
    /// it straight back as something Chris said, which in a live session is a
    /// feedback loop with a per-minute meter attached. So the microphone is
    /// shut while this plays. The cost is barge-in: he cannot be talked over
    /// while he is talking. Set BURSE_DUPLEX=1 to keep the microphone open,
    /// which is right with headphones on, or on a machine where
    /// `setVoiceProcessingEnabled` actually works.
    var isPlaying: Bool {
        if Self.duplex { return false }
        lock.lock(); defer { lock.unlock() }
        return Date() < playingUntil
    }

    static var duplex: Bool {
        (ProcessInfo.processInfo.environment["BURSE_DUPLEX"] ?? "0") != "0"
    }

    var stats: [String: Any] {
        lock.lock(); defer { lock.unlock() }
        var out: [String: Any] = ["played": played, "dropped": dropped,
                                  "flushes": flushes, "open": started,
                                  "duplex": Self.duplex]
        if !lastError.isEmpty { out["last_error"] = lastError }
        return out
    }
}
