"""Bandeja del despacho: la historia de la partida con consecuencias y memoria.

Sustituye al Narrador, la Sala de prensa, el Presidente y los eventos de Historias por una sola
bandeja de mensajes. El MOTOR decide qué pasa y qué efecto tiene cada respuesta; la IA local
(Ollama) solo redacta el texto con esos hechos. Si Ollama no está, se usa texto de plantilla.

Estado por partida (data/career_saves/<edición>/<club>/<perfil>/story_state.json), aparte de la
plantilla editada para que «Restaurar plantilla original» no lo borre:
  - medidores Junta / Vestuario / Afición (0-100),
  - mensajes (pendientes y respondidos) con temporada y ventana,
  - sucesos manuales que apunta el jugador (lo que la app no ve del FIFA),
  - promesas abiertas y resueltas, reglas temporales y objetivos extra de la junta,
  - historial y un resumen por capítulo (cada cierre) que sirve de memoria a la IA.

Cierres: mitad de temporada (al abrir el mercado de invierno en el Editor) y final de temporada
(al pasar de temporada). En cada cierre el motor revisa las promesas que vencen y manda los
mensajes de seguimiento (premio, enfado, petición de salida, ultimátum).
"""

from __future__ import annotations

import json
import random
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from . import competitions, data, event_voices, overlay, season_log
from .saves import save_dir
from .stories import money

FILE_NAME = "story_state.json"
VERSION = 1

METERS = {"board": "Junta", "dressing": "Vestuario", "fans": "Afición"}
SENDERS = {
    "president": "Presidente",
    "press": "Prensa",
    "agent": "Agente",
    "captain": "Capitán",
    "fans": "Afición",
}
MOMENT_LABEL = {"winter": "cierre de invierno", "end": "final de temporada"}
OBJ_WORD = {"done": "cumplido", "failed": "fallado", "unknown": "sin comprobar", "open": "en curso"}
WINDOW_LABEL = overlay.WINDOW_LABELS

# Límites de equilibrio
METER_STEP_MAX = 15          # lo máximo que mueve un medidor un solo efecto
BUDGET_STEP_PCT = 0.10       # un efecto de presupuesto: como mucho ±10 % del presupuesto de referencia
BUDGET_TOTAL_PCT = 0.25      # suma de los efectos de una temporada: como mucho ±25 % (se reinicia cada temporada)
METER_DRIFT = 0.40           # al pasar de temporada, cada medidor recupera el 40 % de su distancia a 50
BOARD_MARK_POINTS = 4        # copa/liga marcada por un suceso: Junta ±4 en el balance de final de temporada
MAX_PENDING = 12             # mensajes pendientes a la vez (los automáticos esperan si hay más)
MAX_NEW_PER_SYNC = 4         # mensajes automáticos nuevos en una misma revisión

_LOCK = threading.RLock()
ROLES_STAR = {"Crucial", "Importante"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _uid(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _season_label(edition: int, offset: int) -> str:
    start = 2000 + int(edition) - 1 + int(offset or 0)
    return f"{start}/{str(start + 1)[-2:]}"


def _closure_rank(closure: dict | tuple) -> tuple[int, int]:
    if isinstance(closure, dict):
        return int(closure.get("offset") or 0), 0 if closure.get("moment") == "winter" else 1
    return int(closure[0]), 0 if closure[1] == "winter" else 1


def _closure_label(edition: int, closure: dict) -> str:
    return f"{MOMENT_LABEL[closure['moment']]} {_season_label(edition, closure['offset'])}"


def next_closure(offset: int, window: str) -> dict:
    """El próximo cierre según la ventana abierta: en verano el de invierno; en invierno el final."""
    return {"offset": int(offset), "moment": "winter" if window != "winter" else "end"}


# --------------------------------------------------------------------------------------
# Archivo
# --------------------------------------------------------------------------------------

def _path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / FILE_NAME


def _empty() -> dict:
    return {
        "version": VERSION,
        "createdAt": None,
        "start": None,
        "meters": {k: 50 for k in METERS},
        "messages": [],
        "events": [],
        "promises": [],
        "rules": [],
        "objectives": [],
        "boardChecks": [],
        "history": [],
        "chapters": [],
        "processed": [],
        "fired": [],
        "seenMids": [],
        "snapshot": {},
        "riskSnapshot": {},
        "budgetRef": None,
        "budgetDelta": 0,          # antiguo (acumulado de toda la carrera); ya no se usa para el tope
        "budgetSeason": {},        # {temporada: ajuste neto} para el tope de ±25 % por temporada
        "grants": [],              # cambios de presupuesto que duran solo el mercado en que se piden
        "moods": {},               # ánimo de jugadores: {id: {mood, label, reason, since…}}
        "profile": {},             # perfil de entrenador: {calm|ambitious|controversial: puntos}
        "scheduled": [],           # mensajes encadenados que vuelven en un cierre posterior
    }


def load(edition: int, team: str, profile: str) -> dict | None:
    path = _path(edition, team, profile)
    state = None
    # En Windows, leer justo mientras otro hilo sustituye el archivo puede fallar un instante: se reintenta.
    for attempt in range(6):
        if not path.is_file():
            if attempt == 0 and not path.with_suffix(".tmp").is_file():
                return None
            time.sleep(0.05)
            continue
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
            break
        except Exception:
            time.sleep(0.05)
    if not isinstance(state, dict):
        return None
    base = _empty()
    base.update(state)
    for m in base.get("messages") or []:
        if m.get("status") == "pending":
            _ensure_stakeholder(m)
    return base


def _store(edition: int, team: str, profile: str, state: dict) -> None:
    path = _path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updatedAt"] = _now()
    # Límite de tamaño: lo antiguo y ya resuelto se recorta.
    answered = [m for m in state["messages"] if m.get("status") != "pending"]
    if len(answered) > 150:
        keep = {m["id"] for m in answered[:150]}
        state["messages"] = [m for m in state["messages"] if m.get("status") == "pending" or m["id"] in keep]
    state["history"] = state["history"][:300]
    state["fired"] = state["fired"][-600:]
    state["seenMids"] = state["seenMids"][-600:]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    for attempt in range(10):  # en Windows falla si alguien lo está leyendo justo en ese momento
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.05)


# --------------------------------------------------------------------------------------
# Efectos (los decide el motor; se enseñan ANTES de elegir)
# --------------------------------------------------------------------------------------

def _lc(text: str) -> str:
    """Primera letra en minúscula (sin tocar los nombres propios del resto de la frase)."""
    return text[:1].lower() + text[1:] if text else text


def _signed(n: int) -> str:
    return f"+{n}" if n > 0 else str(n)


def meter(key: str, delta: int) -> dict:
    delta = int(_clamp(delta, -METER_STEP_MAX, METER_STEP_MAX))
    return {"t": "meter", "m": key, "d": delta, "label": f"{METERS[key]} {_signed(delta)}", "tone": "up" if delta > 0 else "down"}


def _budget_effect(state: dict, pct: float) -> dict | None:
    ref = int(state.get("budgetRef") or 0)
    if ref <= 0:
        return None
    pct = _clamp(pct, -BUDGET_STEP_PCT, BUDGET_STEP_PCT)
    amount = int(round(ref * pct / 10_000.0)) * 10_000
    if not amount:
        return None
    word = "más" if amount > 0 else "menos"
    return {"t": "budget", "amount": amount, "label": f"Presupuesto {'+' if amount > 0 else '−'}{money(abs(amount))}",
            "detail": f"{money(abs(amount))} {word} para fichajes, solo durante el mercado en que respondes: "
                      + ("lo que no gastes se retira al cerrarlo" if amount > 0 else "se devuelve al cerrarlo"),
            "tone": "up" if amount > 0 else "down"}


def _promise_effect(kind: str, text: str, due: dict, edition: int, *, player: dict | None = None, target: Any = None,
                    kept: list[dict] | None = None, broken: list[dict] | None = None, extra: dict | None = None) -> dict:
    kept = kept or []
    broken = broken or []
    when = _closure_label(edition, due)
    bits = []
    if kept:
        bits.append("si cumples: " + ", ".join(e["label"] for e in kept))
    if broken:
        bits.append("si no: " + ", ".join(e["label"] for e in broken))
    return {
        "t": "promise", "kind": kind, "text": text, "due": due, "target": target,
        "player": {"id": str(player.get("id")), "name": player.get("name")} if player else None,
        "onKept": kept, "onBroken": broken, "extra": extra or {},
        "label": f"Promesa: {text}", "detail": f"Se revisa en el {when}" + (f" ({'; '.join(bits)})" if bits else ""),
        "tone": "promise",
    }


def _rule_effect(kind: str, player: dict, until: dict, edition: int) -> dict:
    when = _closure_label(edition, until)
    text = f"No puedes vender a {player.get('name')} hasta el {when}"
    return {"t": "rule", "kind": kind, "player": {"id": str(player.get("id")), "name": player.get("name")}, "until": until,
            "text": text, "label": f"Regla: {text}", "tone": "rule"}


def _objective_effect(text: str, check: dict, due: dict, edition: int, kept: list[dict], broken: list[dict]) -> dict:
    when = _closure_label(edition, due)
    return {"t": "objective", "text": text, "check": check, "due": due, "onKept": kept, "onBroken": broken,
            "label": f"Objetivo extra de la junta: {text}",
            "detail": f"Se revisa en el {when} (si cumples: {', '.join(e['label'] for e in kept) or 'nada'}; si no: {', '.join(e['label'] for e in broken) or 'nada'})",
            "tone": "objective"}


def option(oid: str, label: str, effects: list[dict | None], stance: str | None = None) -> dict:
    """Una respuesta. «stance» es la postura que fija el motor: la IA redacta la frase, nunca el efecto."""
    out = {"id": oid, "label": label, "effects": [e for e in effects if e]}
    if stance:
        out["stance"] = stance
    tone = _tone_of(f"{stance or ''} {label}")
    if tone:
        out["profile"] = tone  # cuenta para el perfil de entrenador al elegirla
    return out


def _apply_meter(state: dict, key: str, delta: int) -> int:
    before = int(state["meters"].get(key, 50))
    after = int(_clamp(before + int(delta), 0, 100))
    state["meters"][key] = after
    return after - before


def _apply_budget(edition: int, team: str, profile: str, state: dict, amount: int, grant: bool = True) -> int:
    """Suma o resta al presupuesto de fichajes de la plantilla editada, con tope acumulado."""
    ref = int(state.get("budgetRef") or 0)
    if ref <= 0 or not amount:
        return 0
    total_cap = int(ref * BUDGET_TOTAL_PCT)
    current = overlay.load(edition, team, profile)
    offset = int((current or {}).get("seasonOffset") or 0)
    window = overlay.current_window(current)
    season_key = str(offset)
    done = int((state.get("budgetSeason") or {}).get(season_key) or 0)
    allowed = int(_clamp(done + amount, -total_cap, total_cap)) - done
    if not allowed:
        return 0
    if current is None:
        current = overlay.materialize(edition, team, profile, data.base_players_for_club(edition, team))
    current = {**current, "players": [dict(p) for p in current.get("players") or []]}
    budget = dict(current.get("budget") or {})
    if budget.get("maxTransfer") is None:
        budget["maxTransfer"] = _current_budget(edition, team, profile)
    before = int(budget.get("maxTransfer") or 0)
    budget["maxTransfer"] = max(0, before + allowed)
    applied = budget["maxTransfer"] - before
    current["budget"] = budget
    word = "da" if applied > 0 else "quita"
    until = next_closure(offset, window)
    if grant:
        overlay._log(current, f"Bandeja del despacho: la junta te {word} {money(abs(applied))} de presupuesto de fichajes "
                              f"(solo para el mercado de {WINDOW_LABEL[window]})")
    else:
        overlay._log(current, f"Bandeja del despacho: prima al vestuario, {money(abs(applied))} menos de presupuesto de fichajes")
    overlay.store(edition, team, profile, current)
    state.setdefault("budgetSeason", {})[season_key] = done + applied
    state["budgetDelta"] = int(state.get("budgetDelta") or 0) + applied
    if applied and grant:
        # Dura solo este mercado: al cerrarlo se quita lo que no se haya gastado (o se devuelve un recorte).
        state.setdefault("grants", []).insert(0, {
            "id": _uid("bg"), "amount": applied, "offset": offset, "window": window, "until": until,
            "knownMids": [m.get("mid") for m in current.get("movements") or [] if m.get("mid")],
            "status": "active", "at": _now(),
        })
    return applied


def _overlay_budget_add(edition: int, team: str, profile: str, delta: int, text: str) -> int:
    """Cambio directo del presupuesto (cierre de un mercado): sin tope, sin bajar de 0."""
    if not delta:
        return 0
    current = overlay.load(edition, team, profile)
    if current is None:
        return 0
    current = {**current, "players": [dict(p) for p in current.get("players") or []]}
    budget = dict(current.get("budget") or {})
    if budget.get("maxTransfer") is None:
        budget["maxTransfer"] = _current_budget(edition, team, profile)
    before = int(budget.get("maxTransfer") or 0)
    budget["maxTransfer"] = max(0, before + int(delta))
    current["budget"] = budget
    overlay._log(current, text)
    overlay.store(edition, team, profile, current)
    return budget["maxTransfer"] - before


def _expire_grants(edition: int, team: str, profile: str, state: dict, closure: dict) -> list[str]:
    """Al cerrar un mercado: se quita la parte no gastada del dinero que dio la junta en ese mercado
    (y se devuelve lo que recortó). Lo gastado en fichajes de ese mercado ya no vuelve."""
    notes: list[str] = []
    rank = _closure_rank(closure)
    edited = overlay.load(edition, team, profile) or {}
    for grant in state.get("grants") or []:
        if grant.get("status") != "active" or _closure_rank(grant["until"]) > rank:
            continue
        amount = int(grant.get("amount") or 0)
        known = set(grant.get("knownMids") or [])
        spent = 0
        for m in edited.get("movements") or []:
            if m.get("mid") in known or m.get("kind") not in ("signing", "loan_in", "free_in"):
                continue
            if int(m.get("season") or 0) != int(grant["offset"]) or overlay.movement_window(m) != grant["window"]:
                continue
            spent += -int(m["budgetFee"]) if "budgetFee" in m else int(m.get("fee") or 0)
        if amount > 0:
            back = -max(0, amount - max(0, spent))
            label = f"Cierra el mercado de {WINDOW_LABEL[grant['window']]}: se retiran {money(-back)} no gastados del dinero extra de la junta" if back else ""
        else:
            back = -amount
            label = f"Cierra el mercado de {WINDOW_LABEL[grant['window']]}: la junta devuelve el recorte de {money(back)}"
        moved = _overlay_budget_add(edition, team, profile, back, f"Bandeja del despacho: {label}") if back else 0
        grant.update({"status": "expired", "spent": spent, "returned": moved, "closedAt": _now()})
        if moved:
            notes.append(label)
        elif amount > 0:
            notes.append(f"Cierra el mercado de {WINDOW_LABEL[grant['window']]}: el dinero extra de la junta ({money(amount)}) se gastó entero")
    return notes


def _current_budget(edition: int, team: str, profile: str) -> int:
    token = overlay.set_active((int(edition), team, profile))
    try:
        return int(data.club_baseline(edition, team)["budget"]["maxTransfer"] or 0)
    except Exception:
        return 0
    finally:
        overlay.reset_active(token)


def _apply_effects(edition: int, team: str, profile: str, state: dict, effects: list[dict], *, source: dict) -> list[str]:
    """Aplica los efectos de una respuesta o suceso. Devuelve lo que ha pasado, en texto."""
    out: list[str] = []
    for eff in effects or []:
        kind = eff.get("t")
        if kind == "meter":
            moved = _apply_meter(state, eff["m"], eff["d"])
            out.append(f"{METERS[eff['m']]} {_signed(moved)}" if moved else f"{METERS[eff['m']]} sin cambios (ya en el límite)")
        elif kind == "budget":
            applied = _apply_budget(edition, team, profile, state, int(eff.get("amount") or 0))
            out.append(
                f"Presupuesto {'+' if applied > 0 else '−'}{money(abs(applied))}" if applied
                else "Presupuesto sin cambios (la junta ya ha dado o quitado todo lo que permite la historia)"
            )
        elif kind == "promise":
            state["promises"].insert(0, {
                "id": _uid("pr"), "kind": eff["kind"], "text": eff["text"], "due": eff["due"], "target": eff.get("target"),
                "player": eff.get("player"), "onKept": eff.get("onKept") or [], "onBroken": eff.get("onBroken") or [],
                "extra": eff.get("extra") or {}, "status": "open", "createdAt": _now(), "source": source,
                "createdSeason": source.get("season"), "createdWindow": source.get("window"),
                **({"word": True} if eff.get("word") else {}),
            })
            out.append(f"Promesa de palabra: {eff['text']}" if eff.get("word") else f"Promesa abierta: {eff['text']}")
        elif kind == "rule":
            state["rules"].insert(0, {
                "id": _uid("rl"), "kind": eff["kind"], "player": eff["player"], "until": eff["until"], "text": eff["text"],
                "status": "active", "createdAt": _now(), "source": source,
            })
            out.append(f"Regla temporal: {eff['text']}")
        elif kind == "objective":
            oid = _uid("ob")
            state["objectives"].insert(0, {
                "id": oid, "text": eff["text"], "check": eff.get("check") or {}, "due": eff["due"], "status": "open",
                "onKept": eff.get("onKept") or [], "onBroken": eff.get("onBroken") or [], "createdAt": _now(), "source": source,
            })
            out.append(f"Objetivo extra de la junta: {eff['text']}")
        elif kind == "mood":
            pl = eff.get("player") or {}
            _set_mood(state, str(pl.get("id")), pl.get("name"), eff["mood"], eff.get("reason") or "", source)
            out.append(f"{pl.get('name')}: {MOODS[state['moods'][str(pl.get('id'))]['mood']].lower()}")
        elif kind == "restriction":
            current = overlay.load(edition, team, profile) or {}
            state["rules"].insert(0, {
                "id": _uid("rl"), "kind": eff["kind"], "value": eff.get("value"), "until": eff["until"], "text": eff["text"],
                "status": "active", "createdAt": _now(), "source": source, "restriction": True,
                "offset": int(current.get("seasonOffset") or 0), "window": overlay.current_window(current) if current else "summer",
                "knownMids": [m.get("mid") for m in current.get("movements") or [] if m.get("mid")],
            })
            out.append(f"Restricción de mercado: {eff['text']}")
        elif kind == "chain":
            state.setdefault("scheduled", []).append({"id": _uid("ch"), "due": eff["due"], "msg": eff["msg"], "createdAt": _now(), "source": source})
            out.append(eff["label"])
        elif kind == "bonus":
            paid = _apply_budget(edition, team, profile, state, int(eff.get("amount") or 0), grant=False)
            out.append(f"Prima al vestuario: {money(abs(paid))} del presupuesto" if paid else "Prima sin coste (tope de la temporada alcanzado)")
        elif kind == "resolve":
            prom = next((x for x in state["promises"] if x["id"] == eff.get("promise")), None)
            if prom and prom["status"] in ("open", "asking"):
                _resolve_word(edition, team, profile, state, prom, eff["status"], "Según tu respuesta", apply=False)
                out.append(f"Promesa de palabra {WORD_STATUS[eff['status']]}")
    return out


def _history(state: dict, text: str, *, season: str, window: str, kind: str = "info") -> None:
    state["history"].insert(0, {"at": _now(), "text": text, "season": season, "window": window, "kind": kind})


# --------------------------------------------------------------------------------------
# Contexto de la partida (lo que el motor mira)
# --------------------------------------------------------------------------------------

def _context(edition: int, team: str, profile: str) -> dict:
    from . import game_context

    ctx = game_context.build(edition, team, profile)
    edited = overlay.load(edition, team, profile)
    ctx["_edited"] = edited
    try:
        token = overlay.set_active((int(edition), team, profile))
        try:
            from . import rules_engine

            settings = rules_engine.load_settings(edition, team, profile)
            state = data.rules_state(edition, team)
            ctx["_sellMult"] = next(
                (r["levels"][r["level"]]["value"] for r in state["rules"] if r["id"] == "vender" and r.get("active")), None
            )
            ctx["_settings"] = settings
        finally:
            overlay.reset_active(token)
    except Exception:
        ctx["_sellMult"] = None
    return ctx


def _squad_by_id(ctx: dict) -> dict[str, dict]:
    return {str(p.get("id")): p for p in ctx.get("squad") or []}


def _stars(ctx: dict) -> list[dict]:
    squad = [p for p in ctx.get("squad") or [] if not p.get("onLoan")]
    best11 = int((ctx.get("game") or {}).get("best11") or 0)
    return [p for p in squad if p.get("role") in ROLES_STAR or int(p.get("overall") or 0) >= best11 + 1]


def _checkpoint(edition: int, team: str, profile: str, offset: int, moment: str) -> dict | None:
    for cp in season_log.load(edition, team, profile):
        if int(cp.get("seasonOffset") or 0) == int(offset) and cp.get("moment") == moment:
            return cp
    return None


def _comp_catalog(edition: int, team: str, offset: int) -> dict:
    try:
        return competitions.for_offset(edition, team, offset)
    except Exception:
        return competitions.catalog(None, 2000 + int(edition) - 1 + int(offset or 0))


def _cup_results(cp: dict | None) -> list[dict]:
    return [c for c in (cp or {}).get("cups") or [] if isinstance(c, dict) and c.get("result")]


def _cups_text(cp: dict | None) -> str:
    rows = _cup_results(cp)
    return "; ".join(competitions.result_text(r) for r in rows)


def _league_goal_met(text: str, pos: int, teams: int | None) -> bool | None:
    """Objetivo de liga de la junta frente a la posición final apuntada."""
    low = (text or "").casefold()
    teams = int(teams or 0) or None
    if low.startswith("ganar"):
        return pos == 1
    m = re.search(r"entre los (\d+) primeros", low)
    if m:
        return pos <= int(m.group(1))
    if "europa" in low:
        return pos <= 6
    if "mitad alta" in low:
        return pos <= (teams // 2 if teams else 8)
    if "descenso" in low:
        return pos <= ((teams - 3) if teams else 15)
    return None


def _cup_board_marks(edition: int, team: str, profile: str, state: dict, ctx: dict, closure: dict) -> list[str]:
    """Lo apuntado en el cierre (copas, competición continental y, al final, la liga) marca solo los
    objetivos de la junta de esa temporada. Un suceso ya apuntado para ese objetivo manda."""
    cp = _checkpoint(edition, team, profile, closure["offset"], closure["moment"])
    if not cp:
        return []
    season = _season_label(edition, closure["offset"])
    notes = []

    def mark(category: str, status: str, note: str) -> None:
        obj = _board_objective(ctx, category)
        if not obj:
            return
        if any(c["objective"] == obj["text"] and c["season"] == season and c.get("event") for c in state["boardChecks"]):
            return
        state["boardChecks"] = [c for c in state["boardChecks"] if not (c["objective"] == obj["text"] and c["season"] == season)]
        state["boardChecks"].insert(0, {"objective": obj["text"], "category": obj.get("category"), "status": status,
                                        "event": None, "source": "checkpoint", "season": season, "note": note, "at": _now()})
        notes.append(f"Objetivo de la junta «{obj['text']}» {'cumplido' if status == 'done' else 'fallado'} según el cierre ({note})")

    rows = _cup_results(cp)
    national = [r for r in rows if r.get("kind") in ("cup", "super")]
    continental = [r for r in rows if r.get("kind") == "continental"]
    if national:
        best = next((r for r in national if competitions.is_good(r)), None)
        if best:
            mark("Copa", "done", competitions.result_text(best))
        elif closure["moment"] == "end":
            mark("Copa", "failed", "; ".join(competitions.result_text(r) for r in national))
    if continental:
        r = continental[0]
        obj = _board_objective(ctx, "Competición cont")
        if obj:
            low = obj["text"].casefold()
            order = ["Fase previa", "Primera fase", "Fase de grupos", "Dieciseisavos", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]
            got = order.index(r["result"]) if r["result"] in order else -1
            need = order.index("Semifinal") if "semifinal" in low else order.index("Dieciseisavos") if "fase de grupos" in low else order.index("Fase de grupos")
            if got >= need or closure["moment"] == "end":
                mark("Competición cont", "done" if got >= need else "failed", competitions.result_text(r))
    if closure["moment"] == "end" and cp.get("position"):
        obj = _board_objective(ctx, "Éxito nacional")
        ok = _league_goal_met(obj["text"], int(cp["position"]), cp.get("teams")) if obj else None
        if ok is not None:
            league = cp.get("league") or "la liga"
            mark("Éxito nacional", "done" if ok else "failed", f"{cp['position']}º en {league}")
    return notes


def _source(ctx: dict, **extra) -> dict:
    g = ctx["game"]
    return {"season": g["season"], "seasonOffset": g["seasonOffset"], "window": g["window"], **extra}


def _rng(*parts) -> random.Random:
    return random.Random("|".join(str(p) for p in parts))


# --------------------------------------------------------------------------------------
# Mensajes
# --------------------------------------------------------------------------------------

def _message(ctx: dict, *, key: str, kind: str, sender: str, subject: str, body: str, facts: list[str],
             options: list[dict], extra: dict | None = None) -> dict:
    g = ctx["game"]
    return {
        "id": _uid("msg"), "key": key, "kind": kind, "sender": sender, "senderLabel": SENDERS[sender],
        "subject": subject, "body": body, "templateBody": body, "facts": facts, "options": options,
        "season": g["season"], "seasonOffset": g["seasonOffset"], "window": g["window"],
        "windowLabel": WINDOW_LABEL.get(g["window"], g["window"]),
        "createdAt": _now(), "status": "pending", "answer": None,
        "text": {"source": "template", "ai": "queued"}, **(extra or {}),
    }


# Medidor que mueve por defecto una respuesta, según quién escribe (regla: toda carta tiene impacto).
_SENDER_METER = {"president": "board", "captain": "dressing", "fans": "fans", "press": "fans", "agent": "dressing"}


def has_stakeholder_option(msg: dict) -> bool:
    """¿Alguna respuesta mueve la Junta, el Vestuario o la Afición?"""
    return any(e.get("t") == "meter" and int(e.get("d") or 0) for o in msg.get("options") or [] for e in o.get("effects") or [])


def _ensure_stakeholder(msg: dict) -> dict:
    """Regla de la bandeja: al menos una respuesta con impacto en Junta, Vestuario o Afición."""
    if has_stakeholder_option(msg):
        return msg
    options = msg.get("options") or []
    if not options:
        options = [option("leido", "Tomar nota", [])]
        msg["options"] = options
    key = _SENDER_METER.get(msg.get("sender"), "board")
    options[0].setdefault("effects", []).append(meter(key, 2))
    if len(options) > 1:
        options[-1].setdefault("effects", []).append(meter(key, -1))
    return msg


def _fold_meters(effects: list[dict], base: list[dict]) -> list[dict]:
    """Suma el impacto de un suceso a los medidores de una respuesta (lo demás queda igual)."""
    totals: dict[str, int] = {}
    order: list[str] = []
    for e in list(base) + [e for e in effects if e.get("t") == "meter"]:
        if e["m"] not in totals:
            order.append(e["m"])
        totals[e["m"]] = totals.get(e["m"], 0) + int(e["d"])
    meters = [meter(k, totals[k]) for k in order if totals[k]]
    return meters + [e for e in effects if e.get("t") != "meter"]


def _push(state: dict, msg: dict) -> bool:
    if msg["key"] in state["fired"]:
        return False
    _ensure_stakeholder(msg)
    state["fired"].append(msg["key"])
    state["messages"].insert(0, msg)
    return True


def _fired_with(state: dict, prefix: str, suffix: str = "") -> int:
    """Cuántos mensajes de un tipo se han mandado ya (p. ej. en esta ventana)."""
    return sum(1 for k in state["fired"] if k.startswith(prefix) and k.endswith(suffix))


def _pending_count(state: dict) -> int:
    return sum(1 for m in state["messages"] if m.get("status") == "pending")


def pending_count(edition: int, team: str, profile: str) -> int:
    """Lectura ligera para el menú: cuenta los mensajes sin responder sin revisar la partida."""
    state = load(int(edition), team.strip(), (profile or "default").strip() or "default")
    return _pending_count(state) if state else 0


# --------------------------- 1) Bienvenida (tipo de reto) -----------------------------

def _welcome(state: dict, ctx: dict, edition: int, team: str, profile: str) -> dict:
    story = (ctx.get("rules") or {}).get("story") or {}
    board = (ctx.get("rules") or {}).get("board") or []
    challenge = None
    try:
        from . import challenge_ai

        challenge = (challenge_ai.status(edition, team, profile) or {}).get("summary")
    except Exception:
        challenge = None
    main_goals = [o["text"] for o in board if o.get("importance") in ("Alto", "Muy alto", "Crítico")][:3]
    predicted = (ctx.get("standings") or {}).get("predictedPosition")
    facts = [f"Club: {team}. Temporada {ctx['game']['season']}."]
    if story.get("title"):
        facts.append(f"Tipo de reto: {story['title']} — {story.get('tagline') or ''}")
    challenge_text = ""
    if isinstance(challenge, dict) and challenge.get("resumen"):
        challenge_text = f"{challenge.get('tipo') or 'Tu reto'}: {challenge['resumen']}"
        facts.append(f"Tu tipo de reto (resumen de la IA): {challenge_text}")
    if predicted:
        facts.append(f"La media del once sitúa al equipo {predicted}º en liga.")
    if main_goals:
        facts.append("Objetivos principales de la junta: " + "; ".join(main_goals) + ".")
    body = (
        f"Bienvenido al despacho. "
        + (f"La directiva ha aprobado el proyecto «{story['title']}»: {story.get('tagline') or ''} " if story.get("title") else "")
        + (f"Su reto, tal y como lo vemos: {challenge_text} " if challenge_text else "")
        + (f"Por plantilla nos toca rondar el {predicted}º puesto. " if predicted else "")
        + (f"Lo que más nos importa: {'; '.join(main_goals)}. " if main_goals else "")
        + "A partir de hoy le iré escribiendo por aquí. Cada decisión que tome tendrá consecuencias."
    )
    return _message(
        ctx, key="welcome", kind="welcome", sender="president",
        subject="Bienvenido al club", body=body, facts=facts,
        options=[
            option("ambicion", "Prometer ambición: «Vamos a superar lo previsto»", [meter("board", 4), meter("fans", 3)]),
            option("prudencia", "Pedir tiempo: «Es un proyecto a largo plazo»", [meter("board", -2), meter("dressing", 3)]),
            option("vestuario", "Hablar primero con el vestuario", [meter("dressing", 5)]),
        ],
    )


# --------------------------- 2) Venta de una figura -----------------------------------

def _trigger_sales(state: dict, ctx: dict, edition: int) -> list[dict]:
    """Movimientos de la plantilla → mensajes (ver _trigger_moves). Se mantiene el nombre antiguo."""
    return _trigger_moves(state, ctx, edition)


MOVE_IN = ("signing", "free_in", "loan_in")
MOVE_OUT = ("sale", "exit", "release")
MOVE_ALL = MOVE_IN + MOVE_OUT + ("loan_out", "youth")
MOVE_BIG_FEE = 1_500_000   # por encima, el movimiento es importante aunque el jugador no sea titular
MOVE_LIST_MAX = 6
_MOVE_WORD = {"signing": "fichaje de", "free_in": "fichaje libre de", "loan_in": "llega cedido", "sale": "venta de",
              "exit": "salida de", "release": "rescisión de", "loan_out": "sale cedido", "youth": "sube de la cantera"}
_OUT_TXT = {"sale": "ha sido vendido", "exit": "ha salido del club", "release": "tiene el contrato rescindido"}


def _move_key(m: dict) -> str:
    """Un movimiento = un mensaje, aunque se deshaga y se vuelva a apuntar (otro mid)."""
    return f"move:{m.get('kind')}:{m.get('id')}:{int(m.get('season') or 0)}:{m.get('window') or 'summer'}"


def _move_info(m: dict, ctx: dict, state: dict) -> dict:
    snap = (state.get("snapshot") or {}).get(str(m.get("id"))) or {}
    now = _squad_by_id(ctx).get(str(m.get("id"))) or {}
    return {**snap, **now, "name": m.get("name") or now.get("name") or snap.get("name") or "el jugador"}


def _move_data(m: dict, info: dict, ctx: dict) -> dict:
    kind = m.get("kind")
    fee = int(m.get("fee") or 0)
    wage = int(m.get("wage") or info.get("wage") or 0)
    pos = info.get("positions")
    pos = (pos[0] if isinstance(pos, list) and pos else str(pos or "").split(",")[0].strip()) or "jugador"
    if kind == "free_in":
        fee_txt = " con la carta de libertad"
    elif kind == "loan_in":
        fee_txt = " cedido"
    else:
        fee_txt = f" por {money(fee)}" if fee else ""
    return {
        "player": info["name"], "pos": pos, "age": info.get("age") or "?", "ovr": info.get("overall") or "?",
        "pot": info.get("potential") or info.get("overall") or "?", "from_club": info.get("joinedFrom") or "su anterior club",
        "fee_txt": fee_txt, "wage_txt": f"{money(wage)} a la semana" if wage else "un sueldo por cerrar",
        "league": ctx["game"].get("league") or "liga", "kind_txt": _OUT_TXT.get(kind, "se marcha"),
        "fee_line": f"El club ingresa {money(fee)}. " if fee and kind == "sale" else "",
        "reinvest": money(int(fee * 0.5)), "window": ctx["game"].get("windowLabel") or "",
    }


def _move_important(m: dict, info: dict, ctx: dict) -> bool:
    best11 = int(ctx["game"].get("best11") or 0)
    ovr = int(info.get("overall") or 0)
    fee = int(m.get("fee") or 0)
    kind = m.get("kind")
    if kind in MOVE_IN:
        return ovr >= best11 - 1 or fee >= MOVE_BIG_FEE
    if kind in MOVE_OUT:
        return info.get("role") in ROLES_STAR or ovr >= best11 or fee >= MOVE_BIG_FEE
    if kind == "loan_out":
        return ovr >= best11 - 2
    if kind == "youth":
        return int(info.get("potential") or 0) >= 75 or ovr >= best11 - 6
    return False


def _move_line(m: dict, info: dict) -> str:
    word = _MOVE_WORD.get(m.get("kind"), "movimiento de")
    fee = int(m.get("fee") or 0)
    bits = [f"{info.get('overall')} de media" if info.get("overall") else ""]
    if m.get("kind") in MOVE_IN and info.get("joinedFrom"):
        bits.append(f"de {info['joinedFrom']}")
    if fee:
        bits.append(money(fee))
    extra = ", ".join(b for b in bits if b)
    if word.startswith(("llega", "sale", "sube")):
        return f"{info['name']} {word}" + (f" ({extra})" if extra else "")
    return f"{word} {info['name']}" + (f" ({extra})" if extra else "")


def _move_message(state: dict, ctx: dict, edition: int, m: dict, info: dict) -> dict:
    """Mensaje propio de un movimiento importante: pregunta con datos reales y 3 respuestas."""
    kind = m["kind"]
    g = ctx["game"]
    due = next_closure(g["seasonOffset"], g["window"])
    data = _move_data(m, info, ctx)
    name = info["name"]
    player = {"id": str(m.get("id")), "name": name}
    fee = int(m.get("fee") or 0)
    facts = [f"Movimiento: {_move_line(m, info)}.", f"{data['pos']}, {data['age']} años, media {data['ovr']}, potencial {data['pot']}.",
             f"Temporada {g['season']}, mercado de {g['windowLabel']}. Liga: {data['league']}."]
    if kind in MOVE_IN:
        vkey, sender, subject = "move.signing.press", "press", f"Presentación de {name}"
        options = [
            option("titular", f"{name} será titular", [meter("fans", 2), _promise_effect(
                "minutes", f"Dar minutos a {name}", due, edition, player=player,
                kept=[meter("dressing", 2), meter("fans", 2)], broken=[meter("dressing", -3), meter("fans", -2)])],
                "prometer la titularidad, ambicioso"),
            option("competir", "Llega a competir por el puesto", [meter("dressing", 2), meter("board", 1)], "competir por el puesto con calma"),
            option("proyecto", "Es una apuesta de futuro", [meter("board", 2), meter("fans", -1)], "apuesta de futuro con paciencia"),
        ]
    elif kind in MOVE_OUT:
        vkey, sender, subject = "move.sale.fans", "fans", f"La grada pregunta por {name}"
        reinvest = None
        if fee >= 300_000:
            target = int(fee * 0.5)
            reinvest = _promise_effect(
                "signing", f"Reinvertir al menos {money(target)} en un fichaje", due, edition, target=target,
                kept=[meter("fans", 6), meter("board", 2)], broken=[meter("fans", -8)],
                extra={"knownMids": [x.get("mid") for x in (ctx.get("_edited") or {}).get("movements") or [] if x.get("mid")]},
            )
        options = [
            option("explicar", "Explicar la venta: era una buena oferta", [meter("fans", -3), meter("board", 4)], "explicar la venta con calma"),
            option("reinvertir", "El dinero se reinvierte", [meter("fans", 2), reinvest], "prometer reinvertir, ambicioso") if reinvest else
            option("relevo", "Hay relevo en casa", [meter("fans", 1), meter("dressing", 2)], "confiar en el relevo de casa"),
            option("silencio", "No dar explicaciones", [meter("fans", -6), meter("dressing", -2)], "no dar explicaciones, polémico"),
        ]
    elif kind == "loan_out":
        vkey, sender, subject = "move.loan_out.press", "press", f"{name} sale cedido"
        options = [
            option("vuelve", "Cuento con él a la vuelta", [meter("dressing", 2), meter("fans", 1)], "contar con él a la vuelta con calma"),
            option("competencia", "Aquí no iba a tener minutos", [meter("board", 2), meter("dressing", -1)], "falta de minutos por la competencia"),
            option("nada", "Ya veremos al final de la cesión", [meter("fans", -1), meter("board", 1)], "no comprometerse"),
        ]
    else:  # youth
        vkey, sender, subject = "move.youth.captain", "captain", f"{name} sube al primer equipo"
        options = [
            option("minutos", f"{name} tendrá minutos", [meter("fans", 2), _promise_effect(
                "minutes", f"Dar minutos a {name}", due, edition, player=player,
                kept=[meter("dressing", 3), meter("fans", 3)], broken=[meter("dressing", -4)])], "prometer minutos al canterano, ambicioso"),
            option("paciencia", "Que aprenda sin prisas", [meter("dressing", 2)], "paciencia con el canterano, con calma"),
            option("ceder", "Si no juega, saldrá cedido", [meter("board", 1), _promise_effect(
                "loan", f"Ceder a {name}", due, edition, player=player, kept=[meter("board", 2)], broken=[meter("dressing", -2)])],
                "cederle para que juegue"),
        ]
    msg = _message(ctx, key=_move_key(m), kind=f"move_{kind}", sender=sender, subject=subject, body="", facts=facts,
                   options=options, extra={"mids": [m["mid"]], "player": player})
    _apply_voice(state, msg, vkey, data, m["mid"])
    msg["sequence"] = _followups(state, ctx, vkey, data, m["mid"], True, key_prefix="mv", extra={"mids": [m["mid"]]})
    _mark_receiving(msg)
    return msg


def _mark_receiving(msg: dict) -> None:
    msg["receiving"] = True
    msg["templateOptions"] = {o["id"]: o["label"] for o in msg["options"]}
    msg["text"] = {"source": "template", "ai": "queued"}


def _minor_body(state: dict, msg: dict, ctx: dict) -> None:
    lines = msg.get("moveLines") or []
    shown = lines[:MOVE_LIST_MAX]
    list_txt = "; ".join(shown) + (f" y {len(lines) - len(shown)} más" if len(lines) > len(shown) else "")
    data = {"list_txt": list_txt, "count": len(lines), "window": ctx["game"].get("windowLabel") or "", **(msg.get("voiceData") or {})}
    data["list_txt"], data["count"] = list_txt, len(lines)
    data["count_txt"] = "un movimiento" if len(lines) == 1 else f"{len(lines)} movimientos"
    msg["voiceData"] = data
    msg["body"] = msg["templateBody"] = event_voices.render(msg["qTemplate"], data)
    msg["facts"] = [f"Quién pregunta: {msg.get('speaker')}."] + [f"Movimiento: {x}." for x in lines]


def _minor_message(state: dict, ctx: dict, mids: list[str], lines: list[str]) -> dict:
    g = ctx["game"]
    vkey = "move.minor.press"
    seq = _fired_with(state, f"moves:minor:{g['seasonOffset']}:{g['window']}:") + 1
    options = [
        option("equilibrio", "Ajustes para equilibrar la plantilla", [meter("board", 2)], "plantilla equilibrada, con calma"),
        option("apuestas", "Son apuestas con hambre", [meter("fans", 1), meter("dressing", 1)], "apostar por jugadores con hambre"),
        option("cerrado", "La plantilla está cerrada", [meter("board", 1), meter("fans", -1)], "dar por cerrado el mercado"),
    ]
    msg = _message(ctx, key=f"moves:minor:{g['seasonOffset']}:{g['window']}:{seq}", kind="move_minor", sender="press",
                   subject=f"Cierre de operaciones menores ({g['windowLabel']})", body="", facts=[], options=options,
                   extra={"mids": list(mids), "moveLines": list(lines)})
    _apply_voice(state, msg, vkey, {"list_txt": "", "count": len(lines), "window": g.get("windowLabel") or ""}, msg["key"])
    msg["qTemplate"] = event_voices.pick(state, f"{vkey}.qt", event_voices.VOICES[vkey]["q"], msg["key"])[1]
    _minor_body(state, msg, ctx)
    _mark_receiving(msg)
    return msg


def _withdraw_moves(state: dict, moves: list[dict]) -> None:
    """Si borras un movimiento antes de responder, su mensaje se retira (o sale del resumen).
    Si lo deshaces y lo vuelves a apuntar (otro mid, mismo movimiento), el mensaje sigue y se enlaza al nuevo."""
    live = {m["mid"] for m in moves}
    by_key = {_move_key(m): m["mid"] for m in moves}
    keep = []
    for msg in state["messages"]:
        mids = msg.get("mids")
        if msg.get("status") != "pending" or not mids:
            keep.append(msg)
            continue
        keys = msg.get("moveKeys") or ({mids[0]: msg["key"]} if len(mids) == 1 else {})
        for i, x in enumerate(list(mids)):
            again = by_key.get(keys.get(x) or "")
            if x not in live and again:
                mids[i] = again
                if msg.get("moveKeys"):
                    msg["moveKeys"][again] = msg["moveKeys"].pop(x)
        alive = [x for x in mids if x in live]
        if alive == mids:
            keep.append(msg)
            continue
        gone = set(mids) - set(alive)
        state["fired"] = [k for k in state["fired"] if k not in set((msg.get("moveKeys") or {}).get(x) for x in gone)]
        if not alive:
            state["fired"] = [k for k in state["fired"] if k != msg["key"]]
            continue
        msg["mids"] = alive
        idx = [i for i, x in enumerate(mids) if x in live]
        msg["moveLines"] = [msg["moveLines"][i] for i in idx if i < len(msg.get("moveLines") or [])]
        msg["moveKeys"] = {x: (msg.get("moveKeys") or {}).get(x) for x in alive}
        msg["_dirty"] = True
        keep.append(msg)
    state["messages"] = keep


def _trigger_moves(state: dict, ctx: dict, edition: int) -> list[dict]:
    """Fichajes, ventas, cesiones y canteranos apuntados → mensajes en la Bandeja.

    Importantes (titulares, figuras, por encima de 1,5 M€) → mensaje propio con secuencia. Menores de
    la misma ventana → un único resumen que se va ampliando mientras no lo respondas.
    """
    edited = ctx.get("_edited") or {}
    g = ctx["game"]
    offset, window = g["seasonOffset"], g["window"]
    moves = [m for m in edited.get("movements") or [] if m.get("mid")]
    _withdraw_moves(state, moves)
    seen = set(state["seenMids"])
    out: list[dict] = []
    minor: list[tuple[dict, dict]] = []
    for m in reversed(moves):  # del más antiguo al más reciente
        mid = m["mid"]
        if mid in seen:
            continue
        state["seenMids"].append(mid)
        if int(m.get("season") or 0) != offset or m.get("kind") not in MOVE_ALL:
            continue
        if (m.get("window") or "summer") != window:
            continue
        mkey = _move_key(m)
        if mkey in state["fired"]:
            continue  # ya tuvo su mensaje (deshecho y vuelto a apuntar)
        info = _move_info(m, ctx, state)
        room = _pending_count(state) + len(out) < MAX_PENDING
        if _move_important(m, info, ctx) and room:
            out.append(_move_message(state, ctx, edition, m, info))
        else:
            minor.append((m, info))
    if minor:
        prefix = f"moves:minor:{offset}:{window}:"
        open_msg = next((x for x in state["messages"] if x.get("kind") == "move_minor" and x["status"] == "pending"
                         and str(x.get("key", "")).startswith(prefix)), None)
        if open_msg:
            for m, info in minor:
                open_msg["mids"].append(m["mid"])
                open_msg.setdefault("moveLines", []).append(_move_line(m, info))
                open_msg.setdefault("moveKeys", {})[m["mid"]] = _move_key(m)
                state["fired"].append(_move_key(m))
            _minor_body(state, open_msg, ctx)
            open_msg["templateOptions"] = {o["id"]: o["label"] for o in open_msg["options"]}
            if (open_msg.get("text") or {}).get("source") == "ai":
                open_msg["text"] = {"source": "template", "ai": "queued"}
        else:
            msg = _minor_message(state, ctx, [m["mid"] for m, _ in minor], [_move_line(m, i) for m, i in minor])
            msg["moveKeys"] = {m["mid"]: _move_key(m) for m, _ in minor}
            for m, _ in minor:
                state["fired"].append(_move_key(m))
            out.append(msg)
    for msg in state["messages"]:
        if msg.pop("_dirty", False) and msg.get("kind") == "move_minor":
            _minor_body(state, msg, ctx)
    return out


# --------------------------- 3) Oferta por tu estrella --------------------------------

def _trigger_offer(state: dict, ctx: dict, edition: int, team: str) -> list[dict]:
    g = ctx["game"]
    key = f"offer:{g['seasonOffset']}:{g['window']}"
    if key in state["fired"]:
        return []
    stars = sorted(_stars(ctx), key=lambda p: (-int(p.get("value") or 0), -int(p.get("overall") or 0)))
    stars = [p for p in stars if not p.get("status") and int(p.get("value") or 0) > 0]
    if not stars:
        return []
    star = stars[0]
    rng = _rng(edition, team, key, star["id"])
    try:
        table = [club for club, _ in (data.league_rank(edition, team) or {}).get("table", [])]
    except Exception:
        table = []
    buyers = [c for c in table[:5] if c.casefold() != team.casefold()] or ["un club extranjero"]
    buyer = rng.choice(buyers)
    mult = round(rng.uniform(1.15, 1.7), 2)
    amount = int(round(int(star["value"]) * mult / 50_000.0)) * 50_000
    sell_mult = ctx.get("_sellMult")
    due = next_closure(g["seasonOffset"], g["window"])
    facts = [
        f"{buyer} ofrece {money(amount)} por {star['name']} ({star.get('positions')}, {star.get('age')} años, media {star.get('overall')}, valor {money(star.get('value'))}).",
        f"Es {round(mult, 2)} veces su valor de mercado.",
    ]
    if sell_mult:
        allowed = mult >= float(sell_mult)
        facts.append(
            f"Dato interno del entrenador (no lo menciones como tuyo): su regla «Vender a tus estrellas» pide al menos {sell_mult}× el valor; "
            + ("la oferta la cumple." if allowed else "la oferta no llega.")
        )
    options = [
        option("rechazar", "Rechazar: «No está en venta»", [
            meter("dressing", 4), meter("fans", 4), meter("board", -3), _rule_effect("no_sell", star, due, edition),
        ]),
        option("aceptar", "Aceptar y negociar la venta en el FIFA", [
            meter("board", 5), meter("fans", -6),
            _promise_effect("sell", f"Vender a {star['name']}", due, edition, player=star,
                            kept=[meter("board", 4)], broken=[meter("board", -5)]),
        ]),
        option("subir", "Pedir más dinero y dejar que el club comprador decida", [meter("board", 2), meter("dressing", -2)]),
    ]
    return [_message(
        ctx, key=key, kind="offer", sender="agent",
        subject=f"Oferta de {buyer} por {star['name']}",
        body=(f"Le escribo como agente de {star['name']}. {buyer} ha puesto sobre la mesa {money(amount)} "
              f"y a mi representado le seduce la idea. Necesito saber si el club está dispuesto a escuchar "
              f"o si cuenta con él para lo que queda de temporada."),
        facts=facts, options=options, extra={"player": {"id": str(star["id"]), "name": star["name"]}, "offer": {"club": buyer, "amount": amount}},
    )]


# --------------------------- 4) Contrato a punto de acabar ----------------------------

def _trigger_contracts(state: dict, ctx: dict, edition: int) -> list[dict]:
    g = ctx["game"]
    season_end = 2000 + int(edition) + int(g["seasonOffset"])
    out = []
    left = 2 - _fired_with(state, "contract:", f":{g['seasonOffset']}")
    for p in _stars(ctx):
        if len(out) >= left:
            break
        contract = str(p.get("contract") or "").strip()
        if not contract.isdigit() or int(contract) > season_end or p.get("status") or int(p.get("age") or 0) >= 34:
            continue
        key = f"contract:{p['id']}:{g['seasonOffset']}"
        if key in state["fired"]:
            continue
        end_due = {"offset": g["seasonOffset"], "moment": "end"}
        options = [
            option("renovar", "Renovar: sentarse a negociar una subida", [
                meter("dressing", 2),
                _promise_effect("renew", f"Renovar a {p['name']}", end_due, edition, player=p,
                                kept=[meter("dressing", 4), meter("fans", 2)], broken=[meter("dressing", -6), meter("fans", -3)]),
            ]),
        ]
        if g["window"] != "winter":
            options.append(option("vender", "Venderle en invierno para no perderle gratis", [
                meter("board", 3), meter("dressing", -2),
                _promise_effect("sell", f"Vender a {p['name']} antes del cierre de invierno", next_closure(g["seasonOffset"], g["window"]), edition,
                                player=p, kept=[meter("board", 4)], broken=[meter("board", -4)]),
            ]))
        options.append(option("libre", "Dejar que se vaya libre al final", [
            meter("dressing", -3), meter("fans", -2), meter("board", 1),
            _chain_effect(next_closure(g["seasonOffset"], g["window"]), edition, "agent", f"Vuelvo a escribirle por {p['name']}",
                          (f"Hace unos meses decidió dejar que {p['name']} se marchase libre al final. Ahora un club pregunta por él "
                           "y le doy una última oportunidad: ¿sigue pensando lo mismo?"),
                          [f"Decisión anterior: dejar que {p['name']} se fuese libre al acabar su contrato ({contract})."],
                          [option("igual", "Sí: que se vaya libre", [meter("board", 1), meter("dressing", -1)], "mantener la decisión con calma"),
                           option("renovar", "Última oferta de renovación", [meter("dressing", 2),
                               _promise_effect("renew", f"Renovar a {p['name']}", {"offset": g["seasonOffset"], "moment": "end"}, edition, player=p,
                                               kept=[meter("dressing", 3)], broken=[meter("dressing", -4)])], "prometer una renovación"),
                           option("vender", "Venderle ya por lo que den", [meter("board", 2), meter("fans", -1)], "vender ya")]),
        ]))
        out.append(_message(
            ctx, key=key, kind="contract", sender="agent",
            subject=f"El contrato de {p['name']} se acaba",
            body=(f"Represento a {p['name']}. Su contrato termina en {contract} y todavía no hemos hablado de renovar. "
                  f"Tiene ofertas y no va a esperar eternamente. ¿Qué planes tiene el club para él?"),
            facts=[f"{p['name']} ({p.get('positions')}, {p.get('age')} años, media {p.get('overall')}, {p.get('role') or 'titular'}) acaba contrato en {contract}.",
                   f"Cobra {money(p.get('wage'))}/semana."],
            options=options, extra={"player": {"id": str(p["id"]), "name": p["name"]}},
        ))
        if len(out) >= 2:
            break
    return out


# --------------------------- 5) Canterano que pide paso -------------------------------

def _trigger_youth(state: dict, ctx: dict, edition: int) -> list[dict]:
    g = ctx["game"]
    squad = _squad_by_id(ctx)
    out = []
    candidates = []
    for r in (ctx.get("progression") or {}).get("risers") or []:
        p = squad.get(str(r.get("id")))
        if p and int(p.get("age") or 99) <= 21 and int(r.get("delta") or 0) >= 4:
            candidates.append((p, f"ha subido de {r['startOverall']} a {r['overall']} de media"))
    for a in (ctx.get("progression") or {}).get("academy") or []:
        p = squad.get(str(a.get("id")))
        if p and int(p.get("potential") or 0) - int(p.get("overall") or 0) >= 12 and int(p.get("overall") or 0) >= 60:
            candidates.append((p, f"es canterano con {p.get('overall')} de media y {p.get('potential')} de potencial"))
    if f"youthwin:{g['seasonOffset']}:{g['window']}" in state["fired"]:
        return []  # un canterano por ventana
    for p, why in candidates:
        if p.get("role") in ROLES_STAR or p.get("onLoan"):
            continue
        key = f"youth:{p['id']}:{g['seasonOffset']}"
        if key in state["fired"] or any(m.get("key") == key for m in out):
            continue
        due = next_closure(g["seasonOffset"], g["window"])
        options = [
            option("minutos", "Prometerle minutos en el primer equipo", [
                meter("fans", 2),
                _promise_effect("minutes", f"Dar minutos a {p['name']}", due, edition, player=p,
                                kept=[meter("dressing", 4), meter("fans", 2)], broken=[meter("dressing", -5)]),
            ]),
            option("ceder", "Cederle para que juegue en otro club", [
                meter("board", 1),
                _promise_effect("loan", f"Ceder a {p['name']}", due, edition, player=p,
                                kept=[meter("board", 2)], broken=[meter("dressing", -2)]),
            ]),
            option("esperar", "Que espere su turno", [
                meter("dressing", -2), meter("fans", -2), _mood_effect(p, "unhappy", "Le pidieron que esperase su turno"),
                _chain_effect(due, edition, "agent", f"¿Ha llegado el momento de {p['name']}?",
                              (f"Hace un tiempo le pedimos minutos para {p['name']} y nos dijo que esperase su turno. "
                               "Ha esperado. ¿Ha llegado su momento o tenemos que buscar otra salida?"),
                              [f"Decisión anterior: {p['name']} debía esperar su turno."],
                              [option("ahora", f"Sí: {p['name']} tendrá minutos", [meter("dressing", 2),
                                   _promise_effect("minutes", f"Dar minutos a {p['name']}", next_closure(g["seasonOffset"] + (1 if g["window"] == "winter" else 0), "summer" if g["window"] == "winter" else "winter"), edition, player=p,
                                                   kept=[meter("dressing", 4)], broken=[meter("dressing", -5)])], "prometer minutos"),
                               option("cesion", "Mejor una cesión", [meter("board", 1), meter("dressing", -1)], "cederle con calma"),
                               option("espera", "Que siga esperando", [meter("dressing", -3), _mood_effect(p, "wants_out", "Le hicieron esperar otra vez")],
                                      "hacerle esperar otra vez, polémico")]),
            ]),
        ]
        out.append(_message(
            ctx, key=key, kind="youth", sender="agent",
            subject=f"{p['name']} pide paso",
            body=(f"Le escribo por {p['name']}, que {why}. Está convencido de que merece una oportunidad "
                  f"y su entorno empieza a impacientarse. Queremos saber con qué papel cuenta para él."),
            facts=[f"{p['name']} ({p.get('positions')}, {p.get('age')} años) {why}. Rol actual: {p.get('role') or 'sin rol'}."],
            options=options, extra={"player": {"id": str(p["id"]), "name": p["name"]}},
        ))
        state["fired"].append(f"youthwin:{g['seasonOffset']}:{g['window']}")
        break
    return out


# --------------------------- 6) Reto en peligro ---------------------------------------

def _trigger_risk(state: dict, ctx: dict, edition: int) -> list[dict]:
    g = ctx["game"]
    risk = (ctx.get("rules") or {}).get("risk") or {}
    items = [(r, "failing") for r in risk.get("failing") or []] + [(r, "atRisk") for r in risk.get("atRisk") or []]
    out = []
    # Como mucho 2 avisos de retos por ventana (primero los que ya incumples).
    budget_left = 2 - _fired_with(state, "risk:", f":{g['seasonOffset']}:{g['window']}")
    for r, level in items:
        if len(out) >= budget_left:
            break
        key = f"risk:{r['id']}:{g['seasonOffset']}:{g['window']}"
        if key in state["fired"]:
            continue
        due = next_closure(g["seasonOffset"], g["window"])
        failing = level == "failing"
        options = [
            option("cumplir", "Comprometerse a cumplirlo", [
                meter("board", 3),
                _promise_effect("rule_ok", f"Cumplir el reto «{r['title']}»", due, edition, target=r["id"],
                                kept=[meter("board", 4)], broken=[meter("board", -7)]),
            ]),
            option("margen", "Pedir margen a la junta", [meter("board", -4)]),
            option("asumir", "Asumir el riesgo: «Lo primero es competir»", [meter("board", -6 if failing else -3), meter("fans", 2)]),
        ]
        out.append(_message(
            ctx, key=key, kind="risk", sender="president",
            subject=("Estás incumpliendo un reto" if failing else "Un reto está en peligro") + f": {r['title']}",
            body=(f"Me llegan los números de «{r['title']}»: {r['text']}. "
                  + ("Ahora mismo no lo cumple. " if failing else "Va justo al límite. ")
                  + "La junta quiere saber qué piensa hacer antes del próximo cierre."),
            facts=[f"Reto «{r['title']}»: {r['text']}.", "Estado: " + ("lo incumple" if failing else "al límite") + "."],
            options=options, extra={"rule": {"id": r["id"], "title": r["title"]}},
        ))
        if len(out) >= 2:
            break
    return out


# --------------------------- Rendimiento en los cierres --------------------------------

def _board_closure_message(state: dict, ctx: dict, edition: int, team: str, profile: str, closure: dict) -> dict | None:
    offset, moment = closure["offset"], closure["moment"]
    cp = _checkpoint(edition, team, profile, offset, moment)
    predicted = (ctx.get("standings") or {}).get("predictedPosition")
    pos = (cp or {}).get("position")
    teams = (cp or {}).get("teams")
    season = _season_label(edition, offset)
    end_due_next = {"offset": offset, "moment": "end"} if moment == "winter" else {"offset": offset + 1, "moment": "end"}
    facts = [f"Momento: {MOMENT_LABEL[moment]} {season}."]
    if pos:
        facts.append(f"El equipo va {pos}º de {teams or '?'}" + (f" en {cp.get('league')}." if (cp or {}).get("league") else "."))
    if _cups_text(cp):
        facts.append("Copas y competición continental: " + _cups_text(cp) + ".")
    if predicted:
        facts.append(f"Lo previsto por la media del once era el {predicted}º.")
    kept_prom = [p for p in state["promises"] if p.get("resolvedAt") and p.get("resolvedClosure") == closure and p["status"] == "kept"]
    broken_prom = [p for p in state["promises"] if p.get("resolvedAt") and p.get("resolvedClosure") == closure and p["status"] == "broken"]
    if kept_prom:
        facts.append("Promesas cumplidas: " + "; ".join(p["text"] for p in kept_prom) + ".")
    if broken_prom:
        facts.append("Promesas incumplidas: " + "; ".join(p["text"] for p in broken_prom) + ".")
    if moment == "end":
        objs = [o for o in state["objectives"] if o.get("resolvedAt") and _closure_rank(o.get("due") or closure) == _closure_rank(closure)]
        if objs:
            facts.append("Objetivos extra de la junta: " + "; ".join(
                f"{o['text']} ({OBJ_WORD.get(o['status'], o['status'])})" for o in objs) + ".")
        marks = [c for c in state.get("boardChecks") or [] if c.get("season") == season]
        if marks:
            facts.append("Objetivos de la junta marcados (sucesos o cierre): " + "; ".join(
                f"{c['objective']} ({'cumplido' if c['status'] == 'done' else 'fallado'})" for c in marks) + ".")
    facts.append(f"Confianza de la junta: {state['meters']['board']}/100.")

    if not pos or not predicted:
        diff = 0
        mood = "sin datos"
    else:
        diff = predicted - pos  # >0 va mejor de lo previsto
        mood = "mejor" if diff >= 2 else "peor" if diff <= -2 else "igual"
    target = max(1, min(predicted or pos or 1, (pos or predicted or 1)))
    if moment == "winter":
        subject = {"mejor": "La junta, encantada a mitad de temporada", "peor": "La junta pide explicaciones",
                   "igual": "Reunión de mitad de temporada", "sin datos": "Reunión de mitad de temporada"}[mood]
        if mood == "peor":
            target = predicted
            options = [
                option("remontada", f"Prometer remontada: acabar entre los {target} primeros", [
                    meter("board", 4),
                    _promise_effect("position", f"Acabar entre los {target} primeros", end_due_next, edition, target=target,
                                    kept=[meter("board", 8), meter("fans", 5)], broken=[meter("board", -10)]),
                ]),
                option("refuerzos", "Pedir refuerzos para el invierno", [_budget_effect(state, 0.05), meter("board", -4)]),
                option("paciencia", "Pedir paciencia y apostar por jóvenes", [meter("board", -4), meter("dressing", 3),
                       _restriction_effect("u23", {"offset": offset, "moment": "end"}, edition)], "paciencia: solo fichajes sub-23"),
            ]
            body = (f"Vamos {pos}º y la plantilla daba para el {predicted}º. Esto no es lo que hablamos en verano. "
                    "Quiero saber cómo piensa darle la vuelta en la segunda vuelta.")
        elif mood == "mejor":
            options = [
                option("premio", "Pedir un premio: más presupuesto en invierno", [_budget_effect(state, 0.05), meter("board", -2)]),
                option("subir", f"Subir el listón: acabar entre los {max(1, pos)} primeros", [
                    meter("board", 5),
                    _objective_effect(f"Acabar entre los {max(1, pos)} primeros", {"kind": "position", "max": max(1, pos)}, end_due_next, edition,
                                      kept=[meter("board", 8), _budget_effect(state, 0.05)], broken=[meter("board", -6)]),
                ]),
                option("rumbo", "Mantener el rumbo sin prometer nada", [meter("board", 2), meter("dressing", 2)]),
            ]
            body = (f"Vamos {pos}º cuando por plantilla nos tocaba el {predicted}º. La directiva está muy satisfecha. "
                    "¿Qué necesita para mantener esto hasta mayo?")
        else:
            options = [
                option("objetivo", f"Fijar objetivo: acabar entre los {target} primeros", [
                    meter("board", 3),
                    _promise_effect("position", f"Acabar entre los {target} primeros", end_due_next, edition, target=target,
                                    kept=[meter("board", 6)], broken=[meter("board", -6)]),
                ]),
                option("fichaje", "Pedir un fichaje para dar un paso más", [_budget_effect(state, 0.03), meter("board", -2)]),
                option("rumbo", "Seguir igual y pasar la siguiente ronda de copa", [meter("board", 1),
                       _word_promise("cup_round", "Pasar la siguiente ronda de copa", {"offset": offset, "moment": "end"}, edition,
                                     kept=[meter("board", 3), meter("fans", 3)], broken=[meter("board", -4)])],
                       "seguir igual y prometer pasar de ronda en copa"),
            ]
            body = (f"Hacemos balance a mitad de temporada. " + (f"Vamos {pos}º, en línea con lo previsto ({predicted}º). " if pos else
                    "No ha apuntado la clasificación en el Editor, así que hablo de oídas. ")
                    + "Quiero saber qué plan tiene para la segunda vuelta.")
    else:
        subject = {"mejor": "Balance de temporada: la junta aplaude", "peor": "Balance de temporada: la junta no está contenta",
                   "igual": "Balance de final de temporada", "sin datos": "Balance de final de temporada"}[mood]
        board = int(state["meters"]["board"])
        rich = board >= 60
        next_target = max(1, (pos or predicted or 1) - (1 if mood != "peor" else 0))
        options = [
            option("dinero", "Pedir más presupuesto para el verano", [_budget_effect(state, 0.08 if rich else 0.03), meter("board", -2 if rich else -4)]),
            option("ambicion", f"Comprometerse: acabar entre los {next_target} primeros la próxima temporada", [
                meter("board", 4),
                _objective_effect(f"Acabar entre los {next_target} primeros", {"kind": "position", "max": next_target}, end_due_next, edition,
                                  kept=[meter("board", 8), meter("fans", 4)], broken=[meter("board", -8)]),
            ]),
            option("continuidad", "Pedir continuidad al proyecto", [meter("board", 1), meter("dressing", 3)]),
        ]
        body = (
            (f"La temporada {season} ha terminado con el equipo {pos}º" + (f" (lo previsto era el {predicted}º)" if predicted else "") + ". ")
            if pos else f"La temporada {season} ha terminado y no ha apuntado la clasificación final en el Editor. "
        ) + {
            "mejor": "La directiva está orgullosa del trabajo.",
            "peor": "No era lo que esperábamos y lo sabe.",
            "igual": "Ha cumplido, pero queremos más.",
            "sin datos": "Hablemos de lo que viene.",
        }[mood] + " Hablemos de la próxima temporada."
    return _message(
        ctx, key=f"closure:{offset}:{moment}", kind="closure", sender="president", subject=subject, body=body, facts=facts,
        options=options, extra={"closure": closure, "mood": mood},
    )


# --------------------------- Medidores en zona roja / alta -----------------------------

def _trigger_meters(state: dict, ctx: dict, edition: int) -> list[dict]:
    g = ctx["game"]
    out = []
    meters = state["meters"]
    stamp = f"{g['seasonOffset']}:{g['window']}"
    due_end = {"offset": g["seasonOffset"], "moment": "end"}
    predicted = (ctx.get("standings") or {}).get("predictedPosition") or 0
    if meters["board"] <= 25 and f"ultimatum:{stamp}" not in state["fired"]:
        target = max(1, predicted or 1)
        out.append(_message(
            ctx, key=f"ultimatum:{stamp}", kind="ultimatum", sender="president",
            subject="Ultimátum de la junta",
            body=(f"La confianza de la junta está bajo mínimos ({meters['board']}/100). No voy a andarme con rodeos: "
                  "o las cosas cambian ya o tendremos que tomar decisiones."),
            facts=[f"Confianza de la junta: {meters['board']}/100."],
            options=[
                option("aceptar", f"Aceptar el ultimátum: acabar entre los {target} primeros", [
                    meter("board", 6),
                    _objective_effect(f"Ultimátum: acabar entre los {target} primeros", {"kind": "position", "max": target}, due_end, edition,
                                      kept=[meter("board", 12)], broken=[meter("board", -15)]),
                ]),
                option("confianza", "Pedir confianza: «El proyecto necesita tiempo»", [meter("board", -3), meter("dressing", 3)]),
                option("recorte", "Ofrecer un recorte del presupuesto como gesto", [_budget_effect(state, -0.05), meter("board", 8)]),
            ],
        ))
    if meters["dressing"] <= 25 and f"mutiny:{stamp}" not in state["fired"]:
        out.append(_message(
            ctx, key=f"mutiny:{stamp}", kind="mutiny", sender="captain",
            subject="El vestuario está roto",
            body=(f"Míster, hablo en nombre del grupo. El ambiente está muy cargado ({meters['dressing']}/100) "
                  "y hay jugadores que ya no creen en lo que hacemos. Necesitamos un gesto."),
            facts=[f"Ánimo del vestuario: {meters['dressing']}/100."],
            options=[
                option("reunion", "Reunión a puerta cerrada con la plantilla", [meter("dressing", 8), meter("board", -2)]),
                option("mano", "Mano dura: «Aquí manda el entrenador»", [meter("dressing", -3), meter("board", 4)]),
                option("capitanes", "Dar más voz a los capitanes", [meter("dressing", 6), meter("fans", 1)]),
            ],
        ))
    if meters["fans"] <= 25 and f"protest:{stamp}" not in state["fired"]:
        out.append(_message(
            ctx, key=f"protest:{stamp}", kind="protest", sender="fans",
            subject="Pañolada en la grada",
            body=(f"La afición ha estallado ({meters['fans']}/100). Pitos, pancartas y una pañolada al final del último partido. "
                  "Los peñistas piden explicaciones públicas."),
            facts=[f"Ánimo de la afición: {meters['fans']}/100."],
            options=[
                option("perdon", "Pedir perdón en rueda de prensa", [meter("fans", 7), meter("dressing", -2)]),
                option("puertas", "Entrenamiento a puertas abiertas", [meter("fans", 5), meter("dressing", 2)]),
                option("ignorar", "Ignorar las críticas", [meter("fans", -4), meter("board", -2)]),
            ],
        ))
    if meters["board"] >= 85 and f"reward:{stamp}" not in state["fired"]:
        out.append(_message(
            ctx, key=f"reward:{stamp}", kind="reward", sender="president",
            subject="La junta quiere premiarle",
            body=(f"La directiva está encantada con su trabajo ({meters['board']}/100). Queremos premiarle: dígame qué necesita."),
            facts=[f"Confianza de la junta: {meters['board']}/100."],
            options=[
                option("dinero", "Más presupuesto para fichajes", [_budget_effect(state, 0.08), meter("board", -5)]),
                option("cantera", "Inversión en la cantera (sin dinero para fichar)", [meter("fans", 4), meter("dressing", 3), meter("board", -3)]),
                option("nada", "«Con su confianza me basta»", [meter("dressing", 2), meter("fans", 2)]),
            ],
        ))
    return out


# --------------------------------------------------------------------------------------
# Promesas, reglas temporales y objetivos extra
# --------------------------------------------------------------------------------------

def _in_squad(ctx: dict, pid: str) -> bool:
    return str(pid) in _squad_by_id(ctx)


def _loaned_out(ctx: dict, pid: str) -> bool:
    edited = ctx.get("_edited") or {}
    if any(str(p.get("id")) == str(pid) for p in edited.get("loanedOut") or []):
        return True
    return any(str(m.get("id")) == str(pid) and m.get("kind") == "loan_out" for m in edited.get("movements") or [])


def _check_position(edition: int, team: str, profile: str, offset: int, target: int) -> tuple[bool | None, str]:
    cp = _checkpoint(edition, team, profile, offset, "end") or _checkpoint(edition, team, profile, offset, "winter")
    pos = (cp or {}).get("position")
    if not pos:
        return None, "No apuntaste la clasificación final en el Editor"
    return int(pos) <= int(target), f"Acabaste {pos}º (objetivo: entre los {target} primeros)"


def _check_promise(prom: dict, ctx: dict, state: dict, edition: int, team: str, profile: str) -> tuple[bool | None, str]:
    kind = prom["kind"]
    player = prom.get("player") or {}
    pid = str(player.get("id") or "")
    name = player.get("name") or "el jugador"
    due = prom["due"]
    if kind == "keep":
        ok = _in_squad(ctx, pid) or _loaned_out(ctx, pid)
        return ok, f"{name} {'sigue en el club' if ok else 'ya no está en el club'}"
    if kind == "sell":
        ok = not _in_squad(ctx, pid)
        return ok, f"{name} {'ya no está en el club' if ok else 'sigue en la plantilla'}"
    if kind == "loan":
        ok = _loaned_out(ctx, pid) or not _in_squad(ctx, pid)
        return ok, f"{name} {'salió cedido' if ok else 'sigue en la plantilla'}"
    if kind == "renew":
        p = _squad_by_id(ctx).get(pid)
        season_end = 2000 + int(edition) + int(due["offset"])
        contract = str((p or {}).get("contract") or "")
        ok = bool(p) and contract.isdigit() and int(contract) > season_end
        return ok, f"{name} {'renovó (contrato hasta ' + contract + ')' if ok else 'no ha renovado'}"
    if kind == "minutes":
        p = _squad_by_id(ctx).get(pid)
        if not p:
            return False, f"{name} ya no está en el club"
        cp = _checkpoint(edition, team, profile, due["offset"], due["moment"])
        apps = [str(r.get("id")) for r in (cp or {}).get("appearances") or []]
        names = [str(r.get("name") or "").casefold() for r in (cp or {}).get("appearances") or []]
        ok = pid in apps or name.casefold() in names or p.get("role") in ("Crucial", "Importante", "Rotación")
        return ok, f"{name} " + ("ha tenido minutos" if ok else "apenas ha jugado (ni rol de rotación ni entre los que más juegan)")
    if kind == "signing":
        known = set((prom.get("extra") or {}).get("knownMids") or [])
        edited = ctx.get("_edited") or {}
        target = int(prom.get("target") or 0)
        new = [m for m in edited.get("movements") or [] if m.get("mid") not in known and m.get("kind") in ("signing", "loan_in", "free_in")]
        best = max([int(m.get("fee") or 0) for m in new] or [0])
        ok = best >= target
        return ok, f"Mayor fichaje desde la promesa: {money(best)} (objetivo {money(target)})"
    if kind == "position":
        return _check_position(edition, team, profile, int(due["offset"]), int(prom.get("target") or 1))
    if kind == "rule_ok":
        snap = (state.get("riskSnapshot") or {}).get(str(due["offset"])) or {}
        failing = snap.get("failing") or []
        ok = prom.get("target") not in failing
        return ok, "El reto " + ("se cumple" if ok else "sigue sin cumplirse")
    if kind == "derby":
        rival = str(prom.get("target") or "").casefold()
        later = [e for e in state.get("events") or [] if e.get("type") == "derby" and (e.get("at") or "") > (prom.get("createdAt") or "")
                 and str((e.get("fields") or {}).get("rival") or "").casefold() == rival]
        if not later:
            return None, f"No apuntaste otro partido ante {prom.get('target')} (añádelo como suceso «Derbi o partido clave»)"
        last = sorted(later, key=lambda e: e.get("at") or "")[0]
        result = (last.get("fields") or {}).get("result")
        return result == "Victoria", f"Siguiente partido ante {prom.get('target')}: {str(result or '?').lower()}"
    if kind == "cup":
        return None, "Sin comprobación automática"
    return None, "Sin comprobación automática"


def _followup_for_promise(prom: dict, ok: bool, ctx: dict, state: dict, edition: int, note: str) -> dict | None:
    """Mensaje de seguimiento: premio o enfado; petición de salida si se rompe una promesa a un jugador."""
    player = prom.get("player") or {}
    name = player.get("name")
    g = ctx["game"]
    due_next = next_closure(g["seasonOffset"], g["window"])
    key = f"follow:{prom['id']}"
    if ok:
        sender = "agent" if prom["kind"] in ("minutes", "renew") else "fans" if prom["kind"] == "signing" else "president"
        return _message(
            ctx, key=key, kind="promise_kept", sender=sender,
            subject=f"Promesa cumplida: {prom['text']}",
            body=(f"Se ha cumplido lo prometido: {_lc(prom['text'])}. {note}. "
                  + ("Mi representado está agradecido." if sender == "agent" else "Se valora que cumpla su palabra.")),
            facts=[f"Promesa cumplida: {prom['text']}. {note}."],
            options=[
                option("gracias", "Agradecer la confianza", [meter("dressing", 1)]),
                option("publico", "Hacerlo público en rueda de prensa", [meter("fans", 2), meter("dressing", -1)]),
            ],
        )
    if prom["kind"] in ("minutes", "renew") and name:
        p = _squad_by_id(ctx).get(str(player.get("id")))
        if not p:
            return None
        return _message(
            ctx, key=key, kind="exit_request", sender="agent",
            subject=f"{name} pide salir",
            body=(f"No se ha cumplido lo prometido ({_lc(prom['text'])}): {note}. "
                  f"{name} se siente engañado y me pide que busque una salida en la próxima ventana."),
            facts=[f"Promesa incumplida con {name}: {prom['text']}. {note}."],
            options=[
                option("vender", "Aceptar: buscarle una salida", [
                    meter("dressing", 1),
                    _promise_effect("sell", f"Vender a {name}", due_next, edition, player=p, kept=[meter("dressing", 2)], broken=[meter("dressing", -5)]),
                ]),
                option("convencer", "Convencerle con una nueva promesa de minutos", [
                    meter("dressing", -1),
                    _promise_effect("minutes", f"Dar minutos a {name} (segunda oportunidad)", due_next, edition, player=p,
                                    kept=[meter("dressing", 5)], broken=[meter("dressing", -8), meter("fans", -2)]),
                ]),
                option("ignorar", "Multarle por sus quejas: tiene contrato", [meter("dressing", -6), _mood_effect(p, "wants_out", "Multado tras pedir salir")],
                       "multar al jugador, polémico"),
            ],
            extra={"player": {"id": str(p["id"]), "name": name}},
        )
    return _message(
        ctx, key=key, kind="promise_broken", sender="president" if prom["kind"] not in ("signing",) else "fans",
        subject=f"Promesa incumplida: {prom['text']}",
        body=f"No se ha cumplido lo prometido ({_lc(prom['text'])}): {note}. La paciencia tiene un límite.",
        facts=[f"Promesa incumplida: {prom['text']}. {note}."],
        options=[
            option("disculpa", "Pedir disculpas y asumir la responsabilidad", [meter("board", 2), meter("dressing", -1)]),
            option("excusa", "Culpar a las circunstancias", [meter("board", -2), meter("fans", -2)]),
        ],
    )


def _resolve(edition: int, team: str, profile: str, state: dict, ctx: dict, closure: dict, out_msgs: list[dict]) -> list[str]:
    """Revisa en un cierre las promesas, reglas y objetivos que vencen. Devuelve lo que ha pasado."""
    notes: list[str] = []
    rank = _closure_rank(closure)
    cups = _cup_results(_checkpoint(edition, team, profile, closure["offset"], closure["moment"]))
    for prom in state["promises"]:
        if prom["status"] != "open" or _closure_rank(prom["due"]) > rank:
            continue
        if prom["kind"] == "word":
            ok, note = _word_auto(prom, state, cups)
            if ok is None:
                prom["status"] = "asking"
                prom["resolvedClosure"] = closure
                out_msgs.append(_word_check_message(prom, ctx))
                notes.append(f"Promesa de palabra por confirmar: {prom['text']} (te preguntan si la cumpliste)")
            else:
                notes.extend(_resolve_word(edition, team, profile, state, prom, "kept" if ok else "broken", note))
            continue
        ok, note = _check_promise(prom, ctx, state, edition, team, profile)
        prom["resolvedAt"] = _now()
        prom["resolvedClosure"] = closure
        prom["note"] = note
        if ok is None:
            prom["status"] = "unknown"
            notes.append(f"Promesa sin comprobar: {prom['text']} ({note})")
            continue
        prom["status"] = "kept" if ok else "broken"
        effects = prom["onKept"] if ok else prom["onBroken"]
        applied = _apply_effects(edition, team, profile, state, effects, source={"promise": prom["id"]})
        prom["applied"] = applied
        notes.append(f"Promesa {'cumplida' if ok else 'incumplida'}: {prom['text']} — {note}" + (f" ({', '.join(applied)})" if applied else ""))
        pl = prom.get("player") or {}
        if pl.get("id") and prom["kind"] in ("minutes", "renew") and _in_squad(ctx, str(pl["id"])):
            _set_mood(state, str(pl["id"]), pl.get("name"), "committed" if ok else "unhappy",
                      f"Promesa {'cumplida' if ok else 'incumplida'}: {prom['text']}", {"season": _season_label(edition, closure["offset"])})
        follow = _followup_for_promise(prom, ok, ctx, state, edition, note)
        if follow:
            out_msgs.append(follow)
    for obj in state["objectives"]:
        if obj["status"] != "open" or _closure_rank(obj["due"]) > rank:
            continue
        check = obj.get("check") or {}
        ok, note = (None, "Sin comprobación automática")
        if check.get("kind") == "position":
            ok, note = _check_position(edition, team, profile, int(obj["due"]["offset"]), int(check.get("max") or 1))
        obj["resolvedAt"] = _now()
        obj["note"] = note
        if ok is None:
            obj["status"] = "unknown"
            notes.append(f"Objetivo extra sin comprobar: {obj['text']} ({note})")
            continue
        obj["status"] = "done" if ok else "failed"
        applied = _apply_effects(edition, team, profile, state, obj["onKept"] if ok else obj["onBroken"], source={"objective": obj["id"]})
        obj["applied"] = applied
        notes.append(f"Objetivo extra {'cumplido' if ok else 'fallado'}: {obj['text']} — {note}" + (f" ({', '.join(applied)})" if applied else ""))
    for rule in state["rules"]:
        if rule["status"] == "active" and _closure_rank(rule["until"]) <= rank:
            rule["status"] = "expired"
            notes.append(f"Termina la regla temporal: {rule['text']}")
    notes.extend(_expire_grants(edition, team, profile, state, closure))
    notes.extend(_cup_board_marks(edition, team, profile, state, ctx, closure))
    if closure["moment"] == "end":
        notes.extend(_season_board_marks(edition, team, profile, state, closure))
    return notes


def _season_board_marks(edition: int, team: str, profile: str, state: dict, closure: dict) -> list[str]:
    """Balance de final de temporada: las copas/ligas marcadas por sucesos cuentan para la junta
    esa temporada (Junta ±4 cada una) y después quedan como historial."""
    season = _season_label(edition, closure["offset"])
    notes = []
    for check in state.get("boardChecks") or []:
        if check.get("season") != season or check.get("counted"):
            continue
        ok = check.get("status") == "done"
        applied = _apply_effects(edition, team, profile, state, [meter("board", BOARD_MARK_POINTS if ok else -BOARD_MARK_POINTS)],
                                 source={"boardCheck": check.get("objective")})
        check["counted"] = True
        check["countedIn"] = _closure_label(edition, closure)
        notes.append(f"Objetivo de la junta «{check['objective']}» {'cumplido' if ok else 'fallado'} esta temporada ({', '.join(applied)})")
    return notes


def _drift_meters(state: dict) -> list[str]:
    """Al pasar de temporada los medidores vuelven un 40 % hacia 50: lo de una temporada pesa menos en la siguiente."""
    moved = []
    for key, label in METERS.items():
        before = int(state["meters"].get(key, 50))
        after = int(round(before + (50 - before) * METER_DRIFT))
        if after != before:
            state["meters"][key] = after
            moved.append(f"{label} {before}→{after}")
    return moved


def _check_rules_now(edition: int, team: str, profile: str, state: dict, ctx: dict, out_msgs: list[dict]) -> None:
    """Reglas temporales: si vendes a un jugador protegido, la regla se rompe al momento."""
    for rule in state["rules"]:
        if rule["status"] != "active" or rule["kind"] != "no_sell":
            continue
        pid = str((rule.get("player") or {}).get("id") or "")
        if _in_squad(ctx, pid) or _loaned_out(ctx, pid):
            continue
        rule["status"] = "broken"
        rule["brokenAt"] = _now()
        name = (rule.get("player") or {}).get("name")
        effects = [meter("fans", -10), meter("dressing", -6), meter("board", -3)]
        applied = _apply_effects(edition, team, profile, state, effects, source={"rule": rule["id"]})
        _history(state, f"Rompiste la regla «{rule['text']}» ({', '.join(applied)})", season=ctx["game"]["season"], window=ctx["game"]["window"], kind="broken")
        for prom in state["promises"]:
            if prom["status"] == "open" and prom["kind"] == "keep" and str((prom.get("player") or {}).get("id")) == pid:
                prom["status"] = "broken"
                prom["resolvedAt"] = _now()
        out_msgs.append(_message(
            ctx, key=f"rulebroken:{rule['id']}", kind="rule_broken", sender="press",
            subject=f"Escándalo: {name} se va pese a la promesa",
            body=(f"El club dijo que {name} no estaba en venta y hoy ya no está. La prensa habla de engaño "
                  "y la grada no lo perdona."),
            facts=[f"Se rompió la regla temporal: {rule['text']}.", f"Efectos aplicados: {', '.join(applied)}."],
            options=[
                option("explicar", "Dar la cara en rueda de prensa", [meter("fans", 3), meter("board", -1)]),
                option("silencio", "No hacer declaraciones", [meter("fans", -3)]),
            ],
        ))


# --------------------------------------------------------------------------------------
# Capítulos (memoria para la IA)
# --------------------------------------------------------------------------------------

def _chapter(edition: int, team: str, profile: str, state: dict, ctx: dict, closure: dict, notes: list[str]) -> dict:
    offset, moment = closure["offset"], closure["moment"]
    cp = _checkpoint(edition, team, profile, offset, moment)
    predicted = (ctx.get("standings") or {}).get("predictedPosition")
    since = None
    if state["chapters"]:
        since = state["chapters"][0].get("at")
    events = [e for e in state["events"] if not since or e.get("at", "") > since]
    decisions = [m for m in state["messages"] if m.get("status") == "answered" and (not since or (m.get("answer") or {}).get("at", "") > since)]
    parts = [f"{_season_label(edition, offset)}, {MOMENT_LABEL[moment]}:"]
    if cp and cp.get("position"):
        parts.append(f"{cp['position']}º en {cp.get('league') or 'liga'}" + (f" (previsto {predicted}º)." if predicted else "."))
    if _cups_text(cp):
        parts.append("Copas: " + _cups_text(cp) + ".")
    if events:
        parts.append("Sucesos: " + "; ".join(e["summary"] for e in events[:6]) + ".")
    if decisions:
        parts.append("Decisiones: " + "; ".join(f"{m['subject']} → {m['answer']['label']}" for m in decisions[:6]) + ".")
    if notes:
        parts.append("Seguimiento: " + "; ".join(notes[:6]) + ".")
    meters = state["meters"]
    parts.append(f"Medidores: Junta {meters['board']}, Vestuario {meters['dressing']}, Afición {meters['fans']}.")
    return {"id": _uid("ch"), "closure": closure, "label": _closure_label(edition, closure), "summary": " ".join(parts), "at": _now()}


def memory_text(state: dict | None, limit: int = 3) -> str:
    if not state:
        return ""
    chapters = [c["summary"] for c in state.get("chapters") or []][:limit]
    open_prom = [p["text"] for p in state.get("promises") or [] if p.get("status") == "open"][:5]
    # Solo lo ocurrido desde el último cierre: lo anterior ya está en los capítulos (si no, la IA habla de
    # la final de copa o de las últimas jornadas de la temporada pasada como si estuvieran por jugarse).
    since = ((state.get("chapters") or [{}])[0] or {}).get("at") or ""
    recent = [e["summary"] for e in state.get("events") or [] if (e.get("at") or "") > since][:4]
    bits = []
    if chapters:
        bits.append("Capítulos anteriores (ya terminados, no hables de ellos como si estuvieran por jugarse): " + " | ".join(reversed(chapters)))
    if recent:
        bits.append("Sucesos recientes: " + "; ".join(recent))
    if open_prom:
        bits.append("Promesas abiertas: " + "; ".join(open_prom))
    return "\n".join(bits)


def brief(edition: int, team: str, profile: str) -> dict | None:
    """Resumen para el contexto de la partida (IA, chat). Solo lee: no genera mensajes."""
    state = load(edition, team, profile)
    if not state:
        return None
    return {
        "meters": {METERS[k]: v for k, v in state["meters"].items()},
        "openPromises": [p["text"] for p in state["promises"] if p["status"] == "open"][:6],
        "rules": [r["text"] for r in state["rules"] if r["status"] == "active"][:4],
        "objectives": [o["text"] for o in state["objectives"] if o["status"] == "open"][:4],
        "events": [e["summary"] for e in state["events"]][:6],
        "chapters": [c["summary"] for c in state["chapters"]][:3],
        "pending": _pending_count(state),
    }


# --------------------------------------------------------------------------------------
# Revisión (sync): detecta lo que ha pasado y genera mensajes
# --------------------------------------------------------------------------------------

def _reached_closures(edited: dict | None) -> list[dict]:
    offset = int((edited or {}).get("seasonOffset") or 0)
    window = overlay.current_window(edited)
    out = []
    for o in range(0, offset):
        out += [{"offset": o, "moment": "winter"}, {"offset": o, "moment": "end"}]
    if window == "winter":
        out.append({"offset": offset, "moment": "winter"})
    return out


def _init_state(edition: int, team: str, profile: str, ctx: dict) -> dict:
    state = _empty()
    edited = ctx.get("_edited")
    g = ctx["game"]
    state["createdAt"] = _now()
    state["start"] = {"offset": g["seasonOffset"], "window": g["window"], "season": g["season"]}
    # Lo que ya había pasado antes de empezar la bandeja no genera mensajes.
    reached = _reached_closures(edited)
    current_winter = {"offset": g["seasonOffset"], "moment": "winter"}
    state["processed"] = [c for c in reached if c != current_winter]
    state["seenMids"] = [m.get("mid") for m in (edited or {}).get("movements") or [] if m.get("mid")]
    state["budgetRef"] = _current_budget(edition, team, profile) or None
    # Medidores iniciales a partir del contexto: si ya hay clasificación, la junta parte de ahí.
    st = ctx.get("standings") or {}
    cur = (st.get("current") or {}).get("position")
    pred = st.get("predictedPosition")
    if cur and pred:
        state["meters"]["board"] = int(_clamp(50 + (pred - cur) * 3, 30, 70))
        state["meters"]["fans"] = int(_clamp(50 + (pred - cur) * 2, 35, 65))
    risk = (ctx.get("rules") or {}).get("risk") or {}
    state["meters"]["board"] = int(_clamp(state["meters"]["board"] - 2 * len(risk.get("failing") or []), 20, 80))
    _history(state, "Empieza la bandeja del despacho", season=g["season"], window=g["window"])
    return state


def _snapshot(state: dict, ctx: dict) -> None:
    snap = dict(state.get("snapshot") or {})
    for p in ctx.get("squad") or []:
        snap[str(p.get("id"))] = {"name": p.get("name"), "overall": p.get("overall"), "role": p.get("role"), "value": p.get("value"),
                                  "age": p.get("age"), "potential": p.get("potential"), "positions": p.get("positions"), "wage": p.get("wage")}
    state["snapshot"] = dict(list(snap.items())[-200:])
    risk = (ctx.get("rules") or {}).get("risk") or {}
    state.setdefault("riskSnapshot", {})[str(ctx["game"]["seasonOffset"])] = {
        "failing": [r["id"] for r in risk.get("failing") or []],
        "atRisk": [r["id"] for r in risk.get("atRisk") or []],
        "at": _now(),
    }


def _is_moment_message(msg: dict) -> bool:
    """Preguntas ligadas a un momento concreto (sucesos, sus secuencias y movimientos de la plantilla)."""
    key, kind = str(msg.get("key") or ""), str(msg.get("kind") or "")
    return bool(msg.get("event")) or kind.startswith(("event", "move_")) or key.startswith(("ev:", "mv:", "move:", "moves:"))


def _expire_stale(state: dict, closure: dict) -> int:
    """Al llegar un cierre, las preguntas del momento que siguen sin responder y son del tramo que se cierra
    caducan (sin efectos): ya no tiene sentido preguntar por la final de copa o el tramo final una vez cerrada la temporada."""
    rank = _closure_rank(closure)
    n = 0
    for msg in state["messages"]:
        if msg.get("status") != "pending" or not _is_moment_message(msg):
            continue
        off = msg.get("seasonOffset")
        if off is None:
            continue
        ends = {"offset": int(off), "moment": "winter" if msg.get("window") == "summer" else "end"}
        if _closure_rank(ends) <= rank:
            msg["status"] = "expired"
            msg["answer"] = {"optionId": None, "label": "No llegaste a responder: caducó con el cierre", "at": _now(), "applied": []}
            msg.pop("receiving", None)
            n += 1
    return n


def sync(edition: int, team: str, profile: str) -> dict:
    """Mira la partida y genera los mensajes que tocan. Devuelve el estado guardado."""
    edition, team = int(edition), team.strip()
    profile = (profile or "default").strip() or "default"
    with _LOCK:
        ctx = _context(edition, team, profile)
        state = load(edition, team, profile)
        new_msgs: list[dict] = []
        if state is None:
            state = _init_state(edition, team, profile, ctx)
            new_msgs.append(_welcome(state, ctx, edition, team, profile))
        if not state.get("budgetRef"):
            state["budgetRef"] = _current_budget(edition, team, profile) or None

        cutoff = _now()
        # Reglas temporales rotas (venta de un protegido) y restricciones de mercado incumplidas.
        _check_rules_now(edition, team, profile, state, ctx, new_msgs)
        _check_restrictions(edition, team, profile, state, ctx, new_msgs)
        for note in _clean_moods(state, ctx):
            _history(state, note, season=ctx["game"]["season"], window=ctx["game"]["window"], kind="mood")

        # Cierres alcanzados y aún no revisados.
        processed = [tuple(_closure_rank(c)) for c in state["processed"]]
        pending_closures = [c for c in _reached_closures(ctx.get("_edited")) if _closure_rank(c) not in processed]
        for closure in pending_closures:
            expired = _expire_stale(state, closure)
            notes = _resolve(edition, team, profile, state, ctx, closure, new_msgs)
            if expired:
                notes.append(f"{expired} {'pregunta' if expired == 1 else 'preguntas'} del tramo sin responder {'caduca' if expired == 1 else 'caducan'} con el cierre")
            if closure["moment"] == "end" and state.get("closingNotes"):
                # Lo que contestaste en los pop-ups de cierre de temporada (season_close.py).
                notes = list(state.pop("closingNotes")) + notes
            new_msgs.extend(_mood_messages(state, ctx, edition, closure, cutoff))
            # Si se cierran varios tramos a la vez (p. ej. toda la temporada), solo el balance del último.
            msg = _board_closure_message(state, ctx, edition, team, profile, closure) if closure is pending_closures[-1] else None
            if msg:
                new_msgs.append(msg)
            state["chapters"].insert(0, _chapter(edition, team, profile, state, ctx, closure, notes))
            state["processed"].append(closure)
            if closure["moment"] == "end":
                drift = _drift_meters(state)
                if drift:
                    notes.append("Nueva temporada: los medidores vuelven un 40 % hacia 50 (" + ", ".join(drift) + ")")
            for note in notes:
                _history(state, note, season=_season_label(edition, closure["offset"]), window=closure["moment"], kind="closure")
            _history(state, f"Cierre: {_closure_label(edition, closure)}", season=_season_label(edition, closure["offset"]), window=closure["moment"], kind="closure")

        # Seguimientos programados (mensajes encadenados) cuyo cierre ya pasó.
        new_msgs.extend(_deliver_chains(state, ctx))

        # Mensajes automáticos de la ventana abierta.
        auto: list[dict] = []
        for fn in (
            lambda: _trigger_sales(state, ctx, edition),
            lambda: _trigger_offer(state, ctx, edition, team),
            lambda: _trigger_contracts(state, ctx, edition),
            lambda: _trigger_youth(state, ctx, edition),
            lambda: _trigger_risk(state, ctx, edition),
            lambda: _trigger_board_sale(state, ctx, edition, team),
            lambda: _trigger_profile(state, ctx, edition),
        ):
            try:
                auto.extend(fn())
            except Exception as error:  # un disparador roto no tumba la bandeja
                _history(state, f"Aviso interno: {error}", season=ctx["game"]["season"], window=ctx["game"]["window"], kind="error")
        room = max(0, min(MAX_NEW_PER_SYNC, MAX_PENDING - _pending_count(state) - len(new_msgs)))
        # Las ventas de figuras no esperan: son noticia del momento.
        # Ventas y movimientos de la plantilla no esperan: son noticia del momento (los menores van agrupados).
        urgent = [m for m in auto if m["kind"] == "sale" or str(m["kind"]).startswith("move_")]
        rest = [m for m in auto if m not in urgent]
        new_msgs.extend(urgent + rest[:room])
        for dropped in rest[room:]:  # esperan a que haya hueco: no gastan su turno de ventana
            if dropped["kind"] == "youth":
                marker = f"youthwin:{dropped['seasonOffset']}:{dropped['window']}"
                state["fired"] = [k for k in state["fired"] if k != marker]

        # Rivales de la partida: mensaje de configuración, no ocupa hueco de la ventana.
        try:
            new_msgs.extend(_trigger_rivals(state, ctx, edition, team))
        except Exception as error:
            _history(state, f"Aviso interno: {error}", season=ctx["game"]["season"], window=ctx["game"]["window"], kind="error")
        added = [m for m in new_msgs if _push(state, m)]
        # Medidores tras lo anterior.
        for m in _trigger_meters(state, ctx, edition):
            if _push(state, m):
                added.append(m)
        _snapshot(state, ctx)
        _store(edition, team, profile, state)
    # Textos pendientes de redactar (también los que dejó a medias un reinicio del servidor).
    if any((m.get("text") or {}).get("ai") in ("queued", "running") for m in state["messages"]):
        _queue_ai(edition, team, profile)
    return state


# --------------------------------------------------------------------------------------
# Responder y sucesos manuales
# --------------------------------------------------------------------------------------

def answer(edition: int, team: str, profile: str, message_id: str, option_id: str) -> dict:
    edition, team = int(edition), team.strip()
    with _LOCK:
        state = load(edition, team, profile)
        if not state:
            raise ValueError("La bandeja todavía no existe en esta partida")
        msg = next((m for m in state["messages"] if m["id"] == message_id), None)
        if not msg:
            raise ValueError("Ese mensaje ya no existe")
        if msg["status"] != "pending":
            raise ValueError("Ese mensaje ya está respondido")
        if msg.get("receiving"):
            raise ValueError("El mensaje todavía se está recibiendo")
        opt = next((o for o in msg["options"] if o["id"] == option_id), None)
        if not opt:
            raise ValueError("Esa respuesta no existe")
        source = {"message": msg["id"], "season": msg["season"], "seasonOffset": msg["seasonOffset"], "window": msg["window"]}
        applied = _apply_effects(edition, team, profile, state, opt["effects"], source=source)
        msg["status"] = "answered"
        msg["answer"] = {"optionId": opt["id"], "label": opt["label"], "at": _now(), "applied": applied}
        tone = opt.get("profile") or _tone_of(f"{opt.get('stance') or ''} {opt['label']}")
        if tone:
            state.setdefault("profile", {})[tone] = int(state["profile"].get(tone) or 0) + 1
            msg["answer"]["profile"] = tone
        pushed_next = False
        if msg.get("sequence"):
            nxt = _next_in_sequence(state, msg, opt)
            pushed_next = bool(nxt) and _push(state, nxt)
        if msg.get("kind") == "word_check":
            prom = next((x for x in state["promises"] if x["id"] == msg.get("promise")), None)
            status = next((e.get("status") for e in opt["effects"] if e.get("t") == "resolve"), None)
            reaction = _word_reaction(msg, prom, status) if prom and status else None
            if reaction:
                _push(state, reaction)
        _history(state, f"{msg['senderLabel']} · {msg['subject']}: «{opt['label']}»" + (f" ({', '.join(applied)})" if applied else ""),
                 season=msg["season"], window=msg["window"], kind="answer")
        _store(edition, team, profile, state)
    if pushed_next:
        _queue_ai(edition, team, profile)  # el siguiente interlocutor llega «recibiéndose» y la IA lo redacta
    return state


# --------------------------------------------------------------------------------------
# Rivales de la partida: la afición propone 5 clubes y eliges uno o varios
# --------------------------------------------------------------------------------------

RIVAL_NEAR = 3   # los más cercanos
RIVAL_POOL = 8   # de los 8 más cercanos salen...
RIVAL_TOP = 2    # ...los 2 más potentes que no estén ya entre los cercanos


def _b11(entry: dict) -> int:
    return int(entry.get("best11Overall") or entry.get("avgOverall") or 0)


_PROPOSALS: dict[tuple[int, str], list[dict]] = {}


def rival_proposals(edition: int, team: str) -> list[dict]:
    """5 propuestas: los 3 clubes más cercanos (distancia entre ciudades) y los 2 más potentes
    (media del once) de los 8 más cercanos, sin repetir. Sin datos de ciudad, se usa la liga."""
    key = (int(edition), team.strip().casefold())
    if key in _PROPOSALS:
        return [dict(x) for x in _PROPOSALS[key]]
    from . import club_relations

    frame = data.load_players_frame(int(edition))
    catalog = club_relations.build_club_catalog(frame, team.strip())
    own_city = club_relations.infer_club_city(team.strip()) or ""
    geo = sorted((c for c in catalog if c.get("sameCountry") and c.get("distanceKm") is not None),
                 key=lambda c: (c["distanceKm"], -_b11(c), c["club"].casefold()))
    out: list[dict] = []
    if len(geo) >= RIVAL_NEAR + RIVAL_TOP:
        for c in geo[:RIVAL_NEAR]:
            where = f"misma ciudad ({c['city']})" if not c["distanceKm"] else f"{c['city']}, a {c['distanceKm']} km de {own_city or 'tu ciudad'}"
            out.append({"club": c["club"], "city": c.get("city"), "distanceKm": c["distanceKm"], "best11": _b11(c),
                        "group": "near", "reason": f"Cercano: {where}"})
        pool = sorted(geo[RIVAL_NEAR:RIVAL_POOL], key=lambda c: (-_b11(c), c["distanceKm"], c["club"].casefold()))
        for c in pool[:RIVAL_TOP]:
            out.append({"club": c["club"], "city": c.get("city"), "distanceKm": c["distanceKm"], "best11": _b11(c),
                        "group": "top", "reason": f"El más potente entre los {RIVAL_POOL} más cercanos: media del once {_b11(c)} ({c.get('city')}, a {c['distanceKm']} km)"})
    else:
        # Sin ciudades fiables: los de nivel más parecido en tu liga y los 2 más fuertes de la liga.
        table = [(club, b) for club, b in (data.league_rank(edition, team) or {}).get("table", [])]
        mine = next((b for club, b in table if club.casefold() == team.strip().casefold()), None)
        others = [(club, int(b or 0)) for club, b in table if club.casefold() != team.strip().casefold()]
        if mine is not None:
            for club, b in sorted(others, key=lambda x: (abs(x[1] - int(mine)), x[0].casefold()))[:RIVAL_NEAR]:
                out.append({"club": club, "city": None, "distanceKm": None, "best11": b, "group": "near",
                            "reason": f"Nivel parecido en tu liga (media del once {b})"})
        taken = {x["club"] for x in out}
        for club, b in sorted(others, key=lambda x: -x[1]):
            if len(out) >= RIVAL_NEAR + RIVAL_TOP:
                break
            if club not in taken:
                out.append({"club": club, "city": None, "distanceKm": None, "best11": b, "group": "top",
                            "reason": f"De los más potentes de tu liga (media del once {b})"})
    _PROPOSALS[key] = [dict(x) for x in out]
    return out


def chosen_rivals(edition: int, team: str, profile: str) -> list[str]:
    """Rivales elegidos en la Bandeja (vacío si aún no se han elegido)."""
    try:
        state = load(int(edition), team.strip(), (profile or "default").strip() or "default")
    except Exception:
        return []
    return list(((state or {}).get("rivals") or {}).get("clubs") or [])


def _rivals_message(state: dict, ctx: dict, edition: int, team: str, key: str,
                    subject: str = "Elige a vuestros rivales") -> dict | None:
    try:
        picks = rival_proposals(edition, team)
    except Exception:
        return None
    if not picks:
        return None
    current = ((state.get("rivals") or {}).get("clubs")) or []
    near = ", ".join(p["club"] for p in picks if p["group"] == "near")
    body = ("Míster, en la grada queremos saber contra quién se juega de verdad. Le proponemos los clubes más cercanos "
            f"({near}) y los más fuertes de la zona. Marque uno o varios: esos partidos serán nuestros derbis.")
    if current:
        body += f" Ahora mismo son: {', '.join(current)}."
    if key.startswith("rivals:season:") and current:
        body = ("Míster, empieza una temporada nueva y la grada repasa sus derbis. Si no dice nada, seguimos con "
                f"los mismos ({', '.join(current)}). Puede confirmarlos o cambiar: le proponemos los más cercanos "
                f"({near}) y los más fuertes de la zona.")
    msg = _message(
        ctx, key=key, kind="rivals_pick", sender="fans", subject=subject, body=body,
        facts=[f"Propuestos: {', '.join(p['club'] for p in picks)}."],
        options=[option("confirm", "Confirmar rivales", [meter("fans", 1)])],
        extra={"pick": {"clubs": picks, "min": 1, "max": len(picks), "selected": current}},
    )
    msg["speaker"] = "El portavoz de la federación de peñas"
    msg["text"] = {"source": "template", "ai": "off"}  # mensaje de configuración: no lo reescribe la IA
    return msg


def renew_rivals(state: dict, season: str, season_offset: int) -> bool:
    """Pasa los rivales elegidos a la temporada nueva (siguen valiendo hasta que los cambies).
    Guarda los de la temporada anterior en `rivals.history`. Devuelve si ha renovado algo."""
    rivals = state.get("rivals") or {}
    if not rivals.get("clubs") or int(rivals.get("seasonOffset") or 0) >= int(season_offset):
        return False
    history = list(rivals.get("history") or [])
    history.insert(0, {"season": rivals.get("season"), "seasonOffset": rivals.get("seasonOffset"), "clubs": list(rivals["clubs"])})
    rivals.update({"season": season, "seasonOffset": int(season_offset), "renewedAt": _now(), "history": history[:10]})
    state["rivals"] = rivals
    return True


def _trigger_rivals(state: dict, ctx: dict, edition: int, team: str) -> list[dict]:
    """Una vez por partida si aún no hay rivales elegidos y, al empezar cada temporada, los renueva
    (los mismos clubes pasan a la temporada nueva) y pregunta si se mantienen."""
    g = ctx["game"]
    if (state.get("rivals") or {}).get("clubs"):
        if not renew_rivals(state, g["season"], int(g["seasonOffset"] or 0)):
            return []
        _history(state, f"Rivales renovados para {g['season']}: {', '.join(state['rivals']['clubs'])}",
                 season=g["season"], window=g["window"], kind="rule")
        msg = _rivals_message(state, ctx, edition, team, f"rivals:season:{int(g['seasonOffset'] or 0)}",
                              subject="Rivales para la nueva temporada")
        return [msg] if msg else []
    if "rivals:auto" in state["fired"]:
        return []
    msg = _rivals_message(state, ctx, edition, team, "rivals:auto")
    return [msg] if msg else []


def ask_rivals(edition: int, team: str, profile: str) -> dict:
    """Botón «Elegir rivales»: manda otra vez la propuesta (se pueden cambiar cuando quieras)."""
    edition, team = int(edition), team.strip()
    with _LOCK:
        ctx = _context(edition, team, profile)
        state = load(edition, team, profile) or sync(edition, team, profile)
        if not any(m.get("kind") == "rivals_pick" and m["status"] == "pending" for m in state["messages"]):
            msg = _rivals_message(state, ctx, edition, team, f"rivals:ask:{_fired_with(state, 'rivals:') + 1}")
            if not msg:
                raise ValueError("No hay datos para proponer rivales a este club")
            _push(state, msg)
        _store(edition, team, profile, state)
    return state


def pick_rivals(edition: int, team: str, profile: str, message_id: str, clubs: list[str]) -> dict:
    edition, team = int(edition), team.strip()
    with _LOCK:
        state = load(edition, team, profile)
        msg = next((m for m in (state or {}).get("messages") or [] if m["id"] == message_id), None)
        if not msg or msg.get("kind") != "rivals_pick":
            raise ValueError("Ese mensaje ya no existe")
        if msg["status"] != "pending":
            raise ValueError("Ese mensaje ya está respondido")
        allowed = {p["club"]: p for p in msg["pick"]["clubs"]}
        chosen = [c for c in dict.fromkeys(str(c).strip() for c in clubs or []) if c in allowed]
        if not chosen:
            raise ValueError("Marca al menos un rival")
        opt = msg["options"][0]
        source = {"message": msg["id"], "season": msg["season"], "seasonOffset": msg["seasonOffset"], "window": msg["window"]}
        applied = _apply_effects(edition, team, profile, state, opt["effects"], source=source)
        label = "Rivales: " + ", ".join(chosen)
        msg["status"] = "answered"
        msg["answer"] = {"optionId": opt["id"], "label": label, "at": _now(), "applied": applied, "clubs": chosen}
        prev = state.get("rivals") or {}
        state["rivals"] = {"clubs": chosen, "details": [allowed[c] for c in chosen], "at": _now(),
                           "season": msg["season"], "seasonOffset": max(int(msg["seasonOffset"] or 0), int(prev.get("seasonOffset") or 0))}
        if prev.get("history"):
            state["rivals"]["history"] = prev["history"]
        if prev.get("seasonOffset") is not None and int(prev.get("seasonOffset") or 0) > int(msg["seasonOffset"] or 0):
            state["rivals"]["season"] = prev.get("season") or msg["season"]
        _history(state, f"Rivales de la partida: {', '.join(chosen)}", season=msg["season"], window=msg["window"], kind="answer")
        _store(edition, team, profile, state)
    return state


EVENT_TYPES: dict[str, dict] = {
    "cup_out": {
        "label": "Eliminación en copa",
        "hint": "Llegarán mensajes de la prensa y, si duele, de la junta. El impacto lo sabrás al elegir qué responder. Marca el objetivo de copa de la junta.",
        "fields": [
            {"key": "round", "label": "Ronda", "type": "select", "options": ["Primera ronda", "Dieciseisavos", "Octavos", "Cuartos", "Semifinal", "Final"]},
            {"key": "rival", "label": "Rival", "type": "club"},
        ],
    },
    "position": {
        "label": "Posición a X jornadas del final",
        "hint": "El capitán te escribirá para saber qué pides para el final. El impacto lo sabrás al responder.",
        "fields": [
            {"key": "position", "label": "Puesto", "type": "number", "min": 1, "max": 40},
            {"key": "left", "label": "Jornadas que quedan", "type": "number", "min": 1, "max": 30},
            {"key": "gap", "label": "Puntos al objetivo (+ por encima, − por debajo)", "type": "number", "min": -60, "max": 60},
        ],
    },
    "derby": {
        "label": "Derbi o partido clave",
        "hint": "La afición o la prensa te escribirán. El impacto lo sabrás al elegir qué responder.",
        "fields": [
            {"key": "rival", "label": "Rival", "type": "club"},
            {"key": "result", "label": "Resultado", "type": "select", "options": ["Victoria", "Empate", "Derrota"]},
            {"key": "score", "label": "Marcador (opcional)", "type": "text", "placeholder": "2-1"},
        ],
    },
    "injury": {
        "label": "Lesión larga",
        "hint": "Llega un mensaje del presidente para decidir cómo cubrir la baja.",
        "fields": [
            {"key": "player", "label": "Jugador", "type": "player"},
            {"key": "months", "label": "Meses de baja", "type": "number", "min": 1, "max": 12},
        ],
    },
    "streak": {
        "label": "Racha",
        "hint": "La prensa o el presidente te escribirán según cómo vaya la racha. El impacto lo sabrás al responder.",
        "fields": [
            {"key": "kind", "label": "Tipo", "type": "select", "options": ["Victorias seguidas", "Derrotas seguidas", "Partidos sin perder", "Partidos sin ganar"]},
            {"key": "count", "label": "Partidos", "type": "number", "min": 2, "max": 30},
        ],
    },
    "title": {
        "label": "Título o plaza europea",
        "hint": "El presidente y el capitán te escribirán. Marca cumplido el objetivo de la junta que corresponda.",
        "fields": [
            {"key": "kind", "label": "Qué has conseguido", "type": "select", "options": ["Liga", "Copa nacional", "Supercopa", "Competición europea", "Plaza de Champions", "Plaza europea", "Ascenso"]},
            {"key": "detail", "label": "Detalle (opcional)", "type": "text", "placeholder": "Final ante…"},
        ],
    },
    "other": {
        "label": "Otro",
        "hint": "La prensa se hará eco. Indica a quién afecta y el impacto lo sabrás al responder.",
        "fields": [
            {"key": "text", "label": "¿Qué ha pasado?", "type": "textarea", "placeholder": "Ej.: el capitán ha discutido con el preparador físico"},
            {"key": "effect", "label": "¿A quién afecta? (opcional)", "type": "select", "options": ["A nadie en especial", "Bueno para la junta", "Malo para la junta", "Bueno para el vestuario", "Malo para el vestuario", "Bueno para la afición", "Malo para la afición"]},
        ],
    },
}
EARLY_ROUNDS = {"Primera ronda", "Dieciseisavos", "Octavos"}
_OTHER_EFFECTS = {
    "Junta +5": ("board", 5), "Junta −5": ("board", -5), "Junta -5": ("board", -5),
    "Vestuario +5": ("dressing", 5), "Vestuario −5": ("dressing", -5), "Vestuario -5": ("dressing", -5),
    "Afición +5": ("fans", 5), "Afición −5": ("fans", -5), "Afición -5": ("fans", -5),
    "Bueno para la junta": ("board", 5), "Malo para la junta": ("board", -5),
    "Bueno para el vestuario": ("dressing", 5), "Malo para el vestuario": ("dressing", -5),
    "Bueno para la afición": ("fans", 5), "Malo para la afición": ("fans", -5),
}


def _with_article(name: str) -> str:
    """«la Copa de Rusia», «la FA Cup», «el Trofeo…»: artículo para nombres de competición."""
    low = (name or "").casefold()
    if low.startswith(("la ", "el ", "los ", "las ")):
        return name
    male = ("trofeo", "torneo", "campeonato", "trophée", "dfb-pokal", "dfl-supercup", "johan cruijff schaal", "campeón de campeones")
    return ("el " if low.startswith(male) else "la ") + name


def _event_competitions(cat: dict, etype: str) -> list[dict]:
    if etype == "cup_out":
        return [c for c in cat.get("cups") or [] if c.get("kind") == "cup"] + list(cat.get("continental") or [])
    if etype == "title":
        return [cat["league"]] + list(cat.get("cups") or []) + list(cat.get("continental") or [])
    return []


def _pick_competition(cat: dict, value: Any, etype: str) -> dict | None:
    name = str(value or "").strip()
    if not name:
        return None
    for c in _event_competitions(cat, etype):
        if c["name"].casefold() == name.casefold() or c.get("id") == name:
            return c
    return None


def event_types_for(cat: dict) -> list[dict]:
    """Tipos de suceso con el selector de competición (nombres oficiales de la temporada)."""
    out = []
    for k, v in EVENT_TYPES.items():
        item = {"id": k, **v, "fields": [dict(f) for f in v["fields"]]}
        comps = _event_competitions(cat, k)
        if comps:
            item["fields"].insert(0, {"key": "competition", "label": "Competición", "type": "select",
                                      "options": [c["name"] for c in comps]})
        out.append(item)
    return out


def _voice_key(etype: str, clean: dict, msg: dict) -> str:
    variant = ""
    if etype == "derby":
        variant = f".{clean.get('result')}"
    elif etype == "streak":
        variant = ".good" if clean.get("kind") in ("Victorias seguidas", "Partidos sin perder") else ".bad"
    return f"{etype}{variant}.{msg['sender']}"


def _voice_data(ctx: dict, etype: str, clean: dict, extra: dict) -> dict:
    """Datos concretos para los textos: rival, marcador, ronda, competición, puesto, jugadores…"""
    stars = sorted(_stars(ctx), key=lambda p: -int(p.get("overall") or 0))
    score = clean.get("score") or ""
    count = clean.get("count")
    months = clean.get("months")
    data = {
        **{k: v for k, v in clean.items() if v is not None},
        "rnd": str(clean.get("round") or "").lower(),
        "cup": _with_article(clean.get("competition") or "la copa") if clean.get("competition") else "la copa",
        "score_txt": f" ({score})" if score else "",
        "score_or_win": score or "triunfo",
        "score_or_loss": score or "resultado",
        "kind": str(clean.get("kind") or "").lower(),
        "count_cap": str(count or ""),
        "months_txt": f"{months} {'mes' if months == 1 else 'meses'}" if months else "",
        "keyman": stars[0]["name"] if stars else "",
        "player": clean.get("playerName") or "",
        "pos": clean.get("position") or "",
        **extra,
    }
    return data


def _apply_voice(state: dict, msg: dict, vkey: str, data: dict, seed: str, alt: dict | None = None) -> None:
    """Pregunta de un interlocutor concreto y respuestas realistas del banco (rotando variantes)."""
    bank = event_voices.VOICES.get(vkey)
    msg["voice"] = vkey
    msg["voiceData"] = data
    msg["speaker"] = event_voices.speaker(state, msg["sender"], seed)
    if not bank:
        return
    msg["body"] = event_voices.render(event_voices.pick(state, f"{vkey}.q", bank["q"], seed)[1], data)
    for o in msg["options"]:
        variants = bank["a"].get((alt or {}).get(o["id"], o["id"]))
        if variants:
            o["label"] = event_voices.render(event_voices.pick(state, f"{vkey}.a.{o['id']}", variants, seed)[1], data)
    msg["templateBody"] = msg["body"]
    if msg["speaker"]:
        msg["facts"] = [f"Quién pregunta: {msg['speaker']}."] + list(msg.get("facts") or [])


def _followups(state: dict, ctx: dict, vkey: str, data: dict, eid: str, single: bool,
               key_prefix: str = "ev", extra: dict | None = None) -> list[dict]:
    """Siguientes interlocutores de la secuencia (aún sin enviar: llegan al responder al anterior)."""
    out = []
    for i, spec in enumerate(event_voices.FOLLOWUPS.get(vkey) or []):
        if spec.get("when") == "no_board" and not single:
            continue
        options = [option(o["id"], event_voices.render(event_voices.pick(state, f"{vkey}.f{i}.{o['id']}", o["a"], eid)[1], data),
                          [meter(m, d) for m, d in o["fx"]], o["stance"]) for o in spec["options"]]
        msg = _message(ctx, key=f"{key_prefix}:{eid}:f{i}", kind=f"event_{spec['sender']}", sender=spec["sender"],
                       subject=event_voices.render(spec["subject"], data), body="", facts=[], options=options,
                       extra=dict(extra) if extra is not None else {"event": eid})
        msg["followSpec"] = [vkey, i]
        msg["voiceData"] = data
        msg["speaker"] = event_voices.speaker(state, spec["sender"], eid)
        out.append(msg)
    return out


def _next_in_sequence(state: dict, prev: dict, opt: dict) -> dict | None:
    """Prepara el siguiente mensaje de la secuencia: reacciona a lo que acabas de responder."""
    seq = list(prev.pop("sequence", None) or [])
    if not seq:
        return None
    nxt = seq[0]
    nxt["sequence"] = seq[1:]
    said = opt["label"].strip().strip("«»\"").strip().rstrip(".").strip()
    tone = opt.get("profile") or _tone_of(f"{opt.get('stance') or ''} {opt['label']}")
    data = {**(nxt.get("voiceData") or {}), "said": said}
    seed = nxt["id"]
    if nxt.get("followSpec"):
        vkey, i = nxt["followSpec"]
        spec = (event_voices.FOLLOWUPS.get(vkey) or [])[i]
        variants = (spec.get("q_by") or {}).get(opt["id"]) or (spec.get("tone_q") or {}).get(tone) or spec["q"]
        nxt["body"] = event_voices.render(event_voices.pick(state, f"{vkey}.f{i}.q.{tone or 'x'}", variants, seed)[1], data)
    else:
        prefix = event_voices.REACT_PREFIX.get(nxt["sender"]) or ["«{said}»."]
        nxt["body"] = event_voices.render(event_voices.pick(state, f"prefix.{nxt['sender']}", prefix, seed)[1], data) + " " + nxt["body"]
    nxt["facts"] = ([f"Quién pregunta: {nxt['speaker']}."] if nxt.get("speaker") else []) + [
        f"Antes, a {prev.get('speaker') or prev['senderLabel'].lower()}, el entrenador respondió: «{said}»."] + [
        f for f in nxt.get("facts") or [] if not f.startswith("Quién pregunta")]
    base = [meter(m, d) for m, d in event_voices.REACTION_BASE.get((nxt["sender"], tone or ""), [])]
    if base:
        nxt["options"] = [{**o, "effects": _fold_meters(o["effects"], base)} for o in nxt["options"]]
        nxt["reactionBase"] = [{"m": e["m"], "d": e["d"]} for e in base]
    nxt["templateBody"] = nxt["body"]
    nxt["createdAt"] = _now()
    nxt["receiving"] = True
    nxt["templateOptions"] = {o["id"]: o["label"] for o in nxt["options"]}
    nxt["text"] = {"source": "template", "ai": "queued"}
    return nxt


def _int_field(fields: dict, key: str, low: int, high: int, default: int | None = None) -> int | None:
    try:
        return int(_clamp(int(round(float(fields.get(key)))), low, high))
    except (TypeError, ValueError):
        return default


def _text_field(fields: dict, key: str, limit: int = 80) -> str:
    return str(fields.get(key) or "").strip()[:limit]


def _board_objective(ctx: dict, category: str) -> dict | None:
    for o in (ctx.get("rules") or {}).get("board") or []:
        if str(o.get("category") or "").casefold().startswith(category.casefold()):
            return o
    return None


def _mark_board(state: dict, ctx: dict, category: str, status: str, event_id: str, note: str) -> dict | None:
    obj = _board_objective(ctx, category)
    if not obj:
        return None
    check = {"objective": obj["text"], "category": obj.get("category"), "status": status, "event": event_id,
             "season": ctx["game"]["season"], "note": note, "at": _now()}
    state["boardChecks"] = [c for c in state["boardChecks"] if not (c["objective"] == obj["text"] and c["season"] == check["season"])]
    state["boardChecks"].insert(0, check)
    return check


# --------------------------------------------------------------------------------------
# Promesas de palabra y consecuencias (ánimo, restricciones, perfil, encadenados, primas)
# El motor decide siempre los efectos; la IA solo redacta.
# --------------------------------------------------------------------------------------

WORD_KINDS = {
    "derby_win": "ganar el próximo partido ante un rival",
    "cup_round": "pasar la siguiente ronda de copa",
    "win3": "ganar los próximos 3 partidos de liga",
    "home_unbeaten": "no perder en casa hasta el cierre",
    "youth_start": "dar la titularidad a un canterano",
    "style": "cambiar el estilo de juego",
    "bench": "sentar a un jugador unos partidos",
}
WORD_STATUS = {"kept": "cumplida", "partial": "cumplida a medias", "broken": "incumplida"}


def _word_promise(wkind: str, text: str, due: dict, edition: int, *, sender: str = "president",
                  kept: list[dict], broken: list[dict], player: dict | None = None, target: Any = None) -> dict:
    """Promesa que no se puede comprobar con los datos: al vencer te preguntan si la cumpliste."""
    eff = _promise_effect("word", text, due, edition, player=player, target=target, kept=kept, broken=broken,
                          extra={"wkind": wkind, "sender": sender})
    eff["label"] = f"Promesa de palabra: {text}"
    eff["word"] = True
    eff["detail"] += ". Es de palabra: al vencer te preguntarán si la cumpliste"
    return eff


def _word_auto(prom: dict, state: dict, cups: list[dict] | None = None) -> tuple[bool | None, str]:
    """Algunas promesas de palabra se cierran solas con los sucesos que apuntas después."""
    wkind = (prom.get("extra") or {}).get("wkind")
    since = prom.get("createdAt") or ""
    later = sorted((e for e in state.get("events") or [] if (e.get("at") or "") > since), key=lambda e: e.get("at") or "")
    if wkind == "derby_win":
        rival = str(prom.get("target") or "").casefold()
        for e in later:
            if e.get("type") == "derby" and str((e.get("fields") or {}).get("rival") or "").casefold() == rival:
                result = (e.get("fields") or {}).get("result")
                return result == "Victoria", f"Siguiente partido ante {prom.get('target')}: {str(result or '?').lower()}"
    if wkind == "cup_round":
        for e in later:
            if e.get("type") == "cup_out":
                return False, e.get("summary") or "Eliminados de la copa"
            if e.get("type") == "title" and (e.get("fields") or {}).get("kind") in ("Copa nacional", "Supercopa"):
                return True, e.get("summary") or "Copa ganada"
        # Lo apuntado en el cierre del Editor: llegar a semifinales o más = cumplida; caer pronto = incumplida.
        for r in cups or []:
            if r.get("kind") != "cup":
                continue
            if r.get("result") in ("Semifinal", "Final", "Campeón"):
                return True, competitions.result_text(r)
            if r.get("result") in ("Primeras rondas", "Dieciseisavos"):
                return False, competitions.result_text(r)
    if wkind == "win3":
        for e in later:
            if e.get("type") == "streak":
                kind = (e.get("fields") or {}).get("kind")
                count = int((e.get("fields") or {}).get("count") or 0)
                if kind == "Victorias seguidas" and count >= 3:
                    return True, f"Racha apuntada: {count} victorias seguidas"
                if kind in ("Derrotas seguidas", "Partidos sin ganar"):
                    return False, f"Racha apuntada: {count} {str(kind).lower()}"
    return None, "Sin datos: te preguntarán si la cumpliste"


def _resolve_word(edition: int, team: str, profile: str, state: dict, prom: dict, status: str, note: str,
                  apply: bool = True) -> list[str]:
    """Cierra una promesa de palabra (sola o con tu respuesta) y aplica su premio o castigo.
    Con apply=False el premio o castigo ya lo aplicó la respuesta elegida."""
    if not apply:
        effects = []
    elif status == "kept":
        effects = prom.get("onKept") or []
    elif status == "broken":
        effects = prom.get("onBroken") or []
    else:  # a medias: la mitad del castigo
        effects = [meter(e["m"], int(e["d"] / 2) or (-1 if e["d"] < 0 else 1)) for e in prom.get("onBroken") or [] if e.get("t") == "meter"]
    prom["status"] = status
    prom["resolvedAt"] = _now()
    prom["note"] = note
    prom["applied"] = _apply_effects(edition, team, profile, state, effects, source={"promise": prom["id"]})
    # Una pregunta pendiente sobre esta promesa ya no hace falta.
    state["messages"] = [m for m in state["messages"] if not (m.get("kind") == "word_check" and m.get("promise") == prom["id"] and m["status"] == "pending")]
    if prom.get("player") and (prom.get("extra") or {}).get("wkind") == "youth_start":
        pid = str(prom["player"].get("id"))
        _set_mood(state, pid, prom["player"].get("name"), "committed" if status == "kept" else "unhappy",
                  f"Promesa de palabra {WORD_STATUS[status]}: {prom['text']}")
    return [f"Promesa de palabra {WORD_STATUS[status]}: {prom['text']} — {note}" + (f" ({', '.join(prom['applied'])})" if prom["applied"] else "")]


def _auto_resolve_words(edition: int, team: str, profile: str, state: dict) -> list[str]:
    notes = []
    for prom in state["promises"]:
        if prom.get("kind") != "word" or prom["status"] not in ("open", "asking"):
            continue
        ok, note = _word_auto(prom, state)
        if ok is not None:
            notes.extend(_resolve_word(edition, team, profile, state, prom, "kept" if ok else "broken", note))
    return notes


def _word_check_message(prom: dict, ctx: dict) -> dict:
    sender = (prom.get("extra") or {}).get("sender") or "president"
    half = [meter(e["m"], int(e["d"] / 2) or (-1 if e["d"] < 0 else 1)) for e in prom.get("onBroken") or [] if e.get("t") == "meter"]
    made = prom.get("createdSeason") or ""
    return _message(
        ctx, key=f"word:{prom['id']}", kind="word_check", sender=sender,
        subject=f"¿Cumpliste tu palabra? {prom['text']}",
        body=(f"Hace un tiempo nos dio su palabra: «{prom['text']}»" + (f" ({made})" if made else "")
              + ". Esto no sale en ningún papel, así que se lo pregunto directamente: ¿lo ha cumplido?"),
        facts=[f"Promesa de palabra: {prom['text']}.", "La app no puede comprobarla: responde con sinceridad."],
        options=[
            option("si", "Sí, lo cumplí", list(prom.get("onKept") or []) + [{"t": "resolve", "promise": prom["id"], "status": "kept", "label": "Promesa cumplida", "tone": "up"}], "lo cumplí"),
            option("medias", "A medias: no del todo", half + [{"t": "resolve", "promise": prom["id"], "status": "partial", "label": "Promesa a medias", "tone": "down"}], "a medias, con calma"),
            option("no", "No, no lo cumplí", list(prom.get("onBroken") or []) + [{"t": "resolve", "promise": prom["id"], "status": "broken", "label": "Promesa incumplida", "tone": "down"}], "reconocer que no lo cumplí"),
        ],
        extra={"promise": prom["id"]},
    )


def _word_reaction(msg: dict, prom: dict, status: str) -> dict | None:
    """Reacción del remitente tras responder «¿Cumpliste tu palabra?»."""
    if status == "partial":
        return None
    ctx = {"game": {"season": msg["season"], "seasonOffset": msg["seasonOffset"], "window": msg["window"]}}
    sender = msg.get("sender") or "president"
    if status == "kept":
        return _message(
            ctx, key=f"wordre:{prom['id']}", kind="word_reaction", sender=sender,
            subject=f"Palabra cumplida: {prom['text']}",
            body=f"Dijo «{prom['text']}» y lo ha cumplido. Eso vale más que cualquier titular. ¿Lo hacemos público?",
            facts=[f"Promesa de palabra cumplida: {prom['text']}."],
            options=[
                option("publico", "Contarlo en rueda de prensa", [meter("fans", 2), meter("dressing", -1)], "presumir de palabra cumplida"),
                option("grupo", "«El mérito es del grupo»", [meter("dressing", 2)], "humildad: el mérito es del grupo"),
                option("siguiente", "«Ahora, a por el siguiente objetivo»", [meter("board", 2)], "ambición: siguiente objetivo"),
            ],
        )
    return _message(
        ctx, key=f"wordre:{prom['id']}", kind="word_reaction", sender=sender,
        subject=f"Palabra rota: {prom['text']}",
        body=f"Nos dijo «{prom['text']}» y no ha sido así. La confianza se gana con hechos. ¿Qué tiene que decir?",
        facts=[f"Promesa de palabra incumplida: {prom['text']}."],
        options=[
            option("perdon", "Pedir perdón y asumirlo", [meter("board", 1), meter("dressing", 1)], "pedir perdón, con calma"),
            option("excusa", "Culpar a las circunstancias", [meter("board", -2), meter("fans", -2)], "excusas y polémica"),
            option("nueva", "«La próxima vez lo cumpliré»", [meter("fans", 1), meter("board", -1)], "prometer que la próxima vez sí"),
        ],
    )


# ---- Estado de ánimo de jugadores ---------------------------------------------------

MOODS = {"unhappy": "Descontento", "wants_out": "Pide salir", "committed": "Comprometido"}


def _mood_effect(player: dict, mood: str, reason: str) -> dict:
    return {"t": "mood", "player": {"id": str(player.get("id")), "name": player.get("name")}, "mood": mood, "reason": reason,
            "label": f"{player.get('name')}: {MOODS[mood].lower()}", "tone": "up" if mood == "committed" else "down"}


def _set_mood(state: dict, pid: str, name: str | None, mood: str, reason: str, source: dict | None = None) -> None:
    moods = state.setdefault("moods", {})
    prev = (moods.get(pid) or {}).get("mood")
    if mood == "unhappy" and prev == "unhappy":
        mood = "wants_out"  # otra decepción: ya pide salir
    moods[pid] = {"id": pid, "name": name, "mood": mood, "label": MOODS[mood], "reason": reason, "since": _now(),
                  "season": (source or {}).get("season"), "seasonOffset": (source or {}).get("seasonOffset"),
                  "window": (source or {}).get("window")}


def _clean_moods(state: dict, ctx: dict) -> list[str]:
    notes = []
    for pid, mood in list((state.get("moods") or {}).items()):
        if not _in_squad(ctx, pid) and not _loaned_out(ctx, pid):
            state["moods"].pop(pid, None)
            if mood.get("mood") != "committed":
                notes.append(f"{mood.get('name')} ya no está en el club: se acaba su {mood.get('label', '').lower()}")
    return notes


def _mood_messages(state: dict, ctx: dict, edition: int, closure: dict, cutoff: str) -> list[dict]:
    """En cada cierre, quien sigue descontento o pidiendo salir vuelve a la carga (agente o ultimátum)."""
    out = []
    g = ctx["game"]
    due = next_closure(g["seasonOffset"], g["window"])
    squad = _squad_by_id(ctx)
    for pid, mood in (state.get("moods") or {}).items():
        # Solo quien ya estaba así antes de este cierre (lo que pasa en el propio cierre espera al siguiente).
        if mood.get("mood") not in ("unhappy", "wants_out") or (mood.get("since") or "") >= cutoff:
            continue
        p = squad.get(pid)
        if not p:
            continue
        name = p["name"]
        key = f"mood:{pid}:{closure['offset']}:{closure['moment']}"
        if key in state["fired"]:
            continue
        if mood["mood"] == "unhappy":
            out.append(_message(
                ctx, key=key, kind="mood", sender="agent", subject=f"{name} sigue descontento",
                body=(f"Le escribo otra vez por {name}. Sigue sin estar a gusto ({_lc(mood.get('reason') or 'no se siente importante')}). "
                      "Si nada cambia, pedirá salir. ¿Qué le digo?"),
                facts=[f"{name} ({p.get('positions')}, {p.get('age')} años, media {p.get('overall')}) está descontento: {mood.get('reason')}."],
                options=[
                    option("minutos", f"Prometer minutos a {name}", [meter("dressing", 1),
                        _promise_effect("minutes", f"Dar minutos a {name}", due, edition, player=p, kept=[meter("dressing", 4)], broken=[meter("dressing", -5)])],
                        "prometer minutos con calma"),
                    option("salida", f"Abrirle la puerta: buscarle salida", [meter("dressing", -1), _mood_effect(p, "wants_out", "El club le abre la puerta"),
                        _promise_effect("sell", f"Vender a {name}", due, edition, player=p, kept=[meter("board", 2)], broken=[meter("dressing", -3)])],
                        "buscarle una salida"),
                    option("multa", f"Multarle por quejarse en público", [meter("dressing", -3), meter("board", 1), _mood_effect(p, "wants_out", "Multado por quejarse")],
                           "multar al jugador, polémico"),
                ],
                extra={"player": {"id": pid, "name": name}},
            ))
        else:
            out.append(_message(
                ctx, key=key, kind="mood", sender="agent", subject=f"Ultimátum: {name} quiere salir",
                body=(f"{name} quiere irse y no va a cambiar de idea. Hay clubes interesados. "
                      "O le buscamos salida en este mercado o el ambiente se va a enrarecer. ¿Qué decide?"),
                facts=[f"{name} pide salir: {mood.get('reason')}."],
                options=[
                    option("vender", f"Vender a {name} en este mercado", [meter("dressing", 1),
                        _promise_effect("sell", f"Vender a {name}", due, edition, player=p, kept=[meter("dressing", 2), meter("board", 2)], broken=[meter("dressing", -5)])],
                        "aceptar y vender, con calma"),
                    option("renovar", f"Convencerle con una renovación", [meter("board", -2),
                        _promise_effect("renew", f"Renovar a {name}", {"offset": g["seasonOffset"], "moment": "end"}, edition, player=p,
                                        kept=[meter("dressing", 4)], broken=[meter("dressing", -6)])],
                        "prometer una renovación"),
                    option("sentar", f"Sentarle 3 partidos por indisciplina", [meter("dressing", -2), meter("board", 1),
                        _word_promise("bench", f"Sentar a {name} 3 partidos", due, edition, sender="captain", player=p,
                                      kept=[meter("board", 2)], broken=[meter("dressing", -3)])],
                        "castigar y sentar al jugador, polémico"),
                ],
                extra={"player": {"id": pid, "name": name}},
            ))
    return out


# ---- Restricciones de mercado -------------------------------------------------------

RESTRICTION_KINDS = ("no_signing", "wage_cap", "u23")


def _restriction_effect(kind: str, due: dict, edition: int, value: int | None = None) -> dict:
    when = _closure_label(edition, due)
    text = {"no_signing": "No fichar a nadie en este mercado",
            "wage_cap": f"Ningún fichaje puede cobrar más de {money(value or 0)}/semana en este mercado",
            "u23": "Solo fichajes sub-23 en este mercado"}[kind]
    return {"t": "restriction", "kind": kind, "value": value, "until": due, "text": text,
            "label": f"Restricción: {text}", "detail": f"Hasta el {when}. Si la rompes: Junta −6", "tone": "rule"}


def _check_restrictions(edition: int, team: str, profile: str, state: dict, ctx: dict, out_msgs: list[dict]) -> None:
    """Restricciones de la junta: un fichaje que las incumple las rompe al momento."""
    edited = ctx.get("_edited") or {}
    squad = _squad_by_id(ctx)
    for rule in state["rules"]:
        if rule["status"] != "active" or rule["kind"] not in RESTRICTION_KINDS:
            continue
        known = set(rule.get("knownMids") or [])
        arrivals = [m for m in edited.get("movements") or [] if m.get("mid") not in known and m.get("kind") in ("signing", "loan_in", "free_in")
                    and int(m.get("season") or 0) == int(rule.get("offset") or 0) and m.get("window") == rule.get("window", m.get("window"))]
        bad = None
        for m in arrivals:
            p = squad.get(str(m.get("id"))) or {}
            if rule["kind"] == "no_signing" or (rule["kind"] == "wage_cap" and int(p.get("wage") or 0) > int(rule.get("value") or 0)) \
                    or (rule["kind"] == "u23" and int(p.get("age") or 0) > 23):
                bad = (m, p)
                break
        if not bad:
            continue
        m, p = bad
        name = m.get("name") or p.get("name") or "un jugador"
        same = next((x for x in out_msgs if x.get("kind") == "restriction_broken" and x.get("mid") == m.get("mid")), None)
        rule["status"] = "broken"
        rule["brokenAt"] = _now()
        applied = _apply_effects(edition, team, profile, state, [meter("board", -6)], source={"rule": rule["id"]})
        _history(state, f"Restricción rota al fichar a {name}: {rule['text']} ({', '.join(applied)})",
                 season=ctx["game"]["season"], window=ctx["game"]["window"], kind="rule")
        if same:  # un mismo fichaje rompe varias restricciones: un solo mensaje
            same["facts"].insert(1, f"Restricción de la junta: {rule['text']}.")
            continue
        out_msgs.append(_message(
            ctx, key=f"restr:{rule['id']}", kind="restriction_broken", sender="president",
            subject=f"Ha fichado a {name} saltándose lo acordado",
            body=(f"Acordamos esto: «{rule['text']}». Y ahora leo que ha llegado {name}. "
                  "La junta no está para que se ignoren sus decisiones. ¿Qué explicación tiene?"),
            facts=[f"Restricción de la junta: {rule['text']}.", f"Fichaje que la incumple: {name}."],
            options=[
                option("disculpa", "Pedir disculpas: no volverá a pasar", [meter("board", 2)], "pedir disculpas con calma"),
                option("defender", f"Defender el fichaje de {name}", [meter("board", -3), meter("fans", 2)], "defender el fichaje, ambicioso"),
                option("compensar", "Compensarlo vendiendo a otro", [meter("board", 1), meter("dressing", -2)], "compensar con una venta"),
            ],
            extra={"mid": m.get("mid")},
        ))


# ---- Perfil de entrenador ------------------------------------------------------------

PROFILES = {"calm": "Calmado", "ambitious": "Ambicioso", "controversial": "Polémico"}
_PROFILE_WORDS = {
    "controversial": ("árbitro", "arbitraje", "culpable", "señalar", "multa", "multar", "sentar", "polémic", "castig",
                      "no voy a hablar", "rechazar", "negarse", "ignorar", "excusa", "no estuvieron a la altura", "lo mantengo"),
    "ambitious": ("prometer", "promet", "vamos a por", "soñar", "presupuesto", "fichaje", "refuerzo", "listón", "ambici",
                  "subir", "exigir", "más arriba", "premio", "remontada", "ganaremos", "ganar", "objetivo", "prima"),
    "calm": ("paciencia", "humildad", "pies en el suelo", "perdón", "confianza", "autocrítica", "culpa mía", "prudencia",
             "defender a los jugadores", "explicaciones", "continuidad", "rumbo", "calma", "agradecer", "aguantar",
             "seguir igual", "disculpa", "rectificar", "mérito es del grupo", "puertas adentro"),
}


def _tone_of(text: str) -> str | None:
    low = (text or "").lower()
    for key in ("controversial", "ambitious", "calm"):
        if any(w in low for w in _PROFILE_WORDS[key]):
            return key
    return None


def coach_profile(state: dict) -> dict:
    scores = {k: int((state.get("profile") or {}).get(k) or 0) for k in PROFILES}
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    total = sum(scores.values())
    dominant = ranked[0][0] if total >= 3 and ranked[0][1] > ranked[1][1] else None
    return {"scores": scores, "total": total, "dominant": dominant, "label": PROFILES.get(dominant) if dominant else "Sin definir",
            "labels": PROFILES}


def _profile_ai_line(state: dict) -> str:
    prof = coach_profile(state)
    if not prof["dominant"]:
        return ""
    return {"calm": "El entrenador tiene fama de calmado y dialogante: que el tono sea respetuoso.",
            "ambitious": "El entrenador tiene fama de ambicioso: háblale de objetivos y exigencia.",
            "controversial": "El entrenador tiene fama de polémico: el tono puede ser más tenso y directo."}[prof["dominant"]]


def _trigger_profile(state: dict, ctx: dict, edition: int) -> list[dict]:
    """El perfil cambia quién te escribe: polémico → más prensa; ambicioso → la junta sube el listón; calmado → el capitán."""
    prof = coach_profile(state)
    g = ctx["game"]
    key = f"profile:{g['seasonOffset']}:{g['window']}"
    if not prof["dominant"] or key in state["fired"]:
        return []
    due = next_closure(g["seasonOffset"], g["window"])
    due_end = {"offset": g["seasonOffset"], "moment": "end"}
    predicted = (ctx.get("standings") or {}).get("predictedPosition") or 5
    if prof["dominant"] == "controversial":
        return [_message(
            ctx, key=key, kind="profile_press", sender="press", subject="La prensa busca su próximo titular",
            body=("Sus últimas declaraciones han dado mucho que hablar y hoy la sala de prensa está llena. "
                  "Le preguntan si piensa seguir así. ¿Qué responde?"),
            facts=[f"Perfil del entrenador: {prof['label'].lower()} ({prof['scores']['controversial']} respuestas polémicas)."],
            options=[
                option("sigo", "«Yo digo lo que pienso, siempre»", [meter("fans", 3), meter("board", -3)], "mantener la polémica"),
                option("calmo", "«Hablemos solo de fútbol»", [meter("board", 2), meter("fans", -1)], "rebajar el tono con calma"),
                option("reto", "«Que hablen; ganaremos el próximo partido de liga»", [meter("fans", 2),
                    _word_promise("win3", "Ganar los próximos 3 partidos de liga", due, edition, sender="press",
                                  kept=[meter("fans", 3)], broken=[meter("fans", -4)])], "prometer victorias, ambicioso"),
            ],
        )]
    if prof["dominant"] == "ambitious":
        target = max(1, int(predicted) - 1)
        return [_message(
            ctx, key=key, kind="profile_board", sender="president", subject="La junta toma nota de su ambición",
            body=(f"Habla de objetivos grandes y eso nos gusta. Si tanto confía, la junta le propone un reto: acabar entre los {target} primeros. "
                  "¿Lo acepta?"),
            facts=[f"Perfil del entrenador: ambicioso. Previsto por la media del once: {predicted}º."],
            options=[
                option("acepto", f"Aceptar: acabar entre los {target} primeros", [meter("board", 3),
                    _objective_effect(f"Acabar entre los {target} primeros", {"kind": "position", "max": target}, due_end, edition,
                                      kept=[meter("board", 6)], broken=[meter("board", -6)])], "aceptar el reto, ambicioso"),
                option("prudente", "«Prefiero no poner números»", [meter("board", -2)], "prudencia, con calma"),
                option("prima", "Aceptar si hay prima para el vestuario", [meter("dressing", 3), _bonus_effect(state, 0.02)],
                       "pedir prima para el grupo"),
            ],
        )]
    return [_message(
        ctx, key=key, kind="profile_captain", sender="captain", subject="El vestuario valora su calma",
        body="Míster, el grupo agradece que no nos señale en público. ¿Podemos pedirle algo para seguir así?",
        facts=["Perfil del entrenador: calmado."],
        options=[
            option("charla", "Una charla de grupo cada semana", [meter("dressing", 3)], "diálogo con calma"),
            option("exige", "«Mi calma no es blandura: os exijo más»", [meter("dressing", -1), meter("board", 2)], "exigir más"),
            option("cantera", "Dar paso a los jóvenes que lo merezcan", [meter("fans", 2),
                _word_promise("youth_start", "Dar la titularidad a un canterano en los próximos partidos", due, edition, sender="captain",
                              kept=[meter("fans", 3), meter("dressing", 1)], broken=[meter("dressing", -3)])], "prometer minutos a la cantera"),
        ],
    )]


# ---- Junta obliga a escuchar ofertas --------------------------------------------------

def _trigger_board_sale(state: dict, ctx: dict, edition: int, team: str) -> list[dict]:
    g = ctx["game"]
    key = f"boardsale:{g['seasonOffset']}"
    if key in state["fired"] or int(state["meters"].get("board", 50)) > 55:
        return []
    squad = [p for p in ctx.get("squad") or [] if not p.get("onLoan") and int(p.get("value") or 0) > 0 and int(p.get("age") or 0) >= 26]
    if len(squad) < 2:
        return []
    squad.sort(key=lambda p: -int(p.get("value") or 0))
    p = squad[1] if len(squad) > 1 else squad[0]  # no la estrella: el segundo más caro
    rng = _rng(edition, team, key, p["id"])
    fee = int(round(int(p["value"]) * rng.uniform(0.95, 1.2) / 50_000.0)) * 50_000
    try:
        table = [club for club, _ in (data.league_rank(edition, team) or {}).get("table", []) if club.casefold() != team.casefold()]
    except Exception:
        table = []
    buyer = rng.choice(table) if table else "un club de la liga"
    due = next_closure(g["seasonOffset"], g["window"])
    return [_message(
        ctx, key=key, kind="board_sale", sender="president", subject=f"La junta quiere escuchar ofertas por {p['name']}",
        body=(f"{buyer} ofrece {money(fee)} por {p['name']}. Las cuentas mandan y la junta quiere que lo escuche en serio. "
              "¿Qué hacemos?"),
        facts=[f"Oferta de {buyer}: {money(fee)} por {p['name']} ({p.get('positions')}, {p.get('age')} años, media {p.get('overall')}, valor {money(p.get('value'))}).",
               f"Confianza de la junta: {state['meters']['board']}/100."],
        options=[
            option("aceptar", f"Aceptar: vender a {p['name']} en el FIFA", [meter("board", 4), meter("dressing", -1),
                _promise_effect("sell", f"Vender a {p['name']}", due, edition, player=p, kept=[meter("board", 3)], broken=[meter("board", -6)])],
                "aceptar la venta con calma"),
            option("negociar", f"Negociar: venderlo solo si suben a {money(int(fee * 1.2 / 50_000) * 50_000)}", [meter("board", 1),
                _promise_effect("sell", f"Vender a {p['name']} si mejoran la oferta", due, edition, player=p, kept=[meter("board", 2)], broken=[meter("board", -3)])],
                "negociar un punto intermedio"),
            option("rechazar", f"Rechazar: {p['name']} no se vende", [meter("board", -6), meter("fans", 3), meter("dressing", 1)],
                   "rechazar la venta, polémico"),
        ],
        extra={"player": {"id": str(p["id"]), "name": p["name"]}},
    )]


# ---- Mensajes encadenados -----------------------------------------------------------

def _chain_effect(due: dict, edition: int, sender: str, subject: str, body: str, facts: list[str], options: list[dict]) -> dict:
    return {"t": "chain", "due": due, "msg": {"sender": sender, "subject": subject, "body": body, "facts": facts, "options": options},
            "label": f"{SENDERS[sender]} volverá a escribirte", "detail": f"En el {_closure_label(edition, due)}", "tone": "info"}


def _deliver_chains(state: dict, ctx: dict) -> list[dict]:
    """Seguimientos programados: llegan cuando ya pasó el cierre que tenían fijado."""
    done_rank = max((_closure_rank(c) for c in state["processed"]), default=(-1, -1))
    out = []
    for item in state.get("scheduled") or []:
        if item.get("delivered") or _closure_rank(item["due"]) > done_rank:
            continue
        spec = item["msg"]
        out.append(_message(ctx, key=f"chain:{item['id']}", kind="chain", sender=spec["sender"], subject=spec["subject"],
                            body=spec["body"], facts=spec.get("facts") or [], options=spec["options"]))
        item["delivered"] = _now()
    return out


# ---- Primas ----------------------------------------------------------------------------

def _bonus_effect(state: dict, pct: float) -> dict | None:
    ref = int(state.get("budgetRef") or 0)
    amount = int(round(ref * pct / 10_000.0)) * 10_000
    if amount <= 0:
        return None
    return {"t": "bonus", "amount": -amount, "label": f"Prima: −{money(amount)} del presupuesto",
            "detail": "Sale del presupuesto de fichajes (dentro del tope de la temporada) y no se devuelve", "tone": "down"}


def _positions(p: dict) -> list[str]:
    raw = p.get("positions") or []
    if isinstance(raw, str):
        raw = raw.replace("/", ",").split(",")
    return [str(x).strip().upper() for x in raw if str(x).strip()]


def _stand_in(ctx: dict, player: dict) -> dict | None:
    """Quién puede cubrir a un lesionado: misma posición, preferiblemente joven, nunca él mismo."""
    pos = set(_positions(player)[:1])
    cands = [p for p in ctx.get("squad") or [] if str(p.get("id")) != str(player.get("id")) and not p.get("onLoan")
             and pos & set(_positions(p))]
    if not cands:
        return None
    cands.sort(key=lambda p: (int(p.get("age") or 99) > 23, p.get("role") in ROLES_STAR, -int(p.get("overall") or 0)))
    return cands[0]


def _wage_cap(ctx: dict) -> int:
    wages = sorted(int(p.get("wage") or 0) for p in ctx.get("squad") or [] if int(p.get("wage") or 0) > 0)
    mid = wages[len(wages) // 2] if wages else 10_000
    return int(round(mid * 1.5 / 1_000.0)) * 1_000


def _known_mids(ctx: dict) -> list[str]:
    return [m.get("mid") for m in (ctx.get("_edited") or {}).get("movements") or [] if m.get("mid")]


def add_event(edition: int, team: str, profile: str, etype: str, fields: dict | None) -> dict:
    """Suceso manual: queda en la partida y lanza 1-2 mensajes de 3 respuestas; su impacto (medidores y, a veces,
    una promesa) va en las respuestas y lo decide el motor."""
    edition, team = int(edition), team.strip()
    profile = (profile or "default").strip() or "default"
    if etype not in EVENT_TYPES:
        raise ValueError("Tipo de suceso desconocido")
    fields = fields if isinstance(fields, dict) else {}
    state = sync(edition, team, profile)  # asegura estado y cierres al día
    with _LOCK:
        state = load(edition, team, profile) or state
        ctx = _context(edition, team, profile)
        g = ctx["game"]
        eid = _uid("ev")
        msgs: list[dict] = []
        effects: list[dict] = []
        board_check = None
        predicted = (ctx.get("standings") or {}).get("predictedPosition")
        due_end = {"offset": g["seasonOffset"], "moment": "end"}
        due_next = next_closure(g["seasonOffset"], g["window"])
        clean: dict[str, Any] = {}
        summary = ""

        cat = _comp_catalog(edition, team, g["seasonOffset"])
        comp = _pick_competition(cat, fields.get("competition"), etype)

        if etype == "cup_out":
            rnd = _text_field(fields, "round", 30) or "Octavos"
            if rnd not in EVENT_TYPES["cup_out"]["fields"][0]["options"]:
                rnd = "Octavos"
            rival = _text_field(fields, "rival") or "un rival"
            clean = {"round": rnd, "rival": rival, "competition": comp["name"] if comp else None}
            early = rnd in EARLY_ROUNDS
            deep = rnd in ("Semifinal", "Final")
            effects = [meter("board", -8), meter("fans", -5)] if early else [meter("board", -1), meter("fans", 2)] if deep else [meter("board", -4), meter("fans", -3)]
            cup_name = comp["name"] if comp else "la copa"
            summary = f"Eliminados de {_with_article(cup_name)} en {rnd.lower()} ante {rival}"
            status = "failed" if early else "done" if deep else ("done" if rnd == "Cuartos" else "failed")
            if comp and comp.get("kind") == "continental":
                board_check = _mark_board(state, ctx, "Competición cont", status, eid, summary)
            else:
                board_check = _mark_board(state, ctx, "Copa", status, eid, summary)
            facts = [summary + "."]
            if board_check:
                facts.append(f"Objetivo de la junta «{board_check['objective']}»: {'cumplido' if status == 'done' else 'fallado'}.")
            board_follows = early or (board_check and status == "failed")
            cup_target = max(1, predicted or 1)
            liga_fx = [meter("fans", 1), _word_promise("win3", "Ganar los próximos 3 partidos de liga", due_next, edition, sender="press",
                                                       kept=[meter("fans", 3), meter("board", 1)], broken=[meter("fans", -4)])] if board_follows else [
                meter("fans", 1),
                _promise_effect("position", f"Acabar entre los {cup_target} primeros", due_end, edition, target=cup_target,
                                kept=[meter("fans", 4), meter("board", 3)], broken=[meter("fans", -4), meter("board", -3)]),
            ]
            msgs.append(_message(
                ctx, key=f"ev:{eid}:press", kind="event_press", sender="press",
                subject=f"Rueda de prensa tras caer ante {rival}",
                body=(f"Los periodistas le esperan tras la eliminación en {rnd.lower()} de {_with_article(cup_name)} ante {rival}. "
                      + ("Era una ronda asequible y la crítica es dura. " if early else "La afición reconoce el camino recorrido. ")
                      + f"La primera pregunta va directa: ¿quién es el responsable de caer ante {rival}?"),
                facts=facts,
                options=[
                    option("culpa", f"«La eliminación ante {rival} es culpa mía»", [meter("dressing", 3), meter("board", 1), meter("fans", -1)], "autocrítica: el entrenador asume la culpa"),
                    option("liga", f"«Hemos caído en {rnd.lower()}; ganaremos los próximos 3 de liga»" if board_follows
                           else f"«Hemos caído en {rnd.lower()}; ahora, entre los {cup_target} primeros en liga»", liga_fx,
                           "pasar página y centrarse en la liga" + (", prometiendo ganar los próximos 3" if board_follows else f", prometiendo acabar entre los {cup_target} primeros")),
                    option("arbitro", f"«El arbitraje nos ha condenado ante {rival}»", [meter("fans", 3), meter("board", -3),
                        _chain_effect(due_next, edition, "press", f"¿Mantiene lo que dijo del árbitro ante {rival}?",
                                      (f"Tras caer en {rnd.lower()} ante {rival} culpó al arbitraje. Ha pasado un tiempo y la federación "
                                       "ha pedido explicaciones. ¿Mantiene sus palabras?"),
                                      [f"Declaración anterior: culpó al arbitraje de la eliminación ante {rival}."],
                                      [option("mantengo", "«Lo mantengo, palabra por palabra»", [meter("fans", 2), meter("board", -3)], "mantener la polémica"),
                                       option("rectifico", "Rectificar: «Me dejé llevar»", [meter("board", 2), meter("fans", -1)], "rectificar con calma"),
                                       option("futbol", "«Prefiero hablar de fútbol»", [meter("dressing", 1), meter("board", 1)], "pasar página")])],
                           "culpar al árbitro"),
                ],
                extra={"event": eid},
            ))
            if board_follows:
                ultimatum = state["meters"]["board"] - 8 < 35
                target = max(1, predicted or 1)
                msgs.append(_message(
                    ctx, key=f"ev:{eid}:board", kind="event_board", sender="president",
                    subject=f"La junta, decepcionada tras {_with_article(cup_name)}" if not ultimatum else f"Ultimátum tras {_with_article(cup_name)}",
                    body=(f"Caer en {rnd.lower()} de {_with_article(cup_name)} ante {rival} no entraba en los planes. " + (f"El objetivo era «{board_check['objective']}». " if board_check else "")
                          + ("La paciencia de la junta se acaba. " if ultimatum else "")
                          + "¿Cómo piensa compensar esta eliminación?"),
                    facts=facts,
                    options=[
                        option("liga", f"Compensarlo en liga: acabar entre los {target} primeros", [
                            meter("board", 3),
                            _promise_effect("position", f"Acabar entre los {target} primeros", due_end, edition, target=target,
                                            kept=[meter("board", 6)], broken=[meter("board", -8 if not ultimatum else -12)]),
                        ], "prometer un resultado concreto en liga"),
                        option("paciencia", f"Pedir paciencia: caer en {rnd.lower()} entra en lo posible", [meter("board", -3)], "pedir paciencia a la junta"),
                        option("refuerzo", "Pedir un refuerzo para competir en todo", [
                            meter("board", -1),
                            _promise_effect("signing", "Fichar un refuerzo en el próximo mercado", due_next, edition,
                                            target=max(50_000, int((state.get("budgetRef") or 0) * 0.05) // 10_000 * 10_000),
                                            kept=[meter("board", 3), meter("fans", 3)], broken=[meter("board", -4)],
                                            extra={"knownMids": _known_mids(ctx)}),
                        ], "pedir un fichaje y comprometerse a hacerlo"),
                    ],
                    extra={"event": eid},
                ))

        elif etype == "position":
            pos = _int_field(fields, "position", 1, 40, 1)
            left = _int_field(fields, "left", 1, 30, 5)
            gap = _int_field(fields, "gap", -60, 60, 0)
            clean = {"position": pos, "left": left, "gap": gap}
            target = int(predicted or pos)
            if gap is not None and gap >= 0:
                target = min(target, pos)
            summary = f"{pos}º a {left} jornadas del final ({'+' if gap >= 0 else ''}{gap} puntos respecto al objetivo)"
            pos_promise = _promise_effect("position", f"Acabar entre los {target} primeros", due_end, edition, target=target,
                                          kept=[meter("board", 6), meter("fans", 4)], broken=[meter("board", -8), meter("fans", -3)])
            effects = []
            if gap >= 3:
                effects.insert(0, meter("fans", 3))
            elif gap <= -3:
                effects.insert(0, meter("board", -3))
            mood = "bien" if gap >= 0 else "mal"
            msgs.append(_message(
                ctx, key=f"ev:{eid}:captain", kind="event_captain", sender="captain",
                subject=f"Tramo final: {left} jornadas",
                body=(f"Míster, vamos {pos}º y quedan {left} jornadas. "
                      + (f"Estamos {gap} puntos por encima del objetivo y el grupo quiere cerrarlo ya. " if mood == "bien"
                         else f"Estamos a {abs(gap)} puntos del objetivo y hay nervios en el vestuario. ")
                      + f"¿Qué nos pide para estas {left} jornadas?"),
                facts=[summary + ".", f"Objetivo realista: acabar entre los {target} primeros."],
                options=[
                    option("esfuerzo", f"«Dejaos todo en las {left} jornadas: habrá prima»", [meter("dressing", 4), _bonus_effect(state, 0.02)], "exigir un último esfuerzo con prima"),
                    option("prometer", f"«Vamos a acabar entre los {target} primeros, y lo diré en público»", [meter("fans", 4), meter("board", 1), pos_promise], "comprometerse en público a acabar entre los primeros"),
                    option("rotar", f"«Rotaremos: estas {left} jornadas serán para los canteranos»", [meter("dressing", 2), meter("board", -3), meter("fans", -3),
                           _word_promise("youth_start", "Dar la titularidad a canteranos en las últimas jornadas", due_end, edition, sender="captain",
                                         kept=[meter("fans", 3)], broken=[meter("dressing", -3)])], "rotar y dar la titularidad a la cantera"),
                ],
                extra={"event": eid},
            ))

        elif etype == "derby":
            rival = _text_field(fields, "rival") or "el rival"
            result = _text_field(fields, "result", 20) or "Victoria"
            if result not in ("Victoria", "Empate", "Derrota"):
                result = "Victoria"
            score = _text_field(fields, "score", 10)
            clean = {"rival": rival, "result": result, "score": score}
            effects = {"Victoria": [meter("fans", 10), meter("dressing", 3)], "Empate": [meter("fans", 1)],
                       "Derrota": [meter("fans", -8), meter("board", -2)]}[result]
            summary = f"Derbi ante {rival}: {result.lower()}" + (f" {score}" if score else "")
            sender = "fans" if result != "Empate" else "press"
            derby_promise = _word_promise("derby_win", f"Ganar el próximo partido ante {rival}", due_end, edition, sender="fans", target=rival,
                                          kept=[meter("fans", 5), meter("dressing", 1)], broken=[meter("fans", -5)])
            home_promise = _word_promise("home_unbeaten", f"No perder en casa hasta el {_closure_label(edition, due_next)}", due_next, edition,
                                         sender="fans", kept=[meter("fans", 4)], broken=[meter("fans", -4)])
            msgs.append(_message(
                ctx, key=f"ev:{eid}:derby", kind="event_derby", sender=sender,
                subject={"Victoria": f"¡Derbi ganado a {rival}!", "Empate": f"Tablas en el partido ante {rival}", "Derrota": f"Derrota dolorosa ante {rival}"}[result],
                body={"Victoria": f"La ciudad es nuestra. La afición celebra la victoria ante {rival}" + (f" ({score})" if score else "") + " y pide más noches así. ¿Qué le dice a la grada?",
                      "Empate": f"Reparto de puntos ante {rival}" + (f" ({score})" if score else "") + f". ¿Le parece suficiente un empate ante {rival}?",
                      "Derrota": f"Perder ante {rival}" + (f" ({score})" if score else "") + " duele el doble. La grada está dolida. ¿Qué tiene que decirnos?"}[result],
                facts=[summary + "."],
                options=(
                    [option("celebrar", f"«Esta victoria ante {rival} es vuestra»", [meter("fans", 3)], "dedicar la victoria a la afición"),
                     option("humildad", f"«Ganar a {rival} vale tres puntos, nada más»", [meter("dressing", 2), meter("board", 1)], "humildad, pies en el suelo"),
                     option("vuelta", f"«Y la próxima vez ante {rival}, también ganaremos»", [meter("fans", 2), derby_promise], "prometer ganar también el próximo partido ante el rival")]
                    if result == "Victoria" else
                    [option("perdon", f"«Os pido perdón por lo de {rival}" + (f", ese {score} no se repetirá»" if score else "; no se repetirá»"), [meter("fans", 3), meter("dressing", -1), home_promise], "pedir perdón a la grada y prometer no perder en casa"),
                     option("defender", f"«Los jugadores lo dieron todo; la próxima vez ganaremos a {rival}»", [meter("dressing", 3), meter("fans", -1), derby_promise], "defender a los jugadores y prometer ganar el próximo partido ante el rival"),
                     option("castigo", f"«Algunos no estuvieron a la altura ante {rival}»", [meter("dressing", -4), meter("fans", 2)], "señalar a los culpables")]
                    if result == "Derrota" else
                    [option("bien", f"«Un punto ante {rival} es un buen resultado»", [meter("dressing", 1)], "conformarse con el empate"),
                     option("mas", f"«Merecimos ganar a {rival}»", [meter("fans", 2), meter("board", -1)], "exigir más, merecimos ganar"),
                     option("vuelta", f"«La próxima vez ante {rival} la ganamos»", [meter("fans", 1), derby_promise], "prometer ganar el próximo partido ante el rival")]
                ),
                extra={"event": eid},
            ))

        elif etype == "injury":
            pid = _text_field(fields, "player", 30)
            player = _squad_by_id(ctx).get(pid)
            if not player:
                name = _text_field(fields, "playerName") or pid
                player = next((p for p in ctx.get("squad") or [] if str(p.get("name")).casefold() == name.casefold()), None)
            if not player:
                raise ValueError("Elige un jugador de tu plantilla")
            months = _int_field(fields, "months", 1, 12, 2)
            clean = {"player": str(player["id"]), "playerName": player["name"], "months": months}
            key_player = player.get("role") in ROLES_STAR
            effects = [meter("dressing", -3)] if key_player else []
            summary = f"Lesión de {player['name']}: {months} {'mes' if months == 1 else 'meses'} de baja"
            emergency = _budget_effect(state, 0.04 if key_player else 0.02)
            sub = _stand_in(ctx, player)
            casa_fx = [meter("dressing", 2), meter("fans", 2)]
            casa_label = f"Dar su sitio a un joven de la casa mientras {player['name']} se recupera"
            casa_stance = "dar la oportunidad a un canterano"
            if sub:
                casa_fx.append(_promise_effect("minutes", f"Dar minutos a {sub['name']}", due_next, edition, player=sub,
                                               kept=[meter("dressing", 4)], broken=[meter("dressing", -5)]))
                casa_label = f"Dar el puesto de {player['name']} a {sub['name']}"
                casa_stance = f"dar el puesto a {sub['name']} y prometerle minutos"
            msgs.append(_message(
                ctx, key=f"ev:{eid}:injury", kind="event_injury", sender="president",
                subject=f"La baja de {player['name']}",
                body=(f"Me cuentan que {player['name']} estará {months} {'mes' if months == 1 else 'meses'} fuera. "
                      + ("Es una pieza clave y la junta está preocupada. " if key_player else "")
                      + f"¿Cómo piensa cubrir su hueco estos {months} {'mes' if months == 1 else 'meses'}?"),
                facts=[summary + ".", f"{player['name']}: {player.get('positions')}, media {player.get('overall')}, {player.get('role') or 'sin rol'}."],
                options=[
                    option("fichar", f"Pedir un fichaje de emergencia para cubrir a {player['name']}", [emergency, meter("board", -3)], "pedir dinero para un fichaje de emergencia"),
                    option("casa", casa_label, casa_fx, casa_stance),
                    option("aguantar", f"Aguantar {months} {'mes' if months == 1 else 'meses'} con la plantilla actual", [meter("board", 1), meter("fans", -2)], "aguantar sin fichar"),
                ],
                extra={"event": eid, "player": {"id": str(player["id"]), "name": player["name"]}},
            ))

        elif etype == "streak":
            kind = _text_field(fields, "kind", 30) or "Victorias seguidas"
            if kind not in EVENT_TYPES["streak"]["fields"][0]["options"]:
                kind = "Victorias seguidas"
            count = _int_field(fields, "count", 2, 30, 3)
            clean = {"kind": kind, "count": count}
            good = kind in ("Victorias seguidas", "Partidos sin perder")
            strong = kind in ("Victorias seguidas", "Derrotas seguidas")
            size = min(count * (2 if strong else 1), 12)
            effects = [meter("fans", size), meter("dressing", min(3 + count // 3, 6))] if good else [meter("board", -size), meter("fans", -min(size, 8))]
            summary = f"Racha: {count} {kind.lower()}"
            if good:
                msgs.append(_message(
                    ctx, key=f"ev:{eid}:streak", kind="event_streak", sender="press",
                    subject=f"Racha: {count} {kind.lower()}",
                    body=f"El equipo encadena {count} {kind.lower()} y la prensa ya habla de un equipo enchufado. ¿Hasta dónde puede llegar este equipo?",
                    facts=[summary + "."],
                    options=[
                        option("soñar", f"«Con {count} {kind.lower()}, la gente tiene derecho a soñar»", [meter("fans", 3), meter("board", -1)], "ilusionar: que la gente sueñe"),
                        option("pies", f"«{count} {kind.lower()} no nos dan nada todavía»", [meter("dressing", 2), meter("board", 2)], "prudencia, pies en el suelo"),
                        option("meta", f"«Con esta racha, vamos a por los {max(1, (predicted or 5) - 1)} primeros»", [
                            meter("fans", 2),
                            _promise_effect("position", f"Acabar entre los {max(1, (predicted or 5) - 1)} primeros", due_end, edition,
                                            target=max(1, (predicted or 5) - 1),
                                            kept=[meter("fans", 5), meter("board", 4)], broken=[meter("fans", -5), meter("board", -2)]),
                        ], "subir el listón: prometer acabar más arriba de lo previsto"),
                    ],
                    extra={"event": eid},
                ))
            else:
                serious = count >= 4 and strong
                target = max(1, predicted or 1)
                msgs.append(_message(
                    ctx, key=f"ev:{eid}:streak", kind="event_streak", sender="president",
                    subject=("Ultimátum: " if serious else "") + f"{count} {kind.lower()}",
                    body=(f"Llevamos {count} {kind.lower()}. " + ("Esto no puede seguir así: la junta se plantea su continuidad. " if serious else "")
                          + "¿Qué piensa hacer para cortar esta racha?"),
                    facts=[summary + "."],
                    options=[
                        option("reaccion", f"Prometer reacción: acabar entre los {target} primeros", [
                            meter("board", 3),
                            _promise_effect("position", f"Acabar entre los {target} primeros", due_end, edition, target=target,
                                            kept=[meter("board", 8)], broken=[meter("board", -12 if serious else -8)]),
                        ], "prometer una reacción con un objetivo concreto"),
                        option("cambios", f"Cambiar el estilo de juego para cortar los {count} {kind.lower()}", [meter("dressing", -2), meter("board", 2), meter("fans", 2),
                               _word_promise("style", "Cambiar el estilo de juego", due_next, edition, kept=[meter("board", 3)], broken=[meter("board", -4)])],
                               "cambiar el estilo de juego"),
                        option("confianza", f"Pedir confianza: este grupo saldrá de los {count} {kind.lower()} sin fichajes", [meter("dressing", 3), meter("board", -3),
                               _restriction_effect("no_signing", due_next, edition)], "pedir confianza en el grupo, sin fichar"),
                    ],
                    extra={"event": eid},
                ))

        elif etype == "title":
            kind = _text_field(fields, "kind", 30) or "Liga"
            if kind not in EVENT_TYPES["title"]["fields"][0]["options"]:
                kind = "Liga"
            detail = _text_field(fields, "detail", 80)
            if comp:  # la competición elegida manda sobre el tipo
                kind = {"league": "Liga", "cup": "Copa nacional", "super": "Supercopa", "continental": "Competición europea"}.get(comp.get("kind"), kind)
            clean = {"kind": kind, "detail": detail, "competition": comp["name"] if comp else None}
            big = kind in ("Liga", "Copa nacional", "Competición europea")
            effects = [meter("board", 10 if big else 6), meter("fans", 12 if big else 8), meter("dressing", 5 if big else 3)]
            summary = f"Conseguido: {comp['name'] if comp else kind}" + (f" ({detail})" if detail else "")
            # Retener a la figura: se revisa al cerrar el siguiente mercado de verano (invierno de la temporada que viene).
            star = max(_stars(ctx), key=lambda p: (int(p.get("overall") or 0), int(p.get("value") or 0)), default=None)
            keep_due = {"offset": g["seasonOffset"] + 1, "moment": "winter"}
            feat = {"Liga": "ganar la liga", "Copa nacional": "ganar la copa", "Supercopa": "ganar la supercopa",
                    "Competición europea": "ganar el título europeo", "Plaza de Champions": "lograr la plaza de Champions",
                    "Plaza europea": "lograr la plaza europea", "Ascenso": "lograr el ascenso"}.get(kind, "este éxito")
            if comp and kind in ("Liga", "Copa nacional", "Supercopa", "Competición europea"):
                feat = f"ganar {_with_article(comp['name'])}"
            if kind in ("Copa nacional", "Supercopa"):
                board_check = _mark_board(state, ctx, "Copa", "done", eid, summary)
            elif kind in ("Liga", "Plaza de Champions", "Plaza europea", "Ascenso"):
                board_check = _mark_board(state, ctx, "Éxito", "done", eid, summary)
            elif kind == "Competición europea":
                board_check = (_mark_board(state, ctx, "Competición cont", "done", eid, summary) or _mark_board(state, ctx, "Éxito cont", "done", eid, summary)
                               or _mark_board(state, ctx, "Europa", "done", eid, summary))
            facts = [summary + "."] + ([f"Objetivo de la junta «{board_check['objective']}»: cumplido."] if board_check else [])
            msgs.append(_message(
                ctx, key=f"ev:{eid}:title", kind="event_title", sender="president",
                subject=f"¡Enhorabuena! {comp['name'] if comp else kind}",
                body=f"Nada de lo que diga hace justicia a lo que supone {feat}" + (f" ({detail})" if detail else "") + ". La junta quiere premiarle. ¿Qué le pide al club después de esto?",
                facts=facts,
                options=[
                    option("dinero", f"Más presupuesto para dar otro salto después de {feat}", [_budget_effect(state, 0.08 if big else 0.05), _restriction_effect("wage_cap", due_next, edition, _wage_cap(ctx))], "pedir más presupuesto de fichajes, con tope de sueldo"),
                    option("plantilla", (f"Retener a {star['name']}, el pilar que acaba de {feat}" if star else f"Renovar a los pilares que acaban de {feat}"),
                           [meter("dressing", 5)] + ([_promise_effect("keep", f"Retener a {star['name']}", keep_due, edition,
                                                                       player=star, kept=[meter("fans", 4), meter("dressing", 2)], broken=[meter("fans", -8), meter("dressing", -3)])] if star else []),
                           "retener a la figura del equipo" if star else "renovar a los pilares del equipo"),
                    option("afición", f"«Nada para mí: {feat} es mérito de la afición»", [meter("fans", 4)], "dedicárselo a la afición"),
                ],
                extra={"event": eid},
            ))
            msgs.append(_message(
                ctx, key=f"ev:{eid}:captain", kind="event_captain", sender="captain",
                subject="El vestuario lo celebra",
                body=f"Míster, el grupo está como nunca después de {feat}. Esto también es suyo. ¿Nos da un par de días libres para celebrarlo?",
                facts=facts,
                options=[
                    option("si", "«Os habéis ganado dos días libres»", [meter("dressing", 4), meter("board", -1)], "dar días libres"),
                    option("no", "«Celebradlo hoy; mañana se entrena»", [meter("dressing", -2), meter("board", 2)], "exigir seguir entrenando"),
                    option("prima", "«Mejor una prima para todo el grupo»", [meter("dressing", 5), _bonus_effect(state, 0.02)], "prima para el vestuario"),
                ],
                extra={"event": eid},
            ))

        else:  # other
            text = _text_field(fields, "text", 300)
            if not text:
                raise ValueError("Cuenta qué ha pasado")
            eff_label = _text_field(fields, "effect", 30) or "A nadie en especial"
            eff = _OTHER_EFFECTS.get(eff_label)
            clean = {"text": text, "effect": eff_label}
            effects = [meter(*eff)] if eff else []
            summary = text if len(text) <= 120 else text[:117] + "…"
            msgs.append(_message(
                ctx, key=f"ev:{eid}:other", kind="event_other", sender="press",
                subject="La prensa se hace eco",
                body=f"Se comenta en el entorno del club: {text.rstrip('. ')}. ¿Qué tiene que decir al respecto?",
                facts=[f"Suceso apuntado por el jugador: {text}."],
                options=[
                    option("comentar", "Dar explicaciones en rueda de prensa sobre lo ocurrido", [meter("fans", 2), meter("board", -1)], "dar explicaciones en público"),
                    option("callar", "«De eso no voy a hablar»", [meter("board", 1), meter("fans", -1)], "no hacer declaraciones"),
                    option("dentro", "«Lo arreglaremos de puertas adentro, en el vestuario»", [meter("dressing", 2), meter("board", -1)], "resolverlo dentro del vestuario"),
                ],
                extra={"event": eid},
            ))

        # Voces: cada mensaje es la pregunta de un interlocutor concreto, con respuestas realistas
        # (banco de plantillas con rotación). Después del primero, el resto llega en secuencia:
        # cada interlocutor reacciona a lo que respondiste al anterior.
        extra_data = {
            "target": locals().get("target") or locals().get("cup_target") or predicted or "",
            "early_line": "Era una ronda asequible y la crítica es dura." if etype == "cup_out" and clean.get("round") in EARLY_ROUNDS else
                          ("La afición reconoce el camino recorrido." if etype == "cup_out" else ""),
            "goal_line": (f"El objetivo era «{board_check['objective']}». " if board_check else ""),
            "gap_line": "", "key_line": "", "serious_line": "", "detail_txt": "", "feat": "", "feat_cap": "",
            "sub": "", "star": "", "text": (lambda t: (t[:1].lower() + t[1:]).rstrip(". ") if t[:2] != t[:2].upper() else t.rstrip(". "))(clean.get("text") or ""),
        }
        if etype == "position":
            gap = clean.get("gap") or 0
            extra_data["gap_line"] = (f"Estamos {gap} puntos por encima del objetivo y queremos cerrarlo ya." if gap >= 0
                                      else f"Estamos a {abs(gap)} puntos del objetivo y hay nervios.")
        if etype == "injury":
            extra_data["key_line"] = "Es una pieza clave y la junta está preocupada. " if locals().get("key_player") else ""
            extra_data["sub"] = (locals().get("sub") or {}).get("name") or "un joven de la casa"
        if etype == "streak":
            extra_data["serious_line"] = "La junta se plantea su continuidad. " if clean.get("count", 0) >= 4 and clean.get("kind") in ("Derrotas seguidas",) else ""
            extra_data["target"] = max(1, (predicted or 5) - 1) if clean.get("kind") in ("Victorias seguidas", "Partidos sin perder") else max(1, predicted or 1)
        if etype == "title":
            extra_data["feat"] = locals().get("feat") or "este título"
            extra_data["feat_cap"] = extra_data["feat"][:1].upper() + extra_data["feat"][1:]
            extra_data["detail_txt"] = f" ({clean.get('detail')})" if clean.get("detail") else ""
            extra_data["star"] = (locals().get("star") or {}).get("name") or "nuestra figura"
        vdata = _voice_data(ctx, etype, clean, extra_data)
        for i, m in enumerate(msgs):
            alt = {"liga": "liga_pos"} if etype == "cup_out" and m["sender"] == "press" and len(msgs) == 1 else None
            _apply_voice(state, m, _voice_key(etype, clean, m), vdata, f"{eid}:{i}", alt)
        sequence = msgs[1:] + _followups(state, ctx, msgs[-1]["voice"], vdata, eid, single=len(msgs) == 1) if msgs else []
        msgs = msgs[:1]
        if msgs and sequence:
            msgs[0]["sequence"] = sequence

        # El suceso no mueve los medidores al apuntarlo: su impacto va dentro de las respuestas
        # del primer mensaje que genera, y solo se conoce (y se aplica) al elegir respuesta.
        base = [e for e in effects if e and e.get("t") == "meter"]
        direct = [e for e in effects if e and e.get("t") != "meter"]  # promesas: igual que antes
        if base and msgs:
            first = msgs[0]
            first["options"] = [{**o, "effects": _fold_meters(o["effects"], base)} for o in first["options"]]
            first["eventBase"] = [{"m": e["m"], "d": e["d"]} for e in base]
        source = {"event": eid, "season": g["season"], "seasonOffset": g["seasonOffset"], "window": g["window"]}
        applied = _apply_effects(edition, team, profile, state, direct, source=source)
        event = {
            "id": eid, "type": etype, "typeLabel": EVENT_TYPES[etype]["label"], "fields": clean, "summary": summary,
            "season": g["season"], "seasonOffset": g["seasonOffset"], "window": g["window"], "windowLabel": g["windowLabel"],
            "at": _now(), "applied": applied, "boardCheck": board_check, "messages": [m["id"] for m in msgs] + [m["id"] for m in sequence],
            "impactInAnswers": bool(base and msgs),
        }
        state["events"].insert(0, event)
        for m in msgs:
            m["receiving"] = True  # la bandeja enseña «Recibiendo mensaje…» hasta que la IA (o la plantilla) lo deja listo
            m["templateOptions"] = {o["id"]: o["label"] for o in m["options"]}
            _push(state, m)
        _history(state, f"Suceso: {summary}" + (f" ({', '.join(applied)})" if applied else ""), season=g["season"], window=g["window"], kind="event")
        for note in _auto_resolve_words(edition, team, profile, state):
            _history(state, note, season=g["season"], window=g["window"], kind="promise")
        for m in _trigger_meters(state, ctx, edition):
            _push(state, m)
        _store(edition, team, profile, state)
    _queue_ai(edition, team, profile)
    return {"state": state, "event": event}


def cancel_promise(edition: int, team: str, profile: str, promise_id: str) -> dict:
    """Cancela una promesa abierta sin premio ni castigo (queda en el historial como cancelada)."""
    edition, team = int(edition), team.strip()
    with _LOCK:
        state = load(edition, team, profile)
        if not state:
            raise ValueError("La bandeja todavía no existe en esta partida")
        prom = next((p for p in state["promises"] if p["id"] == promise_id), None)
        if not prom:
            raise ValueError("Esa promesa ya no existe")
        if prom["status"] != "open":
            raise ValueError("Esa promesa ya está resuelta")
        prom["status"] = "cancelled"
        prom["resolvedAt"] = _now()
        prom["note"] = "Cancelada por el jugador (sin premio ni castigo)"
        _history(state, f"Promesa cancelada: {prom['text']} (sin premio ni castigo)",
                 season=prom.get("createdSeason") or "", window=prom.get("createdWindow") or "", kind="promise")
        _store(edition, team, profile, state)
    return state


def remove_event(edition: int, team: str, profile: str, event_id: str) -> dict:
    """Borra un suceso apuntado por error: deshace sus medidores y quita sus mensajes sin responder."""
    edition, team = int(edition), team.strip()
    with _LOCK:
        state = load(edition, team, profile)
        if not state:
            raise ValueError("La bandeja todavía no existe en esta partida")
        event = next((e for e in state["events"] if e["id"] == event_id), None)
        if not event:
            raise ValueError("Ese suceso ya no existe")
        state["events"] = [e for e in state["events"] if e["id"] != event_id]
        # El impacto propio del suceso que ya se aplicó al responder su mensaje se deshace
        # (la parte que eligió el jugador con su respuesta se queda).
        for m in state["messages"]:
            if m.get("event") == event_id and m["status"] != "pending" and m.get("eventBase") and not m.get("eventBaseUndone"):
                for e in m["eventBase"]:
                    _apply_meter(state, e["m"], -int(e["d"]))
                m["eventBaseUndone"] = True
        state["messages"] = [m for m in state["messages"] if not (m.get("event") == event_id and m["status"] == "pending")]
        event_msgs = {m["id"] for m in state["messages"] if m.get("event") == event_id}
        state["promises"] = [p for p in state["promises"] if not (p["status"] == "open" and (
            (p.get("source") or {}).get("event") == event_id or (p.get("source") or {}).get("message") in event_msgs))]
        state["boardChecks"] = [c for c in state["boardChecks"] if c.get("event") != event_id]
        for text in event.get("applied") or []:
            for key, label in METERS.items():
                if text.startswith(label + " "):
                    try:
                        _apply_meter(state, key, -int(text.split(" ")[1]))
                    except (ValueError, IndexError):
                        pass
        _history(state, f"Suceso borrado: {event['summary']}", season=event["season"], window=event["window"], kind="event")
        _store(edition, team, profile, state)
    return state


# --------------------------------------------------------------------------------------
# Redacción con IA (Ollama): solo texto, nunca efectos
# --------------------------------------------------------------------------------------

_AI_RUNNING: set[tuple[int, str, str]] = set()
_AI_GUARD = threading.Lock()
AI_TIMEOUT_NOTE = "La IA no ha respondido: se mantiene el texto de plantilla."
AI_EVENT_DEADLINE_SEC = 40  # un suceso no espera más: pasado este tiempo llega con el texto de plantilla
_SIGNED_NUMBER = re.compile(r"(?<![\d\w])[+\-−]\s?\d")  # «Junta +5», pero no un marcador «0-2»


def _event_ai_prompt(msg: dict, team: str, memory: str) -> str:
    """Suceso: la IA escribe el mensaje con su pregunta y una frase por respuesta, siguiendo la postura que fija el motor."""
    from .genai import STYLE_RULES

    who = (msg.get("speaker") or msg["senderLabel"]).lower()
    facts = "\n".join(f"- {f}" for f in msg.get("facts") or [])
    opts = msg.get("options") or []
    stances = "\n".join(f'"{i}": {o.get("stance") or o["label"]} (por ejemplo: {o["label"]})' for i, o in enumerate(opts, 1))
    keys = ", ".join(f'"{i}": "..."' for i in range(1, len(opts) + 1))
    return f"""Eres {who} del {team} en el modo carrera de FIFA. {STYLE_RULES}
Hechos (no inventes otros):
{facts}
{('Memoria de la partida (puedes aludir a ella si encaja):' + chr(10) + memory) if memory else ''}
{event_voices.AI_EXAMPLES}
1) "texto": tu mensaje al entrenador, escrito por ti ({who}) en primera persona y tratándole de usted, de 30 a 60 palabras. Si en los hechos aparece lo que el entrenador respondió antes, reacciona a ello citándolo. Usa los datos concretos de los hechos (rival, ronda, resultado, jugador, meses, puesto, jornadas…). No escribas lo que respondería el entrenador. Termina con UNA pregunta directa al entrenador.
2) "respuestas": lo que el entrenador te contestaría a esa pregunta, una frase por postura (4 a 18 palabras, en primera persona del entrenador, como hablaría en una rueda de prensa o en el despacho de verdad, con matices y los datos concretos; sin muletillas repetidas). Cada frase debe defender SOLO su postura; si la postura incluye un compromiso con nombres o números, consérvalos. Nada de efectos, medidores ni puntos.
Posturas:
{stances}
Devuelve solo este JSON: {{"asunto": "máx. 9 palabras", "texto": "...", "respuestas": {{{keys}}}}}"""


_STOP = {"para", "pero", "como", "este", "esta", "esto", "estos", "estas", "solo", "sobre", "ante", "tras", "desde", "hasta",
         "todo", "toda", "todos", "nada", "más", "mucho", "muy", "que", "con", "los", "las", "del", "una", "uno", "unos",
         "porque", "cuando", "donde", "nuestro", "nuestra", "nosotros", "vamos", "hemos", "tenemos", "estamos", "será"}


def _stems(text: str) -> set[str]:
    words = re.findall(r"[a-záéíóúñü]{4,}", (text or "").lower())
    return {w[:5] for w in words if w not in _STOP}


def _match_answers(raw: Any, options: list[dict]) -> list[str] | None:
    """Comprueba las frases de la IA y las empareja con la postura que les toca (el efecto lo puso el motor).

    Cada frase se compara con las palabras propias de cada respuesta (su postura y su frase de plantilla).
    Si la IA las desordena se recolocan; si alguna no encaja con ninguna postura, se descarta todo.
    """
    from itertools import permutations

    from . import genai

    count = len(options)
    if isinstance(raw, dict):
        raw = [raw.get(str(i)) or raw.get(i) for i in range(1, count + 1)]
    if not isinstance(raw, list) or len(raw) != count:
        return None
    texts = []
    for item in raw:
        if isinstance(item, dict):
            item = item.get("texto") or item.get("respuesta") or item.get("text") or ""
        text = genai.clean_text(str(item or "")).strip().strip('"«»').strip()
        words = len(text.split())
        if words < 3 or words > 22 or _SIGNED_NUMBER.search(text) or "medidor" in text.lower():
            return None
        if "?" in text:  # el entrenador contesta: una respuesta con pregunta suele ser la IA confundida
            return None
        texts.append(text[:140])
    if len({t.casefold() for t in texts}) != count:
        return None
    profiles = [_stems(f"{o.get('stance') or ''} {o['label']}") for o in options]
    shared = set.intersection(*profiles) if profiles else set()
    profiles = [p - shared for p in profiles]
    score = [[len(_stems(t) & p) for p in profiles] for t in texts]
    ranked = sorted(
        ((sum(score[a][o] for a, o in enumerate(perm)), perm) for perm in permutations(range(count))),
        key=lambda x: -x[0],
    )
    best_total, best = ranked[0]
    if any(score[a][o] < 1 for a, o in enumerate(best)):
        return None
    if len(ranked) > 1 and ranked[1][0] == best_total:
        return None  # empate: no está claro qué frase va con qué postura
    out = [""] * count
    for a, o in enumerate(best):
        out[o] = texts[a]
    return out


def _body_leaks_answers(body: str, options: list[dict], answers: list[str]) -> bool:
    """El mensaje no debe contener la respuesta del entrenador (la IA a veces la copia)."""
    low = (body or "").casefold()
    for text in [o["label"] for o in options] + list(answers):
        core = text.strip("«»\". ").casefold()
        if len(core) > 12 and core[:40] in low:
            return True
    return False


def _keeps_facts(body: str, msg: dict) -> bool:
    """El mensaje de la IA debe conservar los datos que cita la plantilla (rival, jugador, copa, cifras)
    y, si reacciona a algo que dijo el entrenador, citarlo. Si no, se queda la pregunta del banco."""
    template = msg.get("templateBody") or msg.get("body") or ""
    data = msg.get("voiceData") or {}
    anchors = [str(data.get(k) or "") for k in ("rival", "player", "cup", "count", "months", "left", "pos")]
    anchors = [a for a in anchors if len(a) >= 1 and a in template]
    low = (body or "").casefold()
    if anchors and not any(a.casefold() in low for a in anchors):
        return False
    if "«" in template and "«" not in body:
        return False
    return True


_NAME_RE = re.compile(r"(?<![.!?¿¡«\n]\s)(?<!^)\b([A-ZÁÉÍÓÚÑ][\wáéíóúñü'-]{3,})")
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
_NAME_OK = {"Entrenador", "Míster", "Mister", "Usted", "Señor", "Presidente", "Junta"}


def _keeps_core(body: str, msg: dict, team: str = "") -> bool:
    """Mensajes que no son de sucesos (contrato, oferta, balance, retos…): la IA puede cambiar el estilo,
    no el asunto. Debe conservar el jugador y alguna cifra de la plantilla, y no meter nombres (clubes,
    jugadores, copas) que no estén en la plantilla ni en los datos del mensaje."""
    template = msg.get("templateBody") or ""
    if not template:
        return True
    known = " ".join([template, msg.get("subject") or "", " ".join(map(str, msg.get("facts") or [])), team,
                      str((msg.get("player") or {}).get("name") or "")]).casefold()
    low = (body or "").casefold()
    name = str((msg.get("player") or {}).get("name") or "")
    if name and name in template and name.split()[-1].casefold() not in low:
        return False
    nums = set(_NUM_RE.findall(template)) - {"0", "1", "2"}
    if nums and not any(n in body for n in nums):
        return False
    for word in _NAME_RE.findall(body or ""):
        if word not in _NAME_OK and word.casefold() not in known:
            return False
    return True


def _chat_with_deadline(prompt: str, max_tokens: int, deadline: float | None) -> str:
    from . import genai

    if not deadline:
        return genai._ollama_chat(prompt, max_tokens=max_tokens, temperature=0.7)
    box: dict[str, Any] = {}

    def run() -> None:
        try:
            box["raw"] = genai._ollama_chat(prompt, max_tokens=max_tokens, temperature=0.7)
        except Exception as error:  # se informa abajo
            box["error"] = error

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(deadline)
    if worker.is_alive():
        raise TimeoutError(f"La IA tardó más de {int(deadline)} s: se usa el texto de plantilla.")
    if "error" in box:
        raise box["error"]
    return box.get("raw") or ""


def _ai_prompt(msg: dict, team: str, memory: str) -> str:
    from .genai import STYLE_RULES

    facts = "\n".join(f"- {f}" for f in msg.get("facts") or [])
    opts = "\n".join(f"- {o['label']}" for o in msg.get("options") or [])
    return f"""Eres {msg['senderLabel'].lower()} en el modo carrera de FIFA y escribes un mensaje breve al entrenador del {team}. {STYLE_RULES}
Escribe en primera persona, como {msg['senderLabel'].lower()}, y dirígete al entrenador de usted. Tono natural, de 40 a 70 palabras. No enumeres las respuestas ni hables de efectos o medidores.
Hechos (no inventes otros):
{facts}
{('Memoria de la partida (puedes aludir a ella si encaja):' + chr(10) + memory) if memory else ''}
El entrenador podrá responder con una de estas opciones (no las cites):
{opts}
Devuelve un único objeto JSON con las claves "asunto" (máx. 9 palabras) y "texto"."""


def write_with_ai(edition: int, team: str, profile: str, message_id: str) -> dict:
    """Redacta un mensaje con Ollama. Si falla, queda el texto de plantilla."""
    from . import genai

    state = load(edition, team, profile)
    msg = next((m for m in (state or {}).get("messages") or [] if m["id"] == message_id), None)
    if not msg:
        raise ValueError("Ese mensaje ya no existe")
    memory = memory_text(state)
    tone_line = _profile_ai_line(state)
    if tone_line:
        memory = f"Tono: {tone_line}\n{memory}"
    is_event = bool(msg.get("event") or msg.get("voice") or msg.get("followSpec") or msg.get("mids")) and any(o.get("stance") for o in msg.get("options") or [])
    if is_event:
        # Prompt corto para que el modelo local llegue a tiempo: solo el tono del entrenador.
        memory = f"Tono: {tone_line}" if tone_line else ""
    try:
        if is_event:
            deadline = None
            if msg.get("receiving"):
                # El límite cuenta desde que se guardó el suceso (un 2.º mensaje no espera el doble).
                try:
                    waited = (datetime.now(timezone.utc) - datetime.fromisoformat(msg["createdAt"])).total_seconds()
                except (KeyError, TypeError, ValueError):
                    waited = 0.0
                deadline = AI_EVENT_DEADLINE_SEC - max(0.0, waited)
                if deadline < 8:
                    raise TimeoutError(f"Han pasado más de {AI_EVENT_DEADLINE_SEC} s desde el suceso: se usa el texto de plantilla.")
            raw = _chat_with_deadline(_event_ai_prompt(msg, team, memory), 480, deadline)
        else:
            raw = genai._ollama_chat(_ai_prompt(msg, team, memory), max_tokens=260, temperature=0.7)
        parsed = genai._extract_json(raw)
        body = genai.clean_text(parsed.get("texto") or parsed.get("text"))
        subject = genai.clean_text(parsed.get("asunto") or parsed.get("titulo"))
        if len(body) < 20:
            raise ValueError("Texto demasiado corto")
        answers = None
        if is_event:
            if "?" not in body:
                # Si la IA olvida la pregunta, se añade la de la plantilla (las respuestas la contestan).
                asked = re.findall(r"¿[^?]+\?", msg.get("templateBody") or "")
                if not asked:
                    raise ValueError("El mensaje no acaba en una pregunta")
                body = body.rstrip() + " " + asked[-1]
            answers = _match_answers(parsed.get("respuestas") or parsed.get("answers"), msg["options"])
            if not answers:
                raise ValueError("Las respuestas de la IA no encajan con las posturas del motor")
            if _body_leaks_answers(body, msg["options"], answers):
                raise ValueError("La IA escribió la respuesta del entrenador dentro del mensaje")
            if not _keeps_facts(body, msg):
                body = msg.get("templateBody") or msg["body"]  # las respuestas de la IA sí valen
        elif not _keeps_core(body, msg, team):
            raise ValueError("La IA cambió el asunto o los datos del mensaje: se queda el texto de plantilla.")
        result = {"body": body[:900], "subject": subject[:90] if subject else None, "answers": answers, "ok": True}
    except Exception as error:
        result = {"ok": False, "error": str(error)[:200]}
    with _LOCK:
        state = load(edition, team, profile) or state
        msg = next((m for m in state["messages"] if m["id"] == message_id), None)
        if msg is not None:
            if result["ok"]:
                msg["body"] = result["body"]
                if result.get("subject") and not result.get("answers"):  # en sucesos se queda el asunto con los datos
                    msg["aiSubject"] = result["subject"]
                if result.get("answers") and msg.get("status") == "pending":
                    msg.setdefault("templateOptions", {o["id"]: o["label"] for o in msg["options"]})
                    for opt, text in zip(msg["options"], result["answers"]):
                        opt["label"] = text  # solo la frase: el efecto lo puso el motor y no cambia
                msg["text"] = {"source": "ai", "ai": "done", "at": _now()}
            else:
                msg["text"] = {"source": msg["text"].get("source", "template"), "ai": "failed", "error": result["error"], "at": _now()}
            msg.pop("receiving", None)
            _store(edition, team, profile, state)
    return result


def restore_template(edition: int, team: str, profile: str, message_id: str) -> dict:
    with _LOCK:
        state = load(edition, team, profile)
        msg = next((m for m in (state or {}).get("messages") or [] if m["id"] == message_id), None)
        if not msg:
            raise ValueError("Ese mensaje ya no existe")
        msg["body"] = msg.get("templateBody") or msg["body"]
        msg.pop("aiSubject", None)
        msg.pop("receiving", None)
        if msg.get("status") == "pending":
            for opt in msg["options"]:
                opt["label"] = (msg.get("templateOptions") or {}).get(opt["id"], opt["label"])
        msg["text"] = {"source": "template", "ai": "off"}
        _store(edition, team, profile, state)
    return state


def _queue_ai(edition: int, team: str, profile: str) -> None:
    key = (int(edition), team, profile)
    with _AI_GUARD:
        if key in _AI_RUNNING:
            return
        _AI_RUNNING.add(key)
    threading.Thread(target=_ai_worker, args=key, daemon=True).start()


def _ai_worker(edition: int, team: str, profile: str) -> None:
    from . import genai

    try:
        status = genai.check_status()
        ready = bool(status.get("available") and status.get("modelReady"))
        for _ in range(20):
            state = load(edition, team, profile)
            queued = [m for m in (state or {}).get("messages") or [] if (m.get("text") or {}).get("ai") in ("queued", "running")]
            if not queued:
                break
            if not ready:
                with _LOCK:
                    state = load(edition, team, profile)
                    for m in state["messages"]:
                        if (m.get("text") or {}).get("ai") in ("queued", "running"):
                            m["text"] = {"source": "template", "ai": "off", "note": "IA local no disponible: texto de plantilla."}
                            m.pop("receiving", None)
                    _store(edition, team, profile, state)
                break
            # Primero los pendientes de respuesta, del más reciente al más antiguo.
            # Los sucesos que se están «recibiendo» van antes que nada.
            queued.sort(key=lambda m: (not m.get("receiving"), m.get("status") != "pending", m.get("createdAt") or ""), reverse=False)
            target = queued[0]
            with _LOCK:
                state = load(edition, team, profile)
                for m in state["messages"]:
                    if m["id"] == target["id"]:
                        m["text"] = {**(m.get("text") or {}), "ai": "running"}
                _store(edition, team, profile, state)
            write_with_ai(edition, team, profile, target["id"])
    except Exception:
        pass
    finally:
        with _AI_GUARD:
            _AI_RUNNING.discard((int(edition), team, profile))
        # Un mensaje pudo llegar justo mientras este hilo terminaba: si queda alguno en cola, otra vuelta.
        try:
            left = load(edition, team, profile)
            if any((m.get("text") or {}).get("ai") == "queued" for m in (left or {}).get("messages") or []):
                _queue_ai(edition, team, profile)
        except Exception:
            pass


def queue_rewrite(edition: int, team: str, profile: str, message_id: str) -> dict:
    with _LOCK:
        state = load(edition, team, profile)
        msg = next((m for m in (state or {}).get("messages") or [] if m["id"] == message_id), None)
        if not msg:
            raise ValueError("Ese mensaje ya no existe")
        msg["text"] = {**(msg.get("text") or {}), "ai": "queued"}
        _store(edition, team, profile, state)
    _queue_ai(int(edition), team.strip(), profile)
    return state


# --------------------------------------------------------------------------------------
# Vista
# --------------------------------------------------------------------------------------

def view(edition: int, team: str, profile: str, state: dict | None = None) -> dict:
    edition, team = int(edition), team.strip()
    profile = (profile or "default").strip() or "default"
    state = state or load(edition, team, profile) or _empty()
    edited = overlay.load(edition, team, profile)
    offset = int((edited or {}).get("seasonOffset") or 0)
    window = overlay.current_window(edited)
    ai_busy = (edition, team, profile) in _AI_RUNNING or any(
        (m.get("text") or {}).get("ai") in ("queued", "running") for m in state["messages"]
    )
    squad = []
    try:
        token = overlay.set_active((edition, team, profile))
        try:
            squad = [{"id": str(p.get("id")), "name": p.get("name"), "positions": p.get("positions"), "overall": p.get("overall")}
                     for p in data.players_for_club(edition, team)]
        finally:
            overlay.reset_active(token)
    except Exception:
        squad = []
    try:
        rivals = [club for club, _ in (data.league_rank(edition, team) or {}).get("table", []) if club.casefold() != team.casefold()]
    except Exception:
        rivals = []
    chosen = list((state.get("rivals") or {}).get("clubs") or [])
    rivals = chosen + [c for c in rivals if c not in chosen]  # los elegidos, primero (derbis)
    for item in state["promises"] + state["objectives"]:
        if item.get("due"):
            item["dueLabel"] = _closure_label(edition, item["due"])
    return {
        "edition": edition, "team": team, "profileId": profile,
        "season": _season_label(edition, offset), "seasonOffset": offset, "window": window, "windowLabel": WINDOW_LABEL[window],
        "nextClosure": {**next_closure(offset, window), "label": _closure_label(edition, next_closure(offset, window))},
        "meters": [{"key": k, "label": v, "value": int(state["meters"].get(k, 50))} for k, v in METERS.items()],
        "messages": state["messages"],
        "pending": _pending_count(state),
        "events": state["events"][:60],
        "promises": state["promises"][:80],
        "rules": state["rules"][:40],
        "objectives": state["objectives"][:40],
        "boardChecks": state["boardChecks"][:20],
        "chapters": state["chapters"][:20],
        "history": state["history"][:60],
        "grants": (state.get("grants") or [])[:20],
        "activeRules": [{**r, "untilLabel": _closure_label(edition, r["until"])} for r in state["rules"] if r.get("status") == "active"],
        "moods": list((state.get("moods") or {}).values()),
        "profile": coach_profile(state),
        "scheduled": [{"due": i["due"], "dueLabel": _closure_label(edition, i["due"]), "sender": SENDERS.get(i["msg"]["sender"])}
                      for i in state.get("scheduled") or [] if not i.get("delivered")],
        "budget": {"ref": state.get("budgetRef"), "delta": int((state.get("budgetSeason") or {}).get(str(offset)) or 0),
                   "active": sum(int(g.get("amount") or 0) for g in state.get("grants") or [] if g.get("status") == "active"),
                   "cap": int((state.get("budgetRef") or 0) * BUDGET_TOTAL_PCT)},
        "eventTypes": event_types_for(_comp_catalog(edition, team, offset)),
        "competitions": _comp_catalog(edition, team, offset),
        "squad": squad,
        "rivals": rivals,
        "chosenRivals": state.get("rivals") or None,
        "aiBusy": ai_busy,
        "createdAt": state.get("createdAt"),
    }
