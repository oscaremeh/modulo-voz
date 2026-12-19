import AppKit
import PilotoCore
import SwiftUI

/// Shows a shortcut and records a new one: press Change, then the keys.
/// Esc cancels. With `allowsModifierOnly`, a right-hand modifier key
/// (Option, Command or Control) pressed and released alone is recorded too. A shortcut macOS already uses is refused with the reason;
/// a soft conflict (input source switching) is kept with a warning.
struct ShortcutRecorder: View {
    var current: Shortcut?
    /// The other Piloto shortcuts: a new one must differ from each.
    var others: [Shortcut?]
    var clearable: Bool
    /// Also record a right-hand modifier key held alone (push to talk only).
    var allowsModifierOnly: Bool = false
    var onSet: (Shortcut?) -> Void

    @ViewState private var recording = false
    @ViewState private var monitor: Any?
    @ViewState private var flagsMonitor: Any?
    /// The right-hand modifier key pressed alone so far, while recording.
    @ViewState private var soloKey: UInt16?
    @ViewState private var problem: ShortcutRules.Conflict?

    var body: some View {
        VStack(alignment: .trailing, spacing: 4) {
            HStack(spacing: 6) {
                Keycap(text: recording ? "Presiona las teclas" : current?.display ?? "Ninguno")
                Button(recording ? "Cancelar" : "Cambiar") { recording ? stop() : start() }
                if clearable, current != nil, !recording {
                    Button("Quitar") {
                        problem = nil
                        onSet(nil)
                    }
                }
            }
            if let p = problem ?? current.flatMap({ ShortcutRules.conflict($0, others: others.compactMap { $0 }) }) {
                Text(p.message).font(T.caption).foregroundStyle(p.blocking ? P.cutaway : P.hold)
                    .multilineTextAlignment(.trailing).frame(maxWidth: 280, alignment: .trailing)
            }
        }
        .onDisappear { stop() }
    }

    func start() {
        problem = nil
        recording = true
        soloKey = nil
        if allowsModifierOnly {
            flagsMonitor = NSEvent.addLocalMonitorForEvents(matching: .flagsChanged) { e in
                let code = e.keyCode
                let flags = UInt64(e.modifierFlags.rawValue)
                if let k = Shortcut.soloModifierKeys[code], flags & k.deviceFlag != 0 {
                    // Pressed: alone only when no other modifier is down.
                    soloKey = Shortcut.modifiers(fromFlags: flags).count == 1 ? code : nil
                } else if let solo = soloKey, code == solo {
                    record(Shortcut(keyCode: solo, modifiers: []))  // released with nothing else pressed
                } else {
                    soloKey = nil  // another modifier joined in: a combo, not a solo key
                }
                return e
            }
        }
        monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { e in
            soloKey = nil
            let s = Shortcut(keyCode: e.keyCode, modifiers: Shortcut.modifiers(fromFlags: UInt64(e.modifierFlags.rawValue)))
            if s.keyCode == Shortcut.escapeKeyCode && s.modifiers.isEmpty {
                stop()
                return nil
            }
            record(s)
            return nil  // the recorded keys go nowhere else
        }
    }

    func record(_ s: Shortcut) {
        let c = ShortcutRules.conflict(s, others: others.compactMap { $0 })
        problem = c
        if !(c?.blocking ?? false) { onSet(s) }
        stop()
    }

    func stop() {
        recording = false
        if let m = monitor { NSEvent.removeMonitor(m) }
        if let m = flagsMonitor { NSEvent.removeMonitor(m) }
        monitor = nil
        flagsMonitor = nil
        soloKey = nil
    }
}
