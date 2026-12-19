import PilotoClient
import PilotoCore
import SwiftUI

/// Settings: 700 x 520, sidebar + grouped forms.
struct SettingsView: View {
    enum Pane: String, CaseIterable, Identifiable {
        case general = "General", voice = "Voz", models = "Modelos", safety = "Seguridad", shortcuts = "Atajos", privacy = "Privacidad", about = "Acerca de"
        var id: String { rawValue }
        var icon: (String, Color) {
            switch self {
            case .general: return ("gearshape.fill", .gray)
            case .voice: return ("mic.fill", P.canopy)
            case .models: return ("cpu", P.sky)
            case .safety: return ("shield.fill", P.hold)
            case .shortcuts: return ("command", .gray)
            case .privacy: return ("lock.fill", P.landed)
            case .about: return ("info", .gray)
            }
        }
    }

    @ObservedObject var state: AppState
    @ViewState var pane: Pane? = .general
    @StateObject var mic = MicrophonePermission()
    @StateObject var appNotes = AppNotesModel()
    @ViewState var reportNote: String?
    @ViewState var noteApp = ""
    @ViewState var noteText = ""
    /// The app whose notes Remove is about to delete (asks first).
    @ViewState var removeNotesApp: String?

    var body: some View {
        NavigationSplitView {
            List(Pane.allCases, selection: $pane) { p in
                Label {
                    Text(p.rawValue).font(T.body)
                } icon: {
                    Image(systemName: p.icon.0).font(.system(size: 10, weight: .semibold)).foregroundStyle(.white)
                        .frame(width: 20, height: 20)
                        .background(RoundedRectangle(cornerRadius: 5).fill(p.icon.1.opacity(0.85)))
                }
                .tag(p)
            }
            .navigationSplitViewColumnWidth(170)
        } detail: {
            Group {
                switch pane ?? .general {
                case .general: general
                case .models: models
                case .safety: safety
                case .privacy: privacy
                case .shortcuts: shortcuts
                case .voice: voice
                case .about: about
                }
            }
            .formStyle(.grouped)
            .toggleStyle(CanopySwitch())
            .safeAreaInset(edge: .top, spacing: 0) {
                Text((pane ?? .general).rawValue).font(T.title).foregroundStyle(P.ink)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 20).padding(.top, 14)
            }
        }
        .tint(P.canopy)
        .frame(width: 700, height: 520)
    }

    var general: some View {
        Form {
            Section(header: FormHeader("Comportamiento")) {
                LabeledContent("Modo de control") {
                    ModeSegments(mode: $state.mode, driveAllowed: state.driveConsent).frame(width: 320)
                }
                VStack(alignment: .leading, spacing: 2) {
                    HStack {
                        Text("Velocidad").accessibilityHidden(true)
                        Spacer()
                        Text("Con calma").font(T.caption).foregroundStyle(P.ink3)
                        Slider(value: $state.speed, in: 0...1, step: 0.5).frame(width: 150)
                            .accessibilityLabel("Velocidad")
                        Text("Rápido").font(T.caption).foregroundStyle(P.ink3)
                    }
                    Text("Con calma espera a que la pantalla se quede quieta después de cada paso.").font(T.callout).foregroundStyle(P.ink2)
                }
                Toggle("Mostrar el compañero", isOn: $state.showBuddy)
                Toggle("Seguir mi cursor cuando no hace nada", isOn: $state.followCursor)
            }
            Section(header: FormHeader("Dibujar en la pantalla")) {
                Toggle(isOn: $state.drawingOn) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Dejar que Módulo Piloto dibuje en mi pantalla")
                        Text("Cuadros, flechas, pasos numerados, notas y respuestas escritas. Esc los borra; haz clic en uno para quitarlo.")
                            .font(T.callout).foregroundStyle(P.ink2)
                    }
                }
                Toggle(isOn: $state.drawingsVisible) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Dejar que el modelo vea sus dibujos")
                        Text("Activado: los dibujos salen en las capturas, así el modelo revisa dónde dibujó. El modo privado nunca los incluye.")
                            .font(T.callout).foregroundStyle(P.ink2)
                    }
                }
                Picker("Velocidad del puntero", selection: $state.cursorSpeed) {
                    Text("Lenta").tag(Theme.Buddy.Speed.slow)
                    Text("Normal").tag(Theme.Buddy.Speed.normal)
                    Text("Rápida").tag(Theme.Buddy.Speed.fast)
                }
                .pickerStyle(.segmented)
            }
            startupSection
            safetySection
            brainSection
            Section(header: FormHeader("Configuración")) {
                LabeledContent("Bienvenida") {
                    Button("Repetir la bienvenida") { state.runOnboarding() }
                        .accessibilityHint("Abre la configuración inicial desde el principio. Tus ajustes y tu consentimiento se quedan.")
                }
            }
        }
    }

    var safetySection: some View {
        Section(header: FormHeader("Seguridad")) {
            Toggle(isOn: $state.confirmRisky) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Preguntar antes de enviar, borrar, pagar o escribir una contraseña")
                    Text("Desactivado: Módulo Piloto solo pregunta antes de cerrar una app, una ventana o una pestaña.").font(T.callout).foregroundStyle(P.ink2)
                }
            }
            Stepper(value: $state.countdown, in: 1...10) {
                VStack(alignment: .leading, spacing: 2) {
                    HStack { Text("Cuenta regresiva"); Spacer(); Text("\(state.countdown) s").font(T.mono.monospacedDigit()).foregroundStyle(P.ink2) }
                    Text("Cuánto espera una confirmación. Si no eliges Sí, Módulo Piloto no lo hace.").font(T.callout).foregroundStyle(P.ink2)
                }
            }
            Toggle(isOn: $state.driveConsent) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Permitir el modo Manejar")
                    Text("Manejar usa tu mouse y tu teclado de verdad. Presiona Esc dos veces para detenerlo.").font(T.callout).foregroundStyle(P.ink2)
                }
            }
            LabeledContent("Detener") { Text("Esc dos veces, siempre activo").foregroundStyle(P.ink2) }
            VStack(alignment: .leading, spacing: 4) {
                Picker("Tolerancia del puntero", selection: $state.pointerTolerance) {
                    ForEach(PointerTolerance.allCases, id: \.self) { Text($0.title).tag($0) }
                }
                .pickerStyle(.segmented)
                Text(state.pointerTolerance.note + " Se usa en Manejar y en Solo mirar.").font(T.callout).foregroundStyle(P.ink2)
            }
        }
    }

    var brainSection: some View {
        Section(header: FormHeader("Cerebro")) {
            LabeledContent("Cerebro") {
                HStack(spacing: 8) {
                    statusDot
                    TextField("", text: $state.brainURL).font(T.mono).textFieldStyle(.roundedBorder).frame(width: 230)
                    if case .unreachable = state.status { Button("Reintentar") { state.connect() } }
                }
            }
            if let note = state.brainNote {
                Text(note).font(T.callout).foregroundStyle(P.ink2).textSelection(.enabled)
            }
            Toggle(isOn: $state.autoStartBrain) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Iniciar el cerebro solo")
                    Text("Si nada responde en una URL local del cerebro, Módulo Piloto inicia uno con tu modelo y tus claves.")
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
            LabeledContent("Proveedor y modelo") {
                HStack {
                    Picker("", selection: Binding(get: { state.provider }, set: { name in
                        state.provider = name
                        state.model = ModelChoice.preselectedModel(provider: name)
                        state.brainSettingsChanged()
                    })) {
                        ForEach(BrainLaunch.providers, id: \.name) { Text($0.name).tag($0.name) }
                    }.labelsHidden().frame(width: 110)
                    TextField("", text: $state.model).font(T.mono).textFieldStyle(.roundedBorder).frame(width: 130)
                        .onSubmit { state.brainSettingsChanged() }
                }
            }
            ModelPicksNote(provider: state.provider, model: state.model)
            ChatGPTPlanRow(state: state)
        }
    }

    var statusDot: some View {
        let (text, color): (String, Color) = {
            switch state.status {
            case .connected: return ("Conectado", P.landed)
            case .connecting: return ("Conectando", P.hold)
            case .unreachable: return ("No responde", P.cutaway)
            case .off: return ("Sin conexión", P.ink3)
            }
        }()
        return HStack(spacing: 5) {
            Circle().fill(color).frame(width: 6, height: 6)
            Text(text).font(T.caption).foregroundStyle(P.ink2)
        }
    }

    @ViewState var keyDraft = KeychainDraft()
    @ViewState var keyAccount = "OPENAI_API_KEY"

    var models: some View {
        Form {
            brainSection
            Section(header: FormHeader("Claves de API")) {
                Picker("Clave", selection: $keyAccount) {
                    ForEach(BrainLaunch.keyAccounts, id: \.self) { Text($0).font(T.mono) }
                }
                .onChange(of: keyAccount) { _, _ in
                    keyDraft = KeychainDraft()
                }
                if KeychainStore.has(account: keyAccount) && !keyDraft.replacing {
                    LabeledContent("Guardada en el Llavero") {
                        Button("Reemplazar") { keyDraft.beginReplacement() }
                    }
                } else {
                    HStack {
                        SecureField("Pega la clave", text: $keyDraft.value)
                        Button("Guardar") {
                            if keyDraft.save(using: { KeychainStore.save($0, account: keyAccount) }) {
                                state.keySaved(account: keyAccount)
                            }
                        }.disabled(!keyDraft.canSave)
                    }
                }
                if keyDraft.saveFailed { Text("No se pudo guardar en el Llavero. Inténtalo otra vez.").foregroundStyle(.red) }
                Text("Las claves se quedan en tu Llavero de inicio de sesión. Módulo Piloto le pasa la clave del modelo elegido (y la de OpenAI, para la voz) solo al cerebro que inicia en esta Mac, como entorno de ese proceso: nunca por la red, nunca a archivos ni registros. Guardar una clave o cambiar el modelo reinicia ese cerebro. Un cerebro que inicias tú, o uno remoto, usa su propio entorno.")
                    .font(T.callout).foregroundStyle(P.ink2)
            }
        }
    }

    var safety: some View { Form { safetySection } }

    var privacy: some View {
        Form {
            Section(header: FormHeader("Lo que sale de tu Mac")) {
                Picker("Compartir", selection: $state.captureMode) {
                    Text("Toda la pantalla").tag(CaptureMode.screen)
                    Text("Modo privado: una app").tag(CaptureMode.app)
                }
                if state.captureMode == .app {
                    Picker("App que compartes", selection: $state.privateApp) {
                        Text("Elige una app").tag("")
                        ForEach(Self.appChoices(state.privateApp), id: \.self) { Text($0).tag($0) }
                    }
                }
                Text(state.sendingText + ".").font(T.callout).foregroundStyle(P.ink2)
                Text(state.captureMode == .screen
                     ? "Cada ventana de la pantalla que usas se envía al modelo mientras Módulo Piloto trabaja, junto con tu voz y el texto de la app que usas."
                     : "Solo se envían las ventanas de esa app; todo lo demás sale en negro, y Módulo Piloto lee y actúa solo en esa app.")
                    .font(T.callout).foregroundStyle(P.ink2)
                if state.companion.memoryEnabled {
                    Text(state.shownRecipients.isEmpty ? Disclosure.memoryLocal : Disclosure.memorySent)
                        .font(T.callout).foregroundStyle(P.ink2)
                }
                if appNotes.answer.enabled, !appNotes.answer.apps.isEmpty {
                    Text(Disclosure.appNotesLine(recipient: state.notesRecipient))
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
            Section(header: FormHeader("Lo que ve el modelo")) {
                Toggle("Dejar que el modelo vea Módulo Piloto", isOn: $state.letModelSeePiloto)
                Text("Desactivado: el compañero, los avisos y el panel no salen en la captura de pantalla.").font(T.callout).foregroundStyle(P.ink2)
            }
            memorySection
            appNotesSection
            Section(header: FormHeader("Permisos")) {
                let granted = state.currentPermissions()
                permissionRow("Grabación de pantalla", granted.screenRecordingWorks) {
                    PermissionsModel.open("Privacy_ScreenCapture")
                }
                permissionRow(ControlPermission.name(), granted.accessibility) {
                    PermissionsModel.open("Privacy_Accessibility")
                }
                if let note = ControlPermission.note() {
                    Text(note).font(T.callout).foregroundStyle(P.ink2)
                }
                if let stale = InputReadiness.staleGrantNote(granted) {
                    Text(stale).font(T.callout).foregroundStyle(P.ink2)
                }
                permissionRow("Micrófono", mic.status == .authorized,
                              button: mic.status == .notDetermined ? "Permitir" : "Abrir") {
                    Task { await mic.resolve { PermissionsModel.open("Privacy_Microphone") } }
                }
                .disabled(mic.requesting)
                .onAppear { mic.refresh() }
                .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
                    mic.refresh()
                }
            }
        }
    }

    /// Running apps for the Private mode picker, keeping the saved one listed.
    static func appChoices(_ saved: String) -> [String] {
        var apps = AppState.shareableApps()
        if !saved.isEmpty, !apps.contains(saved) { apps.insert(saved, at: 0) }
        return apps
    }

    func permissionRow(_ name: String, _ ok: Bool, button: String = "Abrir", action: @escaping () -> Void) -> some View {
        LabeledContent(name) {
            HStack {
                Image(systemName: ok ? "checkmark.circle.fill" : "circle").foregroundStyle(ok ? P.landed : P.ink3)
                Button(button, action: action)
            }
        }
    }

    var shortcuts: some View {
        Form {
            Section(header: FormHeader("Teclas")) {
                LabeledContent("Hablar (mantén presionada)") {
                    ShortcutRecorder(current: state.companion.talk, others: [state.companion.stop, state.companion.open],
                                     clearable: false, allowsModifierOnly: true) { s in
                        if let s { state.companion.talk = s }
                    }
                }
                LabeledContent("Abrir la caja de comandos") {
                    ShortcutRecorder(current: state.companion.open, others: [state.companion.talk, state.companion.stop],
                                     clearable: true) { s in
                        state.companion.open = s
                    }
                }
                if let note = state.openShortcutNote { Text(note).font(T.callout).foregroundStyle(P.cutaway) }
                LabeledContent("Detener todo") { Keycap(text: "Esc Esc") }
                LabeledContent("También detener con") {
                    ShortcutRecorder(current: state.companion.stop, others: [state.companion.talk, state.companion.open],
                                     clearable: true) { s in
                        state.companion.stop = s
                    }
                }
                LabeledContent("Confirmar / cancelar") { HStack { Keycap(text: "Return"); Keycap(text: "Esc") } }
                if let note = state.shortcutNote { Text(note).font(T.callout).foregroundStyle(P.cutaway) }
                Text("Esc dos veces siempre detiene todo y no se puede cambiar. Los atajos que macOS ya usa (Spotlight, capturas de pantalla, cambiar de app y otros) no se aceptan.")
                    .font(T.callout).foregroundStyle(P.ink2)
                if state.companion.talk != .defaultTalk {
                    Button("Volver a \(Shortcut.defaultTalk.display)") { state.companion.talk = .defaultTalk }.buttonStyle(LinkButton())
                }
            }
        }
    }

    @ViewState var microphoneList: [AudioInputDevice] = []

    var voice: some View {
        Form {
            Section(header: FormHeader("Voz")) {
                Picker("Micrófono", selection: Binding(get: { state.companion.microphoneUID ?? "" },
                                                        set: { state.companion.microphoneUID = $0.isEmpty ? nil : $0 })) {
                    Text("El del sistema").tag("")
                    ForEach(microphoneList) { Text($0.name).tag($0.uid) }
                    if let uid = state.companion.microphoneUID, MicrophoneChoice.resolve(uid: uid, in: microphoneList) == nil {
                        Text("Desconectado (el del sistema)").tag(uid)
                    }
                }
                LabeledContent("Formato") { Text("24 kHz mono, bloques de 40 ms").font(T.mono).foregroundStyle(P.ink2) }
                Text("El micrófono se abre mientras mantienes presionada la tecla para hablar, y se queda abierto mientras En vivo está activado. Si desconectas el micrófono elegido, se usa el del sistema.")
                    .font(T.callout).foregroundStyle(P.ink2)
            }
            Section(header: FormHeader("Voz a texto")) {
                Toggle(isOn: Binding(get: { state.voiceLocal }, set: { on in state.setVoiceLocal(on) })) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("La voz se queda en esta Mac")
                        Text("Un servidor Whisper en esta Mac (\(BrainLaunch.Voice.localURL)) convierte tu voz en texto, sin mandarla a la nube. El texto de tu pedido sí va al modelo que elegiste. El modo En vivo se queda apagado mientras esto está activado, porque manda tu voz a su modelo. Para prenderlo: `make whisper` (sección «Cómo se usa» del README).")
                            .font(T.callout).foregroundStyle(P.ink2)
                        if let m = LocalSpeechModel.named(state.speechModel) {
                            // The model wins over this switch, so off here does not mean Live can start.
                            Text("\(m.name) está elegido abajo, en Reconocimiento de voz. El modo En vivo se queda apagado mientras lo esté, aunque este interruptor esté apagado.")
                                .font(T.callout).foregroundStyle(P.ink2)
                        }
                    }
                }
                Picker("Idioma", selection: Binding(get: { state.voiceLanguage }, set: { code in
                    state.voiceLanguage = code
                    state.brainSettingsChanged()
                })) {
                    ForEach(BrainLaunch.Voice.languages, id: \.code) { Text($0.name).tag($0.code) }
                }
                Text("El idioma en que hablas. Se usa para pasar tu voz a texto y le dice al modelo cómo leer tu pedido. Aplica al cerebro que inicia Módulo Piloto.")
                    .font(T.callout).foregroundStyle(P.ink2)
            }
            SpeechRecognitionSection(state: state)
            Section(header: FormHeader("Respuestas habladas")) {
                Toggle(isOn: $state.voiceOn) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Decir las respuestas en voz alta")
                        Text("Apagado de inicio. Las respuestas siempre se escriben en pantalla; esto también las lee en voz alta.")
                            .font(T.callout).foregroundStyle(P.ink2)
                    }
                }
                Picker("Motor de voz", selection: $state.voiceEngine) {
                    Text("En esta Mac").tag(SpeechSettings.Engine.system)
                    Text("OpenAI (nube)").tag(SpeechSettings.Engine.openai)
                }
                .disabled(!state.voiceOn)
                .onChange(of: state.voiceEngine) { _, _ in state.voiceName = "" }
                Picker("Voz", selection: $state.voiceName) {
                    Text(state.voiceEngine == .system ? "Predeterminada (Mónica, Paulina o Flo)" : "Predeterminada").tag("")
                    if state.voiceEngine == .system {
                        ForEach(SystemSpeech.voices, id: \.id) { v in Text(v.name).tag(v.id) }
                    } else {
                        ForEach(SpeechSettings.cloudVoices, id: \.self) { Text($0.capitalized).tag($0) }
                    }
                }
                .disabled(!state.voiceOn)
                HStack {
                    Text("Velocidad").accessibilityHidden(true)
                    Spacer()
                    Text("Lenta").font(T.caption).foregroundStyle(P.ink3)
                    Slider(value: $state.voiceRate, in: 0...1).frame(width: 150)
                        .accessibilityLabel("Velocidad de la voz")
                    Text("Rápido").font(T.caption).foregroundStyle(P.ink3)
                }
                .disabled(!state.voiceOn)
                LabeledContent("Prueba") {
                    Button("Escuchar una respuesta de prueba") { state.playTestReply() }
                        .accessibilityHint("Dice una frase de ejemplo con la voz elegida. No necesita micrófono.")
                }
                .disabled(!state.voiceOn)
                Text(state.voiceEngine == .system
                     ? "Se habla en esta Mac: sin clave, nada sale de tu computadora. La tecla para hablar o Esc la callan al instante."
                     : (KeychainStore.has(account: "OPENAI_API_KEY")
                        ? "El texto de cada respuesta va a OpenAI con tu clave de OpenAI y suena mientras llega. La tecla para hablar o Esc la callan al instante."
                        : "Necesita una clave de OpenAI (Ajustes > Modelos). Mientras tanto, las respuestas se dicen en esta Mac."))
                    .font(T.callout).foregroundStyle(P.ink2)
            }
        }
        .onAppear { microphoneList = state.microphones.inputDevices() }
    }

    @ViewState var launchAtLogin = false
    @ViewState var launchNote: String?

    var startupSection: some View {
        Section(header: FormHeader("Al iniciar")) {
            Toggle("Abrir Módulo Piloto al iniciar sesión", isOn: Binding(get: { launchAtLogin }, set: { on in
                state.loginItem.set(on)
                launchAtLogin = state.loginItem.isOn
                launchNote = state.loginItem.note
            }))
            if let launchNote { Text(launchNote).font(T.callout).foregroundStyle(P.ink2) }
            Toggle(isOn: $state.updateDaily) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Buscar actualizaciones una vez al día")
                    Text("Pregunta a GitHub si hay una versión firmada más nueva y solo te avisa; nada se descarga sin tu OK. Desactivado: Módulo Piloto solo revisa cuando eliges Buscar actualizaciones en el menú de clic derecho del ícono de la barra de menús.")
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
        }
        .onAppear {
            launchAtLogin = state.loginItem.isOn
            launchNote = state.loginItem.note
        }
    }

    @ViewState var memoryContents = MemoryStore.Contents()

    var memorySection: some View {
        Section(header: FormHeader("Memoria")) {
            Toggle(isOn: $state.companion.memoryEnabled) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Recordar mis tareas recientes y preferencias")
                    Text("Se guarda solo en esta Mac en ~/.piloto/memory.json (solo tú puedes leerlo). Un resumen corto va al modelo que elegiste con cada pedido, para que planee con tu contexto. Nada más sale de la Mac.")
                        .font(T.callout).foregroundStyle(P.ink2)
                }
            }
            if memoryContents.isEmpty {
                Text("Nada guardado todavía.").font(T.callout).foregroundStyle(P.ink3)
            } else {
                ForEach(memoryContents.preferences) { e in
                    LabeledContent("Preferencia") { Text(e.text).font(T.callout).lineLimit(2).textSelection(.enabled) }
                }
                ForEach(memoryContents.tasks) { e in
                    LabeledContent("Tarea") { Text(e.text).font(T.callout).lineLimit(1).truncationMode(.middle).textSelection(.enabled) }
                }
            }
            Button("Borrar la memoria") {
                state.clearMemory()
                memoryContents = state.memory.load()
            }
            .disabled(memoryContents.isEmpty)
        }
        .onAppear { memoryContents = state.memory.load() }
    }

    /// Per-app notes: the brain keeps them and sends an app's notes
    /// only while that app is the one Piloto works in or the one in front.
    var appNotesSection: some View {
        Section(header: FormHeader("Notas para una app")) {
            Text("Instrucciones que el modelo sigue solo en una app, como la forma de firmar correos en tu app de correo. Las notas de una app solo se envían con los pedidos mientras esa app es en la que trabaja Módulo Piloto o la que está al frente, nunca para otras apps. Nunca apagan las confirmaciones.")
                .font(T.callout).foregroundStyle(P.ink2)
            Text(Disclosure.appNotesLine(recipient: state.notesRecipient)).font(T.callout).foregroundStyle(P.ink2)
            if !appNotes.answer.enabled {
                Text("Las notas están apagadas en la configuración del cerebro (app_notes = false), así que no se envía ninguna.")
                    .font(T.callout).foregroundStyle(P.ink3)
            }
            ForEach(appNotes.answer.appNames, id: \.self) { app in
                LabeledContent(app) {
                    HStack(alignment: .top) {
                        VStack(alignment: .leading, spacing: 2) {
                            // Keyed by position, never by the text: two equal notes
                            // would make SwiftUI log a fault that quotes them.
                            ForEach(Array((appNotes.answer.apps[app] ?? []).enumerated()), id: \.offset) { _, line in
                                Text(line).font(T.callout).lineLimit(2).textSelection(.enabled)
                            }
                        }
                        Button("Quitar") { removeNotesApp = app }
                            .disabled(appNotes.working)
                    }
                }
            }
            Picker("App", selection: $noteApp) {
                Text("Elige una app abierta").tag("")
                ForEach(appNotes.choices, id: \.self) { Text($0).tag($0) }
            }
            TextField("Nota", text: $noteText, prompt: Text("Una línea, hasta 200 caracteres"))
            Button("Agregar nota") {
                appNotes.add(app: noteApp, note: noteText) { ok in if ok { noteText = "" } }
            }
            .disabled(appNotes.working || noteApp.isEmpty || noteText.trimmingCharacters(in: .whitespaces).isEmpty)
            if let why = appNotes.error { Text(why).font(T.callout).foregroundStyle(.red) }
        }
        .confirmationDialog(
            "¿Quitar todas las notas de \(removeNotesApp ?? "esta app")?",
            isPresented: Binding(get: { removeNotesApp != nil }, set: { if !$0 { removeNotesApp = nil } }),
            titleVisibility: .visible
        ) {
            Button("Quitar todas las notas", role: .destructive) {
                if let app = removeNotesApp { appNotes.remove(app: app) }
                removeNotesApp = nil
            }
            Button("Cancelar", role: .cancel) { removeNotesApp = nil }
        } message: {
            Text("Se borran todas las notas de esta app. No se puede deshacer.")
        }
        .onAppear {
            appNotes.refreshChoices()
            appNotes.refresh()
        }
    }

    var about: some View {
        Form {
            Section {
                HStack(spacing: 12) {
                    DropMark(size: 36)
                    VStack(alignment: .leading) {
                        Text("Módulo Piloto").font(T.title)
                        Text("Versión \(Piloto.version). Código abierto, funciona con cualquier modelo.").font(T.callout).foregroundStyle(P.ink2)
                    }
                }
            }
            Section(header: FormHeader("¿Algo no funciona?")) {
                HStack {
                    Button("Copiar un reporte") { reportNote = state.pasteboard.write(state.diagnosticReport()) ? "Copiado" : "No se pudo copiar" }
                    if let reportNote { Text(reportNote).font(T.caption).foregroundStyle(P.ink2) }
                }
                Text(DiagnosticReport.contents).font(T.callout).foregroundStyle(P.ink2)
            }
        }
    }
}
