"""Historias de carrera: escenarios seleccionables que cambian las reglas, el presupuesto y los
objetivos de la junta (por ejemplo cantera, veteranos o profunda deuda).

Cada historia define:
  - reglas propias (restricciones que se comprueban solas con el Editor),
  - objetivos de la junta propios, con progreso medido contra el inicio de la temporada,
  - un factor de presupuesto y, a veces, un ajuste de la exigencia en liga.
Todos los valores dependen de la dificultad (Baja / Media / Alta).
"""

from __future__ import annotations

from typing import Any

from .realism import contract_status

LV = ("low", "medium", "high")


def _p(low, medium, high) -> dict:
    return {"low": low, "medium": medium, "high": high}


def money(value: float) -> str:
    value = float(value or 0)
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:.1f}".replace(".", ",").rstrip("0").rstrip(",") + " M€"
    if abs(value) >= 1_000:
        return f"{value / 1_000:.0f} mil €"
    return f"{int(value)} €"


STORIES: dict[str, dict[str, Any]] = {
    "cantera": {
        "title": "La Fábrica",
        "tagline": "Un proyecto de cantera: los jóvenes primero, el dinero después.",
        "description": "El club apuesta por formar en casa. Se ficha poco y joven, y la junta mide cuántos canteranos llegan al primer equipo.",
        "budget": lambda lv: 0.9,
        "tier": 0,
        "rules": [
            {"id": "edad-max", "title": "Fichajes jóvenes", "kind": "arrival_age_max", "p": _p(25, 23, 21), "q": _p(3, 2, 1), "text": "Como mucho {q} fichaje(s) de más de {p} años"},
        ],
        "objectives": [
            {"category": "Desarrollo de cantera", "importance": "Crítico", "kind": "min_young", "p": _p(4, 5, 6), "text": "Tener al menos {p} sub-21 en la plantilla"},
            {"category": "Desarrollo de cantera", "importance": "Muy alto", "kind": "manual", "p": _p(2, 3, 4), "text": "Dar minutos regulares a {p} canteranos sub-21"},
            {"category": "Desarrollo de cantera", "importance": "Alto", "kind": "manual", "p": _p(1, 1, 2), "text": "Subir a {p} canterano(s) a rol Importante o superior"},
            {"category": "Finanzas", "importance": "Medio", "kind": "net_spend_cap", "p": _p(0.8, 0.6, 0.4), "text": "No gastar en fichajes más del {pct}% del presupuesto (neto)"},
        ],
    },
    "veteranos": {
        "title": "La Vieja Guardia",
        "tagline": "Último baile de un vestuario con experiencia.",
        "description": "El club confía en los veteranos. Se ficha experiencia, se limitan los canteranos y la junta pide resultados inmediatos.",
        "budget": lambda lv: 1.0,
        "tier": 0,
        "rules": [
            {"id": "edad-min", "title": "Fichas experiencia", "kind": "arrival_age_min", "p": _p(25, 28, 30), "q": _p(3, 2, 1), "text": "Como mucho {q} fichaje(s) de menos de {p} años"},
            {"id": "pocos-jovenes", "title": "Pocos sub-21", "kind": "max_young", "p": _p(5, 4, 3), "text": "Como mucho {p} sub-21 en la plantilla"},
        ],
        "objectives": [
            {"category": "Vestuario", "importance": "Crítico", "kind": "min_vets", "p": _p(5, 7, 9), "text": "Mantener al menos {p} jugadores de 30+ años en la plantilla"},
            {"category": "Vestuario", "importance": "Muy alto", "kind": "manual", "p": _p(3, 4, 5), "text": "Que {p} veteranos sean titulares habituales"},
            {"category": "Contratos", "importance": "Alto", "kind": "manual", "p": _p(1, 2, 3), "text": "Renovar a {p} veterano(s) clave antes de que acabe su contrato"},
            {"category": "Finanzas", "importance": "Medio", "kind": "wage_cap_growth", "p": _p(1.08, 1.04, 1.0), "text": "No subir la masa salarial más de un {growth}% respecto al inicio de temporada"},
        ],
    },
    "deuda": {
        "title": "Profunda deuda",
        "tagline": "El club está arruinado: equilibra las cuentas o desaparece.",
        "description": "El presupuesto se hunde. Solo se ficha con lo que se vende o por casi nada, y la junta exige recortar sueldos y generar ingresos.",
        "budget": lambda lv: {"low": 0.35, "medium": 0.2, "high": 0.1}[lv],
        "tier": -1,
        "rules": [
            {"id": "gasto-neto", "title": "Solo gastas lo que vendes", "kind": "net_spend_cap", "p": _p(0.15, 0.0, 0.0), "text": "Tu gasto neto en fichajes no supera el {pct}% del presupuesto (fichas con lo que vendes)"},
            {"id": "barato", "title": "Fichajes de saldo", "kind": "cheap_or_free", "p": _p(1.0, 0.9, 0.8), "q": _p(3, 2, 1), "text": "Como mucho {q} fichaje(s) que cuesten más del {pct}% de su precio de mercado (libres y cedidos no cuentan)"},
            {"id": "masa-salarial", "title": "Masa salarial congelada", "kind": "wage_cap_growth", "p": _p(1.05, 1.02, 1.0), "text": "La masa salarial no sube más de un {growth}% respecto al inicio de temporada (fichajes y salidas)"},
        ],
        "objectives": [
            {"category": "Finanzas", "importance": "Crítico", "kind": "wage_cut", "p": _p(0.08, 0.15, 0.25), "text": "Reducir la masa salarial semanal un {pct}% (de {bill})"},
            {"category": "Finanzas", "importance": "Muy alto", "kind": "income_min", "p": _p(0.05, 0.10, 0.15), "text": "Ingresar al menos {amount} con ventas de jugadores"},
            {"category": "Finanzas", "importance": "Alto", "kind": "manual", "p": _p(1, 1, 1), "text": "No pedir fondos: todo fichaje se paga con ventas o con el presupuesto reducido"},
        ],
    },
    "millonario": {
        "title": "Nuevo rico",
        "tagline": "Un fondo inversor compra el club: ahora hay que gastar bien y ganar.",
        "description": "El presupuesto se triplica, pero la junta exige fichar estrellas y subir el nivel. Se compra talento en su punto, no veteranos.",
        "budget": lambda lv: 3.0,
        "tier": 1,
        "rules": [
            {"id": "sin-veteranos", "title": "Proyecto de futuro", "kind": "arrival_age_max", "p": _p(33, 30, 28), "q": _p(2, 1, 1), "text": "Como mucho {q} fichaje(s) de más de {p} años"},
            {"id": "sin-ahorro", "title": "El dinero se invierte", "kind": "net_spend_cap", "p": _p(1.6, 1.3, 1.1), "text": "Tu gasto neto no supera el {pct}% del presupuesto (el fondo no regala más)"},
        ],
        "objectives": [
            {"category": "Proyecto", "importance": "Crítico", "kind": "rep_arrivals_min", "p": _p(1, 2, 3), "text": "Fichar a {p} jugador(es) de reputación internacional 3★ o más"},
            {"category": "Proyecto", "importance": "Muy alto", "kind": "arrivals_min", "p": _p(2, 3, 4), "text": "Incorporar al menos {p} refuerzos esta temporada"},
            {"category": "Exposición de marca", "importance": "Alto", "kind": "manual", "p": _p(1, 1, 2), "text": "Clasificarse para competición europea y alcanzar {p} final(es) o semifinal(es)"},
        ],
    },
    "reconstruccion": {
        "title": "Reconstrucción",
        "tagline": "Fin de ciclo: rejuvenecer la plantilla sin hundir al equipo.",
        "description": "Hay que vender a los mayores con sueldo alto y apostar por jóvenes con proyección. La junta mide la edad media y la masa salarial.",
        "budget": lambda lv: 0.9,
        "tier": 0,
        "rules": [
            {"id": "edad-max", "title": "Fichajes jóvenes", "kind": "arrival_age_max", "p": _p(28, 25, 23), "q": _p(3, 2, 1), "text": "Como mucho {q} fichaje(s) de más de {p} años"},
            {"id": "gasto-neto", "title": "Vender para comprar", "kind": "net_spend_cap", "p": _p(0.8, 0.5, 0.3), "text": "Tu gasto neto no supera el {pct}% del presupuesto"},
        ],
        "objectives": [
            {"category": "Plantilla", "importance": "Crítico", "kind": "avg_age_drop", "p": _p(0.3, 0.6, 1.0), "text": "Bajar la edad media de la plantilla {p} años (de {age_start})"},
            {"category": "Plantilla", "importance": "Muy alto", "kind": "young_arrivals_min", "p": _p(1, 2, 3), "text": "Fichar al menos {p} sub-23 con proyección"},
            {"category": "Finanzas", "importance": "Alto", "kind": "wage_cut", "p": _p(0.05, 0.10, 0.15), "text": "Reducir la masa salarial un {pct}% vendiendo a los veteranos"},
        ],
    },
    "nacional": {
        "title": "Orgullo local",
        "tagline": "El club solo se entiende con los suyos.",
        "description": "Se protege la identidad nacional del vestuario. Los fichajes extranjeros son la excepción y la junta quiere reforzar la base propia.",
        "budget": lambda lv: 1.0,
        "tier": 0,
        "needs_nation": True,
        "rules": [
            {"id": "extranjeros", "title": "Pocos extranjeros", "kind": "foreign_arrivals_max", "p": _p(3, 2, 1), "text": "Como mucho {p} fichaje(s) que no sea(n) de {nation}"},
            {"id": "base-nacional", "title": "Base nacional", "kind": "nat_share_min", "p": "share", "text": "Al menos el {pct}% de la plantilla es de {nation}"},
        ],
        "objectives": [
            {"category": "Identidad", "importance": "Crítico", "kind": "nat_share_min", "p": "share_up", "text": "Que al menos el {pct}% de la plantilla sea de {nation}"},
            {"category": "Identidad", "importance": "Muy alto", "kind": "manual", "p": _p(2, 3, 4), "text": "Dar minutos regulares a {p} jugadores de {nation} sub-23"},
            {"category": "Exposición de marca", "importance": "Medio", "kind": "manual", "p": _p(1, 1, 1), "text": "Fichar a un jugador de {nation} de reputación internacional 3★ o más"},
        ],
    },
    "moneyball": {
        "title": "Moneyball",
        "tagline": "Sin dinero y con ojo: ficha barato y revende caro.",
        "description": "El presupuesto es corto. Se ficha libres, cedidos o contratos que expiran, y la junta mide cuánto valor gana la plantilla.",
        "budget": lambda lv: 0.6,
        "tier": 0,
        "rules": [
            {"id": "barato", "title": "Mercado de oportunidades", "kind": "cheap_or_free", "p": _p(1.1, 1.0, 0.9), "q": _p(3, 2, 1), "text": "Como mucho {q} fichaje(s) que cuesten más del {pct}% de su precio de mercado (libres y cedidos no cuentan)"},
            {"id": "gasto-neto", "title": "Gasto contenido", "kind": "net_spend_cap", "p": _p(0.6, 0.4, 0.2), "text": "Tu gasto neto no supera el {pct}% del presupuesto"},
        ],
        "objectives": [
            {"category": "Finanzas", "importance": "Crítico", "kind": "value_growth", "p": _p(0.05, 0.10, 0.15), "text": "Aumentar el valor de la plantilla un {pct}%"},
            {"category": "Finanzas", "importance": "Muy alto", "kind": "income_min", "p": _p(0.04, 0.08, 0.12), "text": "Ingresar al menos {amount} revendiendo jugadores"},
            {"category": "Plantilla", "importance": "Medio", "kind": "manual", "p": _p(1, 2, 3), "text": "Descubrir a {p} jugador(es) que valgan el doble de lo pagado"},
        ],
    },
}


def catalog_basics() -> list[dict]:
    return [{"id": sid, "title": s["title"], "tagline": s["tagline"], "description": s["description"]} for sid, s in STORIES.items()]


def tier_shift(story_id: str | None) -> int:
    return int(STORIES.get(story_id or "", {}).get("tier", 0))


def budget_factor(story_id: str | None, level: str) -> float:
    story = STORIES.get(story_id or "")
    if not story:
        return 1.0
    return float(story["budget"](level if level in LV else "low"))


def story_level(global_level: str) -> str:
    return global_level if global_level in LV else "low"


# --------------------------------------------------------------------------------------
# Valores y comprobaciones
# --------------------------------------------------------------------------------------

def snapshot(players: list[dict]) -> dict:
    ages = [int(x.get("age") or 0) for x in players if x.get("age")]
    return {
        "wageBill": sum(int(x.get("wage") or 0) for x in players),
        "avgAge": round(sum(ages) / len(ages), 2) if ages else 0,
        "totalValue": sum(int(x.get("value") or 0) for x in players),
        "size": len(players),
        "young": sum(1 for x in players if 0 < int(x.get("age") or 0) <= 21),
        "vets": sum(1 for x in players if int(x.get("age") or 0) >= 30),
        # Sueldo de cada jugador al empezar la temporada: permite corregir la referencia si
        # luego ajustas sueldos en el Editor (los del juego base no suelen ser fiables).
        "wages": {str(x.get("id")): int(x.get("wage") or 0) for x in players if x.get("id")},
    }


def start_with_current_wages(start: dict, squad: list[dict], arrival_ids: set[str], departures: list[dict], base_by_id: dict) -> dict:
    """Referencia de inicio de temporada con los sueldos actuales de quienes ya estaban.

    Los sueldos de un jugador que ya estaba en la plantilla solo cambian dentro de la temporada
    si los corriges en el Editor, así que esa corrección también vale para la referencia. Así
    «no subir la masa salarial» compara lo mismo con lo mismo y solo cuentan fichajes y salidas.
    """
    start = dict(start)
    wages = dict(start.get("wages") or {})
    stayed = {str(x.get("id")): int(x.get("wage") or 0) for x in squad if str(x.get("id")) not in arrival_ids}
    if wages:
        wages.update({pid: w for pid, w in stayed.items() if pid in wages})
    else:
        # Partidas antiguas sin sueldos por jugador: se reconstruye con la plantilla actual
        # (sin los fichajes) más las salidas de la temporada.
        wages = dict(stayed)
        for m in departures:
            pid = str(m.get("id") or "")
            if pid and pid not in wages and pid not in arrival_ids:  # llegó y se fue esta temporada: no estaba al inicio
                wages[pid] = int(m.get("wage") or (base_by_id.get(pid) or {}).get("wage") or 0)
    start["wages"] = wages
    start["wageBill"] = sum(wages.values())
    return start


def resolve_p(item: dict, level: str, env: dict) -> Any:
    p = item["p"]
    if p == "share":
        return max(0.35, round(env["share0"] - {"low": 0.1, "medium": 0.05, "high": 0.0}[level], 2))
    if p == "share_up":
        return min(0.95, round(env["share0"] + {"low": 0.0, "medium": 0.04, "high": 0.08}[level], 2))
    return p[level]


def resolve_q(item: dict, level: str):
    """Cuántos fichajes pueden saltarse el límite (retos con un número concreto, no excluyentes)."""
    q = item.get("q")
    return q[level] if isinstance(q, dict) else None


def _format(item: dict, p: Any, env: dict, q: Any = None) -> str:
    start = env["start"]
    values = {
        "q": q if q is not None else "",
        "p": (f"{p:g}".replace(".", ",") if isinstance(p, float) else p),
        "pct": int(round(float(p) * 100)) if isinstance(p, (int, float)) else "",
        "amount": money((p if isinstance(p, (int, float)) else 0) * start["totalValue"]),
        "bill": money(start["wageBill"]),
        "age_start": f"{start['avgAge']:.1f}".replace(".", ","),
        "nation": env.get("top_nat") or "tu país",
    }
    if isinstance(p, (int, float)):
        values["growth"] = int(round((float(p) - 1) * 100))
    return item["text"].format(**values)


def check(item: dict, p: Any, env: dict, q: Any = None) -> tuple[bool | None, str]:
    """Devuelve (cumplido, detalle). None = a criterio del jugador."""
    kind = item["kind"]
    squad = env["squad"]
    start = env["start"]
    arrivals = env["arrival_players"]
    spent, earned, budget_start = env["spent"], env["earned"], env["budget_start"]

    age = lambda x: int(x.get("age") or 0)  # noqa: E731

    if kind == "manual":
        return None, "A tu criterio: no puede comprobarse sola"

    allowed = int(q or 0)

    if kind == "arrival_age_max":
        bad = [x for x in arrivals if age(x) > p]
        names = ": " + ", ".join(f"{x['name']} ({age(x)})" for x in bad) if bad else ""
        return len(bad) <= allowed, f"{len(bad)} fichaje(s) de más de {p} años (máximo {allowed}){names}"

    if kind == "arrival_age_min":
        bad = [x for x in arrivals if age(x) < p]
        names = ": " + ", ".join(f"{x['name']} ({age(x)})" for x in bad) if bad else ""
        return len(bad) <= allowed, f"{len(bad)} fichaje(s) de menos de {p} años (máximo {allowed}){names}"

    if kind == "net_spend_cap":
        net = spent - earned
        cap = p * budget_start
        return net <= cap, f"Gasto neto {money(net)} (límite {money(cap)})"

    if kind == "cheap_or_free":
        bad = []
        for m in env["arrivals"]:
            player = next((x for x in arrivals if str(x.get("id")) == str(m.get("id"))), None)
            if not player or m["kind"] in ("free_in", "loan_in"):
                continue
            # Precio de mercado = el que estima el Mercado de la app: su valor, o el 60% si está
            # en el último año de contrato. En los FIFA 15-20 la IA casi nunca vende por debajo.
            market = int(m.get("estimatedFee") or 0)
            if not market:
                status = contract_status(player, env.get("edition", 0))
                last_year = bool(status and status["yearsLeft"] <= 1)
                market = int(int(player.get("value") or 0) * (0.6 if last_year else 1.0))
            fee = int(m.get("fee") or 0)
            if market and fee > p * market:
                bad.append(f"{m['name']} ({int(round(fee / market * 100))}%)")
        names = ": " + ", ".join(bad) if bad else ""
        return len(bad) <= allowed, f"{len(bad)} fichaje(s) por encima del {int(round(p * 100))}% de su precio de mercado (máximo {allowed}){names}"

    if kind == "min_young":
        n = sum(1 for x in squad if 0 < age(x) <= 21)
        return n >= p, f"{n} sub-21 (mínimo {p})"

    if kind == "max_young":
        n = sum(1 for x in squad if 0 < age(x) <= 21)
        began = int(start.get("young") or 0)
        limit = max(p, began)
        note = f": empezaste la temporada con {began}, así que no se te exige bajar de ahí" if limit > p else ""
        return n <= limit, f"{n} sub-21 (máximo {limit}{note})"

    if kind == "min_vets":
        n = sum(1 for x in squad if age(x) >= 30)
        return n >= p, f"{n} jugadores de 30+ (mínimo {p})"

    if kind == "wage_cap_growth":
        bill = sum(int(x.get("wage") or 0) for x in squad)
        base = int(start["wageBill"] or 0)
        limit = base * p
        change = (bill / base - 1) * 100 if base else 0
        sign = "+" if change >= 0 else ""
        return bill <= limit, f"Masa salarial {money(bill)}/sem: {sign}{change:.0f}% desde el inicio ({money(base)}); límite {money(limit)}"

    if kind == "wage_cut":
        bill = sum(int(x.get("wage") or 0) for x in squad)
        target = start["wageBill"] * (1 - p)
        done = bill <= target
        cut = (1 - bill / start["wageBill"]) * 100 if start["wageBill"] else 0
        return done, f"Masa salarial {money(bill)}/sem · recorte actual {cut:.0f}% (objetivo {int(round(p * 100))}%)"

    if kind == "income_min":
        target = p * start["totalValue"]
        return earned >= target, f"Ingresado {money(earned)} de {money(target)}"

    if kind == "rep_arrivals_min":
        n = sum(1 for x in arrivals if int(x.get("reputation") or 1) >= 3)
        return n >= p, f"{n} de {p} fichajes de 3★ o más"

    if kind == "arrivals_min":
        n = len(env["arrivals"])
        return n >= p, f"{n} de {p} refuerzos"

    if kind == "young_arrivals_min":
        n = sum(1 for x in arrivals if 0 < age(x) <= 23)
        return n >= p, f"{n} de {p} fichajes sub-23"

    if kind == "avg_age_drop":
        ages = [age(x) for x in squad if age(x)]
        avg = sum(ages) / len(ages) if ages else 0
        target = start["avgAge"] - p
        return avg <= target, f"Edad media {avg:.1f} (objetivo {target:.1f})".replace(".", ",")

    if kind == "nat_share_min":
        nat = env.get("top_nat")
        n = sum(1 for x in squad if str(x.get("nationality") or "").strip() == nat)
        share = n / len(squad) if squad else 0
        return share >= p, f"{nat}: {int(share * 100)}% (mínimo {int(round(p * 100))}%)"

    if kind == "foreign_arrivals_max":
        nat = env.get("top_nat")
        bad = [x for x in arrivals if str(x.get("nationality") or "").strip() != nat]
        return len(bad) <= p, f"{len(bad)} fichaje(s) de fuera (máximo {p})"

    if kind == "value_growth":
        value = sum(int(x.get("value") or 0) for x in squad)
        target = start["totalValue"] * (1 + p)
        return value >= target, f"Valor de la plantilla {money(value)} (objetivo {money(target)})"

    return None, ""


def measures(item: dict, p: Any, env: dict, q: Any = None) -> list[dict]:
    """Valor actual frente al límite de un reto de historia (para «Retos en peligro» del Editor).

    Cada medida: {label, current, limit, kind ("max" = no pasar de, "min" = llegar a), unit}.
    Lista vacía si el reto no se puede medir con un número.
    """
    kind = item.get("kind")
    if kind == "manual" or p is None:
        return []
    squad = env["squad"]
    start = env["start"]
    arrivals = env["arrival_players"]
    spent, earned, budget_start = env["spent"], env["earned"], env["budget_start"]
    age = lambda x: int(x.get("age") or 0)  # noqa: E731
    allowed = int(q or 0)

    def m(label, current, limit, sense, unit="count"):
        return [{"label": label, "current": current, "limit": limit, "kind": sense, "unit": unit}]

    try:
        if kind == "arrival_age_max":
            return m(f"Fichajes de más de {p} años", sum(1 for x in arrivals if age(x) > p), allowed, "max")
        if kind == "arrival_age_min":
            return m(f"Fichajes de menos de {p} años", sum(1 for x in arrivals if age(x) < p), allowed, "max")
        if kind == "net_spend_cap":
            return m("Gasto neto", spent - earned, int(p * budget_start), "max", "money")
        if kind == "min_young":
            return m("Sub-21 en plantilla", sum(1 for x in squad if 0 < age(x) <= 21), p, "min")
        if kind == "max_young":
            n = sum(1 for x in squad if 0 < age(x) <= 21)
            return m("Sub-21 en plantilla", n, max(p, int(start.get("young") or 0)), "max")
        if kind == "min_vets":
            return m("Jugadores de 30+", sum(1 for x in squad if age(x) >= 30), p, "min")
        if kind == "wage_cap_growth":
            bill = sum(int(x.get("wage") or 0) for x in squad)
            return m("Masa salarial (€/sem)", bill, int(int(start["wageBill"] or 0) * p), "max", "money")
        if kind == "wage_cut":
            bill = sum(int(x.get("wage") or 0) for x in squad)
            return m("Masa salarial (€/sem)", bill, int(start["wageBill"] * (1 - p)), "max", "money")
        if kind == "income_min":
            return m("Ingresos por ventas", earned, int(p * start["totalValue"]), "min", "money")
        if kind == "rep_arrivals_min":
            return m("Fichajes de 3★ o más", sum(1 for x in arrivals if int(x.get("reputation") or 1) >= 3), p, "min")
        if kind == "arrivals_min":
            return m("Refuerzos", len(env["arrivals"]), p, "min")
        if kind == "young_arrivals_min":
            return m("Fichajes sub-23", sum(1 for x in arrivals if 0 < age(x) <= 23), p, "min")
        if kind == "avg_age_drop":
            ages = [age(x) for x in squad if age(x)]
            avg = round(sum(ages) / len(ages), 1) if ages else 0
            return m("Edad media", avg, round(start["avgAge"] - p, 1), "max", "decimal")
        if kind == "nat_share_min":
            nat = env.get("top_nat")
            n = sum(1 for x in squad if str(x.get("nationality") or "").strip() == nat)
            return m(f"Jugadores de {nat}", round(n / len(squad), 3) if squad else 0, p, "min", "pct")
        if kind == "foreign_arrivals_max":
            nat = env.get("top_nat")
            return m("Fichajes de fuera", sum(1 for x in arrivals if str(x.get("nationality") or "").strip() != nat), p, "max")
        if kind == "value_growth":
            value = sum(int(x.get("value") or 0) for x in squad)
            return m("Valor de la plantilla", value, int(start["totalValue"] * (1 + p)), "min", "money")
        if kind == "cheap_or_free":
            _, text = check(item, p, env, q)  # «N fichaje(s) por encima del …»
            return m("Fichajes caros", int(text.split()[0]), allowed, "max")
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return []
    return []


# --------------------------------------------------------------------------------------
# Salida para el motor de reglas y la junta
# --------------------------------------------------------------------------------------

def story_applies(story_id: str, env: dict) -> tuple[bool, str]:
    story = STORIES[story_id]
    if story.get("needs_nation") and env["share0"] < 0.4:
        return False, "Tu club no tiene una base nacional clara (40% o más de un país): esta historia no encaja."
    return True, ""


def build_rules(story_id: str, env: dict) -> list[dict]:
    story = STORIES[story_id]
    applies, why = story_applies(story_id, env)
    rules = []
    for item in story["rules"]:
        levels = {}
        for lv in LV:
            p = resolve_p(item, lv, env) if applies else None
            q = resolve_q(item, lv)
            levels[lv] = {"value": p, "q": q, "text": _format(item, p, env, q) if applies else why}
        rules.append(
            {
                "id": f"story-{item['id']}",
                "title": item["title"],
                "summary": f"Historia «{story['title']}».",
                "levels": levels,
                "kind": "manual" if item["kind"] == "manual" else "auto",
                "applies": applies,
                "why": why,
                "story": True,
                "item": item,
            }
        )
    return rules


def build_mix_rules(env: dict) -> list[dict]:
    """Historia «Personalizado»: todos los retos de todas las historias, para elegir uno a uno."""
    rules = []
    for story_id, story in STORIES.items():
        for rule in build_rules(story_id, env):
            rule["id"] = f"mix-{story_id}-{rule['item']['id']}"
            rule["summary"] = f"Reto de la historia «{story['title']}»."
            rule["storyTitle"] = story["title"]
            rule["optIn"] = True
            rules.append(rule)
    return rules


def editable(rule: dict, env: dict):
    """Campo editable de un reto de historia: su cantidad «p» (número o porcentaje)."""
    item = rule.get("item") or {}
    if item.get("kind") == "manual":
        return None
    sample = rule["levels"]["medium"]["value"]
    if not isinstance(sample, (int, float)):
        return None
    if "{growth}" in item["text"]:
        field = {"key": "growth", "label": "Subida máxima de la masa salarial", "unit": "%", "min": 0, "max": 50, "step": 1}
        current = {lv: {"growth": int(round((float(rule["levels"][lv]["value"]) - 1) * 100))} for lv in LV}
        return [field], current, lambda v: {"value": 1 + v["growth"] / 100, "text": _format(item, 1 + v["growth"] / 100, env)}
    as_pct = "{pct}" in item["text"]
    has_q = isinstance(item.get("q"), dict)
    if as_pct:
        field = {"key": "pct", "label": "Porcentaje" if has_q else "Cantidad", "unit": "%", "min": 0, "max": 300, "step": 1}
        current = {lv: {"pct": int(round(float(rule["levels"][lv]["value"]) * 100))} for lv in LV}
    else:
        age_text = "años" in item["text"]
        field = {"key": "p", "label": "Edad límite" if has_q and age_text else "Cantidad", "unit": "años" if age_text else "", "min": 0, "max": 60, "step": 1}
        current = {lv: {"p": rule["levels"][lv]["value"]} for lv in LV}
    fields = [field]
    if has_q:
        fields.append({"key": "q", "label": "Fichajes que pueden saltárselo", "unit": "", "min": 0, "max": 20, "step": 1})
        for lv in LV:
            current[lv]["q"] = rule["levels"][lv]["q"]

    def make(v):
        p = v["pct"] / 100 if as_pct else int(v["p"])
        q = int(v["q"]) if has_q else None
        return {"value": p, "q": q, "text": _format(item, p, env, q)}

    return fields, current, make


def evaluate_story_rule(rule: dict, level: str, env: dict) -> dict:
    p = rule["levels"][level]["value"]
    done, text = check(rule["item"], p, env, rule["levels"][level].get("q"))
    if done is None:
        return {"state": "manual", "text": text, "details": []}
    return {"state": "ok" if done else "bad", "text": text, "details": []}


def build_objectives(story_id: str, level: str, env: dict) -> list[dict]:
    story = STORIES[story_id]
    applies, _ = story_applies(story_id, env)
    if not applies:
        return []
    items = []
    for item in story["objectives"]:
        p = resolve_p(item, level, env)
        done, detail = check(item, p, env)
        state = "manual" if done is None else "done" if done else "pending"
        items.append(
            {
                "category": item["category"],
                "text": _format(item, p, env),
                "importance": item["importance"],
                "story": True,
                "progress": {"state": state, "text": "" if state == "manual" else detail},
                "measures": measures(item, p, env),
            }
        )
    return items


def preview(story_id: str, level: str, env: dict) -> dict:
    story = STORIES[story_id]
    applies, why = story_applies(story_id, env)
    if not applies:
        return {"applies": False, "why": why, "budgetFactor": 1.0, "rules": [], "objectives": []}
    return {
        "applies": True,
        "why": "",
        "budgetFactor": budget_factor(story_id, level),
        "rules": [_format(item, resolve_p(item, level, env), env, resolve_q(item, level)) for item in story["rules"]],
        "objectives": [_format(item, resolve_p(item, level, env), env) for item in story["objectives"]],
    }
