"""Revisión de mercado entre ventanas (octubre y marzo).

Ejecutar desde la raíz del proyecto:  python -m backend.tests.test_market_review   (o con pytest)
No toca disco: construye la partida en memoria y llama a las funciones de `overlay`,
`market_review`, `season_path` e `inbox` con estados sueltos.
"""
import copy

from backend.app import data, inbox, market_review, overlay, season_path

EDITION, TEAM = 17, "FC Ural Yekaterinburg"
START = 2016


def _squad() -> dict:
    """Plantilla de 24 jugadores con edades, medias y contratos variados."""
    players = []
    for i in range(24):
        age = 17 + (i * 7) % 20  # de 17 a 36 años
        ovr = 55 + (i * 5) % 25
        pot = ovr + max(0, 25 - age) // 2
        players.append({
            "id": str(1000 + i), "name": f"Jugador {i}", "age": age, "overall": ovr, "potential": pot,
            "value": data._estimate_value(ovr, age, pot), "wage": 5000 + 700 * i,
            "releaseClause": data._estimate_value(ovr, age, pot) * 2 if i % 3 == 0 else 0,
            "contract": str(START + 1 + i % 4), "positions": "CM",
        })
    return {"edition": EDITION, "team": TEAM, "profile": "zz", "seasonOffset": 0, "window": "summer",
            "players": players, "movements": [], "log": []}


def _by_id(payload: dict) -> dict:
    return {p["id"]: p for p in payload["players"]}


def test_pasar_directo_o_por_octubre_invierno_y_marzo_da_lo_mismo() -> None:
    """Misma temporada nueva sin revisión o pasando por octubre, invierno (auto) y marzo."""
    direct = _squad()
    stepped = copy.deepcopy(direct)

    overlay.advance_season(direct, START, data._estimate_value, short_renewal_age=None)

    overlay.run_review(stepped)  # octubre
    overlay.open_winter(stepped, START, data._estimate_value, "auto")
    overlay.run_review(stepped)  # marzo
    overlay.advance_season(stepped, START, data._estimate_value, short_renewal_age=None)

    a, b = _by_id(direct), _by_id(stepped)
    assert a.keys() == b.keys(), "quién se queda, se va o se retira no puede cambiar"
    for pid, p in a.items():
        q = b[pid]
        assert (p["overall"], p["age"], p["contract"], p["wage"]) == (q["overall"], q["age"], q["contract"], q["wage"]), pid
        assert abs(p["potential"] - q["potential"]) <= 1, pid
        # El valor se reescala dos veces con redondeo a 1.000: como mucho unos cientos de euros por paso.
        assert abs(p["value"] - q["value"]) <= max(3000, 0.01 * p["value"]), (pid, p["value"], q["value"])
    assert direct["seasonOffset"] == stepped["seasonOffset"] == 1
    assert direct["window"] == stepped["window"] == "summer"
    assert set(direct["released"]) == set(stepped["released"])
    # Las marcas de la revisión no cambian el cierre de la temporada.
    assert set(stepped["reviews"]) == {"0:oct", "0:mar"} and not direct.get("reviews")


def test_la_revision_no_toca_medias_ni_ventana_ni_contadores() -> None:
    payload = _squad()
    overlay.open_winter(payload, START, data._estimate_value, "none")
    payload["lastAdvance"] = {"season": "x"}
    before = copy.deepcopy(payload)
    overlay.run_review(payload)
    for key in ("players", "window", "winterStart", "lastWinter", "lastAdvance", "seasonOffset", "movements"):
        assert payload.get(key) == before.get(key), key
    assert set(payload["reviews"]) == {"0:mar"}


def test_una_vez_por_periodo_y_repetible_a_mano() -> None:
    payload = _squad()
    first = overlay.run_review(payload)
    assert overlay.review_done(payload) and overlay.outside_window(payload)
    try:
        overlay.run_review(payload)
        raise AssertionError("la segunda revisión del periodo debería fallar")
    except ValueError:
        pass
    again = overlay.run_review(payload, repeat=True)
    assert again["runs"] == 2 and again["at"] == first["at"]
    assert list(payload["reviews"]) == ["0:oct"]
    # Al abrir el invierno es otro periodo: la revisión de octubre no vale para marzo.
    overlay.open_winter(payload, START, data._estimate_value, "none")
    assert not overlay.review_done(payload) and not overlay.outside_window(payload)
    assert overlay.review_status(payload)["slot"] == "mar"


def test_partidas_antiguas_siguen_funcionando() -> None:
    old = {"seasonOffset": 3, "window": "winter", "players": []}
    status = overlay.review_status(old)
    assert status["done"] is False and status["autoProgression"] is True and status["key"] == "3:mar"
    assert overlay.review_status(None)["key"] == "0:oct"
    assert overlay.auto_progression(None) is True


def test_los_movimientos_cuentan_en_su_ventana() -> None:
    payload = _squad()
    overlay.run_review(payload)  # octubre: sigue siendo la ventana de verano
    overlay._movement(payload, "signing", {"id": "9", "name": "Libre"}, 0)
    overlay.open_winter(payload, START, data._estimate_value, "none")
    overlay.run_review(payload)  # marzo
    overlay._movement(payload, "sale", {"id": "1000", "name": "Jugador 0"}, 500_000)
    by = overlay.season_movements(payload)["byWindow"]
    assert [m["name"] for m in by["summer"]["arrivals"]] == ["Libre"]
    assert [m["name"] for m in by["winter"]["departures"]] == ["Jugador 0"]
    assert {m["window"] for m in payload["movements"]} == {"summer", "winter"}  # no existe una ventana «entre medias»


def test_progresion_automatica_desactivada() -> None:
    off = _squad()
    overlay.set_auto_progression(off, False)
    original = {p["id"]: p["overall"] for p in off["players"]}
    summary = overlay.open_winter(off, START, data._estimate_value, "auto")
    assert summary["mode"] == "none" and {p["id"]: p["overall"] for p in off["players"]} == original
    overlay.advance_season(off, START, data._estimate_value)
    assert all(p["overall"] == original[p["id"]] for p in off["players"]), "las medias no se mueven"
    assert all(not p.get("winterDelta") for p in off["players"])


def _ctx(payload: dict, risk: dict | None = None) -> dict:
    return {"game": {"season": "2016/17", "seasonOffset": int(payload["seasonOffset"]), "window": overlay.current_window(payload)},
            "_edited": payload, "rules": {"risk": risk or {}}}


def test_bandeja_aviso_de_mitad_de_periodo() -> None:
    payload = _squad()
    state = inbox._empty()
    assert inbox._trigger_review(state, _ctx(payload), EDITION) == [], "sin revisión no hay aviso"
    overlay.run_review(payload)
    risk = {"failing": [{"id": "plantilla", "title": "Plantilla corta", "text": "x"}], "atRisk": []}
    msgs = inbox._trigger_review(state, _ctx(payload, risk), EDITION)
    assert len(msgs) == 1 and msgs[0]["kind"] == "review" and msgs[0]["key"] == "review:0:oct"
    assert len(msgs[0]["options"]) == 3 and not any(e.get("t") == "promise" for o in msgs[0]["options"] for e in o["effects"])
    assert any("Plantilla corta" in f for f in msgs[0]["facts"])
    assert inbox._push(state, msgs[0]) is True
    assert inbox._trigger_review(state, _ctx(payload), EDITION) == [], "una sola vez por periodo"
    # No usa un `moment` nuevo: caduca con el cierre de su tramo como el resto de sucesos de momento.
    assert inbox._is_moment_message(msgs[0])
    assert inbox._closure_label(EDITION, {"offset": 0, "moment": "winter"})  # los cierres siguen siendo winter/end


def test_promesas_siguen_pendientes_y_avisan_si_vencen() -> None:
    payload = _squad()
    sell = {"id": "p1", "kind": "sell", "status": "open", "text": "Vender a X", "due": {"offset": 0, "moment": "winter"}}
    info = market_review.due_info(sell, payload)
    assert info["pendingUntil"] == "Pendiente hasta el mercado de invierno" and info["nearDue"] is False
    overlay.run_review(payload)
    assert market_review.due_info(sell, payload)["nearDue"] is True
    end = {**sell, "due": {"offset": 0, "moment": "end"}}
    assert market_review.due_info(end, payload)["nearDue"] is False
    assert market_review.due_info(end, payload)["pendingUntil"] == "Pendiente hasta el mercado de verano"
    assert sell["status"] == "open", "la revisión no cumple ni incumple promesas"


def test_antes_ahora_de_la_preseleccion() -> None:
    before = market_review.snapshot([{"id": "7", "value": 1_000_000, "wage": 9000, "overall": 70, "club": "A", "contract": "2018"}])
    now = {"id": "7", "value": 1_400_000, "wage": 9000, "overall": 70, "club": "B", "contract": "2018", "inMySquad": False}
    change = market_review.compare(before["7"], now)
    assert {f["label"] for f in change["fields"]} == {"Valor", "Club"}
    assert market_review.compare(before["7"], {**now, "value": 1_000_000, "club": "A"}) is None
    assert market_review.compare(None, now) is None
    payload = {"shortlistRef": {"label": "Antes del mercado de invierno", "players": before}}
    assert market_review.shortlist_changes(payload, [now])[0]["since"] == "Antes del mercado de invierno"


def test_ruta_de_la_temporada_con_la_revision() -> None:
    for phase in ("summer", "winter"):
        ids = [m["id"] for m in season_path.MILESTONES[phase]]
        assert ids[-1].endswith(".close") and f"{phase}.review" in ids
    view = season_path.view(data={"marks": {}, "winterClosed": []}, season="2016/17", offset=0, window="summer", facts={"review": True})
    assert next(m for m in view["milestones"] if m["id"] == "summer.review")["status"] == "done"


if __name__ == "__main__":
    test_pasar_directo_o_por_octubre_invierno_y_marzo_da_lo_mismo()
    test_la_revision_no_toca_medias_ni_ventana_ni_contadores()
    test_una_vez_por_periodo_y_repetible_a_mano()
    test_partidas_antiguas_siguen_funcionando()
    test_los_movimientos_cuentan_en_su_ventana()
    test_progresion_automatica_desactivada()
    test_bandeja_aviso_de_mitad_de_periodo()
    test_promesas_siguen_pendientes_y_avisan_si_vencen()
    test_antes_ahora_de_la_preseleccion()
    test_ruta_de_la_temporada_con_la_revision()
    print("OK: revisión de mercado entre ventanas")
