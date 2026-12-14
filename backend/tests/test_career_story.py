"""Historia de la carrera: arcos vivos y capítulos a partir del estado de la Bandeja.

python -m backend.tests.test_career_story (con OLLAMA_BASE_URL apuntando a un puerto cerrado).
"""
from __future__ import annotations

import copy

from backend.app import career_story as cs
from backend.app import inbox

GAME = {"offset": 1, "window": "winter", "season": "2017/18", "next": {"offset": 1, "moment": "winter"},
        "nextLabel": "cierre de invierno 2017/18", "edited": {}}


def _state() -> dict:
    st = inbox._empty()
    st["rivals"] = {"clubs": ["Amkar Perm", "FC Ufa"], "season": "2017/18", "at": "2026-01-01T00:00:00"}
    st["events"] = [
        {"id": "ev1", "type": "derby", "typeLabel": "Derbi", "fields": {"rival": "Amkar Perm", "result": "Victoria"},
         "summary": "Victoria en el derbi contra Amkar Perm", "season": "2017/18", "window": "winter", "at": "2026-01-02T00:00:00", "messages": ["m-derby"]},
    ]
    st["messages"] = [
        {"id": "m-derby", "key": "ev:1", "kind": "event", "event": "ev1", "sender": "fans", "senderLabel": "Afición", "subject": "Derbi ganado",
         "status": "answered", "answer": {"label": "Ganaremos también la vuelta", "at": "2026-01-02T01:00:00", "profile": "ambitious", "applied": []},
         "season": "2017/18", "window": "winter", "createdAt": "2026-01-02T00:00:00", "options": []},
        {"id": "m-sign", "key": "move:signing:7:1:winter", "kind": "move_signing", "sender": "press", "speaker": "Una redactora",
         "subject": "Presentación de Q. Promes", "player": {"id": "7", "name": "Q. Promes"}, "mids": ["x"], "status": "pending",
         "season": "2017/18", "window": "winter", "createdAt": "2026-01-03T00:00:00", "options": []},
    ]
    st["promises"] = [
        {"id": "p-derby", "kind": "word", "text": "Ganar el derbi de vuelta contra Amkar Perm", "target": "Amkar Perm",
         "due": {"offset": 1, "moment": "end"}, "extra": {"wkind": "derby_win"}, "status": "open", "createdAt": "2026-01-02T01:00:00",
         "source": {"message": "m-derby", "season": "2017/18", "window": "winter"}},
        {"id": "p-min", "kind": "minutes", "text": "Dar minutos a Q. Promes", "player": {"id": "7", "name": "Q. Promes"},
         "due": {"offset": 1, "moment": "winter"}, "status": "open", "createdAt": "2026-01-03T01:00:00", "source": {}},
    ]
    st["moods"] = {"12": {"id": "12", "name": "I. Descontento", "mood": "wants_out", "label": "Pide salir", "reason": "no juega",
                          "since": "2026-01-03T02:00:00", "season": "2017/18", "window": "winter"}}
    st["chapters"] = [
        {"id": "ch2", "closure": {"offset": 0, "moment": "end"}, "label": "final de temporada 2016/17", "at": "2026-01-01T12:00:00",
         "summary": "2016/17, final de temporada: 6º en Liga Premier de Rusia (previsto 9º). Copas: Copa de Rusia: cuartos. Medidores: Junta 60, Vestuario 55, Afición 62."},
        {"id": "ch1", "closure": {"offset": 0, "moment": "winter"}, "label": "cierre de invierno 2016/17", "at": "2025-12-01T12:00:00",
         "summary": "2016/17, cierre de invierno: 8º en Liga Premier de Rusia. Medidores: Junta 50, Vestuario 50, Afición 50."},
    ]
    st["followedArcs"] = ["rivalry:FC Ufa"]
    st["profile"] = {"calm": 0, "ambitious": 3, "controversial": 0}
    return st


def _patch(state: dict):
    store = {"s": copy.deepcopy(state)}
    old = (cs._now_game, inbox.load, inbox._store)
    cs._now_game = lambda *a: GAME
    inbox.load = lambda *a: copy.deepcopy(store["s"])
    inbox._store = lambda e, t, p, s: store.__setitem__("s", copy.deepcopy(s))
    return store, old


def _unpatch(old) -> None:
    cs._now_game, inbox.load, inbox._store = old


def test_arcos_vivos() -> None:
    store, old = _patch(_state())
    try:
        arcs = {a["id"]: a for a in cs.arcs(17, "X", "p")}
    finally:
        _unpatch(old)
    amkar = arcs["rivalry:Amkar Perm"]
    assert amkar["progressLabel"].startswith("1V 0E 0D") and amkar["status"] == "ongoing"
    assert any(a["kind"] == "event" and a["fields"] == {"rival": "Amkar Perm"} for a in amkar["actions"])
    assert any(a["kind"] == "cancel_promise" and a["promiseId"] == "p-derby" for a in amkar["actions"])
    assert any(m["messageId"] == "m-derby" for m in amkar["milestones"])
    # El seguido sale primero; el fichaje con promesa que vence en el próximo cierre, en riesgo.
    assert cs.arcs.__name__ and list(arcs)[0] == "rivalry:FC Ufa" and arcs["rivalry:FC Ufa"]["followed"]
    promes = arcs["signing:7"]
    assert promes["status"] == "risk" and "dar minutos a Q. Promes" in promes["next"]["text"]
    assert promes["actions"][0] == {"kind": "open_message", "label": "Responder en la Bandeja", "messageId": "m-sign"}
    assert arcs["mood:12"]["status"] == "bad" and "pide salir" in arcs["mood:12"]["title"]
    assert arcs["league"] and arcs["board"]["progress"] == 50 and arcs["profile"]["progress"] == 100
    # Sin rivales elegidos ni movimientos: no se inventan arcos.
    store, old = _patch(inbox._empty())
    try:
        ids = [a["id"] for a in cs.arcs(17, "X", "p")]
    finally:
        _unpatch(old)
    assert ids == ["board"], ids


def test_capitulos_y_cronica() -> None:
    st = _state()
    chs = cs.chapters(17, st)
    assert [c["id"] for c in chs] == ["ch2", "ch1"]
    assert chs[0]["meters"] == {"board": 60, "dressing": 55, "fans": 62} and chs[0]["position"]["pos"] == 6
    assert chs[0]["cups"] == "Copa de Rusia: cuartos"
    cur = cs.current_chapter(17, st, GAME)
    assert cur and cur["current"] and cur["decisions"][0]["messageId"] == "m-derby" and "Victoria" in cur["events"][0]
    store, old = _patch(st)
    try:
        result = cs.narrate(17, "FC Ural Yekaterinburg", "p", "ch2")
        assert result["source"] == "template" and "6º en Liga Premier de Rusia" in result["text"]
        assert store["s"]["chapters"][0]["chronicle"] == result
        # Guardada: no se regenera.
        assert cs.narrate(17, "FC Ural Yekaterinburg", "p", "ch2") == result
        assert cs.follow(17, "X", "p", "league", True)[0] == "league"
        assert "league" not in cs.follow(17, "X", "p", "league", False)
    finally:
        _unpatch(old)


if __name__ == "__main__":
    test_arcos_vivos()
    test_capitulos_y_cronica()
    print("OK: historia de la carrera")
