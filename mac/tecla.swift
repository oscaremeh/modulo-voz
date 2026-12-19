// tecla: proceso sin ventana que graba el micrófono mientras se mantiene
// la tecla Option derecha y avisa por stdout (una línea por evento).
//
// Compilar: swiftc -O mac/tecla.swift -o mac/bin/tecla
// Uso:      mac/bin/tecla --carpeta DIR
//           mac/bin/tecla --permisos   (solo revisa permisos y sale)
//
// Líneas que imprime:
//   PERMISO_FALTA microfono | PERMISO_FALTA accesibilidad
//   LISTO
//   GRABANDO
//   AUDIO <ruta>      (al soltar la tecla)
//   CORTO             (si se soltó antes de 0.4 s; el archivo se borra)
//   PARAR             (al apretar Esc)
//   ERROR <mensaje>   (si no se pudo grabar)

import AppKit
import ApplicationServices
import AVFoundation
import Foundation

// MARK: - Salida

func emitir(_ linea: String) {
    print(linea)
    fflush(stdout)
}

// MARK: - Argumentos

func leerCarpeta() -> String {
    let args = CommandLine.arguments
    var carpeta = FileManager.default.temporaryDirectory.path
    var i = 1
    while i < args.count {
        if args[i] == "--carpeta", i + 1 < args.count {
            carpeta = args[i + 1]
            i += 2
            continue
        }
        if args[i] == "--help" || args[i] == "-h" {
            emitir("Uso: tecla --carpeta DIR")
            exit(0)
        }
        i += 1
    }
    return (carpeta as NSString).expandingTildeInPath
}

// MARK: - Grabadora

final class Grabadora {
    private let carpeta: URL
    private var grabador: AVAudioRecorder?
    private var ruta: URL?
    private var inicio: Date?
    private let duracionMinima: TimeInterval = 0.4

    init(carpeta: String) {
        self.carpeta = URL(fileURLWithPath: carpeta, isDirectory: true)
    }

    var grabando: Bool { grabador != nil }

    func empezar() {
        guard grabador == nil else { return }
        do {
            try FileManager.default.createDirectory(
                at: carpeta, withIntermediateDirectories: true)
        } catch {
            emitir("ERROR no pude crear la carpeta \(carpeta.path)")
            return
        }
        let formato = DateFormatter()
        formato.dateFormat = "yyyyMMdd-HHmmss-SSS"
        let nombre = "voz-\(formato.string(from: Date())).wav"
        let destino = carpeta.appendingPathComponent(nombre)
        let ajustes: [String: Any] = [
            AVFormatIDKey: Int(kAudioFormatLinearPCM),
            AVSampleRateKey: 16000.0,
            AVNumberOfChannelsKey: 1,
            AVLinearPCMBitDepthKey: 16,
            AVLinearPCMIsFloatKey: false,
            AVLinearPCMIsBigEndianKey: false,
            AVLinearPCMIsNonInterleaved: false,
        ]
        do {
            let nuevo = try AVAudioRecorder(url: destino, settings: ajustes)
            guard nuevo.prepareToRecord(), nuevo.record() else {
                emitir("ERROR no pude empezar a grabar el micrófono")
                try? FileManager.default.removeItem(at: destino)
                return
            }
            grabador = nuevo
            ruta = destino
            inicio = Date()
            emitir("GRABANDO")
        } catch {
            emitir("ERROR no pude abrir el micrófono: \(error.localizedDescription)")
        }
    }

    func terminar() {
        guard let actual = grabador, let destino = ruta else { return }
        let duracion = Date().timeIntervalSince(inicio ?? Date())
        actual.stop()
        grabador = nil
        ruta = nil
        inicio = nil
        if duracion < duracionMinima {
            try? FileManager.default.removeItem(at: destino)
            emitir("CORTO")
        } else {
            emitir("AUDIO \(destino.path)")
        }
    }

    /// Para una grabación a medias sin avisar (al cerrar el programa).
    func descartar() {
        guard let actual = grabador, let destino = ruta else { return }
        actual.stop()
        grabador = nil
        ruta = nil
        try? FileManager.default.removeItem(at: destino)
    }
}

// MARK: - Permisos

/// Devuelve true si ya hay permiso. Si nunca se ha pedido, lanza la ventana
/// del sistema para pedirlo y devuelve false sin esperar (así LISTO sale
/// enseguida; en cuanto la persona acepta, la grabación ya funciona).
func revisarMicrofono() -> Bool {
    switch AVCaptureDevice.authorizationStatus(for: .audio) {
    case .authorized:
        return true
    case .notDetermined:
        AVCaptureDevice.requestAccess(for: .audio) { _ in }
        return false
    default:
        return false
    }
}

func revisarAccesibilidad() -> Bool {
    // "AXTrustedCheckOptionPrompt" es el valor de kAXTrustedCheckOptionPrompt.
    let opciones = ["AXTrustedCheckOptionPrompt": true] as CFDictionary
    return AXIsProcessTrustedWithOptions(opciones)
}

/// Modo --permisos: solo dice cómo están los permisos, sin pedirlos, y sale.
///   PERMISO microfono si|no|pendiente
///   PERMISO accesibilidad si|no
func reportarPermisos() -> Never {
    let mic: String
    switch AVCaptureDevice.authorizationStatus(for: .audio) {
    case .authorized: mic = "si"
    case .notDetermined: mic = "pendiente"
    default: mic = "no"
    }
    emitir("PERMISO microfono \(mic)")
    emitir("PERMISO accesibilidad \(AXIsProcessTrusted() ? "si" : "no")")
    exit(0)
}

// MARK: - Arranque

if CommandLine.arguments.contains("--permisos") { reportarPermisos() }

let teclaOptionDerecha: UInt16 = 61
let teclaEsc: UInt16 = 53
// Bit del Option derecho dentro de modifierFlags (NX_DEVICERALTKEYMASK).
let mascaraOptionDerecha: UInt = 0x40

let app = NSApplication.shared
app.setActivationPolicy(.accessory)

let grabadora = Grabadora(carpeta: leerCarpeta())
var monitor: Any?
var fuentesSenal: [DispatchSourceSignal] = []

func salir(_ codigo: Int32) -> Never {
    grabadora.descartar()
    if let m = monitor { NSEvent.removeMonitor(m) }
    fflush(stdout)
    exit(codigo)
}

func manejar(_ evento: NSEvent) {
    switch evento.type {
    case .flagsChanged:
        guard evento.keyCode == teclaOptionDerecha else { return }
        let apretada = (evento.modifierFlags.rawValue & mascaraOptionDerecha) != 0
        if apretada {
            grabadora.empezar()
        } else {
            grabadora.terminar()
        }
    case .keyDown:
        if evento.keyCode == teclaEsc && !evento.isARepeat {
            emitir("PARAR")
        }
    default:
        break
    }
}

// SIGTERM / SIGINT: salir limpio.
for senal in [SIGTERM, SIGINT, SIGHUP] {
    signal(senal, SIG_IGN)
    let fuente = DispatchSource.makeSignalSource(signal: senal, queue: .main)
    fuente.setEventHandler { salir(0) }
    fuente.resume()
    fuentesSenal.append(fuente)
}
signal(SIGPIPE, SIG_IGN)

// Si stdin es una tubería (lo abrió Python), al cerrarse terminamos.
var infoStdin = stat()
if fstat(STDIN_FILENO, &infoStdin) == 0 && (infoStdin.st_mode & S_IFMT) == S_IFIFO {
    Thread.detachNewThread {
        var buffer = [UInt8](repeating: 0, count: 256)
        while true {
            let leidos = read(STDIN_FILENO, &buffer, buffer.count)
            if leidos <= 0 { break }
        }
        DispatchQueue.main.async { salir(0) }
    }
}

if !revisarMicrofono() { emitir("PERMISO_FALTA microfono") }
if !revisarAccesibilidad() { emitir("PERMISO_FALTA accesibilidad") }
monitor = NSEvent.addGlobalMonitorForEvents(
    matching: [.flagsChanged, .keyDown]
) { evento in
    manejar(evento)
}
emitir("LISTO")

app.run()
