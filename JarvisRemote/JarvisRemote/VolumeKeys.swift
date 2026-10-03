import AVFoundation
import MediaPlayer
import UIKit

/// The iPhone's own volume buttons turn the TV up and down while the remote
/// is open and the room has a volume (the page says so with
/// `{volumeKeys: true}`).
///
/// iOS tells an app nothing about these buttons, so the app watches the
/// phone's own volume. A press moves it one step; the app sends that step
/// to the TV and puts the phone's volume back. A volume view kept off screen
/// stops iOS from showing its volume badge. Music playing on the phone wins:
/// the buttons stay the phone's while anything else plays.
@MainActor
final class VolumeKeys: NSObject {
    /// "volume_up" or "volume_down", for the page to send.
    var onPress: ((String) -> Void)?
    /// What the page asked for; the app is in front or not is the other half.
    var wanted = false { didSet { update() } }

    private let session = AVAudioSession.sharedInstance()
    private let badge = MPVolumeView(frame: CGRect(x: -400, y: -400, width: 40, height: 40))
    private var watch: NSKeyValueObservation?
    private var level: Float = 0.5
    private var active = UIApplication.shared.applicationState == .active
    private var on = false

    override init() {
        super.init()
        badge.alpha = 0.01
        badge.isUserInteractionEnabled = false
        let center = NotificationCenter.default
        center.addObserver(forName: UIApplication.didBecomeActiveNotification, object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.active = true; self?.update() }
        }
        center.addObserver(forName: UIApplication.willResignActiveNotification, object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.active = false; self?.update() }
        }
    }

    /// The hidden volume view has to be on screen, in the window, to keep
    /// the badge away and to set the volume back.
    func attach(to view: UIView) {
        if badge.superview !== view { view.addSubview(badge) }
    }

    private func update() {
        let want = wanted && active && !session.isOtherAudioPlaying
        if want == on { return }
        want ? start() : stop()
    }

    private func start() {
        // Ambient and mixed: the app plays nothing and interrupts nothing.
        do {
            try session.setCategory(.ambient, options: [.mixWithOthers])
            try session.setActive(true)
        } catch { return }
        on = true
        level = session.outputVolume
        // At the very top or bottom a press changes nothing, so iOS reports
        // nothing. The phone's volume moves to the middle to leave room.
        if level > 0.9 || level < 0.1 { level = 0.5; setVolume(level) }
        watch = session.observe(\.outputVolume, options: [.new]) { [weak self] _, change in
            guard let value = change.newValue else { return }
            Task { @MainActor in self?.heard(value) }
        }
    }

    private func stop() {
        on = false
        watch?.invalidate()
        watch = nil
        try? session.setActive(false, options: [.notifyOthersOnDeactivation])
    }

    private func heard(_ value: Float) {
        guard on else { return }
        // The app setting the volume back reports too: that is not a press.
        if abs(value - level) < 0.01 { return }
        if session.isOtherAudioPlaying {
            // Music started on the phone: its volume buttons are its own again.
            stop()
            return
        }
        onPress?(value > level ? "volume_up" : "volume_down")
        setVolume(level)
    }

    private func setVolume(_ value: Float) {
        // The volume view's slider is the one way an app may set the volume.
        // It appears a moment after the view does, so the first try may wait.
        guard let slider = badge.subviews.compactMap({ $0 as? UISlider }).first else {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.05) { [weak self] in
                guard let self, let slider = self.badge.subviews.compactMap({ $0 as? UISlider }).first else { return }
                slider.value = value
            }
            return
        }
        slider.value = value
    }
}
