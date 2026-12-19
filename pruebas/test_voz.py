"""Pruebas del arranque (voz.py) con piezas falsas: sin micrófono, sin Claude, sin osascript."""
import io
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import voz  # noqa: E402


class VozFalsa:
    def __init__(self):
        self.dicho = []
        self.callado = 0

    def decir(self, texto):
        self.dicho.append(texto)

    def callar(self):
        self.callado += 1

    def esperar(self):
        pass


class VentanitaFalsa:
    def __init__(self):
        self.estados = []
        self.mensajes = []

    def estado(self, e):
        self.estados.append(e)

    def mostrar(self, oido, respuesta):
        self.mensajes.append((oido, respuesta))


class PruebasAtender(unittest.TestCase):
    def setUp(self):
        self.voz = VozFalsa()
        self.ventana = VentanitaFalsa()
        self.ahora = datetime(2026, 12, 18, 21, 0)

    def correr(self, texto, decision, respuesta="Listo"):
        with mock.patch.object(voz.pensar, "decidir", return_value=decision) as d, \
                mock.patch.object(voz.acciones, "ejecutar", return_value=respuesta) as e, \
                redirect_stdout(io.StringIO()):
            r = voz.atender(texto, self.voz, self.ventana, self.ahora)
        return r, d, e

    def test_flujo_normal_habla_y_muestra(self):
        decision = {"accion": "buscar_web", "parametros": {"consulta": "vuelos a Cancún"},
                    "respuesta": "Listo, ya te abrí la búsqueda"}
        r, d, e = self.correr("Abre Safari y búscame vuelos a Cancún", decision,
                              "Listo, ya te abrí la búsqueda")
        self.assertEqual(r, "Listo, ya te abrí la búsqueda")
        e.assert_called_once_with(decision, self.ahora)
        self.assertEqual(self.voz.dicho, ["Listo, ya te abrí la búsqueda"])
        self.assertIn("pensando", self.ventana.estados)
        self.assertEqual(self.ventana.mensajes[0][0], "Abre Safari y búscame vuelos a Cancún")

    def test_para_calla_y_no_ejecuta(self):
        r, d, e = self.correr("para", {"accion": "parar", "parametros": {}, "respuesta": ""})
        e.assert_not_called()
        self.assertEqual(self.voz.callado, 1)
        self.assertEqual(self.voz.dicho, [])
        self.assertEqual(r, "Listo, me callo.")


class PruebasWav(unittest.TestCase):
    def test_audio_vacio_pide_repetir(self):
        v, w = VozFalsa(), VentanitaFalsa()
        with mock.patch.object(voz.escuchar, "transcribir", return_value=""), \
                redirect_stdout(io.StringIO()):
            self.assertIsNone(voz.oir_wav(Path("x.wav"), v, w))
        self.assertEqual(v.dicho, ["No te oí, ¿me lo repites?"])

    def test_error_de_whisper_no_truena(self):
        v, w = VozFalsa(), VentanitaFalsa()
        with mock.patch.object(voz.escuchar, "transcribir",
                               side_effect=voz.escuchar.ErrorEscuchar("roto")), \
                redirect_stdout(io.StringIO()):
            self.assertIsNone(voz.oir_wav(Path("x.wav"), v, w))
        self.assertEqual(v.dicho, ["No pude entender el audio."])


class PruebasRevisar(unittest.TestCase):
    def test_avisa_lo_que_falta(self):
        salida = io.StringIO()
        with mock.patch.object(voz.escuchar, "buscar_whisper", return_value=None), \
                mock.patch.object(voz.shutil, "which", return_value=None), \
                mock.patch.object(voz, "ruta_modelo", return_value=Path("/no/existe.bin")), \
                mock.patch.object(voz, "BIN_TECLA", Path("/no/tecla")), \
                redirect_stdout(salida):
            self.assertFalse(voz.revisar())
        texto = salida.getvalue()
        self.assertIn("whisper-cli", texto)
        self.assertIn("Claude Code", texto)
        self.assertIn("./instalar.sh", texto)

    def test_ayuda_de_permisos_en_espanol(self):
        self.assertIn("Micrófono", voz.AYUDA_PERMISOS["microfono"])
        self.assertIn("Accesibilidad", voz.AYUDA_PERMISOS["accesibilidad"])


class PruebasRevisarPermisosYModelo(unittest.TestCase):
    """--revisar no dice «todo listo» sin permisos o con un modelo vacío."""

    def setUp(self):
        import tempfile
        self.carpeta = Path(tempfile.mkdtemp())
        self.tecla = self.carpeta / "tecla"
        self.tecla.write_text("")
        self.modelo = self.carpeta / "propio.bin"
        with open(str(self.modelo), "wb") as f:
            f.truncate(voz.MINIMO_MODELO_PROPIO)

    def tearDown(self):
        import shutil
        shutil.rmtree(str(self.carpeta), ignore_errors=True)

    def _correr_con(self, lineas):
        def correr(comando, **kw):
            self.assertEqual(comando[-1], "--permisos")
            return subprocess.CompletedProcess(comando, 0, lineas, "")
        return correr

    def _revisar(self, correr, modelo=None, **kw):
        salida = io.StringIO()
        with mock.patch.object(voz.escuchar, "buscar_whisper", return_value="/bin/whisper"), \
                mock.patch.object(voz.shutil, "which", return_value="/bin/claude"), \
                mock.patch.object(voz, "ruta_modelo", return_value=modelo or self.modelo), \
                mock.patch.object(voz, "BIN_TECLA", self.tecla), \
                mock.patch.object(voz.sys, "platform", "darwin"), \
                redirect_stdout(salida):
            ok = voz.revisar(correr=correr, **kw)
        return ok, salida.getvalue()

    def test_todo_bien(self):
        ok, texto = self._revisar(self._correr_con(
            "PERMISO microfono si\nPERMISO accesibilidad si\n"))
        self.assertTrue(ok)
        self.assertIn("Micrófono y Accesibilidad", texto)

    def test_sin_microfono_no_dice_todo_listo(self):
        ok, texto = self._revisar(self._correr_con(
            "PERMISO microfono pendiente\nPERMISO accesibilidad si\n"))
        self.assertFalse(ok)
        self.assertIn("MICRÓFONO", texto)
        self.assertNotIn("✓", texto)

    def test_sin_accesibilidad(self):
        ok, texto = self._revisar(self._correr_con(
            "PERMISO microfono si\nPERMISO accesibilidad no\n"))
        self.assertFalse(ok)
        self.assertIn("ACCESIBILIDAD", texto)

    def test_si_la_tecla_no_contesta_no_dice_listo(self):
        def correr(comando, **kw):
            raise OSError("no corre")
        ok, texto = self._revisar(correr)
        self.assertFalse(ok)
        self.assertIn("permisos", texto)

    def test_modelo_vacio(self):
        vacio = self.carpeta / "vacio.bin"
        vacio.write_bytes(b"")
        ok, texto = self._revisar(self._correr_con(
            "PERMISO microfono si\nPERMISO accesibilidad si\n"), modelo=vacio)
        self.assertFalse(ok)
        self.assertIn("vacío o incompleto", texto)

    def test_modelo_oficial_a_medias(self):
        carpeta_modelos = self.carpeta / "modelos"
        carpeta_modelos.mkdir()
        medio = carpeta_modelos / "ggml-base.bin"
        with open(str(medio), "wb") as f:
            f.truncate(voz.TAMANOS_MODELO["ggml-base.bin"] - 1)
        with mock.patch.object(voz, "RAIZ", self.carpeta):
            self.assertIn("incompleto", voz.problema_modelo(medio))
            with open(str(medio), "r+b") as f:
                f.truncate(voz.TAMANOS_MODELO["ggml-base.bin"])
            self.assertIsNone(voz.problema_modelo(medio))

    def test_al_arrancar_no_revisa_permisos(self):
        def correr(comando, **kw):
            raise AssertionError("no debe preguntar permisos al arrancar")
        ok, texto = self._revisar(correr, con_permisos=False)
        self.assertTrue(ok)
        self.assertIn("Todo instalado", texto)


class PruebasTrabajo(unittest.TestCase):
    def test_corre_como_subprocess_run(self):
        r = voz.Trabajo().correr(["echo", "hola"], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "hola")

    def test_cancelar_mata_el_proceso_en_curso(self):
        import threading
        import time
        t = voz.Trabajo()
        threading.Timer(0.3, t.cancelar).start()
        inicio = time.time()
        with self.assertRaises(voz.Cancelado):
            t.correr(["sleep", "30"], capture_output=True, text=True, timeout=60)
        self.assertLess(time.time() - inicio, 5)

    def test_cancelado_no_arranca_nada(self):
        t = voz.Trabajo(abrir=mock.Mock(side_effect=AssertionError("no debía correr")))
        t.cancelar()
        with self.assertRaises(voz.Cancelado):
            t.correr(["echo", "x"])


class PruebasCancelarOrden(unittest.TestCase):
    def test_parar_mientras_piensa_no_hace_la_accion(self):
        t = voz.Trabajo()
        v, w = VozFalsa(), VentanitaFalsa()

        def decidir(texto, ahora, correr=None):
            t.cancelar()  # Esc llega mientras Claude piensa
            return {"accion": "crear_nota", "parametros": {"titulo": "x"}, "respuesta": ""}

        with mock.patch.object(voz.pensar, "decidir", side_effect=decidir), \
                mock.patch.object(voz.acciones, "ejecutar") as e, \
                redirect_stdout(io.StringIO()):
            with self.assertRaises(voz.Cancelado):
                voz.atender("apúntame algo", v, w, datetime(2026, 12, 18, 21, 0), trabajo=t)
        e.assert_not_called()
        self.assertEqual(v.dicho, [])

    def test_esc_en_el_bucle_cancela_la_orden_en_curso(self):
        import tempfile
        import threading
        empezo, termino = threading.Event(), threading.Event()
        wav = Path(tempfile.mkdtemp()) / "a.wav"
        wav.write_bytes(b"x")

        class TeclaFalsa:
            def __init__(self, *a, **k):
                pass

            def iniciar(self):
                pass

            def eventos(self):
                yield ("AUDIO", str(wav))
                empezo.wait(5)
                yield ("PARAR", "")
                termino.wait(5)

            def detener(self):
                pass

        def transcribir(ruta, modelo, correr=None):
            empezo.set()
            # Whisper «tardado»: un proceso real que el Esc tiene que matar.
            correr(["sleep", "30"], capture_output=True, text=True, timeout=60)
            return "apúntame algo"

        v, w = VozFalsa(), VentanitaFalsa()
        salida = io.StringIO()
        with mock.patch.object(voz.escuchar, "Tecla", TeclaFalsa), \
                mock.patch.object(voz.escuchar, "transcribir", side_effect=transcribir), \
                mock.patch.object(voz.pensar, "decidir") as d, \
                mock.patch.object(voz.acciones, "ejecutar") as e, \
                redirect_stdout(salida):
            hilo = threading.Thread(target=voz.bucle, args=(v, w))
            hilo.start()
            for _ in range(100):
                if "Cancelado" in salida.getvalue():
                    break
                import time
                time.sleep(0.05)
            termino.set()
            hilo.join(10)
        self.assertIn("Cancelado: no hice nada más", salida.getvalue())
        d.assert_not_called()
        e.assert_not_called()
        self.assertEqual(v.dicho, [])
        self.assertFalse(wav.exists())


class PruebasTextoVacio(unittest.TestCase):
    def test_texto_vacio_no_prende_el_microfono(self):
        with mock.patch.object(voz, "bucle") as b, \
                mock.patch.object(voz.hablar, "Voz", return_value=VozFalsa()), \
                mock.patch.object(voz.hablar, "Ventanita") as vent, \
                redirect_stdout(io.StringIO()) as out:
            vent.return_value = mock.Mock()
            self.assertEqual(voz.main(["--texto", "", "--callado"]), 0)
        b.assert_not_called()
        self.assertIn("No te entendí", out.getvalue())


class RutaModelo(unittest.TestCase):
    def _con(self, small, base, propio=None):
        import tempfile
        d = Path(tempfile.mkdtemp())
        normal, chico = d / "ggml-small.bin", d / "ggml-base.bin"
        if small:
            normal.write_bytes(b"x")
        if base:
            chico.write_bytes(b"x")
        env = {"MODULO_VOZ_WHISPER_MODELO": propio} if propio else {}
        with mock.patch.object(voz, "MODELO_DEFAULT", normal), \
             mock.patch.object(voz, "MODELO_CHICO", chico), \
             mock.patch.dict("os.environ", env, clear=False):
            if not propio:
                import os
                os.environ.pop("MODULO_VOZ_WHISPER_MODELO", None)
            return voz.ruta_modelo(), normal, chico

    def test_usa_el_normal_si_existe(self):
        ruta, normal, _ = self._con(small=True, base=True)
        self.assertEqual(ruta, normal)

    def test_usa_el_chico_si_solo_hay_chico(self):
        ruta, _, chico = self._con(small=False, base=True)
        self.assertEqual(ruta, chico)

    def test_sin_ninguno_pide_el_normal(self):
        ruta, normal, _ = self._con(small=False, base=False)
        self.assertEqual(ruta, normal)

    def test_variable_manda(self):
        ruta, _, _ = self._con(small=True, base=True, propio="/tmp/otro.bin")
        self.assertEqual(ruta, Path("/tmp/otro.bin"))


if __name__ == "__main__":
    unittest.main()


class PruebasHoraEnOrdenDoble(unittest.TestCase):
    ahora = datetime(2026, 12, 18, 17, 42)

    def test_agrega_la_hora_del_reloj(self):
        r = voz.con_hora_si_la_piden("abre Safari y dime qué hora es",
                                     {"accion": "abrir_app"}, "Listo, ya abrí Safari.", self.ahora)
        self.assertEqual(r, "Listo, ya abrí Safari. " + voz.acciones.decir_hora(self.ahora))

    def test_no_la_repite(self):
        hora = voz.acciones.decir_hora(self.ahora)
        r = voz.con_hora_si_la_piden("qué hora es", {"accion": "decir_hora"}, hora, self.ahora)
        self.assertEqual(r, hora)

    def test_sin_pedir_hora_no_cambia(self):
        r = voz.con_hora_si_la_piden("recuérdame comer a la hora de siempre",
                                     {"accion": "crear_recordatorio"}, "Listo.", self.ahora)
        self.assertEqual(r, "Listo.")

    def test_no_permitida_no_agrega(self):
        r = voz.con_hora_si_la_piden("borra todo y dime qué hora es",
                                     {"accion": "no_permitida"}, "Eso no lo hago.", self.ahora)
        self.assertEqual(r, "Eso no lo hago.")
