"""Mercado que evoluciona con la partida.

La base de datos de cada edición es una foto del inicio de la temporada. Si tu partida avanza
(mercado de invierno, temporadas siguientes), los jugadores de los demás clubes también deberían
cumplir años, progresar o decaer y cambiar de valor. Aquí se calcula esa evolución sobre una
copia del DataFrame de la edición, sin tocar la base raíz.

* Unidad: media temporada («paso»). Pasos = temporadas avanzadas × 2 + 1 si el invierno está abierto.
* Cada temporada completa: progresión según edad y potencial (misma escala que
  overlay._progression), potencial que baja a partir de los 27 y valor, sueldo y cláusula
  reescalados con las fórmulas de data._estimate_value y data._estimate_wage.
* Invierno: la mitad (truncada) de la progresión de la temporada en curso.
* Edad: desde la fecha de nacimiento, a 1 de agosto (verano) o a 1 de enero (invierno); ver ages.py.
  Sin fecha de nacimiento, +1 año por temporada completa.
* Contratos vencidos: se supone que el jugador renovó (de 0 a 2 años más).

Es determinista: cada jugador usa un número pseudoaleatorio derivado de su sofifa_id y del paso,
así que el mismo jugador evoluciona igual en cada petición y en cada pantalla.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import player_columns
from . import ages

# Rango de progresión por edad (mismo que overlay._progression): (edad máxima, mínimo, máximo).
_AGE_BUCKETS = [(20, 2, 6), (23, 1, 4), (26, 0, 2), (29, -1, 1), (31, -2, 0), (33, -3, -1), (200, -5, -2)]

# Columna con la parte de progresión de invierno ya aplicada en la temporada en curso: al
# fichar a un jugador en invierno se guarda como winterDelta para no contarla dos veces.
WINTER_DELTA_COLUMN = "_winter_delta"


def _unit(ids: np.ndarray, step: int, salt: int) -> np.ndarray:
    """Número en [0, 1) estable para cada id, paso y uso."""
    x = np.sin(ids * 12.9898 + step * 78.233 + salt * 37.719) * 43758.5453
    return x - np.floor(x)


def _delta(age: np.ndarray, ovr: np.ndarray, pot: np.ndarray, u: np.ndarray) -> np.ndarray:
    lo = np.select([age <= a for a, _, _ in _AGE_BUCKETS], [l for _, l, _ in _AGE_BUCKETS], default=-5)
    hi = np.select([age <= a for a, _, _ in _AGE_BUCKETS], [h for _, _, h in _AGE_BUCKETS], default=-2)
    delta = lo + np.floor(u * (hi - lo + 1))
    gap = np.maximum(0, pot - ovr)
    return np.where(delta > 0, np.minimum(delta, gap), delta)


def estimate_value(ovr: np.ndarray, age: np.ndarray, pot: np.ndarray) -> np.ndarray:
    """Versión vectorizada de data._estimate_value."""
    val = np.select(
        [ovr < 50, ovr < 60, ovr < 70, ovr < 80, ovr < 90],
        [
            30000 + (ovr - 40) * 2000,
            50000 + (ovr - 50) * 15000,
            200000 + (ovr - 60) * 80000,
            1000000 + (ovr - 70) * 500000,
            6000000 + (ovr - 80) * 4000000,
        ],
        default=46000000 + (ovr - 90) * 12000000,
    )
    age_mult = np.select([age < 20, age < 24, age < 28, age < 32, age < 35], [1.2, 1.3, 1.1, 0.8, 0.5], default=0.2)
    pot_mult = 1.0 + np.maximum(0, pot - ovr) * 0.08
    return np.maximum(1.0, val * age_mult * pot_mult)


def estimate_wage(ovr: np.ndarray, value: np.ndarray) -> np.ndarray:
    """Versión vectorizada de data._estimate_wage."""
    base = np.select(
        [ovr < 50, ovr < 60, ovr < 70, ovr < 80, ovr < 90],
        [
            500 + (ovr - 40) * 50,
            1000 + (ovr - 50) * 200,
            3000 + (ovr - 60) * 700,
            10000 + (ovr - 70) * 3000,
            40000 + (ovr - 80) * 15000,
        ],
        default=190000 + (ovr - 90) * 45000,
    )
    return np.maximum(1.0, base + value * 0.001)


def evolve(frame: pd.DataFrame, steps: int, first_start_year: int) -> pd.DataFrame:
    """Copia del DataFrame con `steps` medias temporadas de evolución aplicadas."""
    out = frame.copy()
    out[WINTER_DELTA_COLUMN] = 0
    if steps <= 0 or out.empty:
        return out
    cols = player_columns()
    id_col, ovr_col, pot_col, age_col = cols["id"], cols["overall"], cols["potential"], cols["age"]
    value_col, wage_col, contract_col = cols["value"], cols["wage"], cols["contract"]
    clause_col = cols.get("releaseClause")

    ids = pd.to_numeric(out[id_col], errors="coerce").fillna(0).to_numpy(dtype=float)
    ovr0 = pd.to_numeric(out[ovr_col], errors="coerce").to_numpy(dtype=float)
    pot0 = pd.to_numeric(out[pot_col], errors="coerce").to_numpy(dtype=float)
    age0 = pd.to_numeric(out[age_col], errors="coerce").to_numpy(dtype=float)
    valid = ~(np.isnan(ovr0) | np.isnan(age0))
    ovr0 = np.where(valid, ovr0, 60)
    age0 = np.where(valid, age0, 25)
    pot0 = np.where(np.isnan(pot0), ovr0, np.maximum(pot0, ovr0))
    ovr, pot, age = ovr0.copy(), pot0.copy(), age0.copy()
    dob = out["dob"] if "dob" in out.columns else pd.Series(np.nan, index=out.index)

    def age_at(step: int, fallback: np.ndarray) -> np.ndarray:
        derived = ages.ages_on(dob, ages.reference_for_step(first_start_year, step))
        return np.where(valid & ~np.isnan(derived), derived, fallback)

    full, half = divmod(int(steps), 2)
    for season in range(full):
        ovr = np.clip(ovr + _delta(age, ovr, pot, _unit(ids, season, 1)), 40, 99)
        age = age_at((season + 1) * 2, age + 1)
        u = _unit(ids, season, 2)
        young_pot = pot + np.where(u < 0.2, -1, np.where(u > 0.8, 1, 0))
        old_pot = pot - np.where(age < 30, 1, 2)
        pot = np.maximum(ovr, np.where(age >= 27, old_pot, young_pot))
    winter_delta = np.zeros_like(ovr)
    if half:
        winter_delta = np.trunc(_delta(age, ovr, pot, _unit(ids, full, 1)) / 2)
        new_ovr = np.clip(ovr + winter_delta, 40, 99)
        winter_delta = new_ovr - ovr
        ovr = new_ovr
        pot = np.maximum(pot, ovr)
        age = age_at(steps, age)  # a 1 de enero: los nacidos de agosto a diciembre ya cumplieron

    value_ratio = estimate_value(ovr, age, pot) / estimate_value(ovr0, age0, pot0)
    value_ratio = np.where(valid, value_ratio, 1.0)
    old_value = pd.to_numeric(out[value_col], errors="coerce").to_numpy(dtype=float)
    new_value = np.round(old_value * value_ratio / 1000) * 1000
    old_wage = pd.to_numeric(out[wage_col], errors="coerce").to_numpy(dtype=float)
    base_value = np.where(np.isnan(old_value), estimate_value(ovr0, age0, pot0), old_value)
    wage_ratio = estimate_wage(ovr, base_value * value_ratio) / estimate_wage(ovr0, base_value)
    wage_ratio = np.where(valid, wage_ratio, 1.0)

    out[ovr_col] = np.where(valid, ovr, out[ovr_col])
    out[pot_col] = np.where(valid, pot, out[pot_col])
    out[age_col] = np.where(valid, age, out[age_col])
    out[value_col] = new_value
    out[wage_col] = np.round(old_wage * wage_ratio / 100) * 100
    if clause_col and clause_col in out.columns:
        clause = pd.to_numeric(out[clause_col], errors="coerce").to_numpy(dtype=float)
        out[clause_col] = np.round(clause * value_ratio / 1000) * 1000
    out[WINTER_DELTA_COLUMN] = np.where(valid, winter_delta, 0).astype(int)

    if full and contract_col in out.columns:
        # Contratos que ya habrían vencido: el jugador renovó con su club (0-2 años más).
        season_end = first_start_year + full + 1
        contract = pd.to_numeric(out[contract_col], errors="coerce")
        renewed = season_end + np.floor(_unit(ids, 99, 3) * 3)
        expired = contract.notna() & (contract < season_end)
        out[contract_col] = np.where(expired, renewed, contract)
    for col in (ovr_col, pot_col, age_col):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out
