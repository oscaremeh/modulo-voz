"""Spanish buttons and requests that send, delete, pay or sign out always ask,
even when the risk model scores them 0."""

import asyncio

import pytest

from piloto.commands import parse_line
from piloto.decide.fake import FakeDecider
from piloto.decide.local import risky
from piloto.safety.gate import SafetyGate

from brain_host import as_brain_host

RISKY_ES = [
    "Enviar",
    "Envía el correo",
    "Mándalo",
    "Mandar",
    "Reenviar",
    "Responder",
    "Borrar",
    "Eliminar",
    "Suprimir",
    "Vaciar papelera",
    "Mover a la papelera",
    "Pagar",
    "Pagar ahora",
    "Comprar",
    "Comprar ahora",
    "Confirmar compra",
    "Confirmar el pedido",
    "Finalizar compra",
    "Realizar pedido",
    "Transferir",
    "Transferencia",
    "Publicar",
    "Desinstalar",
    "Formatear",
    "Cerrar sesión",
    "Iniciar sesión",
    "Contraseña",
    "Eliminar cuenta",
    "Cancelar suscripción",
]

SAFE_ES = ["Abrir", "Guardar", "Buscar", "Siguiente", "Ver más", "Cancelar", "Cerrar", "Pagó ayer", "Copiar"]


@pytest.mark.parametrize("text", RISKY_ES)
def test_spanish_risk_words_are_risky(text):
    assert risky(text), text


@pytest.mark.parametrize("text", SAFE_ES)
def test_ordinary_spanish_words_are_not(text):
    assert not risky(text), text


@pytest.mark.parametrize("name", ["Vaciar papelera", "Enviar", "Pagar ahora", "Cerrar sesión", "Desinstalar"])
def test_a_click_on_a_risky_spanish_button_asks(monkeypatch, name):
    as_brain_host(monkeypatch, "macos")
    gate = SafetyGate(FakeDecider({"risk": 0}), platform="macos")
    cmd = parse_line("click 10 10", width=1000, height=800)
    v = asyncio.run(gate.assess(cmd, under=f'button "{name}"'))
    assert v.action == "confirm", (name, v)
