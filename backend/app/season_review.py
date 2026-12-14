"""Resumen de cierre de temporada (el pop-up que sale al pasar de temporada).

Al pasar de temporada se hace una foto de la temporada que se cierra ANTES de tocar la plantilla
(clasificación, copas, goleadores, reglas y retos, objetivos de la junta y de la partida, mercado,
medidores…) y, después del avance, se le añade lo que pasa en el cambio de año (renovaciones,
salidas libres, retiradas, cesiones, recorte de la junta, evolución de las medias de la temporada
entera, edad media y valor) y lo que trae la temporada nueva.

Se guarda en data/career_saves/<edición>/<club>/<perfil>/season_reviews.json, uno por cierre,
con la marca «seen»: el pop-up sale una sola vez por cierre. Los cerrados quedan como historia:
`history_brief` los resume para la IA y el chat como temporadas pasadas (contexto, no presente).
Las promesas de la bandeja se resuelven en segundo plano después del avance, así que se leen en
vivo al abrir el resumen.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from .saves import load_state, save_dir

MAX_REVIEWS = 40
PROMISE_LABEL = {
    "open": "Pendiente", "asking": "Te preguntan si la cumpliste", "kept": "Cumplida", "broken": "Incumplida",
    "unknown": "Sin poder comprobar", "cancelled": "Cancelada",
}


def _path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / "season_reviews.json"


def load(edition: int, team: str, profile: str) -> list[dict]:
    path = _path(edition, team, profile)
    if not path.is_file():
        return []
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return rows if isinstance(rows, list) else []


def _store(edition: int, team: str, profile: str, rows: list[dict]) -> None:
    path = _path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows[:MAX_REVIEWS], ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _squad_numbers(players: list[dict]) -> dict:
    ages = [_int(p.get("age")) for p in players if _int(p.get("age"))]
    ovrs = sorted((_int(p.get("overall")) for p in players if _int(p.get("overall"))), reverse=True)
    best = ovrs[:11]
    return {
        "size": len(players),
        "avgAge": round(sum(ages) / len(ages), 1) if ages else None,
        "avgOverall": round(sum(ovrs) / len(ovrs), 1) if ovrs else None,
        "best11": round(sum(best) / len(best), 1) if best else None,
        "value": sum(_int(p.get("value")) for p in players),
        "wageBill": sum(_int(p.get("wage")) for p in players),
    }


# --------------------------------------------------------------------------------------
# Antes del avance: foto de la temporada que se cierra
# --------------------------------------------------------------------------------------

def capture_closing(edition: int, team: str, profile: str, current: dict) -> dict:
    """Foto de la temporada que termina. Se llama antes de overlay.advance_season."""
    from . import game_context

    offset = int(current.get("seasonOffset") or 0)
    snap: dict[str, Any] = {"seasonOffset": offset}
    # Media de cada jugador al empezar la temporada (sin la media temporada del invierno) y ahora.
    snap["players"] = {
        str(p.get("id") or p.get("name")): {
            "name": p.get("name"), "age": _int(p.get("age")), "positions": p.get("positions"),
            "overall": _int(p.get("overall")), "potential": _int(p.get("potential")),
            "winterDelta": _int(p.get("winterDelta")), "value": _int(p.get("value")),
            "fromAcademy": bool(p.get("fromAcademy")), "onLoan": bool(p.get("onLoan")),
        }
        for p in current.get("players") or []
    }
    snap["numbersBefore"] = _squad_numbers(current.get("players") or [])
    snap["seasonStartRef"] = {k: v for k, v in (current.get("seasonStart") or {}).items() if k != "wages"}
    winter = current.get("lastWinter") or {}
    snap["winter"] = {"season": winter.get("season"), "valueBefore": winter.get("valueBefore"), "valueAfter": winter.get("valueAfter")} if winter else None
    try:
        state = load_state(edition, team, profile)
        snap["careerSeason"] = state.season
        snap["objectives"] = [
            {"text": o.get("text"), "done": str(o.get("done")).lower() in ("1", "true", "yes"), "gold": str(o.get("gold")).lower() in ("1", "true", "yes")}
            for o in state.objectives if _int(o.get("season"), -1) == int(state.season)
        ]
    except Exception:
        snap["careerSeason"], snap["objectives"] = None, []
    try:
        ctx = game_context.build(edition, team, profile)
    except Exception as error:  # el resumen no debe impedir pasar de temporada
        snap["contextError"] = str(error)
        return snap
    snap["season"] = ctx["game"]["season"]
    snap["league"] = ctx["game"].get("league")
    st = ctx["standings"]
    final = next((m for m in reversed(st.get("moments") or []) if m.get("seasonOffset") == offset and m.get("moment") == "end"), None)
    winter_pos = next((m for m in st.get("moments") or [] if m.get("seasonOffset") == offset and m.get("moment") == "winter"), None)
    snap["standings"] = {
        "position": (final or {}).get("position"),
        "teams": (final or {}).get("teams"),
        "champion": ((final or {}).get("standings") or [None])[0],
        "top": ((final or {}).get("standings") or [])[:4],
        "predicted": st.get("predictedPosition"),
        "winterPosition": (winter_pos or {}).get("position"),
    }
    season_label = ctx["game"]["season"]
    snap["cups"] = next((c.get("cups") for c in ctx.get("cupHistory") or [] if c.get("season") == season_label and c.get("moment") == "end"), None) or []
    latest = (ctx.get("stats") or {}).get("latest") or {}
    snap["stats"] = {k: latest.get(k) or [] for k in ("scorers", "appearances", "assists")} if latest.get("season") == season_label else None
    m = ctx.get("matches") or {}
    snap["matches"] = {k: m.get(k) for k in ("played", "wins", "draws", "losses")} if m.get("played") else None
    rules = ctx.get("rules") or {}
    snap["rules"] = {
        "difficulty": rules.get("difficulty"),
        "story": (rules.get("story") or {}).get("title"),
        "active": [
            {"title": r["title"], "level": r.get("level"), "limit": r.get("limit"), "state": r.get("state"),
             "stateLabel": r.get("stateLabel"), "text": r.get("text")}
            for r in rules.get("active") or []
        ],
        "failing": [{"title": r.get("title"), "text": r.get("text")} for r in (rules.get("risk") or {}).get("failing") or []],
        "atRisk": [{"title": r.get("title"), "text": r.get("text")} for r in (rules.get("risk") or {}).get("atRisk") or []],
        "board": [
            {"text": o.get("text"), "importance": o.get("importance"), "state": o.get("state"),
             "stateLabel": o.get("stateLabel"), "detail": o.get("detail")}
            for o in rules.get("board") or []
        ],
    }
    # Lo que contestaste en los pop-ups de cierre: sustituye «a tu criterio» / «sin seguimiento».
    try:
        from . import season_close

        answers = season_close.verdicts(edition, team, profile, offset)
    except Exception:
        answers = {}
    snap["closingAnswers"] = list(answers.values())
    tone = {"yes": ("ok", "done"), "partial": ("warn", "pending"), "no": ("bad", "failed")}
    for r, raw in zip(snap["rules"]["active"], [x for x in rules.get("active") or []]):
        got = answers.get(f"rule:{raw['id']}")
        if got:
            r["state"], r["stateLabel"] = tone[got["verdict"]][0], f"{got['verdictLabel']} (según tú)"
            if got["verdict"] == "no":
                snap["rules"]["failing"].append({"title": r["title"], "text": "No lo cumpliste (según tú)"})
    for o in snap["rules"]["board"]:
        got = answers.get(f"board:{o['text']}")
        if got:
            o["state"], o["stateLabel"] = tone[got["verdict"]][1], f"{got['verdictLabel']} (según tú)"
        changes = ctx.get("squadChanges") or {}
    snap["market"] = {
        "windows": [
            {"label": w["label"], "arrivals": [a.get("name") for a in w["arrivals"]], "departures": [d.get("name") for d in w["departures"]],
             "spent": w["spent"], "earned": w["earned"]}
            for w in changes.get("windows") or [] if w["arrivals"] or w["departures"]
        ],
        "spent": changes.get("spent") or 0,
        "earned": changes.get("earned") or 0,
    }
    story = ctx.get("story") or {}
    snap["meters"] = story.get("meters") or None
    snap["storyRules"] = story.get("rules") or []
    return snap


# --------------------------------------------------------------------------------------
# Después del avance: lo que pasa en el cambio de año y lo que trae la temporada nueva
# --------------------------------------------------------------------------------------

def _evolution(before: dict[str, dict], after_players: list[dict], summary: dict) -> dict:
    """Media al empezar la temporada (descontando lo del invierno) frente a la de la nueva."""
    rows = []
    for p in after_players:
        key = str(p.get("id") or p.get("name"))
        old = before.get(key)
        if not old:
            continue
        start = old["overall"] - old["winterDelta"]
        now = _int(p.get("overall"))
        rows.append({
            "id": p.get("id"), "name": p.get("name"), "age": _int(p.get("age")), "positions": p.get("positions"),
            "from": start, "winter": old["overall"] if old["winterDelta"] else None, "to": now, "delta": now - start,
            "potential": _int(p.get("potential")), "fromAcademy": bool(p.get("fromAcademy")),
        })
    risers = sorted([r for r in rows if r["delta"] > 0], key=lambda r: (-r["delta"], -r["to"]))
    fallers = sorted([r for r in rows if r["delta"] < 0], key=lambda r: (r["delta"], -r["to"]))
    return {
        "risers": risers[:10],
        "fallers": fallers[:8],
        "same": sum(1 for r in rows if r["delta"] == 0),
        "avgDelta": round(sum(r["delta"] for r in rows) / len(rows), 2) if rows else None,
        "counted": len(rows),
        # Los que se fueron al cambiar de año no salen aquí: su última media está en «salidas».
    }


def record(edition: int, team: str, profile: str, closing: dict, summary: dict, current: dict, extra: dict | None = None) -> dict:
    """Guarda el resumen del cierre (sustituye otro del mismo cierre si existía) y lo devuelve."""
    players = current.get("players") or []
    new_offset = int(current.get("seasonOffset") or 0)
    budget = current.get("budget") or {}
    next_end = None
    try:
        from . import ages

        next_end = ages.first_start_year(edition) + new_offset + 1
    except Exception:
        pass
    expiring = []
    if next_end:
        for p in players:
            c = str(p.get("contract") or "").strip()
            if c.replace(".", "", 1).isdigit() and int(float(c)) <= next_end and not p.get("onLoan"):
                expiring.append({"id": p.get("id"), "name": p.get("name"), "age": _int(p.get("age")), "overall": _int(p.get("overall")), "until": int(float(c))})
    expiring.sort(key=lambda r: -r["overall"])
    turning_vet = [p.get("name") for p in players if _int(p.get("age")) == 30]
    review = {
        "id": f"sr-{uuid.uuid4().hex[:10]}",
        "at": datetime.now(timezone.utc).isoformat(),
        "seen": False,
        "closedOffset": int(closing.get("seasonOffset") or 0),
        "closedSeason": closing.get("season"),
        "careerSeason": closing.get("careerSeason"),
        "newSeason": summary.get("season"),
        "newOffset": new_offset,
        "league": closing.get("league"),
        "standings": closing.get("standings"),
        "cups": closing.get("cups") or [],
        "stats": closing.get("stats"),
        "matches": closing.get("matches"),
        "rules": closing.get("rules"),
        "objectives": closing.get("objectives") or [],
        "boardMet": (extra or {}).get("boardMet"),
        "boardPenalty": summary.get("boardPenalty"),
        "market": closing.get("market"),
        "meters": closing.get("meters"),
        "storyRules": closing.get("storyRules") or [],
        "closingAnswers": closing.get("closingAnswers") or [],
        "evolution": _evolution(closing.get("players") or {}, players, summary),
        "rollover": {k: summary.get(k) or [] for k in ("renewed", "leaving", "retiring", "loansEnded", "loansBack")},
        "numbers": {"before": closing.get("numbersBefore"), "after": _squad_numbers(players)},
        "next": {
            "season": summary.get("season"),
            "budget": budget.get("maxTransfer"),
            "wageBudget": budget.get("maxWage"),
            "expiring": expiring[:12],
            "expiringUntil": next_end,
            "turning30": turning_vet,
            "academy": len(current.get("academy") or []),
        },
    }
    review["celebration"] = _celebration(edition, team, review)
    # Texto de puente para el pop-up de presupuesto: cierra la temporada como recuerdo y
    # abre la nueva (se calcula aquí para no rehacerlo en el frontend).
    review["bridge"] = _bridge_text(review)
    if closing.get("contextError"):
        review["note"] = "No se pudo leer todo el contexto de la temporada: " + closing["contextError"]
    rows = [r for r in load(edition, team, profile) if int(r.get("closedOffset") or -1) != review["closedOffset"]]
    rows.insert(0, review)
    _store(edition, team, profile, rows)
    return review


def _bridge_text(review: dict) -> list[str]:
    """Para el último pop-up (presupuesto de la temporada nueva): 2-4 frases que cierran la
    temporada que se va como recuerdo y dan paso, por su nombre, a la que empieza."""
    closed = review.get("closedSeason") or "la temporada anterior"
    new = review.get("newSeason") or "la temporada nueva"
    league = review.get("league") or "la liga"
    st = review.get("standings") or {}
    cel = review.get("celebration") or {}
    lines: list[str] = []

    if cel.get("titles"):
        names = " y ".join(t["name"] for t in cel["titles"][:2])
        lines.append(f"La {closed} queda en la memoria del club: {names}. La afición todavía lo celebra.")
    elif st.get("position"):
        pos, teams, pred = st["position"], st.get("teams"), st.get("predicted")
        where = f"{pos}º" + (f" de {teams}" if teams else "") + f" en {league}"
        if pred and pos < pred:
            lines.append(f"La {closed} se cierra {where}, por encima de lo que se esperaba ({pred}º). Un paso adelante que ya es historia.")
        elif pred and pos > pred:
            lines.append(f"La {closed} se cierra {where}, por debajo de lo previsto ({pred}º). Queda atrás, pero pesa en lo que se espera ahora.")
        else:
            lines.append(f"La {closed} se cierra {where}.")
    else:
        lines.append(f"La {closed} queda atrás, archivada ya como historia del club.")

    evo = review.get("evolution") or {}
    if evo.get("risers"):
        r = evo["risers"][0]
        lines.append(f"{r['name']} se despide de la temporada como el que más ha crecido ({r['from']}→{r['to']}): ya se nota en la plantilla.")

    roll = review.get("rollover") or {}
    gone = [p.get("name") for p in (roll.get("leaving") or []) + (roll.get("retiring") or [])]
    if gone:
        extra = f" y {len(gone) - 3} más" if len(gone) > 3 else ""
        lines.append("El vestuario despide a " + ", ".join(gone[:3]) + extra + ".")

    lines.append(f"Todo eso queda atrás. Ahora toca mirar adelante: empieza la {new}. Antes de fichar o vender a nadie, fija el presupuesto con el que afrontas el mercado de verano.")
    return lines


def _celebration(edition: int, team: str, review: dict) -> dict | None:
    """Lo que se celebra después del resumen: títulos, posición en liga y plaza continental."""
    from . import competitions

    st = review.get("standings") or {}
    pos = st.get("position")
    titles = [{"name": c.get("name"), "kind": c.get("kind")} for c in review.get("cups") or [] if c.get("result") == "Campeón"]
    finals = [{"name": c.get("name"), "kind": c.get("kind")} for c in review.get("cups") or [] if c.get("result") == "Final"]
    league = review.get("league") or "la liga"
    if pos == 1:
        titles.insert(0, {"name": league, "kind": "league"})
    start = 2000 + int(edition) - 1 + int(review.get("closedOffset") or 0)
    spot = competitions.continental_spot(competitions.club_league(edition, team), pos, start, review.get("cups") or [])
    beat = bool(pos and st.get("predicted") and st["predicted"] - pos >= 3)
    if not (titles or spot or beat or (pos and pos <= 3)):
        return None
    return {
        "titles": titles, "finals": finals, "position": pos, "teams": st.get("teams"), "league": league,
        "predicted": st.get("predicted"), "overPerformed": beat, "continental": spot,
    }


# --------------------------------------------------------------------------------------
# Lectura (pop-up) y marca de visto
# --------------------------------------------------------------------------------------

def _effects_text(effects: list[dict] | None) -> list[str]:
    return [e.get("label") for e in effects or [] if e.get("label") and e.get("t") != "resolve"]


def _promises(edition: int, team: str, profile: str, offset: int, sync: bool = False) -> dict | None:
    """Promesas, encargos y reglas temporales de la bandeja en esa temporada, con su impacto.

    Las que vencían en la temporada se cierran en la revisión del final de temporada (cumplidas o
    incumplidas, con su premio o castigo ya aplicado). Las de palabra que la app no puede comprobar
    quedan «por confirmar» y se pueden responder desde el pop-up. Las que vencen más adelante se
    arrastran a la temporada nueva. Con sync=True se fuerza la revisión si aún no se ha hecho.
    """
    try:
        from . import inbox

        state = inbox.load(edition, team, profile)
        closure = {"offset": offset, "moment": "end"}
        if state and sync and closure not in (state.get("processed") or []):
            state = inbox.sync(edition, team, profile)
    except Exception:
        return None
    if not state:
        return None
    off = lambda item, key="due": int(((item.get(key) or {}).get("offset", -1)))  # noqa: E731
    asking = {m.get("promise"): m.get("id") for m in state.get("messages") or []
              if m.get("kind") == "word_check" and m.get("status") == "pending" and m.get("promise")}
    closed, carried = [], []
    for p in state.get("promises") or []:
        if p.get("status") == "cancelled":
            continue
        made_here = int(((p.get("source") or {}).get("seasonOffset", -1))) == offset
        row = {
            "id": p.get("id"), "text": p.get("text"), "status": p.get("status"),
            "statusLabel": {**PROMISE_LABEL, "partial": "Cumplida a medias"}.get(p.get("status"), p.get("status")),
            "note": p.get("note"), "applied": p.get("applied") or [],
            "ifKept": _effects_text(p.get("onKept")), "ifBroken": _effects_text(p.get("onBroken")),
            "player": (p.get("player") or {}).get("name"), "messageId": asking.get(p.get("id")),
            "due": inbox._closure_label(edition, p["due"]) if p.get("due") else None,
            "madeIn": p.get("createdSeason"),
        }
        if off(p) == offset or (p.get("resolvedClosure") or {}).get("offset") == offset:
            closed.append(row)
        elif off(p) > offset and p.get("status") == "open" and (made_here or off(p) == offset + 1):
            carried.append(row)
    objectives = [
        {"text": o.get("text"), "status": o.get("status"), "note": o.get("note"), "applied": o.get("applied") or [],
         "statusLabel": {"done": "Cumplido", "failed": "No cumplido", "open": "Pendiente", "unknown": "Sin poder comprobar"}.get(o.get("status"), o.get("status"))}
        for o in state.get("objectives") or [] if off(o) == offset
    ]
    rules = [
        {"text": r.get("text"), "status": r.get("status"),
         "statusLabel": {"expired": "Terminada", "broken": "Rota", "active": "Sigue vigente"}.get(r.get("status"), r.get("status"))}
        for r in state.get("rules") or [] if off(r, "until") == offset or (r.get("status") == "active" and off(r, "until") > offset)
    ]
    processed = {"offset": offset, "moment": "end"} in (state.get("processed") or [])
    chapter = next((c.get("summary") for c in state.get("chapters") or [] if (c.get("closure") or {}) == {"offset": offset, "moment": "end"}), None)
    season = inbox._season_label(edition, offset)
    drift = next((h.get("text") for h in state.get("history") or []
                  if h.get("season") == season and "medidores vuelven" in str(h.get("text") or "")), None)
    moods = [
        {"name": m.get("name"), "label": m.get("label"), "reason": m.get("reason")}
        for m in (state.get("moods") or {}).values() if "Promesa" in str(m.get("reason") or "")
    ]
    return {
        "boardChecks": [c for c in state.get("boardChecks") or [] if c.get("season") == season],
        "promises": closed, "carried": carried, "objectives": objectives, "rules": rules,
        "processed": processed, "chapter": chapter, "drift": drift, "moods": moods[:8],
        "meters": {inbox.METERS.get(k, k): v for k, v in (state.get("meters") or {}).items()},
    }


def enrich(edition: int, team: str, profile: str, review: dict | None, sync: bool = False) -> dict | None:
    if not review:
        return None
    ib = _promises(edition, team, profile, int(review.get("closedOffset") or 0), sync=sync)
    out = {**review, "inbox": ib}
    # Objetivos de la junta que la bandeja marcó con el cierre (copa, liga, competición continental).
    checks = {c.get("objective"): c for c in (ib or {}).pop("boardChecks", []) or []}
    if checks and (review.get("rules") or {}).get("board"):
        board = []
        for o in review["rules"]["board"]:
            c = checks.get(o.get("text"))
            if c and "según tú" not in str(o.get("stateLabel")):
                done = c.get("status") == "done"
                o = {**o, "state": "done" if done else "failed", "stateLabel": "Cumplido" if done else "No cumplido",
                     "detail": c.get("note") or o.get("detail")}
            board.append(o)
        out["rules"] = {**review["rules"], "board": board}
    return out


def pending(edition: int, team: str, profile: str) -> dict | None:
    review = next((r for r in load(edition, team, profile) if not r.get("seen")), None)
    # Antes de enseñarlo, la bandeja cierra las promesas de la temporada (si no lo ha hecho ya).
    return enrich(edition, team, profile, review, sync=True)


def get(edition: int, team: str, profile: str, review_id: str | None = None) -> dict | None:
    rows = load(edition, team, profile)
    review = next((r for r in rows if r.get("id") == review_id), None) if review_id else (rows[0] if rows else None)
    return enrich(edition, team, profile, review)


def mark_seen(edition: int, team: str, profile: str, review_id: str) -> bool:
    rows = load(edition, team, profile)
    hit = False
    for r in rows:
        if r.get("id") == review_id and not r.get("seen"):
            r["seen"] = True
            r["seenAt"] = datetime.now(timezone.utc).isoformat()
            hit = True
    if hit:
        _store(edition, team, profile, rows)
    return hit


def index(edition: int, team: str, profile: str) -> list[dict]:
    return [{"id": r.get("id"), "closedSeason": r.get("closedSeason"), "newSeason": r.get("newSeason"), "seen": bool(r.get("seen"))}
            for r in load(edition, team, profile)]


# --------------------------------------------------------------------------------------
# Historia cerrada para la IA y el chat
# --------------------------------------------------------------------------------------

def line(review: dict) -> str:
    """Una frase por temporada cerrada (pasado: no es el estado actual de la partida)."""
    bits = [f"{review.get('closedSeason')} (temporada cerrada)"]
    st = review.get("standings") or {}
    if st.get("position"):
        bits.append(f"{st['position']}º" + (f" de {st['teams']}" if st.get("teams") else "") + f" en {review.get('league') or 'liga'}" + (f", previsto {st['predicted']}º" if st.get("predicted") else ""))
    cups = [f"{c.get('name')}: {c.get('result')}" for c in review.get("cups") or [] if c.get("result")]
    if cups:
        bits.append("copas " + ", ".join(cups))
    scorers = ((review.get("stats") or {}).get("scorers") or [])[:1]
    if scorers:
        bits.append(f"máximo goleador {scorers[0]['name']} ({scorers[0]['count']})")
    rules = review.get("rules") or {}
    said = [x for x in review.get("closingAnswers") or [] if x.get("kind") in ("rule", "promise")]
    if said:
        bits.append("al cierre dijiste: " + ", ".join(f"{x['text']} ({x['verdictLabel'].lower()})" for x in said[:6]))
    if rules.get("failing"):
        bits.append("retos rotos: " + ", ".join(r["title"] for r in rules["failing"]))
    elif rules.get("active"):
        bits.append("retos cumplidos")
    board = [o for o in rules.get("board") or [] if o.get("state") == "done"]
    if rules.get("board"):
        bits.append(f"objetivos de la junta {len(board)}/{len(rules['board'])}")
    if review.get("boardPenalty"):
        bits.append(f"la junta recortó el presupuesto un {int(review['boardPenalty']['cut'] * 100)}%")
    evo = review.get("evolution") or {}
    if evo.get("risers"):
        r = evo["risers"][0]
        bits.append(f"más progresó {r['name']} ({r['from']}→{r['to']})")
    roll = review.get("rollover") or {}
    gone = [p.get("name") for p in (roll.get("leaving") or []) + (roll.get("retiring") or [])]
    if gone:
        bits.append("se fueron " + ", ".join(gone[:6]))
    return "; ".join(bits) + "."


def history_brief(edition: int, team: str, profile: str, limit: int = 5) -> list[str]:
    return [line(r) for r in load(edition, team, profile)[:limit]]
