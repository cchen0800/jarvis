import AppKit
import WebKit

/// A photograph of what the stage is actually showing.
///
/// Everything else this app publishes is a description. `status.json` says the
/// load succeeded, the panel says it holds a URL, the feed says it applied
/// version 36, and all three read perfectly while the television shows a black
/// rectangle. `/tv/report` exists because a request and a result look identical
/// from a terminal. This is the next step down: not what the app believes, but
/// what it drew.
///
/// `WKWebView.takeSnapshot` and not a screen capture, on purpose. A screen
/// capture needs a Screen Recording grant, and nothing reachable over SSH has
/// one: `screencapture` answers "could not create image from display" and
/// `launchctl asuser` cannot switch to the audit session. An app photographing
/// its own web view needs no permission at all.
///
/// Be honest about what it is not. It sees the two web views and nothing else,
/// so the doodle layer (`point_at`, `annotate`) is missing from it, and so is
/// anything sitting on top of this app: the retired kiosk, a screen saver, the
/// television on the wrong input. For those, `occlusion` in the report is still
/// the only witness.
@MainActor
final class Shot {
    static let shared = Shot()

    private var timer: Timer?
    private var busy = false
    private weak var window: StageWindow?

    private static let path: URL = {
        let dir = ProcessInfo.processInfo.environment["BURSE_REPORT_DIR"]
            ?? FileManager.default.homeDirectoryForCurrentUser
                .appendingPathComponent("apps/homectl/BurseStage").path
        return URL(fileURLWithPath: dir).appendingPathComponent("shot.jpg")
    }()

    func start(_ window: StageWindow) {
        self.window = window
        let every = Config.shotEvery
        guard every > 0 else {
            Reporter.shared.set("shot", "off")
            return
        }
        let t = Timer(timeInterval: every, repeats: true) { _ in
            Task { @MainActor in Shot.shared.take() }
        }
        RunLoop.main.add(t, forMode: .common)
        timer = t
        take()
    }

    /// Skipped rather than queued while one is in flight. A snapshot of a busy
    /// page can take longer than the interval, and a backlog of them would be
    /// the appliance photographing itself instead of running the room.
    func take() {
        guard !busy, let window else { return }
        busy = true
        window.snapshot { [weak self] image in
            defer { self?.busy = false }
            guard let image, let data = Self.jpeg(image) else {
                Reporter.shared.set("shot", "no image")
                return
            }
            do {
                try FileManager.default.createDirectory(
                    at: Self.path.deletingLastPathComponent(),
                    withIntermediateDirectories: true)
                try data.write(to: Self.path, options: .atomic)
                Reporter.shared.set("shot", [
                    "at": Date().timeIntervalSince1970,
                    "w": Int(image.size.width), "h": Int(image.size.height),
                    "bytes": data.count])
            } catch {
                Reporter.shared.set("shot", "write failed: \(error)")
            }
        }
    }

    private static func jpeg(_ image: NSImage) -> Data? {
        guard let tiff = image.tiffRepresentation,
              let rep = NSBitmapImageRep(data: tiff) else { return nil }
        return rep.representation(using: .jpeg,
                                  properties: [.compressionFactor: 0.6])
    }
}
