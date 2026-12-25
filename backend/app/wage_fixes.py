"""Correcciones de sueldo de la base de jugadores. Los CSV de `data/` no se tocan: se aplican al cargarlos.

Dos problemas conocidos:

* FIFA 17: los sueldos de la base raíz no salen de la fórmula del juego (Rubén Castro, 1.000 €).
  Los del dataset secundario sí, así que en esa edición mandan ellos (`WAGE_FROM_OTHER`).
* Clubes sin liga propia en el juego (Shakhtar, Olympiacos, los rusos en FIFA 19 y 20...): las dos
  fuentes les ponen 500-3.000 € a todos. Se recalculan con la fórmula del modo carrera:

      sueldo = base por media × (1 + edad %) × (1 + posición %) × factor del club

  Las tablas de edad, posición y media (FIFA 17 y 18) son las de `playerwages.ini` del juego. La
  curva de media de FIFA 19 y 20 y el factor de cada club están ajustados: la primera con los sueldos
  de las demás ligas de esas ediciones y el segundo con las plantillas de FIFA Index.

Solo cambia la base: las plantillas guardadas (`squad.json`) llevan su propio sueldo por jugador.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Ediciones en las que el sueldo del dataset secundario sustituye al de la base raíz.
WAGE_FROM_OTHER = frozenset({17})

# (media máxima, base). En FIFA 17 y 18 es por escalones; en FIFA 19 y 20, interpolada.
_BASE_STEPS = (
    (10, 20), (35, 40), (44, 45), (54, 50), (60, 60), (63, 80), (66, 120), (69, 250), (72, 300), (75, 420),
    (78, 500), (81, 600), (83, 650), (85, 850), (87, 1000), (90, 1300), (92, 1800), (95, 2000), (97, 3000), (100, 5000),
)
_BASE_CURVE = (
    (35, 40), (44, 45), (54, 52), (60, 68), (62, 79), (63, 85), (64, 97), (65, 111), (66, 126), (67, 149),
    (68, 174), (69, 205), (70, 242), (71, 279), (72, 315), (73, 355), (74, 386), (75, 417), (76, 438), (77, 468),
    (78, 500), (79, 552), (80, 583), (81, 626), (82, 677), (83, 741), (84, 817), (85, 886), (86, 967), (87, 1049),
    (88, 1250), (89, 1306), (90, 1355),
)
_STEP_EDITIONS = frozenset({17, 18})

# (edad máxima, % sobre la base).
_AGE_PCT = (
    (16, -60), (19, -35), (21, -10), (24, 0), (25, 10), (27, 15), (29, 20), (34, 15), (38, -15), (100, -20),
)
_POSITION_PCT = {
    "GK": -30,
    **dict.fromkeys(("CB", "LB", "RB", "LWB", "RWB", "CDM"), -10),
    **dict.fromkeys(("ST", "CF", "LW", "RW"), 10),
}

# Edición -> club (nombre de la base raíz) -> factor del club.
CLUB_FACTORS: dict[int, dict[str, float]] = {
    17: {"Olympiacos CFP": 59.5, "PAOK": 50.5, "Panathinaikos FC": 56.4, "Shakhtar Donetsk": 56.1},
    18: {
        "AEK Athens": 50.6, "Olympiacos CFP": 48.1, "PAOK": 50.6, "Panathinaikos FC": 50.0,
        "Shakhtar Donetsk": 44.0, "Sparta Praha": 48.0,
    },
    19: {
        "AEK Athens": 48.1, "Dinamo Zagreb": 41.5, "Dynamo Kyiv": 45.8, "Lokomotiv Moscow": 41.5,
        "Olympiacos CFP": 45.9, "PAOK": 48.0, "PFC CSKA Moscow": 35.4, "Panathinaikos FC": 47.0,
        "SK Slavia Praha": 37.9, "Shakhtar Donetsk": 41.7, "Sparta Praha": 45.6, "Spartak Moscow": 53.2,
        "Viktoria Plzeň": 41.1,
    },
    20: {
        "AEK Athens": 41.0, "Dinamo Zagreb": 41.7, "Dynamo Kyiv": 46.0, "Lokomotiv Moscow": 46.0,
        "Olympiacos CFP": 53.7, "PAOK": 57.7, "PFC CSKA Moscow": 36.2, "Panathinaikos FC": 37.6,
        "SK Slavia Praha": 41.7, "Shakhtar Donetsk": 41.7, "Sparta Praha": 45.8, "Spartak Moscow": 45.3,
        "Viktoria Plzeň": 46.0,
    },
}


def _by_step(values: np.ndarray, table: tuple) -> np.ndarray:
    limits = np.array([limit for limit, _ in table])
    amounts = np.array([amount for _, amount in table], dtype=float)
    return amounts[np.minimum(np.searchsorted(limits, values), len(limits) - 1)]


def game_wage(overall, age, positions, factor, edition: int) -> np.ndarray:
    """Sueldo semanal (€) según la fórmula del modo carrera, redondeado a miles (mínimo 500 €)."""
    overall = np.asarray(overall, dtype=float)
    if int(edition) in _STEP_EDITIONS:
        base = _by_step(overall, _BASE_STEPS)
    else:
        base = np.interp(overall, *zip(*_BASE_CURVE))
    age_pct = _by_step(np.asarray(age, dtype=float), _AGE_PCT)
    main_position = [str(p or "").split(",")[0].strip().upper() for p in positions]
    position_pct = np.array([_POSITION_PCT.get(p, 0) for p in main_position], dtype=float)
    wage = base * (1 + age_pct / 100) * (1 + position_pct / 100) * np.asarray(factor, dtype=float)
    return np.maximum(500, np.round(wage / 1000) * 1000)


def fix_club_wages(frame: pd.DataFrame, edition: int) -> pd.DataFrame:
    """Recalcula el sueldo de los clubes de `CLUB_FACTORS`. El resto de filas no cambia."""
    factors = CLUB_FACTORS.get(int(edition))
    needed = {"club", "overall", "age", "player_positions", "wage_eur"}
    if not factors or not needed <= set(frame.columns):
        return frame
    factor = frame["club"].astype(str).str.strip().map(factors)
    overall = pd.to_numeric(frame["overall"], errors="coerce")
    age = pd.to_numeric(frame["age"], errors="coerce")
    rows = factor.notna() & overall.notna() & age.notna()
    if not rows.any():
        return frame
    wages = pd.to_numeric(frame["wage_eur"], errors="coerce").astype("float64")
    wages[rows] = game_wage(overall[rows], age[rows], frame.loc[rows, "player_positions"], factor[rows], edition)
    frame["wage_eur"] = wages
    return frame
