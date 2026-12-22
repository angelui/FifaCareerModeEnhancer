"""Chat de la carrera: preguntas libres sobre lo que va pasando en la partida.

Responde con la IA local (Ollama) usando los datos reales de la partida: plantilla, objetivos
de la junta y apuntados, partidos, fichajes, reglas activas y su estado. Si la IA no está
disponible, contesta con un aviso claro y los datos de la partida que encajan con la pregunta.
La conversación se guarda en la partida (chat.json).
"""

from __future__ import annotations

import json
import threading
import unicodedata
from datetime import datetime, timezone
from typing import Any

from . import competitions, data, game_context, genai, season_goals
from .saves import save_dir

MAX_STORED = 40
HISTORY_TURNS = 6
_LOCK = threading.Lock()

STATE_LABEL = {
    "ok": "Cumples", "warn": "En el límite", "bad": "Te pasas", "manual": "A tu criterio",
    "na": "No aplica", "off": "No lo juegas",
}
PROGRESS_LABEL = {"done": "Cumplido", "pending": "En curso", "manual": "A tu criterio"}
KIND_LABEL = {
    "signing": "fichaje", "free_in": "fichaje libre", "loan_in": "cesión (llega)",
    "sale": "venta", "exit": "salida", "release": "rescisión", "loan_out": "cesión (sale)",
}


# --------------------------------------------------------------------------------------
# Conversación guardada
# --------------------------------------------------------------------------------------

def _path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / "chat.json"


def load_messages(edition: int, team: str, profile: str) -> list[dict]:
    path = _path(edition, team, profile)
    if not path.is_file():
        return []
    try:
        messages = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return [m for m in messages if isinstance(m, dict) and m.get("text")][-MAX_STORED:]


def _store(edition: int, team: str, profile: str, messages: list[dict]) -> None:
    path = _path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(messages[-MAX_STORED:], ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def clear(edition: int, team: str, profile: str) -> None:
    with _LOCK:
        _store(edition, team, profile, [])


# --------------------------------------------------------------------------------------
# Datos de la partida
# --------------------------------------------------------------------------------------

def _moves_text(ctx: dict, key: str) -> list[str]:
    """Todos los movimientos de la temporada, por ventana (mismos que la sección Contexto)."""
    from .stories import money

    out = []
    for w in ctx["squadChanges"]["windows"]:
        for m in w[key]:
            out.append(f"{m['name']} ({m['kindLabel'].lower()}{', ' + money(m['fee']) if m.get('fee') else ''}, {w['label'].lower()})")
    return out


def model_data(snap: dict) -> dict:
    """Lo que se le manda a la IA: el contexto de la partida (igual que la sección «Contexto de
    la partida» y que reciben las narrativas) más lo que solo tiene el chat (qué es cada regla,
    objetivos y partidos apuntados). Sin duplicados, para que quepa entero en el contexto del modelo."""
    partida = snap.get("partida") or {}
    return {
        "partida": partida or {
            "club": snap["club"], "temporada": snap["temporadaDeLaPartida"], "plantillaActual": snap.get("plantillaActual"),
            "movimientos": snap["movimientosTemporada"],
        },
        "presupuestoFichajes": snap.get("presupuestoFichajes"),
        "queEsCadaRegla": {r["regla"]: r.get("queEs") for r in snap.get("reglasActivas") or [] if r.get("queEs")},
        "detalleReglas": {r["regla"]: r.get("extra") for r in snap.get("reglasActivas") or [] if r.get("extra")},
        "retosQueNoJuegas": snap.get("retosQueNoJuegas") or None,
        "objetivosApuntados": snap.get("objetivosApuntados") or None,
        "partidosApuntados": [p for p in snap.get("partidos") or [] if p.get("jugado") or p.get("notas")] or None,
    }


def snapshot(edition: int, team: str, profile: str) -> dict:
    """Todo lo que la IA puede necesitar para responder, en formato compacto."""
    from .stories import money

    real = data.club_realism(edition, team)
    try:
        ctx = game_context.build(edition, team, profile, real=real)
    except Exception:
        ctx = None
    rules_block = real.get("rules") or {}
    state = season_goals.load_live_state(edition, team, profile, real.get("boardObjectives") or [])
    moves = real.get("seasonMovements") or {"arrivals": [], "departures": [], "spent": 0, "earned": 0}
    market = rules_block.get("market") or {}
    profile_data = (data.club_narrative(edition, team).get("profile") or {})

    rules = []
    off = []
    for r in rules_block.get("rules") or []:
        if not r.get("applies"):
            continue
        if not r.get("active"):
            off.append(r["title"])
            continue
        status = r.get("status") or {}
        rules.append({
            "regla": r["title"],
            "queEs": r.get("summary"),
            "nivel": r.get("levelLabel"),
            "limite": (r.get("levels") or {}).get(r.get("level"), {}).get("text"),
            "estado": STATE_LABEL.get(status.get("state"), status.get("state")),
            "detalle": status.get("text"),
            "extra": (status.get("details") or [])[:4],
        })

    board = []
    for o in real.get("boardObjectives") or []:
        progress = o.get("progress") or {}
        board.append({
            "objetivo": o.get("text"),
            "categoria": o.get("category"),
            "importancia": o.get("importance"),
            "estado": PROGRESS_LABEL.get(progress.get("state"), "Sin seguimiento automático"),
            "detalle": progress.get("text") or None,
        })

    story = rules_block.get("story")
    return {
        "club": team,
        "fifa": edition,
        "temporadaDelJuego": real.get("season"),
        "temporadaDeLaPartida": state.season,
        "liga": _official_league(real) or (real.get("league") or {}).get("name") or (real.get("league") or {}).get("short"),
        "competiciones": _competition_names(edition, team, real),
        "prestigio": f"{real['prestige']['value']}/10 ({real['prestige']['label']})",
        "presupuestoFichajes": money(real["budget"]["maxTransfer"]),
        "presupuestoQueTeQueda": money(market["budgetLeft"]) if market.get("budgetLeft") is not None else None,
        "dificultad": rules_block.get("modeLabel"),
        "historia": {"titulo": story.get("title"), "idea": story.get("tagline")} if story else None,
        "plantilla": {
            "jugadores": profile_data.get("count"),
            "mediaOnceIdeal": profile_data.get("best11Overall"),
            "edadMedia": profile_data.get("avgAge"),
            "sub23": profile_data.get("youngUnder23Count"),
        },
        "rolesClave": [
            {"nombre": r["name"], "pos": r["positions"], "media": r["overall"], "edad": r["age"], "rol": r["role"]}
            for r in (real.get("roles") or [])[:12]
        ],
        "objetivosJunta": board,
        "objetivosApuntados": [
            {"objetivo": o.get("text"), "cumplido": bool(o.get("done")), "temporada": o.get("season")}
            for o in state.objectives[:15]
        ],
        "partidos": [
            {
                "rival": m.get("opponent"), "jugado": bool(m.get("played")), "resultado": m.get("result") or None,
                "derbi": bool(m.get("isRivalry")), "notas": m.get("notes") or None,
            }
            for m in state.matches[-10:]
        ],
        "movimientosTemporada": {
            "llegadas": _moves_text(ctx, "arrivals") if ctx else [f"{m.get('name')} ({KIND_LABEL.get(m.get('kind'), m.get('kind'))}{', ' + money(m['fee']) if m.get('fee') else ''})" for m in moves.get("arrivals") or []],
            "salidas": _moves_text(ctx, "departures") if ctx else [f"{m.get('name')} ({KIND_LABEL.get(m.get('kind'), m.get('kind'))}{', ' + money(m['fee']) if m.get('fee') else ''})" for m in moves.get("departures") or []],
            "salidasPrevistas": [f"{p['name']}: {'; '.join(p['reasons'])}" for p in (ctx or {}).get("squadChanges", {}).get("upcoming") or []],
            "gastado": money(moves.get("spent")),
            "ingresado": money(moves.get("earned")),
            "mercadoAbierto": "ninguno, solo agentes libres" if moves.get("outsideWindow") else "invierno" if moves.get("window") == "winter" else "verano",
            "momento": moves.get("momentLabel"),
        },
        # Contexto de la partida (el mismo que ve la sección «Contexto de la partida»): clasificación
        # en cada cierre, cambios en la plantilla, goleadores, progresión, masa salarial y retos en peligro.
        "partida": game_context.compact(ctx) if ctx else None,
        "resumenPartida": game_context.facts(ctx) if ctx else [],
        "plantillaActual": (game_context.compact(ctx).get("plantillaActual") if ctx else []) or [],
        "diarioFichajes": [
            f"{t.get('playerName')}: {t.get('details') or t.get('type')}{' · ' + t['fee'] if t.get('fee') else ''}"
            for t in state.transactions[:40]
        ],
        "reglasActivas": rules,
        "retosQueNoJuegas": off,
    }


# --------------------------------------------------------------------------------------
# Respuesta sin IA
# --------------------------------------------------------------------------------------

def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _offline_facts(question: str, snap: dict) -> list[str]:
    q = _norm(question)
    facts: list[str] = []
    has = lambda *words: any(w in q for w in words)  # noqa: E731

    # Un jugador de la plantilla nombrado en la pregunta.
    for line in snap.get("plantillaActual") or []:
        name = line.split(" (")[0]
        parts = [w for w in _norm(name).replace(".", " ").split() if len(w) > 3]
        if parts and any(w in q.split() or w in q for w in parts):
            facts.append(line + ".")
    for line in snap["movimientosTemporada"].get("salidasPrevistas") or []:
        name = line.split(":")[0]
        parts = [w for w in _norm(name).replace(".", " ").split() if len(w) > 3]
        if parts and any(w in q for w in parts):
            facts.append("Salida prevista: " + line + ".")
    if has("salid", "se fue", "se han ido", "vendid", "vend", "marchad", "baja", "rescind"):
        mv = snap["movimientosTemporada"]
        facts.append(f"Salidas de la temporada ({len(mv['salidas'])}): " + ("; ".join(mv["salidas"]) if mv["salidas"] else "ninguna") + ".")
        if mv.get("salidasPrevistas"):
            facts.append("Salidas previstas: " + "; ".join(mv["salidasPrevistas"]) + ".")
    if has("llegad", "fichaj", "ha llegado", "han llegado", "altas"):
        mv = snap["movimientosTemporada"]
        facts.append(f"Llegadas de la temporada ({len(mv['llegadas'])}): " + ("; ".join(mv["llegadas"]) if mv["llegadas"] else "ninguna") + ".")
    # Una regla concreta nombrada en la pregunta.
    for r in snap["reglasActivas"]:
        words = [w for w in _norm(r["regla"]).split() if len(w) > 4]
        if any(w in q for w in words):
            facts.append(f"{r['regla']} ({r['nivel']}): {r['limite']}. Estado: {r['estado']}" + (f", {r['detalle']}" if r.get("detalle") else "") + ".")
    if has("objetivo", "junta", "presidente", "despid", "confianza"):
        board = sorted(snap["objetivosJunta"], key=lambda o: {"En curso": 0, "Sin seguimiento automático": 1}.get(o["estado"], 2))
        if not has("cumplido", "cumplo bien", "voy bien"):
            board = [o for o in board if o["estado"] != "Cumplido"] or board
        for o in board[:5]:
            facts.append(f"Objetivo de la junta ({o['importancia']}): {o['objetivo']}. {o['estado']}" + (f": {o['detalle']}" if o.get("detalle") else "") + ".")
        for o in snap["objetivosApuntados"][:3]:
            facts.append(f"Objetivo apuntado: {o['objetivo']} ({'cumplido' if o['cumplido'] else 'sin cumplir'}).")
    if has("regla", "reto", "limite", "rompo", "romp", "incumpl", "castigo", "sancion", "dificultad"):
        bad = [r for r in snap["reglasActivas"] if r["estado"] in ("Te pasas", "En el límite")]
        for r in (bad or snap["reglasActivas"])[:5]:
            line = f"{r['regla']}: {r['estado']}" + (f" ({r['detalle']})" if r.get("detalle") else "") + "."
            if line not in facts:
                facts.append(line)
    if has("fich", "mercado", "presupuesto", "dinero", "gast", "vend", "traspaso", "cesion", "cedid"):
        mv = snap["movimientosTemporada"]
        facts.append(f"Esta temporada has gastado {mv['gastado']} e ingresado {mv['ingresado']}." + (f" Te quedan {snap['presupuestoQueTeQueda']} según tus reglas." if snap.get("presupuestoQueTeQueda") else ""))
        if mv["llegadas"] and not any(f.startswith("Llegadas de la temporada") for f in facts):
            facts.append("Llegadas: " + "; ".join(mv["llegadas"]) + ".")
        if mv["salidas"] and has("vend", "salid", "traspaso", "ingres") and not any(f.startswith("Salidas de la temporada") for f in facts):
            facts.append("Salidas: " + "; ".join(mv["salidas"]) + ".")
    if has("partido", "resultado", "derbi", "perd", "gan", "empat", "racha"):
        played = [m for m in snap["partidos"] if m["jugado"]]
        if played:
            facts.append("Últimos partidos: " + "; ".join(f"{m['rival']} {m['resultado'] or ''}".strip() for m in played[-5:]) + ".")
        else:
            facts.append("No tienes partidos jugados apuntados en esta partida.")
    if has("clasific", "tabla", "posicion", "puesto", "goleador", "gol", "progres", "mejora", "salari", "masa", "sueldo", "peligro", "contexto"):
        for line in snap.get("resumenPartida") or []:
            if line not in facts:
                facts.append(line)
    if not facts:
        bad = [r["regla"] for r in snap["reglasActivas"] if r["estado"] == "Te pasas"]
        pending = [o for o in snap["objetivosJunta"] if o["estado"] == "En curso"]
        facts.append(f"{snap['club']}, prestigio {snap['prestigio']}, temporada {snap['temporadaDeLaPartida']} de tu partida, dificultad {snap['dificultad']}.")
        facts.append(f"Reglas que rompes ahora: {', '.join(bad)}." if bad else "Ahora mismo no rompes ninguna regla activa.")
        if pending:
            facts.append(f"Objetivos de la junta en curso: {len(pending)}.")
    # Sin repetidos y con tope para no saturar.
    seen: set[str] = set()
    unique = [f for f in facts if not (f in seen or seen.add(f))]
    return unique[:8]


# --------------------------------------------------------------------------------------
# Pregunta
# --------------------------------------------------------------------------------------

SYSTEM = (
    "Eres el segundo entrenador y analista del entrenador en su modo carrera de FIFA. Hablas en español de España, "
    "de tú, directo y concreto, como un ayudante que conoce el vestuario. Responde a lo que te pregunta en la primera frase "
    "y después da el detalle útil: nombres, cifras, medias, sueldos, posiciones y estado de las reglas. "
    "Normalmente 3 a 6 frases; si pide una lista (salidas, fichajes, plantilla, goleadores), dala completa en líneas que empiecen por «- ». "
    "Sin markdown de títulos ni negritas. "
    "Usa SOLO los datos de la partida que van a continuación: no inventes jugadores, cifras, resultados ni partidos. "
    "Si algo no está en los datos, dilo en una frase y di dónde apuntarlo en la app (Editor, Reglas, Mercado, Plantilla, Junta y rivales). "
    "Si te pide consejo (a quién vender, qué fichar, cómo cumplir un reto), razona con los datos: roles, medias, edades, contratos, "
    "salidas previstas, presupuesto que queda, masa salarial y retos en peligro, y da una recomendación clara. "
    "Guía de los datos: partida.plantillaActual es la plantilla de hoy (posiciones, edad, media/potencial, sueldo, contrato y rol); "
    "partida.cambiosPlantilla tiene TODAS las llegadas y salidas de la temporada por ventana, las salidas previstas, las del cambio de "
    "temporada y las de temporadas anteriores; partida.reglasActivas, retosRotos y retosEnPeligro dicen cómo vas en cada reto; "
    "partida.objetivosJunta, mercado, masaSalarial, clasificacion, partidos y goleadores completan el estado del club."
)


def _clean_answer(raw: str) -> str:
    """Respuesta en texto: quita markdown de títulos/negritas y, si el modelo devolvió JSON, lo saca."""
    text = str(raw or "").strip()
    if text.startswith("{") and text.endswith("}"):
        try:
            text = genai.clean_text(json.loads(text).get("respuesta") or json.loads(text))
        except (ValueError, AttributeError):
            pass
    text = text.replace("**", "").replace("__", "")
    lines = [ln.lstrip("#").strip() if ln.lstrip().startswith("#") else ln.rstrip() for ln in text.splitlines()]
    lines = ["- " + ln.strip()[2:] if ln.strip().startswith(("* ", "• ")) else ln for ln in lines]
    return "\n".join(lines).strip()


def ask(edition: int, team: str, profile: str, question: str) -> dict:
    question = " ".join(str(question or "").split())[:500]
    if not question:
        raise ValueError("Escribe una pregunta.")
    with _LOCK:
        history = load_messages(edition, team, profile)
    snap = snapshot(edition, team, profile)

    status = genai.check_status()
    reply: dict[str, Any]
    if not status.get("available") or not status.get("modelReady"):
        reply = {
            "role": "assistant",
            "offline": True,
            "text": (
                "La IA local no está disponible, así que no puedo responder con libertad. "
                + (status.get("hint") or "Arranca Ollama para activarla.").rstrip(".") + "."
                + " Mientras tanto, esto es lo que dicen los datos de tu partida:"
            ),
            "facts": _offline_facts(question, snap),
        }
    else:
        # La conversación previa va como turnos de verdad; los datos, en el mensaje de sistema.
        turns = [
            {"role": "user" if m["role"] == "user" else "assistant", "content": m["text"]}
            for m in [m for m in history if not m.get("offline")][-HISTORY_TURNS:]
        ]
        system = SYSTEM + "\n\nDatos de la partida (JSON):\n" + json.dumps(model_data(snap), ensure_ascii=False)
        try:
            # Texto libre (sin forzar JSON): los modelos locales responden mucho mejor así.
            text = _clean_answer(genai._ollama_chat(
                question, max_tokens=700, temperature=0.3, system=system, json_mode=False, messages_before=turns,
            ))
        except (ConnectionError, RuntimeError, ValueError, json.JSONDecodeError) as error:
            reply = {
                "role": "assistant",
                "offline": True,
                "text": f"La IA no ha podido responder ({error}). Esto es lo que dicen los datos de tu partida:",
                "facts": _offline_facts(question, snap),
            }
        else:
            if not text:
                reply = {
                    "role": "assistant",
                    "offline": True,
                    "text": "La IA devolvió una respuesta ilegible. Prueba a preguntarlo de otra forma. Mientras tanto, según tus datos:",
                    "facts": _offline_facts(question, snap),
                }
            else:
                reply = {"role": "assistant", "text": text, "model": status.get("model")}

    now = datetime.now(timezone.utc).isoformat()
    user_msg = {"role": "user", "text": question, "at": now}
    reply["at"] = now
    with _LOCK:
        messages = load_messages(edition, team, profile) + [user_msg, reply]
        _store(edition, team, profile, messages)
    return {"reply": reply, "messages": messages[-MAX_STORED:]}


def _season_year(real: dict) -> int | None:
    try:
        return int(str(real.get("season") or "")[:4])
    except ValueError:
        return None


def _official_league(real: dict) -> str | None:
    year = _season_year(real)
    return competitions.official_league((real.get("league") or {}).get("name"), year) if year else None


def _competition_names(edition: int, team: str, real: dict) -> list[str] | None:
    """Copas y competiciones continentales del país del club, con el nombre oficial de la temporada."""
    year = _season_year(real)
    if not year:
        return None
    cat = competitions.catalog((real.get("league") or {}).get("name"), year)
    return [c["name"] for c in competitions.all_competitions(cat)]
