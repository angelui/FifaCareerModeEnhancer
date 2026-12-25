"""Retos del club: el deber según su estatus y las temporadas épicas de su historia real.

La historia sale de `data/club_history.json` (puestos en liga, copas y Europa, con sus fuentes) y es
la misma para todas las versiones. A partir de ella, y sin IA, se calculan:

* el **estatus** del club en tu versión (gigante, histórico caído, modesto, filial...),
* el **deber**: lo que se le exige según ese estatus y la división en la que juegas. Si lo activas,
  sustituye al objetivo de liga de la junta («Éxito nacional») y se juzga igual que ese objetivo,
* las **temporadas épicas** (lo mejor que hizo antes de tu versión), **lo que pasó después** y
  **hacer historia** (lo que nunca había logrado). De los clubes con pocos datos contrastados no se
  inventa nada: completan la lista con **retos para cualquier club**.

Cómo se llaman las divisiones y copas de cada país, desde cuándo hay datos y de dónde salen está en
`meta.countries` del mismo archivo. Los puestos aproximados (ligas con segunda fase, empates a puntos...)
solo sirven para medir el nivel reciente, nunca para afirmar un récord.

Las hazañas se comprueban con los cierres de `season_log`. Las que tengas activas dan puntos de Junta y
Afición al pasar de temporada, una sola vez; no lograrlas no castiga.

La app no cambia al club de liga, así que la división de cada temporada se pregunta en el cierre.
Todo se guarda en data/career_saves/<edición>/<club>/<perfil>/club_challenges.json. Sin ese archivo no
hay nada activo: las partidas antiguas siguen igual.
"""

from __future__ import annotations

import json
import re
import unicodedata
from contextvars import ContextVar
from functools import lru_cache
from typing import Any

from .config import DATA_DIR
from .saves import save_dir

HISTORY_PATH = DATA_DIR / "club_history.json"
FILE_NAME = "club_challenges.json"

STAGES = ["Fase previa", "Primera fase", "Primeras rondas", "Fase de grupos", "Dieciseisavos", "Octavos",
          "Cuartos", "Semifinal", "Final", "Campeón"]
# Puntos por cumplir una hazaña activa.
FEAT_EFFECTS = {"epic": [("board", 3), ("fans", 3)], "later": [("board", 3), ("fans", 3)], "first": [("board", 5), ("fans", 5)],
                "general": [("board", 3), ("fans", 3)]}
RECENT_YEARS = 25
MOVES = {"up": -1, "stay": 0, "down": 1}
SAFE_FROM_BOTTOM = 5  # puestos por encima del último en los que el descenso ya no es posible

MIN_FEATS = 3  # con menos retos propios se añaden los generales
OLD_GLORY = 60  # años tras los que un título de liga ya no obliga a nada
MISSED = 20  # puesto que se apunta, para la media, a una temporada fuera de la máxima división

EURO = {"ucl": "la Champions", "uel": "la Europa League", "uecl": "la Conference League"}
EURO_OLD = {"ucl": "Copa de Europa", "uel": "Copa de la UEFA", "uecl": "Conference League", "cwc": "Recopa", "fairs": "Copa de Ferias"}
GONE = {"cwc": "la Recopa ya no se juega", "fairs": "la Copa de Ferias ya no se juega"}
# Competiciones continentales por confederación, de más a menos importante (ids de `competitions.CONTINENTAL`).
CONTINENTAL = {
    "uefa": EURO,
    "conmebol": {"libertadores": "la Copa Libertadores", "sudamericana": "la Copa Sudamericana"},
    "concacaf": {"concacaf_cl": "la Liga de Campeones de la CONCACAF"},
    "afc": {"afc_cl": "la Liga de Campeones de Asia"},
    "caf": {"caf_cl": "la Liga de Campeones de África", "caf_cc": "la Copa Confederación de África"},
}
# Finales que se juegan en otoño: su año es el de inicio de la temporada en las ligas de otoño a primavera.
AUTUMN_FINALS = {"afc_cl": (2003, 2022), "caf_cl": (1964, 2017), "caf_cc": (2004, 2017)}


# --------------------------------------------------------------------------------------
# Historia
# --------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _history() -> dict:
    try:
        return json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"meta": {}, "clubs": {}}


def _fold(name: str) -> str:
    text = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode("ascii").casefold()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


@lru_cache(maxsize=1)
def _by_name() -> dict[str, dict]:
    return {_fold(n): club for club in _history()["clubs"].values() for n in club["names"]}


def find(team: str) -> dict | None:
    """Ficha histórica del club, o None si aún no la tiene."""
    return _by_name().get(_fold(team))


def _country(club: dict) -> dict:
    return _history()["meta"]["countries"][club["country"]]


def country_of(team: str) -> str | None:
    """País del club, para cuando el dataset no dice su liga («Rest of World»)."""
    club = find(team)
    return club["country"] if club else None


def _ord(n: int) -> str:
    return f"{n}.º"


def _span(start: int) -> str:
    return f"{start}-{str(start + 1)[-2:]}"


def _single(club: dict, year: int) -> bool:
    """¿Se jugaba la liga dentro de un solo año natural en `year`?"""
    ranges = [club["singleYear"]] if club.get("singleYear") else _country(club).get("single") or []
    return any(lo <= year <= hi for lo, hi in ranges)


def _league_when(club: dict, start: int) -> str:
    return str(start) if _single(club, start) else _span(start)


def _title_when(club: dict, start: int) -> str:
    """Una liga ganada se fecha por el año en que acabó. El piloto (sin «titles») la da por temporada."""
    if "titles" not in club or _single(club, start):
        return _league_when(club, start)
    return str(start + 1)


def _final_when(club: dict, year: int) -> str:
    return str(year) if "titles" in club or year < 1929 else _span(year - 1)


def _final_start(club: dict, year: int, comp: str = "") -> int:
    """Temporada (año en que empieza) de una final que se jugó en `year`."""
    lo, hi = AUTUMN_FINALS.get(comp, (1, 0))
    return year if _single(club, year) or lo <= year <= hi else year - 1


def _years(raw: dict | None) -> dict[int, int]:
    return {int(y): int(p) for y, p in (raw or {}).items()}


def _top(club: dict) -> dict[int, int]:
    """Puestos exactos en la máxima división."""
    return _years(club.get("top"))


def _elite(club: dict) -> dict[int, int]:
    """Todas sus temporadas en la máxima división, también las que solo tienen un puesto aproximado."""
    return {**_years(club.get("form")), **_top(club)}


def _titles(club: dict) -> list[int]:
    """Ligas ganadas (año en que empieza la temporada). Dos torneos el mismo año cuentan dos veces."""
    return list(club["titles"]) if "titles" in club else [y for y, p in _top(club).items() if p == 1]


def _tier(club: dict, level: int) -> dict[int, int]:
    """Puestos en una división inferior: 0 o negativo si no se conoce el puesto exacto."""
    return _years((club.get("tiers") or {}).get(str(level)) or (club.get("second") if level == 2 else None))


def _is_record(best: int, form: dict[int, int]) -> bool:
    """¿Se puede afirmar que `best` es su mejor puesto? No, si alguna temporada aproximada pudo ser mejor."""
    return all(p > best + 1 for p in form.values())


def _name(club: dict, level: int) -> str:
    names = _country(club)["levels"]
    return names[min(level, len(names)) - 1]


# --------------------------------------------------------------------------------------
# Estatus y deber (lógica pura)
# --------------------------------------------------------------------------------------

def _count(n: int, one: str, many: str) -> str:
    return f"{n or 'Ninguna'} {one if n <= 1 else many}"


def status(club: dict, start: int, level: int) -> dict:
    """Qué es este club al empezar la temporada `start` de tu versión, jugando en la división `level`."""
    c = _country(club)
    first = c["levels"][0]
    elite = {y: p for y, p in _elite(club).items() if y < start}
    won_in = [y for y in _titles(club) if y < start]
    old = club.get("old") or {}
    n, titles = len(elite), len(won_in) + len(old.get("titles") or [])
    since = f" desde {c['since']}" if "titles" in club and c.get("since") else ""
    seasons = f"{_count(n, 'temporada', 'temporadas')} en {first}{since}"
    parts = [_count(len(won_in), "título", "títulos") + " de liga"] if won_in else []
    if old.get("titles"):
        parts.append(_count(len(old["titles"]), "liga", "ligas") + f" {old['label']}")
    won = f", {parts[0]} y {parts[1]}" if len(parts) == 2 else f" y {parts[0]}" if parts else ""
    if club.get("reserve"):
        return {"code": "reserve", "label": "Filial", "text": "Un filial no puede ascender a la división del primer equipo: su sitio es mantenerse y formar jugadores."}
    if club.get("unknown") and not titles:
        return {"code": "unknown", "label": "Con poca historia contrastada", "text": "No hay datos fiables de sus temporadas, así que sus retos son generales."}
    if club.get("unknown"):
        return {"code": "giant" if titles >= 5 else "historic", "label": "Campeón de liga", "text": f"{' y '.join(parts).capitalize()}."}
    if level >= 2:
        if titles or n >= 30:
            return {"code": "fallen", "label": "Histórico caído", "text": f"{seasons}{won}: no está donde le corresponde."}
        if n and max(elite) >= start - 3:
            return {"code": "dropped", "label": "Descendido hace poco", "text": f"{seasons}. La última, {_league_when(club, max(elite))}: la afición quiere volver ya."}
        if n >= 10:
            return {"code": "known", "label": "Viejo conocido", "text": f"{seasons}. La última, {_league_when(club, max(elite))}."}
        if n:
            return {"code": "visitor", "label": "Con pasado en la élite", "text": f"{seasons}. La última, {_league_when(club, max(elite))}."}
        return {"code": "never", "label": "Sin estrenar la élite", "text": f"No consta que haya jugado en {first}{since}." if since else f"Nunca ha jugado en {first}."}
    if titles >= 5 and max([*won_in, *(old.get("titles") or [])]) >= start - OLD_GLORY:
        return {"code": "giant", "label": "Gigante", "text": f"{seasons}{won}."}
    if titles and titles < 3 and n < 15:
        return {"code": "historic", "label": "Campeón de liga", "text": f"{seasons}{won}."}
    if titles or n >= 40:
        return {"code": "historic", "label": "Histórico", "text": f"{seasons}{won}."}
    if n >= 15:
        return {"code": "classic", "label": "Clásico de la división", "text": f"{seasons}{won}."}
    if n <= 3:
        debut = f"No consta en {first}{since} antes de esta versión." if since else f"Debuta en {first}."
        return {"code": "newcomer", "label": "Recién llegado", "text": f"{seasons} antes de esta versión." if n else debut}
    exact = {y: p for y, p in _top(club).items() if y < start}
    best = f" Mejor puesto: {_ord(min(exact.values()))}." if exact and _is_record(min(exact.values()), {y: p for y, p in elite.items() if y not in exact}) else ""
    return {"code": "modest", "label": "Modesto", "text": f"{seasons}.{best}"}


def _lower_duty(club: dict, start: int, level: int, kind: str, relegated: bool) -> dict:
    """El deber fuera de la máxima división."""
    league = _name(club, level)
    promote = f"Ascender a {_name(club, level - 1)}"
    if kind == "reserve":
        return {"code": "stay", "text": f"Evitar el descenso en {league}", "why": "Es un filial: lo suyo es mantenerse y formar jugadores."}
    above = [y for n in range(1, level) for y in (_elite(club) if n == 1 else _tier(club, n)) if y < start]
    if level == 2 or relegated:
        if relegated or kind in ("fallen", "dropped"):
            return {"code": "promote", "text": promote, "why": "Por su historia, su deber es volver." if kind == "fallen" else "Acaba de bajar: su deber es volver."}
        if kind == "known":
            return {"code": "playoff", "text": f"Terminar entre los 6 primeros de {league}", "why": "Conoce la élite: tiene que pelear por volver."}
        if kind == "visitor":
            return {"code": "half", "text": f"Terminar en la mitad alta de {league}", "why": "Ya estuvo arriba: no puede conformarse con salvarse."}
        return {"code": "stay", "text": f"Evitar el descenso en {league}", "why": "Primero, asentarse en la división."}
    # Tercera división o más abajo desde el principio (Inglaterra y Alemania): cuenta dónde ha jugado de verdad.
    if kind == "fallen":
        return {"code": "promote", "text": promote, "why": "Por su historia, su deber es volver."}
    if above and max(above) >= start - 3:
        return {"code": "promote", "text": promote, "why": "Hace poco jugaba más arriba: su deber es volver."}
    if len(above) >= 15:
        return {"code": "playoff", "text": f"Terminar entre los 6 primeros de {league}", "why": f"Lleva {len(above)} temporadas en divisiones superiores: tiene que pelear por volver."}
    if above:
        return {"code": "half", "text": f"Terminar en la mitad alta de {league}", "why": "Ya estuvo más arriba: no puede conformarse con salvarse."}
    return {"code": "stay", "text": f"Evitar el descenso en {league}", "why": "Primero, asentarse en la división."}


def duty(club: dict, start: int, level: int, *, own: list[int | None] | None = None, promoted: bool = False, base: int | None = None) -> dict:
    """Lo que se le exige. Los textos usan las fórmulas que la Bandeja ya sabe juzgar con la clasificación
    (`inbox._league_goal_met`), salvo el ascenso, que se juzga con la división que apuntas en el cierre.

    own: tus posiciones finales en las temporadas ya jugadas de la partida (cuentan como las más recientes).
    base: división del club en tu versión; si estás por debajo, es que has bajado tú."""
    c = _country(club)
    kind = status(club, start, level)["code"]
    if level >= 2:
        # Sin `base`, un tercer nivel en un país del que solo hay datos de dos es siempre un descenso.
        relegated = level > base if base else level >= 3 and "tiers" not in club and not club.get("reserve")
        return _lower_duty(club, start, level, kind, relegated)
    league = _name(club, 1)
    elite, form = _elite(club), {y: p for y, p in _elite(club).items() if y < start}
    old = (club.get("old") or {}).get("titles") or []
    wins = [y for y in [*_titles(club), *old] if y < start]
    titles = len(wins) if wins and max(wins) >= start - OLD_GLORY else 0
    rungs = [
        ("win", f"Ganar {c['league']}"), ("top4", f"Terminar entre los 4 primeros de {league}"),
        ("europe", f"Clasificarse para Europa en {league}" if c["conf"] == "uefa" else f"Terminar entre los 6 primeros de {league}"),
        ("half", f"Terminar en la mitad alta de {league}"), ("stay", f"Evitar el descenso en {league}"),
    ]
    lowest = 3 if c.get("closed") else 4  # en una liga sin descensos no se puede pedir la permanencia
    if club.get("unknown") and not any(own or []):
        rung = min(lowest, 1 if titles >= 5 else 3)
        return {"code": rungs[rung][0], "text": rungs[rung][1], "why": "Es lo que pide su palmarés." if titles >= 5 else "Sin datos fiables de sus últimas temporadas, se le pide lo normal en la división."}
    before = [] if club.get("unknown") else [form.get(y, MISSED) for y in range(start - 5, start)]
    recent = (before + [p for p in own or [] if p])[-5:]
    avg = sum(recent) / len(recent)
    played = [form[y] for y in range(start - 5, start) if y in form] + [p for p in own or [] if p]
    level_rung = rung = min(lowest, 0 if avg <= 2 else 1 if avg <= 4.5 else 2 if avg <= 7.5 else 3 if avg <= 11 else 4)
    fresh = promoted or (not own and not club.get("unknown") and start - 1 not in elite)
    if titles >= 20:
        rung = min(rung, 1)
    elif titles >= 5:
        rung = min(rung, 2)
    elif fresh:
        rung = lowest
    elif kind == "historic":
        rung = min(rung, 3)
    if fresh and rung == lowest:
        why = "Es nuevo en la liga: lo primero es asentarse." if c.get("closed") else "Acaba de subir: lo primero es quedarse."
    elif rung < level_rung:
        why = "Últimamente rinde por debajo, pero su historia no le permite aspirar a menos."
    elif not played:
        why = "Es lo que pide su palmarés."
    else:
        last = played[-5:]
        near = "en torno al" if any(y in form and y not in _top(club) for y in range(start - 5, start)) else "en el"
        why = f"En {'su última temporada' if len(last) == 1 else f'sus últimas {len(last)} temporadas'} en {league} acabó {'' if len(last) == 1 else 'de media '}{near} puesto {round(sum(last) / len(last))}."
    return {"code": rungs[rung][0], "text": rungs[rung][1], "why": why}


DUTY_RANK = {"stay": 0, "half": 1, "playoff": 2, "europe": 2, "top4": 3, "win": 5, "promote": 5}


def _board_rank(text: str) -> float:
    """Lo exigente que es el objetivo de liga que pone la junta (ver `realism.board_objectives`)."""
    low = str(text or "").casefold()
    if low.startswith("ganar"):
        return 5
    if "primeros" in low:
        return 3.5
    return 2 if "europa" in low else 1 if "mitad alta" in low else 0


def at_least_board(goal: dict, board_text: str | None, level: int, club: dict | None = None) -> dict:
    """El deber nunca es más fácil que lo que ya te pide la junta: si ella pide más, se queda lo suyo."""
    rank = _board_rank(board_text or "")
    if not board_text or rank <= DUTY_RANK[goal["code"]] or (level >= 2 and rank != 1):
        return goal
    if club and _country(club)["conf"] != "uefa":
        board_text = board_text.replace("Clasificarse para Europa en ", "Terminar entre los 6 primeros de ")
    return {"code": "board", "text": board_text, "why": "La junta ya te pide más de lo que marca la historia del club, así que manda lo suyo."}


# --------------------------------------------------------------------------------------
# Hazañas (lógica pura)
# --------------------------------------------------------------------------------------

def _league(level: int, best: int) -> dict:
    return {"t": "league", "level": level, "max": best}


def _cup(stage: str, cup: str = "") -> dict:
    return {"t": "cup", "min": stage, **({"id": cup} if cup else {})}


def _euro(comp: str, stage: str) -> dict:
    return {"t": "euro", "comp": comp, "min": stage}


def _key(conds: list[dict]) -> str:
    return "+".join("-".join(_fold(v).replace(" ", "") for v in c.values()) for c in conds)


def _list(when: list[str]) -> str:
    return when[0] if len(when) == 1 else f"{', '.join(when[:-1])} y {when[-1]}"


def _reach(stage: str, comp: str) -> str:
    return {"Campeón": f"Ganar {comp}", "Final": f"Llegar a la final de {comp}", "Semifinal": f"Llegar a las semifinales de {comp}",
            "Cuartos": f"Llegar a los cuartos de {comp}"}[stage]


def _did(stage: str) -> str:
    return {"Campeón": "Campeón", "Final": "Finalista", "Semifinal": "Semifinalista", "Cuartos": "Cuartofinalista"}[stage]


def _comp(club: dict, old: str) -> str:
    """Competición de hoy que equivale a la de entonces (la Recopa y la Copa de Ferias son hoy la Europa League)."""
    return "uel" if old in GONE else old


def _comp_name(comp: str, year: int) -> str:
    """Cómo se llamaba la competición en `year`."""
    if comp in EURO_OLD:
        return {"ucl": "Champions" if year >= 1993 else "Copa de Europa", "uel": "Europa League" if year >= 2010 else "Copa de la UEFA"}.get(comp, EURO_OLD[comp])
    return next(names[comp] for names in CONTINENTAL.values() if comp in names).removeprefix("la ")


def _first(club: dict, what: str, complete: bool = True) -> str:
    """«... por primera vez», o una fórmula prudente si la lista de la fuente no es completa."""
    return f"{what} por primera vez" if complete or "titles" not in club else f"{what} (no consta que lo haya logrado)"


def _facts(club: dict, lo: int, hi: int, level: int) -> list[dict]:
    """Lo mejor que hizo el club en las temporadas que empiezan entre `lo` y `hi` (sin incluir `hi`)."""
    c = _country(club)
    comps = CONTINENTAL[c["conf"]]
    first = c["levels"][0]
    out: list[dict] = []

    def feat(category: str, title: str, when: str, goal: str, conds: list[dict]) -> None:
        out.append({"category": category, "title": title, "when": when, "goal": goal, "conds": conds, "id": _key(conds)})

    top = {y: p for y, p in _top(club).items() if lo <= y < hi}
    form = {y: p for y, p in _elite(club).items() if lo <= y < hi and y not in top}
    won = [y for y in _titles(club) if lo <= y < hi]
    cups = {stage: [y for y in years if lo <= _final_start(club, y) < hi] for stage, years in (club.get("cup") or {}).items()}
    cups2 = {stage: [y for y in years if lo <= _final_start(club, y) < hi] for stage, years in (club.get("cup2") or {}).items()}
    euro = [e for e in club.get("euro") or [] if lo <= _final_start(club, e["y"], e["c"]) < hi]

    # Varios títulos en la misma temporada.
    seasons: dict[int, list[tuple[str, dict]]] = {}
    for y in dict.fromkeys(won):
        seasons.setdefault(y, []).append((c["league"], _league(1, 1)))
    for y in cups.get("Campeón") or []:
        seasons.setdefault(_final_start(club, y), []).append((c["cup"], _cup("Campeón")))
    for e in euro:
        if e["r"] == "Campeón":
            comp = _comp(club, e["c"])
            seasons.setdefault(_final_start(club, e["y"], e["c"]), []).append((comps[comp], _euro(comp, "Campeón")))
    many = [(len(v), y, v) for y, v in seasons.items() if len(v) >= 2]
    if many:
        n, y, trophies = max(many, key=lambda m: (m[0], m[1]))
        feat("Dobletes", "Triplete" if n >= 3 else "Doblete", _league_when(club, y) if "titles" in club else _span(y),
             f"Ganar {_list([name for name, _ in trophies])} en la misma temporada", [cond for _, cond in trophies])

    if won:
        n = len(won)
        feat("Liga", f"{'La última de sus ' + str(n) + ' ligas' if n > 1 else 'Su única liga'}", _title_when(club, max(won)), f"Ganar {c['league']}", [_league(1, 1)])
    elif top:
        best = min(top.values())
        years = [y for y, p in top.items() if p == best]
        if best <= 17:
            record = ", su mejor puesto" if _is_record(best, form) else ""
            if record and "titles" in club:
                record += f" desde {c['since']}"
            feat("Liga", f"{_ord(best)} en {first}{record}", _list([_league_when(club, y) for y in years[-4:]]),
                 f"Terminar {_ord(best)} o mejor en {first}", [_league(1, best)])
    best = 1 if won else min(top.values(), default=0)
    recent = {y: p for y, p in top.items() if y >= hi - RECENT_YEARS}
    if recent and best < min(recent.values()) <= 8:
        near = min(recent.values())
        record = ", su mejor puesto reciente" if _is_record(near, {y: p for y, p in form.items() if y >= hi - RECENT_YEARS}) else ""
        feat("Liga", f"{_ord(near)} en {first}{record}", _list([_league_when(club, y) for y, p in recent.items() if p == near][-4:]),
             f"Terminar {_ord(near)} o mejor en {first}", [_league(1, near)])

    for n in range(2, level + 1):  # su mejor puesto en cada división inferior que conoce
        tier = {y: p for y, p in _tier(club, n).items() if lo <= y < hi}
        exact = {y: p for y, p in tier.items() if p > 0}
        if not exact or min(exact.values()) > 12:
            continue
        name, best = _name(club, n), min(exact.values())
        record = ", su mejor puesto" if _is_record(best, {y: abs(p) for y, p in tier.items() if p <= 0}) else ""
        feat("Liga", f"Campeón de {name}" if best == 1 and "titles" in club else f"{_ord(best)} en {name}{record}", _list([_league_when(club, y) for y, p in exact.items() if p == best][-4:]),
             f"Terminar {_ord(best)} o mejor en {name}" if best > 1 or "titles" not in club else f"Terminar 1.º en {name}", [_league(n, best)])
    if level >= 2 and not club.get("reserve"):
        for to in range(1, level):
            ups = [y - 1 for y in _promotions(club, to) if lo <= y < hi]
            if ups:
                target = c["levels"][to - 1]
                feat("Ascenso", f"Ascenso a {target}", _league_when(club, max(ups) if lo == 0 else min(ups)), f"Ascender a {target}", [{"t": "up", "to": to}])

    for name, finals, cup_id in ((c["cup"], cups, ""), (c.get("cup2"), cups2, c.get("cup2Id", ""))):
        for stage in reversed(STAGES):
            years = finals.get(stage) or []
            if not years:
                continue
            n = len(years)
            short = "copa" if not cup_id else name.removeprefix("la ")
            many_titles = f"La última de sus {n} copas" if not cup_id else f"La última de sus {n} Copas de la Liga"
            title = (many_titles if n > 1 else f"Campeón de {short}" if not cup_id else f"Campeón de {name}") if stage == "Campeón" else f"{_did(stage)} de {short if not cup_id else name}"
            feat("Copa", title, _final_when(club, max(years)), _reach(stage, name), [_cup(stage, cup_id)])
            break

    for comp, name in comps.items():
        mine = [e for e in euro if _comp(club, e["c"]) == comp]
        if not mine:
            continue
        stage = max((e["r"] for e in mine), key=STAGES.index)
        last = max((e for e in mine if e["r"] == stage), key=lambda e: e["y"])
        goal = _reach(stage, name)
        if last["c"] in GONE:
            goal += f" ({GONE[last['c']]})"
        feat("Europa" if c["conf"] == "uefa" else "Continental", f"{_did(stage)} de la {_comp_name(last['c'], last['y'])}", _final_when(club, last["y"]), goal, [_euro(comp, stage)])
    return out


def _promotions(club: dict, to: int) -> list[int]:
    """Temporadas en las que estrenó la división `to` viniendo de más abajo."""
    c = _country(club)
    if to == 1:
        everything = _elite(club)
        if "titles" not in club:
            # 1928 y 1993: primera temporada con datos de la Liga y de la liga rusa. 1939: vuelta tras la Guerra Civil.
            return [y for y in everything if y - 1 not in everything and y not in (1928, 1939, 1993)]
        # Solo si de la temporada anterior hay datos de la liga y el club no estaba.
        return [y for y in everything if y - 1 not in everything and y - 1 >= c["since"] and y - 1 not in c["gaps"]
                and not (club.get("old") and y <= 1992)]  # estos llegaron de una liga desaparecida, no de un ascenso
    here, below = _tier(club, to), {y for n in range(to + 1, len(c["levels"])) for y in _tier(club, n)}
    return [y for y in here if y - 1 in below]


def _never(club: dict, start: int, level: int) -> list[dict]:
    """Lo que el club nunca había logrado al empezar tu versión."""
    c = _country(club)
    comps = CONTINENTAL[c["conf"]]
    first = c["levels"][0]
    out: list[dict] = []

    def feat(category: str, title: str, goal: str, conds: list[dict], after: list[dict] | None = None) -> None:
        """`after`: el siguiente escalón, que solo se enseña cuando ya has logrado esa otra hazaña."""
        out.append({"category": category, "title": title, "when": "", "goal": goal, "conds": conds, "id": _key(conds), "after": _key(after) if after else None})

    if club.get("reserve"):
        return out
    elite = {y: p for y, p in _elite(club).items() if y < start}
    top = {y: p for y, p in _top(club).items() if y < start}
    won = [y for y in _titles(club) if y < start]
    old = club.get("old") or {}
    if level >= 2 and not club.get("unknown"):
        step = None
        for to in range(level - 1, 0, -1):  # de abajo arriba: cada división sin estrenar es un escalón
            been = elite or old.get("titles") if to == 1 else any(y < start for n in range(1, to + 1) for y in (_elite(club) if n == 1 else _tier(club, n)))
            if been:
                break
            goal = [{"t": "up", "to": to}]
            feat("Ascenso", f"Estrenarse en {c['levels'][to - 1]}", f"Ascender a {c['levels'][to - 1]} por primera vez", goal, step)
            step = goal
    if elite and not won:
        best = min(top.values(), default=0)
        record = [_league(1, best - 1)]
        first_title = _first(club, f"Ganar {c['league']}", not c.get("titlesSince"))
        if best > 4 and _is_record(best, {y: p for y, p in elite.items() if y not in top}):
            known = f"su récord desde {c['since']} es" if "titles" in club else "su récord es"
            feat("Liga", "El mejor puesto de su historia" if "titles" not in club else "Un puesto nunca visto", f"Terminar {_ord(best - 1)} o mejor en {first} ({known} {_ord(best)})", record)
            feat("Liga", "La primera liga", first_title, [_league(1, 1)], record)
        else:
            feat("Liga", "La primera liga", first_title, [_league(1, 1)])
    # Las finales de después también cuentan: la primera copa sigue pendiente.
    for name, finals, cup_id, known in ((c["cup"], club.get("cup") or {}, "", c.get("cupKnown") or "titles" not in club), (c.get("cup2"), club.get("cup2") or {}, c.get("cup2Id", ""), bool(c.get("cup2")))):
        if not known or club.get("unknown") or any(_final_start(club, y) < start for y in finals.get("Campeón") or []):
            continue
        lost = finals.get("Final") or []
        what = "copa" if not cup_id else "Copa de la Liga"
        if lost:
            feat("Copa", f"La primera {what}", f"Ganar {name} por primera vez ({'perdió la final de' if len(lost) == 1 else 'perdió las finales de'} {_list([str(y) for y in lost])})", [_cup("Campeón", cup_id)])
        elif not cup_id:
            feat("Copa", "La primera final", _first(club, f"Llegar a la final de {name}", False), [_cup("Final")])
            feat("Copa", "La primera copa", _first(club, f"Ganar {name}"), [_cup("Campeón")], [_cup("Final")])
    titles = [e for e in club.get("euro") or [] if e["r"] == "Campeón" and _final_start(club, e["y"], e["c"]) < start]
    main, main_name = next(iter(comps.items()))
    if c["conf"] != "uefa":
        if not any(e["c"] == main for e in titles) and not club.get("unknown") and level == 1:
            lost = [e["y"] for e in club.get("euro") or [] if e["c"] == main and e["r"] == "Final"]
            goal = f"Ganar {main_name} por primera vez ({'perdió la final de' if len(lost) == 1 else 'perdió las finales de'} {_list([str(y) for y in lost])})" if lost else _first(club, f"Ganar {main_name}")
            feat("Continental", f"La primera {_comp_name(main, start)}", goal, [_euro(main, "Campeón")])
        return out
    debut_year = club.get("europe")
    if debut_year != "?" and (not debut_year or debut_year - 1 >= start):
        debut = [{"t": "euro", "comp": "main", "min": "Fase de grupos"}]
        feat("Europa", "La primera vez en Europa", _first(club, "Jugar la Champions o la Europa League", False) + (" (sin contar la fase previa)" if "titles" not in club else ""), debut)
        feat("Europa", "El primer título europeo", "Ganar una competición europea por primera vez", [{"t": "euro", "comp": "any", "min": "Campeón"}], debut)
    elif not titles:
        feat("Europa", "El primer título europeo", "Ganar una competición europea por primera vez", [{"t": "euro", "comp": "any", "min": "Campeón"}])
    elif not any(e["c"] == "ucl" for e in titles):
        feat("Europa", "La primera Champions", "Ganar la Champions por primera vez", [_euro("ucl", "Campeón")])
    elif not any(f["title"] == "Triplete" for f in _facts(club, 0, start, level)):
        feat("Dobletes", "El primer triplete", f"Ganar {c['league']}, {c['cup']} y la Champions en la misma temporada",
             [_league(1, 1), _cup("Campeón"), _euro("ucl", "Campeón")])
    return out


def _general(club: dict, level: int) -> list[dict]:
    """Retos que valen para cualquier club: completan la lista de los que tienen poca historia contrastada."""
    c = _country(club)
    out: list[dict] = []

    def feat(category: str, title: str, goal: str, conds: list[dict]) -> None:
        out.append({"category": category, "title": title, "when": "", "goal": goal, "conds": conds, "id": _key(conds)})

    name = _name(club, level)
    feat("Liga", "Pelear arriba", f"Terminar entre los 6 primeros de {name}", [_league(level, 6)])
    feat("Copa", "Sorpresa en la copa", _reach("Semifinal", c["cup"]), [_cup("Semifinal")])
    if level >= 2:
        if not club.get("reserve"):
            feat("Ascenso", "Subir de categoría", f"Ascender a {_name(club, level - 1)}", [{"t": "up", "to": level - 1}])
        return out
    feat("Liga", "Entre los mejores", f"Terminar entre los 3 primeros de {name}", [_league(1, 3)])
    feat("Liga", "Campeones", f"Ganar {c['league']}", [_league(1, 1)])
    feat("Copa", "Un título en las vitrinas", f"Ganar {c['cup']}", [_cup("Campeón")])
    return out


def feats(club: dict, start: int, level: int) -> list[dict]:
    """Hazañas de un club para la versión que empieza en `start`, sin repetir la misma meta en dos grupos."""
    until = int(_history()["meta"].get("until") or 2024) + 1
    out: list[dict] = []
    by_id: dict[str, dict] = {}
    groups = [("epic", _facts(club, 0, start, level)), ("later", _facts(club, start, until, level)), ("first", _never(club, start, level))]
    for group, items in groups:
        for f in items:
            same = by_id.get(f["id"])
            if same:
                if group == "later" and same["group"] == "epic":
                    same["again"] = f["when"]
                continue
            if group == "later" and _weaker(f, out):
                continue
            by_id[f["id"]] = {**f, "group": group}
            out.append(by_id[f["id"]])
    few = sum(1 for f in out if f["group"] != "first") < MIN_FEATS or sum(1 for f in out if not f.get("after")) <= MIN_FEATS
    if "titles" in club and (club.get("unknown") or few):
        out += [{**f, "group": "general"} for f in _general(club, level) if f["id"] not in by_id]
    if start > _country(club).get("cupUntil", start):  # la copa del país ya no se juega en tu versión
        out = [f for f in out if not any(c["t"] == "cup" for c in f["conds"])]
    return out


def _weaker(feat: dict, known: list[dict]) -> bool:
    """¿Lo de después es menos que lo que ya había hecho antes en la misma competición?"""
    if len(feat["conds"]) != 1:
        return False
    new = feat["conds"][0]
    for old in (k["conds"][0] for k in known if k["group"] == "epic" and len(k["conds"]) == 1):
        if new["t"] != old["t"]:
            continue
        if new["t"] == "league" and new["level"] == old["level"] and new["max"] > old["max"]:
            return True
        if new["t"] in ("cup", "euro") and new.get("comp") == old.get("comp") and new.get("id") == old.get("id") and STAGES.index(new["min"]) < STAGES.index(old["min"]):
            return True
    return False


# --------------------------------------------------------------------------------------
# Comprobación con los cierres de la partida (lógica pura)
# --------------------------------------------------------------------------------------

def level_at(divisions: dict, base: int, offset: int) -> int:
    """División en la temporada `offset`: la última que apuntaste hasta entonces o, si no, la de tu versión."""
    known = [(int(k), int(v)) for k, v in (divisions or {}).items() if int(k) <= offset]
    return max(known)[1] if known else base


def _list_level(state: dict, base: int) -> int:
    """La lista de hazañas no cambia al subir: quien ha estado en Segunda conserva las de ascenso."""
    return max([base, *(int(v) for v in state["divisions"].values())])


def _season_results(entries: list[dict], offset: int) -> tuple[int | None, list[dict]]:
    mine = [e for e in entries if int(e.get("seasonOffset") or 0) == offset]
    end = next((e for e in mine if e.get("moment") == "end"), None)
    cups = [c for e in mine for c in e.get("cups") or [] if isinstance(c, dict)]
    return (int(end["position"]) if end and end.get("position") else None), cups


def _met(cond: dict, position: int | None, cups: list[dict], level: int, next_level: int | None, country: dict) -> bool:
    if cond["t"] == "league":
        return position is not None and level == cond["level"] and position <= cond["max"]
    if cond["t"] == "up":
        return next_level is not None and next_level < level and next_level == cond["to"]
    need = STAGES.index(cond["min"])
    for row in cups:
        if row.get("result") not in STAGES or STAGES.index(row["result"]) < need:
            continue
        # Si la copa del país no sale en el cierre de tu versión, vale la genérica («Copa nacional»).
        if cond["t"] == "cup" and row.get("id") in ((cond["id"],) if cond.get("id") else (country["cupId"], "copa_nacional")):
            return True
        if cond["t"] == "euro" and row.get("id") in CONTINENTAL[country["conf"]]:
            wanted = cond["comp"]
            if wanted == "any" or row["id"] == wanted or (wanted == "main" and row["id"] in ("ucl", "uel")):
                return True
    return False


def achieved(feat: dict, club: dict, entries: list[dict], divisions: dict, base: int, offset: int) -> bool:
    position, cups = _season_results(entries, offset)
    nxt = (divisions or {}).get(str(offset + 1))
    level = level_at(divisions, base, offset)
    return all(_met(c, position, cups, level, int(nxt) if nxt else None, _country(club)) for c in feat["conds"])


# --------------------------------------------------------------------------------------
# Partida
# --------------------------------------------------------------------------------------

def _path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / FILE_NAME


def load(edition: int, team: str, profile: str) -> dict:
    try:
        raw = json.loads(_path(edition, team, profile).read_text(encoding="utf-8"))
    except Exception:
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    return {"duty": bool(raw.get("duty")), "feats": dict(raw.get("feats") or {}), "divisions": dict(raw.get("divisions") or {}), "done": dict(raw.get("done") or {})}


def _store(edition: int, team: str, profile: str, state: dict) -> None:
    path = _path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _base(edition: int, team: str) -> tuple[int, int]:
    """(año en que empieza la versión, división del club en la versión)."""
    from . import competitions, dataset_extra

    return 2000 + int(edition) - 1, int(dataset_extra.league_level(competitions.club_league(edition, team)) or 1)


def _offset(edition: int, team: str, profile: str) -> int:
    from . import overlay

    return int((overlay.load(edition, team, profile) or {}).get("seasonOffset") or 0)


def _season(edition: int, offset: int) -> str:
    start = 2000 + int(edition) - 1 + int(offset)
    return f"{start}/{str(start + 1)[-2:]}"


def current_duty(club: dict, state: dict, entries: list[dict], start: int, base: int, offset: int) -> dict:
    level = level_at(state["divisions"], base, offset)
    # Solo cuentan tus puestos en la máxima división: un 3.º en Segunda no es un 3.º en Primera.
    own = [_season_results(entries, o)[0] if level_at(state["divisions"], base, o) == 1 else None for o in range(offset)]
    promoted = offset > 0 and level < level_at(state["divisions"], base, offset - 1)
    return duty(club, start, level, own=own, promoted=promoted, base=base)


def view(edition: int, team: str, profile: str) -> dict:
    from . import season_log

    club = find(team)
    if not club:
        return {"available": False, "clubs": len(_history()["clubs"])}
    state = load(edition, team, profile)
    entries = season_log.load(edition, team, profile)
    start, base = _base(edition, team)
    offset = _offset(edition, team, profile)
    level = level_at(state["divisions"], base, offset)
    goal = current_duty(club, state, entries, start, base, offset)
    if level == base:
        goal = at_least_board(goal, _board_goal(edition, team, profile, raw=True), level, club)
    items = []
    listed = feats(club, start, _list_level(state, base))
    reached = {f["id"] for f in listed if f["id"] in state["done"] or any(achieved(f, club, entries, state["divisions"], base, o) for o in range(offset + 1))}
    for f in listed:
        if f.get("after") and f["after"] not in reached and f["id"] not in reached and f["id"] not in state["feats"]:
            continue  # el siguiente escalón aparece al lograr el anterior
        done = state["done"].get(f["id"])
        on = state["feats"].get(f["id"])
        hit = None if done else next((o for o in range(offset + 1) if achieved(f, club, entries, state["divisions"], base, o)), None)
        row = {k: f.get(k) for k in ("id", "group", "category", "title", "when", "goal", "again")}
        row["active"] = bool(on)
        row["reward"] = [_effect_label(m, d) for m, d in FEAT_EFFECTS[f["group"]]]
        row["state"] = "done" if done or hit is not None else "open"
        if done:
            row["note"] = f"Logrado en {done['season']}" + (f" ({', '.join(done['applied'])})" if done.get("applied") else "")
        elif hit is not None:
            pays = on and int(on.get("since") or 0) <= hit == offset
            row["note"] = f"Logrado en {_season(edition, hit)}" + (": los puntos llegan al pasar de temporada" if pays else ", sin puntos: no lo tenías activo")
        items.append(row)
    c = _country(club)
    meta = _history()["meta"].get("sources") or {}
    sources = [{"label": "Historia del club (Wikipedia)", "url": club["source"]}] if club.get("source") else []
    if club["country"] == "spain":
        sources = [meta[k] for k in ("league_spain", "copa", "ucl", "uel", "cwc", "europe") if k in meta] + sources
    elif "titles" in club:
        played = dict.fromkeys(e["c"] for e in club.get("euro") or [])
        sources = [*(c.get("sources") or []), *(meta[k] for k in played if k in meta)]
    notes = [club.get("note"), c.get("note") if "titles" in club else None]
    if "titles" in club and not club.get("unknown"):
        notes.append("Los puestos se calculan con los resultados de cada temporada. «No consta» quiere decir que no sale en las fuentes de abajo.")
    return {
        "available": True, "club": club["names"][0], "season": _season(edition, offset), "version": f"FIFA {edition}",
        "status": status(club, start, level), "division": {"level": level, "label": _name(club, level)},
        "duty": {**goal, "active": state["duty"]},
        "feats": items, "note": " ".join(n for n in notes if n) or None, "sources": sources,
    }


def _effect_label(meter: str, delta: int) -> str:
    return f"{ {'board': 'Junta', 'fans': 'Afición'}[meter] } {'+' if delta > 0 else '−'}{abs(delta)}"


def update(edition: int, team: str, profile: str, *, duty_on: bool | None = None, feat: str | None = None, active: bool = False) -> dict:
    """Activa o quita el deber o una hazaña. Una hazaña cuenta desde la temporada en que la activas."""
    from . import inbox, season_log

    club = find(team)
    if not club:
        raise ValueError("Este club aún no tiene retos propios")
    with inbox._LOCK:
        state = load(edition, team, profile)
        offset = _offset(edition, team, profile)
        start, base = _base(edition, team)
        if duty_on is not None:
            state["duty"] = bool(duty_on)
        if feat:
            entries = season_log.load(edition, team, profile)
            item = next((f for f in feats(club, start, _list_level(state, base)) if f["id"] == feat), None)
            if not item:
                raise ValueError("Ese reto no existe para tu club")
            if active:
                if feat in state["done"] or any(achieved(item, club, entries, state["divisions"], base, o) for o in range(offset + 1)):
                    raise ValueError("Ese reto ya está logrado")
                state["feats"][feat] = {"since": offset}
            else:
                state["feats"].pop(feat, None)
        _store(edition, team, profile, state)
    if duty_on is not None:
        _sync_goal(edition, team, profile)
    return view(edition, team, profile)


def _sync_goal(edition: int, team: str, profile: str) -> None:
    """Al activar o quitar el deber, cambia también el objetivo de liga copiado en «Mis objetivos»."""
    from .saves import CareerSaveState, list_profiles, load_state, save_state

    text = _board_goal(edition, team, profile)
    state = load_state(edition, team, profile)
    changed = False
    objectives = []
    for o in state.objectives:
        same = int(o.get("season") or 1) == state.season and o.get("source") == "board" and o.get("category") == "Éxito nacional"
        if same and text and o.get("text") != text and str(o.get("done")).lower() not in ("1", "true", "yes"):
            o, changed = {**o, "text": text}, True
        objectives.append(o)
    if changed:
        name = next((p["profileName"] for p in list_profiles(edition, team) if p["profileId"] == profile), profile)
        save_state(edition, team, profile, name, CareerSaveState(season=state.season, objectives=objectives, matches=state.matches, transactions=state.transactions))


def apply_duty(edition: int, team: str, objectives: list[dict]) -> list[dict]:
    """Cambia el objetivo de liga de la junta por el deber, si está activo en la partida abierta."""
    from . import overlay, season_log

    ctx = overlay.active()
    if not ctx or ctx[0] != int(edition) or _fold(ctx[1]) != _fold(team):
        return objectives
    club = find(team)
    state = load(*ctx) if club else None
    if not state or not state["duty"]:
        return objectives
    start, base = _base(edition, team)
    goal = current_duty(club, state, season_log.load(*ctx), start, base, _offset(*ctx))
    if _RAW_BOARD.get():
        return objectives
    level = level_at(state["divisions"], base, _offset(*ctx))
    out = []
    for o in objectives:
        if o.get("category") == "Éxito nacional":
            goal = at_least_board(goal, o.get("text"), level, club) if level == base else goal  # tras cambiar de división, la junta no se entera
            o = {**o, "text": goal["text"], "importance": "Crítico", "gold": True, "duty": goal["code"]}
        out.append(o)
    return out


def season_board(ctx: dict, edition: int, team: str, profile: str, offset: int) -> dict:
    """Contexto de la Bandeja con el deber de la temporada `offset`. Un cierre se procesa ya en la temporada
    siguiente, cuando el deber puede ser otro (acabas de ascender, por ejemplo): se juzga el que tocaba."""
    if int(ctx["game"]["seasonOffset"]) == int(offset):
        return ctx
    club = find(team)
    state = load(edition, team, profile) if club else None
    if not state or not state["duty"]:
        return ctx
    from . import season_log

    start, base = _base(edition, team)
    level = level_at(state["divisions"], base, offset)
    goal = current_duty(club, state, season_log.load(edition, team, profile), start, base, offset)
    if level == base:
        goal = at_least_board(goal, _board_goal(edition, team, profile, raw=True), level, club)
    rules = ctx.get("rules") or {}
    board = [{**o, "text": goal["text"]} if o.get("category") == "Éxito nacional" else o for o in rules.get("board") or []]
    return {**ctx, "rules": {**rules, "board": board}}


# Verdadero mientras se pregunta por el objetivo de la junta tal cual, sin el deber.
_RAW_BOARD: ContextVar[bool] = ContextVar("club_duty_raw_board", default=False)


def _board_goal(edition: int, team: str, profile: str, raw: bool = False) -> str | None:
    """Objetivo de liga de la junta en la partida; con `raw`, el que habría sin el deber."""
    from . import data, overlay

    token, mark = overlay.set_active((int(edition), team, profile)), _RAW_BOARD.set(raw)
    try:
        board = data.club_realism(edition, team).get("boardObjectives") or []
    finally:
        _RAW_BOARD.reset(mark)
        overlay.reset_active(token)
    return next((o["text"] for o in board if o.get("category") == "Éxito nacional"), None)


# --------------------------------------------------------------------------------------
# Cierre de temporada
# --------------------------------------------------------------------------------------

def division_question(edition: int, team: str, profile: str) -> dict | None:
    """«¿En qué división jugarás?». No se pregunta a quien pelea por el título ni a quien ya cerró salvado."""
    from . import season_log

    club = find(team)
    if not club:
        return None
    state = load(edition, team, profile)
    start, base = _base(edition, team)
    offset = _offset(edition, team, profile)
    level = level_at(state["divisions"], base, offset)
    entries = season_log.load(edition, team, profile)
    goal = current_duty(club, state, entries, start, base, offset)
    if goal["code"] in ("win", "top4"):
        return None
    closed = next((e for e in entries if e.get("moment") == "end" and int(e.get("seasonOffset") or 0) == offset and e.get("position")), None)
    if level == 1 and closed and int(closed["position"]) <= int(closed.get("teams") or 0) - SAFE_FROM_BOTTOM:
        return None  # en la máxima división y lejos del descenso: no hay nada que preguntar
    names = _country(club)["levels"]
    if _country(club).get("closed"):
        return None  # liga cerrada: ni ascensos ni descensos
    judged = state["duty"] and goal["code"] == "promote"
    ok, bad = (["Junta +4"], ["Junta −4"]) if judged else ([], [])
    options = [{"value": "stay", "label": "Seguimos igual", "effects": bad}]
    if level >= 2 and not club.get("reserve"):
        options.insert(0, {"value": "up", "label": "Ascendimos", "effects": ok})
    if level < len(names):
        options.append({"value": "down", "label": "Descendimos", "effects": bad})
    return {
        "key": f"division:{offset}", "kind": "division", "title": "¿En qué división jugarás?",
        "text": f"Esta temporada has jugado en {_name(club, level)}. ¿Y la próxima?",
        "context": "Sirve para tu deber y tus retos del club." + (f" Tu deber era: {goal['text'][0].lower() + goal['text'][1:]}." if judged else ""),
        "options": options, "partial": False, "ifYes": [], "ifNo": [],
    }


def answer_division(edition: int, team: str, profile: str, offset: int, move: str) -> dict:
    """Guarda la división de la próxima temporada. Devuelve {level, judged, met, text}."""
    from . import inbox, season_log

    if move not in MOVES:
        raise ValueError("Respuesta no válida")
    club = find(team)
    if not club:
        raise ValueError("Este club aún no tiene retos propios")
    with inbox._LOCK:
        state = load(edition, team, profile)
        start, base = _base(edition, team)
        level = level_at(state["divisions"], base, offset)
        goal = current_duty(club, state, season_log.load(edition, team, profile), start, base, offset)
        new = level + MOVES[move]
        if new < 1 or new > len(_country(club)["levels"]) or (move == "up" and club.get("reserve")):
            raise ValueError("Desde tu división no se puede contestar eso")
        state["divisions"][str(offset + 1)] = new
        _store(edition, team, profile, state)
    return {"level": new, "label": _name(club, new), "judged": state["duty"] and goal["code"] == "promote", "met": move == "up", "text": goal["text"]}


def settle(edition: int, team: str, profile: str, offset: int) -> list[dict]:
    """Al pasar de temporada: apunta las hazañas activas logradas en `offset` y da sus puntos una sola vez."""
    from . import inbox, season_log

    club = find(team)
    if not club:
        return []
    out = []
    with inbox._LOCK:
        state = load(edition, team, profile)
        entries = season_log.load(edition, team, profile)
        start, base = _base(edition, team)
        season = _season(edition, offset)
        story = None
        for f in feats(club, start, _list_level(state, base)):
            on = state["feats"].get(f["id"])
            if not on or f["id"] in state["done"] or int(on.get("since") or 0) > offset:
                continue
            if not achieved(f, club, entries, state["divisions"], base, offset):
                continue
            story = story or inbox.load(edition, team, profile)
            applied = []
            if story:
                applied = inbox._apply_effects(edition, team, profile, story, [inbox.meter(m, d) for m, d in FEAT_EFFECTS[f["group"]]], source={"clubFeat": f["id"]})
                note = f"Reto del club logrado: {f['goal']}" + (f" ({', '.join(applied)})" if applied else "")
                story.setdefault("closingNotes", []).append(note)
                inbox._history(story, note, season=season, window="end", kind="closure")
            state["done"][f["id"]] = {"offset": offset, "season": season, "applied": applied, "goal": f["goal"]}
            out.append({"id": f["id"], "title": f["title"], "goal": f["goal"], "applied": applied})
        if out:
            if story:
                inbox._store(edition, team, profile, story)
            _store(edition, team, profile, state)
    return out
