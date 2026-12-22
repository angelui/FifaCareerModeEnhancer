"""Pruebas sin disco de la renovación de objetivos de la junta y de los rivales al pasar de temporada.

Uso: python -m backend.tests.test_season_goals
"""

from __future__ import annotations

from backend.app.inbox import renew_rivals
from backend.app.season_goals import BOARD_SOURCE, align_board_goals, renew_board_goals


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


def test_align_board_goals() -> None:
    wage = "Mantener la masa salarial semanal por debajo de {} €"
    saved = [
        {"id": "a", "text": wage.format("376.200"), "done": True, "season": 3},
        {"id": "b", "text": wage.format("345.510"), "done": False, "season": 2},
        {"id": "c", "text": "Consigue un beneficio de 3M por traspasos", "done": False, "season": 3},
        {"id": "d", "text": "Fichar a 2 jugadores", "done": False, "season": 3},
    ]
    board = [{"text": wage.format("376.915")}, {"text": "Fichar a 3 jugadores"}]
    out = align_board_goals(saved, board, 3)
    assert out[0] == {**saved[0], "text": wage.format("376.915")}  # misma cifra que la junta; conserva la marca
    assert out[1:] == saved[1:]  # historial, objetivos propios y textos sin € no cambian
    assert saved[0]["text"] == wage.format("376.200")  # no modifica lo recibido
    assert align_board_goals(saved, [], 3) == saved  # la junta ya no lo pide: se queda como estaba
    _, added = renew_board_goals(out, board[:1], 3)
    assert added == []  # no se duplica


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
    test_align_board_goals()
    test_renew_rivals()
    print("test_season_goals: ok")
