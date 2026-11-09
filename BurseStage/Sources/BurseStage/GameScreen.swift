import AppKit
import AVFoundation
import ScreenCaptureKit

/// Minecraft drawn inside the TV app (Chris, 2026-11-08: "can you get rid of
/// the strip and fully embed the game?").
///
/// The game runs in an ordinary window: in macOS full screen it moves to a
/// Space of its own, where this app cannot follow it. A window brings the
/// menu bar and its own title bar onto the TV. So this app stays on top,
/// full screen, and shows a live copy of the game window with its title bar
/// cut off, the way a screen recording reads a window. The game is still
/// the active app underneath, so the pad's keys reach it (GameHands).
///
/// It needs the Screen Recording grant. macOS asks once, on the TV. Without
/// it `show` answers false and the game plays in its window as before.
@MainActor final class GameScreen: NSObject, SCStreamDelegate {
    static let shared = GameScreen()

    /// The macOS title bar on top of the game's window, cut off the copy.
    /// BURSE_GAME_BAR changes it without a rebuild.
    private let bar = Double(ProcessInfo.processInfo.environment["BURSE_GAME_BAR"] ?? "") ?? 28

    private let view = NSView()
    private let output = Output()
    private var stream: SCStream?
    private weak var window: NSWindow?

    override init() {
        super.init()
        view.wantsLayer = true
        view.layer = output.layer
        output.layer.videoGravity = .resizeAspectFill
        output.layer.backgroundColor = NSColor.black.cgColor
    }

    var showing: Bool { stream != nil }

    /// Start the copy of the game's biggest window over the whole stage.
    /// False when it could not start (no grant, no window yet).
    func show(pid: pid_t, in window: NSWindow) async -> Bool {
        await hide()
        let content: SCShareableContent
        do {
            content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: false)
        } catch {
            Log.say("game screen: no screen recording (\(error.localizedDescription))")
            return false
        }
        let mine = content.windows.filter { $0.owningApplication?.processID == pid && $0.frame.width > 400 }
        guard let win = mine.max(by: { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }) else {
            Log.say("game screen: the game has no window yet")
            return false
        }
        let scale = window.backingScaleFactor
        let cut = min(bar, win.frame.height / 4)
        let cfg = SCStreamConfiguration()
        cfg.sourceRect = CGRect(x: 0, y: cut, width: win.frame.width, height: win.frame.height - cut)
        cfg.width = Int(win.frame.width * scale)
        cfg.height = Int((win.frame.height - cut) * scale)
        cfg.minimumFrameInterval = CMTime(value: 1, timescale: 60)
        cfg.queueDepth = 4
        cfg.showsCursor = true                  // the inventory's pointer is in the copy
        cfg.capturesAudio = false
        let s = SCStream(filter: SCContentFilter(desktopIndependentWindow: win), configuration: cfg, delegate: self)
        do {
            try s.addStreamOutput(output, type: .screen, sampleHandlerQueue: output.queue)
            try await s.startCapture()
        } catch {
            Log.say("game screen: could not start (\(error.localizedDescription))")
            return false
        }
        stream = s
        // Clicks go through to the game under this window: a real click
        // lands on the top window, and the game only takes real clicks.
        self.window = window
        window.ignoresMouseEvents = true
        if let root = window.contentView {
            view.frame = root.bounds
            view.autoresizingMask = [.width, .height]
            root.addSubview(view)               // over the stage, the panel and everything
        }
        Log.say("game screen: on, \(Int(win.frame.width))x\(Int(win.frame.height)) window, \(Int(cut)) cut")
        return true
    }

    func hide() async {
        window?.ignoresMouseEvents = false
        window = nil
        view.removeFromSuperview()
        output.layer.flushAndRemoveImage()
        guard let s = stream else { return }
        stream = nil
        try? await s.stopCapture()
        Log.say("game screen: off")
    }

    nonisolated func stream(_ stream: SCStream, didStopWithError error: Error) {
        Log.say("game screen: stopped (\(error.localizedDescription))")
        let id = ObjectIdentifier(stream)
        Task { @MainActor in
            if let s = self.stream, ObjectIdentifier(s) == id { await self.hide() }
        }
    }

    /// The frames, off the main thread, straight into the layer.
    private final class Output: NSObject, SCStreamOutput, @unchecked Sendable {
        let layer = AVSampleBufferDisplayLayer()
        let queue = DispatchQueue(label: "gamescreen")
        private var saved = Date.distantPast

        func stream(_ stream: SCStream, didOutputSampleBuffer buffer: CMSampleBuffer, of type: SCStreamOutputType) {
            guard type == .screen, buffer.isValid,
                  let info = CMSampleBufferGetSampleAttachmentsArray(buffer, createIfNecessary: false) as? [[SCStreamFrameInfo: Any]],
                  let raw = info.first?[.status] as? Int,
                  SCFrameStatus(rawValue: raw) == .complete else { return }
            nonisolated(unsafe) let frame = buffer
            // A frame every 10 s, so "is the game still moving" can be read
            // from another machine by comparing two of them.
            if Date().timeIntervalSince(saved) > 10 { saved = Date(); keep(frame) }
            if layer.status == .failed { layer.flush() }
            layer.enqueue(frame)
        }

        /// The latest frame, as a picture on disk, so the cut and the motion
        /// can be checked from another machine: /tmp/burse-game-frame.png.
        private func keep(_ buffer: CMSampleBuffer) {
            guard let px = CMSampleBufferGetImageBuffer(buffer) else { return }
            let ci = CIImage(cvPixelBuffer: px)
            let rep = NSBitmapImageRep(ciImage: ci)
            try? rep.representation(using: .png, properties: [:])?
                .write(to: URL(fileURLWithPath: "/tmp/burse-game-frame.png"))
        }
    }
}
