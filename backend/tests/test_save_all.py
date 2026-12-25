"""Pruebas de «Guardar todo» del Editor (en memoria, no toca data/).

Uso: python -m backend.tests.test_save_all
"""

from __future__ import annotations

from backend.app import overlay


def _payload() -> dict:
    return {"seasonOffset": 0, "log": [], "players": [
        {"id": "1", "name": "Uno", "overall": 70, "potential": 72, "wage": 1000},
        {"id": "2", "name": "Dos", "overall": 60, "potential": 80, "wage": 500},
    ]}


def _error(payload: dict, updates: dict) -> str:
    try:
        overlay.update_players(payload, updates)
    except ValueError as error:
        return str(error)
    raise AssertionError("debía fallar")


def main() -> None:
    payload = _payload()
    overlay.update_players(payload, {"1": {"overall": "74"}, "2": {"wage": "900", "squadStatus": "loan"}})
    one, two = payload["players"]
    assert (one["overall"], one["potential"]) == (74, 74)  # el potencial nunca queda por debajo de la media
    assert (two["wage"], two["squadStatus"], two["overall"]) == (900, "loan", 60)
    assert len(payload["log"]) == 2

    # Una fila mala: el error dice cuál y el historial original (compartido con la caché) no se toca.
    payload = _payload()
    log = payload["log"]
    message = _error(payload, {"1": {"overall": "74"}, "2": {"overall": ""}})
    assert message.startswith("Dos:") and "No se ha guardado nada" in message and log == []
    assert "no está en la plantilla" in _error(_payload(), {"9": {"overall": "1"}})
    assert "No hay cambios" in _error(_payload(), {})


if __name__ == "__main__":
    main()
    print("test_save_all: ok")
