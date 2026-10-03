import SwiftUI
import UIKit
import UniformTypeIdentifiers

/// "Jarvis" in the share sheet: a link from Safari, YouTube or any app
/// opens on a TV. Two buttons, one per TV, and the sheet closes itself once
/// the TV has the link. The room checks the link (tvos.checked_link) and
/// refuses anything that is not a public web page.
final class ShareViewController: UIViewController {
    private lazy var model = ShareModel(close: { [weak self] in
        self?.extensionContext?.completeRequest(returningItems: nil)
    })

    override func viewDidLoad() {
        super.viewDidLoad()
        let host = UIHostingController(rootView: ShareSheet(model: model))
        host.view.backgroundColor = .clear
        addChild(host)
        view.addSubview(host.view)
        host.view.frame = view.bounds
        host.view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        host.didMove(toParent: self)
        let items = (extensionContext?.inputItems as? [NSExtensionItem]) ?? []
        Task { await model.find(in: items) }
    }
}

@MainActor
@Observable
final class ShareModel {
    enum Step: Equatable { case looking, ready, sending(TVRoom), done(String), failed(String) }

    var link: URL?
    var step: Step = .looking
    /// The TV the remote was last on, lit as the likely pick.
    let usual = Vault.room
    let close: () -> Void

    init(close: @escaping () -> Void) { self.close = close }

    /// The first web link in what was shared: a link itself, or one inside text.
    func find(in items: [NSExtensionItem]) async {
        for provider in items.flatMap({ $0.attachments ?? [] }) {
            if provider.hasItemConformingToTypeIdentifier(UTType.url.identifier),
               let item = try? await provider.loadItem(forTypeIdentifier: UTType.url.identifier),
               let url = (item as? URL) ?? (item as? Data).flatMap({ URL(dataRepresentation: $0, relativeTo: nil) }),
               ["http", "https"].contains(url.scheme?.lowercased() ?? "") {
                return found(url)
            }
            if provider.hasItemConformingToTypeIdentifier(UTType.plainText.identifier),
               let text = try? await provider.loadItem(forTypeIdentifier: UTType.plainText.identifier) as? String,
               let url = Self.firstLink(in: text) {
                return found(url)
            }
        }
        step = .failed("There is no web link in what you shared.")
    }

    private func found(_ url: URL) {
        link = url
        step = .ready
    }

    static func firstLink(in text: String) -> URL? {
        let finder = try? NSDataDetector(types: NSTextCheckingResult.CheckingType.link.rawValue)
        let range = NSRange(text.startIndex..., in: text)
        return finder?.matches(in: text, range: range).compactMap(\.url)
            .first { ["http", "https"].contains($0.scheme?.lowercased() ?? "") }
    }

    func send(to room: TVRoom) async {
        guard let link else { return }
        step = .sending(room)
        do {
            let said = try await Jarvis.send([["type": "open", "url": link.absoluteString]], to: room)
            Vault.room = room
            step = .done(said == "Done" ? "On the " + room.name : said)
            try? await Task.sleep(for: .milliseconds(900))
            close()
        } catch {
            step = .failed(error.localizedDescription)
        }
    }
}

struct ShareSheet: View {
    let model: ShareModel

    var body: some View {
        VStack(spacing: 0) {
            Spacer(minLength: 0)
            VStack(alignment: .leading, spacing: 14) {
                HStack {
                    Text("Open on the TV").font(.headline)
                    Spacer()
                    Button("Cancel", action: model.close)
                        .font(.subheadline.weight(.semibold))
                }
                if let link = model.link {
                    Text(link.host().map { $0.replacingOccurrences(of: "www.", with: "") } ?? link.absoluteString)
                        .font(.subheadline)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                }
                switch model.step {
                case .looking:
                    ProgressView().frame(maxWidth: .infinity, minHeight: 112)
                case .done(let said):
                    Label(said, systemImage: "checkmark.circle.fill")
                        .font(.body.weight(.semibold))
                        .frame(maxWidth: .infinity, minHeight: 112)
                case .failed(let why):
                    Text(why)
                        .font(.body)
                        .frame(maxWidth: .infinity, minHeight: 112)
                        .multilineTextAlignment(.center)
                case .ready, .sending:
                    ForEach([TVRoom.bedroom, .living], id: \.self) { room in
                        Button {
                            Task { await model.send(to: room) }
                        } label: {
                            HStack {
                                Image(systemName: "tv")
                                Text(room == .bedroom ? "Bedroom TV" : "Living room TV")
                                Spacer()
                                if model.step == .sending(room) { ProgressView() }
                            }
                            .font(.body.weight(.semibold))
                            .frame(maxWidth: .infinity, minHeight: 48)
                            .padding(.horizontal, 16)
                            .background(.white.opacity(room == model.usual ? 0.95 : 0.12), in: .rect(cornerRadius: 16))
                            .foregroundStyle(room == model.usual ? Color.black : Color.white)
                        }
                        .disabled(model.step != .ready)
                    }
                }
            }
            .padding(20)
            .background(.ultraThinMaterial, in: .rect(cornerRadius: 28))
            .padding(12)
        }
        .preferredColorScheme(.dark)
    }
}
