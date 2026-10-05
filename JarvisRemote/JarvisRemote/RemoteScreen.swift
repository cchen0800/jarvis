import SwiftUI
import UIKit
import WebKit

/// The address the app opens: the same door the phone's browser uses, behind
/// the same Google sign-in. The app asks for nothing wider.
private let home = URL(string: "https://jarvis.leveragedxlabs.com/")!

/// Sites that may open inside the app: the remote itself (through the public
/// door or straight from the Mini on the Wi-Fi) and Google's sign-in. Any
/// other link opens in Safari.
private func isOurs(_ url: URL) -> Bool {
    guard let host = url.host?.lowercased() else { return true }
    if let lan = Wifi.address?.host?.lowercased(), host == lan { return true }
    let ours = ["leveragedxlabs.com", "google.com", "gstatic.com", "googleusercontent.com"]
    return ours.contains { host == $0 || host.hasSuffix("." + $0) }
}

@Observable
final class RemoteState {
    var failed: String?
}

struct RemoteScreen: View {
    @State private var state = RemoteState()
    @State private var reloads = 0

    var body: some View {
        ZStack {
            RemoteWeb(state: state, reloads: reloads)
            if let why = state.failed {
                VStack(spacing: 14) {
                    Text("Jarvis is not answering")
                        .font(.headline)
                    Text(why)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                    Button("Try again") {
                        state.failed = nil
                        reloads += 1
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(.white)
                    .foregroundStyle(.black)
                }
                .padding(32)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(Color(red: 5 / 255, green: 7 / 255, blue: 12 / 255))
            }
        }
    }
}

struct RemoteWeb: UIViewRepresentable {
    let state: RemoteState
    let reloads: Int

    func makeCoordinator() -> Coordinator { Coordinator(state: state) }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        // The default store keeps cookies on disk, so the Google sign-in
        // lasts as long as it does in Safari.
        config.websiteDataStore = .default()
        config.allowsInlineMediaPlayback = true
        // Google refuses to sign in inside an app's web view that does not
        // say it is Safari. This is Safari's own engine, so it is true.
        config.applicationNameForUserAgent = "Version/18.0 Mobile/15E148 Safari/604.1"
        // remote.js asks for a tap here instead of its hidden-switch trick.
        config.userContentController.add(context.coordinator, name: "jarvis")

        let web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = context.coordinator
        web.uiDelegate = context.coordinator
        web.isOpaque = false
        web.backgroundColor = UIColor(red: 5 / 255, green: 7 / 255, blue: 12 / 255, alpha: 1)
        web.scrollView.backgroundColor = web.backgroundColor
        // The page lays itself out under the notch and the home bar
        // (viewport-fit=cover), like the saved web app does.
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.scrollView.isScrollEnabled = false
        web.scrollView.bounces = false
        // iOS 26 and later lay a soft dark fade over a page that runs under
        // the status bar. The page draws its own picture there, so no edge
        // gets one.
        if #available(iOS 26.0, *) {
            let scroll = web.scrollView
            for edge in [scroll.topEdgeEffect, scroll.bottomEdgeEffect, scroll.leftEdgeEffect, scroll.rightEdgeEffect] {
                edge.isHidden = true
            }
        }
        web.allowsBackForwardNavigationGestures = false
        #if DEBUG
        web.isInspectable = true
        #endif
        context.coordinator.web = web
        context.coordinator.reloads = reloads
        context.coordinator.volumeKeys.attach(to: web)
        Task { await context.coordinator.pickDoor() }
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {
        guard context.coordinator.reloads != reloads else { return }
        context.coordinator.reloads = reloads
        Task { await context.coordinator.pickDoor(reload: true) }
    }

    @MainActor
    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
        let state: RemoteState
        var reloads = 0
        weak var web: WKWebView?
        private var enrolling = false
        private let tap = UIImpactFeedbackGenerator(style: .light)
        private let thud = UIImpactFeedbackGenerator(style: .medium)
        /// The phone's volume buttons, for the TV (VolumeKeys.swift).
        let volumeKeys = VolumeKeys()

        init(state: RemoteState) {
            self.state = state
            super.init()
            // A prepared engine buzzes the moment it is asked; a cold one
            // can lag the finger.
            tap.prepare()
            volumeKeys.onPress = { [weak self] key in
                // The page sends it like its own volume key, through the
                // door it already uses and with the room it is on.
                self?.web?.evaluateJavaScript("window.jarvisRemote && window.jarvisRemote.key('\(key)')")
            }
            // Walking out of the house, or back in: check the door again.
            NotificationCenter.default.addObserver(forName: UIApplication.didBecomeActiveNotification,
                                                   object: nil, queue: .main) { [weak self] _ in
                Task { await self?.pickDoor() }
            }
        }

        // MARK: which door

        /// The Mini straight over the Wi-Fi when it answers this phone's key,
        /// else the public door. The page and its room stay the same.
        func pickDoor(reload: Bool = false) async {
            guard let web else { return }
            let page = Wifi.page(of: web.url)
            if let lan = Wifi.address, let key = DeviceKey.read() {
                switch await Wifi.knock(lan, key: key) {
                case .open:
                    if Wifi.isLan(web.url) && !reload { return }
                    await Wifi.giveCookie(key, for: lan, to: web)
                    return load(lan, page)
                case .forgotten:
                    // Forgotten on the Mini: drop it, and the public door mints a new one.
                    DeviceKey.forget()
                case .away:
                    break
                }
            }
            if web.url == nil || Wifi.isLan(web.url) || reload { load(home, page) }
        }

        private func load(_ base: URL, _ page: String) {
            state.failed = nil
            web?.load(URLRequest(url: URL(string: page, relativeTo: base)?.absoluteURL ?? base))
        }

        /// On the public page, signed in: ask the Mini for this phone's Wi-Fi
        /// key once, and refresh where the Mini is on the Wi-Fi every time.
        private func enroll(_ web: WKWebView) {
            guard let url = web.url, url.host == home.host,
                  !url.path.hasPrefix("/oauth2"), !enrolling else { return }
            enrolling = true
            let hasKey = DeviceKey.read() != nil
            let js = hasKey
                ? "const r = await fetch('/device/lan', {credentials: 'same-origin', cache: 'no-store'}); return r.ok ? await r.text() : null"
                : "const r = await fetch('/device/key', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name})}); return r.ok ? await r.text() : null"
            web.callAsyncJavaScript(js, arguments: ["name": UIDevice.current.name], in: nil, in: .page) { [weak self] result in
                guard let self else { return }
                self.enrolling = false
                guard case .success(let value) = result, let text = value as? String,
                      let data = text.data(using: .utf8),
                      let out = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return }
                if let lan = out["lan"] as? String, let url = URL(string: lan), url.scheme == "http" {
                    Wifi.address = url
                }
                if let key = out["key"] as? String {
                    DeviceKey.save(key)
                    Task { await self.pickDoor() }
                }
            }
        }

        // MARK: messages from the page

        func userContentController(_ controller: WKUserContentController,
                                   didReceive message: WKScriptMessage) {
            guard let body = message.body as? [String: Any] else { return }
            switch body["haptic"] as? String {
            case "strong": thud.impactOccurred(); thud.prepare()
            // Prepared again after each buzz, so the next press is not late.
            case "tap": tap.impactOccurred(); tap.prepare()
            default: break
            }
            // The page says when its room has a volume to turn.
            if let wanted = body["volumeKeys"] as? Bool { volumeKeys.wanted = wanted }
            // The room it is on is what Siri and the buttons mean by "the TV".
            if let room = (body["room"] as? String).flatMap(TVRoom.init(rawValue:)) { Vault.room = room }
        }

        // MARK: where links go

        func webView(_ web: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let url = action.request.url else { return decisionHandler(.allow) }
            if ["http", "https", "about", "blob", "data"].contains(url.scheme ?? ""),
               isOurs(url) || action.targetFrame?.isMainFrame == false {
                return decisionHandler(.allow)
            }
            UIApplication.shared.open(url)
            decisionHandler(.cancel)
        }

        // A link that asks for a new window opens here if it is ours, else in Safari.
        func webView(_ web: WKWebView, createWebViewWith config: WKWebViewConfiguration,
                     for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            if let url = action.request.url {
                if isOurs(url) { web.load(action.request) } else { UIApplication.shared.open(url) }
            }
            return nil
        }

        // The page's own confirm() (taking the TV over what is playing).
        func webView(_ web: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                     initiatedByFrame frame: WKFrameInfo,
                     completionHandler: @escaping (Bool) -> Void) {
            let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "Cancel", style: .cancel) { _ in completionHandler(false) })
            alert.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler(true) })
            present(alert, from: web, otherwise: { completionHandler(false) })
        }

        func webView(_ web: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                     initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
            let alert = UIAlertController(title: nil, message: message, preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler() })
            present(alert, from: web, otherwise: completionHandler)
        }

        private func present(_ alert: UIAlertController, from web: WKWebView, otherwise: @escaping () -> Void) {
            guard let top = web.window?.rootViewController else { return otherwise() }
            var shown = top
            while let next = shown.presentedViewController { shown = next }
            shown.present(alert, animated: true)
        }

        // MARK: failures

        func webView(_ web: WKWebView, didFailProvisionalNavigation nav: WKNavigation!, withError error: Error) {
            // The Wi-Fi dropped between the knock and the load: take the public door.
            let failing = (error as NSError).userInfo[NSURLErrorFailingURLErrorKey] as? URL
            if Wifi.isLan(failing ?? web.url) {
                return load(home, Wifi.page(of: failing ?? web.url))
            }
            fail(error)
        }

        func webView(_ web: WKWebView, didFail nav: WKNavigation!, withError error: Error) {
            fail(error)
        }

        private func fail(_ error: Error) {
            let e = error as NSError
            // A link handed to Safari cancels the load here; that is not a failure.
            if e.domain == NSURLErrorDomain && e.code == NSURLErrorCancelled { return }
            if e.domain == "WebKitErrorDomain" && e.code == 102 { return }
            state.failed = e.localizedDescription
        }

        func webView(_ web: WKWebView, didFinish nav: WKNavigation!) {
            state.failed = nil
            enroll(web)
        }

        // iOS can end the page's process while the app sits in the background.
        func webViewWebContentProcessDidTerminate(_ web: WKWebView) {
            web.reload()
        }
    }
}

// MARK: - the Wi-Fi door

/// This phone's own key for the Mini on the Wi-Fi (homectl/devices.py on the
/// Mini). It is not the Mini's control token: forgetting this phone on the
/// Mini shuts this key out and nothing else. It lives in the Keychain group
/// the app shares with its extensions (Shared/Vault.swift) and never leaves
/// this phone except to the Mini.
enum DeviceKey {
    static func read() -> String? { Vault.deviceKey }
    static func save(_ key: String) { Vault.deviceKey = key }
    static func forget() { Vault.deviceKey = nil }
}

/// The Mini straight over the home Wi-Fi: about 20 ms a press, where the
/// public door through Cloudflare takes 100 to 260 ms (measured 2026-10-02).
enum Wifi {
    enum Knock { case open, forgotten, away }

    /// Where the Mini is on the Wi-Fi. The Mini says so when the app signs
    /// in. Kept in the shared Keychain group for Siri and the buttons, and
    /// read once here, because every link the page follows asks.
    static var address: URL? {
        get {
            if let known { return known }
            known = Vault.lan ?? UserDefaults.standard.url(forKey: "lan")
            return known
        }
        set {
            known = newValue
            if Vault.lan != newValue { Vault.lan = newValue }
        }
    }
    private static var known: URL?

    static func isLan(_ url: URL?) -> Bool {
        guard let url, let lan = address else { return false }
        return url.host == lan.host && url.port == lan.port
    }

    /// The page to keep when changing doors: its path and query, so the
    /// living room stays the living room.
    static func page(of url: URL?) -> String {
        guard let url, url.host == home.host || isLan(url),
              !url.path.hasPrefix("/oauth2") else { return "/" }
        let path = url.path.isEmpty ? "/" : url.path
        return url.query.map { path + "?" + $0 } ?? path
    }

    /// Does the Mini answer on the Wi-Fi, and does it still know this key?
    /// A short wait: away from home this fails, and the public door is next.
    static func knock(_ lan: URL, key: String) async -> Knock {
        var request = URLRequest(url: lan.appending(path: "device/check"), timeoutInterval: 1.2)
        request.setValue(key, forHTTPHeaderField: "X-Jarvis-Device")
        request.cachePolicy = .reloadIgnoringLocalCacheData
        guard let (_, response) = try? await URLSession.shared.data(for: request),
              let code = (response as? HTTPURLResponse)?.statusCode else { return .away }
        switch code {
        case 200: return .open
        case 401: return .forgotten
        default: return .away
        }
    }

    /// The page's own requests carry the key as a cookie, for the Mini's
    /// address only, and never on a request another site starts.
    @MainActor
    static func giveCookie(_ key: String, for lan: URL, to web: WKWebView) async {
        guard let host = lan.host, let cookie = HTTPCookie(properties: [
            .name: "jarvis_device", .value: key, .domain: host, .path: "/",
            .expires: Date().addingTimeInterval(400 * 86400),
            .sameSitePolicy: HTTPCookieStringPolicy.sameSiteStrict,
        ]) else { return }
        await web.configuration.websiteDataStore.httpCookieStore.setCookie(cookie)
    }
}
