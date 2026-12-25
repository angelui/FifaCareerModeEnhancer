"""Pruebas de las copias de la partida, en una carpeta temporal (no toca data/ ni _backups/).

Uso: python -m backend.tests.test_save_copies
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from backend.app import save_copies

KEY = (17, "Club de Prueba", "p1")


def _squad(folder: Path, transfer: int, **extra) -> None:
    payload = {
        "seasonOffset": 2, "window": "summer", "budget": {"maxTransfer": transfer, "maxWage": 500},
        "players": [{"id": "1", "overall": 70}, {"id": "2", "overall": 75}],
        "movements": [{"kind": "youth", "name": "Nuevo"}, {"kind": "sale", "name": "Viejo"}], **extra,
    }
    (folder / "squad.json").write_text(json.dumps(payload), encoding="utf-8")


def _fails(fn, *args) -> str:
    try:
        fn(*args)
    except ValueError as error:
        return str(error)
    raise AssertionError("debía fallar")


def _content(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def main() -> None:
    real_root, real_dir, real_replace = save_copies.COPIES_ROOT, save_copies.save_dir, save_copies._replace
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        save_copies.COPIES_ROOT = base / "copias"
        save_copies.save_dir = lambda e, t, p: base / "saves" / str(e) / "club" / p
        game = save_copies.save_dir(*KEY)
        try:
            assert "nada que guardar" in _fails(save_copies.save, *KEY)
            game.mkdir(parents=True)
            _squad(game, 1000)
            (game / "story_state.json").write_text('{"meters": {"board": 31}}', encoding="utf-8")
            first = save_copies.save(*KEY)["copy"]
            original = _content(game)
            assert first["season"] == "2018/19" and first["players"] == 2 and first["average"] == 72.5
            assert first["meters"] == [{"label": "Junta", "value": 31}] and first["lastMove"] == "Sube de la cantera: Nuevo"
            assert first["moment"] == "Mercado de verano"
            for squad, closed, expected in (
                ({"seasonOffset": 2, "reviews": {"2:oct": {}}}, False, "Tras la revisión de octubre"),
                ({"seasonOffset": 2, "reviews": {"1:oct": {}}}, False, "Mercado de verano"),  # la de otra temporada no cuenta
                ({"seasonOffset": 2, "window": "winter", "reviews": {"2:oct": {}}}, False, "Mercado de invierno"),
                ({"seasonOffset": 2, "window": "winter", "reviews": {"2:mar": {}}}, False, "Tras la revisión de marzo"),
                ({"seasonOffset": 2, "window": "winter", "reviews": {"2:mar": {}}}, True, "Final de temporada"),
            ):
                assert save_copies.overlay.moment_label(squad, closed) == expected
            assert save_copies.save(*KEY)["unchanged"] is True  # sin cambios no se duplica

            for amount in (2000, 3000, 4000):
                _squad(game, amount)
                save_copies.save(*KEY)
            view = save_copies.listing(*KEY)
            assert [c["transferBudget"] for c in view["copies"]] == [4000, 3000, 2000]
            root = save_copies._root(*KEY)
            assert sorted(p.name for p in root.iterdir()) == sorted(c["id"] for c in view["copies"])  # la 4.ª se borra
            assert "no existe" in _fails(save_copies.load, *KEY, first["id"])
            _squad(game, 1000)  # vuelve al contenido original
            first = save_copies.save(*KEY)["copy"]

            # Cargar deja exactamente los archivos de la copia y guarda antes la partida que había.
            _squad(game, 9999)
            (game / "chat.json").write_text("{}", encoding="utf-8")
            before = _content(game)
            result = save_copies.load(*KEY, first["id"])
            assert _content(game) == original
            view = save_copies.listing(*KEY)
            assert view["undo"]["id"] == result["undo"]["id"] and len(view["copies"]) == 3  # la automática va aparte
            save_copies.load(*KEY, result["undo"]["id"])
            assert _content(game) == before
            assert len(list(root.iterdir())) == 4  # 3 del usuario y solo la última automática

            # Antes de cada paso sin vuelta atrás: una copia por paso, aparte de las del usuario.
            step = save_copies.before_step(*KEY, "winter")
            save_copies.step_done(*KEY)
            _squad(game, 7777)
            rejected = save_copies.before_step(*KEY, "winter")
            save_copies.step_failed(*KEY, rejected)  # el paso se rechazó: sigue la copia buena
            assert [c["id"] for c in save_copies.listing(*KEY)["steps"]] == [step["id"]]
            save_copies.before_step(*KEY, "advance")
            newer = save_copies.before_step(*KEY, "winter")
            save_copies.step_done(*KEY)
            view = save_copies.listing(*KEY)
            assert [c["stepLabel"] for c in view["steps"]] == ["Antes de abrir el invierno", "Antes de pasar de temporada"]
            assert view["steps"][0]["id"] == newer["id"] and len(view["copies"]) == 3 and view["undo"]
            assert save_copies.save(*KEY)["unchanged"] is False  # una automática no sustituye a «Guardar partida»
            assert not (root / step["id"]).exists()  # solo queda la última de cada paso
            _squad(game, 1)
            save_copies.load(*KEY, newer["id"])
            assert json.loads((game / "squad.json").read_text(encoding="utf-8"))["budget"]["maxTransfer"] == 7777
            first = save_copies.listing(*KEY)["copies"][-1]
            before = _content(game)

            # Si falla a mitad, la partida queda como estaba.
            calls = {"n": 0}

            def broken(source, target):
                calls["n"] += 1
                if calls["n"] == 2:
                    raise PermissionError("en uso")
                real_replace(source, target)

            save_copies._replace = broken
            assert "sigue como estaba" in _fails(save_copies.load, *KEY, first["id"])
            save_copies._replace = real_replace
            assert {k: v for k, v in _content(game).items() if not k.endswith(".tmp")} == before

            for bad in ("", "../../x", "20200101-000000-000"):
                assert "no existe" in _fails(save_copies.load, *KEY, bad)
        finally:
            save_copies.COPIES_ROOT, save_copies.save_dir, save_copies._replace = real_root, real_dir, real_replace


if __name__ == "__main__":
    main()
    print("test_save_copies: ok")
