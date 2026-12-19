import Foundation

/// Which on-device voice speaks the replies. Pure: the caller lists the
/// installed voices (AVSpeechSynthesisVoice) and passes them in.
///
/// The name comes from, in order: the `MODULO_PILOTO_VOZ` environment
/// variable, the `voz` UserDefaults key, else «Mónica». Names match without
/// case or accents ("monica" finds "Mónica"). Other good choices: «Paulina»
/// (es-MX) and «Flo». A name that is not installed falls back to any es-MX
/// voice, then any Spanish voice, then the system default (nil).
public enum VoiceChoice {
    public static let environmentKey = "MODULO_PILOTO_VOZ"
    public static let defaultsKey = "voz"
    public static let defaultName = "Mónica"
    /// Documented options (Settings and README).
    public static let suggested = ["Mónica", "Paulina", "Flo"]

    public struct Voice: Equatable, Sendable {
        public var id: String
        public var name: String
        /// BCP 47, e.g. "es-MX".
        public var language: String
        /// Higher is better (AVSpeechSynthesisVoiceQuality raw value: 1 default, 2 enhanced, 3 premium).
        public var quality: Int
        public init(id: String, name: String, language: String, quality: Int = 1) {
            self.id = id
            self.name = name
            self.language = language
            self.quality = quality
        }
    }

    /// The requested name: environment first, then the saved preference, then «Mónica».
    public static func requestedName(environment: [String: String], saved: String?) -> String {
        for v in [environment[environmentKey], saved] {
            if let t = v?.trimmingCharacters(in: .whitespacesAndNewlines), !t.isEmpty { return t }
        }
        return defaultName
    }

    /// Lowercased, accents and surrounding space removed: "  Mónica " -> "monica".
    public static func fold(_ s: String) -> String {
        s.trimmingCharacters(in: .whitespacesAndNewlines)
            .folding(options: [.caseInsensitive, .diacriticInsensitive, .widthInsensitive], locale: Locale(identifier: "en_US_POSIX"))
    }

    /// The voice's own name without a "(Enhanced)" style suffix.
    static func baseName(_ name: String) -> String {
        if let i = name.firstIndex(of: "(") { return String(name[..<i]) }
        return name
    }

    /// True when `voice` is the one called `requested` (its name or its identifier).
    public static func matches(_ voice: Voice, _ requested: String) -> Bool {
        let r = fold(requested)
        guard !r.isEmpty else { return false }
        return fold(baseName(voice.name)) == r || fold(voice.name) == r || voice.id == requested
    }

    /// es-MX first, then other Spanish, then the rest; better quality first within each.
    static func rank(_ v: Voice) -> (Int, Int) {
        let lang = v.language.replacingOccurrences(of: "_", with: "-").lowercased()
        let place = lang == "es-mx" ? 0 : lang.hasPrefix("es") ? 1 : 2
        return (place, -v.quality)
    }

    static func best(_ voices: [Voice]) -> Voice? {
        voices.min { rank($0) < rank($1) }
    }

    /// The voice to use; nil means the system default voice.
    public static func pick(_ requested: String, among voices: [Voice]) -> Voice? {
        if let v = best(voices.filter { matches($0, requested) }) { return v }
        let spanish = voices.filter { rank($0).0 < 2 }
        return best(spanish)
    }
}
