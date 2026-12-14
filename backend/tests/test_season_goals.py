"""Pruebas sin disco de la renovación de objetivos de la junta y de los rivales al pasar de temporada.

Uso: python -m backend.tests.test_season_goals
"""

from __future__ import annotations

from backend.app.inbox import renew_rivals
from backend.app.season_goals import BOARD_SOURCE, renew_board_goals


def test_renew_board_goals() -> None:
    old = [
        {"id": "a", "text": "Hacer una buena ronda en la copa nacional", "done": True, "season": 2},
        {"id": "b", "text": "Mi reto propio", "done": False, "season": 2},
    ]
    board = [
        {"text": "Terminar en la mitad alta de la liga", "gold": True, "category": "Éxito nacional"},
        {"text": "Hacer una buena ronda en la copa nacional", "category": "Copa"},
    ]
    out, added = renew_board_goals(old, board, 3)
    assert [o["text"] for o in added] == [b["text"] for b in board]
    assert all(o["season"] == 3 and o["source"] == BOARD_SOURCE and not o["done"] for o in added)
    assert added[0]["gold"] is True and added[1]["gold"] is False
    assert out[-2:] == old  # el historial de la temporada 2 no cambia
    again, added2 = renew_board_goals(out, board, 3)  # idempotente
    assert added2 == [] and again == out
    _, added3 = renew_board_goals([{"text": "hacer una buena ronda en la copa nacional ", "season": 3}], board, 3)
    assert [o["text"] for o in added3] == ["Terminar en la mitad alta de la liga"]


def test_renew_rivals() -> None:
    state = {"rivals": {"clubs": ["PFC CSKA Moscow"], "season": "2017/18", "seasonOffset": 1}}
    assert renew_rivals(state, "2018/19", 2) is True
    r = state["rivals"]
    assert r["clubs"] == ["PFC CSKA Moscow"] and r["season"] == "2018/19" and r["seasonOffset"] == 2
    assert r["history"][0] == {"season": "2017/18", "seasonOffset": 1, "clubs": ["PFC CSKA Moscow"]}
    assert renew_rivals(state, "2018/19", 2) is False  # una vez por temporada
    assert renew_rivals({"rivals": {}}, "2018/19", 2) is False  # sin rivales no hay nada que renovar


if __name__ == "__main__":
    test_renew_board_goals()
    test_renew_rivals()
    print("test_season_goals: ok")
