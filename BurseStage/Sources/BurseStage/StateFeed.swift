import Foundation
import WebKit

/// The long poll that tells the appliance what to show, held in Swift.
///
/// It used to live in the stage page, which is a WKWebView, and WebKit
/// suspends a page in a window nobody is looking at. The symptom was as bad
/// as symptoms get: the app managed exactly one round trip after each launch
/// and then obeyed nothing, while the window stayed up, the log stayed clean,
/// the microphone stayed open and the status file stayed fresh. Every visible
/// sign said healthy. Bringing the window to the front drained the whole
/// backlog at once, which is what finally named it.
///
/// So the transport is native and the page only draws. URLSession does not
/// care whether anyone is looking at the window, which is the right answer
/// for a machine that is supposed to obey from across the room.
final class StateFeed: NSObject, @unchecked Sendable {
    private let lock = NSLock()
    private var since = 0
    private var stopped = false
    private var lastHeard = Date()
    private weak var web: WKWebView?
    private var task: URLSessionDataTask?

    /// Long enough that an idle room is not a stream of requests, short enough
    /// that a wedged connection is noticed. The server caps its own wait at 30.
    private let hold = 25

    /// The remote's pointer, read off the state here rather than by the page.
    /// The state carries `pointer: {x, y, n, at}` as fractions of the screen,
    /// and the window draws the dot and moves the mouse in the panel itself.
    /// Through the page it was a drawn dot, three hops and a script inside
    /// the streaming site later. Called on the main thread with a position
    /// not seen before.
    var onPointer: ((Double, Double, Int, Double) -> Void)?
    private var pointerSeen = 0

    init(feeding web: WKWebView) {
        self.web = web
        super.init()
    }

    func start() {
        lock.lock(); stopped = false; lock.unlock()
        Log.say("state feed started")
        tick()
    }

    func stop() {
        lock.lock(); stopped = true; let t = task; lock.unlock()
        t?.cancel()
    }

    /// Seconds since the room last answered. Absence is the signal worth
    /// reporting, so the number goes in the status file rather than the log.
    var quietFor: TimeInterval {
        lock.lock(); defer { lock.unlock() }
        return Date().timeIntervalSince(lastHeard)
    }

    private func tick() {
        lock.lock()
        let (isStopped, from) = (stopped, since)
        lock.unlock()
        guard !isStopped, Home.ready else {
            // No credentials yet: the page hands those over at hello. Come
            // back rather than giving up, or a slow first load is permanent.
            return retry(after: 1)
        }

        Home.getRaw("/tv/state?since=\(from)&wait=\(hold)",
                    timeout: Double(hold) + 10) { [weak self] obj in
            guard let self else { return }
            guard let obj, let version = obj["version"] as? Int else {
                // Report the gap, then keep trying. A feed that gives up is
                // the failure this file exists to prevent.
                return self.retry(after: 2)
            }
            self.lock.lock()
            self.since = version
            self.lastHeard = Date()
            self.lock.unlock()
            // Recorded, not logged: it happens every few seconds and the
            // useful signal is its absence. `feed` going stale in the status
            // file is what "the room stopped obeying" looks like from outside.
            Reporter.shared.set("feed", ["version": version,
                                         "at": Date().timeIntervalSince1970])
            self.hand(obj)
            self.retry(after: 0)
        }
    }

    private func retry(after seconds: Double) {
        lock.lock(); let isStopped = stopped; lock.unlock()
        guard !isStopped else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { [weak self] in
            self?.tick()
        }
    }

    /// Hand the state to the page to draw.
    private func hand(_ state: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: state),
              let json = String(data: data, encoding: .utf8) else { return }
        if let p = state["pointer"] as? [String: Any],
           let n = p["n"] as? Int, let x = p["x"] as? Double, let y = p["y"] as? Double {
            lock.lock()
            let fresh = n != pointerSeen
            pointerSeen = n
            lock.unlock()
            let at = p["at"] as? Double ?? 0
            // A position from before this app started (or a pause on the
            // poll) is history, not a pointer; drawing it put a dot on the
            // screen a minute after the finger left.
            if fresh, Date().timeIntervalSince1970 - at < 2.0 {
                DispatchQueue.main.async { [weak self] in self?.onPointer?(x, y, n, at) }
            }
        }
        DispatchQueue.main.async { [weak self] in
            // window.burseState is defined by the stage page. If it is not
            // there the page has not finished loading, and the next poll
            // carries the same state along, so nothing is lost.
            self?.web?.evaluateJavaScript(
                "window.burseState && window.burseState(\(json))") { _, error in
                if let error {
                    Log.say("stage could not draw: \(error.localizedDescription)")
                }
            }
        }
    }
}
