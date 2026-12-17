"""Contexto de la partida: todo lo que la app sabe de cómo va tu carrera, en un solo sitio.

Junta en una estructura los datos que alimentan las narrativas, la IA y el chat:
  - la clasificación en cada momento apuntado (cierres de invierno y de final de temporada)
    más la tabla prevista por la media del once,
  - los cambios en la plantilla (fichajes, salidas y cesiones por ventana, saldo por temporada
    y diario de fichajes),
  - goleadores, los que más juegan y asistentes (último cierre y total de la carrera),
  - los jugadores que más progresan (media y potencial frente al inicio de la carrera),
  - las reglas que dan contexto a la historia: historia elegida, retos activos y su estado,
    retos en peligro, objetivos de la junta, cupo de extranjeros, masa salarial y mercado.

`build` devuelve la estructura completa (endpoint /api/game-context y sección «Contexto de la
partida»); `compact` la resume para los prompts de la IA; `facts` la convierte en frases para
el chat sin IA; `storylines` crea arcos narrativos de la partida para Historias.
Si falta algún dato (partida sin editar, sin cierres apuntados…), su bloque sale vacío.
"""

from __future__ import annotations

from typing import Any

from . import competitions, data, overlay, season_log
from .saves import load_state
from .stories import money

KIND_LABEL = {
    "signing": "Fichaje", "free_in": "Llega libre", "loan_in": "Cedido (llega)",
    "sale": "Venta", "exit": "Salida", "release": "Rescisión", "loan_out": "Cedido (sale)",
    "youth": "Sube de la cantera",
}
STATE_LABEL = {
    "ok": "Cumples", "warn": "En el límite", "bad": "Te pasas", "manual": "A tu criterio",
    "na": "No aplica", "off": "No lo juegas",
}
PROGRESS_LABEL = {"done": "Cumplido", "pending": "En curso", "manual": "A tu criterio"}
STAT_LABEL = {"scorers": "Goleadores", "appearances": "Más partidos", "assists": "Asistentes"}
TOP_PROGRESS = 8


def _season_label(edition: int, offset: int) -> str:
    # Temporada inicial de la edición (FIFA 17 -> 2016/17) más las que ha avanzado la partida.
    # (realism.season_start_year ya suma el avance de la partida activa: aquí no se usa.)
    start = 2000 + int(edition) - 1 + int(offset or 0)
    return f"{start}/{str(start + 1)[-2:]}"


# --------------------------------------------------------------------------------------
# Bloques
# --------------------------------------------------------------------------------------

def _standings(edition: int, team: str, checkpoints: list[dict], real: dict) -> dict:
    """Clasificación prevista y la de cada momento apuntado, del más antiguo al más reciente."""
    predicted = real.get("leagueTable") or []
    mine = next((i + 1 for i, row in enumerate(predicted) if row["club"].casefold() == team.casefold()), None)
    moments = []
    for cp in sorted(checkpoints, key=lambda e: (int(e.get("seasonOffset") or 0), 0 if e.get("moment") == "winter" else 1, e.get("at") or "")):
        if not cp.get("standings") and cp.get("position") is None:
            continue
        moments.append({
            "id": cp.get("id"),
            "season": cp.get("season"),
            "seasonOffset": int(cp.get("seasonOffset") or 0),
            "moment": cp.get("moment"),
            "momentLabel": cp.get("momentLabel") or season_log.MOMENTS.get(cp.get("moment"), ""),
            "at": cp.get("at"),
            "position": cp.get("position"),
            "teams": cp.get("teams") or len(cp.get("standings") or []) or None,
            "standings": cp.get("standings") or [],
        })
    current = moments[-1] if moments else None
    trend = None
    if len(moments) >= 2 and moments[-1]["position"] and moments[-2]["position"]:
        diff = moments[-2]["position"] - moments[-1]["position"]
        trend = "sube" if diff > 0 else "baja" if diff < 0 else "igual"
    return {
        "predicted": [{"position": i + 1, **row, "mine": row["club"].casefold() == team.casefold()} for i, row in enumerate(predicted)],
        "predictedPosition": mine,
        "moments": moments,
        "current": current,
        "trend": trend,
        "trendDiff": (moments[-2]["position"] - moments[-1]["position"]) if trend else None,
    }


def _matches(state) -> dict:
    played = [m for m in state.matches if str(m.get("played")).lower() in ("true", "1", "yes")]
    wins = draws = losses = 0
    for m in played:
        try:
            ours, theirs = (int(x) for x in str(m.get("result") or "").replace(" ", "").split("-")[:2])
        except ValueError:
            continue
        wins += ours > theirs
        draws += ours == theirs
        losses += ours < theirs
    return {
        "played": len(played), "wins": wins, "draws": draws, "losses": losses,
        "last": [
            {"opponent": m.get("opponent"), "result": m.get("result"), "rivalry": str(m.get("isRivalry")).lower() in ("true", "1")}
            for m in played[-5:]
        ],
    }


def _move_row(m: dict, squad_by_id: dict) -> dict:
    player = squad_by_id.get(str(m.get("id"))) or {}
    return {
        "id": m.get("id"),
        "name": m.get("name"),
        "kind": m.get("kind"),
        "kindLabel": KIND_LABEL.get(m.get("kind"), m.get("kind")),
        "fee": int(m.get("fee") or 0),
        "wage": int(m.get("wage") or player.get("wage") or 0),
        "window": overlay.movement_window(m),
        "from": player.get("joinedFrom"),
        "overall": player.get("overall"),
        "age": player.get("age"),
    }


def _unique(moves: list[dict]) -> list[dict]:
    """Un jugador apuntado dos veces con el mismo tipo en la misma ventana (p. ej. una cesión
    corregida) sale una sola vez: la más reciente (los movimientos van del más nuevo al más viejo)."""
    seen: set[tuple] = set()
    out = []
    for m in moves:
        key = (str(m.get("id") or m.get("name")), m.get("kind"))
        if key in seen:
            continue
        seen.add(key)
        out.append(m)
    return out


STATUS_LEAVING = {
    "retire": "Se retira al acabar la temporada",
    "transfer": "En la lista de traspasos",
    "loan": "En la lista de cesiones",
}


def _upcoming_departures(edition: int, offset: int, players: list[dict]) -> list[dict]:
    """Salidas que ya se ven venir: retiradas, listas de traspasos/cesiones, cesiones que
    terminan y contratos que acaban esta temporada."""
    season_end = 2000 + int(edition) + int(offset or 0)  # FIFA 17, temporada 0 -> acaba en 2017
    out = []
    for p in players:
        reasons = []
        if p.get("squadStatus") in STATUS_LEAVING:
            reasons.append(STATUS_LEAVING[p["squadStatus"]])
        if p.get("onLoan") and int(p.get("loanSeasonsLeft") or 1) <= 1:
            reasons.append(f"Cedido: vuelve a {p.get('joinedFrom') or 'su club'} al acabar la temporada")
        contract = str(p.get("contract") or "").strip()
        if contract.isdigit() and int(contract) <= season_end and not p.get("onLoan") and p.get("squadStatus") != "retire":
            reasons.append(f"Acaba contrato en {contract}: si no renueva, sale libre")
        if reasons:
            out.append({
                "id": p.get("id"), "name": p.get("name"), "positions": p.get("positions"), "age": p.get("age"),
                "overall": p.get("overall"), "wage": int(p.get("wage") or 0), "reasons": reasons,
            })
    return sorted(out, key=lambda r: -int(r.get("overall") or 0))


def _season_change_departures(edited: dict | None) -> dict | None:
    """Quién se fue al pasar de temporada (fin de contrato, retiradas y fin de cesiones):
    no son movimientos del mercado, así que no salen en las ventanas."""
    last = (edited or {}).get("lastAdvance") or {}
    if not last:
        return None
    rows = []
    for key, label in (("leaving", "Sale libre (fin de contrato)"), ("retiring", "Se retira"), ("loansEnded", "Termina la cesión")):
        for p in last.get(key) or []:
            rows.append({"id": p.get("id"), "name": p.get("name"), "overall": p.get("overall"), "kindLabel": label})
    back = [{"id": p.get("id"), "name": p.get("name"), "overall": p.get("overall")} for p in last.get("loansBack") or []]
    return {"season": last.get("season"), "departures": rows, "loansBack": back,
            "renewed": [p.get("name") for p in last.get("renewed") or []]}


def _squad_changes(edition: int, edited: dict | None, players: list[dict], state, real: dict) -> dict:
    squad_by_id = {str(p.get("id")): p for p in players}
    # Los que ya se fueron no están en la plantilla: se buscan también en los cedidos fuera.
    for p in (edited or {}).get("loanedOut") or []:
        squad_by_id.setdefault(str(p.get("id")), p)
    moves = overlay.season_movements(edited) if edited else None
    windows = []
    if moves:
        for key in overlay.WINDOWS:
            block = moves["byWindow"][key]
            windows.append({
                "window": key,
                "label": block["label"],
                "open": key == moves["window"],
                "arrivals": [_move_row(m, squad_by_id) for m in _unique(block["arrivals"])],
                "departures": [_move_row(m, squad_by_id) for m in _unique(block["departures"])],
                "spent": block["spent"],
                "earned": block["earned"],
            })
    career = []
    for m in (edited or {}).get("movements") or []:
        row = _move_row(m, squad_by_id)
        row["season"] = _season_label(edition, int(m.get("season") or 0))
        career.append(row)
    start = (real.get("rules") or {}).get("seasonStart") or {}
    return {
        "window": moves["window"] if moves else "summer",
        "windowLabel": moves["windowLabel"] if moves else overlay.WINDOW_LABELS["summer"],
        "windows": windows,
        "spent": moves["spent"] if moves else 0,
        "earned": moves["earned"] if moves else 0,
        "loanedOut": (moves or {}).get("loanedOut") or [],
        "career": career[:120],
        "upcoming": _upcoming_departures(edition, int((edited or {}).get("seasonOffset") or 0), players),
        "seasonChange": _season_change_departures(edited),
        "seasonBalance": real.get("seasonBalance") or [],
        "journal": [
            {"player": t.get("playerName"), "type": t.get("type"), "details": t.get("details"), "fee": t.get("fee"), "season": t.get("season")}
            for t in state.transactions
        ],
        "size": {"now": len(players), "seasonStart": start.get("size")},
    }


def _stats(checkpoints: list[dict]) -> dict:
    """Top del último cierre y totales de la carrera (el último cierre de cada temporada)."""
    latest = next((cp for cp in checkpoints if any(cp.get(k) for k in season_log.STAT_KEYS)), None)
    per_season: dict[int, dict] = {}
    for cp in checkpoints:  # del más reciente al más antiguo
        offset = int(cp.get("seasonOffset") or 0)
        if offset in per_season or not any(cp.get(k) for k in season_log.STAT_KEYS):
            continue
        per_season[offset] = cp
    totals: dict[str, list[dict]] = {}
    for key in season_log.STAT_KEYS:
        acc: dict[str, dict] = {}
        for cp in per_season.values():
            for row in cp.get(key) or []:
                k = str(row.get("id") or row.get("name") or "").casefold()
                if not k:
                    continue
                item = acc.setdefault(k, {"id": row.get("id"), "name": row.get("name"), "count": 0, "seasons": 0})
                item["count"] += int(row.get("count") or 0)
                item["seasons"] += 1
        totals[key] = sorted(acc.values(), key=lambda r: -r["count"])[:season_log.TOP_N]
    return {
        "labels": STAT_LABEL,
        "latest": {
            "season": latest.get("season"), "momentLabel": latest.get("momentLabel"),
            **{k: latest.get(k) or [] for k in season_log.STAT_KEYS},
        } if latest else None,
        "career": totals if len(per_season) > 1 else None,
        "seasonsCounted": len(per_season),
    }


def _progression(edition: int, edited: dict | None, players: list[dict]) -> dict:
    """Media y potencial de hoy frente a los de la base al empezar la carrera."""
    ids = {str(p.get("id")) for p in players if p.get("id") and not p.get("fromAcademy")}
    try:
        original = data._player_records_for_ids(edition, ids, steps=0)
    except Exception:
        original = {}
    rows = []
    for p in players:
        base = original.get(str(p.get("id")))
        if not base:
            continue
        ovr, pot = int(p.get("overall") or 0), int(p.get("potential") or 0)
        b_ovr, b_pot = int(base.get("overall") or 0), int(base.get("potential") or 0)
        rows.append({
            "id": p.get("id"), "name": p.get("name"), "positions": p.get("positions"), "age": p.get("age"),
            "overall": ovr, "potential": pot, "startOverall": b_ovr, "startPotential": b_pot,
            "delta": ovr - b_ovr, "potentialDelta": pot - b_pot,
            "winterDelta": int(p.get("winterDelta") or 0),
            "value": int(p.get("value") or 0), "startValue": int(base.get("value") or 0),
        })
    risers = sorted([r for r in rows if r["delta"] > 0], key=lambda r: (-r["delta"], -r["overall"]))[:TOP_PROGRESS]
    fallers = sorted([r for r in rows if r["delta"] < 0], key=lambda r: (r["delta"], -r["overall"]))[:5]
    last = (edited or {}).get("lastAdvance") or {}
    return {
        "since": f"inicio de la carrera ({_season_label(edition, 0)})",
        "risers": risers,
        "fallers": fallers,
        "lastAdvance": {
            "season": last.get("season"),
            "risers": (last.get("risers") or [])[:5],
            "fallers": (last.get("fallers") or [])[:5],
        } if last else None,
        "academy": [
            {"id": p.get("id"), "name": p.get("name"), "age": p.get("age"), "overall": p.get("overall"), "potential": p.get("potential")}
            for p in players if p.get("fromAcademy")
        ],
    }


def limit_items(real: dict, wage_total: int | None = None) -> list[dict]:
    """Todos los límites medibles de la partida (retos/reglas y objetivos de la junta) con su estado:
    «broken» (superado o sin cumplir), «near» (a menos del 10 % del límite) u «ok»."""
    out: list[dict] = []

    def add(source: str, ident: str, title: str, m: dict) -> None:
        if m.get("kind") not in ("max", "min") or m.get("limit") is None or m.get("current") is None:
            return
        try:
            limit, current = float(m["limit"]), float(m["current"])
        except (TypeError, ValueError):
            return
        is_wage = m.get("unit") == "money" and "Masa salarial" in str(m.get("label"))
        if is_wage and wage_total is not None:
            current = float(wage_total)
        if m["kind"] == "max":
            margin = limit - current
            state = "broken" if margin < 0 else ("near" if margin <= limit * 0.1 else "ok")
        else:
            margin = current - limit
            state = "broken" if margin < 0 else ("near" if current <= limit * 1.1 else "ok")
        out.append({
            "id": f"{source}:{ident}:{m.get('label')}", "source": source, "title": title, "label": m.get("label"),
            "current": int(current), "limit": int(limit), "kind": m["kind"], "unit": m.get("unit") or "count",
            "margin": int(margin), "state": state,
        })

    for r in (real.get("rules") or {}).get("rules") or []:
        if r.get("active"):
            for m in r.get("measures") or []:
                add("rule", str(r.get("id")), str(r.get("title")), m)
    for o in real.get("boardObjectives") or []:
        for m in o.get("measures") or []:
            add("board", str(o.get("category") or o.get("text")), str(o.get("text")), m)
    return out


def wage_bill(real: dict, players: list[dict] | None = None) -> dict:
    """Masa salarial actual y la máxima que permiten las reglas (la más estricta de todas)."""
    players = players if players is not None else []
    # Los cedidos que llegan a tu club sí cuentan; los que cedes tú ya no están en la plantilla (no suman).
    total = sum(int(p.get("wage") or 0) for p in players)
    on_loan = sum(int(p.get("wage") or 0) for p in players if p.get("onLoan"))
    rules_block = real.get("rules") or {}
    start_bill = (rules_block.get("seasonStart") or {}).get("wageBill")
    sources = []
    for r in rules_block.get("rules") or []:
        if not r.get("active"):
            continue
        for m in r.get("measures") or []:
            if m.get("unit") == "money" and m.get("kind") == "max" and "Masa salarial" in str(m.get("label")):
                sources.append({"source": f"Reto «{r['title']}» ({r.get('levelLabel')})", "limit": int(m["limit"]), "kind": "rule"})
    for o in real.get("boardObjectives") or []:
        for m in o.get("measures") or []:
            if m.get("unit") == "money" and m.get("kind") == "max" and "Masa salarial" in str(m.get("label")):
                sources.append({"source": f"Objetivo de la junta: {o.get('text')}", "limit": int(m["limit"]), "kind": "board"})
    strict = min(sources, key=lambda s: s["limit"]) if sources else None
    # Cada límite por separado (regla y junta), con cuánto le queda a la plantilla.
    limits = []
    for src in sorted(sources, key=lambda s: s["limit"]):
        margin = src["limit"] - total
        limits.append({
            **src,
            "margin": margin,
            "state": "over" if margin < 0 else ("near" if margin <= src["limit"] * 0.1 else "ok"),
        })
    return {
        "total": total,
        "limits": limits,
        "onLoan": on_loan,
        "seasonStart": start_bill,
        "limit": strict["limit"] if strict else None,
        "limitSource": strict["source"] if strict else None,
        "margin": (strict["limit"] - total) if strict else None,
        "sources": sources,
        "available": (real.get("budget") or {}).get("maxWage"),
    }


ROLE_ORDER = {"Crucial": 0, "Importante": 1, "Rotación": 2, "Promesa": 3, "Suplente": 4}


def _squad(players: list[dict], real: dict) -> list[dict]:
    """Plantilla actual con su rol: la IA y el chat la necesitan para hablar de jugadores concretos."""
    roles = {str(r.get("id")): r.get("role") for r in real.get("roles") or []}
    rows = []
    for p in players:
        rows.append({
            "id": p.get("id"), "name": p.get("name"), "positions": p.get("positions"), "age": p.get("age"),
            "overall": p.get("overall"), "potential": p.get("potential"), "wage": int(p.get("wage") or 0),
            "value": int(p.get("value") or 0), "contract": p.get("contract"), "nationality": p.get("nationality"),
            "role": p.get("squadRole") or roles.get(str(p.get("id"))),
            "status": STATUS_LEAVING.get(p.get("squadStatus")) if p.get("squadStatus") else None,
            "squadStatus": p.get("squadStatus"),
            "onLoan": bool(p.get("onLoan")), "fromAcademy": bool(p.get("fromAcademy")),
            "joinedFrom": p.get("joinedFrom"),
        })
    return sorted(rows, key=lambda r: (ROLE_ORDER.get(r["role"], 5), -int(r["overall"] or 0)))


def _rules(real: dict) -> dict:
    rules_block = real.get("rules") or {}
    active, off = [], []
    for r in rules_block.get("rules") or []:
        if not r.get("applies"):
            continue
        if not r.get("active"):
            off.append(r["title"])
            continue
        status = r.get("status") or {}
        active.append({
            "id": r["id"], "title": r["title"], "summary": r.get("summary"), "level": r.get("levelLabel"),
            "limit": (r.get("levels") or {}).get(r.get("level"), {}).get("text"),
            "state": status.get("state"), "stateLabel": STATE_LABEL.get(status.get("state"), status.get("state")),
            "text": status.get("text"), "story": bool(r.get("story")),
        })
    board = []
    for o in real.get("boardObjectives") or []:
        progress = o.get("progress") or {}
        board.append({
            "category": o.get("category"), "text": o.get("text"), "importance": o.get("importance"),
            "state": progress.get("state"), "stateLabel": PROGRESS_LABEL.get(progress.get("state"), "Sin seguimiento automático"),
            "detail": progress.get("text") or None, "story": bool(o.get("story")),
        })
    story = rules_block.get("story")
    ext = next((r for r in rules_block.get("rules") or [] if r["id"] == "extracomunitarios"), None)
    frule = (ext or {}).get("foreign")
    foreign = {
        "title": ext["title"],
        "condition": frule.get("condition"),
        "scope": frule.get("scopeText") or frule.get("scope"),
        "realLimit": frule.get("limit"),
        "limit": (ext.get("levels") or {}).get(ext.get("level"), {}).get("text"),
        "status": (ext.get("status") or {}).get("text"),
        "active": bool(ext.get("active")),
    } if ext and frule else None
    market = rules_block.get("market") or {}
    return {
        "difficulty": rules_block.get("modeLabel"),
        "story": {"title": story.get("title"), "tagline": story.get("tagline"), "description": story.get("description")} if story else None,
        "active": active,
        "off": off,
        "violations": rules_block.get("violations") or [],
        "risk": rules_block.get("risk") or {"atRisk": [], "failing": []},
        "board": board,
        "foreign": foreign,
        "market": {
            "budget": (real.get("budget") or {}).get("maxTransfer"),
            "budgetLeft": market.get("budgetLeft"),
            "arrivals": market.get("arrivals"),
            "maxArrivals": market.get("maxArrivals"),
            "window": market.get("window"),
            "wageCap": market.get("wageCap"),
            "maxSingleFee": market.get("maxSingleFee"),
            "rivals": market.get("rivals") or [],
        },
    }


# --------------------------------------------------------------------------------------
# Entrada principal
# --------------------------------------------------------------------------------------

def build(edition: int, team: str, profile: str, *, real: dict | None = None) -> dict:
    """Contexto completo de la partida. Usa la plantilla editada de (edición, club, perfil)."""
    team = team.strip()
    profile = (profile or "default").strip() or "default"
    token = None
    if overlay.active() != (int(edition), team, profile):
        token = overlay.set_active((int(edition), team, profile))
    try:
        real = real or data.club_realism(edition, team)
        edited = overlay.load(edition, team, profile)
        players = data.players_for_club(edition, team)
        state = load_state(edition, team, profile)
        checkpoints = season_log.load(edition, team, profile)
        offset = int((edited or {}).get("seasonOffset") or 0)
        ctx = {
            "edition": edition,
            "team": team,
            "profileId": profile,
            "edited": edited is not None,
            "game": {
                "season": _season_label(edition, offset),
                "seasonOffset": offset,
                "careerSeason": state.season,
                "window": overlay.current_window(edited),
                "windowLabel": overlay.WINDOW_LABELS[overlay.current_window(edited)],
                # Nombre oficial de la liga en esa temporada (competitions.py); si no hay, el del dataset.
                "league": competitions.official_league((real.get("league") or {}).get("name"), 2000 + int(edition) - 1 + offset)
                or (real.get("league") or {}).get("name") or (real.get("league") or {}).get("short"),
                "prestige": real.get("prestige"),
                "squadSize": len(players),
                "best11": (real.get("prestige") or {}).get("best11"),
            },
            "standings": _standings(edition, team, checkpoints, real),
            # Historial por temporada: liga (nombre oficial) y hasta dónde se llegó en cada copa.
            "cupHistory": [
                {"season": cp.get("season"), "moment": cp.get("moment"), "league": cp.get("league"),
                 "position": cp.get("position"), "teams": cp.get("teams"), "cups": cp.get("cups") or []}
                for cp in checkpoints if cp.get("cups")
            ],
            "matches": _matches(state),
            "squadChanges": _squad_changes(edition, edited, players, state, real),
            "stats": _stats(checkpoints),
            "progression": _progression(edition, edited, players),
            "wageBill": wage_bill(real, players),
            "limits": limit_items(real, wage_bill(real, players)["total"]),
            "rules": _rules(real),
            "squad": _squad(players, real),
            # Bandeja del despacho: medidores, promesas, sucesos manuales y capítulos (memoria).
            "story": _story_brief(edition, team, profile),
            # Temporadas ya cerradas (resumen de cada cierre): historia pasada, no el presente.
            "closedSeasons": _closed_seasons(edition, team, profile),
            "notes": [
                "Apunta la clasificación y los top 5 al abrir el invierno o pasar de temporada (Editor › Temporada y ventanas)."
            ] if not checkpoints else [],
        }
        # Lo que reciben la IA y el chat (mismo cálculo que compact/facts).
        ctx["facts"] = facts(ctx)
        ctx["aiSummary"] = compact(ctx)
        return ctx
    finally:
        if token is not None:
            overlay.reset_active(token)


def _story_brief(edition: int, team: str, profile: str) -> dict | None:
    try:
        from . import inbox

        return inbox.brief(edition, team, profile)
    except Exception:
        return None


def _closed_seasons(edition: int, team: str, profile: str) -> list[str]:
    try:
        from . import season_review

        return season_review.history_brief(edition, team, profile)
    except Exception:
        return []


def _names(rows: list[dict] | None, unit: str = "") -> list[str]:
    return [f"{r.get('name')} {r.get('count')}{unit}" for r in rows or []]


def _move_text(m: dict, with_window: str | None = None) -> str:
    bits = [m["kindLabel"].lower()]
    if m.get("fee"):
        bits.append(money(m["fee"]))
    if m.get("overall"):
        bits.append(f"media {m['overall']}")
    if with_window:
        bits.append(with_window)
    return f"{m['name']} ({', '.join(bits)})"


def _player_text(p: dict) -> str:
    bits = [p.get("positions") or "?", f"{p.get('age')} años", f"{p.get('overall')}/{p.get('potential')}"]
    if p.get("wage"):
        bits.append(f"{money(p['wage'])}/sem")
    if p.get("contract"):
        bits.append(f"contrato hasta {p['contract']}")
    if p.get("role"):
        bits.append(p["role"].lower())
    if p.get("onLoan"):
        bits.append(f"cedido por {p.get('joinedFrom') or 'otro club'}")
    if p.get("fromAcademy"):
        bits.append("de la cantera")
    if p.get("status"):
        bits.append(p["status"].lower())
    return f"{p.get('name')} ({', '.join(bits)})"


def compact(ctx: dict) -> dict:
    """Resumen del contexto para los prompts de la IA y el chat (en español).

    Es lo mismo que enseña la sección «Contexto de la partida», sin recortes en los movimientos:
    antes solo se mandaban las 10 primeras llegadas y salidas y se perdía el mercado de invierno.
    """
    st = ctx["standings"]
    cur = st.get("current")
    changes = ctx["squadChanges"]
    stats = ctx["stats"]
    latest = stats.get("latest") or {}
    prog = ctx["progression"]
    rules = ctx["rules"]
    wage = ctx["wageBill"]
    market = rules.get("market") or {}
    by_window = {}
    for w in changes["windows"]:
        if not (w["arrivals"] or w["departures"]):
            continue
        by_window[w["label"]] = {
            "llegadas": [_move_text(m) for m in w["arrivals"]],
            "salidas": [_move_text(m) for m in w["departures"]],
            "gastado": money(w["spent"]),
            "ingresado": money(w["earned"]),
            **({"abierto": True} if w.get("open") else {}),
        }
    season_now = ctx["game"]["season"]
    previous = [f"{m['season']}: {_move_text(m)}" for m in changes.get("career") or [] if m.get("season") != season_now]
    change = changes.get("seasonChange") or {}
    matches = ctx["matches"]
    return {
        "club": ctx.get("team"),
        "temporadaPartida": season_now,
        "mercadoAbierto": ctx["game"]["windowLabel"],
        "liga": ctx["game"].get("league"),
        "prestigio": (ctx["game"].get("prestige") or {}).get("label"),
        "mediaOnceIdeal": ctx["game"].get("best11"),
        "clasificacion": {
            "prevista": st.get("predictedPosition"),
            "actual": cur.get("position") if cur else None,
            "equipos": cur.get("teams") if cur else None,
            "momento": f"{cur.get('momentLabel')} {cur.get('season')}" if cur else None,
            "tendencia": st.get("trend"),
            "lider": (cur.get("standings") or [None])[0] if cur else None,
            "historial": [f"{m['season']} {m['moment'] == 'winter' and 'invierno' or 'final'}: {m['position']}º" for m in st["moments"] if m.get("position")][-6:],
        },
        "partidos": {
            **{k: matches[k] for k in ("played", "wins", "draws", "losses")},
            "ultimos": [f"{m['opponent']} {m['result']}" + (" (derbi)" if m.get("rivalry") else "") for m in matches.get("last") or []],
        } if matches["played"] else None,
        "plantillaActual": [_player_text(p) for p in ctx.get("squad") or []],
        "cambiosPlantilla": {
            "porVentana": by_window,
            "gastadoTemporada": money(changes["spent"]),
            "ingresadoTemporada": money(changes["earned"]),
            "jugadores": f"{changes['size']['now']} ahora" + (f", {changes['size']['seasonStart']} al empezar la temporada" if changes["size"].get("seasonStart") is not None else ""),
            "cedidosFuera": [p.get("name") for p in changes.get("loanedOut") or []] or None,
            "salidasPrevistas": [f"{p['name']} ({p['overall']}): {'; '.join(p['reasons'])}" for p in changes.get("upcoming") or []] or None,
            "salidasAlCambiarDeTemporada": (
                {"temporada": change.get("season"), "salidas": [f"{r['name']} ({r['kindLabel'].lower()})" for r in change.get("departures") or []],
                 "renovados": change.get("renewed") or []}
                if change and (change.get("departures") or change.get("renewed")) else None
            ),
            "temporadasAnteriores": previous[:30] or None,
        },
        "mercado": {
            "presupuestoQueQueda": money(market["budgetLeft"]) if market.get("budgetLeft") is not None else None,
            "presupuestoFichajes": money(market.get("budget")) if market.get("budget") else None,
            "fichajesVentana": f"{market.get('arrivals')} de {market.get('maxArrivals')}" if market.get("maxArrivals") is not None else None,
            "sueldoMaximoFichaje": f"{money(market['wageCap'])}/sem" if market.get("wageCap") else None,
            "traspasoMaximo": money(market["maxSingleFee"]) if market.get("maxSingleFee") else None,
            "rivales": market.get("rivals") or None,
        },
        "goleadores": _names(latest.get("scorers")),
        "masPartidos": _names(latest.get("appearances")),
        "asistentes": _names(latest.get("assists")),
        "goleadoresCarrera": _names((stats.get("career") or {}).get("scorers")) or None,
        "masProgresan": [f"{r['name']} {r['startOverall']}→{r['overall']} (+{r['delta']})" for r in prog["risers"]],
        "bajanDeNivel": [f"{r['name']} {r['startOverall']}→{r['overall']}" for r in prog["fallers"]] or None,
        "cantera": [f"{p['name']} ({p['age']} años, {p['overall']}/{p['potential']})" for p in prog.get("academy") or []] or None,
        "masaSalarial": {
            "total": money(wage["total"]) + "/sem",
            "alEmpezarTemporada": money(wage["seasonStart"]) + "/sem" if wage.get("seasonStart") else None,
            "maxima": money(wage["limit"]) + "/sem" if wage["limit"] else None,
            "porQue": wage["limitSource"],
            "salarioDisponible": money(wage["available"]) + "/sem" if wage.get("available") else None,
        },
        "dificultad": rules.get("difficulty"),
        "historia": rules["story"]["title"] if rules.get("story") else None,
        "reglasActivas": [f"{r['title']}: {r['limit']} → {r['stateLabel']}" + (f" ({r['text']})" if r.get("text") else "") for r in rules.get("active") or []],
        "retosRotos": [f"{r['title']}: {r['text']}" for r in rules["risk"].get("failing") or []],
        "retosEnPeligro": [f"{r['title']}: {r['text']}" for r in rules["risk"].get("atRisk") or []],
        "objetivosJunta": [
            f"{o['text']} ({(o.get('importance') or '').lower()}): {o['stateLabel']}" + (f", {o['detail']}" if o.get("detail") else "")
            for o in rules.get("board") or []
        ],
        "cupoExtranjeros": (
            f"{rules['foreign']['limit']} Ahora: {rules['foreign']['status']}" if rules.get("foreign") else None
        ),
        # Temporadas cerradas: contexto del pasado. Lo de arriba es la temporada en curso.
        "temporadasCerradas": (
            {"nota": "Historia ya cerrada de temporadas anteriores; no es el estado actual.", "resumen": ctx["closedSeasons"]}
            if ctx.get("closedSeasons") else None
        ),
        # Lo que ha pasado en la bandeja del despacho y en los sucesos que apuntó el jugador.
        "historiaDeLaPartida": (
            {
                "medidores": story["meters"],
                "promesasAbiertas": story["openPromises"] or None,
                "reglasTemporales": story["rules"] or None,
                "objetivosExtraJunta": story["objectives"] or None,
                "sucesos": story["events"] or None,
                "capitulosAnteriores": story["chapters"] or None,
            }
            if (story := ctx.get("story")) else None
        ),
    }


def facts(ctx: dict) -> list[str]:
    """Frases cortas con lo más relevante de la partida (chat sin IA, Historias)."""
    out: list[str] = []
    cur = ctx["standings"].get("current")
    if cur and cur.get("position"):
        out.append(f"Vas {cur['position']}º de {cur.get('teams') or '?'} ({cur['momentLabel'].lower()} {cur['season']}).")
    elif ctx["standings"].get("predictedPosition"):
        out.append(f"La media del once te sitúa {ctx['standings']['predictedPosition']}º en la tabla prevista.")
    latest = ctx["stats"].get("latest") or {}
    if latest.get("scorers"):
        top = latest["scorers"][0]
        out.append(f"Tu máximo goleador es {top['name']} con {top['count']} goles.")
    if ctx["progression"]["risers"]:
        r = ctx["progression"]["risers"][0]
        out.append(f"{r['name']} es el que más ha progresado: de {r['startOverall']} a {r['overall']} de media.")
    changes = ctx["squadChanges"]
    arrivals = [m for w in changes["windows"] for m in w["arrivals"]]
    departures = [m for w in changes["windows"] for m in w["departures"]]
    if arrivals or departures:
        out.append(
            f"Esta temporada han llegado {len(arrivals)} jugadores y han salido {len(departures)}"
            f" (gastado {money(changes['spent'])}, ingresado {money(changes['earned'])})."
        )
    if departures:
        out.append("Salidas: " + ", ".join(f"{m['name']} ({m['kindLabel'].lower()})" for m in departures) + ".")
    change = changes.get("seasonChange") or {}
    if change.get("departures"):
        out.append(f"Al empezar la temporada {change.get('season')} se fueron: " + ", ".join(f"{r['name']} ({r['kindLabel'].lower()})" for r in change["departures"]) + ".")
    upcoming = changes.get("upcoming") or []
    if upcoming:
        out.append("Salidas previstas: " + ", ".join(f"{p['name']} ({p['reasons'][0].lower()})" for p in upcoming[:6]) + ".")
    wage = ctx["wageBill"]
    if wage["limit"]:
        out.append(f"Masa salarial {money(wage['total'])}/sem de un máximo de {money(wage['limit'])}/sem.")
    risk = ctx["rules"]["risk"]
    if risk.get("failing"):
        out.append("Retos que no cumples: " + ", ".join(r["title"] for r in risk["failing"]) + ".")
    if risk.get("atRisk"):
        out.append("Retos en peligro: " + ", ".join(r["title"] for r in risk["atRisk"]) + ".")
    story = ctx.get("story") or {}
    if story.get("meters"):
        out.append("Bandeja del despacho: " + ", ".join(f"{k} {v}/100" for k, v in story["meters"].items()) + ".")
    if story.get("openPromises"):
        out.append("Promesas abiertas: " + "; ".join(story["openPromises"]) + ".")
    return out


def storylines(ctx: dict) -> list[dict]:
    """Arcos narrativos sacados de lo que ha pasado en la partida (tipo «partida»)."""
    out: list[dict] = []
    st = ctx["standings"]
    cur = st.get("current")
    predicted = st.get("predictedPosition")
    if cur and cur.get("position") and predicted:
        diff = predicted - cur["position"]
        if diff >= 3:
            out.append({"type": "partida", "title": "Por encima de lo esperado",
                        "body": f"Vas {cur['position']}º cuando la media del once te situaba {predicted}º. La grada sueña y la junta empieza a pedir más."})
        elif diff <= -3:
            out.append({"type": "partida", "title": "La tabla aprieta",
                        "body": f"Vas {cur['position']}º y la plantilla daba para el {predicted}º. Cada partido pesa y el banquillo está en el foco."})
        else:
            out.append({"type": "partida", "title": "Donde se esperaba",
                        "body": f"{cur['position']}º en la tabla ({cur['momentLabel'].lower()}), en línea con lo previsto ({predicted}º). Toca dar un paso más."})
    latest = ctx["stats"].get("latest") or {}
    if latest.get("scorers"):
        top = latest["scorers"][0]
        out.append({"type": "partida", "title": f"El gol tiene nombre: {top['name']}",
                    "body": f"{top['name']} lleva {top['count']} goles. Su racha marca el ritmo del equipo y ya suena en otros mercados."})
    if ctx["progression"]["risers"]:
        r = ctx["progression"]["risers"][0]
        out.append({"type": "partida", "title": "El que más ha crecido",
                    "body": f"{r['name']} ha pasado de {r['startOverall']} a {r['overall']} de media. Pide minutos y, pronto, un contrato mejor."})
    risk = ctx["rules"]["risk"]
    if risk.get("atRisk") or risk.get("failing"):
        items = (risk.get("failing") or []) + (risk.get("atRisk") or [])
        out.append({"type": "partida", "title": "La junta vigila los números",
                    "body": f"{items[0]['title']}: {items[0]['text']}. Un movimiento en falso y el reto se rompe."})
    return out
