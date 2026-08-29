import AVFoundation

/// The room's microphone.
///
/// Two things make this worth doing natively rather than in a browser tab.
///
/// **Echo cancellation is hardware here.** `setVoiceProcessingEnabled` puts the
/// input through the same canceller FaceTime uses, so Burse speaking through
/// the room's speaker does not come back as Chris talking. A web page cannot
/// reach that, and `live.py` calls it the open hardware problem for a reason.
///
/// **One engine, for the life of the process.** Jarvis went deaf more than once
/// because something tore PortAudio down and back up while a stream was live,
/// and the symptom looked exactly like a noisy room. This starts once and stays
/// up; nothing here re-initialises the stack to change state.
/// Every mutable field is written once during `begin()` on the main thread and
/// only read afterwards from the audio thread, so this is safe to hand across
/// threads. Marked unchecked rather than restructured because AVFoundation's
/// own types are not Sendable and wrapping them buys nothing real.
final class AudioEngine: @unchecked Sendable {
    private let engine = AVAudioEngine()
    private var converter: AVAudioConverter?
    private var outFormat: AVAudioFormat?
    private var running = false

    // Counted because "microphone open" turned out to mean almost nothing. The
    // engine started, the socket connected, the log said open, and not one
    // audio byte ever reached ears.py. Each of these separates a different
    // silent failure: the tap never firing, the converter producing nothing,
    // and the frames being produced but dropped downstream.
    private let counters = NSLock()
    private var taps = 0
    private var converted = 0
    private var emitted = 0
    private var convertFailures = 0
    private var lastError = ""

    /// What the microphone has actually done, for `/tv/report`.
    var stats: [String: Any] {
        counters.lock(); defer { counters.unlock() }
        var out: [String: Any] = ["taps": taps, "converted": converted,
                                  "emitted": emitted, "convert_failures": convertFailures]
        if !lastError.isEmpty { out["last_error"] = lastError }
        return out
    }


    /// 16 kHz mono Int16, which is exactly what ears.py already reads from the
    /// phone page. The app becomes one more client of a protocol that works.
    private static let sampleRate = 16000.0

    /// Called on an audio thread with each converted chunk. Keep it cheap.
    var onFrames: (@Sendable (Data) -> Void)?

    /// Ask for the microphone, then start. macOS shows the prompt once, and
    /// only for a bundle with a usage description, which is why this ships as
    /// an .app. A denial is not fatal: the stage still shows.
    func start(_ done: @escaping @Sendable (Result<Void, Error>) -> Void) {
        AVCaptureDevice.requestAccess(for: .audio) { granted in
            DispatchQueue.main.async {
                guard granted else {
                    return done(.failure(AudioError.denied))
                }
                do { try self.begin(); done(.success(())) }
                catch { done(.failure(error)) }
            }
        }
    }

    enum AudioError: LocalizedError {
        case denied, noConverter
        var errorDescription: String? {
            switch self {
            case .denied: return "microphone access was refused"
            case .noConverter: return "cannot convert the input format to 16 kHz mono"
            }
        }
    }

    private func begin() throws {
        guard !running else { return }
        let input = engine.inputNode

        // Before anything reads the format: enabling voice processing changes
        // the input format, so asking first would cache the wrong one.
        try input.setVoiceProcessingEnabled(true)

        let inFormat = input.outputFormat(forBus: 0)
        guard let out = AVAudioFormat(commonFormat: .pcmFormatInt16,
                                      sampleRate: Self.sampleRate,
                                      channels: 1, interleaved: true),
              let conv = AVAudioConverter(from: inFormat, to: out)
        else { throw AudioError.noConverter }
        outFormat = out
        converter = conv

        Log.say("microphone input format: \(inFormat.sampleRate) Hz, "
                + "\(inFormat.channelCount) ch")
        input.installTap(onBus: 0, bufferSize: 1024, format: inFormat) { [weak self] buf, _ in
            self?.handle(buf)
        }
        engine.prepare()
        try engine.start()
        running = true
    }

    private func handle(_ buffer: AVAudioPCMBuffer) {
        counters.lock(); taps += 1; counters.unlock()
        guard let conv = converter, let out = outFormat else { return }
        let ratio = out.sampleRate / buffer.format.sampleRate
        let capacity = AVAudioFrameCount(Double(buffer.frameLength) * ratio) + 64
        guard let dst = AVAudioPCMBuffer(pcmFormat: out, frameCapacity: capacity)
        else { return }

        // The converter asks repeatedly; hand the buffer over once and then say
        // there is nothing more, or it spins on the same samples. The flag is a
        // reference so the closure is not capturing a mutable local.
        let source = OneShot(buffer)
        var error: NSError?
        conv.convert(to: dst, error: &error) { _, status in
            guard let next = source.take() else { status.pointee = .noDataNow; return nil }
            status.pointee = .haveData
            return next
        }
        guard error == nil, dst.frameLength > 0,
              let channel = dst.int16ChannelData else {
            counters.lock()
            convertFailures += 1
            lastError = error?.localizedDescription
                ?? "converted \(dst.frameLength) frames from \(buffer.frameLength)"
            counters.unlock()
            return
        }
        counters.lock(); converted += 1; counters.unlock()
        let bytes = Int(dst.frameLength) * MemoryLayout<Int16>.size
        onFrames?(Data(bytes: channel[0], count: bytes))
        counters.lock(); emitted += bytes; counters.unlock()
    }

    var isRunning: Bool { running }
}

/// Hands a buffer over exactly once. Exists so the conversion callback has no
/// mutable capture, which is both a warning and, under any future edit that
/// makes the callback escape, a real data race.
private final class OneShot: @unchecked Sendable {
    private var buffer: AVAudioPCMBuffer?
    init(_ buffer: AVAudioPCMBuffer) { self.buffer = buffer }
    func take() -> AVAudioPCMBuffer? {
        defer { buffer = nil }
        return buffer
    }
}
