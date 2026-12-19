#!/usr/bin/env python3
"""Módulo Voz: mantienes una tecla, hablas y tu Mac te contesta con Claude.

Uso:
    python3 voz.py             # modo normal: Option derecha para hablar
    python3 voz.py --revisar   # solo revisa que todo esté instalado
    python3 voz.py --texto "abre Safari y búscame vuelos a Cancún"
    python3 voz.py --wav grabacion.wav
"""
import argparse
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))

from modulo_voz import acciones, escuchar, hablar, pensar  # noqa: E402

BIN_TECLA = RAIZ / "mac" / "bin" / "tecla"
BIN_VENTANITA = RAIZ / "mac" / "bin" / "ventanita"
MODELO_DEFAULT = RAIZ / "modelos" / "ggml-small.bin"
MODELO_CHICO = RAIZ / "modelos" / "ggml-base.bin"

AYUDA_PERMISOS = {
    "microfono": (
        "Falta el permiso de MICRÓFONO (si te salió la ventana de macOS, dale «Permitir»).\n"
        "  Abre Ajustes del Sistema > Privacidad y seguridad > Micrófono\n"
        "  y prende la app desde la que corres esto (Terminal, iTerm o tu editor)."
    ),
    "accesibilidad": (
        "Falta el permiso de ACCESIBILIDAD (para oír la tecla aunque estés en otra app).\n"
        "  Abre Ajustes del Sistema > Privacidad y seguridad > Accesibilidad\n"
        "  y prende la app desde la que corres esto. Luego vuelve a abrir Módulo Voz."
    ),
}


class Cancelado(BaseException):
    """Se pidió parar (Esc o «para») con una orden a medias.

    Hereda de BaseException para que ningún «except Exception» la esconda.
    """


class Trabajo(object):
    """Una orden en curso que se puede cancelar desde otro hilo.

    ``correr`` funciona como ``subprocess.run`` pero recuerda el proceso que está
    corriendo (Whisper, Claude u osascript) para poder matarlo si piden parar.
    """

    def __init__(self, abrir=subprocess.Popen):
        self._abrir = abrir
        self._candado = threading.Lock()
        self._proceso = None
        self.cancelado = threading.Event()

    def revisar(self):
        if self.cancelado.is_set():
            raise Cancelado()

    def correr(self, comando, timeout=None, stdin=None, stdout=None, stderr=None,
               capture_output=False, text=None, universal_newlines=None, cwd=None, env=None):
        if capture_output:
            stdout = stderr = subprocess.PIPE
        with self._candado:
            self.revisar()
            proceso = self._abrir(comando, stdin=stdin, stdout=stdout, stderr=stderr,
                                  universal_newlines=bool(text or universal_newlines),
                                  cwd=cwd, env=env)
            self._proceso = proceso
        try:
            salida, errores = proceso.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proceso.kill()
            proceso.communicate()
            raise
        finally:
            with self._candado:
                self._proceso = None
        self.revisar()
        return subprocess.CompletedProcess(comando, proceso.returncode, salida, errores)

    def cancelar(self):
        self.cancelado.set()
        with self._candado:
            proceso = self._proceso
        if proceso is not None and proceso.poll() is None:
            proceso.kill()


class _ConCandado(object):
    """Envuelve la ventanita para que dos hilos no le escriban al mismo tiempo."""

    def __init__(self, ventana):
        self._ventana = ventana
        self._candado = threading.Lock()

    def estado(self, e):
        with self._candado:
            self._ventana.estado(e)

    def mostrar(self, oido, respuesta):
        with self._candado:
            self._ventana.mostrar(oido, respuesta)


def ruta_modelo():
    propio = os.environ.get("MODULO_VOZ_WHISPER_MODELO")
    if propio:
        return Path(propio).expanduser()
    # Si instalaron el modelo chico (MODULO_VOZ_TAMANO=base) y no el normal, usa el chico.
    if not MODELO_DEFAULT.is_file() and MODELO_CHICO.is_file():
        return MODELO_CHICO
    return MODELO_DEFAULT


# Tamaño exacto de los modelos que baja instalar.sh (los mismos que revisa él).
TAMANOS_MODELO = {"ggml-small.bin": 487601967, "ggml-base.bin": 147951465}
# Un modelo propio (MODULO_VOZ_WHISPER_MODELO) debe pesar al menos esto.
MINIMO_MODELO_PROPIO = 10 * 1024 * 1024


def problema_modelo(ruta):
    """Regresa un texto con lo que está mal del modelo, o None si se ve completo."""
    if not ruta.is_file():
        return "Falta el modelo de Whisper ({}). Corre ./instalar.sh.".format(ruta)
    tamano = ruta.stat().st_size
    esperado = TAMANOS_MODELO.get(ruta.name)
    if esperado is not None and ruta.parent.resolve() == (RAIZ / "modelos").resolve():
        bien = tamano == esperado
    else:
        bien = tamano >= MINIMO_MODELO_PROPIO
    if not bien:
        return ("El modelo de Whisper está vacío o incompleto ({}). "
                "Corre ./instalar.sh para bajarlo otra vez.".format(ruta))
    return None


def leer_permisos(tecla=BIN_TECLA, correr=subprocess.run):
    """Pregunta a la tecla cómo están los permisos, sin pedirlos.

    Regresa {"microfono": "si|no|pendiente", "accesibilidad": "si|no"} o {} si no se pudo.
    """
    try:
        salida = correr([str(tecla), "--permisos"], capture_output=True,
                        text=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return {}
    permisos = {}
    for linea in (salida.stdout or "").splitlines():
        partes = linea.split()
        if len(partes) == 3 and partes[0] == "PERMISO":
            permisos[partes[1]] = partes[2]
    return permisos


def revisar(con_permisos=True, correr=subprocess.run):
    """Revisa lo que hace falta. Regresa True si todo está listo.

    Al arrancar normal se usa con_permisos=False: ahí la tecla misma pide los
    permisos que falten (si se revisaran antes, la ventana de macOS nunca saldría).
    """
    faltas = []
    if sys.platform != "darwin":
        faltas.append("Módulo Voz solo funciona en Mac.")
    if not escuchar.buscar_whisper():
        faltas.append("Falta whisper-cli. Corre ./instalar.sh (usa: brew install whisper-cpp).")
    falla_modelo = problema_modelo(ruta_modelo())
    if falla_modelo:
        faltas.append(falla_modelo)
    if not shutil.which("claude"):
        faltas.append("Falta Claude Code (el comando `claude`). Instálalo y entra con tu cuenta.")
    if not BIN_TECLA.is_file():
        faltas.append("Falta compilar la tecla para hablar. Corre ./instalar.sh.")
    elif con_permisos:
        permisos = leer_permisos(BIN_TECLA, correr)
        if not permisos:
            faltas.append("No pude revisar los permisos. Corre ./instalar.sh otra vez.")
        for nombre in ("microfono", "accesibilidad"):
            if permisos and permisos.get(nombre) != "si":
                faltas.append(AYUDA_PERMISOS[nombre])
    if not BIN_VENTANITA.is_file():
        print("Aviso: no está la ventanita; lo que oiga se verá aquí en la terminal.")
    if faltas:
        print("Antes de empezar:")
        for f in faltas:
            print("  ✗ " + f)
        return False
    if con_permisos:
        print("✓ Todo listo: Whisper, modelo, Claude Code, tecla para hablar y permisos "
              "de Micrófono y Accesibilidad.")
    else:
        print("✓ Todo instalado: Whisper, modelo, Claude Code y tecla para hablar.")
    return True


# «abre Safari y dime qué hora es»: la hora siempre sale del reloj, nunca de Claude.
_PIDE_HORA = re.compile(r"qu[eé]\s+hora|dime\s+la\s+hora|la\s+hora\s+actual|what\s+time",
                        re.IGNORECASE)


def con_hora_si_la_piden(texto, decision, respuesta, ahora):
    """Si en una orden doble piden la hora, la agrega con el reloj del sistema."""
    if decision.get("accion") in ("decir_hora", "parar", "no_permitida"):
        return respuesta
    if not _PIDE_HORA.search(texto or ""):
        return respuesta
    hora = acciones.decir_hora(ahora)
    if hora in respuesta:
        return respuesta
    return (respuesta.rstrip() + " " + hora).strip()


def atender(texto, voz, ventana, ahora=None, trabajo=None):
    """Lo que pasa después de oír: Claude decide, la Mac lo hace y contesta.

    Con ``trabajo``, Esc o «para» cortan la orden en cualquier punto: si Claude
    todavía está pensando, la acción ya no se hace.
    """
    ahora = ahora or datetime.now()
    kw = {"correr": trabajo.correr} if trabajo else {}
    print("🎙️  Oí: " + texto)
    ventana.estado("pensando")
    decision = pensar.decidir(texto, ahora, **kw)
    if decision.get("accion") == "parar":
        voz.callar()
        print("🤫 Listo, me callo.")
        ventana.mostrar(texto, "Listo, me callo.")
        return "Listo, me callo."
    if trabajo:
        trabajo.revisar()  # ¿pidieron parar mientras Claude pensaba? Entonces no se hace nada.
    respuesta = acciones.ejecutar(decision, ahora, **kw)
    respuesta = con_hora_si_la_piden(texto, decision, respuesta, ahora)
    if trabajo:
        trabajo.revisar()
    print("💬 " + respuesta)
    ventana.mostrar(texto, respuesta)
    voz.decir(respuesta)
    return respuesta


def oir_wav(ruta, voz, ventana, trabajo=None):
    ventana.estado("pensando")
    kw = {"correr": trabajo.correr} if trabajo else {}
    try:
        texto = escuchar.transcribir(str(ruta), str(ruta_modelo()), **kw)
    except escuchar.ErrorEscuchar as e:
        print("✗ " + str(e))
        voz.decir("No pude entender el audio.")
        return None
    if not texto:
        ventana.mostrar("(nada)", "No te oí, ¿me lo repites?")
        voz.decir("No te oí, ¿me lo repites?")
        return None
    if trabajo:
        trabajo.revisar()
    return atender(texto, voz, ventana, trabajo=trabajo)


def _procesar(ruta, voz, ventana, trabajo):
    """Corre en su propio hilo: así la tecla y Esc se siguen oyendo mientras trabaja."""
    try:
        oir_wav(ruta, voz, ventana, trabajo)
    except Cancelado:
        ventana.estado("listo")
    finally:
        try:
            os.remove(ruta)
        except OSError:
            pass


def bucle(voz, ventana, crear_trabajo=Trabajo):
    ventana = _ConCandado(ventana)
    carpeta = tempfile.mkdtemp(prefix="modulo-voz-")
    tecla = escuchar.Tecla(str(BIN_TECLA), carpeta)
    tecla.iniciar()
    cola = queue.Queue()

    def leer():
        try:
            for evento in tecla.eventos():
                cola.put(evento)
        finally:
            cola.put(("FIN", None))

    threading.Thread(target=leer, daemon=True).start()
    actual = [None, None]  # [hilo, trabajo] de la orden en curso

    def cancelar_actual():
        hilo, trabajo = actual
        if hilo is not None and hilo.is_alive():
            trabajo.cancelar()
            hilo.join(5)
            return True
        return False

    try:
        while True:
            try:
                tipo, dato = cola.get(timeout=0.5)
            except queue.Empty:
                continue
            if tipo == "FIN":
                break
            if tipo == "PERMISO_FALTA":
                print(AYUDA_PERMISOS.get(dato, "Falta un permiso: " + str(dato)))
            elif tipo == "ERROR":
                print("✗ No pude usar el micrófono: " + str(dato))
            elif tipo == "LISTO":
                print("\nListo. Mantén la tecla Option DERECHA, habla y suéltala.")
                print("Para callarlo: Esc o di «para». Para salir: Ctrl+C.\n")
            elif tipo == "GRABANDO":
                voz.callar()
                if cancelar_actual():
                    print("⏹  Cancelé la orden anterior.")
                ventana.estado("escuchando")
            elif tipo == "PARAR":
                voz.callar()
                print("⏹  Cancelado: no hice nada más." if cancelar_actual() else "⏹  Callado.")
                ventana.estado("listo")
            elif tipo == "AUDIO":
                cancelar_actual()
                trabajo = crear_trabajo()
                hilo = threading.Thread(target=_procesar, args=(dato, voz, ventana, trabajo),
                                        daemon=True)
                actual[0], actual[1] = hilo, trabajo
                hilo.start()
    finally:
        hilo, trabajo = actual
        if trabajo is not None:
            trabajo.cancelar()
        tecla.detener()
        shutil.rmtree(carpeta, ignore_errors=True)


def main(argv=None):
    p = argparse.ArgumentParser(description="Módulo Voz: habla con tu Mac y Claude te contesta.")
    p.add_argument("--revisar", action="store_true",
                   help="revisa la instalación y los permisos de Micrófono y Accesibilidad")
    p.add_argument("--sin-permisos", action="store_true",
                   help="con --revisar: no revisa permisos (lo usa instalar.sh)")
    p.add_argument("--texto", help="manda una orden escrita (sin micrófono)")
    p.add_argument("--wav", help="manda un audio WAV (sin tecla)")
    p.add_argument("--callado", action="store_true", help="no habla en voz alta")
    a = p.parse_args(argv)

    if a.revisar:
        return 0 if revisar(con_permisos=not a.sin_permisos) else 1

    voz = ventana = None
    try:
        voz = hablar.Voz()
        if a.callado:
            voz.decir = lambda texto: None
        ventana = hablar.Ventanita(str(BIN_VENTANITA))
        ventana.iniciar()
        if a.texto is not None:
            atender(a.texto, voz, ventana)
            voz.esperar()
            return 0
        if a.wav:
            oir_wav(Path(a.wav), voz, ventana)
            voz.esperar()
            return 0
        if not revisar(con_permisos=False):
            return 1
        bucle(voz, ventana)
    except KeyboardInterrupt:
        print("\nAdiós 👋")
    finally:
        if voz is not None:
            voz.callar()
        if ventana is not None:
            ventana.cerrar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
