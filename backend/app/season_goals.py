"""Objetivos de la junta en «Mis objetivos» al pasar de temporada.

Qué hace: al pasar de temporada (o a mano, con `/api/career-saves/renew-goals`) copia en
«Mis objetivos» los objetivos de la junta de la temporada nueva, calculados con la plantilla
y el `seasonStart` ya reiniciados. Los de temporadas anteriores no se borran: quedan como
historial con su número de temporada.

Por qué: antes la lista de «Mis objetivos» se quedaba con los de la temporada pasada y el
botón «+» de la junta no dejaba volver a añadir un objetivo con el mismo texto (p. ej.
«Hacer una buena ronda en la copa nacional»), porque comparaba sin mirar la temporada.

Importes al día: el tope de masa salarial de la junta se recalcula si corriges sueldos en el
Editor, pero «Mis objetivos» guarda el texto del momento en que se añadió. Al leer la partida
(`load_live_state`) los objetivos de la temporada actual toman el importe vigente, para que no
haya dos límites del mismo objetivo. Los de temporadas pasadas no se tocan.

Las partidas antiguas siguen valiendo: las columnas `source` y `category` de objectives.csv
son opcionales.
"""

from __future__ import annotations

import re

BOARD_SOURCE = "board"
_MONEY_RE = re.compile(r"\d[\d.,]*\s*(?:mil\s*|M)?€")


def _key(text: str, season: int) -> tuple[str, int]:
    return (str(text or "").strip().casefold(), int(season or 1))


def _template(text: str) -> str:
    """Texto sin importes: identifica el mismo objetivo aunque haya cambiado la cifra."""
    return _MONEY_RE.sub("€", str(text or "").strip()).casefold()


def align_board_goals(objectives: list[dict], board: list[dict], season: int) -> list[dict]:
    """Lógica pura: pone el importe vigente a los objetivos de la junta copiados en `season`.

    Solo cambia el texto, y solo si es el mismo objetivo salvo la cifra en €. No modifica los
    diccionarios recibidos ni los objetivos de otras temporadas.
    """
    live: dict[str, str] = {}
    for item in board or []:
        text = str(item.get("text") or "").strip()
        if _MONEY_RE.search(text):
            live[_template(text)] = text
    out: list[dict] = []
    for o in objectives or []:
        text = live.get(_template(o.get("text"))) if int(o.get("season") or 1) == int(season or 1) else None
        out.append({**o, "text": text} if text and _MONEY_RE.search(str(o.get("text") or "")) else o)
    return out


def renew_board_goals(objectives: list[dict], board: list[dict], season: int) -> tuple[list[dict], list[dict]]:
    """Lógica pura: añade los objetivos de la junta de `season` que aún no estén en la lista.

    Devuelve (lista nueva, añadidos). No toca los de otras temporadas ni los que ya existan
    con el mismo texto en esa temporada (así no se duplican si se llama dos veces).
    """
    season = max(1, int(season or 1))
    have = {_key(o.get("text"), o.get("season")) for o in objectives or []}
    added: list[dict] = []
    for index, item in enumerate(board or [], start=1):
        text = str(item.get("text") or "").strip()
        if not text or _key(text, season) in have:
            continue
        have.add(_key(text, season))
        added.append({
            "id": f"board-t{season}-{index}",
            "text": text,
            "done": False,
            "season": season,
            "gold": bool(item.get("gold")),
            "source": BOARD_SOURCE,
            "category": str(item.get("category") or ""),
        })
    return added + list(objectives or []), added


def load_live_state(edition: int, team: str, profile: str, board: list[dict] | None = None):
    """`saves.load_state` con los importes de la junta al día. No escribe en disco."""
    from . import data, overlay
    from .saves import CareerSaveState, load_state

    edition, team, profile = int(edition), team.strip(), (profile or "default").strip() or "default"
    state = load_state(edition, team, profile)
    if not any(int(o.get("season") or 1) == state.season and _MONEY_RE.search(o["text"]) for o in state.objectives):
        return state  # sin importes que revisar no hace falta calcular la junta
    if board is None:
        token = overlay.set_active((edition, team, profile))
        try:
            board = data.club_realism(edition, team).get("boardObjectives") or []
        except Exception:  # sin datos del club se muestra lo guardado
            return state
        finally:
            overlay.reset_active(token)
    return CareerSaveState(
        season=state.season, objectives=align_board_goals(state.objectives, board, state.season),
        matches=state.matches, transactions=state.transactions,
    )


def freeze_for_save(edition: int, team: str, profile: str) -> bool:
    """Guarda los importes finales de la temporada que se cierra. Se llama antes de `advance_season`."""
    from .saves import list_profiles, load_state, save_state

    live = load_live_state(edition, team, profile)
    if live.objectives == load_state(edition, team, profile).objectives:
        return False
    name = next((p["profileName"] for p in list_profiles(edition, team) if p["profileId"] == profile), profile)
    save_state(edition, team, profile, name, live)
    return True


def renew_for_save(edition: int, team: str, profile: str) -> dict:
    """Renueva «Mis objetivos» de una partida con los objetivos de la junta de su temporada actual."""
    from . import data, overlay
    from .saves import CareerSaveState, list_profiles, load_state, save_state

    edition, team, profile = int(edition), team.strip(), (profile or "default").strip() or "default"
    token = overlay.set_active((edition, team, profile))
    try:
        real = data.club_realism(edition, team)
    finally:
        overlay.reset_active(token)
    board = real.get("boardObjectives") or []
    state = load_state(edition, team, profile)
    current = align_board_goals(state.objectives, board, state.season)  # evita añadirlo otra vez con otra cifra
    objectives, added = renew_board_goals(current, board, state.season)
    if added:
        name = next((p["profileName"] for p in list_profiles(edition, team) if p["profileId"] == profile), profile)
        save_state(
            edition, team, profile, name,
            CareerSaveState(season=state.season, objectives=objectives, matches=state.matches, transactions=state.transactions),
        )
    return {"season": state.season, "seasonLabel": real.get("season"), "added": [o["text"] for o in added]}

