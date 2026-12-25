"""Catálogo de competiciones por país: liga, copas nacionales y competiciones continentales.

Nombres oficiales de la época de cada temporada (FIFA 15 = 2014/15 … FIFA 22 = 2021/22),
incluido el nombre comercial cuando era el oficial de la competición (p. ej. «LaLiga Santander»).
Los países sin entrada usan «Copa nacional» genérica (el nombre se puede cambiar al apuntarla).

Se usa para el cierre de temporada del Editor (hasta dónde llegó el equipo en cada copa), para
los sucesos de copa/título de la Bandeja del despacho y para lo que lee la IA.
"""

from __future__ import annotations

import unicodedata
from typing import Any

# Rondas posibles. "" = no participó (o no lo apuntas).
NATIONAL_ROUNDS = ["Primeras rondas", "Dieciseisavos", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]
SUPER_ROUNDS = ["Final", "Campeón"]
LEAGUE_CUP_ROUNDS = ["Primeras rondas", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]
UCL_ROUNDS = ["Fase previa", "Fase de grupos", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]
UEL_ROUNDS = ["Fase previa", "Fase de grupos", "Dieciseisavos", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]
LIB_ROUNDS = ["Fase previa", "Fase de grupos", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]
SUD_ROUNDS = ["Primera fase", "Fase de grupos", "Dieciseisavos", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]
CONTINENTAL_ROUNDS = ["Fase previa", "Fase de grupos", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]

# Qué ronda cuenta como «buena» para el objetivo de copa de la junta (cuartos o más).
GOOD_FROM = {"Cuartos", "Semifinal", "Final", "Campeón"}


def _by_year(*pairs: tuple[int, str]):
    """Nombre según el año de inicio de temporada: [(desde, nombre), …] en orden."""
    def pick(year: int) -> str:
        name = pairs[0][1]
        for since, value in pairs:
            if year >= since:
                name = value
        return name
    return pick


def _fixed(name: str):
    return lambda year: name


def _cup(cid: str, name, rounds: list[str] = NATIONAL_ROUNDS, *, kind: str = "cup", since: int = 0, until: int = 9999) -> dict:
    return {"id": cid, "name": name if callable(name) else _fixed(name), "rounds": rounds, "kind": kind, "since": since, "until": until}


# país -> confederación, ligas (fragmento del nombre del dataset -> nombre oficial) y copas
COUNTRIES: dict[str, dict[str, Any]] = {
    "england": {
        "label": "Inglaterra", "conf": "uefa",
        "leagues": {
            "english premier league": _fixed("Premier League"),
            "english league championship": _by_year((2014, "Football League Championship"), (2016, "EFL Championship")),
            "english league one": _by_year((2014, "Football League One"), (2016, "EFL League One")),
            "english league two": _by_year((2014, "Football League Two"), (2016, "EFL League Two")),
            "english national league": _fixed("National League"),
        },
        "cups": [
            _cup("fa_cup", "FA Cup"),
            _cup("league_cup", _by_year((2014, "Football League Cup"), (2016, "EFL Cup")), LEAGUE_CUP_ROUNDS),
            _cup("community_shield", "FA Community Shield", SUPER_ROUNDS, kind="super"),
        ],
    },
    "spain": {
        "label": "España", "conf": "uefa",
        "leagues": {
            "spain primera division": _by_year((2014, "Liga BBVA"), (2016, "LaLiga Santander")),
            "spanish segunda": _by_year((2014, "Liga Adelante"), (2016, "LaLiga 1|2|3"), (2019, "LaLiga SmartBank")),
        },
        "cups": [_cup("copa_rey", "Copa del Rey"), _cup("supercopa_es", "Supercopa de España", ["Semifinal", "Final", "Campeón"], kind="super")],
    },
    "germany": {
        "label": "Alemania", "conf": "uefa",
        "leagues": {"german 1. bundesliga": _fixed("Bundesliga"), "german 2. bundesliga": _fixed("2. Bundesliga"),
                    "german 3. bundesliga": _fixed("3. Liga")},
        "cups": [_cup("dfb_pokal", "DFB-Pokal"), _cup("dfl_supercup", "DFL-Supercup", SUPER_ROUNDS, kind="super")],
    },
    "italy": {
        "label": "Italia", "conf": "uefa",
        "leagues": {"italian serie a": _fixed("Serie A"), "italian serie b": _fixed("Serie B")},
        "cups": [_cup("coppa_italia", "Coppa Italia"), _cup("supercoppa_it", "Supercoppa Italiana", SUPER_ROUNDS, kind="super")],
    },
    "france": {
        "label": "Francia", "conf": "uefa",
        "leagues": {"french ligue 1": _by_year((2014, "Ligue 1"), (2017, "Ligue 1 Conforama"), (2020, "Ligue 1 Uber Eats")),
                    "french ligue 2": _by_year((2014, "Ligue 2"), (2016, "Domino's Ligue 2"), (2020, "Ligue 2 BKT"))},
        "cups": [_cup("coupe_france", "Coupe de France"),
                 _cup("coupe_ligue", "Coupe de la Ligue", LEAGUE_CUP_ROUNDS, until=2019),
                 _cup("trophee", "Trophée des Champions", SUPER_ROUNDS, kind="super")],
    },
    "netherlands": {
        "label": "Países Bajos", "conf": "uefa",
        "leagues": {"holland eredivisie": _fixed("Eredivisie")},
        "cups": [_cup("knvb_beker", "KNVB Beker"), _cup("johan_cruijff", "Johan Cruijff Schaal", SUPER_ROUNDS, kind="super")],
    },
    "portugal": {
        "label": "Portugal", "conf": "uefa",
        "leagues": {"portuguese liga": _by_year((2014, "Primeira Liga (Liga NOS)"), (2021, "Liga Portugal Bwin"))},
        "cups": [_cup("taca_portugal", "Taça de Portugal"), _cup("taca_liga", "Taça da Liga", LEAGUE_CUP_ROUNDS),
                 _cup("supertaca", "Supertaça Cândido de Oliveira", SUPER_ROUNDS, kind="super")],
    },
    "russia": {
        "label": "Rusia", "conf": "uefa",
        "leagues": {"russian premier": _fixed("Liga Premier de Rusia")},
        "cups": [_cup("copa_rusia", "Copa de Rusia"), _cup("supercopa_rusia", "Supercopa de Rusia", SUPER_ROUNDS, kind="super")],
    },
    "ukraine": {
        "label": "Ucrania", "conf": "uefa",
        "leagues": {"ukrainian": _fixed("Liga Premier de Ucrania")},
        "cups": [_cup("copa_ucrania", "Copa de Ucrania"), _cup("supercopa_ucrania", "Supercopa de Ucrania", SUPER_ROUNDS, kind="super")],
    },
    "belgium": {
        "label": "Bélgica", "conf": "uefa",
        "leagues": {"belgian": _by_year((2014, "Jupiler Pro League"), (2020, "Jupiler Pro League (1A)"))},
        "cups": [_cup("copa_belgica", "Copa de Bélgica"), _cup("supercopa_belgica", "Supercopa de Bélgica", SUPER_ROUNDS, kind="super")],
    },
    "scotland": {
        "label": "Escocia", "conf": "uefa",
        "leagues": {"scottish premiership": _fixed("Scottish Premiership"), "scottish championship": _fixed("Scottish Championship")},
        "cups": [_cup("scottish_cup", "Scottish Cup"), _cup("scottish_league_cup", "Scottish League Cup", LEAGUE_CUP_ROUNDS)],
    },
    "turkey": {
        "label": "Turquía", "conf": "uefa",
        "leagues": {"turkish": _fixed("Süper Lig")},
        "cups": [_cup("turkiye_kupasi", "Türkiye Kupası"), _cup("super_kupa", "Süper Kupa", SUPER_ROUNDS, kind="super")],
    },
    "greece": {
        "label": "Grecia", "conf": "uefa",
        "leagues": {"greek": _fixed("Super League Greece")},
        "cups": [_cup("copa_grecia", "Copa de Grecia")],
    },
    "austria": {
        "label": "Austria", "conf": "uefa",
        "leagues": {"austrian": _by_year((2014, "Bundesliga (Austria)"), (2018, "Tipico Bundesliga"))},
        "cups": [_cup("ofb_cup", "ÖFB-Cup")],
    },
    "switzerland": {
        "label": "Suiza", "conf": "uefa",
        "leagues": {"swiss": _by_year((2014, "Raiffeisen Super League"), (2019, "Credit Suisse Super League"))},
        "cups": [_cup("schweizer_cup", "Schweizer Cup")],
    },
    "denmark": {
        "label": "Dinamarca", "conf": "uefa",
        "leagues": {"danish": _by_year((2014, "Alka Superliga"), (2017, "3F Superliga"))},
        "cups": [_cup("dbu_pokalen", "DBU Pokalen")],
    },
    "norway": {
        "label": "Noruega", "conf": "uefa",
        "leagues": {"norwegian": _by_year((2014, "Tippeligaen"), (2017, "Eliteserien"))},
        "cups": [_cup("nm_cup", "Norgesmesterskapet (NM Cup)")],
    },
    "sweden": {
        "label": "Suecia", "conf": "uefa",
        "leagues": {"swedish": _fixed("Allsvenskan")},
        "cups": [_cup("svenska_cupen", "Svenska Cupen")],
    },
    "poland": {
        "label": "Polonia", "conf": "uefa",
        "leagues": {"polish": _by_year((2014, "T-Mobile Ekstraklasa"), (2015, "Ekstraklasa"), (2019, "PKO BP Ekstraklasa"))},
        "cups": [_cup("puchar_polski", "Puchar Polski"), _cup("superpuchar", "Superpuchar Polski", SUPER_ROUNDS, kind="super")],
    },
    "ireland": {
        "label": "Irlanda", "conf": "uefa",
        "leagues": {"rep. ireland": _by_year((2014, "Airtricity League Premier Division"), (2016, "SSE Airtricity League Premier Division"))},
        "cups": [_cup("fai_cup", "FAI Cup")],
    },
    "croatia": {
        "label": "Croacia", "conf": "uefa",
        "leagues": {"croatian": _by_year((2014, "Prva HNL"), (2021, "SuperSport HNL"))},
        "cups": [_cup("hrvatski_kup", "Hrvatski nogometni kup")],
    },
    "czechia": {
        "label": "Chequia", "conf": "uefa",
        "leagues": {"czech": _by_year((2014, "Synot liga"), (2016, "ePojisteni.cz liga"), (2017, "HET liga"), (2018, "Fortuna:Liga"))},
        "cups": [_cup("mol_cup", "MOL Cup")],
    },
    "cyprus": {
        "label": "Chipre", "conf": "uefa",
        "leagues": {"cypriot": _fixed("Primera División de Chipre")},
        "cups": [_cup("copa_chipre", "Copa de Chipre")],
    },
    "finland": {
        "label": "Finlandia", "conf": "uefa",
        "leagues": {"finnish": _fixed("Veikkausliiga")},
        "cups": [_cup("suomen_cup", "Suomen Cup")],
    },
    "hungary": {
        "label": "Hungría", "conf": "uefa",
        "leagues": {"hungarian": _fixed("OTP Bank Liga (NB I)")},
        "cups": [_cup("magyar_kupa", "Magyar Kupa")],
    },
    "romania": {
        "label": "Rumanía", "conf": "uefa",
        "leagues": {"romanian": _by_year((2014, "Liga I"), (2017, "Liga 1 Betano"))},
        "cups": [_cup("cupa_romaniei", "Cupa României")],
    },
    "usa": {
        "label": "Estados Unidos", "conf": "concacaf",
        "leagues": {"usa major league soccer": _fixed("Major League Soccer")},
        "cups": [_cup("us_open_cup", "U.S. Open Cup")],
    },
    "mexico": {
        "label": "México", "conf": "concacaf",
        "leagues": {"mexican liga mx": _by_year((2014, "Liga MX"), (2016, "Liga BBVA Bancomer MX"), (2019, "Liga BBVA MX"))},
        "cups": [_cup("copa_mx", "Copa MX", until=2019), _cup("campeon_campeones", "Campeón de Campeones", SUPER_ROUNDS, kind="super")],
    },
    "argentina": {
        "label": "Argentina", "conf": "conmebol",
        "leagues": {"argentina primera": _by_year((2014, "Primera División de Argentina"), (2017, "Superliga Argentina"), (2020, "Liga Profesional de Fútbol"))},
        "cups": [_cup("copa_argentina", "Copa Argentina")],
    },
    "brazil": {
        "label": "Brasil", "conf": "conmebol",
        "leagues": {"campeonato brasileiro série a": _fixed("Campeonato Brasileiro Série A"),
                    "campeonato brasileiro serie a": _fixed("Campeonato Brasileiro Série A"),
                    "campeonato brasileiro série b": _fixed("Campeonato Brasileiro Série B")},
        "cups": [_cup("copa_brasil", "Copa do Brasil")],
    },
    "chile": {
        "label": "Chile", "conf": "conmebol",
        "leagues": {"chilian campeonato": _fixed("Campeonato Nacional (Primera División de Chile)")},
        "cups": [_cup("copa_chile", "Copa Chile")],
    },
    "colombia": {
        "label": "Colombia", "conf": "conmebol",
        "leagues": {"colombian": _by_year((2014, "Liga Postobón"), (2015, "Liga Águila"), (2020, "Liga BetPlay"))},
        "cups": [_cup("copa_colombia", _by_year((2014, "Copa Postobón"), (2015, "Copa Águila"), (2020, "Copa BetPlay")))],
    },
    "uruguay": {"label": "Uruguay", "conf": "conmebol", "leagues": {"uruguayan": _fixed("Primera División de Uruguay")}, "cups": []},
    "paraguay": {"label": "Paraguay", "conf": "conmebol", "leagues": {"paraguayan": _fixed("Primera División de Paraguay")}, "cups": []},
    "peru": {"label": "Perú", "conf": "conmebol", "leagues": {"peruvian": _fixed("Liga 1")}, "cups": []},
    "ecuador": {"label": "Ecuador", "conf": "conmebol", "leagues": {"ecuadorian": _fixed("LigaPro Serie A")}, "cups": []},
    "bolivia": {"label": "Bolivia", "conf": "conmebol", "leagues": {"boliviano": _fixed("División Profesional de Bolivia")}, "cups": []},
    "venezuela": {"label": "Venezuela", "conf": "conmebol", "leagues": {"venezuelan": _fixed("Liga FUTVE")}, "cups": []},
    "japan": {
        "label": "Japón", "conf": "afc",
        "leagues": {"japanese": _fixed("J1 League")},
        "cups": [_cup("emperor_cup", "Copa del Emperador"), _cup("jleague_cup", "Copa de la J.League", LEAGUE_CUP_ROUNDS)],
    },
    "korea": {
        "label": "Corea del Sur", "conf": "afc",
        "leagues": {"korean": _by_year((2014, "K League Classic"), (2018, "K League 1"))},
        "cups": [_cup("korean_fa_cup", "Korean FA Cup")],
    },
    "china": {
        "label": "China", "conf": "afc",
        "leagues": {"chinese": _fixed("Chinese Super League")},
        "cups": [_cup("chinese_fa_cup", "Copa de China")],
    },
    "saudi": {
        "label": "Arabia Saudí", "conf": "afc",
        "leagues": {"saudi": _fixed("Saudi Professional League")},
        "cups": [_cup("kings_cup", "Copa del Rey de Campeones (King's Cup)")],
    },
    "uae": {
        "label": "Emiratos Árabes", "conf": "afc",
        "leagues": {"uae arabian": _fixed("UAE Pro League")},
        "cups": [_cup("presidents_cup", "Copa del Presidente de los EAU")],
    },
    "india": {"label": "India", "conf": "afc", "leagues": {"indian": _fixed("Indian Super League")}, "cups": []},
    "australia": {
        "label": "Australia", "conf": "afc",
        "leagues": {"australian": _fixed("A-League")},
        "cups": [_cup("ffa_cup", "FFA Cup")],
    },
    "south_africa": {
        "label": "Sudáfrica", "conf": "caf",
        "leagues": {"south african": _by_year((2014, "Absa Premiership"), (2020, "DStv Premiership"))},
        "cups": [_cup("nedbank_cup", "Nedbank Cup")],
    },
}

CONTINENTAL: dict[str, list[dict]] = {
    "uefa": [
        _cup("ucl", "UEFA Champions League", UCL_ROUNDS, kind="continental"),
        _cup("uel", "UEFA Europa League", UEL_ROUNDS, kind="continental"),
        _cup("uecl", "UEFA Europa Conference League", UEL_ROUNDS, kind="continental", since=2021),
    ],
    "conmebol": [
        _cup("libertadores", "Copa Libertadores", LIB_ROUNDS, kind="continental"),
        _cup("sudamericana", "Copa Sudamericana", SUD_ROUNDS, kind="continental"),
    ],
    "concacaf": [_cup("concacaf_cl", "Liga de Campeones de la CONCACAF", CONTINENTAL_ROUNDS[2:], kind="continental")],
    "afc": [_cup("afc_cl", "AFC Champions League", CONTINENTAL_ROUNDS, kind="continental"),
            _cup("afc_cup", "Copa de la AFC", CONTINENTAL_ROUNDS, kind="continental")],
    "caf": [_cup("caf_cl", "Liga de Campeones de la CAF", CONTINENTAL_ROUNDS, kind="continental"),
            _cup("caf_cc", "Copa Confederación de la CAF", CONTINENTAL_ROUNDS, kind="continental")],
}

GENERIC_CUP = _cup("copa_nacional", "Copa nacional")


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
    return " ".join(text.casefold().split())


def find_country(league_name: str | None) -> tuple[str | None, Any]:
    """(código de país, función de nombre oficial) para un nombre de liga del dataset."""
    key = _norm(league_name or "")
    if not key:
        return None, None
    for code, country in COUNTRIES.items():
        for fragment, namer in country["leagues"].items():
            if _norm(fragment) in key:
                return code, namer
    return None, None


def official_league(league_name: str | None, year: int) -> str | None:
    _, namer = find_country(league_name)
    return namer(int(year)) if namer else None


def _public(c: dict, year: int) -> dict:
    return {"id": c["id"], "name": c["name"](int(year)), "rounds": list(c["rounds"]), "kind": c["kind"]}


def catalog(league_name: str | None, year: int, country_of_club: str | None = None) -> dict:
    """Competiciones de un club según su liga (dataset) y el año de inicio de temporada."""
    code, namer = find_country(league_name)
    if not code and country_of_club in COUNTRIES:
        code, namer = country_of_club, next(iter(COUNTRIES[country_of_club]["leagues"].values()))
    country = COUNTRIES.get(code or "") or {}
    cups = [c for c in country.get("cups") or [] if c["since"] <= year <= c["until"]] or [GENERIC_CUP]
    conts = [c for c in CONTINENTAL.get(country.get("conf") or "uefa", []) if c["since"] <= year <= c["until"]]
    return {
        "country": code,
        "countryLabel": country.get("label"),
        "league": {"id": "league", "name": namer(year) if namer else (league_name or "Liga"), "kind": "league"},
        "cups": [_public(c, year) for c in cups],
        "continental": [_public(c, year) for c in conts],
        "generic": not code,
        "season": f"{year}/{str(year + 1)[-2:]}",
    }


def all_competitions(cat: dict) -> list[dict]:
    return list(cat.get("cups") or []) + list(cat.get("continental") or [])


def clean_results(raw: Any, cat: dict) -> list[dict]:
    """Valida lo apuntado en el cierre: [{id, name, result}] solo de las competiciones del catálogo
    (la copa genérica admite un nombre propio). Lo vacío («no participó») no se guarda."""
    comps = {c["id"]: c for c in all_competitions(cat)}
    out = []
    seen = set()
    for row in raw if isinstance(raw, list) else []:
        if not isinstance(row, dict):
            continue
        cid = str(row.get("id") or "").strip()
        comp = comps.get(cid)
        result = str(row.get("result") or "").strip()
        if not comp or cid in seen or result not in comp["rounds"]:
            continue
        name = comp["name"]
        if cid == GENERIC_CUP["id"] and str(row.get("name") or "").strip():
            name = str(row["name"]).strip()[:60]
        seen.add(cid)
        out.append({"id": cid, "name": name, "kind": comp["kind"], "result": result})
    return out


def result_text(row: dict) -> str:
    r = row.get("result")
    if r == "Campeón":
        return f"{row['name']}: campeón"
    if r in ("Fase previa", "Primera fase", "Primeras rondas"):
        return f"{row['name']}: eliminado en {r.lower()}"
    if r == "Fase de grupos":
        return f"{row['name']}: eliminado en la fase de grupos"
    if r == "Final":
        return f"{row['name']}: subcampeón (perdió la final)"
    return f"{row['name']}: eliminado en {r.lower()}" if r else row["name"]


def is_good(row: dict) -> bool:
    """Para el objetivo «Hacer una buena ronda en la copa»: cuartos o más (en supercopas, ganarla)."""
    if row.get("kind") == "super":
        return row.get("result") == "Campeón"
    return row.get("result") in GOOD_FROM


def club_league(edition: int, team: str) -> str | None:
    from . import data

    try:
        return data.load_club_to_league_map(int(edition)).get(str(team or "").strip().lower())
    except Exception:
        return None


def for_club(edition: int, team: str, year: int) -> dict:
    """Catálogo para un club en la temporada que empieza en `year`."""
    league = club_league(edition, team)
    if find_country(league)[0] is None:
        # «Rest of World»: el dataset no dice la liga, pero el país sale de la historia del club.
        from . import club_challenges

        return catalog(league, int(year), country_of_club=club_challenges.country_of(team))
    return catalog(league, int(year))


def for_offset(edition: int, team: str, offset: int) -> dict:
    return for_club(edition, team, 2000 + int(edition) - 1 + int(offset or 0))


# --------------------------------------------------------------------------------------
# Plazas continentales por posición en la liga (aproximadas, temporadas 2015-2022)
# --------------------------------------------------------------------------------------
# Solo para la primera división de cada país. (hasta qué puesto da la competición principal,
# hasta qué puesto da la secundaria). Varía cada año con el coeficiente: es orientativo, y quien
# gana la copa nacional también suele entrar (eso sale aparte, en las copas).
CONTINENTAL_NAMES = {
    "uefa": ("UEFA Champions League", "UEFA Europa League"),
    "conmebol": ("Copa Libertadores", "Copa Sudamericana"),
    "concacaf": ("Liga de Campeones de la CONCACAF", None),
    "afc": ("Liga de Campeones de la AFC", None),
    "caf": ("Liga de Campeones de la CAF", "Copa Confederación de la CAF"),
}
CONTINENTAL_SPOTS = {
    "england": (4, 6), "spain": (4, 6), "germany": (4, 6), "italy": (4, 6), "france": (3, 5),
    "portugal": (2, 4), "russia": (2, 5), "ukraine": (2, 4), "belgium": (2, 4), "netherlands": (2, 4),
    "turkey": (2, 4), "austria": (2, 4), "switzerland": (2, 4), "czechia": (2, 4), "greece": (2, 4),
    "brazil": (6, 12), "argentina": (5, 11), "mexico": (2, 2), "usa": (2, 2),
    "japan": (3, 3), "korea": (3, 3), "china": (3, 3), "saudi": (2, 2), "south_africa": (2, 4),
}
DEFAULT_SPOTS = {"uefa": (1, 3), "conmebol": (4, 8), "concacaf": (1, 1), "afc": (2, 2), "caf": (2, 4)}


# Copas que no dan plaza continental al campeón (las demás copas nacionales sí).
CUPS_WITHOUT_SPOT = {"taca_liga", "scottish_league_cup", "jleague_cup", "ffa_cup"}
# Ganar la copa da la competición principal (tier 1) en estas confederaciones; en el resto, la secundaria.
CUP_TIER = {"uefa": 2, "conmebol": 1, "concacaf": 1, "afc": 1, "caf": 2}
# Ganar una competición continental da plaza en la principal de la temporada siguiente.
CONTINENTAL_WINNER = {"ucl": 1, "uel": 1, "uecl": 2, "libertadores": 1, "sudamericana": 1, "concacaf_cl": 1, "afc_cl": 1, "afc_cup": 2, "caf_cl": 1, "caf_cc": 1}


def continental_spot(league_name: str | None, position: int | None, year: int, cups: list[dict] | None = None) -> dict | None:
    """Plaza continental para la temporada siguiente (None si no hay ninguna o no se sabe).

    Se mira la posición en la liga (solo primera división), la copa nacional ganada y la competición
    continental ganada, y se queda la mejor plaza: no se duplica. `via` dice de dónde sale y `also`
    las otras vías que también la daban (p. ej. campeón de copa que ya entraba por la liga).
    """
    code, _ = find_country(league_name)
    country = COUNTRIES.get(code or "")
    conf = (country or {}).get("conf") or "uefa"
    names = CONTINENTAL_NAMES.get(conf, CONTINENTAL_NAMES["uefa"])
    options: list[tuple[int, str, str]] = []  # (tier, vía, detalle)
    if country and position:
        key = _norm(league_name or "")
        if _norm(next(iter(country["leagues"]))) in key:  # solo primera división
            first, second = CONTINENTAL_SPOTS.get(code) or DEFAULT_SPOTS.get(conf, (1, 3))
            if position <= first:
                options.append((1, "liga", f"{position}º en la liga"))
            elif names[1] and position <= second:
                options.append((2, "liga", f"{position}º en la liga"))
    for c in cups or []:
        if c.get("result") != "Campeón":
            continue
        cid = c.get("id")
        if c.get("kind") == "cup" and cid not in CUPS_WITHOUT_SPOT:
            options.append((CUP_TIER.get(conf, 2), "copa", f"campeón de {c.get('name')}"))
        elif c.get("kind") == "continental" and cid in CONTINENTAL_WINNER:
            options.append((CONTINENTAL_WINNER[cid], "continental", f"campeón de {c.get('name')}"))
    if not options:
        return None
    options = [(t if names[t - 1] else 1, v, d) for t, v, d in options]
    best = min(options, key=lambda o: o[0])
    return {
        "tier": best[0], "name": names[best[0] - 1], "season": f"{year + 1}/{str(year + 2)[-2:]}",
        "via": best[1], "reason": best[2],
        "also": [d for t, v, d in options if (t, v, d) != best],
    }
