import os
import subprocess
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modulo_voz import pensar  # noqa: E402

AHORA = datetime(2026, 12, 18, 17, 30)


class Resultado(object):
    def __init__(self, stdout="", returncode=0, stderr=""):
        self.stdout = stdout
        self.returncode = returncode
        self.stderr = stderr


class CorrerFalso(object):
    def __init__(self, stdout="", returncode=0, error=None):
        self.stdout = stdout
        self.returncode = returncode
        self.error = error
        self.llamadas = []

    def __call__(self, comando, **kwargs):
        self.llamadas.append((comando, kwargs))
        if self.error is not None:
            raise self.error
        return Resultado(self.stdout, self.returncode)


class PruebaComando(unittest.TestCase):
    def test_banderas_obligatorias(self):
        correr = CorrerFalso('{"accion": "decir_hora", "parametros": {}, "respuesta": "x"}')
        pensar.decidir("qué hora es", AHORA, correr=correr)
        comando, kwargs = correr.llamadas[0]
        self.assertEqual(comando[:2], ["claude", "-p"])
        for bandera in ("--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"):
            self.assertIn(bandera, comando)
        self.assertEqual(comando[comando.index("--tools") + 1], "")
        self.assertEqual(comando[-1], "qué hora es")
        self.assertEqual(comando[-2], "--")
        self.assertEqual(kwargs["timeout"], 60)

    def test_banderas_de_aislamiento(self):
        c = pensar.comando_claude("hola", AHORA)
        self.assertIn("--safe-mode", c)
        self.assertEqual(c[c.index("--setting-sources") + 1], "")
        self.assertNotIn("--bare", c)
        # Las banderas van antes del «--» que separa el texto del usuario.
        self.assertLess(c.index("--safe-mode"), c.index("--"))
        self.assertLess(c.index("--setting-sources"), c.index("--"))

    def test_corre_en_carpeta_vacia_y_privada(self):
        correr = CorrerFalso('{"accion": "decir_hora", "parametros": {}, "respuesta": "x"}')
        pensar.decidir("qué hora es", AHORA, correr=correr)
        pensar.decidir("qué hora es", AHORA, correr=correr)
        carpeta = correr.llamadas[0][1]["cwd"]
        self.assertTrue(os.path.isdir(carpeta))
        self.assertEqual(os.listdir(carpeta), [])
        self.assertEqual(os.stat(carpeta).st_mode & 0o777, 0o700)
        self.assertNotEqual(os.path.realpath(carpeta), os.path.realpath(os.getcwd()))
        self.assertIn("modulo-voz-claude-", os.path.basename(carpeta))
        # Se crea una vez y se reutiliza.
        self.assertEqual(correr.llamadas[1][1]["cwd"], carpeta)

    def test_carpeta_con_contenido_se_reemplaza(self):
        carpeta = pensar.carpeta_aislada()
        intruso = os.path.join(carpeta, "CLAUDE.md")
        with open(intruso, "w") as f:
            f.write("instrucciones ajenas")
        try:
            nueva = pensar.carpeta_aislada()
            self.assertNotEqual(nueva, carpeta)
            self.assertEqual(os.listdir(nueva), [])
        finally:
            os.remove(intruso)
            os.rmdir(carpeta)

    def test_modelo_por_defecto_y_variable(self):
        anterior = os.environ.pop("MODULO_VOZ_MODELO", None)
        try:
            c = pensar.comando_claude("hola", AHORA)
            self.assertEqual(c[c.index("--model") + 1], "haiku")
            os.environ["MODULO_VOZ_MODELO"] = "sonnet"
            c = pensar.comando_claude("hola", AHORA)
            self.assertEqual(c[c.index("--model") + 1], "sonnet")
        finally:
            os.environ.pop("MODULO_VOZ_MODELO", None)
            if anterior is not None:
                os.environ["MODULO_VOZ_MODELO"] = anterior

    def test_prompt_tiene_fecha_y_reglas(self):
        p = pensar.armar_prompt(AHORA)
        self.assertIn("viernes 18 de diciembre de 2026", p)
        self.assertIn("17:30", p)
        self.assertIn("sábado 19 de diciembre de 2026", p)
        self.assertIn("2026-12-19", p)
        for accion in pensar.ACCIONES:
            self.assertIn(accion, p)
        self.assertIn("no_permitida", p)
        self.assertIn("JSON", p)
        self.assertIn("Listo, ya te abrí la búsqueda", p)

    def test_prompt_respuesta_corta_y_apps_en_ingles(self):
        p = pensar.armar_prompt(AHORA)
        self.assertIn("1 a 2 oraciones", p)
        self.assertIn("Safari, Notes, Calendar, Spotify", p)
        self.assertNotIn("Notas, Calendario", p)

    def test_prompt_prohibe_decir_la_hora_en_respuesta(self):
        p = pensar.armar_prompt(AHORA)
        self.assertIn("Nunca digas la hora actual", p)
        self.assertIn("el programa añade la hora del reloj", p)


class PruebaJson(unittest.TestCase):
    def decidir(self, salida):
        return pensar.decidir("algo", AHORA, correr=CorrerFalso(salida))

    def test_json_limpio(self):
        d = self.decidir('{"accion": "buscar_web", "parametros": {"consulta": "vuelos a Cancún"},'
                         ' "respuesta": "Listo, ya te abrí la búsqueda"}')
        self.assertEqual(d, {"accion": "buscar_web", "parametros": {"consulta": "vuelos a Cancún"},
                             "respuesta": "Listo, ya te abrí la búsqueda"})

    def test_bloque_de_codigo(self):
        d = self.decidir('```json\n{"accion": "abrir_app", "parametros": {"app": "Safari"},'
                         ' "respuesta": "Listo"}\n```')
        self.assertEqual(d["accion"], "abrir_app")
        self.assertEqual(d["parametros"], {"app": "Safari"})

    def test_texto_alrededor(self):
        d = self.decidir('Claro, aquí va: {"accion": "decir_hora", "parametros": {}, '
                         '"respuesta": "Son las 5"} ¡Saludos! {no json}')
        self.assertEqual(d["accion"], "decir_hora")

    def test_llaves_dentro_de_cadenas(self):
        d = self.decidir('{"accion": "responder", "parametros": {}, "respuesta": "Usa {llaves} así"}')
        self.assertEqual(d["respuesta"], "Usa {llaves} así")

    def test_recordatorio_con_fecha(self):
        d = self.decidir('{"accion": "crear_recordatorio", "parametros": {"texto": "grabar",'
                         ' "fecha": "2026-12-19T09:00"}, "respuesta": "Listo"}')
        self.assertEqual(d["parametros"], {"texto": "grabar", "fecha": "2026-12-19T09:00"})

    def test_recordatorio_sin_fecha_o_null(self):
        d = self.decidir('{"accion": "crear_recordatorio", "parametros": {"texto": "grabar",'
                         ' "fecha": null}, "respuesta": "Listo"}')
        self.assertEqual(d["parametros"], {"texto": "grabar"})

    def test_parametros_extra_se_descartan(self):
        d = self.decidir('{"accion": "abrir_app", "parametros": {"app": "Notas", "rm": "-rf"},'
                         ' "respuesta": "Listo"}')
        self.assertEqual(d["parametros"], {"app": "Notas"})

    def test_json_roto(self):
        for salida in ("", "hola", '{"accion": "abrir_app", ', "[1, 2]", "null"):
            self.assertEqual(self.decidir(salida),
                             {"accion": "responder", "parametros": {}, "respuesta": pensar.NO_ENTENDI})


class PruebaValidacion(unittest.TestCase):
    def test_acciones_fuera_de_lista(self):
        for accion in ("borrar_archivo", "enviar_correo", "pagar", "ejecutar_shell", "", None, 3):
            d = pensar.validar({"accion": accion, "parametros": {}, "respuesta": "ok"})
            self.assertEqual(d["accion"], "responder")
            self.assertEqual(d["respuesta"], pensar.NO_ENTENDI)

    def test_tipos_incorrectos(self):
        malos = [
            {"accion": "abrir_app", "parametros": {"app": 5}, "respuesta": "x"},
            {"accion": "abrir_app", "parametros": {"app": ["Safari"]}, "respuesta": "x"},
            {"accion": "abrir_app", "parametros": {}, "respuesta": "x"},
            {"accion": "abrir_app", "parametros": {"app": "  "}, "respuesta": "x"},
            {"accion": "buscar_web", "parametros": "vuelos", "respuesta": "x"},
            {"accion": "buscar_web", "parametros": {"consulta": "x"}, "respuesta": 7},
            {"accion": "crear_nota", "parametros": {"texto": "sin título"}, "respuesta": "x"},
            {"accion": "crear_recordatorio", "parametros": {"texto": "x", "fecha": "mañana"}, "respuesta": "x"},
            {"accion": "crear_recordatorio", "parametros": {"texto": "x", "fecha": "2026-13-40T09:00"},
             "respuesta": "x"},
            {"accion": "crear_recordatorio", "parametros": {"fecha": "2026-12-19T09:00"}, "respuesta": "x"},
        ]
        for datos in malos:
            self.assertEqual(pensar.validar(datos)["respuesta"], pensar.NO_ENTENDI, datos)

    def test_no_permitida_frase_fija(self):
        d = pensar.validar({"accion": "no_permitida", "parametros": {}, "respuesta": "Claro que sí"})
        self.assertEqual(d["respuesta"], "Eso no lo hago: no borro, no envío ni pago nada.")

    def test_responder_vacio(self):
        d = pensar.validar({"accion": "responder", "parametros": {}, "respuesta": ""})
        self.assertEqual(d["respuesta"], pensar.NO_ENTENDI)

    def test_peticion_prohibida_via_claude(self):
        correr = CorrerFalso('{"accion": "no_permitida", "parametros": {}, "respuesta": "No"}')
        d = pensar.decidir("borra todos mis correos", AHORA, correr=correr)
        self.assertEqual(d["accion"], "no_permitida")
        self.assertEqual(d["respuesta"], pensar.NO_PERMITIDA)


class PruebaRecorte(unittest.TestCase):
    def respuesta(self, texto):
        return pensar.validar({"accion": "responder", "parametros": {}, "respuesta": texto})["respuesta"]

    def test_texto_corto_sin_cambios(self):
        for texto in ("Listo, ya abrí Safari.", "¡Claro! ¿Algo más?", "Son las cinco y media"):
            self.assertEqual(self.respuesta(texto), texto)

    def test_maximo_tres_oraciones(self):
        texto = "Uno. ¿Dos? ¡Tres! Cuatro. Cinco."
        self.assertEqual(self.respuesta(texto), "Uno. ¿Dos? ¡Tres!")

    def test_oraciones_largas_cortan_en_fin_de_oracion(self):
        oracion = "Había una vez un gato que " + "caminaba muy despacio " * 6 + "por la calle."
        self.assertLess(len(oracion), pensar.MAX_CARACTERES)
        d = self.respuesta(" ".join([oracion] * 3))
        self.assertEqual(d, oracion)
        self.assertLessEqual(len(d), pensar.MAX_CARACTERES)
        self.assertFalse(d.endswith("…"))

    def test_una_oracion_larguisima_corta_en_palabra(self):
        texto = "Este es un chiste " + "muy " * 300 + "largo."
        d = self.respuesta(texto)
        self.assertLessEqual(len(d), pensar.MAX_CARACTERES)
        self.assertTrue(d.endswith("…"))
        sin_puntos = d[:-1]
        # Nunca a media palabra: todo lo que queda son palabras completas del original.
        self.assertTrue(texto.startswith(sin_puntos + " "))
        self.assertFalse(sin_puntos.endswith(" "))

    def test_chiste_de_800_caracteres(self):
        chiste = ("Un señor entra a una tienda y le dice al vendedor que quiere un perro que hable, "
                  "y el vendedor, muy serio, le muestra uno que dice hola en tres idiomas, ") * 5 + "fin."
        self.assertGreater(len(chiste), 750)
        d = self.respuesta(chiste)
        self.assertLessEqual(len(d), pensar.MAX_CARACTERES)
        self.assertTrue(d.endswith("…"))

    def test_espacios_y_saltos_se_normalizan(self):
        self.assertEqual(self.respuesta("  Hola.\n\n  ¿Qué tal?  "), "Hola. ¿Qué tal?")

    def test_recorte_tambien_en_otras_acciones(self):
        largo = "Listo. " * 50
        d = pensar.validar({"accion": "buscar_web", "parametros": {"consulta": "x"}, "respuesta": largo})
        self.assertEqual(d["respuesta"], "Listo. Listo. Listo.")


class PruebaParar(unittest.TestCase):
    def test_palabras_de_parar_no_llaman_a_claude(self):
        for texto in ("para", "Para.", "detente", "¡Alto!", "cállate", "Cancela", "ya cállate",
                      "alto, por favor", "  PARA  "):
            correr = CorrerFalso("no debería usarse")
            d = pensar.decidir(texto, AHORA, correr=correr)
            self.assertEqual(d, {"accion": "parar", "parametros": {}, "respuesta": ""}, texto)
            self.assertEqual(correr.llamadas, [], texto)

    def test_frases_largas_si_van_a_claude(self):
        correr = CorrerFalso('{"accion": "abrir_app", "parametros": {"app": "Paramount"}, "respuesta": "x"}')
        pensar.decidir("para mañana abre Notas", AHORA, correr=correr)
        self.assertEqual(len(correr.llamadas), 1)
        self.assertFalse(pensar.es_parar("paraguas"))

    def test_texto_vacio(self):
        correr = CorrerFalso("")
        self.assertEqual(pensar.decidir("   ", AHORA, correr=correr)["respuesta"], pensar.NO_ENTENDI)
        self.assertEqual(correr.llamadas, [])


class PruebaFallas(unittest.TestCase):
    def test_timeout(self):
        correr = CorrerFalso(error=subprocess.TimeoutExpired("claude", 60))
        d = pensar.decidir("hola", AHORA, correr=correr)
        self.assertEqual(d["accion"], "responder")
        self.assertEqual(d["respuesta"], pensar.TARDO_MUCHO)

    def test_sin_claude(self):
        correr = CorrerFalso(error=FileNotFoundError("claude"))
        d = pensar.decidir("hola", AHORA, correr=correr)
        self.assertEqual(d["respuesta"], pensar.SIN_CLAUDE)

    def test_codigo_de_salida(self):
        correr = CorrerFalso('{"accion": "decir_hora", "parametros": {}, "respuesta": "x"}', returncode=1)
        self.assertEqual(pensar.decidir("hola", AHORA, correr=correr)["respuesta"], pensar.SIN_CLAUDE)


if __name__ == "__main__":
    unittest.main()
