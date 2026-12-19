"""Pruebas de modulo_voz.escuchar (sin micrófono ni binarios reales)."""

import io
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modulo_voz import escuchar  # noqa: E402
from modulo_voz.escuchar import (  # noqa: E402
    ErrorEscuchar,
    Tecla,
    buscar_whisper,
    leer_evento,
    limpiar_texto,
    transcribir,
)


class ProcesoFalso(object):
    """Imita a subprocess.Popen con una salida ya escrita."""

    def __init__(self, salida):
        self.stdout = io.StringIO(salida)
        self.stdin = io.StringIO()
        self.terminado = False
        self.esperado = False

    def terminate(self):
        self.terminado = True

    def kill(self):
        self.terminado = True

    def wait(self, timeout=None):
        self.esperado = True
        return 0


class ResultadoFalso(object):
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def escribir_wav(ruta, bytes_audio):
    with open(ruta, "wb") as archivo:
        archivo.write(b"RIFF" + b"\0" * 40 + b"\0" * bytes_audio)


class PruebaLeerEvento(unittest.TestCase):
    def test_eventos_simples(self):
        self.assertEqual(leer_evento("LISTO\n"), ("LISTO", None))
        self.assertEqual(leer_evento("GRABANDO"), ("GRABANDO", None))
        self.assertEqual(leer_evento("CORTO\n"), ("CORTO", None))
        self.assertEqual(leer_evento("PARAR"), ("PARAR", None))

    def test_permisos(self):
        self.assertEqual(
            leer_evento("PERMISO_FALTA microfono"), ("PERMISO_FALTA", "microfono")
        )
        self.assertEqual(
            leer_evento("PERMISO_FALTA accesibilidad\n"),
            ("PERMISO_FALTA", "accesibilidad"),
        )

    def test_audio_con_espacios_en_la_ruta(self):
        self.assertEqual(
            leer_evento("AUDIO /Users/yo/Mis Cosas/voz-1.wav\n"),
            ("AUDIO", "/Users/yo/Mis Cosas/voz-1.wav"),
        )

    def test_lineas_vacias_o_raras(self):
        self.assertIsNone(leer_evento(""))
        self.assertIsNone(leer_evento("   \n"))
        self.assertIsNone(leer_evento("2026-12-18 algo del sistema"))
        self.assertIsNone(leer_evento(None))


class PruebaTecla(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.binario = os.path.join(self.carpeta, "tecla")
        with open(self.binario, "w") as archivo:
            archivo.write("#!/bin/sh\n")
        os.chmod(self.binario, os.stat(self.binario).st_mode | stat.S_IEXEC)

    def tearDown(self):
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def test_eventos_en_orden(self):
        salida = (
            "PERMISO_FALTA accesibilidad\n"
            "LISTO\n"
            "GRABANDO\n"
            "CORTO\n"
            "GRABANDO\n"
            "AUDIO /tmp/voz-1.wav\n"
            "basura\n"
            "PARAR\n"
        )
        llamadas = []
        proceso = ProcesoFalso(salida)

        def abrir(comando, **opciones):
            llamadas.append((comando, opciones))
            return proceso

        audio = os.path.join(self.carpeta, "audio")
        tecla = Tecla(self.binario, audio, abrir=abrir)
        tecla.iniciar()
        eventos = list(tecla.eventos())
        self.assertEqual(
            eventos,
            [
                ("PERMISO_FALTA", "accesibilidad"),
                ("LISTO", None),
                ("GRABANDO", None),
                ("CORTO", None),
                ("GRABANDO", None),
                ("AUDIO", "/tmp/voz-1.wav"),
                ("PARAR", None),
            ],
        )
        self.assertEqual(llamadas[0][0], [self.binario, "--carpeta", audio])
        self.assertEqual(llamadas[0][1]["stdin"], subprocess.PIPE)
        self.assertTrue(os.path.isdir(audio))

        tecla.detener()
        self.assertTrue(proceso.terminado)
        self.assertTrue(proceso.esperado)
        tecla.detener()  # dos veces no truena

    def test_binario_faltante(self):
        tecla = Tecla(os.path.join(self.carpeta, "no-existe"), self.carpeta)
        with self.assertRaises(ErrorEscuchar) as caso:
            tecla.iniciar()
        self.assertIn("instalar.sh", str(caso.exception))

    def test_eventos_sin_iniciar(self):
        tecla = Tecla(self.binario, self.carpeta)
        with self.assertRaises(ErrorEscuchar):
            next(tecla.eventos())


class PruebaLimpiarTexto(unittest.TestCase):
    def test_quita_marcas_y_espacios(self):
        sucio = "\n [BLANK_AUDIO]\n  Abre   Safari (música) y búscame vuelos  a Cancún . \n"
        self.assertEqual(limpiar_texto(sucio), "Abre Safari y búscame vuelos a Cancún.")

    def test_solo_marcas_queda_vacio(self):
        self.assertEqual(limpiar_texto("[BLANK_AUDIO]\n(Música)\n*suspiro*"), "")

    def test_quita_tiempos(self):
        self.assertEqual(
            limpiar_texto("[00:00:00.000 --> 00:00:02.000]  Hola"), "Hola"
        )


ALUCINACIONES = (
    "Subtitulado por la comunidad de Amara.org",
    "Subtítulos por la comunidad de Amara.org",
    "Subtítulos realizados por la comunidad de Amara.org",
    "Amara.org",
    "Gracias por ver",
    "Gracias por ver el video",
    "Gracias por ver el vídeo",
    "¡Gracias!",
    "Gracias.",
    "Suscríbete",
    "Suscríbete al canal",
    "Thanks for watching",
    "Thank you for watching",
    "Thank you.",
    "Subtitles by the Amara.org community",
    "Música",
    "...",
)


class PruebaAlucinaciones(unittest.TestCase):
    def test_cada_alucinacion_queda_vacia(self):
        for frase in ALUCINACIONES:
            with self.subTest(frase=frase):
                self.assertEqual(limpiar_texto(frase), "")

    def test_sin_importar_mayusculas_acentos_ni_puntuacion(self):
        for frase in (
            "SUBTITULADO POR LA COMUNIDAD DE AMARA.ORG.",
            "  subtitulos por la comunidad de amara org ",
            "gracias por ver el video!!",
            "¡Suscríbete al canal!",
            "Thank you for watching!",
            "MUSICA",
            "gracias",
            "\n Gracias. \n",
        ):
            with self.subTest(frase=frase):
                self.assertEqual(limpiar_texto(frase), "")

    def test_varias_alucinaciones_juntas(self):
        self.assertEqual(
            limpiar_texto("Gracias por ver el video. Suscríbete al canal."), ""
        )

    def test_vacio_o_solo_puntuacion(self):
        for frase in ("", None, "   ", "...", "…", ". . .", "?!", "-", "[BLANK_AUDIO] ..."):
            with self.subTest(frase=frase):
                self.assertEqual(limpiar_texto(frase), "")

    def test_quita_credito_amara_al_final(self):
        casos = {
            "Abre Safari. Subtitulado por la comunidad de Amara.org":
                "Abre Safari.",
            "Abre Safari. Subtítulos realizados por la comunidad de Amara.org.":
                "Abre Safari.",
            "Abre Safari Subtítulos por la comunidad de Amara.org":
                "Abre Safari",
            "Pon música. Subtitles by the Amara.org community":
                "Pon música.",
            "Recuérdame grabar mañana. Amara.org":
                "Recuérdame grabar mañana.",
        }
        for sucio, limpio in casos.items():
            with self.subTest(sucio=sucio):
                self.assertEqual(limpiar_texto(sucio), limpio)

    def test_comandos_reales_se_quedan(self):
        for frase in (
            "para",
            "Para.",
            "abre Notas",
            "qué hora es",
            "¿Qué hora es?",
            "Abre Spotify y pon música",
            "Gracias, ahora abre Safari.",
            "Dile gracias a Ana",
            "Abre Notas. Gracias.",
        ):
            with self.subTest(frase=frase):
                self.assertEqual(limpiar_texto(frase), frase)

    def test_transcribir_devuelve_vacio_si_alucina(self):
        carpeta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta, True)
        wav = os.path.join(carpeta, "voz.wav")
        escribir_wav(wav, 32000)
        modelo = os.path.join(carpeta, "ggml-small.bin")
        with open(modelo, "wb") as archivo:
            archivo.write(b"modelo")

        def alucina(comando, **opciones):
            return ResultadoFalso(stdout="\n Subtitulado por la comunidad de Amara.org\n")

        def con_credito(comando, **opciones):
            return ResultadoFalso(
                stdout=" Abre Safari. Subtitulado por la comunidad de Amara.org\n"
            )

        self.assertEqual(transcribir(wav, modelo, correr=alucina, whisper="w"), "")
        self.assertEqual(
            transcribir(wav, modelo, correr=con_credito, whisper="w"), "Abre Safari."
        )


class PruebaTranscribir(unittest.TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp()
        self.wav = os.path.join(self.carpeta, "voz.wav")
        escribir_wav(self.wav, 32000)
        self.modelo = os.path.join(self.carpeta, "ggml-small.bin")
        with open(self.modelo, "wb") as archivo:
            archivo.write(b"modelo")

    def tearDown(self):
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def test_comando_y_limpieza(self):
        llamadas = []

        def correr(comando, **opciones):
            llamadas.append((comando, opciones))
            return ResultadoFalso(
                stdout="\n [BLANK_AUDIO]\n Abre Safari y búscame vuelos a Cancún.\n\n"
            )

        texto = transcribir(self.wav, self.modelo, correr=correr, whisper="/x/whisper-cli")
        self.assertEqual(texto, "Abre Safari y búscame vuelos a Cancún.")
        comando = llamadas[0][0]
        self.assertEqual(
            comando,
            ["/x/whisper-cli", "-m", self.modelo, "-f", self.wav, "-l", "es", "-nt", "-np",
             "--prompt", escuchar.PISTA_VOCABULARIO],
        )
        self.assertIn("timeout", llamadas[0][1])

    def test_idioma(self):
        llamadas = []

        def correr(comando, **opciones):
            llamadas.append(comando)
            return ResultadoFalso(stdout="hello")

        transcribir(self.wav, self.modelo, idioma="en", correr=correr, whisper="w")
        self.assertEqual(llamadas[0][llamadas[0].index("-l") + 1], "en")

    def test_audio_corto(self):
        corto = os.path.join(self.carpeta, "corto.wav")
        escribir_wav(corto, 100)

        def correr(comando, **opciones):
            raise AssertionError("no debe llamar a whisper con audio corto")

        with self.assertRaises(ErrorEscuchar) as caso:
            transcribir(corto, self.modelo, correr=correr, whisper="w")
        self.assertIn("corta", str(caso.exception))

    def test_wav_faltante(self):
        with self.assertRaises(ErrorEscuchar):
            transcribir(os.path.join(self.carpeta, "nada.wav"), self.modelo, whisper="w")

    def test_modelo_faltante(self):
        with self.assertRaises(ErrorEscuchar) as caso:
            transcribir(self.wav, os.path.join(self.carpeta, "nada.bin"), whisper="w")
        self.assertIn("modelo", str(caso.exception))

    def test_whisper_no_instalado(self):
        with mock.patch.object(escuchar, "buscar_whisper", return_value=None):
            with self.assertRaises(ErrorEscuchar) as caso:
                transcribir(self.wav, self.modelo)
        self.assertIn("brew install whisper-cpp", str(caso.exception))

    def test_whisper_desaparece_al_correr(self):
        def correr(comando, **opciones):
            raise FileNotFoundError(comando[0])

        with self.assertRaises(ErrorEscuchar) as caso:
            transcribir(self.wav, self.modelo, correr=correr, whisper="w")
        self.assertIn("whisper-cli", str(caso.exception))

    def test_whisper_falla(self):
        def correr(comando, **opciones):
            return ResultadoFalso(stderr="cargando\nerror: modelo inválido\n", returncode=1)

        with self.assertRaises(ErrorEscuchar) as caso:
            transcribir(self.wav, self.modelo, correr=correr, whisper="w")
        self.assertIn("modelo inválido", str(caso.exception))

    def test_tiempo_agotado(self):
        def correr(comando, **opciones):
            raise subprocess.TimeoutExpired(comando, 120)

        with self.assertRaises(ErrorEscuchar) as caso:
            transcribir(self.wav, self.modelo, correr=correr, whisper="w")
        self.assertIn("tardó", str(caso.exception))


class PruebaBuscarWhisper(unittest.TestCase):
    def test_usa_path_primero(self):
        with mock.patch.object(escuchar.shutil, "which", return_value="/a/whisper-cli"):
            self.assertEqual(buscar_whisper(), "/a/whisper-cli")

    def test_no_instalado(self):
        with mock.patch.object(escuchar.shutil, "which", return_value=None), \
                mock.patch.object(escuchar.os.path, "isfile", return_value=False):
            self.assertIsNone(buscar_whisper())

    def test_homebrew_de_respaldo(self):
        def existe(ruta):
            return ruta == "/opt/homebrew/bin/whisper-cli"

        with mock.patch.object(escuchar.shutil, "which", return_value=None), \
                mock.patch.object(escuchar.os.path, "isfile", side_effect=existe), \
                mock.patch.object(escuchar.os, "access", return_value=True):
            self.assertEqual(buscar_whisper(), "/opt/homebrew/bin/whisper-cli")


if __name__ == "__main__":
    unittest.main()
