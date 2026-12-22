import AppKit
import WebKit

/// A test run nobody sees (BURSE_HIDDEN=1).
///
/// Chris, 2026-12-21, with a game test over his work: "Can you simulate it
/// under a hood without having it to take over my display?" The window is
/// real and on the display, because a page with no display gets no frames,
/// but it sits under the desktop picture. It takes no focus, no click and no
/// Dock icon, and it makes no sound.
enum HiddenRun {
    static var on: Bool { Config.hidden }

    /// Under the desktop picture, which is under every window.
    static let level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)) - 1)

    /// WebKit stops the clock of a page that is covered, and this one always
    /// is, so its look at that is switched off. The page plays its sound to
    /// nobody: muted from outside, so a game still finds its sound running.
    @MainActor static func prepare(_ view: WKWebView) {
        guard on else { return }
        let seen = Selector(("_setWindowOcclusionDetectionEnabled:"))
        if view.responds(to: seen) {
            typealias Set = @convention(c) (AnyObject, Selector, Bool) -> Void
            unsafeBitCast(view.method(for: seen), to: Set.self)(view, seen, false)
        }
        let mute = Selector(("_setPageMuted:"))
        if view.responds(to: mute) {
            typealias Set = @convention(c) (AnyObject, Selector, UInt) -> Void
            unsafeBitCast(view.method(for: mute), to: Set.self)(view, mute, 1)
        }
    }
}
