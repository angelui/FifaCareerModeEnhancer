"""Historia de la carrera: arcos narrativos vivos y capítulos.

Todo sale de lo que ya guarda la Bandeja (story_state.json) y la partida editada: rivales elegidos,
sucesos apuntados, movimientos, promesas, ánimo de los jugadores, medidores y cierres. No hay
plantillas fijas: si algo no ha pasado en tu partida, su arco no aparece.

Lo único que se guarda aquí es aditivo dentro de story_state.json:
- ``followedArcs``: ids de arcos que sigues (salen destacados en Inicio);
- ``chapters[i].chronicle``: crónica de un capítulo redactada una vez (IA o plantilla).
"""
from __future__ import annotations

import re
from typing import Any

from . import inbox, overlay

STATUS_LABEL = {"ongoing": "En curso", "risk": "En riesgo", "good": "Resuelto bien", "bad": "Resuelto mal"}
TYPE_LABEL = {
    "rivalry": "Rivalidad", "signing": "Fichaje", "sale": "Venta", "youth": "Cantera", "mood": "Vestuario",
    "league": "Liga y copas", "board": "Junta", "profile": "Tu perfil",
}
MOVE_IN = ("move_signing", "move_free_in", "move_loan_in")
_METERS_RE = re.compile(r"Junta (-?\d+), Vestuario (-?\d+), Afición (-?\d+)")


# --------------------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------------------

def _now_game(edition: int, team: str, profile: str) -> dict:
    edited = overlay.load(edition, team, profile) or {}
    offset = int(edited.get("seasonOffset") or 0)
    window = overlay.current_window(edited)
    nxt = inbox.next_closure(offset, window)
    return {"offset": offset, "window": window, "season": inbox._season_label(edition, offset),
            "next": nxt, "nextLabel": inbox._closure_label(edition, nxt), "edited": edited}


def _window_label(window: str | None) -> str:
    return inbox.WINDOW_LABEL.get(window or "summer", window or "")


def _milestone(label: str, *, season: str | None, window: str | None, at: str | None = None,
               message: str | None = None, tone: str = "") -> dict:
    if window in inbox.MOMENT_LABEL and window != "winter":
        when = f"{season} · {inbox.MOMENT_LABEL[window]}" if season else inbox.MOMENT_LABEL[window]
    elif window:
        when = f"{season} · mercado de {_window_label(window)}" if season else f"mercado de {_window_label(window)}"
    else:
        when = season or ""
    return {"label": label, "season": season, "window": window, "windowLabel": _window_label(window), "when": when,
            "at": at, "messageId": message, "tone": tone}


def _msg_milestone(msg: dict, prefix: str = "") -> dict:
    """Hito a partir de un mensaje: la pregunta y, si la respondiste, tu respuesta."""
    who = msg.get("speaker") or msg.get("senderLabel") or ""
    if msg.get("status") == "answered":
        label = f"{prefix}{who}: «{msg.get('aiSubject') or msg.get('subject')}» → respondiste «{(msg.get('answer') or {}).get('label', '')}»"
    else:
        label = f"{prefix}{who}: «{msg.get('aiSubject') or msg.get('subject')}» " + ("(caducó sin respuesta)" if msg.get("status") == "expired" else "(sin responder)")
    return _milestone(label, season=msg.get("season"), window=msg.get("window"),
                      at=(msg.get("answer") or {}).get("at") or msg.get("createdAt"), message=msg["id"],
                      tone="" if msg.get("status") == "answered" else "warn")


def _promise_ms(edition: int, p: dict) -> dict:
    status = {"open": "abierta", "kept": "cumplida", "broken": "incumplida", "asking": "pendiente de confirmar",
              "partial": "cumplida a medias", "cancelled": "cancelada", "unknown": "sin datos"}.get(p.get("status"), p.get("status"))
    tone = {"kept": "ok", "broken": "bad", "partial": "warn", "asking": "warn"}.get(p.get("status"), "")
    src = p.get("source") or {}
    return _milestone(f"Promesa: {p['text']} — {status} (vence: {inbox._closure_label(edition, p['due'])})",
                      season=src.get("season") or p.get("createdSeason"), window=src.get("window") or p.get("createdWindow"),
                      at=p.get("resolvedAt") or p.get("createdAt"), message=src.get("message"), tone=tone)


def _promise_status(promises: list[dict], game: dict) -> str | None:
    """Estado de un arco según sus promesas: rota → mal; abierta que vence en el próximo cierre → en riesgo."""
    if not promises:
        return None
    if any(p.get("status") == "broken" for p in promises):
        return "bad"
    open_ = [p for p in promises if p.get("status") in ("open", "asking")]
    if open_:
        due_next = any(inbox._closure_rank(p["due"]) <= inbox._closure_rank(game["next"]) for p in open_)
        return "risk" if due_next else "ongoing"
    if all(p.get("status") in ("kept", "partial") for p in promises):
        return "good"
    return None


def _next_from_promises(edition: int, promises: list[dict]) -> dict | None:
    open_ = sorted((p for p in promises if p.get("status") in ("open", "asking")), key=lambda p: inbox._closure_rank(p["due"]))
    if not open_:
        return None
    p = open_[0]
    return {"text": f"Te queda por cumplir: {p['text'][:1].lower() + p['text'][1:]} antes del {inbox._closure_label(edition, p['due'])}",
            "promiseId": p["id"]}


def _arc(arc_id: str, kind: str, title: str, *, status: str, progress: int, progress_label: str,
         milestones: list[dict], next_step: dict | None, actions: list[dict], summary: str = "") -> dict:
    seasons = sorted({m["season"] for m in milestones if m.get("season")})
    milestones = sorted(milestones, key=lambda m: m.get("at") or "", reverse=True)
    return {
        "id": arc_id, "type": kind, "typeLabel": TYPE_LABEL[kind], "title": title, "summary": summary,
        "status": status, "statusLabel": STATUS_LABEL[status], "progress": max(0, min(100, int(progress))),
        "progressLabel": progress_label, "milestones": milestones, "next": next_step, "actions": actions,
        "seasons": seasons, "last": milestones[0]["at"] if milestones else None,
    }


def _pending_action(msgs: list[dict]) -> list[dict]:
    pending = [m for m in msgs if m.get("status") == "pending"]
    return [{"kind": "open_message", "label": "Responder en la Bandeja", "messageId": pending[0]["id"]}] if pending else []


def _cancel_actions(promises: list[dict]) -> list[dict]:
    return [{"kind": "cancel_promise", "label": f"Cancelar promesa: {p['text']}", "promiseId": p["id"]}
            for p in promises if p.get("status") == "open"][:2]


# --------------------------------------------------------------------------------------
# Arcos
# --------------------------------------------------------------------------------------

def _rivalry_arcs(edition: int, state: dict, game: dict) -> list[dict]:
    out = []
    for club in ((state.get("rivals") or {}).get("clubs") or []):
        low = club.casefold()
        derbies = [e for e in state["events"] if e.get("type") == "derby" and str((e.get("fields") or {}).get("rival") or "").casefold() == low]
        proms = [p for p in state["promises"] if (p.get("extra") or {}).get("wkind") == "derby_win" and str(p.get("target") or "").casefold() == low]
        res = [str((e.get("fields") or {}).get("result") or "") for e in derbies]
        w, d, l = res.count("Victoria"), res.count("Empate"), res.count("Derrota")
        ms = [_milestone(f"Elegido como rival ({(state.get('rivals') or {}).get('season') or ''})", season=(state.get("rivals") or {}).get("season"),
                         window=None, at=(state.get("rivals") or {}).get("at"))]
        for e in derbies:
            tone = {"Victoria": "ok", "Derrota": "bad"}.get((e.get("fields") or {}).get("result"), "")
            ms.append(_milestone(f"Derbi: {e['summary']}", season=e.get("season"), window=e.get("window"), at=e.get("at"),
                                 message=(e.get("messages") or [None])[0], tone=tone))
        ms += [_promise_ms(edition, p) for p in proms]
        msgs = [m for m in state["messages"] if m.get("event") in {e["id"] for e in derbies}]
        status = _promise_status(proms, game)
        if not status:
            status = "risk" if res and res[0] == "Derrota" else ("good" if w > l and w >= 2 else "ongoing")
        played = w + d + l
        nxt = _next_from_promises(edition, proms) or {"text": f"Cuando juegues contra {club}, apunta el derbi para que cuente en la historia."}
        out.append(_arc(
            f"rivalry:{club}", "rivalry", f"Rivalidad con {club}", status=status,
            progress=round(100 * (w + 0.5 * d) / played) if played else 0,
            progress_label=f"{w}V {d}E {l}D en derbis apuntados" if played else "Sin derbis apuntados todavía",
            milestones=ms, next_step=nxt,
            actions=[{"kind": "event", "label": f"Apuntar derbi vs {club}", "type": "derby", "fields": {"rival": club}}]
            + _pending_action(msgs) + _cancel_actions(proms),
            summary=f"Balance: {w} victorias, {d} empates y {l} derrotas." if played else "Aún no has apuntado ningún derbi.",
        ))
    return out


def _player_arcs(edition: int, state: dict, game: dict) -> list[dict]:
    out = []
    by_player: dict[str, dict[str, Any]] = {}
    for m in state["messages"]:
        kind = m.get("kind") or ""
        pid = str((m.get("player") or {}).get("id") or "")
        if not pid:
            continue
        if kind in MOVE_IN:
            arc_kind = "signing"
        elif kind in ("move_sale", "move_loan_out"):
            arc_kind = "sale"
        elif kind in ("move_youth", "youth"):
            arc_kind = "youth"
        else:
            continue
        entry = by_player.setdefault(pid, {"kind": arc_kind, "name": (m.get("player") or {}).get("name"), "msgs": []})
        entry["msgs"].append(m)
    for pid, entry in by_player.items():
        name = entry["name"] or "el jugador"
        msgs = entry["msgs"] + [m for m in state["messages"] if m.get("key", "").startswith("mv:")
                                and any(x in (m.get("mids") or []) for mm in entry["msgs"] for x in (mm.get("mids") or []))]
        ids = {m["id"] for m in msgs}
        proms = [p for p in state["promises"] if str((p.get("player") or {}).get("id") or "") == pid
                 or (p.get("source") or {}).get("message") in ids]
        ms = [_msg_milestone(m) for m in msgs] + [_promise_ms(edition, p) for p in proms]
        mood = (state.get("moods") or {}).get(pid) if entry["kind"] != "sale" else None
        if mood:
            ms.append(_milestone(f"Ánimo: {mood.get('label')} ({mood.get('reason')})", season=mood.get("season"),
                                 window=mood.get("window"), at=mood.get("since"),
                                 tone="bad" if mood.get("mood") in ("unhappy", "wants_out") else "ok"))
        status = _promise_status(proms, game) or ("risk" if mood and mood.get("mood") in ("unhappy", "wants_out") else "ongoing")
        kept = sum(1 for p in proms if p.get("status") == "kept")
        title = {"signing": f"El fichaje de {name}", "sale": f"La salida de {name}",
                 "youth": f"{name}, de la cantera al primer equipo"}[entry["kind"]]
        out.append(_arc(
            f"{entry['kind']}:{pid}", entry["kind"], title, status=status,
            progress=round(100 * kept / len(proms)) if proms else (100 if status == "good" else 30),
            progress_label=f"{kept} de {len(proms)} promesas cumplidas" if proms else "Sin promesas: su historia depende de lo que respondas",
            milestones=ms, next_step=_next_from_promises(edition, proms) or (
                {"text": "Responde al mensaje pendiente en la Bandeja."} if any(m.get("status") == "pending" for m in msgs) else None),
            actions=_pending_action(msgs) + _cancel_actions(proms),
        ))
    return out


def _mood_arcs(edition: int, state: dict, game: dict, taken: set[str]) -> list[dict]:
    out = []
    for pid, mood in (state.get("moods") or {}).items():
        if mood.get("mood") not in ("unhappy", "wants_out") or f"signing:{pid}" in taken or f"youth:{pid}" in taken:
            continue
        msgs = [m for m in state["messages"] if str((m.get("player") or {}).get("id") or "") == str(pid)]
        proms = [p for p in state["promises"] if str((p.get("player") or {}).get("id") or "") == str(pid)]
        ms = [_milestone(f"{mood.get('label')}: {mood.get('reason')}", season=mood.get("season"), window=mood.get("window"),
                         at=mood.get("since"), tone="bad")] + [_msg_milestone(m) for m in msgs] + [_promise_ms(edition, p) for p in proms]
        wants_out = mood.get("mood") == "wants_out"
        out.append(_arc(
            f"mood:{pid}", "mood", f"{mood.get('name')} {'pide salir' if wants_out else 'está descontento'}",
            status="bad" if wants_out else "risk", progress=15 if wants_out else 40,
            progress_label="Pide salir: véndelo o dale lo que le prometiste" if wants_out else "Descontento: otra decepción y pedirá salir",
            milestones=ms, next_step=_next_from_promises(edition, proms) or {"text": f"Decide qué hacer con {mood.get('name')}: minutos, renovación o venta."},
            actions=_pending_action(msgs) + _cancel_actions(proms),
        ))
    return out


def _league_arc(edition: int, state: dict, game: dict) -> dict | None:
    pos_events = [e for e in state["events"] if e.get("type") == "position"]
    cup_events = [e for e in state["events"] if e.get("type") in ("cup_out", "title")]
    checks = state.get("boardChecks") or []
    chapters = [c for c in state.get("chapters") or [] if "º en" in (c.get("summary") or "")]
    proms = [p for p in state["promises"] if p.get("kind") in ("position", "cup") or (p.get("extra") or {}).get("wkind") in ("win3", "cup_round", "home_unbeaten")]
    if not (pos_events or cup_events or checks or chapters or proms):
        return None
    ms = [_milestone(f"{e['typeLabel']}: {e['summary']}", season=e.get("season"), window=e.get("window"), at=e.get("at"),
                     message=(e.get("messages") or [None])[0]) for e in pos_events + cup_events]
    ms += [_milestone(f"Junta: «{c['objective']}» {'cumplido' if c.get('status') == 'done' else 'fallado'}" + (f" ({c['note']})" if c.get("note") else ""),
                      season=c.get("season"), window=None, at=c.get("at"), tone="ok" if c.get("status") == "done" else "bad") for c in checks[:8]]
    for c in chapters[:4]:
        m = re.search(r"(\d+)º en ([^(.]+)", c["summary"])
        cups = re.search(r"Copas: ([^.]+)\.", c["summary"])
        if m:
            ms.append(_milestone(f"{c['label'].capitalize()}: {m.group(1)}º en {m.group(2).strip()}" + (f"; copas: {cups.group(1)}" if cups else ""),
                                 season=inbox._season_label(edition, c["closure"]["offset"]), window=c["closure"]["moment"], at=c.get("at")))
    ms += [_promise_ms(edition, p) for p in proms]
    done = sum(1 for c in checks if c.get("status") == "done")
    failed = sum(1 for c in checks if c.get("status") != "done")
    last_gap = int((pos_events[0].get("fields") or {}).get("gap") or 0) if pos_events else None
    status = _promise_status(proms, game) or ("risk" if (last_gap is not None and last_gap < 0) or failed > done else ("good" if done and not failed else "ongoing"))
    return _arc(
        "league", "league", "La lucha por los objetivos: liga y copas", status=status,
        progress=round(100 * done / (done + failed)) if done + failed else (60 if last_gap is not None and last_gap >= 0 else 40),
        progress_label=f"{done} objetivos de la junta cumplidos y {failed} fallados" if done + failed else (
            f"A {abs(last_gap)} puntos {'por encima' if last_gap >= 0 else 'por debajo'} del objetivo" if last_gap is not None else "Sin cierres todavía"),
        milestones=ms, next_step=_next_from_promises(edition, proms) or {"text": f"Apunta la clasificación y las copas en el {game['nextLabel']} (Editor → cierre)."},
        actions=[{"kind": "event", "label": "Apuntar posición a X jornadas", "type": "position", "fields": {}},
                 {"kind": "event", "label": "Apuntar eliminación en copa", "type": "cup_out", "fields": {}}] + _cancel_actions(proms),
    )


def _board_arc(edition: int, state: dict, game: dict) -> dict:
    board = int(state["meters"].get("board", 50))
    tough = [m for m in state["messages"] if m.get("sender") == "president"
             and re.search(r"ultimátum|decepcionad|incumpliendo|continuidad", f"{m.get('subject')} {m.get('body')}", re.I)]
    rules = [r for r in state.get("rules") or [] if r.get("status") in ("active", "broken")]
    ms = [_msg_milestone(m) for m in tough[:8]]
    ms += [_milestone(f"Restricción de la junta: {r['text']}" + (" (incumplida)" if r.get("status") == "broken" else ""),
                      season=(r.get("source") or {}).get("season"), window=(r.get("source") or {}).get("window"), at=r.get("createdAt"),
                      tone="bad" if r.get("status") == "broken" else "warn") for r in rules[:6]]
    for c in (state.get("chapters") or [])[:6]:
        mt = _METERS_RE.search(c.get("summary") or "")
        if mt:
            ms.append(_milestone(f"{c['label'].capitalize()}: confianza de la junta {mt.group(1)}", season=inbox._season_label(edition, c["closure"]["offset"]),
                                 window=c["closure"]["moment"], at=c.get("at")))
    status = "bad" if board < 20 else "risk" if board < 35 else "good" if board >= 70 else "ongoing"
    proms = [p for p in state["promises"] if (p.get("extra") or {}).get("sender") == "president" or (p.get("source") or {}).get("sender") == "president"]
    return _arc(
        "board", "board", "La relación con la junta", status=status, progress=board, progress_label=f"Confianza de la junta: {board}/100",
        milestones=ms, next_step=_next_from_promises(edition, proms) or (
            {"text": "La junta está a punto de perder la paciencia: cumple promesas y objetivos."} if board < 35 else None),
        actions=_pending_action(tough),
        summary="Ultimátums, restricciones y la confianza de la junta en cada cierre.",
    )


def _profile_arc(state: dict) -> dict | None:
    prof = inbox.coach_profile(state)
    if not prof["total"]:
        return None
    labels = prof["labels"]
    ms = []
    for m in state["messages"]:
        tone = (m.get("answer") or {}).get("profile")
        if tone:
            ms.append(_milestone(f"{labels.get(tone, tone)}: «{m['answer']['label']}»", season=m.get("season"), window=m.get("window"),
                                 at=m["answer"].get("at"), message=m["id"]))
    share = round(100 * prof["scores"][prof["dominant"]] / prof["total"]) if prof["dominant"] else 0
    return _arc(
        "profile", "profile", f"Tu perfil de entrenador: {prof['label']}", status="ongoing", progress=share,
        progress_label=", ".join(f"{labels[k]} {v}" for k, v in prof["scores"].items()),
        milestones=ms[:12], next_step={"text": "Cada respuesta cuenta: el perfil cambia quién te escribe y cómo te habla."},
        actions=[], summary="Se forma con el tono de tus respuestas en la Bandeja.",
    )


def arcs(edition: int, team: str, profile: str, state: dict | None = None) -> list[dict]:
    state = state or inbox.load(edition, team, profile)
    if not state:
        return []
    game = _now_game(edition, team, profile)
    out = _rivalry_arcs(edition, state, game)
    players = _player_arcs(edition, state, game)
    out += players
    out += _mood_arcs(edition, state, game, {a["id"] for a in players})
    for extra in (_league_arc(edition, state, game), _board_arc(edition, state, game), _profile_arc(state)):
        if extra:
            out.append(extra)
    followed = set(state.get("followedArcs") or [])
    order = {"risk": 0, "ongoing": 1, "bad": 2, "good": 3}
    for a in out:
        a["followed"] = a["id"] in followed
    out.sort(key=lambda a: (not a["followed"], order[a["status"]], -(len(a["milestones"]))))
    return out


# --------------------------------------------------------------------------------------
# Capítulos
# --------------------------------------------------------------------------------------

def _chapter_meters(ch: dict) -> dict | None:
    if ch.get("meters"):
        return ch["meters"]
    mt = _METERS_RE.search(ch.get("summary") or "")
    return {"board": int(mt.group(1)), "dressing": int(mt.group(2)), "fans": int(mt.group(3))} if mt else None


def current_chapter(edition: int, state: dict, game: dict) -> dict | None:
    """Lo que va pasando desde el último cierre (sin crónica: el capítulo aún no ha terminado)."""
    chs = state.get("chapters") or []
    since = chs[0].get("at") if chs else ""
    decisions = [m for m in state["messages"] if m.get("status") == "answered" and ((m.get("answer") or {}).get("at") or "") > since]
    events = [e for e in state["events"] if (e.get("at") or "") > since]
    opened = [p for p in state["promises"] if (p.get("createdAt") or "") > since and p.get("status") in ("open", "asking")]
    if not (decisions or events or opened):
        return None
    return {
        "id": "current", "label": "capítulo en curso", "until": game["nextLabel"], "current": True, "season": game["season"],
        "meters": dict(state["meters"]), "position": None, "cups": None, "summary": None, "chronicle": None,
        "decisions": [{"messageId": m["id"], "who": m.get("speaker") or m.get("senderLabel"), "subject": m.get("aiSubject") or m.get("subject"),
                       "answer": (m.get("answer") or {}).get("label"), "applied": (m.get("answer") or {}).get("applied") or []} for m in decisions][:12],
        "events": [e["summary"] for e in events][:10], "kept": [], "broken": [], "opened": [p["text"] for p in opened],
    }


def chapters(edition: int, state: dict) -> list[dict]:
    """Capítulos (cada cierre), del más reciente al más antiguo, con lo que pasó entre uno y otro."""
    chs = list(state.get("chapters") or [])
    out = []
    for i, ch in enumerate(chs):
        since = chs[i + 1].get("at") if i + 1 < len(chs) else ""
        until = ch.get("at") or ""

        def inside(at: str | None) -> bool:
            return bool(at) and (not since or at > since) and at <= until

        decisions = [m for m in state["messages"] if m.get("status") == "answered" and inside((m.get("answer") or {}).get("at"))]
        events = [e for e in state["events"] if inside(e.get("at"))]
        kept = [p for p in state["promises"] if p.get("resolvedClosure") == ch.get("closure") and p.get("status") in ("kept", "partial")]
        broken = [p for p in state["promises"] if p.get("resolvedClosure") == ch.get("closure") and p.get("status") == "broken"]
        cups = re.search(r"Copas: ([^.]+)\.", ch.get("summary") or "")
        pos = re.search(r"(\d+)º en ([^(.]+)(?:\(previsto (\d+)º\))?", ch.get("summary") or "")
        out.append({
            "id": ch["id"], "label": ch.get("label"), "closure": ch.get("closure"),
            "season": inbox._season_label(edition, (ch.get("closure") or {}).get("offset", 0)),
            "summary": ch.get("summary"), "at": until, "meters": _chapter_meters(ch),
            "position": {"pos": int(pos.group(1)), "league": pos.group(2).strip(), "predicted": int(pos.group(3)) if pos.group(3) else None} if pos else None,
            "cups": cups.group(1) if cups else None,
            "decisions": [{"messageId": m["id"], "who": m.get("speaker") or m.get("senderLabel"), "subject": m.get("aiSubject") or m.get("subject"),
                           "answer": (m.get("answer") or {}).get("label"), "applied": (m.get("answer") or {}).get("applied") or []} for m in decisions][:12],
            "events": [e["summary"] for e in events][:10],
            "kept": [p["text"] for p in kept], "broken": [p["text"] for p in broken],
            "chronicle": ch.get("chronicle"),
        })
    return out


def _to(who: str | None) -> str:
    who = (who or "alguien").strip()
    low = who[:1].lower() + who[1:]
    return "al " + low[3:] if low.startswith("el ") else "a " + low


def _chronicle_template(ch: dict, team: str) -> str:
    bits = [f"{ch['label'].capitalize()} del {team}."]
    if ch.get("position"):
        p = ch["position"]
        bits.append(f"El equipo es {p['pos']}º en {p['league']}" + (f", con {p['predicted']}º como previsión." if p.get("predicted") else "."))
    if ch.get("cups"):
        bits.append(f"En las copas: {ch['cups']}.")
    if ch.get("events"):
        bits.append("Lo más destacado: " + "; ".join(ch["events"][:4]) + ".")
    if ch.get("decisions"):
        d = ch["decisions"][:3]
        bits.append("En el despacho, el míster respondió " + "; ".join(f"{_to(x['who'])} «{x['answer']}»" for x in d) + ".")
    if ch.get("kept"):
        bits.append("Cumplió: " + "; ".join(ch["kept"][:3]) + ".")
    if ch.get("broken"):
        bits.append("Se quedó sin cumplir: " + "; ".join(ch["broken"][:3]) + ".")
    if ch.get("meters"):
        m = ch["meters"]
        bits.append(f"Así quedó el clima: junta {m['board']}, vestuario {m['dressing']} y afición {m['fans']}.")
    return " ".join(bits)


def narrate(edition: int, team: str, profile: str, chapter_id: str, force: bool = False) -> dict:
    """Crónica de un capítulo con la IA local (o de plantilla si falla). Se guarda para no regenerar."""
    from . import genai

    state = inbox.load(edition, team, profile)
    if not state:
        raise ValueError("La Bandeja todavía no existe en esta partida")
    ch = next((c for c in chapters(edition, state) if c["id"] == chapter_id), None)
    if not ch:
        raise ValueError("Ese capítulo no existe")
    if ch.get("chronicle") and not force:
        return ch["chronicle"]
    facts = []
    if ch.get("position"):
        p = ch["position"]
        facts.append(f"Clasificación en el {ch['label']}: {p['pos']}º en {p['league']}" + (f" (la previsión era {p['predicted']}º)." if p.get("predicted") else "."))
    if ch.get("cups"):
        facts.append(f"Copas: {ch['cups']}.")
    facts += [f"Suceso: {e}." for e in ch["events"][:5]]
    facts += [f"Decisión del entrenador: {d['who']} le preguntó «{d['subject']}» y respondió «{d['answer']}»." for d in ch["decisions"][:6]]
    facts += [f"El entrenador CUMPLIÓ su promesa: {t}." for t in ch["kept"]] + [f"El entrenador NO CUMPLIÓ su promesa: {t}." for t in ch["broken"]]
    if ch.get("meters"):
        m = ch["meters"]
        facts.append(f"Confianza al cerrar (0-100): junta {m['board']}, vestuario {m['dressing']}, afición {m['fans']}.")
    template = _chronicle_template(ch, team)
    result = {"text": template, "source": "template", "at": inbox._now()}
    try:
        prompt = (f"Eres cronista de un diario deportivo. Escribe la crónica del {ch['label']} del {team} en el modo carrera de FIFA "
                  f"(es un balance de lo ocurrido, no un comienzo). {genai.STYLE_RULES}\nEn español, en tercera persona, de 90 a 140 palabras, "
                  "con tono de crónica. Usa SOLO estos hechos, sin inventar resultados, nombres ni cifras. Las promesas son del "
                  "entrenador; si no la cumplió, dilo así:\n"
                  + "\n".join(f"- {f}" for f in facts)
                  + '\nDevuelve solo JSON: {"titulo": "máx. 10 palabras", "texto": "..."}')
        raw = inbox._chat_with_deadline(prompt, 420, 150)
        parsed = genai._extract_json(raw)
        text = genai.clean_text(parsed.get("texto") or parsed.get("text"))
        title = genai.clean_text(parsed.get("titulo") or parsed.get("title"))
        pos = (ch.get("position") or {}).get("pos")
        broken_ok = not ch["broken"] or re.search(r"\bno (cumpli|ha cumplid|llegó|lleg)|incumpl|sin cumplir|falt", text, re.I)
        if len(text.split()) >= 40 and (not pos or f"{pos}º" in text or f"{pos}." in text) and broken_ok:
            result = {"text": text, "title": title or None, "source": "ai", "at": inbox._now()}
        else:
            result["note"] = "La IA cambió o se saltó hechos del capítulo."
    except Exception as error:  # se queda la plantilla
        result["note"] = f"IA no disponible: {str(error)[:120]}"
    with inbox._LOCK:
        state = inbox.load(edition, team, profile)
        for c in state.get("chapters") or []:
            if c["id"] == chapter_id:
                c["chronicle"] = result
        inbox._store(edition, team, profile, state)
    return result


def follow(edition: int, team: str, profile: str, arc_id: str, on: bool) -> list[str]:
    with inbox._LOCK:
        state = inbox.load(edition, team, profile)
        if not state:
            raise ValueError("La Bandeja todavía no existe en esta partida")
        items = [a for a in state.get("followedArcs") or [] if a != arc_id]
        if on:
            items.insert(0, arc_id)
        state["followedArcs"] = items[:20]
        inbox._store(edition, team, profile, state)
    return state["followedArcs"]


def view(edition: int, team: str, profile: str) -> dict:
    state = inbox.load(edition, team, profile)
    if not state:
        return {"ready": False, "arcs": [], "chapters": [], "seasons": [], "types": TYPE_LABEL}
    game = _now_game(edition, team, profile)
    items = arcs(edition, team, profile, state)
    chs = chapters(edition, state)
    cur = current_chapter(edition, state, game)
    if cur:
        chs.insert(0, cur)
    seasons = sorted({s for a in items for s in a["seasons"]} | {c["season"] for c in chs} | {game["season"]})
    return {
        "ready": True, "arcs": items, "chapters": chs, "seasons": seasons, "types": TYPE_LABEL,
        "statusLabels": STATUS_LABEL, "season": game["season"], "nextClosure": game["nextLabel"],
        "meters": dict(state["meters"]), "followed": list(state.get("followedArcs") or []),
    }
