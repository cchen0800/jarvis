import AppKit

/// The bar along the top of the browser panel: Jarvis, and where he is.
///
/// Two jobs. It gives the panel an edge to hold, so a page with a white
/// background does not float untethered on a dark stage. And it keeps Jarvis
/// present while he is showing something: without it, the moment a page comes
/// up he vanishes, and the room stops looking like his and starts looking like
/// a browser somebody left open.
final class PanelChrome: NSView {
    static let height: CGFloat = 38

    private let avatar = AvatarLayer()
    private let title = NSTextField(labelWithString: "")
    private let host = NSTextField(labelWithString: "")
    /// What the pilot is doing right now, in a few words, at the right end
    /// of the bar. Empty when nobody is driving.
    private let note = NSTextField(labelWithString: "")

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true

        layer?.addSublayer(avatar)

        // The page title reads first because it is what Chris is looking for.
        // The host is the thing that says whether to trust it, so it is there
        // but quiet.
        title.font = .systemFont(ofSize: 12.5, weight: .medium)
        title.textColor = NSColor.white.withAlphaComponent(0.92)
        title.lineBreakMode = .byTruncatingTail
        host.font = .systemFont(ofSize: 11, weight: .regular)
        host.textColor = NSColor.white.withAlphaComponent(0.45)
        host.lineBreakMode = .byTruncatingTail
        note.font = .systemFont(ofSize: 11.5, weight: .medium)
        note.textColor = NSColor(srgbRed: 0.51, green: 0.89, blue: 0.76, alpha: 0.95)
        note.lineBreakMode = .byTruncatingTail
        note.alignment = .right
        for t in [title, host, note] {
            t.translatesAutoresizingMaskIntoConstraints = false
            addSubview(t)
        }
        NSLayoutConstraint.activate([
            title.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 46),
            title.centerYAnchor.constraint(equalTo: centerYAnchor),
            host.leadingAnchor.constraint(equalTo: title.trailingAnchor, constant: 10),
            host.centerYAnchor.constraint(equalTo: centerYAnchor),
            host.trailingAnchor.constraint(lessThanOrEqualTo: note.leadingAnchor,
                                           constant: -12),
            note.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -14),
            note.centerYAnchor.constraint(equalTo: centerYAnchor),
            note.widthAnchor.constraint(lessThanOrEqualTo: widthAnchor, multiplier: 0.45),
        ])
        title.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        note.setContentCompressionResistancePriority(.required, for: .horizontal)
        note.setContentHuggingPriority(.required, for: .horizontal)
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    override func layout() {
        super.layout()
        // Sublayers do not autoresize, and a layer left at its old frame after
        // a resize is how the avatar ended up off the edge of a wide panel.
        avatar.frame = NSRect(x: 15, y: (bounds.height - 18) / 2, width: 18, height: 18)
        // Without this a hand made layer renders at one point per pixel and
        // an 18 point circle on a retina screen comes out visibly soft.
        let scale = window?.backingScaleFactor ?? 2
        avatar.contentsScale = scale
        avatar.sublayers?.forEach { $0.contentsScale = scale }
        // A hairline under the bar, so the page below it has an edge.
        layer?.sublayers?.first(where: { $0.name == "rule" })?.frame =
            NSRect(x: 0, y: 0, width: bounds.width, height: 1)
    }

    override func viewDidMoveToWindow() {
        super.viewDidMoveToWindow()
        guard layer?.sublayers?.contains(where: { $0.name == "rule" }) != true else { return }
        let rule = CALayer()
        rule.name = "rule"
        rule.backgroundColor = NSColor.white.withAlphaComponent(0.10).cgColor
        layer?.addSublayer(rule)
        needsLayout = true
    }

    func show(title text: String, host site: String) {
        title.stringValue = text.isEmpty ? "…" : text
        host.stringValue = site
    }

    /// What the pilot is doing. Empty clears it. Set from the room, so a
    /// terminal can check `bar_shows.note` in status.json.
    /// The words asked for, before the fade has put them on the label.
    private(set) var noteText = ""

    func show(note text: String) {
        let t = String(text.prefix(60))
        guard t != noteText else { return }
        noteText = t
        // A quick fade between lines, so the words change rather than jump.
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.12
            note.animator().alphaValue = 0
        } completionHandler: { [weak self, note] in
            MainActor.assumeIsolated {
                guard let self, self.noteText == t else { return }
                note.stringValue = t
                NSAnimationContext.runAnimationGroup { ctx in
                    ctx.duration = 0.18
                    note.animator().alphaValue = 1
                }
            }
        }
    }

    /// What the bar is actually displaying, for a terminal that cannot see it.
    var shown: [String: Any] {
        ["title": title.stringValue, "host": host.stringValue,
         "mood": avatar.showing, "note": noteText]
    }

    /// What Jarvis is doing: "", "listening", "speaking", "thinking".
    func mood(_ state: String) { avatar.mood(state) }
}


/// Jarvis, as a small light.
///
/// Deliberately not a face. A face on a 38 point bar is a smudge, and a face
/// that is not animated properly reads as broken rather than as calm. A light
/// that breathes, brightens when he hears his name and pulses while he talks
/// says the same three things and survives being 18 points across.
final class AvatarLayer: CALayer {
    private let core = CAShapeLayer()
    private let ring = CAShapeLayer()

    /// Idle, listening, speaking. Blue at rest so he does not read as an
    /// alert, warm while he is being spoken to, brighter while he answers.
    private static let calm = NSColor(srgbRed: 0.42, green: 0.66, blue: 1.0, alpha: 1)
    private static let heard = NSColor(srgbRed: 0.51, green: 0.89, blue: 0.76, alpha: 1)
    private static let talking = NSColor(srgbRed: 0.72, green: 0.78, blue: 1.0, alpha: 1)

    override init() {
        super.init()
        addSublayer(ring)
        addSublayer(core)
        mood("")
        breathe()
    }

    override init(layer: Any) { super.init(layer: layer) }
    required init?(coder: NSCoder) { fatalError("not used") }

    override func layoutSublayers() {
        super.layoutSublayers()
        let b = bounds
        core.frame = b
        ring.frame = b
        core.path = CGPath(ellipseIn: b.insetBy(dx: b.width * 0.28,
                                                dy: b.height * 0.28), transform: nil)
        ring.path = CGPath(ellipseIn: b.insetBy(dx: 1, dy: 1), transform: nil)
        ring.fillColor = NSColor.clear.cgColor
        ring.lineWidth = 1.2
    }

    /// The mood the light is currently showing, so it can be reported.
    private(set) var showing = ""

    func mood(_ state: String) {
        showing = state
        let c: NSColor
        switch state {
        case "listening", "wake": c = Self.heard
        case "speaking", "live":  c = Self.talking
        default:                  c = Self.calm
        }
        core.fillColor = c.cgColor
        ring.strokeColor = c.withAlphaComponent(0.45).cgColor
        core.shadowColor = c.cgColor
        core.shadowOpacity = 0.9
        core.shadowRadius = 5
        core.shadowOffset = .zero
        // Faster and wider while he is talking, so the bar carries the same
        // information the room already gets from his voice.
        let busy = state == "speaking" || state == "live"
        pulse(period: busy ? 0.9 : 3.6, to: busy ? 1.22 : 1.06)
    }

    private func breathe() { pulse(period: 3.6, to: 1.06) }

    private func pulse(period: Double, to scale: CGFloat) {
        ring.removeAnimation(forKey: "pulse")
        let a = CABasicAnimation(keyPath: "transform.scale")
        a.fromValue = 1.0
        a.toValue = scale
        a.duration = period / 2
        a.autoreverses = true
        a.repeatCount = .infinity
        a.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        ring.add(a, forKey: "pulse")
    }
}
