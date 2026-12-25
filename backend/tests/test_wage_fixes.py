"""Pruebas de las correcciones de sueldo de la base (FIFA 17 y clubes con sueldos absurdos).

Uso: python -m backend.tests.test_wage_fixes
"""

from __future__ import annotations

import pandas as pd

from backend.app import data, dataset_extra
from backend.app.wage_fixes import CLUB_FACTORS, fix_club_wages, game_wage


def _wage(edition: int, player_id: int) -> int:
    return data._player_records_for_ids(edition, {str(player_id)}, steps=0)[str(player_id)]["wage"]


def test_game_wage() -> None:
    # Taison y Srna (Shakhtar, FIFA 17): 44.000 y 35.000 € en FIFA Index.
    assert game_wage([81, 81], [28, 34], ["LW, LM", "RB"], [56.1, 56.1], 17).tolist() == [44000, 35000]
    assert game_wage([50], [17], ["GK"], [10], 18).tolist() == [500]  # nunca por debajo de 500 €


def test_only_listed_clubs_change() -> None:
    frame = pd.DataFrame({
        "club": ["Shakhtar Donetsk", "Real Madrid"], "overall": [80, 80], "age": [27, 27],
        "player_positions": ["CM", "CM"], "wage_eur": [2000, 90000],
    })
    assert fix_club_wages(frame.copy(), 17)["wage_eur"].tolist() == [39000, 90000]
    assert fix_club_wages(frame.copy(), 16)["wage_eur"].tolist() == [2000, 90000]


def test_fifa17_uses_other_source() -> None:
    assert _wage(17, 193783) == 40000  # Fontanello (Ural): la base raíz decía 5.000 €
    assert _wage(17, 158023) == 575000  # Messi: decía 340.000 €


def test_every_listed_club_exists() -> None:
    for edition, factors in CLUB_FACTORS.items():
        frame = data.load_players_frame(edition)
        for club in factors:
            rows = frame[frame["club"] == club]
            assert len(rows) >= 15, (edition, club)
            assert rows["wage_eur"].max() > 10000, (edition, club)


if __name__ == "__main__":
    dataset_extra.clear_cache()
    test_game_wage()
    test_only_listed_clubs_change()
    test_fifa17_uses_other_source()
    test_every_listed_club_exists()
    print("test_wage_fixes: ok")
