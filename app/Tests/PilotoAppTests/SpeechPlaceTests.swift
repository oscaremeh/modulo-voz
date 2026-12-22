import PilotoCore
import Testing
@testable import PilotoApp

/// The voice step said "Nube: En uso" while the brain used Whisper on this
/// Mac. The cloud is named only when the connected brain reported it.
@MainActor
@Suite struct SpeechPlaceTests {
    func view(model: String = "", voiceLocal: Bool = false, brain: Bool? = nil) -> OnboardingView {
        let state = onboardingState()
        state.speechModel = model
        state.voiceLocal = voiceLocal
        state.brainReportsVoiceLocal = brain
        return OnboardingView(state: state, flow: .walked(to: .voice))
    }

    @Test func aBrainWithLocalWhisperIsNotShownAsCloud() {
        for v in [view(brain: true), view(voiceLocal: true), view(voiceLocal: true, brain: true)] {
            #expect(v.state.speechPlace == .thisMac)
            #expect(v.noModelRow.name == "Whisper en esta Mac")
            #expect(v.speechNote.contains("se queda en esta Mac"))
        }
    }

    @Test func theCloudIsNamedWhenTheBrainReportsIt() {
        // Also with the switch on: a brain someone else started ignores it.
        for v in [view(brain: false), view(voiceLocal: true, brain: false)] {
            #expect(v.state.speechPlace == .cloud && v.noModelRow.name == "Nube")
            #expect(!v.speechNote.contains("se queda en esta Mac"))
        }
    }

    @Test func nothingIsPromisedBeforeTheBrainAnswers() {
        let v = view()
        #expect(v.state.speechPlace == .brainDecides && v.noModelRow.name == "Automática")
        #expect(!v.speechNote.contains("se queda en esta Mac"))
    }

    @Test func voiceOverHearsWhatIsInUse() async {
        let state = onboardingState()
        for (brain, name) in [(true, "Whisper en esta Mac"), (false, "Nube")] {
            state.brainReportsVoiceLocal = brain
            let tags = await spoken(.voice, state).map(\.label).filter { $0.hasPrefix("Voz a texto, ") }
            #expect(Set(tags) == ["Voz a texto, \(name): en uso"])  // the view may draw twice
        }
        state.speechModel = "whisper:small"
        let labels = await spoken(.voice, state).map(\.label)
        #expect(labels.contains("Usar voz a texto automática"))
    }

    @Test func aPickedModelWins() {
        for brain in [nil, false, true] as [Bool?] {
            let v = view(model: "whisper:small", brain: brain)
            #expect(v.state.speechPlace == .model && v.noModelRow.name == "Automática")
        }
    }
}
