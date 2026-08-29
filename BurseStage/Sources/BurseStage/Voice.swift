import AVFoundation

/// Burse's voice on this machine.
///
/// The room answers through homectl, on the room's speaker, because that is
/// where the person standing in the bedroom is. Everywhere else the answer
/// arrives as text on the wake-gate socket and, until this existed, was
/// dropped on the floor. The symptom was not silence but something worse: the
/// laptop looked like a dead microphone while it was in fact hearing perfectly
/// and being answered in another room.
///
/// While this is talking the microphone is muted. `setVoiceProcessingEnabled`
/// gives the input hardware echo cancellation, and it very likely handles this
/// on its own, but "very likely" is how Jarvis ended up answering his own
/// questions in a follow-up window. The gate costs nothing and does not depend
/// on being right about what the hardware does.
/// Unchecked because `lock` guards the two mutable fields, which the compiler
/// cannot see; `speaking` is read from the audio thread on every buffer.
final class Voice: NSObject, @unchecked Sendable {
    private let synth = AVSpeechSynthesizer()
    private let lock = NSLock()
    private var speakingUntil = Date.distantPast
    private var spoken = 0

    /// How long the microphone stays shut after the last word. A speaker does
    /// not stop dead: the tail of a sentence is still in the room, and on a
    /// laptop it is 20 cm from the microphone.
    private static let tail = 0.4

    /// How far ahead the gate is held while words are still coming.
    ///
    /// Deliberately short, and refreshed on every word rather than set once
    /// for the whole sentence. A single long hold covering the estimated
    /// duration would be simpler and would go wrong in the worst way there
    /// is: if the synthesiser never reports finishing, the microphone stays
    /// shut and the room goes quietly deaf. This lapses on its own in a
    /// second, which is the failure Chris would rather have.
    private static let lead = 2.0

    override init() {
        super.init()
        synth.delegate = self
    }

    /// Say it here, now, replacing anything still in the air.
    ///
    /// A queued backlog is the wrong behaviour for an assistant: by the time
    /// the third answer plays, the question it answered is two questions old.
    func say(_ text: String) {
        let clean = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty else { return }
        synth.stopSpeaking(at: .immediate)

        let u = AVSpeechUtterance(string: clean)
        if let name = Config.voiceName,
           let voice = AVSpeechSynthesisVoice.speechVoices()
            .first(where: { $0.name.caseInsensitiveCompare(name) == .orderedSame }) {
            u.voice = voice
        }
        lock.lock()
        // Hold the gate from now, not from when the first word lands. The
        // synthesiser takes a moment to start and the microphone must already
        // be shut by then.
        speakingUntil = Date().addingTimeInterval(Self.lead)
        spoken += 1
        lock.unlock()
        Log.say("speaking here: \(clean.prefix(60))")
        synth.speak(u)
    }

    /// Whether the microphone should be shut right now.
    var isSpeaking: Bool {
        lock.lock(); defer { lock.unlock() }
        return Date() < speakingUntil
    }

    var stats: [String: Any] {
        lock.lock(); defer { lock.unlock() }
        return ["spoken": spoken, "speaking": Date() < speakingUntil]
    }

    /// Push the gate forward. Called per word, so it tracks real speech.
    private func hold(_ seconds: Double) {
        lock.lock()
        let want = Date().addingTimeInterval(seconds)
        // Never shorten a hold that is already longer: the tail after one
        // utterance must not cut into the next one already under way.
        if want > speakingUntil || seconds <= Self.tail { speakingUntil = want }
        lock.unlock()
    }
}

extension Voice: AVSpeechSynthesizerDelegate {
    func speechSynthesizer(_ s: AVSpeechSynthesizer,
                           willSpeakRangeOfSpeechString range: NSRange,
                           utterance: AVSpeechUtterance) { hold(Self.lead) }
    func speechSynthesizer(_ s: AVSpeechSynthesizer,
                           didFinish u: AVSpeechUtterance) { hold(Self.tail) }
    func speechSynthesizer(_ s: AVSpeechSynthesizer,
                           didCancel u: AVSpeechUtterance) { hold(Self.tail) }
}
