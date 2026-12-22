"""Reglas de realismo con dificultad (Baja / Media / Alta / Personalizada).

Cada regla calcula límites adaptados al club (prestigio, liga, presupuesto y plantilla) y los
comprueba sola con los datos de la partida (plantilla editada y movimientos de la temporada).
La dificultad se guarda por partida en rules.json: una dificultad general, un modo
«Personalizada» con un nivel distinto para cada regla y la lista de retos que el jugador no quiere jugar.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from typing import Any

from . import stories
from . import foreign_rules
from .realism import _foreign_rule, _int, contract_status
from .saves import save_dir

LEVELS = ("low", "medium", "high")
LEVEL_LABEL = {"low": "Baja", "medium": "Media", "high": "Alta"}
CUSTOM_LABEL = "Personalizada"
DEFAULT_SETTINGS = {"global": "medium", "custom": False, "overrides": {}, "off": [], "on": [], "story": None, "values": {}}
ARRIVAL_KINDS = {"signing", "loan_in", "free_in"}
# Jerarquía salarial: un fichaje no cobra más de este % del sueldo máximo de tu plantilla.
WAGE_CAP_PCT = {"low": 140, "medium": 120, "high": 100}
# Historia «Personalizado»: mezcla retos de todas las historias; el jugador elige cuáles.
MIX_STORY = "custom"
# Reglas base (las de las historias se añaden según la historia elegida).
BASE_RULE_IDS = (
    "ventanas", "presupuesto", "jerarquia", "prestigio", "estrella", "vender", "plantilla",
    "cantera", "identidad", "extracomunitarios", "renovaciones", "rival", "junta",
)


# --------------------------------------------------------------------------------------
# Ajustes guardados en la partida
# --------------------------------------------------------------------------------------
#
# global:    dificultad base (Baja / Media / Alta).
# custom:    True = «Personalizada»: cada regla puede tener su propio nivel (overrides).
#            Con Baja / Media / Alta todas las reglas usan la dificultad base; los niveles
#            personalizados se guardan igualmente para no perderlos al volver.
# off:       retos que el jugador ha decidido no jugar (desactivados en cualquier modo).
# on:        retos de la historia «Personalizado» que el jugador ha elegido (empiezan sin marcar).
# values:    cantidades propias por reto, p. ej. {"ventanas": {"summer": 4, "winter": 1}}.
#            Sustituyen al valor del nivel, sea cual sea la dificultad.

def default_settings() -> dict:
    return {"global": DEFAULT_SETTINGS["global"], "custom": False, "overrides": {}, "off": [], "on": [], "story": None, "values": {}}


def _clean_values(raw) -> dict:
    out: dict[str, dict[str, float]] = {}
    for rule_id, fields in (raw or {}).items() if isinstance(raw, dict) else []:
        if not isinstance(fields, dict):
            continue
        clean = {}
        for key, value in fields.items():
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            if math.isfinite(number):
                clean[str(key)] = int(number) if number.is_integer() else round(number, 3)
        if clean:
            out[str(rule_id)] = clean
    return out


def _settings_path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / "rules.json"


def _clean(raw: dict) -> dict:
    """Normaliza los ajustes, también los guardados con el formato antiguo (nivel «Nada»)."""
    settings = default_settings()
    off = [str(x) for x in (raw.get("off") or []) if isinstance(x, str)]
    raw_overrides = raw.get("overrides") or {}
    overrides = {}
    for key, value in raw_overrides.items():
        if value == "none":  # formato antiguo: «Nada» en una regla = reto desactivado
            off.append(key)
        elif value in LEVEL_LABEL:
            overrides[key] = value
    glob = raw.get("global")
    if glob == "none":  # formato antiguo: «Nada» general = ninguna regla activa
        glob = DEFAULT_SETTINGS["global"]
        off.extend(r for r in BASE_RULE_IDS if r not in overrides)
    settings["global"] = glob if glob in LEVEL_LABEL else DEFAULT_SETTINGS["global"]
    settings["overrides"] = overrides
    settings["custom"] = bool(raw["custom"]) if "custom" in raw else bool(overrides)
    settings["off"] = sorted(set(off))
    settings["on"] = sorted({str(x) for x in (raw.get("on") or []) if isinstance(x, str)})
    if raw.get("story") in stories.STORIES or raw.get("story") == MIX_STORY:
        settings["story"] = raw["story"]
    values = _clean_values(raw.get("values"))
    legacy_pct = (raw.get("params") or {}).get("wageCapPct")  # versión anterior: % propio de jerarquía
    if legacy_pct not in (None, "") and "jerarquia" not in values:
        values.update(_clean_values({"jerarquia": {"pct": legacy_pct}}))
    settings["values"] = values
    return settings


def load_settings(edition: int, team: str, profile: str) -> dict:
    path = _settings_path(edition, team, profile)
    if path.is_file():
        try:
            return _clean(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            pass
    return default_settings()


def save_settings(edition: int, team: str, profile: str, settings: dict) -> dict:
    clean = _clean(settings)
    path = _settings_path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(clean, ensure_ascii=False), encoding="utf-8")
    return clean


def rule_level(settings: dict, rule_id: str) -> str | None:
    """Nivel con el que se juega una regla, o None si el jugador la ha quitado de sus retos."""
    if rule_id in (settings.get("off") or []):
        return None
    if rule_id.startswith("mix-") and rule_id not in (settings.get("on") or []):
        return None  # los retos de «Personalizado» se eligen uno a uno
    glob = settings.get("global") if settings.get("global") in LEVEL_LABEL else DEFAULT_SETTINGS["global"]
    if settings.get("custom"):
        return (settings.get("overrides") or {}).get(rule_id) or glob
    return glob


def mode_label(settings: dict) -> str:
    return CUSTOM_LABEL if settings.get("custom") else LEVEL_LABEL.get(settings.get("global"), "Media")


def settings_mtime(edition: int, team: str, profile: str) -> float:
    path = _settings_path(edition, team, profile)
    return path.stat().st_mtime if path.is_file() else 0.0


# --------------------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------------------

def _money(value: float) -> str:
    value = float(value or 0)
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}".replace(".", ",").rstrip("0").rstrip(",") + " M€"
    if value >= 1_000:
        return f"{value / 1_000:.0f} mil €"
    return f"{int(value)} €"


def _foreign_from_abroad(arrivals: list[dict], arrival_players: list[dict], frule: dict, edition: int) -> list[str]:
    """Extracomunitarios llegados esta temporada desde fuera de la liga del país (cupo italiano)."""
    from . import data

    domestic = set(frule.get("domesticLeagues") or [])
    league_map = data.load_club_to_league_map(edition) if domestic else {}
    names = []
    for m in arrivals:
        if m.get("kind") not in ARRIVAL_KINDS:
            continue
        player = next((x for x in arrival_players if str(x.get("id")) == str(m.get("id"))), None)
        if not player or not foreign_rules.is_foreign(player, frule):
            continue
        source = str(player.get("joinedFrom") or "").strip().lower()
        if source and league_map.get(source) in domestic:
            continue  # ya estaba inscrito en Italia: no ocupa plaza
        names.append(str(m.get("name") or player.get("name") or ""))
    return names


def _level_dict(low: dict, medium: dict, high: dict) -> dict[str, dict]:
    return {"low": low, "medium": medium, "high": high}


def _rule(rule_id: str, title: str, summary: str, levels: dict, *, kind: str = "auto", applies: bool = True, why: str = "") -> dict:
    return {
        "id": rule_id,
        "title": title,
        "summary": summary,
        "levels": levels,
        "kind": kind,
        "applies": applies,
        "why": why,
    }


def _mark_extra(rule: dict, amount: int, notes: list[str]) -> None:
    """Marca una regla de dinero con el extra de la junta (la pantalla enseña una insignia pequeña)."""
    if amount > 0:
        rule["boardExtra"] = {"amount": int(amount), "notes": list(notes)}
        for lv in rule["levels"].values():
            lv["text"] += f" · más {_money(amount)} extra de la junta"


def _extra_txt(env: dict) -> str:
    extra = int(env.get("budget_extra") or 0)
    return f" · más {_money(extra)} extra de la junta" if extra > 0 else ""


def _status(state: str, text: str, details: list[str] | None = None) -> dict:
    return {"state": state, "text": text, "details": details or []}


# --------------------------------------------------------------------------------------
# Construcción de las reglas
# --------------------------------------------------------------------------------------

def evaluate(
    *,
    edition: int,
    club: str,
    prestige: dict,
    league: dict,
    budget: dict,
    squad: list[dict],
    base_squad: list[dict],
    movements: dict,
    rivals: list[str],
    settings: dict,
    season_start: int,
    start_snapshot: dict | None = None,
) -> dict:
    p = int(prestige.get("value") or 1)
    # Un mismo jugador que llega, se va y vuelve en la misma temporada (p. ej. una cesión
    # deshecha) cuenta como un solo fichaje.
    seen_arrivals: set[str] = set()
    arrivals = []
    for m in movements.get("arrivals") or []:
        key = str(m.get("id") or m.get("name"))
        if key in seen_arrivals:
            continue
        seen_arrivals.add(key)
        arrivals.append(m)
    departures = movements.get("departures") or []
    spent = int(movements.get("spent") or 0)
    earned = int(movements.get("earned") or 0)
    extra_slots = int(movements.get("extraSlots") or 0)  # titulares vendidos + extra a mano
    squad_by_id = {str(x.get("id")): x for x in squad}
    arrival_players = [squad_by_id[str(m["id"])] for m in arrivals if str(m.get("id")) in squad_by_id]

    transfer_now = int(budget.get("maxTransfer") or 0)
    # Presupuesto al empezar la temporada = el de ahora menos lo que cada movimiento le cambió.
    # Los movimientos nuevos guardan ese cambio (budgetFee, 0 si no se tocó el presupuesto);
    # los antiguos se suponen aplicados (fichar resta, vender suma).
    applied = 0
    for m in movements.get("arrivals") or []:
        applied += int(m["budgetFee"]) if "budgetFee" in m else -int(m.get("fee") or 0)
    for m in departures:
        applied += int(m["budgetFee"]) if "budgetFee" in m else int(m.get("fee") or 0)
    # Subidas de la cantera: no son fichajes, pero su coste salió del presupuesto.
    for m in movements.get("promotions") or []:
        applied += int(m.get("budgetFee") or 0)
    # Extra de la junta (Bandeja): dinero que ya está dentro de maxTransfer pero que NO es del presupuesto de
    # partida. Los % del reto se calculan sobre la base sin él y el extra se suma entero, sin recorte por el %.
    board_extra = max(0, int(budget.get("boardExtra") or 0))
    board_extra_notes = [str(n) for n in budget.get("boardExtraNotes") or []][:6]
    budget_start = max(0, transfer_now - applied - board_extra)

    rules: list[dict] = []

    # 1. Ventanas ---------------------------------------------------------------------
    summer = 2 if p <= 2 else 3 if p <= 5 else 4 if p <= 8 else 5
    winter = 1 if p <= 5 else 2
    windows = {
        "low": (summer + 1, winter + 1),
        "medium": (summer, winter),
        "high": (max(1, summer - 1), max(1, winter - (1 if winter > 1 else 0))),
    }
    levels = {
        lv: {"value": s + w, "text": f"{s} en verano y {w} en invierno ({s + w} en total)", "summer": s, "winter": w}
        for lv, (s, w) in windows.items()
    }
    rules.append(_rule("ventanas", "Ventanas de fichajes", "Cuántos jugadores pueden llegar en cada ventana (verano e invierno), según el tamaño del club. Cada fichaje cuenta en la ventana en la que lo haces.", levels))

    # 2. Presupuesto usable ------------------------------------------------------------
    pct = {"low": 1.0, "medium": 0.8, "high": 0.6}
    levels = {lv: {"value": pct[lv], "text": f"Gastas como máximo el {int(pct[lv] * 100)}% de tu presupuesto ({_money(pct[lv] * budget_start)})"} for lv in LEVELS}
    rules.append(_rule("presupuesto", "Presupuesto usable", "Qué parte del presupuesto que te da el juego puedes gastar. Lo ingresado por ventas y el extra de la junta se suman enteros.", levels))
    _mark_extra(rules[-1], board_extra, board_extra_notes)

    # 3. Jerarquía salarial -------------------------------------------------------------
    # Se mide contra el abanico de sueldos de tu plantilla (sin fichajes nuevos ni cedidos):
    # ningún fichaje, ni una estrella, cobra más de un % del sueldo máximo.
    arrival_ids = {str(m.get("id")) for m in arrivals}
    base_wages = [int(x.get("wage") or 0) for x in squad if str(x.get("id")) not in arrival_ids and not x.get("onLoan")]
    base_wages = [w for w in base_wages if w > 0] or [w for w in (int(x.get("wage") or 0) for x in squad) if w > 0] or [0]
    top_wage, min_wage = max(base_wages), min(base_wages)
    custom_wage = int(budget.get("maxWage") or 0) if budget.get("customWage") else 0
    wage_cap = {}
    levels = {}
    for lv in LEVELS:
        pct_lv = WAGE_CAP_PCT[lv]
        cap = int(top_wage * pct_lv / 100)
        # El % manda: el tope salarial fijado en el Editor ya no recorta la cifra (antes lo
        # hacía y por eso cambiar el % no movía el número). Solo se avisa si lo supera.
        extra = f" (por encima de tu tope salarial fijado, {_money(custom_wage)}/sem)" if custom_wage and custom_wage < cap else ""
        wage_cap[lv] = cap
        levels[lv] = {
            "value": cap,
            "pct": pct_lv,
            "text": f"Nadie nuevo cobra más de {_money(cap)}/semana: el {pct_lv}% de tu mejor pagado ({_money(top_wage)}/sem){extra}",
            "details": [f"Tu plantilla cobra entre {_money(min_wage)} y {_money(top_wage)}/semana"],
        }
    rules.append(_rule("jerarquia", "Jerarquía salarial", "Un fichaje, aunque sea una estrella, no puede pasarse de un % del sueldo máximo de tu plantilla. Los sueldos del juego son orientativos.", levels))
    rules[-1]["wageRange"] = {"min": min_wage, "max": top_wage}

    # 4. Prestigio --------------------------------------------------------------------
    levels = {
        "low": {"value": ["Viable", "Difícil", "Improbable"], "text": "Puedes fichar Improbables si pagas un 30% más del precio estimado"},
        "medium": {"value": ["Viable", "Difícil"], "text": "Solo Viables y Difíciles; los Improbables no aceptarían"},
        "high": {"value": ["Viable"], "text": "Solo jugadores Viables"},
    }
    rules.append(_rule("prestigio", "Respeta el prestigio", "Qué jugadores aceptarían venir según la viabilidad del Mercado.", levels))

    # 5. Fichaje estrella --------------------------------------------------------------
    star_pct = {"low": 0.8, "medium": 0.6, "high": 0.4}
    levels = {
        lv: {"value": int(star_pct[lv] * budget_start), "text": f"Ningún traspaso supera {_money(star_pct[lv] * budget_start)} ({int(star_pct[lv] * 100)}% del presupuesto)"}
        for lv in LEVELS
    }
    rules.append(_rule("estrella", "Un solo fichaje estrella", "Tope de traspaso por jugador para no gastarlo todo en uno. El extra de la junta se suma entero.", levels))
    _mark_extra(rules[-1], board_extra, board_extra_notes)

    # 6. Vender a tus estrellas ---------------------------------------------------------
    # En estos FIFA casi nunca llega una oferta de más del doble del valor: ese es el techo.
    sell_mult = {"low": 2.0, "medium": 1.75, "high": 1.5}
    top_values = sorted(squad, key=lambda x: -int(x.get("value") or 0))[:3]
    levels = {
        lv: {
            "value": sell_mult[lv],
            "text": f"Si llega una oferta de {sell_mult[lv]:g}× su valor o más, aceptas vender".replace(".", ","),
            "details": [f"{x.get('name')}: desde {_money(sell_mult[lv] * int(x.get('value') or 0))}" for x in top_values],
        }
        for lv in LEVELS
    }
    rules.append(_rule(
        "vender", "Vender a tus estrellas", "En clubes pequeños, una oferta muy alta no se rechaza.", levels,
        kind="manual", applies=p <= 5,
        why="Solo se aplica a clubes de prestigio 5 o menos: los grandes no venden a sus estrellas por dinero.",
    ))

    # 7. Plantilla ---------------------------------------------------------------------
    base_over30 = sum(1 for x in base_squad if int(x.get("age") or 0) > 30)
    squad_rules = {
        # Con muchos veteranos de inicio, cada nivel sigue dando un margen distinto.
        "low": {"min": 20, "max": 30, "old": max(8, base_over30 + 2)},
        "medium": {"min": 21, "max": 28, "old": max(6, base_over30 + 1)},
        "high": {"min": 22, "max": 26, "old": max(4, base_over30)},
    }
    levels = {
        lv: {"value": v, "text": f"Entre {v['min']} y {v['max']} jugadores y como mucho {v['old']} mayores de 30"}
        for lv, v in squad_rules.items()
    }
    rules.append(_rule("plantilla", "Tamaño y edad de la plantilla", "Un vestuario ni vacío ni inflado, y sin llenarlo de veteranos.", levels))

    # 8. Cantera ----------------------------------------------------------------------
    base_young = sum(1 for x in base_squad if int(x.get("age") or 0) <= 23)
    academy = 1 if base_young >= 6 else 0
    youth = {"low": 1, "medium": 2 + academy, "high": 3 + academy}
    levels = {lv: {"value": youth[lv], "text": f"Al menos {youth[lv]} sub-21 (21 años o menos) en plantilla"} for lv in LEVELS}
    rules.append(_rule("cantera", "Identidad de cantera", "Jugadores jóvenes en el vestuario" + (" (tu club es formador: se exige uno más)." if academy else "."), levels))

    # 9. Identidad nacional --------------------------------------------------------------
    nat_counts: dict[str, int] = {}
    for x in base_squad:
        nat = str(x.get("nationality") or "").strip()
        if nat:
            nat_counts[nat] = nat_counts.get(nat, 0) + 1
    top_nat, top_count = (max(nat_counts.items(), key=lambda kv: kv[1]) if nat_counts else ("", 0))
    share0 = top_count / len(base_squad) if base_squad else 0
    tolerance = {"low": 0.20, "medium": 0.12, "high": 0.06}
    min_share = {lv: max(0.25, round(share0 - tolerance[lv], 2)) for lv in LEVELS}
    levels = {lv: {"value": min_share[lv], "text": f"Al menos el {int(min_share[lv] * 100)}% de la plantilla es de {top_nat}"} for lv in LEVELS}
    rules.append(_rule(
        "identidad", "Identidad nacional", "Mantener la base nacional que define al club.", levels,
        applies=share0 >= 0.4 and p <= 8,
        why="Solo se aplica a clubes con una base nacional clara (40% o más) y que no son de élite internacional.",
    ))

    # 10. Extracomunitarios / extranjeros (reglas reales de cada liga y temporada) --------
    frule = _foreign_rule(league)
    foreign_rule = frule  # lo leen _check y _market_limits vía locals()
    if frule:
        slots = frule["limit"]
        label = frule["label"]
        title = "Cupo de " + label
        rule_kind = "auto"
        if frule["scope"] == "plantilla":
            base_count = foreign_rules.count(base_squad, frule)["counted"]
            values = {
                "low": max(slots + 2, base_count + 2),
                "medium": max(slots + 1, base_count + 1),
                "high": max(slots, base_count),
            }
            levels = {}
            for lv, v in values.items():
                text = foreign_rules.describe(frule, v)
                if v != slots:
                    text += f" Norma real de tu liga: {slots}" + (f"; tu plantilla inicial ya tenía {base_count}" if base_count > slots else "") + "."
                levels[lv] = {"value": v, "text": text}
        elif frule["scope"] == "fichajes":
            values = {"low": slots + 2, "medium": slots + 1, "high": slots}
            levels = {lv: {"value": v, "text": f"Máximo {v} {label} fichados del extranjero esta temporada" + (f" (norma real: {slots}; {frule['note']})" if frule.get("note") else f" (norma real: {slots})")} for lv, v in values.items()}
        else:
            rule_kind = "manual"
            levels = {lv: {"value": slots, "text": foreign_rules.describe(frule) + " Se aplica en cada partido: tu plantilla puede tener más."} for lv in LEVELS}
        summary = frule["condition"]
        applies = True
    else:
        title, summary, rule_kind, applies = "Cupo extracomunitario", "Jugadores de fuera de la UE que puedes tener.", "auto", False
        levels = {lv: {"value": None, "text": "Sin cupo en tu liga"} for lv in LEVELS}
    ext_rule = _rule("extracomunitarios", title, summary, levels, kind=rule_kind, applies=applies,
                     why="Tu liga no limita extranjeros ni extracomunitarios en esta temporada.")
    ext_rule["foreign"] = foreign_rules.public(frule)
    rules.append(ext_rule)

    # 11. Renovaciones --------------------------------------------------------------------
    age_limit = {"low": 35, "medium": 33, "high": 31}
    levels = {lv: {"value": age_limit[lv], "text": f"A partir de {age_limit[lv]} años, renovaciones de un solo año (se aplica solo al pasar de temporada)"} for lv in LEVELS}
    rules.append(_rule("renovaciones", "Renovaciones de veteranos", "Los veteranos solo renuevan año a año. Las promesas de rol se cumplen o el jugador puede irse.", levels, kind="manual"))

    # 12. Rival directo -------------------------------------------------------------------
    rival_count = {"low": 1, "medium": 3, "high": 5}
    levels = {
        lv: {"value": rivals[: rival_count[lv]], "text": ("Prohibido fichar de " + ", ".join(rivals[: rival_count[lv]]) + " salvo pagando su cláusula o su valor completo") if rivals else "Sin rivales directos identificados"}
        for lv in LEVELS
    }
    rules.append(_rule("rival", "No se ficha al rival", "No fichar de tus rivales directos sin pagar de más.", levels, applies=bool(rivals), why="No hay rivales directos identificados."))

    # 13. Junta ----------------------------------------------------------------------------
    cut = {"low": 0.10, "medium": 0.20, "high": 0.35}
    levels = {lv: {"value": cut[lv], "text": f"Si no cumples los objetivos críticos de la junta, al pasar de temporada pierdes el {int(cut[lv] * 100)}% del presupuesto"} for lv in LEVELS}
    rules.append(_rule("junta", "Castigo de la junta", "Al pasar de temporada indicas si cumpliste los objetivos críticos; si no, recorte de presupuesto.", levels, kind="manual"))

    # Historia seleccionada: reglas propias, presupuesto y objetivos de la junta -----------
    story_id = settings.get("story")
    start = start_snapshot or stories.snapshot(base_squad)
    start = stories.start_with_current_wages(
        start, squad, {str(m.get("id")) for m in arrivals}, departures,
        {str(x.get("id")): x for x in base_squad},
    )
    story_env = {
        "edition": edition, "squad": squad, "arrivals": arrivals, "arrival_players": arrival_players,
        "spent": spent, "earned": earned, "budget_start": budget_start, "start": start,
        "share0": share0, "top_nat": top_nat, "budget_extra": board_extra,
    }
    story_level = stories.story_level(settings["global"])
    story_objectives: list[dict] = []
    if story_id == MIX_STORY:
        rules.extend(stories.build_mix_rules(story_env))
    elif story_id:
        rules.extend(stories.build_rules(story_id, story_env))
        story_objectives = stories.build_objectives(story_id, story_level, story_env)

    # Cantidades editables y valores propios del jugador ------------------------------------
    value_env = {
        "budget_start": budget_start, "budget_extra": board_extra, "top_wage": top_wage, "min_wage": min_wage, "custom_wage": custom_wage,
        "rivals": rivals, "top_values": top_values, "top_nat": top_nat, "frule": frule, "story_env": story_env,
    }
    for rule in rules:
        _apply_user_values(rule, (settings.get("values") or {}).get(rule["id"]), value_env)

    # ---------------------------------------------------------------------------------------
    for rule in rules:
        chosen = rule_level(settings, rule["id"])
        level = chosen or settings["global"]
        rule["level"] = level
        rule["levelLabel"] = LEVEL_LABEL[level]
        rule["custom"] = bool(settings.get("custom")) and rule["id"] in settings["overrides"]
        rule["chosen"] = chosen is not None
        if not rule["applies"]:
            rule["status"] = _status("na", rule["why"])
            rule["active"] = False
            continue
        rule["active"] = chosen is not None
        if chosen is None:
            rule["status"] = _status("off", "No juegas este reto")
            continue
        if rule.get("story"):
            rule["status"] = stories.evaluate_story_rule(rule, level, story_env)
            rule["measures"] = stories.measures(rule["item"], rule["levels"][level]["value"], story_env, rule["levels"][level].get("q"))
            continue
        limit = rule["levels"][level]["value"]
        rule["status"] = _check(rule["id"], level, limit, rule["levels"][level], locals())
        try:
            rule["measures"] = _measures(rule["id"], limit, rule["levels"][level], locals())
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            rule["measures"] = []

    active = [r for r in rules if r.get("active")]
    violations = [r for r in active if r["status"]["state"] == "bad"]
    warnings = [r for r in active if r["status"]["state"] == "warn"]

    # Límites que usan el Mercado y el Editor para marcar cada candidato.
    market = _market_limits(rules, locals())
    catalog = []
    for basic in stories.catalog_basics():
        entry = dict(basic)
        entry.update(stories.preview(basic["id"], story_level, story_env))
        catalog.append(entry)
    current = next((c for c in catalog if c["id"] == story_id), None)
    if story_id == MIX_STORY:
        mixed = [r for r in rules if r["id"].startswith("mix-")]
        current = {
            "id": MIX_STORY, "title": "Personalizado", "tagline": "Mezclas retos de todas las historias.",
            "description": "Eliges uno a uno los retos de cualquier historia. No cambia el presupuesto ni añade objetivos de la junta.",
            "applies": True, "why": "", "budgetFactor": 1.0,
            "rules": [r["levels"][r["level"]]["text"] for r in mixed if r.get("active")], "objectives": [],
        }
    return {
        "settings": settings,
        "levelLabels": LEVEL_LABEL,
        "modeLabel": mode_label(settings),
        "story": current,
        "stories": catalog,
        "storyObjectives": story_objectives,
        "seasonStart": {k: v for k, v in start.items() if k != "wages"},
        "rules": [{k: v for k, v in r.items() if k != "item"} for r in rules],
        "activeCount": len(active),
        "violations": [{"id": r["id"], "title": r["title"], "text": r["status"]["text"]} for r in violations],
        "warnings": [{"id": r["id"], "title": r["title"], "text": r["status"]["text"]} for r in warnings],
        "market": market,
        # Retos que se cumplen por poco o que ya no se cumplen (Editor › «Retos en peligro»).
        "risk": risk_report(active),
    }


# --------------------------------------------------------------------------------------
# Retos en peligro: lo que se cumple por poco
# --------------------------------------------------------------------------------------
#
# Un reto está «en peligro» si se cumple pero el margen hasta su límite es pequeño:
#   - cantidades en € o porcentajes: margen ≤ AT_RISK_PCT (10%) del límite;
#   - recuentos (fichajes, jugadores…): margen ≤ AT_RISK_UNITS (1) si el límite es de 5 o más,
#     y margen 0 (justo en el límite: uno más y lo rompes) si el límite es pequeño. Así un cupo
#     de 2 fichajes no sale en peligro antes de haber fichado a nadie.

AT_RISK_PCT = 0.10
AT_RISK_UNITS = 1
AT_RISK_SMALL_LIMIT = 5


def _measure(label: str, current, limit, kind: str, unit: str = "count") -> dict:
    return {"label": label, "current": current, "limit": limit, "kind": kind, "unit": unit}


def _measures(rule_id: str, limit: Any, info: dict, env: dict) -> list[dict]:
    """Valor actual frente al límite de cada regla base que se puede medir con un número."""
    arrivals = env["arrivals"]
    squad = env["squad"]
    if rule_id == "ventanas":
        windows = _window_counts(info, env)
        if not windows:
            return [_measure("Fichajes de la temporada", len(arrivals), int(limit) + int(env.get("extra_slots") or 0), "max")]
        key = (env.get("movements") or {}).get("window") or "summer"
        w = windows[key]
        return [_measure("Fichajes en verano" if key == "summer" else "Fichajes en invierno", w["count"], w["limit"], "max")]
    if rule_id == "presupuesto":
        return [_measure("Gasto en traspasos", env["spent"], int(limit * env["budget_start"]) + env["earned"], "max", "money")]
    if rule_id == "jerarquia":
        wages = [int(x.get("wage") or 0) for x in env["arrival_players"]]
        return [_measure("Sueldo más alto de un fichaje (€/sem)", max(wages), int(limit), "max", "money")] if wages else []
    if rule_id == "estrella":
        fees = [int(m.get("fee") or 0) for m in arrivals if m.get("kind") == "signing"]
        return [_measure("Traspaso más caro", max(fees), int(limit), "max", "money")] if fees else []
    if rule_id == "plantilla":
        n = len(squad)
        old = sum(1 for x in squad if int(x.get("age") or 0) > 30)
        return [
            _measure("Jugadores en plantilla (mínimo)", n, limit["min"], "min"),
            _measure("Jugadores en plantilla (máximo)", n, limit["max"], "max"),
            _measure("Mayores de 30", old, limit["old"], "max"),
        ]
    if rule_id == "cantera":
        return [_measure("Sub-21 en plantilla", sum(1 for x in squad if 0 < int(x.get("age") or 0) <= 21), int(limit), "min")]
    if rule_id == "identidad":
        nat = env["top_nat"]
        count = sum(1 for x in squad if str(x.get("nationality") or "").strip() == nat)
        return [_measure(f"Jugadores de {nat}", round(count / len(squad), 3) if squad else 0, float(limit), "min", "pct")]
    if rule_id == "extracomunitarios":
        frule = env["foreign_rule"]
        if not frule or limit is None:
            return []
        if frule["scope"] == "fichajes":
            n = len(_foreign_from_abroad(arrivals, env["arrival_players"], frule, env["edition"]))
            return [_measure(f"{frule['label'].capitalize()} fichados del extranjero", n, int(limit), "max")]
        if frule["scope"] == "plantilla":
            return [_measure(frule["label"].capitalize(), foreign_rules.count(squad, frule)["counted"], int(limit), "max")]
    return []


def _slack(measure: dict) -> float:
    current, limit = float(measure["current"]), float(measure["limit"])
    return limit - current if measure["kind"] == "max" else current - limit


def measure_state(measure: dict) -> str:
    """"bad" (no se cumple), "risk" (se cumple por poco) u "ok"."""
    try:
        slack = _slack(measure)
        limit = abs(float(measure["limit"]))
    except (KeyError, TypeError, ValueError):
        return "ok"
    if slack < 0:
        return "bad"
    if measure.get("unit") == "count":
        margin = AT_RISK_UNITS if limit >= AT_RISK_SMALL_LIMIT else 0
        margin = max(margin, math.floor(limit * AT_RISK_PCT))
    else:
        margin = limit * AT_RISK_PCT
    return "risk" if slack <= margin else "ok"


def risk_report(active_rules: list[dict]) -> dict:
    """Retos activos que no se cumplen o que se cumplen por poco, con valor actual y límite."""
    at_risk: list[dict] = []
    failing: list[dict] = []
    for rule in active_rules:
        state = (rule.get("status") or {}).get("state")
        if state in ("manual", "na", "off"):
            continue
        measures = []
        worst = "ok"
        for m in rule.get("measures") or []:
            ms = measure_state(m)
            measures.append({**m, "state": ms})
            if ms == "bad" or (ms == "risk" and worst == "ok"):
                worst = ms
        if state == "bad":
            worst = "bad"
        elif state == "warn" and worst == "ok":
            worst = "risk"
        if worst == "ok":
            continue
        item = {
            "id": rule["id"],
            "title": rule["title"],
            "text": (rule.get("status") or {}).get("text") or "",
            "measures": [m for m in measures if m["state"] != "ok"] or measures,
        }
        (failing if worst == "bad" else at_risk).append(item)
    return {
        "atRisk": at_risk,
        "failing": failing,
        "margin": {
            "pct": AT_RISK_PCT,
            "units": AT_RISK_UNITS,
            "text": (
                f"En peligro: se cumple con un margen de {int(AT_RISK_PCT * 100)}% o menos del límite "
                f"(en recuentos, {AT_RISK_UNITS} o menos si el límite es de {AT_RISK_SMALL_LIMIT} o más; "
                "si es menor, cuando estás justo en el límite)."
            ),
        },
    }


# --------------------------------------------------------------------------------------
# Cantidades editables
# --------------------------------------------------------------------------------------
#
# Cada reto con cantidades expone "edit": la lista de campos que el jugador puede cambiar, con
# el valor que tienen ahora. Si el jugador guarda sus propios valores, sustituyen a los del
# nivel en los tres niveles (el reto se juega con su número, sea cual sea la dificultad).

def _field(key: str, label: str, unit: str, lo: float, hi: float, step: float = 1) -> dict:
    return {"key": key, "label": label, "unit": unit, "min": lo, "max": hi, "step": step}


def _clamp(value, field: dict):
    number = max(field["min"], min(field["max"], float(value)))
    return int(number) if float(field["step"]).is_integer() else round(number, 3)


def _base_editable(rule: dict, env: dict):
    """(campos, valores actuales por nivel, función que crea el nivel con valores propios)."""
    rid = rule["id"]
    lv_values = {lv: rule["levels"][lv]["value"] for lv in LEVELS}
    budget_start = env["budget_start"]
    if rid == "ventanas":
        fields = [_field("summer", "Fichajes en verano", "", 0, 15), _field("winter", "Fichajes en invierno", "", 0, 10)]
        current = {lv: {"summer": rule["levels"][lv]["summer"], "winter": rule["levels"][lv]["winter"]} for lv in LEVELS}
        def make(v):
            s, w = int(v["summer"]), int(v["winter"])
            return {"value": s + w, "summer": s, "winter": w, "text": f"{s} en verano y {w} en invierno ({s + w} en total)"}
        return fields, current, make
    if rid == "presupuesto":
        fields = [_field("pct", "Parte del presupuesto que puedes gastar", "%", 0, 200, 5)]
        current = {lv: {"pct": int(round(lv_values[lv] * 100))} for lv in LEVELS}
        return fields, current, lambda v: {"value": v["pct"] / 100, "text": f"Gastas como máximo el {v['pct']}% de tu presupuesto ({_money(v['pct'] / 100 * budget_start)})" + _extra_txt(env)}
    if rid == "jerarquia":
        fields = [_field("pct", "Tope de un fichaje: % del sueldo máximo de tu plantilla", "%", 50, 300, 5)]
        current = {lv: {"pct": rule["levels"][lv]["pct"]} for lv in LEVELS}
        def make(v):
            cap = int(env["top_wage"] * v["pct"] / 100)
            extra = f" (por encima de tu tope salarial fijado, {_money(env['custom_wage'])}/sem)" if env["custom_wage"] and env["custom_wage"] < cap else ""
            return {"value": cap, "pct": v["pct"], "details": rule["levels"]["medium"].get("details", []),
                    "text": f"Nadie nuevo cobra más de {_money(cap)}/semana: el {v['pct']}% de tu mejor pagado ({_money(env['top_wage'])}/sem){extra}"}
        return fields, current, make
    if rid == "estrella":
        fields = [_field("pct", "Tope de un traspaso: % del presupuesto", "%", 5, 200, 5)]
        current = {lv: {"pct": int(round(lv_values[lv] / budget_start * 100)) if budget_start else 60} for lv in LEVELS}
        return fields, current, lambda v: {"value": int(v["pct"] / 100 * budget_start), "text": f"Ningún traspaso supera {_money(v['pct'] / 100 * budget_start)} ({v['pct']}% del presupuesto)" + _extra_txt(env)}
    if rid == "vender":
        fields = [_field("mult", "Vendes si la oferta llega a (× su valor)", "×", 1, 3, 0.05)]
        current = {lv: {"mult": lv_values[lv]} for lv in LEVELS}
        return fields, current, lambda v: {
            "value": v["mult"], "text": f"Si llega una oferta de {v['mult']:g}× su valor o más, aceptas vender".replace(".", ","),
            "details": [f"{x.get('name')}: desde {_money(v['mult'] * int(x.get('value') or 0))}" for x in env["top_values"]],
        }
    if rid == "plantilla":
        fields = [_field("min", "Mínimo de jugadores", "", 11, 40), _field("max", "Máximo de jugadores", "", 11, 45), _field("old", "Máximo de mayores de 30", "", 0, 30)]
        current = {lv: dict(lv_values[lv]) for lv in LEVELS}
        def make(v):
            v = {k: int(v[k]) for k in ("min", "max", "old")}
            v["max"] = max(v["max"], v["min"])
            return {"value": v, "text": f"Entre {v['min']} y {v['max']} jugadores y como mucho {v['old']} mayores de 30"}
        return fields, current, make
    if rid == "cantera":
        fields = [_field("n", "Mínimo de sub-21 en plantilla", "", 0, 20)]
        current = {lv: {"n": lv_values[lv]} for lv in LEVELS}
        return fields, current, lambda v: {"value": int(v["n"]), "text": f"Al menos {int(v['n'])} sub-21 (21 años o menos) en plantilla"}
    if rid == "identidad":
        fields = [_field("pct", f"Mínimo de jugadores de {env['top_nat'] or 'tu país'}", "%", 0, 100, 5)]
        current = {lv: {"pct": int(round(lv_values[lv] * 100))} for lv in LEVELS}
        return fields, current, lambda v: {"value": v["pct"] / 100, "text": f"Al menos el {v['pct']}% de la plantilla es de {env['top_nat']}"}
    if rid == "extracomunitarios" and env["frule"] and env["frule"]["scope"] in ("plantilla", "fichajes"):
        frule = env["frule"]
        fields = [_field("n", f"Máximo de {frule['label']}", "", 0, 30)]
        current = {lv: {"n": lv_values[lv]} for lv in LEVELS}
        def make(v):
            n = int(v["n"])
            if frule["scope"] == "fichajes":
                text = f"Máximo {n} {frule['label']} fichados del extranjero esta temporada (norma real: {frule['limit']})"
            else:
                text = foreign_rules.describe(frule, n) + (f" Norma real de tu liga: {frule['limit']}." if n != frule["limit"] else "")
            return {"value": n, "text": text}
        return fields, current, make
    if rid == "renovaciones":
        fields = [_field("age", "Edad desde la que solo renuevas un año", "años", 25, 42)]
        current = {lv: {"age": lv_values[lv]} for lv in LEVELS}
        return fields, current, lambda v: {"value": int(v["age"]), "text": f"A partir de {int(v['age'])} años, renovaciones de un solo año (se aplica solo al pasar de temporada)"}
    if rid == "rival" and env["rivals"]:
        fields = [_field("n", "Rivales de los que no fichas", "", 1, len(env["rivals"]))]
        current = {lv: {"n": len(lv_values[lv] or [])} for lv in LEVELS}
        def make(v):
            names = env["rivals"][: int(v["n"])]
            return {"value": names, "text": "Prohibido fichar de " + ", ".join(names) + " salvo pagando su cláusula o su valor completo"}
        return fields, current, make
    if rid == "junta":
        fields = [_field("pct", "Recorte de presupuesto si fallas", "%", 0, 80, 5)]
        current = {lv: {"pct": int(round(lv_values[lv] * 100))} for lv in LEVELS}
        return fields, current, lambda v: {"value": v["pct"] / 100, "text": f"Si no cumples los objetivos críticos de la junta, al pasar de temporada pierdes el {v['pct']}% del presupuesto"}
    return None


def _apply_user_values(rule: dict, own: dict | None, env: dict) -> None:
    if not rule.get("applies"):
        return
    spec = stories.editable(rule, env["story_env"]) if rule.get("story") else _base_editable(rule, env)
    if not spec:
        return
    fields, current, make = spec
    rule["edit"] = {"fields": fields, "current": current}
    if not own:
        return
    merged = dict(current["medium"])
    for field in fields:
        if field["key"] in own:
            merged[field["key"]] = _clamp(own[field["key"]], field)
    built = make(merged)
    built["text"] += " · valor tuyo"
    for lv in LEVELS:
        rule["levels"][lv] = dict(built)
    rule["edit"]["own"] = merged
    rule["userValue"] = True


# --------------------------------------------------------------------------------------
# Comprobaciones
# --------------------------------------------------------------------------------------

def _check(rule_id: str, level: str, limit: Any, info: dict, env: dict) -> dict:
    arrivals = env["arrivals"]
    squad = env["squad"]
    spent = env["spent"]
    earned = env["earned"]
    budget_start = env["budget_start"]
    arrival_players = env["arrival_players"]

    if rule_id == "ventanas":
        windows = _window_counts(info, env)
        if not windows:
            # Sin reparto verano/invierno: límite de toda la temporada (como antes).
            extra = int(env.get("extra_slots") or 0)
            limit = int(limit) + extra
            count = len(arrivals)
            if count > limit:
                return _status("bad", f"Llevas {count} fichajes y el límite es {limit}")
            if count == limit:
                return _status("warn", f"Has agotado los {limit} fichajes de la temporada")
            return _status("ok", f"{count} de {limit} fichajes esta temporada" + (f" (incluye {extra} extra por titulares vendidos o añadidos a mano)" if extra else ""))
        open_window = (env.get("movements") or {}).get("window") or "summer"
        details = []
        over = []
        for key in ("summer", "winter"):
            w = windows[key]
            label = "Verano" if key == "summer" else "Invierno"
            extra_txt = f" (+{w['extra']} extra)" if w["extra"] else ""
            outside = (env.get("movements") or {}).get("outsideWindow")
            state = (" · fuera de ventana" if outside else " · abierta") if key == open_window else (" · cerrada" if key == "summer" else " · aún no abre")
            details.append(f"{label}: {w['count']} de {w['limit']}{extra_txt}{state}")
            if w["count"] > w["limit"]:
                over.append(f"{label.lower()} ({w['count']} de {w['limit']})")
        cur = windows[open_window]
        name = "verano" if open_window == "summer" else "invierno"
        if over:
            return _status("bad", f"Te pasas de fichajes en {' y '.join(over)}", details)
        if cur["count"] == cur["limit"]:
            return _status("warn", f"Has agotado los {cur['limit']} fichajes del mercado de {name}", details)
        return _status("ok", f"{cur['count']} de {cur['limit']} fichajes en el mercado de {name}" + (f" (incluye {cur['extra']} extra por titulares vendidos o añadidos a mano)" if cur["extra"] else ""), details)

    if rule_id == "presupuesto":
        allowed = int(limit * budget_start) + int(env.get("board_extra") or 0) + earned
        if spent > allowed:
            return _status("bad", f"Has gastado {_money(spent)} y puedes {_money(allowed)}")
        left = allowed - spent
        return _status("ok" if left > allowed * 0.1 else "warn", f"Te quedan {_money(left)} por gastar de {_money(allowed)}")

    if rule_id == "jerarquia":
        over = [x for x in arrival_players if int(x.get("wage") or 0) > limit]
        if over:
            return _status("bad", f"{', '.join(x['name'] for x in over)} cobra más de {_money(limit)}/sem", [f"{x['name']}: {_money(x.get('wage'))}/sem" for x in over])
        return _status("ok", f"Tope de {_money(limit)}/sem para fichajes", info.get("details"))

    if rule_id == "prestigio":
        bad = []
        for m in arrivals:
            verdict = m.get("verdict")
            if not verdict:
                continue
            if verdict not in limit:
                bad.append(f"{m['name']} ({verdict})")
            elif level == "low" and verdict == "Improbable":
                est = int(m.get("estimatedFee") or 0)
                if est and int(m.get("fee") or 0) < est * 1.3:
                    bad.append(f"{m['name']} (Improbable: había que pagar +30%)")
        if bad:
            return _status("bad", "Rompes la regla con " + ", ".join(bad))
        return _status("ok", "Todos los fichajes respetan la viabilidad")

    if rule_id == "estrella":
        top = int(limit) + int(env.get("board_extra") or 0)
        over = [m for m in arrivals if m["kind"] == "signing" and int(m.get("fee") or 0) > top]
        if over:
            return _status("bad", f"{', '.join(m['name'] for m in over)} supera los {_money(top)}")
        return _status("ok", f"Ningún fichaje supera {_money(top)}")

    if rule_id == "vender":
        return _status("manual", "A tu criterio: no puede comprobarse sola", info.get("details"))

    if rule_id == "plantilla":
        n = len(squad)
        old = sum(1 for x in squad if int(x.get("age") or 0) > 30)
        problems = []
        if n < limit["min"]:
            problems.append(f"{n} jugadores y el mínimo es {limit['min']}")
        if n > limit["max"]:
            problems.append(f"{n} jugadores y el máximo es {limit['max']}")
        if old > limit["old"]:
            problems.append(f"{old} mayores de 30 y el máximo es {limit['old']}")
        if problems:
            return _status("bad", "; ".join(problems))
        near = n == limit["max"] or n == limit["min"] or old == limit["old"]
        return _status("warn" if near else "ok", f"{n} jugadores, {old} mayores de 30")

    if rule_id == "cantera":
        young = sum(1 for x in squad if 0 < int(x.get("age") or 0) <= 21)
        if young < limit:
            return _status("bad", f"Tienes {young} sub-21 y debes tener {limit}")
        return _status("ok", f"{young} sub-21 en plantilla (mínimo {limit})")

    if rule_id == "identidad":
        nat = env["top_nat"]
        count = sum(1 for x in squad if str(x.get("nationality") or "").strip() == nat)
        share = count / len(squad) if squad else 0
        if share < limit:
            return _status("bad", f"{nat}: {int(share * 100)}% de la plantilla y el mínimo es {int(limit * 100)}%")
        return _status("ok", f"{nat}: {int(share * 100)}% (mínimo {int(limit * 100)}%)")

    if rule_id == "extracomunitarios":
        frule = env["foreign_rule"]
        label = frule["label"]
        if frule["scope"] == "fichajes":
            names = _foreign_from_abroad(arrivals, arrival_players, frule, env["edition"])
            n = len(names)
            if n > limit:
                return _status("bad", f"{n} {label} fichados del extranjero y el máximo es {limit}", names)
            return _status("warn" if n == limit else "ok", f"{n} de {limit} {label} fichados del extranjero esta temporada", names)
        c = foreign_rules.count(squad, frule)
        if frule["scope"] != "plantilla":
            return _status("manual", f"Tienes {c['total']} {label}; máximo {limit} {frule['scopeText']}")
        extra = f" (+{c['extraUsed']} en la plaza {frule['extraLabel']})" if c["extraUsed"] else ""
        if c["counted"] > limit:
            return _status("bad", f"{c['counted']} {label}{extra} y el máximo es {limit}")
        return _status("warn" if c["counted"] == limit else "ok", f"{c['counted']} de {limit} plazas de {label[:-1]}{extra}")

    if rule_id == "renovaciones":
        olds = [x for x in squad if int(x.get("age") or 0) >= limit]
        return _status("manual", f"{len(olds)} jugadores de {limit}+ años: sus renovaciones serán de 1 año")

    if rule_id == "rival":
        names = set(limit or [])
        bad = []
        for m in arrivals:
            player = next((x for x in arrival_players if str(x.get("id")) == str(m.get("id"))), None)
            if not player or m["kind"] != "signing" or player.get("joinedFrom") not in names:
                continue
            required = int(player.get("releaseClause") or 0) or int(player.get("value") or 0)
            if int(m.get("fee") or 0) < required:
                bad.append(f"{m['name']} (de {player.get('joinedFrom')})")
        if bad:
            return _status("bad", "Fichado de un rival sin pagar su cláusula o valor: " + ", ".join(bad))
        return _status("ok", "Sin fichajes de rivales directos")

    if rule_id == "junta":
        return _status("manual", "Se decide al pasar de temporada en el Editor")

    return _status("ok", "")


def _window_counts(info: dict, env: dict) -> dict | None:
    """Fichajes de cada ventana de la temporada frente a su límite (con los extra de esa ventana).

    Un jugador que llega, se va y vuelve en la misma ventana cuenta una vez. None si la regla no
    trae el reparto verano/invierno.
    """
    if not isinstance(info, dict) or info.get("summer") is None or info.get("winter") is None:
        return None
    by_window = (env.get("movements") or {}).get("byWindow") or {}
    out = {}
    for key in ("summer", "winter"):
        block = by_window.get(key) or {}
        seen: set[str] = set()
        for m in block.get("arrivals") or []:
            seen.add(str(m.get("id") or m.get("name")))
        extra = int(block.get("extraSlots") or 0)
        out[key] = {"count": len(seen), "limit": int(info[key]) + extra, "extra": extra}
    return out


def _market_limits(rules: list[dict], env: dict) -> dict:
    """Límites vigentes que el Mercado usa para marcar a cada candidato."""
    by_id = {r["id"]: r for r in rules if r.get("active")}

    def limit(rule_id: str):
        rule = by_id.get(rule_id)
        return rule["levels"][rule["level"]]["value"] if rule else None

    spent = env["spent"]
    earned = env["earned"]
    budget_start = env["budget_start"]
    usable = limit("presupuesto")
    squad = env["squad"]
    plantilla = limit("plantilla")
    non_eu = limit("extracomunitarios")
    arrivals_now = len(env["arrivals"])
    max_arrivals = None if limit("ventanas") is None else int(limit("ventanas")) + int(env.get("extra_slots") or 0)
    open_window = (env.get("movements") or {}).get("window") or "summer"
    windows = None
    if by_id.get("ventanas"):
        rule = by_id["ventanas"]
        windows = _window_counts(rule["levels"][rule["level"]], env)
        if windows:
            # El Mercado y el Editor miran la ventana abierta, no toda la temporada.
            arrivals_now = windows[open_window]["count"]
            max_arrivals = windows[open_window]["limit"]
    return {
        "arrivals": arrivals_now,
        "maxArrivals": max_arrivals,
        "window": open_window,
        "windows": windows,
        "extraSlots": int(env.get("extra_slots") or 0),
        "budgetLeft": None if usable is None else int(usable * budget_start) + int(env.get("board_extra") or 0) + earned - spent,
        "boardExtra": int(env.get("board_extra") or 0),
        "wageCap": limit("jerarquia"),
        "maxSingleFee": None if limit("estrella") is None else int(limit("estrella")) + int(env.get("board_extra") or 0),
        "allowedVerdicts": limit("prestigio"),
        "lowLevelPremium": bool(by_id.get("prestigio") and by_id["prestigio"]["level"] == "low"),
        "rivals": limit("rival") or [],
        "squadSize": len(squad),
        "squadMax": plantilla["max"] if plantilla else None,
        "nonEuFull": _foreign_full(by_id.get("extracomunitarios"), non_eu, env),
        "nonEuExtraOpen": _foreign_extra_open(by_id.get("extracomunitarios"), env),
        "nonEuLabel": (env.get("foreign_rule") or {}).get("label", "extracomunitarios"),
        "levels": {rid: r["level"] for rid, r in by_id.items()},
    }


def _foreign_full(rule: dict | None, limit, env: dict) -> bool:
    """¿Un extranjero más rompería el cupo? Solo cupos de plantilla o de fichajes."""
    frule = env.get("foreign_rule")
    if not rule or limit is None or not frule:
        return False
    if frule["scope"] == "plantilla":
        return foreign_rules.count(env["squad"], frule)["counted"] >= limit
    if frule["scope"] == "fichajes":
        return len(_foreign_from_abroad(env["arrivals"], env["arrival_players"], frule, env["edition"])) >= limit
    return False


def _foreign_extra_open(rule: dict | None, env: dict) -> bool:
    frule = env.get("foreign_rule")
    if not rule or not frule or frule["scope"] != "plantilla":
        return False
    return foreign_rules.count(env["squad"], frule)["extraFree"] > 0


def renewal_age_limit(settings: dict) -> int | None:
    level = rule_level(settings, "renovaciones")
    if level is None:
        return None
    own = (settings.get("values") or {}).get("renovaciones", {}).get("age")
    return int(own) if own else {"low": 35, "medium": 33, "high": 31}.get(level)


def board_cut(settings: dict) -> float:
    level = rule_level(settings, "junta")
    if level is None:
        return 0.0
    own = (settings.get("values") or {}).get("junta", {}).get("pct")
    return float(own) / 100 if own is not None else {"low": 0.10, "medium": 0.20, "high": 0.35}.get(level, 0.0)


@lru_cache(maxsize=64)
def rival_names(edition: int, club: str) -> tuple[str, ...]:
    from . import data

    try:
        hints = data.fixture_hints(edition, club, limit=8)
    except Exception:
        return ()
    names = [r["club"] for r in hints.get("rivals") or []]
    return tuple(names[:5])
