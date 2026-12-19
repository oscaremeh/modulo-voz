import Testing
@testable import PilotoCore

/// The spoken voice: MODULO_PILOTO_VOZ, then the `voz` default, then «Mónica»;
/// names match without case or accents; Spanish fallbacks.
@Suite struct VoiceChoiceTests {
    let installed = [
        VoiceChoice.Voice(id: "com.apple.voice.compact.en-US.Samantha", name: "Samantha", language: "en-US"),
        VoiceChoice.Voice(id: "com.apple.voice.compact.es-ES.Monica", name: "Mónica", language: "es-ES"),
        VoiceChoice.Voice(id: "com.apple.voice.enhanced.es-ES.Monica", name: "Mónica (mejorada)", language: "es-ES", quality: 2),
        VoiceChoice.Voice(id: "com.apple.voice.compact.es-MX.Paulina", name: "Paulina", language: "es-MX"),
        VoiceChoice.Voice(id: "com.apple.eloquence.en-US.Flo", name: "Flo", language: "en-US"),
        VoiceChoice.Voice(id: "com.apple.eloquence.es-MX.Flo", name: "Flo", language: "es-MX"),
    ]

    @Test func theNameComesFromTheEnvironmentThenTheSavedOneThenMonica() {
        #expect(VoiceChoice.requestedName(environment: ["MODULO_PILOTO_VOZ": "Paulina"], saved: "Flo") == "Paulina")
        #expect(VoiceChoice.requestedName(environment: ["MODULO_PILOTO_VOZ": "  "], saved: "Flo") == "Flo")
        #expect(VoiceChoice.requestedName(environment: [:], saved: nil) == "Mónica")
        #expect(VoiceChoice.requestedName(environment: [:], saved: "") == "Mónica")
    }

    @Test func namesMatchWithoutCaseOrAccents() {
        #expect(VoiceChoice.fold(" Mónica ") == "monica")
        #expect(VoiceChoice.pick("monica", among: installed)?.id == "com.apple.voice.enhanced.es-ES.Monica")
        #expect(VoiceChoice.pick("MÓNICA", among: installed)?.name.hasPrefix("Mónica") == true)
        #expect(VoiceChoice.pick("paulina", among: installed)?.id == "com.apple.voice.compact.es-MX.Paulina")
        #expect(VoiceChoice.pick("flo", among: installed)?.language == "es-MX")  // the Spanish Flo, not the English one
        #expect(VoiceChoice.pick("com.apple.voice.compact.en-US.Samantha", among: installed)?.name == "Samantha")
    }

    @Test func aMissingVoiceFallsBackToSpanishThenTheSystemDefault() {
        #expect(VoiceChoice.pick("Jorge", among: installed)?.language == "es-MX")
        let spainOnly = installed.filter { $0.language != "es-MX" }
        #expect(VoiceChoice.pick("Jorge", among: spainOnly)?.language == "es-ES")
        let english = installed.filter { $0.language.hasPrefix("en") }
        #expect(VoiceChoice.pick("Mónica", among: english) == nil)  // system default
        #expect(VoiceChoice.pick("Mónica", among: []) == nil)
    }
}
