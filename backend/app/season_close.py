"""Preguntas de cierre de temporada: lo que la app no puede comprobar con los datos.

Antes de pasar de temporada, el Editor enseña un pop-up por cada asunto pendiente que solo
sabe el jugador:
  * promesas de palabra (de la bandeja) que vencen esta temporada o que ya te preguntaron,
  * retos «a tu criterio» (reglas de dificultad sin comprobación automática),
  * objetivos de la junta sin seguimiento automático (copa, liga y competición continental
    salen del cierre: no se preguntan),
  * encargos de la bandeja sin comprobación automática,
  * tus objetivos de la temporada que aún no marcaste como cumplidos.

Cada respuesta tiene consecuencias (las mismas que en la bandeja: medidores, junta, humor de los
jugadores) y queda en la historia de la partida: las notas pasan al capítulo de final de temporada
de la bandeja (memoria de la IA) y los veredictos al resumen de cierre. Se guardan aparte en
data/career_saves/<edición>/<club>/<perfil>/season_close.json, por temporada.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from .saves import save_dir

AUTO_BOARD = ("copa", "competición cont", "competicion cont", "éxito nacional", "exito nacional")
VERDICTS = {"yes": "Cumplido", "partial": "A medias", "no": "No cumplido"}
# Retos «a tu criterio»: lo que dice la junta si los respetaste o no.
RULE_EFFECTS = {"yes": [("board", 1)], "partial": [("board", -1)], "no": [("board", -3), ("fans", -1)]}
BOARD_POINTS = 4  # igual que BOARD_MARK_POINTS de la bandeja
METER_LABEL = {"board": "Junta", "dressing": "Vestuario", "fans": "Afición"}


def _path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / "season_close.json"


def _load(edition: int, team: str, profile: str) -> dict:
    path = _path(edition, team, profile)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except Exception:
        data = {}
    return data if isinstance(data, dict) else {}


def _save(edition: int, team: str, profile: str, data: dict) -> None:
    path = _path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def verdicts(edition: int, team: str, profile: str, offset: int) -> dict[str, dict]:
    return (_load(edition, team, profile).get(str(int(offset))) or {}).get("answers") or {}


def _effects_label(pairs: list[tuple[str, int]]) -> list[str]:
    return [f"{METER_LABEL[m]} {'+' if d > 0 else ''}{d}" for m, d in pairs]


def _labels(effects: list[dict] | None) -> list[str]:
    return [e.get("label") for e in effects or [] if e.get("label") and e.get("t") != "resolve"]


# --------------------------------------------------------------------------------------
# Preguntas
# --------------------------------------------------------------------------------------

def questions(edition: int, team: str, profile: str) -> dict:
    """Lo que hay que contestar antes de pasar de temporada (en orden de los pop-ups)."""
    from . import club_challenges, game_context, inbox, overlay, season_goals

    edited = overlay.load(edition, team, profile) or {}
    offset = int(edited.get("seasonOffset") or 0)
    answered = verdicts(edition, team, profile, offset)
    ctx = game_context.build(edition, team, profile)
    season = ctx["game"]["season"]
    out: list[dict] = []
    division = club_challenges.division_question(edition, team, profile)  # solo clubes con retos propios
    if division:
        out.append(division)

    state = inbox.load(edition, team, profile)
    if state:
        end_rank = inbox._closure_rank({"offset": offset, "moment": "end"})
        asking = {m.get("promise"): m for m in state.get("messages") or []
                  if m.get("kind") == "word_check" and m.get("status") == "pending" and m.get("promise")}
        for p in state.get("promises") or []:
            open_word = p.get("status") == "open" and p.get("kind") == "word" and inbox._closure_rank(p["due"]) <= end_rank
            if not (open_word or (p.get("status") == "asking" and p.get("id") in asking)):
                continue
            out.append({
                "key": f"promise:{p['id']}", "kind": "promise", "title": "¿Cumpliste tu palabra?",
                "text": p.get("text"), "context": f"Lo prometiste en {p.get('createdSeason') or 'esta temporada'}" + (f" ({p['player']['name']})" if p.get("player") else ""),
                "ifYes": _labels(p.get("onKept")), "ifNo": _labels(p.get("onBroken")),
                "ifPartial": ["La mitad del castigo"] if p.get("onBroken") else [],
                "partial": True,
            })
        for o in state.get("objectives") or []:
            if o.get("status") != "open" or inbox._closure_rank(o["due"]) > end_rank:
                continue
            if (o.get("check") or {}).get("kind") == "position":
                continue  # se comprueba sola con la clasificación del cierre
            out.append({
                "key": f"inboxobj:{o['id']}", "kind": "inbox_objective", "title": "Encargo de la bandeja",
                "text": o.get("text"), "context": "Te lo pidieron en la bandeja del despacho",
                "ifYes": _labels(o.get("onKept")), "ifNo": _labels(o.get("onBroken")), "partial": False,
            })

    for r in (ctx.get("rules") or {}).get("active") or []:
        if r.get("state") != "manual" or r["id"] == "junta":
            continue  # «Castigo de la junta» ya se contesta en el Editor (¿cumpliste los objetivos?)
        out.append({
            "key": f"rule:{r['id']}", "kind": "rule", "title": "Reto a tu criterio",
            "text": f"{r['title']}: {r.get('limit') or ''}".strip(": "), "context": r.get("text") or "La app no puede comprobarlo con los datos",
            "ifYes": _effects_label(RULE_EFFECTS["yes"]), "ifPartial": _effects_label(RULE_EFFECTS["partial"]),
            "ifNo": _effects_label(RULE_EFFECTS["no"]), "partial": True,
        })
    for o in (ctx.get("rules") or {}).get("board") or []:
        cat = str(o.get("category") or "").casefold()
        if o.get("state") in ("done", "pending") or cat.startswith(AUTO_BOARD):
            continue
        out.append({
            "key": f"board:{o.get('text')}", "kind": "board", "title": "Objetivo de la junta",
            "text": o.get("text"), "context": f"Importancia: {o.get('importance') or '—'}. Sin seguimiento automático.",
            "ifYes": [f"Junta +{BOARD_POINTS}"] if state else [], "ifNo": [f"Junta -{BOARD_POINTS}"] if state else [],
            "partial": False,
        })
    try:
        save_state = season_goals.load_live_state(edition, team, profile)
        for o in save_state.objectives:
            if str(o.get("season")) != str(save_state.season) or str(o.get("done")).lower() in ("1", "true", "yes"):
                continue
            out.append({
                "key": f"own:{o.get('id')}", "kind": "own", "title": "Tu objetivo de la temporada",
                "text": o.get("text"), "context": "Lo apuntaste en Objetivos y partidos" + (" (dorado)" if str(o.get("gold")).lower() in ("1", "true") else ""),
                "ifYes": ["Queda marcado como cumplido"], "ifNo": [], "partial": False,
            })
    except Exception:
        pass
    for q in out:
        q["answer"] = (answered.get(q["key"]) or {}).get("verdict")
    return {"season": season, "seasonOffset": offset, "questions": out, "pending": sum(1 for q in out if not q["answer"])}


# --------------------------------------------------------------------------------------
# Respuestas
# --------------------------------------------------------------------------------------

def _answer_division(edition: int, team: str, profile: str, key: str, move: str) -> dict:
    """División de la próxima temporada (up | stay | down). Si tu deber activo era ascender, aquí se juzga:
    marca el objetivo de liga de la junta como cumplido o fallado, con los mismos puntos que los demás."""
    from . import club_challenges, inbox, overlay

    offset = int((overlay.load(edition, team, profile) or {}).get("seasonOffset") or 0)
    if key != f"division:{offset}":
        raise ValueError("Esa pregunta es de otra temporada")
    season = inbox._season_label(edition, offset)
    with inbox._LOCK:
        store = _load(edition, team, profile)
        block = store.setdefault(str(offset), {"answers": {}})
        if key in block["answers"]:
            raise ValueError("Esa pregunta ya está respondida")
        res = club_challenges.answer_division(edition, team, profile, offset, move)
        applied: list[str] = []
        note = f"La próxima temporada el equipo juega en {res['label']}"
        state = inbox.load(edition, team, profile)
        if state is not None:
            if res["judged"]:
                state["boardChecks"] = [c for c in state["boardChecks"] if not (c["objective"] == res["text"] and c["season"] == season)]
                state["boardChecks"].insert(0, {"objective": res["text"], "category": "Éxito nacional", "status": "done" if res["met"] else "failed",
                                                "event": "closing", "source": "closing", "season": season,
                                                "note": "Según la división que apuntaste al cerrar la temporada", "at": inbox._now()})
                applied = [f"Junta {'+' if res['met'] else '-'}{BOARD_POINTS} al cerrar la temporada"]
                note += f". Deber del club «{res['text']}»: {'cumplido' if res['met'] else 'no cumplido'}"
            state.setdefault("closingNotes", []).append(note)
            inbox._history(state, note, season=season, window="end", kind="closure")
            inbox._store(edition, team, profile, state)
        block["answers"][key] = {"kind": "division", "text": note, "verdict": move, "verdictLabel": res["label"],
                                 "applied": applied, "at": datetime.now(timezone.utc).isoformat()}
        _save(edition, team, profile, store)
    return {"key": key, "verdict": move, "applied": applied, "note": note}


def answer(edition: int, team: str, profile: str, key: str, verdict: str) -> dict:
    """Aplica una respuesta (yes | partial | no) con sus consecuencias. Solo una vez por pregunta."""
    from . import game_context, inbox, overlay, season_goals
    from .saves import list_profiles, save_state, CareerSaveState

    if key.startswith("division:"):
        return _answer_division(edition, team, profile, key, verdict)
    if verdict not in VERDICTS:
        raise ValueError("Respuesta no válida")
    edited = overlay.load(edition, team, profile) or {}
    offset = int(edited.get("seasonOffset") or 0)
    store = _load(edition, team, profile)
    block = store.setdefault(str(offset), {"answers": {}})
    if key in block["answers"]:
        raise ValueError("Esa pregunta ya está respondida")
    kind, _, ident = key.partition(":")
    season = inbox._season_label(edition, offset)
    applied: list[str] = []
    text = ident
    note = ""

    with inbox._LOCK:
        state = inbox.load(edition, team, profile)
        if kind == "promise":
            if not state:
                raise ValueError("La bandeja no existe en esta partida")
            prom = next((p for p in state["promises"] if p.get("id") == ident), None)
            if not prom or prom.get("status") not in ("open", "asking"):
                raise ValueError("Esa promesa ya está cerrada")
            text = prom.get("text")
            status = {"yes": "kept", "partial": "partial", "no": "broken"}[verdict]
            notes = inbox._resolve_word(edition, team, profile, state, prom, status, "Lo contestaste al cerrar la temporada")
            prom["resolvedClosure"] = {"offset": offset, "moment": "end"}
            applied = prom.get("applied") or []
            note = notes[0] if notes else ""
        elif kind == "inbox_objective" or kind == "inboxobj":
            if not state:
                raise ValueError("La bandeja no existe en esta partida")
            obj = next((o for o in state["objectives"] if o.get("id") == ident), None)
            if not obj or obj.get("status") != "open":
                raise ValueError("Ese encargo ya está cerrado")
            text = obj.get("text")
            ok = verdict == "yes"
            obj["status"] = "done" if ok else "failed"
            obj["resolvedAt"] = inbox._now()
            obj["note"] = "Lo contestaste al cerrar la temporada"
            applied = inbox._apply_effects(edition, team, profile, state, obj["onKept"] if ok else obj["onBroken"], source={"objective": obj["id"]})
            obj["applied"] = applied
            note = f"Encargo {'cumplido' if ok else 'no cumplido'} (según tú): {text}" + (f" ({', '.join(applied)})" if applied else "")
        elif kind == "rule":
            rules = (game_context.build(edition, team, profile).get("rules") or {}).get("active") or []
            rule = next((r for r in rules if r["id"] == ident), None)
            text = rule["title"] if rule else ident
            if state:
                applied = inbox._apply_effects(edition, team, profile, state, [inbox.meter(m, d) for m, d in RULE_EFFECTS[verdict]], source={"closingRule": ident})
            note = f"Reto «{text}» {VERDICTS[verdict].lower()} según tú" + (f" ({', '.join(applied)})" if applied else "")
        elif kind == "board":
            text = ident
            if state and verdict != "partial":
                state["boardChecks"] = [c for c in state["boardChecks"] if not (c["objective"] == text and c["season"] == season)]
                state["boardChecks"].insert(0, {"objective": text, "category": None, "status": "done" if verdict == "yes" else "failed",
                                                "event": "closing", "source": "closing", "season": season,
                                                "note": "Lo contestaste al cerrar la temporada", "at": inbox._now()})
                applied = [f"Junta {'+' if verdict == 'yes' else '-'}{BOARD_POINTS} al cerrar la temporada"]
            note = f"Objetivo de la junta «{text}»: {VERDICTS[verdict].lower()} según tú"
        elif kind == "own":
            st = season_goals.load_live_state(edition, team, profile)
            objs = [dict(o) for o in st.objectives]
            hit = next((o for o in objs if str(o.get("id")) == ident), None)
            if not hit:
                raise ValueError("Ese objetivo ya no existe")
            text = hit.get("text")
            if verdict == "yes":
                hit["done"] = True
                name = next((p["profileName"] for p in list_profiles(edition, team) if p["profileId"] == profile), profile)
                save_state(edition, team, profile, name, CareerSaveState(season=st.season, objectives=objs, matches=st.matches, transactions=st.transactions))
            note = f"Tu objetivo «{text}»: {VERDICTS[verdict].lower()}"
        else:
            raise ValueError("Pregunta desconocida")
        if state is not None:
            # Las notas entran en el capítulo de final de temporada de la bandeja (memoria de la IA).
            state.setdefault("closingNotes", []).append(note)
            inbox._history(state, note, season=season, window="end", kind="closure")
            inbox._store(edition, team, profile, state)

    block["answers"][key] = {"kind": kind, "text": text, "verdict": verdict, "verdictLabel": VERDICTS[verdict],
                             "applied": applied, "at": datetime.now(timezone.utc).isoformat()}
    _save(edition, team, profile, store)
    return {"key": key, "verdict": verdict, "applied": applied, "note": note}
