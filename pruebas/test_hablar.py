import io
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modulo_voz import hablar  # noqa: E402
from modulo_voz.hablar import Ventanita, Voz, elegir_voz, leer_voces  # noqa: E402

MUESTRA = """Albert              en_US    # Hello! My name is Albert.
Amélie              fr_CA    # Bonjour, je m’appelle Amélie.
Eddy (Español (España)) es_ES    # ¡Hola! Me llamo Eddy.
Eddy (Español (México)) es_MX    # ¡Hola! Me llamo Eddy.
Grandma (Español (México)) es_MX    # ¡Hola! Me llamo Grandma.
Mónica              es_ES    # ¡Hola! Me llamo Mónica.
Paulina (Español (México)) es_MX    # ¡Hola! Me llamo Paulina.
Rocko (Español (México)) es_MX    # ¡Hola! Me llamo Rocko.
Samantha            en_US    # Hello! My name is Samantha.
"""


class Resultado(object):
    def __init__(self, stdout):
        self.stdout = stdout
        self.returncode = 0


class ProcesoFalso(object):
    def __init__(self, vivo=True):
        self.vivo = vivo
        self.terminado = False
        self.matado = False
        self.stdin = io.BytesIO()

    def poll(self):
        return None if self.vivo else 0

    def terminate(self):
        self.terminado = True
        self.vivo = False

    def kill(self):
        self.matado = True
        self.vivo = False

    def wait(self, timeout=None):
        return 0


class AbrirFalso(object):
    def __init__(self):
        self.llamadas = []
        self.procesos = []

    def __call__(self, comando, **kw):
        self.llamadas.append(comando)
        p = ProcesoFalso()
        self.procesos.append(p)
        return p


def correr_con(salida):
    def correr(comando, **kw):
        return Resultado(salida)
    return correr


class PruebasVoces(unittest.TestCase):
    def setUp(self):
        self._antes = os.environ.pop("MODULO_VOZ_VOZ", None)

    def tearDown(self):
        os.environ.pop("MODULO_VOZ_VOZ", None)
        if self._antes is not None:
            os.environ["MODULO_VOZ_VOZ"] = self._antes

    def test_lee_nombres_con_parentesis(self):
        voces = leer_voces(MUESTRA)
        self.assertIn(("Eddy (Español (México))", "es_MX"), voces)
        self.assertIn(("Mónica", "es_ES"), voces)
        self.assertIn(("Albert", "en_US"), voces)
        self.assertEqual(len(voces), 9)

    def test_prefiere_mexico_y_voz_natural(self):
        v = Voz(correr=correr_con(MUESTRA))
        self.assertEqual(v.voz, "Paulina (Español (México))")

    def test_luego_espana(self):
        solo_es = "\n".join(l for l in MUESTRA.splitlines() if "es_MX" not in l)
        self.assertEqual(elegir_voz(leer_voces(solo_es)), "Mónica")

    def test_cualquier_espanol(self):
        voces = [("Albert", "en_US"), ("Diego", "es_AR")]
        self.assertEqual(elegir_voz(voces), "Diego")

    def test_sin_espanol_usa_default(self):
        v = Voz(correr=correr_con("Albert              en_US    # Hello!\n"))
        self.assertIsNone(v.voz)

    def test_si_say_falla_no_truena(self):
        def correr(comando, **kw):
            raise OSError("no hay say")
        self.assertIsNone(Voz(correr=correr).voz)

    def test_variable_de_entorno(self):
        os.environ["MODULO_VOZ_VOZ"] = "Mónica"
        v = Voz(correr=correr_con(MUESTRA))
        self.assertEqual(v.voz, "Mónica")


class PruebasHablar(unittest.TestCase):
    def test_decir_no_bloquea_y_usa_voz(self):
        abrir = AbrirFalso()
        v = Voz(voz="Paulina", abrir=abrir)
        v.decir("Hola")
        self.assertEqual(abrir.llamadas[0], ["say", "-v", "Paulina", "--", "Hola"])
        self.assertTrue(v.hablando())

    def test_callar_termina_el_proceso(self):
        abrir = AbrirFalso()
        v = Voz(voz="Paulina", abrir=abrir)
        v.decir("Algo largo")
        v.callar()
        self.assertTrue(abrir.procesos[0].terminado)
        self.assertFalse(v.hablando())

    def test_decir_corta_lo_anterior(self):
        abrir = AbrirFalso()
        v = Voz(voz="Paulina", abrir=abrir)
        v.decir("Uno")
        v.decir("Dos")
        self.assertTrue(abrir.procesos[0].terminado)
        self.assertEqual(len(abrir.procesos), 2)

    def test_texto_vacio_no_habla(self):
        abrir = AbrirFalso()
        v = Voz(voz="Paulina", abrir=abrir)
        v.decir("   ")
        self.assertEqual(abrir.llamadas, [])
        v.callar()
        v.esperar()


class PruebasVentanita(unittest.TestCase):
    def test_sin_binario_imprime_en_terminal(self):
        salida = io.StringIO()
        w = Ventanita("/no/existe/ventanita", salida=salida)
        w.iniciar()
        w.estado("escuchando")
        w.mostrar("Abre Safari", "Listo")
        w.cerrar()
        texto = salida.getvalue()
        self.assertIn("Escuchando", texto)
        self.assertIn("Oí: Abre Safari", texto)
        self.assertIn("Listo", texto)

    def test_estado_desconocido_se_ignora(self):
        salida = io.StringIO()
        w = Ventanita("/no/existe/ventanita", salida=salida)
        w.estado("bailando")
        self.assertEqual(salida.getvalue(), "")

    def test_manda_json_al_binario(self):
        abrir = AbrirFalso()
        w = Ventanita(sys.executable, abrir=abrir, salida=io.StringIO())
        w.iniciar()
        w.mostrar("Hola", "Qué tal")
        linea = abrir.procesos[0].stdin.getvalue().decode("utf-8").strip()
        self.assertEqual(json.loads(linea), {"oido": "Hola", "respuesta": "Qué tal"})

    def test_si_el_binario_muere_usa_terminal(self):
        abrir = AbrirFalso()
        salida = io.StringIO()
        w = Ventanita(sys.executable, abrir=abrir, salida=salida)
        w.iniciar()
        abrir.procesos[0].vivo = False
        w.estado("pensando")
        self.assertIn("Pensando", salida.getvalue())

    def test_ruta_por_defecto(self):
        self.assertTrue(hablar.binario_ventanita().endswith(
            os.path.join("mac", "bin", "ventanita")))


if __name__ == "__main__":
    unittest.main()
