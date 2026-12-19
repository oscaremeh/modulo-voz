import Foundation

/// A global keyboard shortcut: one key plus modifiers, or one right-hand
/// modifier key held alone (`isModifierOnly`, e.g. the right Option key for
/// push to talk). Pure, so the rules (defaults, display, conflicts) are
/// tested without registering anything.
public struct Shortcut: Codable, Equatable, Hashable, Sendable {
    public enum Modifier: String, Codable, CaseIterable, Comparable, Sendable {
        case control, option, shift, cmd
        public var symbol: String {
            switch self {
            case .control: return "⌃"
            case .option: return "⌥"
            case .shift: return "⇧"
            case .cmd: return "⌘"
            }
        }
        /// Carbon `RegisterEventHotKey` modifier bits (cmdKey, shiftKey, optionKey, controlKey).
        public var carbon: UInt32 {
            switch self {
            case .cmd: return 0x0100
            case .shift: return 0x0200
            case .option: return 0x0800
            case .control: return 0x1000
            }
        }
        public static func < (a: Modifier, b: Modifier) -> Bool {
            allCases.firstIndex(of: a)! < allCases.firstIndex(of: b)!
        }
    }

    public var keyCode: UInt16
    public var modifiers: Set<Modifier>

    public init(keyCode: UInt16, modifiers: Set<Modifier>) {
        self.keyCode = keyCode
        self.modifiers = modifiers
    }

    /// "ctrl+space" -> Shortcut; nil when a key is unknown or there is no
    /// non-modifier key. A right-hand modifier alone ("rightoption") is a
    /// modifier-only shortcut.
    public init?(_ combo: String) {
        guard let keys = Keys.parseCombo(combo) else { return nil }
        if keys.count == 1, let c = Keys.codes[keys[0]], Self.soloModifierKeys[c] != nil {
            self.init(keyCode: c, modifiers: [])
            return
        }
        var mods = Set<Modifier>()
        var key: UInt16?
        for k in keys {
            switch k {
            case "control", "rightcontrol": mods.insert(.control)
            case "option", "rightoption": mods.insert(.option)
            case "shift", "rightshift": mods.insert(.shift)
            case "cmd", "rightcmd": mods.insert(.cmd)
            default:
                guard key == nil, let c = Keys.codes[k], !Keys.isModifier(k) else { return nil }
                key = c
            }
        }
        guard let key else { return nil }
        self.init(keyCode: key, modifiers: mods)
    }

    /// Push to talk: hold the right Option key alone.
    public static let defaultTalk = Shortcut(keyCode: 61, modifiers: [])
    /// The talk shortcut before the right Option key: hold ⌃Space.
    public static let controlSpace = Shortcut(keyCode: 49, modifiers: [.control])

    /// Right-hand modifier keys that work held alone: key code -> (symbol,
    /// Spanish name, device-dependent flag bit from IOLLEvent.h:
    /// NX_DEVICERALTKEYMASK, NX_DEVICERCMDKEYMASK, NX_DEVICERCTLKEYMASK).
    /// Left-hand ones are left out: they are pressed all the time for ⌘C and the like.
    public static let soloModifierKeys: [UInt16: (symbol: String, name: String, deviceFlag: UInt64)] = [
        61: ("⌥", "Option", 0x0000_0040),
        54: ("⌘", "Command", 0x0000_0010),
        62: ("⌃", "Control", 0x0000_2000),
    ]

    /// True for a right-hand modifier key held alone (no other key).
    public var isModifierOnly: Bool { modifiers.isEmpty && Self.soloModifierKeys[keyCode] != nil }
    /// Open the command box from any app: ⇧⌘Space. Not ⌃⇧Space (the talk
    /// shortcut where macOS holds ⌃Space for input sources), not ⌃⌥ (the
    /// VoiceOver keys), and none of macOS's own Space shortcuts.
    public static let defaultOpen = Shortcut(keyCode: 49, modifiers: [.shift, .cmd])

    public var carbonModifiers: UInt32 { modifiers.reduce(0) { $0 | $1.carbon } }

    /// From NSEvent.ModifierFlags raw bits (same values as CGEventFlags).
    public static func modifiers(fromFlags raw: UInt64) -> Set<Modifier> {
        var m = Set<Modifier>()
        if raw & 0x0004_0000 != 0 { m.insert(.control) }
        if raw & 0x0008_0000 != 0 { m.insert(.option) }
        if raw & 0x0002_0000 != 0 { m.insert(.shift) }
        if raw & 0x0010_0000 != 0 { m.insert(.cmd) }
        return m
    }

    /// "⌃Space", "⌥⌘K", "⌥ derecha".
    public var display: String {
        if isModifierOnly, let k = Self.soloModifierKeys[keyCode] { return "\(k.symbol) derecha" }
        return modifiers.sorted().map(\.symbol).joined() + Self.keyName(keyCode)
    }

    /// For VoiceOver: "Control y Space", "Option, Command y K", "Option derecha".
    public var words: String {
        if isModifierOnly, let k = Self.soloModifierKeys[keyCode] { return "\(k.name) derecha" }
        let mods = modifiers.sorted().map { m -> String in
            switch m {
            case .control: return "Control"
            case .option: return "Option"
            case .shift: return "Shift"
            case .cmd: return "Command"
            }
        }
        let parts = mods + [Self.keyName(keyCode)]
        if parts.count == 1 { return parts[0] }
        return parts.dropLast().joined(separator: ", ") + " y " + parts.last!
    }

    static let named: [UInt16: String] = [
        49: "Space", 36: "Return", 48: "Tab", 51: "Delete", 53: "Esc", 117: "Fwd Delete",
        115: "Home", 119: "End", 116: "Page Up", 121: "Page Down",
        123: "←", 124: "→", 125: "↓", 126: "↑",
        122: "F1", 120: "F2", 99: "F3", 118: "F4", 96: "F5", 97: "F6", 98: "F7", 100: "F8",
        101: "F9", 109: "F10", 103: "F11", 111: "F12", 105: "F13", 107: "F14", 113: "F15",
        106: "F16", 64: "F17", 79: "F18", 80: "F19", 90: "F20",
    ]

    public static func keyName(_ code: UInt16) -> String {
        if let n = named[code] { return n }
        if let k = Keys.codes.first(where: { $0.value == code && $0.key.count == 1 && $0.key != "+" })?.key {
            return k.uppercased()
        }
        return "Tecla \(code)"
    }

    public static let escapeKeyCode: UInt16 = Keys.escapeKeyCode
    static let functionKeys: Set<UInt16> = [122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90]
    public var isFunctionKey: Bool { Self.functionKeys.contains(keyCode) }
}

/// What macOS itself holds on this Mac. With more than one keyboard input
/// source, macOS switches the source on ⌃Space (and ⌃⌥Space), which is also
/// the old talk shortcut: holding it then changes the keyboard layout
/// instead of talking. Pure: the caller reads the two preference values.
public enum SystemShortcuts {
    /// The talk shortcut on a Mac where macOS holds ⌃Space: hold ⌃⇧Space.
    public static let fallbackTalk = Shortcut(keyCode: 49, modifiers: [.control, .shift])

    /// The enabled input-source shortcuts, from `AppleSymbolicHotKeys` in
    /// `com.apple.symbolichotkeys` (60 = previous source, 61 = next source).
    /// A Mac that never changed them has no entry: the macOS defaults apply.
    public static func inputSourceShortcuts(symbolicHotKeys: [String: Any]?) -> [Shortcut] {
        let defaults: [(id: String, shortcut: Shortcut)] = [
            ("60", Shortcut(keyCode: 49, modifiers: [.control])),
            ("61", Shortcut(keyCode: 49, modifiers: [.control, .option])),
        ]
        var out: [Shortcut] = []
        for d in defaults {
            guard let entry = symbolicHotKeys?[d.id] as? [String: Any] else {
                out.append(d.shortcut)
                continue
            }
            guard (entry["enabled"] as? NSNumber)?.boolValue ?? false else { continue }
            let parameters = ((entry["value"] as? [String: Any])?["parameters"] as? [NSNumber]) ?? []
            guard parameters.count >= 3, let key = UInt16(exactly: parameters[1].intValue) else {
                out.append(d.shortcut)
                continue
            }
            out.append(Shortcut(keyCode: key, modifiers: Shortcut.modifiers(fromFlags: parameters[2].uint64Value)))
        }
        return out
    }

    /// Keyboard layouts and input methods among `AppleEnabledInputSources`
    /// (`com.apple.HIToolbox`); the emoji palette and press-and-hold do not count.
    public static func keyboardSources(_ enabled: [[String: Any]]?) -> Int {
        (enabled ?? []).filter { ($0["InputSourceKind"] as? String) != "Non Keyboard Input Method" }.count
    }

    /// True when macOS acts on `s` itself: it switches the input source.
    public static func holds(_ s: Shortcut, symbolicHotKeys: [String: Any]?, keyboardSources: Int) -> Bool {
        keyboardSources > 1 && inputSourceShortcuts(symbolicHotKeys: symbolicHotKeys).contains(s)
    }

    /// The talk shortcut for a user who never picked one: the right Option
    /// key, which macOS never holds; ⌃⇧Space if it ever did.
    public static func defaultTalk(symbolicHotKeys: [String: Any]?, keyboardSources: Int) -> Shortcut {
        holds(Shortcut.defaultTalk, symbolicHotKeys: symbolicHotKeys, keyboardSources: keyboardSources)
            ? fallbackTalk : Shortcut.defaultTalk
    }

    /// Shown in the popover on the launch where a saved ⌃Space was changed.
    public static func movedNote(from old: Shortcut = Shortcut.controlSpace, to new: Shortcut = fallbackTalk) -> String {
        "Ahora hablas con \(new.display). macOS usa \(old.display) para cambiar la fuente de teclado en esta Mac. Puedes cambiarlo en Ajustes > Atajos."
    }

    /// Shown in Settings > Shortcuts and the popover when the chosen shortcut is one macOS holds.
    public static func note(_ s: Shortcut) -> String {
        "\(s.display) también cambia la fuente de teclado en esta Mac. Elige otro atajo, por ejemplo \(Shortcut.defaultTalk.display)."
    }
}

/// "Is a key saved" answers, remembered for a few seconds. The popover asks
/// for every provider on each redraw while its model card shows, and each
/// answer is a Keychain query. `clear()` after a key is saved or removed.
public final class KeyPresence {
    private var seen: [String: (saved: Bool, at: Date)] = [:]
    private let lookup: (String) -> Bool
    private let now: () -> Date
    public let ttl: TimeInterval

    public init(ttl: TimeInterval = 5, now: @escaping () -> Date = Date.init, lookup: @escaping (String) -> Bool) {
        self.ttl = ttl
        self.now = now
        self.lookup = lookup
    }

    public func has(_ account: String) -> Bool {
        let t = now()
        // Compare with `<` only: on the macOS 27.3 SDK `Date >=` is back-deployed and
        // weakly imported, and macOS 27.2 does not export it.
        if let hit = seen[account], t.timeIntervalSince(hit.at) < ttl, !(t < hit.at) { return hit.saved }
        let saved = lookup(account)
        seen[account] = (saved, t)
        return saved
    }

    public func clear() { seen.removeAll() }
}

/// Which talk and stop shortcuts are safe to use. A `blocking` conflict is
/// refused in Settings; a warning is shown but the shortcut is kept.
public enum ShortcutRules {
    public struct Conflict: Equatable, Sendable {
        public var message: String
        public var blocking: Bool
    }

    struct Known {
        var combo: String
        var name: String
        var blocking = true
    }

    /// Common macOS system and app shortcuts (US layout key codes).
    static let known: [Known] = [
        Known(combo: "cmd+space", name: "Spotlight"),
        Known(combo: "option+cmd+space", name: "buscar en Finder"),
        Known(combo: "control+cmd+space", name: "Emojis y símbolos"),
        Known(combo: "cmd+tab", name: "cambiar de app"),
        Known(combo: "shift+cmd+tab", name: "cambiar de app"),
        Known(combo: "cmd+`", name: "cambiar de ventana"),
        Known(combo: "cmd+q", name: "Salir"),
        Known(combo: "shift+cmd+q", name: "Cerrar sesión"),
        Known(combo: "control+cmd+q", name: "Bloquear pantalla"),
        Known(combo: "option+cmd+escape", name: "Forzar salida"),
        Known(combo: "cmd+w", name: "Cerrar ventana"),
        Known(combo: "cmd+h", name: "Ocultar"),
        Known(combo: "option+cmd+h", name: "Ocultar otros"),
        Known(combo: "cmd+m", name: "Minimizar"),
        Known(combo: "cmd+,", name: "Ajustes en cada app"),
        Known(combo: "control+cmd+f", name: "Pantalla completa"),
        Known(combo: "cmd+c", name: "Copiar"),
        Known(combo: "cmd+v", name: "Pegar"),
        Known(combo: "cmd+x", name: "Cortar"),
        Known(combo: "cmd+z", name: "Deshacer"),
        Known(combo: "shift+cmd+z", name: "Rehacer"),
        Known(combo: "cmd+a", name: "Seleccionar todo"),
        Known(combo: "cmd+s", name: "Guardar"),
        Known(combo: "cmd+p", name: "Imprimir"),
        Known(combo: "cmd+n", name: "Nuevo"),
        Known(combo: "cmd+o", name: "Abrir"),
        Known(combo: "cmd+f", name: "Buscar"),
        Known(combo: "cmd+t", name: "Nueva pestaña"),
        Known(combo: "shift+cmd+3", name: "Capturas de pantalla"),
        Known(combo: "shift+cmd+4", name: "Capturas de pantalla"),
        Known(combo: "shift+cmd+5", name: "Capturas de pantalla"),
        Known(combo: "shift+cmd+/", name: "Ayuda"),
        Known(combo: "control+up", name: "Mission Control"),
        Known(combo: "control+down", name: "App Exposé"),
        Known(combo: "control+left", name: "cambiar de Espacio"),
        Known(combo: "control+right", name: "cambiar de Espacio"),
        Known(combo: "control+space", name: "elegir la fuente de teclado anterior (solo con más de una fuente de teclado)", blocking: false),
        Known(combo: "control+option+space", name: "elegir la siguiente fuente de teclado (solo con más de una fuente de teclado)", blocking: false),
    ]

    static let table: [Shortcut: Known] = {
        var t: [Shortcut: Known] = [:]
        for k in known { if let s = Shortcut(k.combo) { t[s] = k } }
        return t
    }()

    /// Nil when `s` is fine. `other` is the other Piloto shortcut (talk vs stop).
    public static func conflict(_ s: Shortcut, other: Shortcut? = nil) -> Conflict? {
        if s.keyCode == Shortcut.escapeKeyCode {
            return Conflict(message: "Esc se reserva para detener: Esc dos veces siempre detiene todo.", blocking: true)
        }
        if let other, other == s {
            return Conflict(message: "Hablar y detener necesitan atajos distintos.", blocking: true)
        }
        if s.isModifierOnly { return nil }
        if s.modifiers.isEmpty, Shortcut.soloModifierKeys[s.keyCode] == nil,
           [UInt16(55), 56, 58, 59, 60, 63].contains(s.keyCode) {
            return Conflict(message: "Sola, solo sirve una tecla del lado derecho: Option, Command o Control.", blocking: true)
        }
        let strong = s.modifiers.subtracting([.shift])
        if strong.isEmpty && !s.isFunctionKey {
            return Conflict(message: "Agrega ⌃, ⌥ o ⌘ para que escribir normal nunca lo active.", blocking: true)
        }
        if let k = table[s] {
            return Conflict(message: "macOS ya usa \(s.display) para \(k.name).", blocking: k.blocking)
        }
        return nil
    }

    /// True when Settings may save `s`.
    public static func allowed(_ s: Shortcut, other: Shortcut? = nil) -> Bool {
        !(conflict(s, other: other)?.blocking ?? false)
    }

    /// The same rules against every other Piloto shortcut (talk, stop, open).
    public static func conflict(_ s: Shortcut, others: [Shortcut]) -> Conflict? {
        if s.keyCode != Shortcut.escapeKeyCode, others.contains(s) {
            return Conflict(message: "\(s.display) ya es un atajo de Módulo Piloto. Cada uno necesita sus propias teclas.", blocking: true)
        }
        return conflict(s, other: nil)
    }

    public static func allowed(_ s: Shortcut, others: [Shortcut]) -> Bool {
        !(conflict(s, others: others)?.blocking ?? false)
    }
}

/// Push to talk on a modifier key held alone (the right Option key by
/// default). Carbon hot keys cannot register a bare modifier, so the app
/// feeds this the `flagsChanged` and `keyDown` events it sees. Pure: tests
/// feed it synthetic events.
///
/// - Pressing the key (its device flag turns on) is `.down`; releasing it is `.up`.
/// - Any other key pressed while it is held means it is being used as a
///   modifier (⌥2 for "@" on a Spanish keyboard): that ends the hold at once
///   (`.up`) and the release that follows says nothing.
/// - Events Módulo Piloto posts itself are ignored by the caller.
public struct ModifierHold: Equatable, Sendable {
    public enum Edge: Equatable, Sendable { case down, up }

    public let keyCode: UInt16
    let deviceFlag: UInt64
    /// The other device-independent modifier bits (shift, control, option, command, not ours).
    let otherModifiers: UInt64
    public private(set) var held = false
    /// Held, but used as a modifier: wait for the release, say nothing.
    private var spent = false

    /// Nil when `s` is not a modifier-only shortcut.
    public init?(_ s: Shortcut) {
        guard s.isModifierOnly, let k = Shortcut.soloModifierKeys[s.keyCode] else { return nil }
        keyCode = s.keyCode
        deviceFlag = k.deviceFlag
        let own: UInt64 = s.keyCode == 61 ? 0x0008_0000 : s.keyCode == 54 ? 0x0010_0000 : 0x0004_0000
        otherModifiers = (0x0002_0000 | 0x0004_0000 | 0x0008_0000 | 0x0010_0000) & ~own
    }

    /// A `flagsChanged` event: the key that changed and the raw event flags
    /// (CGEventFlags / NSEvent.ModifierFlags raw value, device bits included).
    public mutating func flagsChanged(keyCode code: UInt16, flags: UInt64) -> Edge? {
        let down = flags & deviceFlag != 0
        if code == keyCode {
            if down, !held, !spent {
                held = true
                return .down
            }
            if !down {
                spent = false
                if held {
                    held = false
                    return .up
                }
            }
            return nil
        }
        // Another modifier changed while ours is down: it is part of a combo.
        if held, flags & otherModifiers != 0 {
            held = false
            spent = down
            return .up
        }
        if !down {  // a missed release
            spent = false
            if held { held = false; return .up }
        }
        return nil
    }

    /// A `keyDown` from the user (not one Módulo Piloto posted).
    public mutating func keyDown(keyCode code: UInt16) -> Edge? {
        guard held, code != keyCode else { return nil }
        held = false
        spent = true
        return .up
    }
}
