"""Simulador de fichajes del Mercado (Preselección).

Eliges una combinación de jugadores de la preselección, con la media, el precio del traspaso y
el sueldo que tú pongas, y se calcula cómo quedarían las reglas de la partida si los ficharas a
todos. Se hace sobre una copia en memoria de la plantilla de la partida: no se guarda nada.

Se usa la misma lógica que «Ya lo he fichado» / «Añadir jugador» del Editor: el jugador entra en
la plantilla, se apunta el movimiento en la ventana abierta y (si lo pides) se descuenta el
traspaso del presupuesto y el sueldo del salario disponible. Después se vuelven a evaluar las
reglas con esa plantilla, igual que hace la pestaña Reglas.
"""

from __future__ import annotations

import copy
from typing import Any

from . import data, overlay, stories
from .transfer_report import _records_for, clean_terms

MAX_SIM = 8
KINDS = ("signing", "loan_in", "free_in")


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _snapshot(real: dict) -> dict:
    """Lo que interesa de club_realism para comparar antes y después."""
    rules = real.get("rules") or {}
    return {
        "rules": [
            {k: r.get(k) for k in ("id", "title", "active", "level", "levels", "status", "measures")}
            for r in rules.get("rules") or []
            if r.get("active")
        ],
        "market": rules.get("market") or {},
        "violations": rules.get("violations") or [],
        "warnings": rules.get("warnings") or [],
        "budget": real.get("budget") or {},
        "prestige": real.get("prestige") or {},
        # Objetivos de la junta con sus medidas (p. ej. la masa salarial): el Mercado los dibuja como barras.
        "boardObjectives": [{"text": o.get("text"), "measures": o.get("measures") or []} for o in real.get("boardObjectives") or []],
    }


def _squad_summary(edition: int, team: str) -> dict:
    base = data.club_baseline(edition, team)
    players = base["players"]
    return {
        "best11": base.get("best11"),
        "size": len(players),
        "wageBill": sum(_int(p.get("wage")) for p in players),
        "topWage": base.get("topWage"),
        "maxTransfer": (base.get("budget") or {}).get("maxTransfer"),
        "maxWage": (base.get("budget") or {}).get("maxWage"),
    }


def simulate(edition: int, team: str, profile: str, signings: list[dict], adjust_budget: bool = True) -> dict:
    """signings: [{id, overall?, fee?, wage?, kind?}]. Devuelve el antes y el después."""
    wanted: list[dict] = []
    seen: set[str] = set()
    for item in signings or []:
        pid = str((item or {}).get("id") or "").strip()
        if pid and pid not in seen:
            seen.add(pid)
            wanted.append(item)
    wanted = wanted[:MAX_SIM]
    if not wanted:
        raise ValueError("Marca al menos un jugador de la preselección para simular.")

    key = (int(edition), team, profile)
    token = overlay.set_active(key)
    memo_token = overlay._REQUEST_MEMO.set({})
    try:
        before_real = data.club_realism(edition, team)
        before = {**_snapshot(before_real), "squad": _squad_summary(edition, team)}

        current = overlay.load(*key)
        if current is None:
            base_players = data.base_players_for_club(edition, team)
            current = {
                "edition": int(edition), "team": team, "profile": profile, "seasonOffset": 0, "budget": None,
                "players": [dict(p, club=team) for p in base_players],
                "seasonStart": stories.snapshot(base_players), "released": [], "log": [],
            }
        sim = copy.deepcopy(current)

        records = _records_for(edition, team, [str(w["id"]) for w in wanted])
        players_out: list[dict] = []
        skipped: list[str] = []
        budget_now = before["budget"]
        for item in wanted:
            pid = str(item["id"])
            record = records.get(pid)
            if not record:
                skipped.append(pid)
                continue
            if record.get("inMySquad"):
                skipped.append(record.get("name") or pid)
                continue
            terms = clean_terms(item)
            feas = record.get("feasibility") or {}
            kind = str(item.get("kind") or "").strip()
            if kind not in KINDS:
                kind = "free_in" if record.get("isFreeAgent") else "signing"
            fee = terms["fee"]
            if fee is None:
                fee = 0 if record.get("isFreeAgent") else _int(feas.get("estimatedFee") if feas.get("estimatedFee") is not None else record.get("value"))
            if kind == "loan_in":
                fee = 0 if terms["fee"] is None else fee
            rec = dict(record)
            if terms["overall"] is not None:
                rec["overall"] = terms["overall"]
                if _int(rec.get("potential")) < terms["overall"]:
                    rec["potential"] = terms["overall"]
            wage = terms["wage"] if terms["wage"] is not None else _int(record.get("wage"))
            meta = {"verdict": feas.get("verdict"), "estimatedFee": _int(feas.get("estimatedFee"))}
            contract = None
            if terms["years"] is not None:
                from . import realism

                contract = realism.season_start_year(edition) + terms["years"]
            player = overlay.add_player(sim, rec, team, kind, int(fee), meta, wage=wage, contract=contract)
            # Igual que el Editor con «Descontar del presupuesto»: el movimiento guarda lo que tocó.
            fee_delta = -int(fee) if adjust_budget and fee else 0
            wage_delta = -_int(player.get("wage")) if adjust_budget else 0
            budget = dict(sim.get("budget") or {})
            if fee_delta:
                if budget.get("maxTransfer") is None:
                    budget["maxTransfer"] = _int(budget_now.get("maxTransfer"))
                budget["maxTransfer"] = _int(budget["maxTransfer"]) + fee_delta
            if wage_delta:
                if budget.get("maxWage") is None:
                    budget["maxWage"] = _int(budget_now.get("maxWage"))
                budget["maxWage"] = _int(budget["maxWage"]) + wage_delta
                budget.pop("wageBudget", None)
                budget.pop("wageBudgetFromZero", None)
            sim["budget"] = budget
            if sim.get("movements"):
                sim["movements"][0]["budgetFee"] = fee_delta
                sim["movements"][0]["budgetWage"] = wage_delta
            players_out.append({
                "id": pid, "name": record.get("name"), "kind": kind, "fee": int(fee),
                "wage": _int(player.get("wage")), "overall": _int(rec.get("overall")),
                "datasetOverall": _int(record.get("overall")), "verdict": feas.get("verdict"),
                "age": _int(record.get("age")), "nationality": record.get("nationality"),
                "positions": record.get("positions"),
            })
        if not players_out:
            raise ValueError("Esos jugadores ya están en tu plantilla o no están en la base.")

        # La plantilla simulada pasa a ser la de la partida solo dentro de esta petición.
        memo = overlay._REQUEST_MEMO.get()
        memo[key] = sim
        after_real = data.club_realism(edition, team)
        after = {**_snapshot(after_real), "squad": _squad_summary(edition, team)}
    finally:
        overlay._REQUEST_MEMO.reset(memo_token)
        overlay.reset_active(token)

    return {
        "players": players_out,
        "skipped": skipped,
        "adjustBudget": bool(adjust_budget),
        "before": before,
        "after": after,
        "newlyBroken": _newly_broken(before, after),
        "fixed": _fixed(before, after),
    }


def _states(snapshot: dict) -> dict[str, dict]:
    return {r["id"]: r for r in snapshot["rules"]}


def _newly_broken(before: dict, after: dict) -> list[dict]:
    prev = _states(before)
    out = []
    for rid, rule in _states(after).items():
        state = (rule.get("status") or {}).get("state")
        old = ((prev.get(rid) or {}).get("status") or {}).get("state")
        if state == "bad" and old != "bad":
            out.append({"id": rid, "title": rule.get("title"), "text": (rule.get("status") or {}).get("text")})
    return out


def _fixed(before: dict, after: dict) -> list[dict]:
    now = _states(after)
    out = []
    for rid, rule in _states(before).items():
        if (rule.get("status") or {}).get("state") == "bad" and ((now.get(rid) or {}).get("status") or {}).get("state") != "bad":
            out.append({"id": rid, "title": rule.get("title"), "text": ((now.get(rid) or {}).get("status") or {}).get("text")})
    return out


def payload_signings(raw: Any) -> list[dict]:
    return [s for s in (raw or []) if isinstance(s, dict)]
