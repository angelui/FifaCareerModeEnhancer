"""Preselección de fichajes e «Informe fichaje».

- Preselección: jugadores a punto de firmar que el usuario apunta desde el Mercado. Se guarda
  en la partida (shortlist.json) y la comparten el Mercado y el Despacho IA.
- Informe fichaje: para uno o varios jugadores de la preselección, cada actor del club
  (ojeador, director deportivo, cuerpo técnico, junta, vestuario, afición y prensa) da su
  opinión con una nota, una postura y un texto. Con la IA local (Ollama) los textos los escribe
  el modelo; sin ella (o si falla), una evaluación automática con los datos de la partida.
  Los informes se guardan en la partida (transfer_reports.json) para poder dejar varios
  simulados y compararlos.
- Condiciones del fichaje: al marcar un jugador, el usuario indica su media actual, el precio
  del traspaso y el sueldo con el que firmaría. El precio y el sueldo no se juzgan frente al
  valor del propio jugador, sino frente a jugadores comparables (misma posición, media y edad
  cercanas y, si hay bastantes, la misma nacionalidad).
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from . import ai_jobs, data, genai, overlay, realism
from .config import player_columns
from .saves import save_dir

MAX_SHORTLIST = 40
MAX_REPORTS = 15
_LOCK = threading.Lock()

ACTORS = [
    ("ojeador", "Ojeador", "Calidad y margen de mejora"),
    ("director", "Director deportivo", "Viabilidad, precio y reglas"),
    ("tecnico", "Cuerpo técnico", "Encaje táctico y minutos"),
    ("junta", "Junta directiva", "Dinero, proyecto y objetivos"),
    ("vestuario", "Vestuario", "Jerarquía, sueldos y grupo"),
    ("aficion", "Afición", "Ilusión y sentimiento"),
    ("prensa", "Prensa", "Expectativa y titulares"),
]
ACTOR_IDS = [a[0] for a in ACTORS]
POSTURES = ("A favor", "Con dudas", "En contra")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------------------
# Ficheros de la partida
# --------------------------------------------------------------------------------------

def _read_json(path, fallback):
    if not path.is_file():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def _write_json(path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _shortlist_path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / "shortlist.json"


def _reports_path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / "transfer_reports.json"


# --------------------------------------------------------------------------------------
# Preselección
# --------------------------------------------------------------------------------------

def _load_entries(edition: int, team: str, profile: str) -> list[dict]:
    raw = _read_json(_shortlist_path(edition, team, profile), {"players": []})
    entries = raw.get("players") if isinstance(raw, dict) else raw
    return [e for e in entries or [] if isinstance(e, dict) and e.get("id")]


def _records_for(edition: int, team: str, ids: list[str]) -> dict[str, dict]:
    """Datos actuales de cada jugador, con liga y viabilidad (igual que «Buscar jugador»)."""
    records = data._player_records_for_ids(edition, set(ids))
    taken = overlay.taken_ids(edition)
    released = overlay.released_ids(edition)
    out = []
    for pid in ids:
        record = records.get(pid)
        if not record:
            continue
        record = dict(record)
        if pid in taken:
            record["club"] = team
            record["inMySquad"] = True
        elif pid in released and str(record.get("club") or "").casefold() == team.casefold():
            record["club"] = "Libre"
            record["isFreeAgent"] = True
        out.append(record)
    data.annotate_leagues(edition, out)
    try:
        data.annotate_feasibility(edition, team, out)
    except (FileNotFoundError, ValueError):
        pass
    return {r["id"]: r for r in out}


def shortlist(edition: int, team: str, profile: str) -> dict:
    entries = _load_entries(edition, team, profile)
    records = _records_for(edition, team, [str(e["id"]) for e in entries])
    players = []
    for entry in entries:
        record = records.get(str(entry["id"]))
        if not record:
            continue
        origin = entry.get("origin") or {}
        players.append({
            **record,
            "addedAt": entry.get("addedAt"),
            "reason": origin.get("reason") or record.get("reason"),
            "lastAtClubEdition": origin.get("lastAtClubEdition"),
            "joinsClubEdition": origin.get("joinsClubEdition"),
        })
    # «Antes / Ahora»: precio o situación que ha cambiado desde el último cambio de mercado.
    try:
        from . import market_review

        changes = {c["id"]: c for c in market_review.shortlist_changes(overlay.load(edition, team, profile), players)}
    except Exception:
        changes = {}
    for player in players:
        change = changes.get(str(player["id"]))
        if change:
            player["change"] = {"since": change.get("since"), "fields": change["fields"]}
    return {"count": len(players), "ids": [p["id"] for p in players], "players": players, "max": MAX_SHORTLIST,
            "changedCount": len(changes)}


def update_shortlist(edition: int, team: str, profile: str, action: str, player_id: str | None = None, origin: dict | None = None) -> dict:
    action = (action or "").strip().lower()
    pid = str(player_id or "").strip()
    with _LOCK:
        entries = _load_entries(edition, team, profile)
        if action == "add":
            if not pid:
                raise ValueError("Falta el jugador.")
            if not data._player_records_for_ids(edition, {pid}):
                raise ValueError(f"Jugador {pid} no encontrado en FIFA {edition}.")
            if not any(str(e["id"]) == pid for e in entries):
                if len(entries) >= MAX_SHORTLIST:
                    raise ValueError(f"La preselección admite como mucho {MAX_SHORTLIST} jugadores. Quita alguno antes.")
                keep = {k: v for k, v in (origin or {}).items() if k in ("reason", "lastAtClubEdition", "joinsClubEdition") and v not in (None, "")}
                entries.append({"id": pid, "addedAt": _now(), "origin": keep})
        elif action == "remove":
            entries = [e for e in entries if str(e["id"]) != pid]
        elif action == "clear":
            entries = []
        else:
            raise ValueError("Acción no válida (add, remove o clear).")
        _write_json(_shortlist_path(edition, team, profile), {"players": entries, "updatedAt": _now()})
    return shortlist(edition, team, profile)


# --------------------------------------------------------------------------------------
# Datos de cada fichaje (los usan la evaluación automática y la IA)
# --------------------------------------------------------------------------------------

def _club_state(edition: int, team: str, include_partida: bool = True) -> dict:
    real = data.club_realism(edition, team)
    base = data.club_baseline(edition, team)
    market = ((real.get("rules") or {}).get("market")) or {}
    budget_left = market.get("budgetLeft")
    if budget_left is None:
        budget_left = (real.get("budget") or {}).get("maxTransfer")
    wage_cap = market.get("wageCap") or (real.get("marketRules") or {}).get("wageCap") or (real.get("budget") or {}).get("maxWage")
    profile = base.get("profile") or {}
    return {
        "real": real,
        "players": base["players"],
        "best11": base.get("best11") or 0,
        "topWage": base.get("topWage") or 0,
        "prestige": (real.get("prestige") or {}).get("value"),
        "prestigeLabel": (real.get("prestige") or {}).get("label"),
        "market": market,
        "budgetLeft": budget_left,
        "budgetLabel": "presupuesto usable" if market.get("budgetLeft") is not None else "presupuesto de fichajes",
        "wageCap": wage_cap,
        "roles": {r.get("id"): r for r in real.get("roles") or []},
        "dominantNats": [n.get("name") if isinstance(n, dict) else n for n in profile.get("dominantNationalities") or []][:3],
        "story": ((real.get("rules") or {}).get("story") or {}).get("title"),
        "objectives": [f"{o['category']}: {o['text']}" for o in real.get("boardObjectives") or []][:6],
        "partida": _partida(edition, team, real) if include_partida else None,
    }


def _partida(edition: int, team: str, real: dict) -> dict | None:
    """Contexto de la partida para el prompt (clasificación, goleadores, masa salarial, retos en peligro)."""
    from . import game_context, overlay

    ctx = overlay.active()
    if not ctx:
        return None
    try:
        return game_context.compact(game_context.build(edition, team, ctx[2], real=real))
    except Exception:
        return None


def _fee(player: dict) -> int:
    if player.get("agreedFee") is not None:
        return _int(player.get("agreedFee"))
    if player.get("isFreeAgent"):
        return 0
    feas = player.get("feasibility") or {}
    return _int(feas.get("estimatedFee") if feas.get("estimatedFee") is not None else player.get("value"))


def broken_rules(player: dict, market: dict) -> list[str]:
    """Las mismas reglas que marca en rojo el Mercado (brokenChallenges del frontend)."""
    if not market:
        return []
    feas = player.get("feasibility") or {}
    fee = _fee(player)
    out = []
    if market.get("maxArrivals") is not None and _int(market.get("arrivals")) >= _int(market.get("maxArrivals")):
        out.append(f"Ventanas (llevas {market.get('arrivals')}/{market.get('maxArrivals')})")
    if market.get("budgetLeft") is not None and fee > _int(market.get("budgetLeft")):
        out.append("Presupuesto usable")
    if market.get("wageCap") is not None and _int(player.get("wage")) > _int(market.get("wageCap")):
        out.append("Jerarquía salarial")
    if market.get("maxSingleFee") is not None and fee > _int(market.get("maxSingleFee")):
        out.append("Fichaje estrella")
    if market.get("allowedVerdicts") and feas.get("verdict") and feas.get("verdict") not in market["allowedVerdicts"]:
        out.append("Respeta el prestigio")
    if market.get("rivals") and player.get("club") in market["rivals"]:
        out.append("Rival directo")
    if market.get("squadMax") is not None and _int(market.get("squadSize")) >= _int(market.get("squadMax")):
        out.append("Plantilla llena")
    if market.get("nonEuFull") and feas.get("nonEu") and not (feas.get("nonEuExtra") and market.get("nonEuExtraOpen")):
        out.append(f"Cupo de {market.get('nonEuLabel') or 'extracomunitarios'}")
    return out


# --------------------------------------------------------------------------------------
# Condiciones del fichaje (las pone el usuario) y jugadores comparables
# --------------------------------------------------------------------------------------

def clean_terms(raw: Any) -> dict:
    """{"overall", "fee", "wage"} con enteros o None (lo que el usuario dejó vacío)."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict[str, int | None] = {}
    for key, low, high in (("overall", 1, 99), ("fee", 0, 2_000_000_000), ("wage", 0, 50_000_000), ("years", 1, 6)):
        value = raw.get(key)
        if value in (None, ""):
            out[key] = None
            continue
        try:
            number = int(round(float(str(value).replace(" ", "").replace(",", "."))))
        except (TypeError, ValueError):
            out[key] = None
            continue
        out[key] = max(low, min(high, number))
    return out


def _apply_terms(player: dict, terms: dict | None) -> dict:
    """Pone la media, el precio y el sueldo que ha indicado el usuario sobre los datos de la base."""
    terms = clean_terms(terms)
    if not any(v is not None for v in terms.values()):
        return player
    player = dict(player)
    if terms["overall"] is not None:
        player["datasetOverall"] = player.get("overall")
        player["overall"] = terms["overall"]
        if _int(player.get("potential")) < terms["overall"]:
            player["potential"] = terms["overall"]
    if terms["fee"] is not None:
        player["agreedFee"] = terms["fee"]
    if terms["wage"] is not None:
        player["datasetWage"] = player.get("wage")
        player["wage"] = terms["wage"]
    player["terms"] = terms
    return player


def _median(series) -> int | None:
    series = series.dropna()
    series = series[series > 0]
    return int(series.median()) if len(series) else None


def _quantile(series, q: float) -> int | None:
    series = series.dropna()
    series = series[series > 0]
    return int(series.quantile(q)) if len(series) else None


def comparables(edition: int, player: dict) -> dict | None:
    """Valor y sueldo de jugadores parecidos: misma posición, media y edad cercanas y, si hay
    bastantes, la misma nacionalidad. Es la referencia con la que se juzga el precio y el sueldo
    del fichaje (no el valor del propio jugador)."""
    try:
        frame = data.market_frame(edition)
    except (FileNotFoundError, ValueError):
        return None
    cols = player_columns()
    try:
        ovr = pd.to_numeric(frame[cols["overall"]], errors="coerce")
        age = pd.to_numeric(frame[cols["age"]], errors="coerce")
        pot = pd.to_numeric(frame[cols["potential"]], errors="coerce")
        value = pd.to_numeric(frame[cols["value"]], errors="coerce")
        wage = pd.to_numeric(frame[cols["wage"]], errors="coerce")
        pos = frame[cols["positions"]].astype(str).str.split(",").str[0].str.strip().str.upper()
        nat = frame[cols["nationality"]].astype(str).str.strip()
        ids = frame[cols["id"]].astype(str).str.strip()
    except KeyError:
        return None

    target_ovr = _int(player.get("overall"))
    target_age = _int(player.get("age"), 25)
    target_pot = _int(player.get("potential"), target_ovr)
    main = (_positions(player.get("positions")) or ["?"])[0]
    group = realism._group(main)
    groups = pos.map(realism._group)
    target_nat = str(player.get("nationality") or "").strip()
    base = (value > 0) & (ids != str(player.get("id") or ""))

    pool = None
    scope = ""
    # Se empieza estrecho y se abre poco a poco hasta tener una muestra razonable.
    for d_ovr, d_age in ((1, 2), (2, 2), (2, 3), (3, 4), (4, 5)):
        near = base & ((ovr - target_ovr).abs() <= d_ovr) & ((age - target_age).abs() <= d_age)
        same_pos = near & (pos == main)
        if same_pos.sum() >= 12:
            pool, scope = same_pos, f"{main}, media {target_ovr}±{d_ovr}, {target_age}±{d_age} años"
            break
        same_group = near & (groups == group)
        if same_group.sum() >= 12 or (d_ovr, d_age) == (4, 5):
            label = {"GK": "porteros", "DEF": "defensas", "MID": "centrocampistas", "FWD": "delanteros"}.get(group, group)
            pool, scope = same_group, f"{label}, media {target_ovr}±{d_ovr}, {target_age}±{d_age} años"
            break
    if pool is None or not pool.any():
        return None

    nat_pool = pool & (nat == target_nat) if target_nat else pool & False
    nat_count = int(nat_pool.sum())
    use_nat = nat_count >= 5
    ref = nat_pool if use_nat else pool

    # Con potencial parecido (±4) si hay muestra: un jugador con margen vale más.
    similar_pot = ref & ((pot - target_pot).abs() <= 4)
    if similar_pot.sum() >= 5:
        ref = similar_pot

    sub = frame[ref]
    dist = (ovr[ref] - target_ovr).abs() * 2 + (age[ref] - target_age).abs() + (pot[ref] - target_pot).abs() * 0.5
    examples = []
    for idx in dist.sort_values(kind="stable").index[:5]:
        row = frame.loc[idx]
        text = lambda key: "" if not cols.get(key) or pd.isna(row.get(cols[key])) else str(row.get(cols[key])).strip()  # noqa: E731
        examples.append({
            "name": text("name"),
            "club": text("club"),
            "nationality": str(nat.loc[idx]),
            "overall": _int(ovr.loc[idx]),
            "age": _int(age.loc[idx]),
            "value": _int(value.loc[idx]),
            "wage": 0 if pd.isna(wage.loc[idx]) else _int(wage.loc[idx]),
        })
    out = {
        "scope": scope,
        "count": int(pool.sum()),
        "natCount": nat_count,
        "basis": "nacionalidad" if use_nat else "general",
        "nationality": target_nat,
        "sample": int(len(sub)),
        "valueMedian": _median(value[ref]),
        "valueLow": _quantile(value[ref], 0.25),
        "valueHigh": _quantile(value[ref], 0.75),
        "wageMedian": _median(wage[ref]),
        "wageLow": _quantile(wage[ref], 0.25),
        "wageHigh": _quantile(wage[ref], 0.75),
        "generalValueMedian": _median(value[pool]),
        "generalWageMedian": _median(wage[pool]),
        "examples": examples,
    }
    return out


def _price_band(ratio: float | None) -> tuple[str, str]:
    if ratio is None:
        return "sin referencia", "warn"
    if ratio < 0.75:
        return "una ganga", "ok"
    if ratio < 0.95:
        return "algo barato", "ok"
    if ratio <= 1.35:
        return "precio de mercado", "ok"
    if ratio <= 2:
        return "caro", "warn"
    return "muy caro", "bad"


def _wage_band(ratio: float | None) -> tuple[str, str]:
    if ratio is None:
        return "sin referencia", "warn"
    if ratio < 0.8:
        return "bajo para su nivel", "ok"
    if ratio <= 1.3:
        return "normal para su nivel", "ok"
    if ratio <= 1.8:
        return "alto para su nivel", "warn"
    return "muy alto para su nivel", "bad"


def market_check(player: dict, ref: dict | None) -> dict | None:
    """Precio y sueldo del fichaje frente a los comparables."""
    if not ref:
        return None
    fee = _fee(player)
    wage = _int(player.get("wage"))
    fee_ratio = (fee / ref["valueMedian"]) if ref.get("valueMedian") and fee > 0 else None
    wage_ratio = (wage / ref["wageMedian"]) if ref.get("wageMedian") and wage > 0 else None
    fee_label, fee_tone = _price_band(fee_ratio) if fee > 0 else ("llega sin traspaso", "ok")
    wage_label, wage_tone = _wage_band(wage_ratio)
    return {
        **ref,
        "fee": fee,
        "wage": wage,
        "feeRatio": round(fee_ratio, 2) if fee_ratio is not None else None,
        "wageRatio": round(wage_ratio, 2) if wage_ratio is not None else None,
        "feeLabel": fee_label,
        "feeTone": fee_tone,
        "wageLabel": wage_label,
        "wageTone": wage_tone,
    }


def _ratio_text(ratio: float | None) -> str:
    if ratio is None:
        return ""
    if ratio >= 1:
        return f"{ratio:.1f} veces lo que valen".replace(".", ",") if ratio >= 1.95 else f"un {round((ratio - 1) * 100)}% más"
    return f"un {round((1 - ratio) * 100)}% menos"


def _ref_who(m: dict) -> str:
    return f"jugadores de {m['nationality']} parecidos" if m.get("basis") == "nacionalidad" else "jugadores parecidos"


def _positions(raw) -> list[str]:
    return [t.strip().upper() for t in str(raw or "").split(",") if t.strip()]


def _facts(player: dict, club: dict, market: dict | None = None) -> dict:
    """Todo lo que se sabe de este fichaje para tu club, ya calculado."""
    feas = player.get("feasibility") or {}
    main = (_positions(player.get("positions")) or ["?"])[0]
    group = realism._group(player.get("positions"))
    squad = [p for p in club["players"] if str(p.get("id")) != str(player.get("id"))]
    same_pos = [p for p in squad if main in _positions(p.get("positions"))]
    same_group = [p for p in squad if realism._group(p.get("positions")) == group]
    rivals = sorted(same_pos or same_group, key=lambda p: -_int(p.get("overall")))
    best_rival = rivals[0] if rivals else None
    ovr, pot, age = _int(player.get("overall")), _int(player.get("potential")), _int(player.get("age"), 25)
    fee = _fee(player)
    wage = _int(player.get("wage"))
    budget_left = club["budgetLeft"]
    wage_cap = club["wageCap"]
    nat = player.get("nationality") or ""
    compatriots = sum(1 for p in squad if (p.get("nationality") or "") == nat)
    best_role = club["roles"].get(best_rival.get("id")) if best_rival else None
    return {
        "main": main,
        "group": group,
        "ovr": ovr,
        "pot": pot,
        "age": age,
        "fee": fee,
        "wage": wage,
        "free": bool(player.get("isFreeAgent")),
        "verdict": feas.get("verdict") or "—",
        "expectedRole": feas.get("expectedRole") or "",
        "reasons": [*(feas.get("reasons") or []), *(feas.get("notes") or [])][:4],
        "nonEu": bool(feas.get("nonEu")),
        "best11": club["best11"],
        "vsBest11": ovr - _int(club["best11"]),
        "depth": len(same_pos),
        "bestRival": (
            {"name": best_rival.get("name"), "overall": _int(best_rival.get("overall")), "age": _int(best_rival.get("age")),
             "role": (best_role or {}).get("role")}
            if best_rival else None
        ),
        "vsRival": ovr - _int(best_rival.get("overall")) if best_rival else None,
        "budgetLeft": budget_left,
        "budgetLabel": club["budgetLabel"],
        "feeShare": (fee / budget_left) if budget_left and budget_left > 0 else (0 if fee == 0 else None),
        "wageCap": wage_cap,
        "topWage": _int(club["topWage"]),
        "wageOverCap": bool(wage_cap and wage > _int(wage_cap)),
        "wageOverTop": bool(club["topWage"] and wage > _int(club["topWage"])),
        "broken": broken_rules(player, club["market"]),
        "compatriots": compatriots,
        "dominantNat": nat in (club["dominantNats"] or []),
        "reputation": _int(player.get("reputation"), 1),
        "contract": str(player.get("contract") or ""),
        "reason": player.get("reason") or "",
        "fromRival": bool(club["market"].get("rivals") and player.get("club") in club["market"]["rivals"]),
        "inMySquad": bool(player.get("inMySquad")),
        "market": market,
        "userTerms": bool(player.get("terms")),
    }


def _money(value) -> str:
    amount = _int(value)
    if amount <= 0:
        return "0 €"
    if amount >= 1_000_000:
        return f"{amount / 1_000_000:.1f} M€".replace(".", ",")
    if amount >= 1_000:
        return f"{round(amount / 1_000)} mil €"
    return f"{amount} €"


def _posture(score: float) -> str:
    return "A favor" if score >= 6.5 else ("Con dudas" if score >= 4.5 else "En contra")


def _clamp(score: float) -> float:
    return round(max(0.0, min(10.0, score)), 1)


# --------------------------------------------------------------------------------------
# Evaluación automática (sin IA)
# --------------------------------------------------------------------------------------

def _auto_actors(player: dict, f: dict, edition: int) -> dict[str, dict]:
    name = player.get("name") or "El jugador"
    rival = f["bestRival"]
    out: dict[str, dict] = {}

    # Ojeador: calidad, potencial y edad.
    s = 5 + f["vsBest11"] * 0.35 + max(0, f["pot"] - f["ovr"]) * 0.15
    if f["age"] <= 23:
        s += 0.8
    elif f["age"] >= 32:
        s -= 1.2
    parts = [f"MED {f['ovr']} y POT {f['pot']} con {f['age']} años"]
    if f["vsBest11"] >= 3:
        parts.append(f"está {f['vsBest11']} puntos por encima de la media de tu once ideal ({f['best11']})")
    elif f["vsBest11"] <= -3:
        parts.append(f"está {abs(f['vsBest11'])} puntos por debajo de tu once ideal ({f['best11']})")
    else:
        parts.append(f"tiene el nivel de tu once ideal ({f['best11']})")
    if f["pot"] - f["ovr"] >= 6:
        parts.append(f"y le quedan {f['pot'] - f['ovr']} puntos de margen")
    elif f["age"] >= 31:
        parts.append("y ya no va a mejorar")
    out["ojeador"] = {"nota": _clamp(s), "texto": f"{name}: " + ", ".join(parts) + "."}

    # Director deportivo: viabilidad, precio, sueldo y reglas.
    s = {"Viable": 7.5, "Difícil": 5.0, "Improbable": 2.5}.get(f["verdict"], 5.0)
    bits = [f"Viabilidad {f['verdict'].lower()}" + (f" ({f['reasons'][0]})" if f["reasons"] else "")]
    if f["free"]:
        s += 1
        bits.append("llega libre, solo hay que pagar sueldo y prima")
    elif f["feeShare"] is not None:
        share = f"{f['feeShare']:.1f} veces".replace(".", ",") if f["feeShare"] > 2 else f"el {round(f['feeShare'] * 100)}%"
        bits.append(f"cuesta {'' if f['userTerms'] else 'unos '}{_money(f['fee'])}, {share} de tu {f['budgetLabel']} ({_money(f['budgetLeft'])})")
        if f["feeShare"] > 1:
            s -= 2.5
        elif f["feeShare"] > 0.6:
            s -= 1
    m = f.get("market")
    if m and not f["free"] and m.get("feeRatio") is not None:
        r = m["feeRatio"]
        bits.append(
            f"frente a {_ref_who(m)}, que valen unos {_money(m['valueMedian'])}, el precio es {m['feeLabel']}"
            + (f" (pagas {_ratio_text(r)})" if abs(r - 1) >= 0.05 else "")
        )
        s += 1.0 if r < 0.75 else 0.5 if r < 0.95 else 0 if r <= 1.35 else -1.0 if r <= 2 else -2.0
    if m and m.get("wageRatio") is not None:
        r = m["wageRatio"]
        if r > 1.3 or r < 0.8:
            bits.append(f"un sueldo de {_money(f['wage'])}/sem es {m['wageLabel']} (jugadores así cobran unos {_money(m['wageMedian'])}/sem)")
        s += 0.4 if r < 0.8 else 0 if r <= 1.3 else -0.6 if r <= 1.8 else -1.2
    if f["wageOverCap"]:
        s -= 1.5
        bits.append(f"pide {_money(f['wage'])}/sem y tu tope es {_money(f['wageCap'])}")
    if f["broken"]:
        s -= 1.2 * len(f["broken"])
        bits.append("rompe tus reglas: " + ", ".join(f["broken"]))
    if f["contract"] and f["contract"].isdigit() and int(f["contract"]) <= realism.season_start_year(edition) + 1:
        s += 0.5
        bits.append(f"acaba contrato en {f['contract']}, se puede negociar a la baja")
    text = "; ".join(bits)
    out["director"] = {"nota": _clamp(s), "texto": text[:1].upper() + text[1:] + "."}

    # Cuerpo técnico: hueco en su posición.
    if rival:
        diff = f["vsRival"] or 0
        s = 5.5 + diff * 0.4 + (1 if f["depth"] <= 1 else 0) - (1 if f["depth"] >= 4 else 0)
        if diff >= 2:
            txt = f"Sería titular en {f['main']}: supera a {rival['name']} ({rival['overall']}) por {diff} puntos."
        elif diff >= -2:
            txt = f"Competiría el puesto en {f['main']} con {rival['name']} ({rival['overall']}); daría rotación de verdad."
        else:
            txt = f"En {f['main']} ya tienes a {rival['name']} ({rival['overall']}), {abs(diff)} puntos mejor: llegaría como suplente."
        if f["depth"] <= 1:
            txt += f" Solo tienes {f['depth']} jugador{'es' if f['depth'] != 1 else ''} para esa posición."
        elif f["depth"] >= 4:
            txt += f" Ya hay {f['depth']} jugadores para esa posición."
    else:
        s, txt = 8.0, f"No tienes a nadie para {f['main']}: cubre un hueco claro."
    if f["expectedRole"]:
        txt += f" Rol esperado: {f['expectedRole']}."
    out["tecnico"] = {"nota": _clamp(s), "texto": txt}

    # Junta: dinero, reglas y proyecto.
    s = 6.0
    bits = []
    if f["feeShare"] is not None and not f["free"]:
        if f["feeShare"] > 1:
            s -= 3
            bits.append(f"no hay dinero: supera tu {f['budgetLabel']}")
        elif f["feeShare"] > 0.6:
            s -= 1.2
            bits.append("se lleva buena parte del presupuesto")
        else:
            s += 0.8
            bits.append("el precio entra en el presupuesto")
    elif f["free"]:
        s += 1.5
        bits.append("sin coste de traspaso")
    if f["age"] <= 23 and f["pot"] - f["ovr"] >= 6:
        s += 1
        bits.append("es una inversión con valor de reventa")
    elif f["age"] >= 31 and f["fee"] > 0:
        s -= 1
        bits.append(f"pagar por un jugador de {f['age']} años no tiene reventa")
    jm = f.get("market")
    if jm and not f["free"] and jm.get("feeRatio") is not None:
        if jm["feeRatio"] > 1.35:
            s -= 1.0 if jm["feeRatio"] <= 2 else 1.8
            bits.append(f"se paga {_ratio_text(jm['feeRatio'])} que {_ref_who(jm)}" if jm["feeRatio"] < 1.95 else f"se paga {_ratio_text(jm['feeRatio'])} {_ref_who(jm)}")
        elif jm["feeRatio"] < 0.95:
            s += 0.6
            bits.append("se paga menos de lo que valen jugadores así")
    if jm and jm.get("wageRatio") is not None and jm["wageRatio"] > 1.8:
        s -= 0.6
        bits.append("el sueldo dispara lo que cobran jugadores de su nivel")
    if f["reputation"] >= 3:
        s += 0.7
        bits.append("da prestigio y vende camisetas")
    if f["broken"]:
        s -= 0.8 * len(f["broken"])
        bits.append("incumple reglas que la junta vigila")
    out["junta"] = {"nota": _clamp(s), "texto": ("La junta ve que " + ", ".join(bits) + ".") if bits else "La junta no pone objeciones."}

    # Vestuario: jerarquía, sueldos y compatriotas.
    s = 6.0
    bits = []
    if f["wageOverTop"]:
        s -= 2
        bits.append(f"cobraría más que nadie en la plantilla ({_money(f['wage'])}/sem frente a {_money(f['topWage'])}), habrá celos")
    if rival and (f["vsRival"] or 0) >= 2 and rival.get("role") in ("Crucial", "Importante"):
        s -= 1
        bits.append(f"{rival['name']} ({rival.get('role').lower()}) perdería el puesto y no le gustará")
    if f["compatriots"] >= 1:
        s += min(2, 0.7 * f["compatriots"])
        bits.append(f"tiene {f['compatriots']} compatriota{'s' if f['compatriots'] != 1 else ''} en el vestuario, se adaptará rápido")
    elif f["compatriots"] == 0:
        s -= 0.5
        bits.append(f"no hay nadie de {player.get('nationality') or 'su país'}: le costará adaptarse")
    if f["age"] >= 30 and f["ovr"] >= f["best11"]:
        s += 0.8
        bits.append("aporta experiencia y liderazgo")
    out["vestuario"] = {"nota": _clamp(s), "texto": ("En el vestuario: " + "; ".join(bits) + ".") if bits else "El vestuario lo recibiría sin problemas."}

    # Afición: ilusión, vínculo y orgullo.
    s = 5.0 + f["vsBest11"] * 0.25 + (f["reputation"] - 1) * 0.6
    bits = []
    if f["reason"] == "ex-player":
        s += 1.5
        bits.append("vuelve un exjugador del club")
    if f["dominantNat"]:
        s += 0.8
        bits.append("es de una nacionalidad con tradición en el club")
    if f["fromRival"]:
        s -= 1.5
        bits.append("llega del rival y habrá división")
    if f["vsBest11"] >= 4:
        bits.append("es un fichaje que ilusiona")
    elif f["vsBest11"] <= -4:
        bits.append("no es el nombre que esperaba la grada")
    if f["age"] <= 21:
        s += 0.5
        bits.append("gusta ver a jóvenes con proyección")
    out["aficion"] = {"nota": _clamp(s), "texto": ("La grada: " + ", ".join(bits) + ".") if bits else "La afición lo recibiría con curiosidad, sin grandes expectativas."}

    # Prensa: expectativa mediática.
    hype = (f["reputation"] - 1) * 1.2 + (f["feeShare"] or 0) * 2 + max(0, f["vsBest11"]) * 0.25
    s = 5.5 + max(0, f["vsBest11"]) * 0.2 - (1.5 if f["broken"] else 0) + (0.5 if f["free"] else 0)
    if hype >= 4:
        txt = f"Fichaje de portada: con {_money(f['fee'])} encima de la mesa, la prensa exigirá rendimiento inmediato."
    elif f["free"]:
        txt = "La prensa lo verá como una oportunidad de mercado: llega gratis."
    elif f["vsBest11"] <= -4:
        txt = "Apenas ocupará un breve. Se hablará más de su precio que de su fútbol."
    else:
        txt = "Recibirá cobertura normal. Si rinde pronto, la prensa lo comprará."
    pm = f.get("market")
    if pm and not f["free"] and (pm.get("feeRatio") or 0) > 2:
        s -= 0.8
        txt += " Se hablará de sobreprecio: jugadores parecidos cuestan mucho menos."
    elif pm and not f["free"] and pm.get("feeRatio") is not None and pm["feeRatio"] < 0.75:
        s += 0.5
        txt += " Lo venderán como una ganga."
    if f["broken"]:
        txt += " Los periodistas preguntarán por qué te saltas tus propias normas."
    out["prensa"] = {"nota": _clamp(s), "texto": txt}

    for actor in out.values():
        actor["postura"] = _posture(actor["nota"])
        actor["source"] = "auto"
    return out


_WEIGHTS = {"ojeador": 1.3, "director": 1.3, "tecnico": 1.2, "junta": 1.1, "vestuario": 0.9, "aficion": 0.7, "prensa": 0.5}


def _verdict(actors: dict[str, dict], f: dict) -> dict:
    total = sum(_WEIGHTS[k] for k in actors)
    score = round(sum(actors[k]["nota"] * _WEIGHTS[k] for k in actors) / total, 1) if total else 0
    against = [label for key, label, _ in ACTORS if actors.get(key, {}).get("postura") == "En contra"]
    blocked = actors.get("junta", {}).get("postura") == "En contra" and f["feeShare"] is not None and f["feeShare"] > 1
    if blocked:
        label = "Bloqueado por la junta"
    elif score >= 6.5 and len(against) <= 1:
        label = "Fichar"
    elif score >= 5:
        label = "Negociar con cautela"
    else:
        label = "Descartar"
    tone = {"Fichar": "ok", "Negociar con cautela": "warn"}.get(label, "bad")
    return {"veredicto": label, "tone": tone, "nota": score, "enContra": against}


def _player_snapshot(player: dict) -> dict:
    keys = ("id", "name", "fullName", "club", "leagueShort", "positions", "nationality", "age", "overall", "potential",
            "value", "wage", "contract", "reputation", "isFreeAgent", "inMySquad", "feasibility", "reason",
            "terms", "agreedFee", "datasetOverall", "datasetWage")
    return {k: player.get(k) for k in keys}


# --------------------------------------------------------------------------------------
# IA local
# --------------------------------------------------------------------------------------

def _ai_prompt(player: dict, f: dict, club: dict, others: list[str]) -> str:
    ctx = {
        "club": club["real"].get("club"),
        "temporada": club["real"].get("season"),
        "prestigio": f"{club['prestige']}/10 ({club['prestigeLabel']})",
        "mediaOnceIdeal": club["best11"],
        "presupuestoDisponible": club["budgetLeft"],
        "topeSalarialSemanal": club["wageCap"],
        "historia": club["story"],
        "objetivosJunta": club["objectives"],
        "partida": club.get("partida"),
    }
    datos = {
        "nombre": player.get("name"), "club": player.get("club"), "posiciones": player.get("positions"),
        "nacionalidad": player.get("nationality"), "edad": f["age"], "media": f["ovr"], "potencial": f["pot"],
        "precioTraspaso": f["fee"], "agenteLibre": f["free"], "sueldoSemanal": f["wage"], "finContrato": f["contract"],
        "reputacionInternacional": f["reputation"], "viabilidad": f["verdict"], "rolEsperado": f["expectedRole"],
        "motivosViabilidad": f["reasons"], "mejorDeTuPlantillaEnSuPosicion": f["bestRival"],
        "jugadoresEnSuPosicion": f["depth"], "compatriotasEnPlantilla": f["compatriots"],
        "reglasQueRompe": f["broken"], "exjugador": f["reason"] == "ex-player", "vieneDelRival": f["fromRival"],
        "cobraMasQueNadie": f["wageOverTop"],
        "condicionesPuestasPorElUsuario": f["userTerms"],
    }
    m = f.get("market")
    if m:
        datos["comparacionConJugadoresParecidos"] = {
            "criterio": m.get("scope"),
            "referencia": f"misma nacionalidad ({m.get('nationality')})" if m.get("basis") == "nacionalidad" else "todas las nacionalidades",
            "muestra": m.get("sample"),
            "valorMedianoComparables": m.get("valueMedian"),
            "rangoValorComparables": [m.get("valueLow"), m.get("valueHigh")],
            "sueldoMedianoComparables": m.get("wageMedian"),
            "precioFrenteAComparables": m.get("feeRatio"),
            "valoracionPrecio": m.get("feeLabel"),
            "sueldoFrenteAComparables": m.get("wageRatio"),
            "valoracionSueldo": m.get("wageLabel"),
            "ejemplos": [f"{e['name']} ({e['overall']}, {e['age']} años, {e['value']} €)" for e in (m.get("examples") or [])[:3]],
        }
    shape = {k: {"postura": "A favor | Con dudas | En contra", "nota": "0-10", "texto": "2 frases"} for k in ACTOR_IDS}
    return f"""Eres la sala de reuniones de un club en el modo carrera de FIFA. {genai.STYLE_RULES}
Se estudia el fichaje de {player.get('name')}. Cada actor del club da su opinión desde su punto de vista:
- ojeador: calidad, potencial y edad
- director: viabilidad, precio, sueldo y reglas del club
- tecnico: encaje táctico y si sería titular frente a los de su posición
- junta: dinero, proyecto y objetivos de la junta
- vestuario: jerarquía, sueldos y adaptación (compatriotas)
- aficion: ilusión, vínculo con el club, rival
- prensa: expectativa y cómo lo contarán los medios
{f"También se estudian a la vez: {', '.join(others)}." if others else ""}
Para juzgar si el precio y el sueldo son caros o baratos usa solo comparacionConJugadoresParecidos (lo que valen y cobran jugadores de media, edad, posición y nacionalidad parecidas); no lo compares con el valor de mercado del propio jugador.
Devuelve un único objeto JSON con las claves {', '.join(ACTOR_IDS)} (cada una con postura, nota entera de 0 a 10 y texto de 2 frases en primera persona del actor) y la clave dictamen (una frase final con la decisión recomendada).
Forma: {json.dumps(shape, ensure_ascii=False)}

Datos del fichaje:
{json.dumps(datos, ensure_ascii=False)}

Contexto del club:
{json.dumps(ctx, ensure_ascii=False)}"""


def _normalize_posture(value: Any) -> str | None:
    text = genai.clean_text(value).lower()
    if not text:
        return None
    if "contra" in text or "descart" in text:
        return "En contra"
    if "duda" in text or "cautela" in text or "neutral" in text:
        return "Con dudas"
    if "favor" in text or "fichar" in text:
        return "A favor"
    return None


def _merge_ai(auto: dict[str, dict], raw: dict) -> tuple[dict[str, dict], int]:
    """Textos del modelo sobre la base automática. Devuelve los actores y cuántos escribió la IA."""
    merged: dict[str, dict] = {}
    used = 0
    for key in ACTOR_IDS:
        base = dict(auto[key])
        item = raw.get(key)
        if isinstance(item, str):
            item = {"texto": item}
        if isinstance(item, dict):
            text = genai.clean_text(item.get("texto") or item.get("opinion") or item.get("text"))
            if len(text) >= 12:
                base["texto"] = text
                base["source"] = "ia"
                used += 1
                try:
                    nota = float(item.get("nota"))
                    if 0 <= nota <= 10:
                        base["nota"] = _clamp(nota)
                except (TypeError, ValueError):
                    pass
                base["postura"] = _normalize_posture(item.get("postura")) or _posture(base["nota"])
        merged[key] = base
    return merged, used


# --------------------------------------------------------------------------------------
# Informes guardados
# --------------------------------------------------------------------------------------

def _load_reports(edition: int, team: str, profile: str) -> list[dict]:
    raw = _read_json(_reports_path(edition, team, profile), {"reports": []})
    return [r for r in (raw.get("reports") if isinstance(raw, dict) else []) or [] if isinstance(r, dict) and r.get("id")]


def _store_reports(edition: int, team: str, profile: str, reports: list[dict]) -> None:
    _write_json(_reports_path(edition, team, profile), {"reports": reports[:MAX_REPORTS]})


def list_reports(edition: int, team: str, profile: str) -> dict:
    fp = ai_jobs.fingerprint(edition, team, profile)
    reports = _load_reports(edition, team, profile)
    for report in reports:
        report["stale"] = report.get("fingerprint") != fp
    return {"reports": reports, "actors": [{"id": a, "label": l, "focus": d} for a, l, d in ACTORS], "max": MAX_REPORTS}


def _combined(players: list[dict], facts: dict[str, dict], club: dict) -> dict:
    """Impacto del informe completo en tus límites (con varios jugadores, todos a la vez)."""
    market = club["market"]
    total_fee = sum(f["fee"] for f in facts.values())
    total_wage = sum(f["wage"] for f in facts.values())
    n = len(players)
    lines: list[dict] = []

    def line(state: str, text: str) -> None:
        lines.append({"state": state, "text": text})

    if club["budgetLeft"] is not None:
        left = _int(club["budgetLeft"])
        state = "bad" if total_fee > left else ("warn" if total_fee > left * 0.8 else "ok")
        line(state, f"Traspasos: {_money(total_fee)} de {_money(max(left, 0))} de {club['budgetLabel']}" + (f" (te faltan {_money(total_fee - left)})" if total_fee > left else f" (te quedarían {_money(left - total_fee)})"))
    if market.get("maxArrivals") is not None:
        arrivals, cap = _int(market.get("arrivals")), _int(market.get("maxArrivals"))
        after = arrivals + n
        line("bad" if after > cap else ("warn" if after == cap else "ok"), f"Ventanas: llevas {arrivals} fichajes, con est{'os' if n > 1 else 'e'} serían {after} de {cap}")
    if market.get("squadMax") is not None:
        size, cap = _int(market.get("squadSize")), _int(market.get("squadMax"))
        line("bad" if size + n > cap else "ok", f"Plantilla: {size} + {n} = {size + n} jugadores (máximo {cap})")
    over = [p.get("name") for p in players if facts[p["id"]]["wageOverCap"]]
    if club["wageCap"]:
        line("bad" if over else "ok", f"Sueldos: {_money(total_wage)}/sem en total" + (f"; superan tu tope de {_money(club['wageCap'])}: {', '.join(over)}" if over else f", todos por debajo de tu tope de {_money(club['wageCap'])}"))
    for p in players:
        m = facts[p["id"]].get("market")
        if not m:
            continue
        parts = []
        if facts[p["id"]]["free"]:
            parts.append("llega libre")
        elif m.get("feeRatio") is not None:
            parts.append(f"traspaso {_money(m['fee'])} frente a {_money(m['valueMedian'])} que valen {_ref_who(m)} ({m['feeLabel']})")
        if m.get("wageRatio") is not None:
            parts.append(f"sueldo {_money(m['wage'])}/sem frente a {_money(m['wageMedian'])}/sem que cobran ({m['wageLabel']})")
        if parts:
            tone = "bad" if "bad" in (m["feeTone"], m["wageTone"]) else ("warn" if "warn" in (m["feeTone"], m["wageTone"]) else "ok")
            line(tone, f"{p.get('name')}: " + "; ".join(parts))
    non_eu = [p.get("name") for p in players if facts[p["id"]]["nonEu"]]
    if non_eu:
        full = bool(market.get("nonEuFull"))
        label = market.get("nonEuLabel") or "extracomunitarios"
        line("bad" if full else ("warn" if len(non_eu) > 1 else "ok"), f"Cupo de {label}: {', '.join(non_eu)}" + (" y el cupo ya está lleno" if full else (" (ocupan plaza a la vez)" if len(non_eu) > 1 else "")))
    by_pos: dict[str, list[str]] = {}
    for p in players:
        by_pos.setdefault(facts[p["id"]]["main"], []).append(p.get("name"))
    for pos, names in by_pos.items():
        if len(names) > 1:
            line("warn", f"Mismo puesto ({pos}): {', '.join(names)}. Probablemente baste con uno")
    return {"totalFee": total_fee, "totalWage": total_wage, "lines": lines}


def create_report(edition: int, team: str, profile: str, player_ids: list[str], title: str | None = None,
                  terms: dict | None = None) -> dict:
    ids = [str(i).strip() for i in player_ids or [] if str(i).strip()]
    ids = list(dict.fromkeys(ids))[:6]
    if not ids:
        raise ValueError("Elige al menos un jugador de la preselección.")
    records = _records_for(edition, team, ids)
    entries = {str(e["id"]): e for e in _load_entries(edition, team, profile)}
    players = []
    for pid in ids:
        record = records.get(pid)
        if not record or record.get("inMySquad"):
            continue
        origin = (entries.get(pid) or {}).get("origin") or {}
        if origin.get("reason"):
            record["reason"] = origin["reason"]
        players.append(_apply_terms(record, (terms or {}).get(pid)))
    if not players:
        raise ValueError("Esos jugadores ya están en tu plantilla o no están en la base. Elige otros de la preselección.")
    club = _club_state(edition, team)
    markets = {p["id"]: market_check(p, comparables(edition, p)) for p in players}
    facts = {p["id"]: _facts(p, club, markets[p["id"]]) for p in players}
    now = _now()
    report = {
        "id": uuid.uuid4().hex[:10],
        "title": (title or "").strip()[:80] or " + ".join(p.get("name") or "?" for p in players),
        "createdAt": now,
        "updatedAt": now,
        "fingerprint": ai_jobs.fingerprint(edition, team, profile),
        "club": team,
        "players": [],
        "combined": _combined(players, facts, club),
    }
    for p in players:
        auto = _auto_actors(p, facts[p["id"]], edition)
        report["players"].append({
            "player": _player_snapshot(p),
            "terms": p.get("terms"),
            "market": markets[p["id"]],
            "status": "pending",
            "source": "auto",
            "actors": auto,
            "verdict": _verdict(auto, facts[p["id"]]),
            "dictamen": "",
            "note": "Pendiente de evaluar.",
        })
    report["ranking"] = _ranking(report)
    with _LOCK:
        reports = _load_reports(edition, team, profile)
        reports.insert(0, report)
        _store_reports(edition, team, profile, reports)
    return report


def _ranking(report: dict) -> list[dict]:
    rows = [
        {"id": e["player"]["id"], "name": e["player"].get("name"), "nota": e["verdict"]["nota"], "veredicto": e["verdict"]["veredicto"], "tone": e["verdict"]["tone"]}
        for e in report.get("players") or []
    ]
    return sorted(rows, key=lambda r: -r["nota"])


def evaluate_player(edition: int, team: str, profile: str, report_id: str, player_id: str, use_ai: bool = True) -> dict:
    """Evalúa un jugador del informe: con la IA si está lista; si no, evaluación automática."""
    reports = _load_reports(edition, team, profile)
    report = next((r for r in reports if r["id"] == report_id), None)
    if not report:
        raise ValueError("Ese informe ya no existe.")
    entry = next((e for e in report["players"] if str(e["player"]["id"]) == str(player_id)), None)
    if not entry:
        raise ValueError("Ese jugador no está en el informe.")

    records = _records_for(edition, team, [str(player_id)])
    player = records.get(str(player_id)) or dict(entry["player"])
    if entry["player"].get("reason"):
        player["reason"] = entry["player"]["reason"]
    player = _apply_terms(player, entry.get("terms"))
    club = _club_state(edition, team)
    market = market_check(player, comparables(edition, player))
    f = _facts(player, club, market)
    auto = _auto_actors(player, f, edition)
    actors, source, note, dictamen, model = auto, "auto", "", "", None

    if use_ai:
        status = genai.check_status()
        if not status.get("available") or not status.get("modelReady"):
            note = f"Sin IA local ({status.get('hint') or 'Ollama no disponible'}). Evaluación automática con los datos de la partida."
        else:
            others = [e["player"].get("name") for e in report["players"] if str(e["player"]["id"]) != str(player_id)]
            try:
                raw = genai._extract_json(genai._ollama_chat(_ai_prompt(player, f, club, others), max_tokens=1100, temperature=0.6))
                actors, used = _merge_ai(auto, raw)
                dictamen = genai.clean_text(raw.get("dictamen"))
                model = status.get("model")
                if used == len(ACTOR_IDS):
                    source, note = "ia", f"Opiniones escritas por la IA local ({model})."
                elif used:
                    source, note = "mixto", f"La IA escribió {used} de {len(ACTOR_IDS)} opiniones; el resto es evaluación automática."
                else:
                    note = "La IA no devolvió opiniones legibles. Evaluación automática con los datos de la partida."
            except Exception as error:  # noqa: BLE001 - cualquier fallo del modelo cae a la evaluación automática
                note = f"La IA falló ({genai.clean_text(str(error))[:160]}). Evaluación automática con los datos de la partida."
    else:
        note = "Has elegido no usar la IA local: opiniones calculadas con los datos de la partida."

    with _LOCK:
        reports = _load_reports(edition, team, profile)
        report = next((r for r in reports if r["id"] == report_id), None)
        if not report:
            raise ValueError("Ese informe ya no existe.")
        for e in report["players"]:
            if str(e["player"]["id"]) == str(player_id):
                e.update({
                    "player": _player_snapshot(player),
                    "market": market,
                    "status": "done",
                    "source": source,
                    "model": model,
                    "actors": actors,
                    "verdict": _verdict(actors, f),
                    "dictamen": dictamen,
                    "note": note,
                    "evaluatedAt": _now(),
                })
        report["ranking"] = _ranking(report)
        report["updatedAt"] = _now()
        report["fingerprint"] = ai_jobs.fingerprint(edition, team, profile)
        _store_reports(edition, team, profile, reports)
    report["stale"] = False
    return report


def delete_report(edition: int, team: str, profile: str, report_id: str) -> dict:
    with _LOCK:
        reports = [r for r in _load_reports(edition, team, profile) if r["id"] != report_id]
        _store_reports(edition, team, profile, reports)
    return list_reports(edition, team, profile)
