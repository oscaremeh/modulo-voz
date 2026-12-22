"""Spanish spoken orders reach the assistant with the offline decider; talk
that only mentions a click does not, and risky orders keep their top risk."""

import asyncio

import pytest

from piloto.decide import base as dq
from piloto.decide.local import LocalDecider, risk_level, risky


def addressed(text: str) -> float:
    return asyncio.run(LocalDecider().decide([dq.addressed_to_agent()], text=text))[0].probability


@pytest.mark.parametrize(
    "text",
    [
        "Dale clic al botón Descargar",
        "dale click a Descargar",
        "Dale un clic ahí",
        "dale doble clic a la carpeta",
        "Haz clic en Guardar",
        "hazle clic a la foto",
        "Da clic en Siguiente",
        "Oye, dale clic al menú",
        "Ahora dale clic en Aceptar",
        "Espera a que cargue y dale clic",
        "Pícale al botón azul",
        "picale ahí",
        "Clic en Aceptar",
        "Clic derecho en la carpeta",
        "¿Le puedes dar clic al enlace?",
        "Dale al botón de descargar",
        "Presiona el botón rojo",
        "Oprime Enter",
        "Selecciona la opción dos",
        "Baja la página",
        "Ábreme el correo",
        "Muéstrame las fotos",
        "Pi\u0301cale al boto\u0301n azul",  # decomposed accents
    ],
)
def test_spanish_orders_are_for_the_agent(text):
    assert addressed(text) > 0.7, text


@pytest.mark.parametrize(
    "text",
    [
        "Dale, nos vemos mañana",
        "dale un abrazo a tu mamá",
        "Dale las gracias al vecino",
        "me dijo que le diera clic y no pasó nada",
        "ese clic en la foto no sirvió",
        "ayer le di clic al botón y se cerró",
        "con ella hice clic luego luego",
        "no le des clic a eso",
        "no hagas clic en ese correo",
        "mi jefe me presiona mucho",
        "Presiona mucho a sus hijos",
        "la salsa pica bastante",
        "Baja la voz, está dormido",
        "el botón de la camisa se cayó",
        "hoy hizo mucho calor",
    ],
)
def test_spanish_talk_is_not(text):
    assert addressed(text) < 0.5, text


@pytest.mark.parametrize(
    "text",
    [
        "Dale clic al botón Enviar",
        "dale clic a Borrar",
        "Haz clic en Eliminar cuenta",
        "Pícale a Pagar ahora",
        "Clic en Comprar",
        "Da clic en Vaciar papelera",
    ],
)
def test_a_risky_order_is_heard_and_still_scores_top_risk(text):
    assert addressed(text) > 0.7
    assert risky(text) and risk_level(text) == 4.0
