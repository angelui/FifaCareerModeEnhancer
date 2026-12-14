"""Momento del cierre que se guarda desde el Editor sin cambiar de ventana.

Ejecutar desde la raíz del proyecto:  python -m backend.tests.test_checkpoint_moment   (o con pytest)
No toca disco: sustituye la lectura de la ruta de la temporada.
"""
from backend.app import main as m


def _with_path(winter_closed: list[int]):
    original = m.season_path.load
    m.season_path.load = lambda e, t, p: {"marks": {}, "winterClosed": list(winter_closed), "hidden": False}
    return original


def test_momento_del_cierre() -> None:
    original = _with_path([])
    try:
        # Verano: lo que se apunta es el final de la temporada anterior (como antes).
        assert m._checkpoint_moment(17, "FC Ural Yekaterinburg", "x", {"seasonOffset": 2, "window": "summer"}) == "end"
        # Invierno abierto y sin cerrar en la ruta: cierre de mitad de temporada.
        assert m._checkpoint_moment(17, "FC Ural Yekaterinburg", "x", {"seasonOffset": 2, "window": "winter"}) == "winter"
        # Invierno cerrado en la ruta (fase «final»): la ventana sigue en invierno, pero es el cierre final.
        m.season_path.load = lambda e, t, p: {"marks": {}, "winterClosed": [2], "hidden": False}
        assert m._checkpoint_moment(17, "FC Ural Yekaterinburg", "x", {"seasonOffset": 2, "window": "winter"}) == "end"
        # El invierno cerrado de otra temporada no cuenta.
        assert m._checkpoint_moment(17, "FC Ural Yekaterinburg", "x", {"seasonOffset": 3, "window": "winter"}) == "winter"
        # Si la ruta no se puede leer, se queda en mitad de temporada.
        def broken(e, t, p):
            raise OSError("sin ruta")
        m.season_path.load = broken
        assert m._checkpoint_moment(17, "FC Ural Yekaterinburg", "x", {"seasonOffset": 2, "window": "winter"}) == "winter"
    finally:
        m.season_path.load = original


if __name__ == "__main__":
    test_momento_del_cierre()
    print("OK: momento del cierre")
