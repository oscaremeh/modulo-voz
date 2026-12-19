import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modulo_voz import acciones  # noqa: E402

AHORA = datetime(2026, 12, 18, 9, 5)


class Resultado(object):
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class CorrerFalso(object):
    def __init__(self, returncode=0, stdout="", stderr="", error=None):
        self.resultado = Resultado(returncode, stdout, stderr)
        self.error = error
        self.llamadas = []

    def __call__(self, comando, **kwargs):
        self.llamadas.append(comando)
        if self.error is not None:
            raise self.error
        return self.resultado


def decision(accion, parametros=None, respuesta=""):
    return {"accion": accion, "parametros": parametros or {}, "respuesta": respuesta}


class PruebaSimples(unittest.TestCase):
    def test_hora(self):
        correr = CorrerFalso()
        self.assertTrue(acciones.ejecutar(decision("decir_hora"), AHORA, correr=correr)
                        .startswith("Son las 9:05"))
        self.assertTrue(acciones.decir_hora(datetime(2026, 1, 1, 13, 0)).startswith("Es la 1:00"))
        self.assertTrue(acciones.decir_hora(datetime(2026, 1, 1, 0, 30)).startswith("Son las 12:30"))
        self.assertIn("noche", acciones.decir_hora(datetime(2026, 1, 1, 21, 0)))
        self.assertEqual(correr.llamadas, [])

    def test_responder_parar_no_permitida(self):
        correr = CorrerFalso()
        self.assertEqual(acciones.ejecutar(decision("responder", {}, "Hola"), AHORA, correr=correr), "Hola")
        self.assertEqual(acciones.ejecutar(decision("parar"), AHORA, correr=correr), "")
        self.assertEqual(acciones.ejecutar(decision("no_permitida", {}, "sí lo hago"), AHORA, correr=correr),
                         acciones.NO_PERMITIDA)
        self.assertEqual(correr.llamadas, [])

    def test_acciones_desconocidas(self):
        correr = CorrerFalso()
        for d in (decision("borrar_correos"), decision("enviar", {"a": "x"}), None, "abrir_app",
                  {"accion": "abrir_app", "parametros": "Safari"}):
            self.assertEqual(acciones.ejecutar(d, AHORA, correr=correr), acciones.NO_ENTENDI)
        self.assertEqual(correr.llamadas, [])


class PruebaApps(unittest.TestCase):
    def test_nombres_validos(self):
        for n in ("Safari", "Notas", "Calendario", "Visual Studio Code", "Música", "Pages 2.0", "Hand-Brake"):
            self.assertTrue(acciones.app_valida(n), n)

    def test_nombres_invalidos(self):
        for n in ("", " Safari", "-a", "Safari; rm -rf ~", "../../bin/sh", "a/b", "x" * 41,
                  "Safari\n", "$(whoami)", "Safari'", 5, None):
            self.assertFalse(acciones.app_valida(n), repr(n))

    def test_abrir_app(self):
        correr = CorrerFalso()
        r = acciones.ejecutar(decision("abrir_app", {"app": "Safari"}, "Listo, ya abrí Safari"), AHORA,
                              correr=correr)
        self.assertEqual(r, "Listo, ya abrí Safari")
        self.assertEqual(correr.llamadas, [["open", "-a", "Safari"]])

    def test_abrir_app_invalida_no_ejecuta(self):
        correr = CorrerFalso()
        r = acciones.ejecutar(decision("abrir_app", {"app": "Safari; rm -rf ~"}), AHORA, correr=correr)
        self.assertIn("no me suena", r)
        self.assertEqual(correr.llamadas, [])

    def test_terminal_bloqueada_no_ejecuta(self):
        for app in ("Terminal", "terminal", "TERMINAL", "Editor de Scripts", "editor de scripts", "iTerm",
                    "Acceso a Llaveros", "Atajos", "Visual Studio Code", "Code", "Cursor"):
            correr = CorrerFalso()
            r = acciones.ejecutar(decision("abrir_app", {"app": app}, "Listo"), AHORA, correr=correr)
            self.assertEqual(r, acciones.APP_BLOQUEADA, app)
            self.assertEqual(correr.llamadas, [], app)

    def test_rutas_y_bundle_ids_bloqueados(self):
        for app in ("Terminal.app", "terminal.APP", "com.apple.Terminal", "COM.APPLE.TERMINAL",
                    "/System/Applications/Utilities/Terminal.app", "/Applications/iTerm.app/",
                    "com.googlecode.iterm2", "com.microsoft.VSCode", "dev.warp.Warp-Stable",
                    "Visual Studio Code.app", "Llavero", "Acceso a Llaveros", "Keychain Access",
                    "KeychainAccess", "com.apple.keychainaccess", "Utilidad de Discos", "Disk Utility",
                    "com.apple.DiskUtility", "Monitor de Actividad", "Activity Monitor",
                    "Editor de Scripts", "Script Editor", "com.apple.ScriptEditor2"):
            correr = CorrerFalso()
            r = acciones.ejecutar(decision("abrir_app", {"app": app}, "Listo"), AHORA, correr=correr)
            self.assertEqual(r, acciones.APP_BLOQUEADA, app)
            self.assertEqual(correr.llamadas, [], app)

    def test_apps_permitidas_siguen_abriendo(self):
        casos = (("Safari", "Safari"), ("Notas", "Notes"), ("Notes", "Notes"), ("Calendario", "Calendar"),
                 ("Spotify", "Spotify"), ("Música", "Music"))
        for dicho, real in casos:
            self.assertFalse(acciones.app_bloqueada(dicho), dicho)
            correr = CorrerFalso()
            r = acciones.ejecutar(decision("abrir_app", {"app": dicho}, "Listo"), AHORA, correr=correr)
            self.assertEqual(r, "Listo", dicho)
            self.assertEqual(correr.llamadas, [["open", "-a", real]], dicho)
        for nombre in ("Safari.app", "com.apple.Safari", "Pages 2.0", None, 5):
            self.assertFalse(acciones.app_bloqueada(nombre), repr(nombre))

    def test_nombre_en_espanol_se_traduce(self):
        casos = (("Notas", "Notes"), ("notas", "Notes"), ("Música", "Music"), ("musica", "Music"),
                 ("Configuración", "System Settings"), ("Ajustes del Sistema", "System Settings"),
                 ("Vista Previa", "Preview"), ("Safari", "Safari"))
        for dicho, real in casos:
            correr = CorrerFalso()
            acciones.ejecutar(decision("abrir_app", {"app": dicho}), AHORA, correr=correr)
            self.assertEqual(correr.llamadas, [["open", "-a", real]], dicho)

    def test_app_no_existe(self):
        correr = CorrerFalso(returncode=1, stderr="Unable to find application")
        r = acciones.ejecutar(decision("abrir_app", {"app": "Inventada"}), AHORA, correr=correr)
        self.assertEqual(r, "No encontré la app Inventada.")


class PruebaHoraDelReloj(unittest.TestCase):
    """La hora siempre sale del reloj, nunca de la respuesta de Claude."""

    TARDE = datetime(2026, 12, 18, 17, 42)
    HORA = "Son las 5:42 de la tarde."

    def ejecutar(self, accion, parametros, respuesta):
        return acciones.ejecutar(decision(accion, parametros, respuesta), self.TARDE, correr=CorrerFalso())

    def test_orden_doble_usa_el_reloj(self):
        r = self.ejecutar("abrir_app", {"app": "Safari"}, "Listo, son las 3:10")
        self.assertEqual(r, "Listo. " + self.HORA)
        self.assertNotIn("3:10", r)

    def test_varias_formas_de_decir_la_hora(self):
        casos = (
            ("Listo, ya abrí Safari y son las 3:10.", "Listo, ya abrí Safari. "),
            ("Son las 3:10 y ya abrí Safari.", "Ya abrí Safari. "),
            ("Abrí Safari. Ahora son las 15:20 hrs.", "Abrí Safari. "),
            ("Listo, la hora es 3:10 de la tarde.", "Listo. "),
            ("Es la una en punto, ya abrí Safari.", "Ya abrí Safari. "),
            ("Listo, son las tres y cuarto de la tarde.", "Listo. "),
            ("Listo, ya son las 10 p.m.", "Listo. "),
        )
        for respuesta, inicio in casos:
            r = self.ejecutar("abrir_app", {"app": "Safari"}, respuesta)
            self.assertEqual(r, inicio + self.HORA, respuesta)

    def test_solo_hora_usa_frase_por_defecto(self):
        r = self.ejecutar("abrir_app", {"app": "Safari"}, "Son las 3")
        self.assertEqual(r, "Listo, ya la abrí. " + self.HORA)
        self.assertEqual(self.ejecutar("responder", {}, "Son las 3:10."), self.HORA)

    def test_otras_acciones_tambien(self):
        r = self.ejecutar("buscar_web", {"consulta": "clima"}, "Listo, ya te abrí la búsqueda, son las 9:00.")
        self.assertEqual(r, "Listo, ya te abrí la búsqueda. " + self.HORA)
        r = self.ejecutar("crear_nota", {"texto": "leche"}, "Guardé la nota. Es la 1:15.")
        self.assertEqual(r, "Guardé la nota. " + self.HORA)

    def test_hora_de_recordatorio_no_se_toca(self):
        for respuesta in ("Listo, te lo recuerdo mañana a las 9", "Te lo recuerdo a las 3:10 de la tarde.",
                          "Listo, quedó para el viernes a las 15:20."):
            r = self.ejecutar("crear_recordatorio", {"texto": "x", "fecha": "2026-12-19T09:00"}, respuesta)
            self.assertEqual(r, respuesta)

    def test_sin_hora_queda_igual(self):
        for respuesta in ("Listo, ya abrí Safari", "Esa es la mejor opción.", "Son muchas cosas."):
            self.assertEqual(self.ejecutar("abrir_app", {"app": "Safari"}, respuesta), respuesta)
        self.assertEqual(self.ejecutar("responder", {}, "Esa es la mejor opción."), "Esa es la mejor opción.")


class PruebaWeb(unittest.TestCase):
    def test_busqueda_en_safari(self):
        correr = CorrerFalso()
        r = acciones.ejecutar(decision("buscar_web", {"consulta": "vuelos a Cancún & hotel"}), AHORA,
                              correr=correr)
        self.assertEqual(r, "Listo, ya te abrí la búsqueda.")
        self.assertEqual(correr.llamadas, [[
            "open", "-a", "Safari",
            "https://www.google.com/search?q=vuelos+a+Canc%C3%BAn+%26+hotel"]])


class PruebaAppleScript(unittest.TestCase):
    MALICIOSO = 'x" & (do shell script "rm -rf ~") & "'

    def revisar_osascript(self, comando, texto_usuario):
        self.assertEqual(comando[0], "osascript")
        self.assertEqual(comando[1], "-e")
        script = comando[2]
        self.assertIn("on run argv", script)
        self.assertNotIn(texto_usuario, script)
        self.assertNotIn("do shell script", script)
        self.assertEqual(comando[3], "--")
        self.assertTrue(any(texto_usuario in a for a in comando[4:]))

    def test_nota(self):
        correr = CorrerFalso()
        r = acciones.ejecutar(decision("crear_nota", {"titulo": self.MALICIOSO, "texto": "a < b\nlínea 2"}),
                              AHORA, correr=correr)
        self.assertEqual(r, "Listo, ya guardé la nota.")
        comando = correr.llamadas[0]
        self.revisar_osascript(comando, self.MALICIOSO)
        self.assertEqual(comando[2], acciones.SCRIPT_NOTA)
        self.assertEqual(comando[4], self.MALICIOSO)
        self.assertIn("a &lt; b<br>línea 2", comando[5])

    def test_recordatorio_con_fecha(self):
        correr = CorrerFalso(stdout="x-apple-reminder://ABC")
        r = acciones.ejecutar(decision("crear_recordatorio",
                                       {"texto": self.MALICIOSO, "fecha": "2026-12-19T09:00"},
                                       "Listo, te lo recuerdo mañana a las 9"), AHORA, correr=correr)
        self.assertEqual(r, "Listo, te lo recuerdo mañana a las 9")
        comando = correr.llamadas[0]
        self.revisar_osascript(comando, self.MALICIOSO)
        self.assertEqual(comando[2], acciones.SCRIPT_RECORDATORIO)
        self.assertEqual(comando[4:], [self.MALICIOSO, "2026", "12", "19", "9", "0"])

    def test_recordatorio_sin_fecha(self):
        correr = CorrerFalso()
        acciones.ejecutar(decision("crear_recordatorio", {"texto": "grabar"}), AHORA, correr=correr)
        self.assertEqual(correr.llamadas[0][3:], ["--", "grabar"])

    def test_partes_fecha(self):
        self.assertEqual(acciones.partes_fecha("2027-02-28T23:59"), ["2027", "2", "28", "23", "59"])
        self.assertEqual(acciones.partes_fecha("2026-01-05T00:07"), ["2026", "1", "5", "0", "7"])
        with self.assertRaises(ValueError):
            acciones.partes_fecha("19/12/2026 9:00")

    def test_fecha_invalida_no_ejecuta(self):
        correr = CorrerFalso()
        r = acciones.ejecutar(decision("crear_recordatorio", {"texto": "x", "fecha": "mañana"}), AHORA,
                              correr=correr)
        self.assertIn("fecha", r)
        self.assertEqual(correr.llamadas, [])

    def test_scripts_sin_interpolacion(self):
        for script in (acciones.SCRIPT_NOTA, acciones.SCRIPT_RECORDATORIO):
            self.assertIn("on run argv", script)
            self.assertNotIn("%s", script)
            self.assertNotIn("{}", script)


class PruebaErrores(unittest.TestCase):
    def test_sin_permiso(self):
        correr = CorrerFalso(returncode=1, stderr="execution error: Not authorized to send Apple events "
                                                  "to Reminders. (-1743)")
        r = acciones.ejecutar(decision("crear_recordatorio", {"texto": "x"}), AHORA, correr=correr)
        self.assertIn("permiso", r)
        self.assertIn("Recordatorios", r)

    def test_error_generico(self):
        correr = CorrerFalso(returncode=1, stderr="otro error")
        r = acciones.ejecutar(decision("crear_nota", {"titulo": "x"}), AHORA, correr=correr)
        self.assertEqual(r, "No pude crear la nota en Notas.")

    def test_error_generico_recordatorio(self):
        correr = CorrerFalso(returncode=1, stderr="otro error")
        r = acciones.ejecutar(decision("crear_recordatorio", {"texto": "x"}), AHORA, correr=correr)
        self.assertEqual(r, "No pude crear el recordatorio.")

    def test_sin_permiso_notas(self):
        correr = CorrerFalso(returncode=1, stderr="Not authorized to send Apple events to Notes. (-1743)")
        r = acciones.ejecutar(decision("crear_nota", {"titulo": "x"}), AHORA, correr=correr)
        self.assertIn("permiso", r)
        self.assertIn("Notas", r)

    def test_timeout_y_excepciones_no_truenan(self):
        for error in (subprocess.TimeoutExpired("osascript", 30), OSError("sin osascript"), RuntimeError("x")):
            correr = CorrerFalso(error=error)
            r = acciones.ejecutar(decision("crear_recordatorio", {"texto": "x"}), AHORA, correr=correr)
            self.assertIsInstance(r, str)
            self.assertTrue(r)


class PruebaOpcionesOsascript(unittest.TestCase):
    """Un argumento que empieza con "-e" no debe volverse código AppleScript."""
    INYECCION = '-eproperty p : (do shell script "echo PWN > /tmp/no_debe_existir.txt")'

    def test_guiones_antes_de_los_argumentos(self):
        comando = acciones.comando_osascript("on run argv\nend run", ["-ex", "y"])
        self.assertEqual(comando, ["osascript", "-e", "on run argv\nend run", "--", "-ex", "y"])

    def test_nota_con_titulo_que_parece_opcion(self):
        correr = CorrerFalso()
        acciones.ejecutar(decision("crear_nota", {"titulo": self.INYECCION, "texto": "hola"}), AHORA,
                          correr=correr)
        comando = correr.llamadas[0]
        self.assertEqual(comando[:4], ["osascript", "-e", acciones.SCRIPT_NOTA, "--"])
        self.assertEqual(comando[4], self.INYECCION)
        self.assertEqual(comando.index("--"), 3)

    def test_recordatorio_con_texto_que_parece_opcion(self):
        correr = CorrerFalso()
        acciones.ejecutar(decision("crear_recordatorio", {"texto": self.INYECCION}), AHORA, correr=correr)
        comando = correr.llamadas[0]
        self.assertEqual(comando, ["osascript", "-e", acciones.SCRIPT_RECORDATORIO, "--", self.INYECCION])

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("osascript"), "requiere osascript (macOS)")
    def test_osascript_real_no_ejecuta_el_argumento(self):
        carpeta = tempfile.mkdtemp()
        try:
            archivo = os.path.join(carpeta, "pwn.txt")
            malicioso = '-eproperty p : (do shell script "echo PWN > %s")' % archivo
            comando = acciones.comando_osascript("on run argv\nreturn item 1 of argv\nend run", [malicioso])
            r = subprocess.run(comando, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), malicioso)
            self.assertFalse(os.path.exists(archivo))
        finally:
            shutil.rmtree(carpeta, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
