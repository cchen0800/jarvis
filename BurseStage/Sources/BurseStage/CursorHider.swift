import AppKit
import Darwin

/// Keeps the mouse pointer off the TV, whatever app is in front.
///
/// The app used to call `NSCursor.hide()` once at launch. macOS honours that
/// only while this app is the front app. When Spotify, Teams or Minecraft took
/// the front (Spotify had it on 2026-12-09), the pointer came back over every
/// YouTube video and stayed. Three things now keep it gone:
///
/// 1. A private window-server switch lets this app hide the pointer while it
///    is in the background. Many "hide the cursor" utilities use it. If a
///    macOS update removes it, the lookup fails and the next two still work.
/// 2. The pointer is hidden again whenever this app comes to the front, and
///    whenever the pointer moves.
/// 3. A pointer that sits still for three seconds moves to the bottom right
///    corner of the TV, where at most one pixel of it can show.
///
/// The remote's pointer is drawn by the stage, not by macOS, and its clicks
/// and wheel turns go straight to the page, so moving the real one changes
/// nothing they do.
@MainActor
enum CursorHider {
    private static var last = NSPoint(x: -1, y: -1)
    private static var stillSince = Date()
    private static var parked = false

    static func start() {
        guard Config.hideCursor else { return }
        hideInBackground()
        hide()
        NotificationCenter.default.addObserver(
            forName: NSApplication.didBecomeActiveNotification,
            object: nil, queue: .main) { _ in
                MainActor.assumeIsolated { hide() }
        }
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in
            MainActor.assumeIsolated { tick() }
        }
    }

    private static func hide() {
        NSCursor.hide()
        CGDisplayHideCursor(CGMainDisplayID())
    }

    private static func tick() {
        let now = NSEvent.mouseLocation
        if now != last {
            last = now
            stillSince = Date()
            // Our own move to the corner is a move too; it needs no new hide.
            if !parked { hide() }
            parked = false
            return
        }
        guard !parked, Date().timeIntervalSince(stillSince) >= 3 else { return }
        park()
    }

    /// The bottom right pixel of the TV, in the window server's numbers,
    /// which count down from the top of the first display.
    private static func park() {
        let tv = NSScreen.burseTarget().frame
        let top = NSScreen.screens.first?.frame.maxY ?? tv.maxY
        let corner = CGPoint(x: tv.maxX - 1, y: top - tv.minY - 1)
        CGWarpMouseCursorPosition(corner)
        parked = true
        last = NSEvent.mouseLocation
    }

    /// `CGSSetConnectionProperty(conn, conn, "SetsCursorInBackground", true)`,
    /// looked up at run time so a macOS without it costs only a log line.
    private static func hideInBackground() {
        typealias Conn = @convention(c) () -> Int32
        typealias SetProp = @convention(c) (Int32, Int32, CFString, CFTypeRef) -> Int32
        let any = UnsafeMutableRawPointer(bitPattern: -2)  // RTLD_DEFAULT
        guard let c = dlsym(any, "_CGSDefaultConnection"),
              let s = dlsym(any, "CGSSetConnectionProperty") else {
            Log.say("cursor: background hide not offered by this macOS")
            return
        }
        let conn = unsafeBitCast(c, to: Conn.self)()
        let err = unsafeBitCast(s, to: SetProp.self)(
            conn, conn, "SetsCursorInBackground" as CFString, kCFBooleanTrue)
        Log.say("cursor: background hide \(err == 0 ? "on" : "refused (\(err))")")
    }
}
