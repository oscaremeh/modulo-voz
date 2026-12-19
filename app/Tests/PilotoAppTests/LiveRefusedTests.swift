import PilotoCore
import Testing
@testable import PilotoApp

/// Live is refused while the voice stays on this Mac, and the refusal
/// names the setting that keeps it there. It used to name the "Voice stays on
/// this Mac" switch every time, also when that switch was off.
@MainActor
@Suite struct LiveRefusedTests {
    /// Live asked for and refused: nothing opened, no consent asked.
    func refused(model: String = "", voiceLocal: Bool = false, brain: Bool? = nil) -> (short: String, full: String) {
        let state = onboardingState()
        state.speechModel = model
        state.voiceLocal = voiceLocal
        state.brainReportsVoiceLocal = brain
        state.setLive(true)
        #expect(!state.live && !state.wantsLive && !state.needsDisclosure)
        #expect(state.overlay.model.state == .error && state.answerIsProblem)
        return (state.overlay.model.labelText, state.answer ?? "")
    }

    @Test func aSpeechModelIsNamedInsteadOfTheSwitch() {
        for brain in [nil, false, true] as [Bool?] {
            let said = refused(model: "whisper:small", brain: brain)
            #expect(said.short == "Whisper Small: Live apagado")
            #expect(said.full.contains("Ajustes > Voz > Reconocimiento de voz") && said.full.contains("Nube"))
            #expect(!said.full.contains("La voz se queda en esta Mac"))  // that switch is off already
            // A brain someone else started ignores the picked model: no promise about where the voice goes.
            #expect(!said.full.contains("en esta Mac"))
        }
    }

    @Test func theSwitchIsNamedWhenItIsOn() {
        let said = refused(voiceLocal: true, brain: true)
        #expect(said.short == "Tu voz se queda aquí: Live apagado")
        #expect(said.full.contains("apaga La voz se queda en esta Mac") && !said.full.contains("Reconocimiento de voz"))
    }

    /// Changing only one of them would leave Live refused.
    @Test func bothAreNamedWhenBothAreOn() {
        let said = refused(model: "parakeet:v3", voiceLocal: true)
        #expect(said.short == "Parakeet v3: Live apagado")
        #expect(said.full.contains("Nube") && said.full.contains("apaga La voz se queda en esta Mac"))
    }

    /// Both settings are off and the connected brain keeps the voice here by
    /// its own choice: no setting in the app to send the user to.
    @Test func theBrainIsNamedWhenNoSettingHereKeepsTheVoice() {
        let said = refused(brain: true)
        #expect(said.short == "El cerebro usa voz local: Live apagado")
        #expect(said.full.contains("--stt") && said.full.contains("config.toml"))
        #expect(!said.full.contains("apaga") && !said.full.contains("elige Nube"))
    }

    @Test func onboardingSaysASpeechModelKeepsLiveOff() {
        let state = onboardingState()
        #expect(!OnboardingView(state: state, flow: .walked(to: .voice)).speechNote.contains("En vivo"))
        state.speechModel = "whisper:small"
        #expect(OnboardingView(state: state, flow: .walked(to: .voice)).speechNote.contains("el modo En vivo se queda apagado"))
    }
}
