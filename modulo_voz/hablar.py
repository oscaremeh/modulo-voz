"""Hablar: voz en español con `say` y una ventanita flotante con el estado.

Solo biblioteca estándar, compatible con Python 3.9.
"""

import json
import os
import re
import subprocess
import sys
import threading

# Voces que suenan naturales; se prefieren antes que las de efectos
# (Grandma, Grandpa, Rocko, etc.).
VOCES_NATURALES = ("Paulina", "Mónica", "Juan", "Jorge", "Diego", "Angélica",
                   "Marisol", "Francisca", "Eddy", "Flo", "Reed", "Sandy",
                   "Shelley")

PREFERENCIA_IDIOMA = ("es_MX", "es_ES")

_LINEA_VOZ = re.compile(r"^(?P<nombre>.+?)\s+(?P<idioma>[a-z]{2,3}_[A-Za-z0-9]+)\s+#")

ESTADOS = ("escuchando", "pensando", "listo")
TEXTO_ESTADO = {
    "escuchando": "🎙️ Escuchando…",
    "pensando": "🧠 Pensando…",
    "listo": "✅ Listo",
}


def leer_voces(salida):
    """Convierte la salida de `say -v '?'` en una lista de (nombre, idioma)."""
    voces = []
    for linea in (salida or "").splitlines():
        m = _LINEA_VOZ.match(linea.strip())
        if m:
            voces.append((m.group("nombre").strip(), m.group("idioma")))
    return voces


def _rango_nombre(nombre):
    base = nombre.split(" (")[0].strip()
    if base in VOCES_NATURALES:
        return VOCES_NATURALES.index(base)
    return len(VOCES_NATURALES)


def elegir_voz(voces):
    """Elige la mejor voz en español: es_MX, luego es_ES, luego cualquier es_.

    Devuelve el nombre de la voz o None (voz por defecto del sistema).
    """
    for idioma in PREFERENCIA_IDIOMA:
        candidatas = [n for n, i in voces if i == idioma]
        if candidatas:
            return sorted(candidatas, key=_rango_nombre)[0]
    candidatas = [n for n, i in voces if i.startswith("es_")]
    if candidatas:
        return sorted(candidatas, key=_rango_nombre)[0]
    return None


class Voz(object):
    """Habla con `say` sin bloquear."""

    def __init__(self, voz=None, correr=subprocess.run, abrir=subprocess.Popen):
        self._correr = correr
        self._abrir = abrir
        self._proceso = None
        self._candado = threading.Lock()
        if voz is None:
            voz = os.environ.get("MODULO_VOZ_VOZ") or None
        if voz is None:
            voz = self._buscar_voz()
        self.voz = voz

    def _buscar_voz(self):
        try:
            r = self._correr(["say", "-v", "?"], capture_output=True,
                             text=True, timeout=10)
            return elegir_voz(leer_voces(getattr(r, "stdout", "") or ""))
        except Exception:
            return None

    def decir(self, texto):
        """Empieza a hablar y regresa de inmediato. Corta lo que se decía antes."""
        texto = (texto or "").strip()
        if not texto:
            return
        self.callar()
        comando = ["say"]
        if self.voz:
            comando += ["-v", self.voz]
        comando += ["--", texto]
        try:
            with self._candado:
                self._proceso = self._abrir(comando, stdin=subprocess.DEVNULL,
                                            stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL)
        except Exception as e:
            print("(No pude hablar: %s) %s" % (e, texto), file=sys.stderr)
            self._proceso = None

    def hablando(self):
        with self._candado:
            p = self._proceso
        return p is not None and p.poll() is None

    def callar(self):
        with self._candado:
            p = self._proceso
            self._proceso = None
        if p is None:
            return
        try:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=2)
                except Exception:
                    p.kill()
        except Exception:
            pass

    def esperar(self, timeout=None):
        with self._candado:
            p = self._proceso
        if p is None:
            return
        try:
            p.wait(timeout=timeout)
        except Exception:
            pass


def binario_ventanita():
    """Ruta por defecto del binario compilado: <repo>/mac/bin/ventanita."""
    aqui = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(aqui), "mac", "bin", "ventanita")


class Ventanita(object):
    """Manda líneas JSON al panel flotante. Si no hay panel, usa la terminal."""

    def __init__(self, binario=None, abrir=subprocess.Popen, salida=None):
        self.binario = binario or binario_ventanita()
        self._abrir = abrir
        self._salida = salida
        self._proceso = None
        self._terminal = False

    def _imprimir(self, texto):
        destino = self._salida or sys.stdout
        try:
            print(texto, file=destino)
            destino.flush()
        except Exception:
            pass

    def iniciar(self):
        if self._proceso is not None or self._terminal:
            return
        if not (self.binario and os.path.isfile(self.binario)
                and os.access(self.binario, os.X_OK)):
            self._terminal = True
            return
        try:
            self._proceso = self._abrir([self.binario], stdin=subprocess.PIPE,
                                        stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL)
        except Exception:
            self._proceso = None
            self._terminal = True

    def _enviar(self, datos, texto_terminal):
        if self._proceso is None and not self._terminal:
            self.iniciar()
        p = self._proceso
        if p is not None:
            try:
                if p.poll() is not None:
                    raise OSError("la ventanita se cerró")
                linea = json.dumps(datos, ensure_ascii=False) + "\n"
                p.stdin.write(linea.encode("utf-8"))
                p.stdin.flush()
                return
            except Exception:
                self._proceso = None
                self._terminal = True
        self._imprimir(texto_terminal)

    def estado(self, e):
        if e not in ESTADOS:
            return
        self._enviar({"estado": e}, TEXTO_ESTADO[e])

    def mostrar(self, oido, respuesta):
        oido = oido or ""
        respuesta = respuesta or ""
        texto = "Oí: %s\n%s" % (oido, respuesta) if oido else respuesta
        self._enviar({"oido": oido, "respuesta": respuesta}, texto)

    def cerrar(self):
        p = self._proceso
        self._proceso = None
        if p is None:
            return
        try:
            if p.stdin:
                p.stdin.close()
        except Exception:
            pass
        try:
            p.wait(timeout=2)
        except Exception:
            try:
                p.terminate()
            except Exception:
                pass
