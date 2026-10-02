import SwiftUI
import UIKit
import WebKit

/// The address the app opens: the same door the phone's browser uses, behind
/// the same Google sign-in. The app asks for nothing wider.
private let home = URL(string: "https://jarvis.leveragedxlabs.com/")!

/// Sites that may open inside the app: the remote itself and Google's
/// sign-in. Any other link opens in Safari.
private func isOurs(_ url: URL) -> Bool {
    guard let host = url.host?.lowercased() else { return true }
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
        web.allowsBackForwardNavigationGestures = false
        #if DEBUG
        web.isInspectable = true
        #endif
        web.load(URLRequest(url: home))
        context.coordinator.reloads = reloads
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {
        guard context.coordinator.reloads != reloads else { return }
        context.coordinator.reloads = reloads
        if web.url == nil { web.load(URLRequest(url: home)) } else { web.reload() }
    }

    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
        let state: RemoteState
        var reloads = 0
        private let tap = UIImpactFeedbackGenerator(style: .light)
        private let thud = UIImpactFeedbackGenerator(style: .medium)

        init(state: RemoteState) { self.state = state }

        // MARK: haptics

        func userContentController(_ controller: WKUserContentController,
                                   didReceive message: WKScriptMessage) {
            guard let body = message.body as? [String: Any] else { return }
            switch body["haptic"] as? String {
            case "strong": thud.impactOccurred()
            case "tap": tap.impactOccurred()
            default: break
            }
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
        }

        // iOS can end the page's process while the app sits in the background.
        func webViewWebContentProcessDidTerminate(_ web: WKWebView) {
            web.reload()
        }
    }
}
