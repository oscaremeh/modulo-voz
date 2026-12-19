import Testing
@testable import PilotoCore

/// Regression: an install left on the Demo model planned and never acted, with
/// one small line to say so, while a Codex CLI signed in with ChatGPT sat unused.
@Suite struct ModelChoiceTests {
    let noKeys: (String) -> Bool = { _ in false }

    @Test func demoSaysPlainlyThatItNeverActs() {
        #expect(ModelChoice.demoNotice.contains("modelo Demo"))
        #expect(ModelChoice.demoNotice.contains("nunca hace clic ni escribe"))
        #expect(ModelChoice.needsRealModel(provider: "Demo", keySaved: { _ in true }))
    }

    @Test func demoWithCodexSignedInOffersTheChatGPTPlan() {
        let offer = ModelChoice.offer(provider: "Demo", chatgpt: .chatgpt, keySaved: noKeys)
        #expect(offer?.provider == ChatGPTPlan.providerName)
        #expect(offer?.title == "Usa mi plan de ChatGPT")
        #expect(offer?.note.contains("nunca hace clic ni escribe") == true)
    }

    @Test func chatGPTPlanIsOfferedOnlyWithAChatGPTSignIn() {
        for state in [ChatGPTPlan.SignIn.unchecked, .missing, .apiKey, .signedOut, .unknown] {
            let offer = ModelChoice.offer(provider: "Demo", chatgpt: state, keySaved: noKeys)
            #expect(offer != nil, "\(state)")
            #expect(offer?.provider == nil, "\(state)")
            #expect(offer?.title == "Elige un modelo real", "\(state)")
        }
    }

    @Test func demoWithASavedKeyOffersThatProvider() {
        let offer = ModelChoice.offer(provider: "Demo", chatgpt: .missing, keySaved: { $0 == "GEMINI_API_KEY" })
        #expect(offer?.provider == "Gemini")
        #expect(offer?.title == "Usar Gemini")
    }

    @Test func missingKeyWithCodexSignedInOffersTheChatGPTPlan() {
        let offer = ModelChoice.offer(provider: "OpenAI", chatgpt: .chatgpt, keySaved: noKeys)
        #expect(offer?.provider == ChatGPTPlan.providerName)
        #expect(offer?.note.contains("OpenAI necesita una clave") == true)
    }

    @Test func missingKeyWithoutCodexPointsAtSettings() {
        let offer = ModelChoice.offer(provider: "OpenAI", chatgpt: .signedOut, keySaved: noKeys)
        #expect(offer != nil)
        #expect(offer?.provider == nil)
        #expect(offer?.note.contains("Ajustes > Modelos") == true)
    }

    @Test func aWorkingModelGetsNoOffer() {
        #expect(ModelChoice.offer(provider: "OpenAI", chatgpt: .chatgpt, keySaved: { $0 == "OPENAI_API_KEY" }) == nil)
        #expect(ModelChoice.offer(provider: ChatGPTPlan.providerName, chatgpt: .chatgpt, keySaved: noKeys) == nil)
        #expect(ModelChoice.offer(provider: "Local", chatgpt: .missing, keySaved: noKeys) == nil)
    }

    @Test func savingAKeyLeavesTheDemoModel() {
        #expect(ModelChoice.providerAfterSavingKey(current: "Demo", account: "ANTHROPIC_API_KEY") == "Anthropic")
        #expect(ModelChoice.providerAfterSavingKey(current: "Demo", account: "OPENAI_API_KEY") == "OpenAI")
        // A real provider the user picked is kept (the OpenAI key also serves voice).
        #expect(ModelChoice.providerAfterSavingKey(current: "Gemini", account: "OPENAI_API_KEY") == nil)
        #expect(ModelChoice.providerAfterSavingKey(current: "Demo", account: "NOT_A_KEY") == nil)
    }

    @Test func turningTheChatGPTPlanOffNeverGoesBackToDemo() {
        #expect(ModelChoice.providerAfterChatGPTOff(previous: "Demo") == ModelChoice.defaultProvider)
        #expect(ModelChoice.providerAfterChatGPTOff(previous: nil) == ModelChoice.defaultProvider)
        #expect(ModelChoice.providerAfterChatGPTOff(previous: ChatGPTPlan.providerName) == ModelChoice.defaultProvider)
        #expect(ModelChoice.providerAfterChatGPTOff(previous: "Anthropic") == "Anthropic")
        #expect(ModelChoice.providerAfterChatGPTOff(previous: "gone") == ModelChoice.defaultProvider)
    }
}
