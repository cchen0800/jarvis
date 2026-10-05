import AppKit
import WebKit

/// The remote's wheel: a scroll the page takes as a real one.
///
/// A scroll from the phone used to be `window.scrollBy`, a tenth of the
/// screen or more in one jump, ten jumps a second, and a read of the whole
/// page after every jump. Three faults came from that (the bedroom TV,
/// 2026-10-04):
///
/// - A long scroll outran the page. The TV draws 4K, the page had to draw a
///   new screenful for each jump, and YouTube loads more results only while
///   it has time to. Far enough down, the screen was black.
/// - A tap during the catching-up landed on what arrived a moment later,
///   not on what was under the pointer when he tapped.
/// - Only the window scrolled. A list inside the page (a side panel, a chat,
///   a sheet over the page) never moved.
///
/// Now the amount asked for is added to a distance still to go, and a timer
/// moves a part of it each frame with a real wheel event at the pointer.
/// WebKit scrolls a wheel event off the page's main thread and draws ahead
/// in the direction of travel, and each site loads as it would under a
/// mouse. The page is read once, after the scroll has stopped.
extension BrowserPanel {
    /// Wheel events a second. The bedroom TV shows 30 pictures a second, so
    /// two events share one picture there, which costs nothing.
    private static let wheelRate: CGFloat = 60
    /// The part of what is left that one frame moves. A fifth is quick when
    /// a scroll starts and takes about a third of a second to settle.
    private static let wheelEase: CGFloat = 0.2

    /// Scroll by a part of the screen: 1 is one screenful down, -0.5 half a
    /// screen up. `speed` is the most screens in a second, and `hold` the
    /// most screens that may still be owed, so the page never coasts on for
    /// seconds after the finger has stopped. Both come from the room, so
    /// they can change without a new build of this app.
    func wheel(by screens: Double, speed: Double = 4, hold: Double = 1.5) {
        guard isShowing, screens != 0, screens.isFinite else { return }
        scrollStop(why: "wheel")
        let h = max(1, web.bounds.height)
        let add = CGFloat(screens) * h
        // A turn the other way starts from here, not after what was left.
        if wheelLeft != 0, (add > 0) != (wheelLeft > 0) { wheelLeft = 0 }
        let most = CGFloat(max(0.2, min(20, hold))) * h
        wheelLeft = max(-most, min(most, wheelLeft + add))
        wheelCap = max(1, CGFloat(max(0.25, min(40, speed))) * h / Self.wheelRate)
        wheelRead?.cancel()
        guard wheelTimer == nil else { return }
        wheelSum = 0
        wheelBegan = Date()
        let t = Timer(timeInterval: 1.0 / Double(Self.wheelRate), repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.wheelTick() }
        }
        RunLoop.main.add(t, forMode: .common)
        wheelTimer = t
        wheelTick()
    }

    private func wheelTick() {
        guard isShowing, abs(wheelLeft) >= 1 else { return wheelStop() }
        var step = wheelLeft * Self.wheelEase
        step = max(-wheelCap, min(wheelCap, step))
        // Whole points, and never less than one, or the last few would take
        // a second to arrive.
        step = step.rounded(.awayFromZero)
        if abs(step) > abs(wheelLeft) { step = wheelLeft.rounded(.towardZero) }
        wheelLeft -= step
        wheelSum += step
        send(wheel: step)
    }

    /// Stop the wheel where it is. `read` asks for the one read of the page
    /// that follows a scroll, half a second after it stops: the room wants
    /// to know what is on screen, and a read during the scroll is what made
    /// the page stutter.
    func wheelStop(read: Bool = true) {
        wheelLeft = 0
        guard let t = wheelTimer else { return }
        t.invalidate()
        wheelTimer = nil
        let screens = wheelSum / max(1, web.bounds.height)
        Log.say(String(format: "panel wheeled %@ %.1f screens in %.1f s",
                       screens < 0 ? "up" : "down", abs(screens),
                       Date().timeIntervalSince(wheelBegan)))
        wheelRead?.cancel()
        guard read else { return }
        let work = DispatchWorkItem { [weak self] in
            MainActor.assumeIsolated { self?.report(by: "scroll") }
        }
        wheelRead = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5, execute: work)
    }

    /// One wheel event, `dy` points down the page, at the remote's pointer
    /// when it is over the app and at the middle of the page when it is not.
    private func send(wheel dy: CGFloat) {
        let at = pointerAt.flatMap { screenPoint(fx: $0.x, fy: $0.y) }
            ?? web.convert(NSPoint(x: web.bounds.midX, y: web.bounds.midY), to: nil)
        // A wheel turned towards the person is a positive number, and moves
        // the page up. Down the page is negative.
        guard let cg = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 1,
                               wheel1: Int32(-dy), wheel2: 0, wheel3: 0) else { return }
        // An event made this way belongs to no window, so AppKit gives its
        // place on the screen as its place "in the window", and WebKit reads
        // that number as a point in this window. So the point in the window
        // is written here as if it were a point on the screen. (Fields 91
        // and 92, the window under the pointer, do not carry over: tried in
        // tools/panel_probe, 2026-10-04.) Places on the screen are counted
        // from the top of the first display.
        let top = NSScreen.screens.first?.frame.maxY ?? 0
        cg.location = CGPoint(x: at.x, y: top - at.y)
        guard let ev = NSEvent(cgEvent: cg) else { return }
        web.scrollWheel(with: ev)
    }
}
