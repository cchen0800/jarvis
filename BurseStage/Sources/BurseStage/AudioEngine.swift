import AVFoundation
import CoreAudio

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
    /// Replaced whenever the input device changes. See begin().
    private var engine = AVAudioEngine()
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

    /// Devices that were chosen and then would not start. A microphone that
    /// looks best on paper and refuses to open is worse than the second best
    /// one, because the room ends up with neither. See beginWithRetry.
    private var skip: Set<AudioDeviceID> = []
    private var chosen: AudioDeviceID?
    private var triesOnChosen = 0
    // The loudest sample since the last time anyone asked. Counting frames
    // proved that audio was flowing and said nothing about whether it was
    // audio: 881 frames of digital silence look exactly like 881 frames of a
    // conversation from here. This is the difference.
    private var peak: Float = 0

    /// What the microphone has actually done, for `/tv/report`.
    var stats: [String: Any] {
        counters.lock(); defer { counters.unlock() }
        var out: [String: Any] = ["taps": taps, "converted": converted,
                                  "emitted": emitted, "convert_failures": convertFailures,
                                  "peak": Double((peak * 1000).rounded()) / 1000,
                                  "aec": Self.voiceProcessing]
        if !lastError.isEmpty { out["last_error"] = lastError }
        peak = 0     // since you last asked, not since the app started
        return out
    }


    /// 16 kHz mono Int16, which is exactly what ears.py already reads from the
    /// phone page. The app becomes one more client of a protocol that works.
    private static let sampleRate = 16000.0

    /// Hardware echo cancellation. **Off**, on measured evidence.
    ///
    /// It was meant to be the reason this is native rather than a browser tab.
    /// On the MacBook it produces perfect silence: the tap fires, the converter
    /// succeeds, the frames leave, and every sample is a zero, which reads from
    /// outside as a dead microphone. Measured on 2026-08-29, twice, with the
    /// same sentence played into the room:
    ///
    ///     BURSE_AEC=1  taps 33   peak 0.000
    ///     BURSE_AEC=0  taps 47   peak 1.000
    ///
    /// Giving the unit an output path to reference (input -> mainMixer at zero
    /// volume, the usual advice) made it worse rather than better: taps went to
    /// zero, so the tap never fired at all. That is reverted.
    ///
    /// Nothing depends on it. Burse not hearing himself is handled where it can
    /// be observed: `Voice` shuts the microphone while this machine talks, and
    /// ears.py holds `speaking_until` while the room speaker is going. Set
    /// BURSE_AEC=1 to try again on a machine where it might work, and read
    /// `peak` in the status file to find out within seconds rather than by
    /// asking someone whether Burse could hear them.
    static var voiceProcessing: Bool {
        (ProcessInfo.processInfo.environment["BURSE_AEC"] ?? "0") != "0"
    }

    /// Called on an audio thread with each converted chunk. Keep it cheap.
    var onFrames: (@Sendable (Data) -> Void)?

    /// Ask for the microphone, then start. macOS shows the prompt once, and
    /// only for a bundle with a usage description, which is why this ships as
    /// an .app. A denial is not fatal: the stage still shows.
    func start(_ done: @escaping @Sendable (Result<Void, Error>) -> Void) {
        // Say what TCC already thinks, before asking it anything.
        //
        // This app is ad-hoc signed, so every rebuild is a new identity and
        // the microphone grant may not carry over. When it does not,
        // `requestAccess` on a LaunchAgent simply never calls back: no error,
        // no prompt, no log line, and `mic` in status.json stays null while
        // the wake gate reports itself happily connected. The room looks
        // completely healthy and hears nothing at all. One synchronous read
        // turns that into a sentence.
        let status = AVCaptureDevice.authorizationStatus(for: .audio)
        let word = ["not asked yet", "restricted", "refused", "granted"][
            [.notDetermined, .restricted, .denied, .authorized]
                .firstIndex(of: status) ?? 0]
        Log.say("microphone permission: \(word)")
        Reporter.shared.set("mic_permission", word)
        if status != .authorized {
            // A prompt from a background agent is unreliable, so name the
            // fix rather than waiting silently for one that may never come.
            Log.say("microphone: \(word). Grant BurseStage the microphone in "
                    + "System Settings > Privacy & Security > Microphone. "
                    + "An ad-hoc rebuild is a new identity to macOS.")
            Reporter.shared.set("mic", "needs permission (\(word))")
        }
        AVCaptureDevice.requestAccess(for: .audio) { granted in
            DispatchQueue.main.async {
                guard granted else {
                    return done(.failure(AudioError.denied))
                }
                self.beginWithRetry(attempt: 1, done: done)
            }
        }
    }

    /// Selecting an input device makes CoreAudio rebind the engine's IO on
    /// its own thread, and a start that races the rebind fails with
    /// kAudioUnitErr_FormatNotSupported (-10868). The rebind settles in well
    /// under a second, so a failed start gets another try before anything
    /// else is concluded.
    ///
    /// Two tries on the same device is enough. After that the device is the
    /// problem, not the timing, and the answer is the next best microphone
    /// rather than this one again: a C920 that reports 16 kHz stereo does
    /// this every time, and five retries of a device that will never open
    /// just spends two seconds arriving at a deaf room. Each refusal puts
    /// that device on `skip` and the choice walks down the ranking, ending at
    /// the system default when everything has refused.
    private func beginWithRetry(attempt: Int,
                                done: @escaping @Sendable (Result<Void, Error>) -> Void) {
        do {
            try begin()
            triesOnChosen = 0
            watchForDeviceChanges()
            done(.success(()))
        } catch {
            guard attempt < 8 else { return done(.failure(error)) }
            triesOnChosen += 1
            var next = "retrying"
            if triesOnChosen >= 2, let bad = chosen {
                skip.insert(bad)
                triesOnChosen = 0
                next = "giving up on it and trying the next input"
            }
            Log.say("microphone start failed (try \(attempt)): "
                    + error.localizedDescription + "; " + next)
            engine.stop()
            engine.inputNode.removeTap(onBus: 0)
            running = false
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { [weak self] in
                self?.beginWithRetry(attempt: attempt + 1, done: done)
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

    /// Name of the input to use, when picking one automatically will not do.
    ///
    /// An Apple Silicon laptop disconnects its built-in microphone when the
    /// lid closes, exactly as it does the camera, and hands every app perfect
    /// zeros instead. On a desk in clamshell that is a permanently deaf
    /// house, and nothing in the log said so. Naming a USB microphone here
    /// survives the lid.
    ///
    /// Leave it empty and `chooseInput()` picks the best one there is, and
    /// picks again every time the hardware changes. Set it and that choice
    /// wins for as long as the device is plugged in.
    static var wantedInput: String {
        ProcessInfo.processInfo.environment["BURSE_AUDIO_IN"] ?? ""
    }

    /// How much to lift the input before anyone downstream sees it.
    ///
    /// A USB webcam on a monitor is a long way from the person talking and
    /// its preamp is not generous: Chris speaking arrived at -56 dBFS, about
    /// a thousandth of full scale. The wake word still fired, because
    /// openwakeword and the transcript check are both sensitive, and the
    /// live model then heard what it reasonably called silence and answered
    /// nothing. That combination is the worst of all of them: the room looks
    /// awake, the log looks healthy, and nobody gets an answer.
    static var gain: Float {
        Float(ProcessInfo.processInfo.environment["BURSE_AUDIO_GAIN"] ?? "") ?? 1
    }

    /// Every CoreAudio device that can actually listen, with its name and
    /// how it is attached. Everything has a name; not everything has an
    /// input stream, and a device with no input stream is a speaker.
    private static func inputs() -> [(id: AudioDeviceID, name: String, transport: UInt32)] {
        var size = UInt32(0)
        var addr = AudioObjectPropertyAddress(
            mSelector: kAudioHardwarePropertyDevices,
            mScope: kAudioObjectPropertyScopeGlobal,
            mElement: kAudioObjectPropertyElementMain)
        guard AudioObjectGetPropertyDataSize(AudioObjectID(kAudioObjectSystemObject),
                                             &addr, 0, nil, &size) == noErr
        else { return [] }
        var ids = [AudioDeviceID](repeating: 0,
                                  count: Int(size) / MemoryLayout<AudioDeviceID>.size)
        guard AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject),
                                         &addr, 0, nil, &size, &ids) == noErr
        else { return [] }

        var found: [(id: AudioDeviceID, name: String, transport: UInt32)] = []
        for id in ids {
            var streamAddr = AudioObjectPropertyAddress(
                mSelector: kAudioDevicePropertyStreams,
                mScope: kAudioDevicePropertyScopeInput,
                mElement: kAudioObjectPropertyElementMain)
            var streams = UInt32(0)
            guard AudioObjectGetPropertyDataSize(id, &streamAddr, 0, nil, &streams) == noErr,
                  streams > 0 else { continue }

            var nameRef: CFString = "" as CFString
            var n = UInt32(MemoryLayout<CFString>.size)
            var nameAddr = AudioObjectPropertyAddress(
                mSelector: kAudioObjectPropertyName,
                mScope: kAudioObjectPropertyScopeGlobal,
                mElement: kAudioObjectPropertyElementMain)
            guard AudioObjectGetPropertyData(id, &nameAddr, 0, nil, &n, &nameRef) == noErr
            else { continue }

            var transport = UInt32(0)
            var t = UInt32(MemoryLayout<UInt32>.size)
            var transportAddr = AudioObjectPropertyAddress(
                mSelector: kAudioDevicePropertyTransportType,
                mScope: kAudioObjectPropertyScopeGlobal,
                mElement: kAudioObjectPropertyElementMain)
            // A device that will not say how it is attached is treated as
            // unknown, which ranks below a real one and above a fake one.
            if AudioObjectGetPropertyData(id, &transportAddr, 0, nil, &t, &transport) != noErr {
                transport = 0
            }
            found.append((id, nameRef as String, transport))
        }
        return found
    }

    /// How much this input deserves to be the room's microphone.
    ///
    /// The ranking exists because "the system default" is the wrong answer on
    /// this machine twice over. In clamshell the default is the built-in
    /// microphone, which is disconnected and hands back perfect zeros. And a
    /// Mac accumulates inputs that are not microphones at all: Microsoft
    /// Teams Audio, Camo, an aggregate device, or an iPhone that wandered
    /// into Continuity range. Camo in particular exists whether or not a
    /// phone is attached and returns pure silence when one is not, which is
    /// the exact failure this whole file is written to make visible.
    ///
    /// So: something a person plugged in, then the built-in, and never a
    /// virtual device on our own initiative. Naming one in BURSE_AUDIO_IN
    /// still reaches any of them, including the ones scored zero here.
    private static func rank(_ transport: UInt32) -> Int {
        switch transport {
        case kAudioDeviceTransportTypeUSB,
             kAudioDeviceTransportTypeFireWire,
             kAudioDeviceTransportTypeThunderbolt,
             kAudioDeviceTransportTypePCI:
            return 4                    // plugged in, and stays plugged in
        case kAudioDeviceTransportTypeBluetooth,
             kAudioDeviceTransportTypeBluetoothLE:
            // Below a cable, above the built-in. AirPods are a real
            // microphone and they are near the mouth, but they leave with
            // the person, they vanish into a case, and listening on them
            // forces the headset profile, which drops what they are playing
            // to telephone quality. A room appliance should take the wired
            // microphone that is always there and leave the earbuds alone.
            return 3
        case kAudioDeviceTransportTypeBuiltIn:
            return 2                    // real, but it dies with the lid
        case kAudioDeviceTransportTypeVirtual,
             kAudioDeviceTransportTypeAggregate,
             kAudioDeviceTransportTypeAutoAggregate,
             kAudioDeviceTransportTypeContinuityCaptureWired,
             kAudioDeviceTransportTypeContinuityCaptureWireless,
             kAudioDeviceTransportTypeAirPlay,
             kAudioDeviceTransportTypeHDMI,
             kAudioDeviceTransportTypeDisplayPort:
            return 0                    // not a microphone in this room
        default:
            return 1                    // unknown: better than a fake one
        }
    }

    /// The input CoreAudio already hands out to anyone who does not ask.
    private static func defaultInput() -> AudioDeviceID? {
        var id = AudioDeviceID(0)
        var size = UInt32(MemoryLayout<AudioDeviceID>.size)
        var addr = AudioObjectPropertyAddress(
            mSelector: kAudioHardwarePropertyDefaultInputDevice,
            mScope: kAudioObjectPropertyScopeGlobal,
            mElement: kAudioObjectPropertyElementMain)
        guard AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject),
                                         &addr, 0, nil, &size, &id) == noErr,
              id != 0 else { return nil }
        return id
    }

    /// The input to open right now.
    ///
    /// Called on every start AND on every hardware change, so plugging a
    /// microphone in is all it takes: the configuration change fires, this
    /// runs again, and the new device wins on its own. Nothing to edit and
    /// nothing to restart.
    ///
    /// Ties break towards the higher device id. CoreAudio hands out ids in
    /// the order devices appear, so between two equally good microphones the
    /// higher one is the one that arrived later, which is the one whoever
    /// just plugged something in meant.
    private static func chooseInput(skipping skip: Set<AudioDeviceID>)
            -> (id: AudioDeviceID, name: String)? {
        let all = inputs().filter { !skip.contains($0.id) }
        if all.isEmpty { return nil }

        // An explicit name wins whenever that device is actually here. When it
        // is not, fall through and pick rather than landing on the default:
        // the default is what the clamshell trap is made of.
        let want = wantedInput
        if !want.isEmpty {
            if let hit = all.first(where: {
                $0.name.localizedCaseInsensitiveContains(want) }) {
                return (hit.id, hit.name)
            }
            Log.say("microphone: no input called \(want); picking one instead")
        }

        let best = all.max { a, b in
            let ra = rank(a.transport), rb = rank(b.transport)
            return ra == rb ? a.id < b.id : ra < rb
        }
        guard let best, rank(best.transport) > 0 else {
            // Everything here is a virtual device. Say so: this is the state
            // where the room looks healthy and hears nothing at all.
            Log.say("microphone: nothing but virtual inputs "
                    + "(\(all.map(\.name).joined(separator: ", "))); using the default")
            return nil
        }
        return (best.id, best.name)
    }

    /// Come back when the audio hardware is rearranged under us.
    ///
    /// AVAudioEngine drops its input node's device on any configuration
    /// change and falls back to the system default. On this laptop the system
    /// default is the built-in microphone, which is disconnected while the
    /// lid is shut, so the engine kept tapping happily and every sample was
    /// zero from then on. Nothing errored: the tap counter climbed at exactly
    /// the right rate, the wake gate stayed connected, and the room was deaf
    /// for good. Anything that touches audio sets this off, including the
    /// `say` command and an app like Teams waking up.
    private var observer: NSObjectProtocol?

    private func watchForDeviceChanges() {
        // Exactly one, and always on the CURRENT engine. begin() replaces the
        // engine to change device, so an observer left on the old one watches
        // an object nobody uses while the live engine is unwatched. Adding
        // without removing is just as bad the other way: beginWithRetry calls
        // this on every success, so the Nth hardware change would run the
        // whole restart N times.
        if let observer { NotificationCenter.default.removeObserver(observer) }
        observer = NotificationCenter.default.addObserver(
            forName: .AVAudioEngineConfigurationChange,
            object: engine, queue: .main) { [weak self] _ in
                guard let self else { return }
                Log.say("audio hardware changed; taking the microphone again")
                self.engine.stop()
                self.engine.inputNode.removeTap(onBus: 0)
                self.running = false
                // Forget what refused last time. A hardware change is usually
                // someone plugging something in, and a device that failed an
                // hour ago deserves the first look now: skip exists to stop a
                // retry loop, not to blacklist a microphone for the session.
                self.skip = []
                self.triesOnChosen = 0
                // Through the retry walk, not a bare begin(). A new device is
                // exactly when a start races the rebind, and exactly when the
                // best-ranked input turns out not to open. One try here meant
                // plugging a microphone in could leave the room deaf, which is
                // the opposite of what the change is for.
                self.beginWithRetry(attempt: 1) { result in
                    switch result {
                    case .success:
                        Reporter.shared.set("mic", "open")
                    case .failure(let error):
                        Log.say("microphone did not come back: "
                                + error.localizedDescription)
                        Reporter.shared.set("mic", "lost on a device change")
                    }
                }
        }
    }

    private func begin() throws {
        guard !running else { return }

        // A fresh engine, every time.
        //
        // Setting kAudioOutputUnitProperty_CurrentDevice on an input node that
        // has already bound to a device returns noErr and changes nothing: the
        // log said "using HD Pro Webcam C920" and the very next line read the
        // format of the built-in microphone it was still on, and then start()
        // threw -10868 because the node was configured for 48 kHz mono while
        // the hardware was 16 kHz stereo. Two tries, then the fallback walk,
        // then a lid-shut MacBook microphone delivering perfect zeros.
        //
        // An engine that has never had an input node materialised takes the
        // device. So build one here rather than reuse the bound one. This is
        // not the PortAudio trap: nothing global is being torn down, and the
        // old engine is already stopped and untapped by every caller.
        engine = AVAudioEngine()
        let input = engine.inputNode

        // Pick the device BEFORE the format is read: changing it afterwards
        // leaves the converter built for the old one.
        chosen = nil
        if var pick = Self.chooseInput(skipping: skip), let unit = input.audioUnit {
            // Already the system default? Then say nothing and let the engine
            // have it. Setting CurrentDevice is what makes CoreAudio rebind
            // the IO, and the rebind is what a start races; a device that
            // refuses the poke can still be perfectly openable as the default.
            // That is the C920: 16 kHz stereo, -10868 every time it is
            // selected, and fine when nobody selects anything.
            if pick.id == Self.defaultInput() {
                chosen = pick.id
                Log.say("microphone: using \(pick.name) (already the default)")
                Reporter.shared.set("mic_device", pick.name)
                return try startTapping(on: input)
            }
            let err = AudioUnitSetProperty(
                unit, kAudioOutputUnitProperty_CurrentDevice,
                kAudioUnitScope_Global, 0, &pick.id,
                UInt32(MemoryLayout<AudioDeviceID>.size))
            if err == noErr {
                chosen = pick.id
                Log.say("microphone: using \(pick.name)")
                Reporter.shared.set("mic_device", pick.name)
            } else {
                // Name the device we failed on. "could not select" with no
                // subject is a line you cannot act on at two in the morning.
                Log.say("microphone: could not select \(pick.name) (\(err)); "
                        + "using the default")
                Reporter.shared.set("mic_device", "default (\(pick.name) refused)")
            }
        } else {
            Reporter.shared.set("mic_device", "default")
        }

        // Before anything reads the format: enabling voice processing changes
        // the input format, so asking first would cache the wrong one.
        return try startTapping(on: input)
    }

    /// Everything after the device is settled: the converter, the tap, and the
    /// engine. Split out because the default-input path above skips the device
    /// selection entirely and still needs all of this.
    private func startTapping(on input: AVAudioInputNode) throws {
        if Self.voiceProcessing { try input.setVoiceProcessingEnabled(true) }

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
        // format: nil, never the format read above. Selecting a device makes
        // CoreAudio rebind the input on its own thread, so the format can
        // change between the read and the tap; a mismatch is an ObjC
        // exception that no Swift catch can hold, and the app dies before
        // watchForDeviceChanges can save it. nil always means "whatever the
        // node produces now", and handle() follows the buffer's own format.
        input.installTap(onBus: 0, bufferSize: 1024, format: nil) { [weak self] buf, _ in
            self?.handle(buf)
        }
        engine.prepare()
        try engine.start()
        running = true
    }

    private func handle(_ buffer: AVAudioPCMBuffer) {
        counters.lock(); taps += 1; counters.unlock()
        guard let out = outFormat else { return }
        // The tap delivers the node's current format, which is not always the
        // one begin() read. Follow the buffer: a converter built for the old
        // format would fail every frame from here on.
        if converter?.inputFormat != buffer.format {
            converter = AVAudioConverter(from: buffer.format, to: out)
        }
        guard let conv = converter else { return }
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
        let bytes = Int(dst.frameLength) * MemoryLayout<Int16>.size
        let lift = Self.gain
        var loudest: Int16 = 0
        for i in 0..<Int(dst.frameLength) {
            var v = channel[0][i]
            if lift != 1 {
                // Clamped, not wrapped. Int16 overflow turns a loud syllable
                // into a burst of noise at the opposite polarity, which is
                // worse than the quiet it was meant to fix.
                let scaled = Float(v) * lift
                v = Int16(max(-32768, min(32767, scaled)))
                channel[0][i] = v
            }
            // magnitude(of:) rather than abs: Int16.min has no positive twin
            // and abs traps on it, which would crash the audio thread on one
            // unlucky sample.
            let m = v == Int16.min ? Int16.max : (v < 0 ? -v : v)
            if m > loudest { loudest = m }
        }
        counters.lock()
        converted += 1
        emitted += bytes
        peak = max(peak, Float(loudest) / 32768.0)
        counters.unlock()
        onFrames?(Data(bytes: channel[0], count: bytes))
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
