import AppKit

/// What Burse can draw. Each one points at a rectangle rather than being
/// placed by hand, so "circle the headline" and "circle this photo" are the
/// same call with a different rectangle.
enum Doodle: String, CaseIterable {
    case circle, box, underline, arrow, point
}

/// The drawing layer: Burse's finger.
///
/// A transparent view above everything, including the browser panel, so he can
/// ring a link on a live web page without touching that page. Nothing is
/// injected into anyone else's document; the marks live in the appliance's own
/// coordinate space, which is also why they survive the page scrolling out
/// from under them (they fade rather than lie).
///
/// Every mark draws itself on, holds, and fades. There is no "undo the doodle"
/// call to forget, because a highlight that stays forever stops being one.
final class DoodleLayer: NSView {
    private static let ink = NSColor(srgbRed: 1.0, green: 0.84, blue: 0.04, alpha: 1)

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.masksToBounds = false
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    override func hitTest(_ point: NSPoint) -> NSView? { nil }

    /// Draw one mark around a rectangle in window coordinates.
    func draw(_ kind: Doodle, around target: NSRect, hold: Double, label: String?) {
        let pad = max(8.0, min(target.width, target.height) * 0.12)
        let box = target.insetBy(dx: -pad, dy: -pad)
        let path = Self.path(for: kind, around: box)

        let shape = CAShapeLayer()
        shape.path = path
        shape.fillColor = NSColor.clear.cgColor
        shape.strokeColor = Self.ink.cgColor
        shape.lineWidth = kind == .point ? 6 : 5
        shape.lineCap = .round
        shape.lineJoin = .round
        // Hand-drawn marks are never closed perfectly, and the gap is what
        // stops a circle reading as a UI border.
        shape.shadowColor = NSColor.black.cgColor
        shape.shadowOpacity = 0.55
        shape.shadowRadius = 6
        shape.shadowOffset = .zero
        layer?.addSublayer(shape)
        Reporter.shared.set("marks", (layer?.sublayers?.count ?? 0))

        if kind == .point { shape.fillColor = Self.ink.cgColor }

        // Draw it on, the way a hand would, rather than having it appear.
        let stroke = CABasicAnimation(keyPath: "strokeEnd")
        stroke.fromValue = 0
        stroke.toValue = 1
        stroke.duration = 0.45
        stroke.timingFunction = CAMediaTimingFunction(controlPoints: 0.23, 1, 0.32, 1)
        shape.add(stroke, forKey: "draw")

        var text: CATextLayer?
        if let label, !label.isEmpty {
            let t = CATextLayer()
            t.string = label
            t.fontSize = 22
            t.foregroundColor = Self.ink.cgColor
            t.alignmentMode = .center
            t.contentsScale = window?.backingScaleFactor ?? 2
            t.frame = NSRect(x: box.midX - 200, y: box.minY - 38, width: 400, height: 28)
            t.shadowColor = NSColor.black.cgColor
            t.shadowOpacity = 0.7
            t.shadowRadius = 4
            t.shadowOffset = .zero
            layer?.addSublayer(t)
            text = t
        }

        let life = max(1.0, min(30.0, hold))
        DispatchQueue.main.asyncAfter(deadline: .now() + life) {
            for l in [shape as CALayer?, text as CALayer?].compactMap({ $0 }) {
                let fade = CABasicAnimation(keyPath: "opacity")
                fade.fromValue = 1
                fade.toValue = 0
                fade.duration = 0.35
                fade.fillMode = .forwards
                fade.isRemovedOnCompletion = false
                l.add(fade, forKey: "fade")
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
                shape.removeFromSuperlayer()
                text?.removeFromSuperlayer()
            }
        }
    }

    func clear() {
        for l in layer?.sublayers ?? [] where l !== dot { l.removeFromSuperlayer() }
        Reporter.shared.set("marks", 0)
    }

    // MARK: the remote's pointer

    /// The phone remote's pointer: one dot that follows the finger and fades
    /// when it stops. Native, over everything, so it costs the page nothing
    /// and survives whatever the page does (a player going full screen used
    /// to swallow the drawn one). It glides between positions over the time
    /// a phone takes to send the next one, so a pointer updated ten times a
    /// second still moves rather than jumps.
    private lazy var dot: CAShapeLayer = {
        let d = CAShapeLayer()
        let r: CGFloat = 13
        d.path = CGPath(ellipseIn: CGRect(x: -r, y: -r, width: r * 2, height: r * 2), transform: nil)
        d.fillColor = NSColor(srgbRed: 0.94, green: 0.48, blue: 0.32, alpha: 0.9).cgColor
        d.strokeColor = NSColor(srgbRed: 1.0, green: 0.99, blue: 0.88, alpha: 1).cgColor
        d.lineWidth = 3
        d.shadowColor = NSColor.black.cgColor
        d.shadowOpacity = 0.55
        d.shadowRadius = 3
        d.shadowOffset = .zero
        d.opacity = 0
        layer?.addSublayer(d)
        return d
    }()
    private var dotHide: DispatchWorkItem?
    private var dotShown = false

    func pointer(to p: NSPoint) {
        let d = dot
        // Keep the dot above anything drawn since it was made.
        if layer?.sublayers?.last !== d { d.removeFromSuperlayer(); layer?.addSublayer(d) }
        CATransaction.begin()
        if dotShown {
            CATransaction.setAnimationDuration(0.09)
            CATransaction.setAnimationTimingFunction(CAMediaTimingFunction(name: .linear))
        } else {
            // A pointer that was away does not slide in from where it left.
            CATransaction.setDisableActions(true)
        }
        d.position = p
        d.opacity = 1
        CATransaction.commit()
        dotShown = true
        dotHide?.cancel()
        let hide = DispatchWorkItem { [weak self] in
            guard let self else { return }
            CATransaction.begin()
            CATransaction.setAnimationDuration(0.4)
            self.dot.opacity = 0
            CATransaction.commit()
            self.dotShown = false
        }
        dotHide = hide
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.5, execute: hide)
    }

    private static func path(for kind: Doodle, around b: NSRect) -> CGPath {
        switch kind {
        case .circle:
            // An ellipse with a gap, drawn from the upper right the way a pen
            // would come at it. A closed ring reads as chrome, not as a mark.
            let p = CGMutablePath()
            let c = CGPoint(x: b.midX, y: b.midY)
            let rx = b.width / 2, ry = b.height / 2
            let t = CGAffineTransform(translationX: c.x, y: c.y)
                .scaledBy(x: rx, y: ry)
            p.addArc(center: .zero, radius: 1, startAngle: 0.35,
                     endAngle: 0.35 + .pi * 1.93, clockwise: false, transform: t)
            return p
        case .box:
            return CGPath(roundedRect: b, cornerWidth: 10, cornerHeight: 10,
                          transform: nil)
        case .underline:
            let p = CGMutablePath()
            let y = b.minY + 6
            p.move(to: CGPoint(x: b.minX, y: y))
            // A slight rise, because a dead straight line looks printed.
            p.addQuadCurve(to: CGPoint(x: b.maxX, y: y + 3),
                           control: CGPoint(x: b.midX, y: y - 6))
            return p
        case .arrow:
            // Comes in from the lower left and stops short of the target.
            let tip = CGPoint(x: b.minX - 6, y: b.midY)
            let tail = CGPoint(x: b.minX - 190, y: b.midY - 110)
            let p = CGMutablePath()
            p.move(to: tail)
            p.addQuadCurve(to: tip, control: CGPoint(x: tail.x + 60, y: b.midY + 20))
            p.move(to: CGPoint(x: tip.x - 26, y: tip.y - 14))
            p.addLine(to: tip)
            p.addLine(to: CGPoint(x: tip.x - 10, y: tip.y + 26))
            return p
        case .point:
            let r: CGFloat = 13
            return CGPath(ellipseIn: NSRect(x: b.midX - r, y: b.minY - r * 2.4,
                                            width: r * 2, height: r * 2),
                          transform: nil)
        }
    }
}
