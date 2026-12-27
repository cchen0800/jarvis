import Foundation

/// The appliance's own line to homectl.
///
/// Everything else here is one-way: the room publishes state, the page renders
/// it, and the app draws it. Reading the panel goes the other way, and the file
/// the Reporter writes cannot carry it: `/tv/report` reads that file off the
/// Mini's disk, so a laptop's report never reaches the room at all.
///
/// The token is not compiled in and not in the plist. The stage page already
/// has it baked in by homectl, and hands it over on load. One copy, one place
/// it comes from, and nothing to rotate here when it changes.
enum Home {
    private static let lock = NSLock()
    nonisolated(unsafe) private static var base = ""
    nonisolated(unsafe) private static var token = ""

    /// Called once by the stage page, which homectl served with both of these
    /// already in it.
    static func credit(base: String, token: String) {
        lock.lock()
        Self.base = base.hasSuffix("/") ? String(base.dropLast()) : base
        Self.token = token
        lock.unlock()
        Log.say("homectl at \(Self.base)")
    }

    static var ready: Bool {
        lock.lock(); defer { lock.unlock() }
        return !base.isEmpty
    }

    /// Like `get`, with the timeout named by the caller and no complaint on
    /// a timeout. The state feed holds a poll open for 25 seconds on purpose,
    /// so the ordinary 8 second limit would call every healthy quiet minute
    /// a failure.
    @discardableResult
    static func getRaw(_ path: String, timeout: Double,
                       done: @escaping @Sendable ([String: Any]?) -> Void) -> URLSessionDataTask? {
        lock.lock()
        let (b, t) = (base, token)
        lock.unlock()
        guard !b.isEmpty, let url = URL(string: b + path) else { done(nil); return nil }
        var req = URLRequest(url: url)
        req.timeoutInterval = timeout
        req.cachePolicy = .reloadIgnoringLocalCacheData
        if !t.isEmpty { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        let task = URLSession.shared.dataTask(with: req) { data, response, error in
            let code = (response as? HTTPURLResponse)?.statusCode ?? 0
            guard let data, error == nil, code < 400,
                  let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
            else {
                if code >= 400 { Log.say("homectl GET \(path) returned \(code)") }
                return done(nil)
            }
            done(obj)
        }
        task.resume()
        return task
    }

    /// Ask the room for something and wait. Used once, for the snapshot
    /// script: keeping a copy of that in Swift would mean two DOM walkers
    /// drifting apart, and `ref_7` only means anything if it means the same
    /// thing in both browsers.
    static func get(_ path: String, done: @escaping @Sendable ([String: Any]?) -> Void) {
        lock.lock()
        let (b, t) = (base, token)
        lock.unlock()
        guard !b.isEmpty, let url = URL(string: b + path) else { return done(nil) }
        var req = URLRequest(url: url)
        req.timeoutInterval = 8
        if !t.isEmpty { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        URLSession.shared.dataTask(with: req) { data, response, error in
            // The status code, always. A 401 answers with perfectly valid
            // JSON that simply lacks the field the caller wanted, so without
            // this the failure is a silent nil and looks like the code never
            // ran at all.
            let code = (response as? HTTPURLResponse)?.statusCode ?? 0
            guard let data, error == nil, code < 400,
                  let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
            else {
                Log.say("homectl GET \(path) failed: \(code) "
                        + (error?.localizedDescription ?? "unreadable"))
                return done(nil)
            }
            done(obj)
        }.resume()
    }

    /// Fire and forget. Nothing here is worth making the caller wait, and a
    /// room that is briefly unreachable must not stall the screen.
    static func post(_ path: String, _ body: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: body) else { return }
        post(path, data: data, retryLeft: path == "/stage/act-result" ? 1 : 0)
    }

    private static func post(_ path: String, data: Data, retryLeft: Int) {
        lock.lock()
        let (b, t) = (base, token)
        lock.unlock()
        guard !b.isEmpty, let url = URL(string: b + path) else { return }

        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 8
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if !t.isEmpty { req.setValue("Bearer \(t)", forHTTPHeaderField: "Authorization") }
        req.httpBody = data
        URLSession.shared.dataTask(with: req) { _, response, error in
            if let error {
                Log.say("homectl \(path) failed: \(error.localizedDescription)")
                if retryLeft > 0 {
                    DispatchQueue.global().asyncAfter(deadline: .now() + 0.15) {
                        post(path, data: data, retryLeft: retryLeft - 1)
                    }
                }
            } else if let http = response as? HTTPURLResponse, http.statusCode >= 400 {
                Log.say("homectl \(path) returned \(http.statusCode)")
            }
        }.resume()
    }
}
