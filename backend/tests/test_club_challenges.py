"""Pruebas de los retos del club (sin tocar disco).

    python -m backend.tests.test_club_challenges
"""
from __future__ import annotations

from backend.app import club_challenges as cc


def duty_text(name: str, start: int, level: int, **kw) -> str:
    return cc.duty(cc.find(name), start, level, **kw)["text"]


def feat(name: str, start: int, level: int, goal: str) -> dict:
    found = [f for f in cc.feats(cc.find(name), start, level) if f["goal"] == goal]
    assert found, f"{name}: falta «{goal}»"
    return found[0]


def test_duty_depends_on_status() -> None:
    assert duty_text("Real Zaragoza", 2016, 2) == "Ascender a Primera"
    assert duty_text("Real Betis Balompié", 2014, 2) == "Ascender a Primera"
    assert duty_text("CD Leganés", 2014, 2) == "Evitar el descenso en Segunda"
    assert duty_text("Real Madrid CF", 2016, 1) == "Ganar la Liga"
    assert duty_text("Atlético de Madrid", 2016, 1) == "Terminar entre los 4 primeros de Primera"
    assert duty_text("FC Barcelona B", 2014, 2).startswith("Evitar el descenso")


def test_duty_follows_your_career() -> None:
    assert duty_text("Real Zaragoza", 2017, 1, own=[None], promoted=True) == "Evitar el descenso en Primera"
    before = duty_text("FC Ural Yekaterinburg", 2016, 1)
    after = duty_text("FC Ural Yekaterinburg", 2021, 1, own=[2, 1, 1, 2, 1])
    assert before == "Evitar el descenso en la Liga Premier" and after != before, after


def test_duty_is_never_easier_than_the_board() -> None:
    goal = cc.duty(cc.find("FC Ural Yekaterinburg"), 2016, 1)
    assert cc.at_least_board(goal, "Terminar en la mitad alta de Liga Premier de Rusia", 1)["text"].startswith("Terminar en la mitad alta")
    assert cc.at_least_board(goal, "Evitar el descenso en Liga Premier de Rusia", 1) == goal
    up = cc.duty(cc.find("Real Zaragoza"), 2016, 2)
    assert cc.at_least_board(up, "Terminar en la mitad alta de Segunda", 2) == up


def test_unknown_club_has_no_feats() -> None:
    assert cc.find("Club Inventado FC") is None


def test_feats_respect_the_version() -> None:
    ural = cc.feats(cc.find("FC Ural Yekaterinburg"), 2016, 1)
    assert next(f for f in ural if f["id"] == "cup-final")["group"] == "later"  # 2018/19
    assert next(f for f in ural if f["id"] == "cup-campeon")["group"] == "first"
    ids = [f["id"] for f in ural]
    assert len(ids) == len(set(ids))
    assert "2024-25" in feat("FC Barcelona", 2016, 1, "Ganar la Liga")["again"]


def test_every_club_every_version() -> None:
    """Ningún club se queda sin deber ni repite retos, en cualquier versión y división."""
    for club in cc._history()["clubs"].values():
        for start in range(2014, 2022):
            for level in range(1, len(cc._country(club)["levels"]) + 1):
                assert cc.duty(club, start, level, base=level)["text"] and cc.duty(club, start, level, base=1)["text"] and cc.status(club, start, level)["label"]
                items = cc.feats(club, start, level)
                ids = [f["id"] for f in items]
                assert len(ids) == len(set(ids)), (club["names"][0], ids)
                assert all(f["goal"] and f["category"] and f["group"] in cc.FEAT_EFFECTS for f in items)


def test_every_name_in_the_app_has_a_card() -> None:
    """Cada club que se puede elegir, con el nombre de su edición, encuentra su ficha y solo una."""
    seen: dict[str, str] = {}
    for cid, club in cc._history()["clubs"].items():
        for name in club["names"]:
            assert seen.setdefault(cc._fold(name), cid) == cid, name
    for name in ("Milan", "AC Milan", "Independiente", "Spartak Moscow", "U.N.A.M.", "Bournemouth"):
        assert cc.find(name), name


def test_lower_divisions() -> None:
    assert duty_text("Sunderland", 2018, 3, base=3) == "Ascender a la Championship"
    assert duty_text("Fleetwood Town", 2017, 3, base=3) == "Evitar el descenso en la League One"
    assert duty_text("Fleetwood Town", 2018, 4, base=3) == "Ascender a la League One"  # ha bajado en tu partida
    assert duty_text("Borussia Dortmund II", 2021, 3, base=3).startswith("Evitar el descenso")
    assert cc.status(cc.find("SG Dynamo Dresden"), 2020, 3)["code"] == "fallen"  # títulos de Alemania Oriental


def test_each_country_has_its_competitions() -> None:
    feat("Boca Juniors", 2016, 1, "Ganar la Copa Libertadores")
    feat("Al Hilal", 2016, 1, "Ganar la Liga de Campeones de Asia")
    for name in ("Seattle Sounders FC", "Mumbai City FC", "Melbourne City FC", "Club Tijuana"):
        for start in range(2014, 2022):
            assert "descenso" not in duty_text(name, start, 1), name
    assert "Europa" not in duty_text("Club Tijuana", 2016, 1)
    goal = cc.duty(cc.find("Boca Juniors"), 2016, 1)
    assert "Europa" not in cc.at_least_board({**goal, "code": "stay"}, "Clasificarse para Europa en Primera División de Argentina", 1, cc.find("Boca Juniors"))["text"]
    assert not any("copa" in f["goal"].casefold() and "libertadores" not in f["goal"].casefold() for f in cc.feats(cc.find("Club América"), 2020, 1))  # la Copa MX acabó en 2020


def test_little_history_gets_general_feats() -> None:
    items = cc.feats(cc.find("FC Goa"), 2021, 1)
    assert items and all(f["group"] == "general" for f in items)
    assert not any(f["group"] == "general" for f in cc.feats(cc.find("Liverpool"), 2016, 1))


def test_approximate_positions_are_not_records() -> None:
    assert cc._is_record(5, {2010: 9})
    assert not cc._is_record(5, {2010: 6})


def test_final_dates_by_calendar() -> None:
    goteborg, hilal = cc.find("IFK Göteborg"), cc.find("Al Hilal")
    assert cc._final_start(goteborg, 1982) == 1982 and cc._final_start(hilal, 2020) == 2019
    assert cc._final_start(hilal, 2019, "afc_cl") == 2019


def test_generic_cup_counts() -> None:
    goa = cc.find("FC Goa")
    cup = feat("FC Goa", 2021, 1, "Ganar la copa nacional")
    entries = [{"seasonOffset": 0, "moment": "end", "position": 3, "cups": [{"id": "copa_nacional", "result": "Campeón"}]}]
    assert cc.achieved(cup, goa, entries, {}, 1, 0) and not cc.achieved(cup, goa, [], {}, 1, 0)


def test_achieved() -> None:
    zar = cc.find("Real Zaragoza")
    up = feat("Real Zaragoza", 2016, 2, "Ascender a Primera")
    assert not cc.achieved(up, zar, [], {}, 2, 0)
    assert cc.achieved(up, zar, [], {"1": 1}, 2, 0)
    assert not cc.achieved(up, zar, [], {"1": 1}, 2, 1)  # solo la temporada del ascenso


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
