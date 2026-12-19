import Foundation

/// What stops a typed or spoken request before Piloto can act on it,
/// checked when the request is made, so a missing permission is named in the
/// answer card instead of the request going nowhere.
///
/// The usual case is an install done by someone else (or by an AI agent in a
/// terminal): the permissions end up on the terminal, not on Piloto.app,
/// and Piloto "does not take input". Each problem says it is Piloto that
/// needs the switch, where the switch is, and what to do after.
public enum InputReadiness {
    public enum Input: Sendable { case typed, spoken }

    public enum Microphone: String, Codable, Sendable {
        case allowed
        case notAsked = "not-asked"
        case denied
        case restricted
    }

    /// The app's own grants, read without prompting.
    public struct Permissions: Equatable, Sendable {
        /// `CGPreflightScreenCaptureAccess()`. It can say no while capture
        /// works (right after a grant, or after an update), so it is never
        /// the only evidence: see `screenFramesSeen`.
        public var screenRecording: Bool
        public var accessibility: Bool
        public var microphone: Microphone
        /// A real screen frame (not the gray self-test frame) arrived from
        /// the capture stream within `framesSeenWindow`. ScreenCaptureKit
        /// delivers no frame without the grant, so this proves it works.
        public var screenFramesSeen: Bool
        /// `CGPreflightListenEventAccess()` (Monitoreo de entrada: the talk
        /// key and stopping when the user touches the mouse or keyboard).
        /// Nil when not read. Reported to `piloto doctor`, never a blocker here.
        public var inputMonitoring: Bool?

        public init(screenRecording: Bool, accessibility: Bool, microphone: Microphone,
                    screenFramesSeen: Bool = false, inputMonitoring: Bool? = nil) {
            self.screenRecording = screenRecording
            self.accessibility = accessibility
            self.microphone = microphone
            self.screenFramesSeen = screenFramesSeen
            self.inputMonitoring = inputMonitoring
        }

        /// Screen Recording works: macOS says so, or a frame just proved it.
        public var screenRecordingWorks: Bool { screenRecording || screenFramesSeen }
    }

    /// How recent a captured frame must be to count as proof of the grant.
    public static let framesSeenWindow: TimeInterval = 5

    /// True when `lastFrame` is within `framesSeenWindow` before `now`.
    public static func framesSeen(lastFrame: Date?, now: Date = Date()) -> Bool {
        guard let lastFrame else { return false }
        let age = now.timeIntervalSince(lastFrame)
        return age >= 0 && age <= framesSeenWindow
    }

    public struct Problem: Equatable, Sendable {
        /// Stable name, also written to the status file `piloto-client doctor` reads.
        public let id: String
        /// Short, for the companion (40 characters at most).
        public let short: String
        /// What is missing and how to fix it.
        public let full: String
    }

    static let settings = "Ajustes del Sistema > Privacidad y seguridad"

    public static func screenRecording() -> Problem {
        Problem(id: "screen-recording", short: "Falta Grabación de pantalla",
                full: "Falta el permiso de Grabación de pantalla: Módulo Piloto no puede ver tu pantalla, así que no puede "
                    + "ayudarte ni hacer clic por ti. Abre \(settings) > Grabación de pantalla y audio del sistema, "
                    + "activa Módulo Piloto (no tu Terminal), y luego cierra y vuelve a abrir Módulo Piloto. "
                    + "Si ya está activado, quita Módulo Piloto con - y agrega esta copia con +.")
    }

    /// Settings note for a switch that is on in System Settings but does not
    /// hold for this copy of Piloto: macOS keeps the grant of an older build
    /// (an update or a rebuild changes the signature). Nil when nothing is off.
    public static func staleGrantNote(_ p: Permissions, controlName: String = ControlPermission.name()) -> String? {
        var off: [String] = []
        if !p.screenRecordingWorks { off.append("Grabación de pantalla") }
        if !p.accessibility { off.append(controlName) }
        guard !off.isEmpty else { return nil }
        return "¿Ya está activado para Módulo Piloto en Ajustes del Sistema? macOS puede guardar el permiso de una copia "
            + "anterior después de una actualización. En \(off.joined(separator: " y ")), selecciona Módulo Piloto, quítalo con -, "
            + "agrega esta copia con +, y luego cierra y vuelve a abrir Módulo Piloto."
    }

    public static func accessibility(controlName: String = ControlPermission.name()) -> Problem {
        Problem(id: "accessibility",
                short: controlName == ControlPermission.accessibilityName ? "Falta Accesibilidad" : "Falta Protection Override",
                full: "Falta el permiso de \(controlName): Módulo Piloto no puede leer ni usar otras apps, así que no manda "
                    + "tu pantalla ni hace clic ni escribe. Abre \(settings) > \(controlName) y activa Módulo Piloto "
                    + "(no tu Terminal). Si ya está activado, apágalo y vuelve a prenderlo, o quita Módulo Piloto con - "
                    + "y agrega esta copia con +.")
    }

    public static func microphone(_ state: Microphone) -> Problem? {
        switch state {
        case .allowed, .notAsked:
            return nil  // not asked yet: starting the mic asks macOS
        case .denied:
            return Problem(id: "microphone", short: "Falta el permiso de Micrófono",
                           full: "Módulo Piloto no te puede oír: el Micrófono está apagado para Módulo Piloto. Abre \(settings) > "
                               + "Micrófono y activa Módulo Piloto, o mejor escribe lo que necesitas.")
        case .restricted:
            return Problem(id: "microphone", short: "El Micrófono está bloqueado aquí",
                           full: "Módulo Piloto no te puede oír: el Micrófono está restringido en esta Mac (por un perfil "
                               + "o por Tiempo en pantalla). Mejor escribe lo que necesitas.")
        }
    }

    /// Every problem for this input, most basic first. Screen Recording and
    /// Accessibility matter in every mode: without Accessibility, frames are
    /// held (password fields cannot be hidden), so the model sees nothing.
    public static func problems(_ p: Permissions, for input: Input,
                                controlName: String = ControlPermission.name()) -> [Problem] {
        var out: [Problem] = []
        if input == .spoken, let mic = microphone(p.microphone) { out.append(mic) }
        if !p.screenRecordingWorks { out.append(screenRecording()) }
        if !p.accessibility { out.append(accessibility(controlName: controlName)) }
        return out
    }

    /// The problem that stops this request, nil when it can go.
    public static func blocking(_ p: Permissions, for input: Input,
                                controlName: String = ControlPermission.name()) -> Problem? {
        problems(p, for: input, controlName: controlName).first
    }

    // MARK: - Status file for `piloto-client doctor`

    /// What the app found, written to Application Support so `piloto-client doctor`
    /// (run in a terminal, whose own permissions are a different app's) can
    /// say what Piloto.app itself is missing. No keys, no text, no paths
    /// other than the app's own.
    public struct Status: Codable, Equatable, Sendable {
        public var version = 1
        public var checkedAt: String
        public var appPath: String
        /// What macOS's preflight says.
        public var screenRecording: Bool
        /// A captured frame arrived in the last few seconds. True with
        /// `screenRecording` false means the preflight was wrong.
        public var screenFramesSeen: Bool
        public var accessibility: Bool
        public var microphone: Microphone
        /// Monitoreo de entrada; nil (left out of the file) when not read.
        public var inputMonitoring: Bool?
        /// "saved", "missing" or "not-needed" for the selected model.
        public var modelKey: String
        public var provider: String
        /// Nil when the talk shortcut works.
        public var talkShortcutProblem: String?
        public var problems: [String]

        enum CodingKeys: String, CodingKey {
            case version, checkedAt = "checked_at", appPath = "app_path", screenRecording = "screen_recording"
            case screenFramesSeen = "screen_frames_seen", accessibility, microphone, modelKey = "model_key", provider
            case inputMonitoring = "input_monitoring"
            case talkShortcutProblem = "talk_shortcut_problem", problems
        }

        public init(checkedAt: Date, appPath: String, permissions p: Permissions, provider: String,
                    modelKey: String, talkShortcutProblem: String?) {
            self.checkedAt = ISO8601DateFormatter().string(from: checkedAt)
            self.appPath = appPath
            screenRecording = p.screenRecording
            screenFramesSeen = p.screenFramesSeen
            accessibility = p.accessibility
            microphone = p.microphone
            inputMonitoring = p.inputMonitoring
            self.provider = provider
            self.modelKey = modelKey
            self.talkShortcutProblem = talkShortcutProblem
            var ids = InputReadiness.problems(p, for: .spoken).map(\.id)
            if modelKey == "missing" { ids.append("model-key") }
            if talkShortcutProblem != nil { ids.append("talk-shortcut") }
            problems = ids
        }
    }

    public static func statusURL(home: URL = FileManager.default.homeDirectoryForCurrentUser) -> URL {
        home.appendingPathComponent("Library/Application Support/Piloto/readiness.json")
    }

    /// Writes the status, readable by this user only. Never throws: a status
    /// that cannot be written only means doctor says "not recorded".
    public static func write(_ status: Status, to url: URL = statusURL()) {
        let enc = JSONEncoder()
        enc.outputFormatting = [.prettyPrinted, .sortedKeys]
        guard let data = try? enc.encode(status) else { return }
        let dir = url.deletingLastPathComponent()
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true,
                                                 attributes: [.posixPermissions: 0o700])
        guard (try? data.write(to: url, options: .atomic)) != nil else { return }
        try? FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: url.path)
    }
}
