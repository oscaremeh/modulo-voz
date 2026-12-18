// Ventanita: panel flotante arriba a la derecha que muestra el estado del
// asistente. No roba el foco. Lee líneas JSON de stdin:
//   {"estado":"escuchando"|"pensando"|"listo"}
//   {"oido":"...","respuesta":"..."}
// Se oculta sola a los 6 s sin novedades. Termina cuando se cierra stdin.
//
// Compilar: swiftc -O mac/ventanita.swift -o mac/bin/ventanita

import AppKit
import Foundation

let ancho: CGFloat = 380
let margen: CGFloat = 16
let segundosVisible: Double = 6

@MainActor
final class Controlador {
    let panel: NSPanel
    let fondo: NSVisualEffectView
    let pila: NSStackView
    let estadoLabel: NSTextField
    let oidoLabel: NSTextField
    let respuestaLabel: NSTextField
    var ocultar: DispatchWorkItem?

    init() {
        panel = NSPanel(
            contentRect: NSRect(x: 0, y: 0, width: ancho, height: 60),
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        panel.level = .floating
        panel.isFloatingPanel = true
        panel.hidesOnDeactivate = false
        panel.becomesKeyOnlyIfNeeded = true
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.ignoresMouseEvents = true
        panel.isReleasedWhenClosed = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        panel.appearance = NSAppearance(named: .darkAqua)

        fondo = NSVisualEffectView()
        fondo.material = .hudWindow
        fondo.blendingMode = .behindWindow
        fondo.state = .active
        fondo.wantsLayer = true
        fondo.layer?.cornerRadius = 14
        fondo.layer?.masksToBounds = true

        estadoLabel = Controlador.etiqueta(tamano: 15, peso: .semibold, color: .white)
        oidoLabel = Controlador.etiqueta(tamano: 13, peso: .regular,
                                         color: NSColor.white.withAlphaComponent(0.65))
        respuestaLabel = Controlador.etiqueta(tamano: 14, peso: .medium, color: .white)

        pila = NSStackView(views: [estadoLabel, oidoLabel, respuestaLabel])
        pila.orientation = .vertical
        pila.alignment = .leading
        pila.spacing = 6
        pila.edgeInsets = NSEdgeInsets(top: 14, left: 16, bottom: 14, right: 16)
        pila.translatesAutoresizingMaskIntoConstraints = false

        fondo.addSubview(pila)
        NSLayoutConstraint.activate([
            pila.leadingAnchor.constraint(equalTo: fondo.leadingAnchor),
            pila.trailingAnchor.constraint(equalTo: fondo.trailingAnchor),
            pila.topAnchor.constraint(equalTo: fondo.topAnchor),
            pila.bottomAnchor.constraint(equalTo: fondo.bottomAnchor),
        ])
        for l in [estadoLabel, oidoLabel, respuestaLabel] {
            l.preferredMaxLayoutWidth = ancho - 32
            l.widthAnchor.constraint(equalToConstant: ancho - 32).isActive = true
        }
        panel.contentView = fondo
        oidoLabel.isHidden = true
        respuestaLabel.isHidden = true
    }

    static func etiqueta(tamano: CGFloat, peso: NSFont.Weight, color: NSColor) -> NSTextField {
        let l = NSTextField(wrappingLabelWithString: "")
        l.font = NSFont.systemFont(ofSize: tamano, weight: peso)
        l.textColor = color
        l.isSelectable = false
        l.maximumNumberOfLines = 6
        l.lineBreakMode = .byWordWrapping
        return l
    }

    func textoEstado(_ e: String) -> String? {
        switch e {
        case "escuchando": return "🎙️ Escuchando…"
        case "pensando": return "🧠 Pensando…"
        case "listo": return "✅ Listo"
        default: return nil
        }
    }

    func aplicar(_ linea: String) {
        guard let datos = linea.data(using: .utf8),
              let obj = try? JSONSerialization.jsonObject(with: datos),
              let dic = obj as? [String: Any] else { return }

        let estado = dic["estado"] as? String
        let oido = dic["oido"] as? String
        let respuesta = dic["respuesta"] as? String

        if oido == nil && respuesta == nil {
            guard let e = estado, let t = textoEstado(e) else { return }
            estadoLabel.stringValue = t
            if e == "escuchando" {
                oidoLabel.isHidden = true
                respuestaLabel.isHidden = true
            }
        } else {
            estadoLabel.stringValue = textoEstado(estado ?? "listo") ?? "✅ Listo"
            let o = (oido ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            let r = (respuesta ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            oidoLabel.stringValue = "Oí: \(o)"
            oidoLabel.isHidden = o.isEmpty
            respuestaLabel.stringValue = r
            respuestaLabel.isHidden = r.isEmpty
        }
        mostrar()
    }

    func mostrar() {
        fondo.layoutSubtreeIfNeeded()
        let alto = max(44, pila.fittingSize.height)
        let pantalla = NSScreen.main ?? NSScreen.screens.first
        let area = pantalla?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let marco = NSRect(x: area.maxX - ancho - margen,
                           y: area.maxY - alto - margen,
                           width: ancho, height: alto)
        panel.setFrame(marco, display: true)
        panel.orderFrontRegardless()

        ocultar?.cancel()
        let tarea = DispatchWorkItem { [weak self] in
            MainActor.assumeIsolated {
                self?.panel.orderOut(nil)
            }
        }
        ocultar = tarea
        DispatchQueue.main.asyncAfter(deadline: .now() + segundosVisible, execute: tarea)
    }
}

@MainActor
func arrancar() {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let controlador = Controlador()

    // stdin se lee en un hilo aparte; la interfaz solo se toca en el principal.
    let lector = Thread {
        while let linea = readLine(strippingNewline: true) {
            let limpia = linea.trimmingCharacters(in: .whitespaces)
            if limpia.isEmpty { continue }
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    controlador.aplicar(limpia)
                }
            }
        }
        // stdin cerrado: terminar.
        DispatchQueue.main.async {
            exit(0)
        }
    }
    lector.start()
    app.run()
}

MainActor.assumeIsolated {
    arrancar()
}
