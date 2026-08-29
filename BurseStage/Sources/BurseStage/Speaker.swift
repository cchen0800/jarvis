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
