"""Comprobaciones de la Bandeja del despacho que no necesitan ninguna partida.

Ejecutar desde la raíz del proyecto:  python -m backend.tests.test_inbox_rules   (o con pytest)
"""
from backend.app import inbox


def _msg(sender: str, options: list[dict]) -> dict:
    return {"sender": sender, "options": options, "status": "pending"}


def test_regla_impacto_en_stakeholders() -> None:
    # Sin ninguna respuesta con medidores: el motor añade uno según el remitente.
    msg = inbox._ensure_stakeholder(_msg("captain", [inbox.option("a", "A", []), inbox.option("b", "B", [])]))
    assert inbox.has_stakeholder_option(msg)
    assert msg["options"][0]["effects"][0]["m"] == "dressing"
    # Sin respuestas: se crea una.
    assert inbox.has_stakeholder_option(inbox._ensure_stakeholder(_msg("press", [])))
    # Si ya cumple, no se toca.
    ok = _msg("president", [inbox.option("a", "A", [inbox.meter("board", 3)])])
    assert inbox._ensure_stakeholder(ok)["options"][0]["effects"] == [inbox.meter("board", 3)]


def test_impacto_del_suceso_va_en_las_respuestas() -> None:
    base = [inbox.meter("board", -8), inbox.meter("fans", -5)]
    folded = inbox._fold_meters([inbox.meter("dressing", 3), inbox.meter("board", 1)], base)
    got = {e["m"]: e["d"] for e in folded}
    assert got == {"board": -7, "fans": -5, "dressing": 3}
    # Lo que no es medidor (promesas, presupuesto) se mantiene.
    promise = {"t": "promise", "label": "Promesa"}
    assert promise in inbox._fold_meters([promise], base)


def test_sucesos_sin_numeros_en_el_formulario() -> None:
    import re
    for etype, spec in inbox.EVENT_TYPES.items():
        assert not re.search(r"[+−-]\d", spec["hint"]), etype
        for field in spec["fields"]:
            for opt in field.get("options") or []:
                assert not re.search(r"[+−-]\d", str(opt)), (etype, opt)


def _state() -> dict:
    st = inbox._empty()
    st["meters"] = {"board": 50, "dressing": 50, "fans": 50}
    return st


def test_promesas_de_palabra() -> None:
    due = {"offset": 0, "moment": "end"}
    eff = inbox._word_promise("derby_win", "Ganar el próximo partido ante Rival", due, 17, target="Rival",
                              kept=[inbox.meter("fans", 5)], broken=[inbox.meter("fans", -5)])
    assert eff["word"] and eff["label"].startswith("Promesa de palabra")
    st = _state()
    inbox._apply_effects(17, "X", "p", st, [eff], source={"season": "2016/17", "window": "summer"})
    prom = st["promises"][0]
    assert prom["kind"] == "word" and prom.get("word")
    # Sin sucesos: no se sabe -> te preguntan.
    assert inbox._word_auto(prom, st)[0] is None
    # Un derbi posterior ante el mismo rival la cierra solo.
    st["events"] = [{"type": "derby", "at": "9999", "fields": {"rival": "rival", "result": "Victoria"}}]
    assert inbox._word_auto(prom, st)[0] is True
    st["events"] = [{"type": "derby", "at": "9999", "fields": {"rival": "Rival", "result": "Empate"}}]
    assert inbox._word_auto(prom, st)[0] is False
    # Copa: eliminación = incumplida; racha de 3 victorias = cumplida.
    cup = {**prom, "extra": {"wkind": "cup_round"}}
    st["events"] = [{"type": "cup_out", "at": "9999", "fields": {}}]
    assert inbox._word_auto(cup, st)[0] is False
    win3 = {**prom, "extra": {"wkind": "win3"}}
    st["events"] = [{"type": "streak", "at": "9999", "fields": {"kind": "Victorias seguidas", "count": "3"}}]
    assert inbox._word_auto(win3, st)[0] is True
    # Mensaje «¿Cumpliste tu palabra?»: Sí / A medias / No, cada uno con su efecto; a medias = mitad del castigo.
    ctx = {"game": {"season": "2016/17", "seasonOffset": 0, "window": "summer"}}
    msg = inbox._word_check_message(prom, ctx)
    assert [o["id"] for o in msg["options"]] == ["si", "medias", "no"]
    half = [e for e in msg["options"][1]["effects"] if e.get("t") == "meter"]
    assert half and half[0]["d"] == -2
    # Al contestar se cierra con el estado elegido (sin volver a aplicar el premio).
    st["meters"]["fans"] = 50
    inbox._apply_effects(17, "X", "p", st, msg["options"][0]["effects"], source={})
    assert prom["status"] == "kept" and st["meters"]["fans"] == 55


def test_animo_y_perfil() -> None:
    st = _state()
    p = {"id": 7, "name": "Jugador"}
    inbox._apply_effects(17, "X", "p", st, [inbox._mood_effect(p, "unhappy", "Sin minutos")], source={})
    assert st["moods"]["7"]["mood"] == "unhappy"
    inbox._apply_effects(17, "X", "p", st, [inbox._mood_effect(p, "unhappy", "Otra vez")], source={})
    assert st["moods"]["7"]["mood"] == "wants_out"   # segunda decepción: pide salir
    assert inbox._tone_of("culpar al árbitro") == "controversial"
    assert inbox._tone_of("humildad, pies en el suelo") == "calm"
    assert inbox._tone_of("prometer remontada") == "ambitious"
    st["profile"] = {"calm": 1, "ambitious": 3, "controversial": 0}
    assert inbox.coach_profile(st)["dominant"] == "ambitious"
    st["profile"] = {"calm": 1, "ambitious": 1}
    assert inbox.coach_profile(st)["dominant"] is None  # empate o pocos datos


def test_restricciones_de_mercado() -> None:
    st = _state()
    st["rules"] = [{"id": "r1", "kind": "u23", "status": "active", "text": "Solo sub-23", "knownMids": ["a"],
                    "offset": 0, "window": "summer", "until": {"offset": 0, "moment": "winter"}}]
    ctx = {"game": {"season": "2016/17", "seasonOffset": 0, "window": "summer"},
           "squad": [{"id": "1", "name": "Joven", "age": 21, "wage": 5000}, {"id": "2", "name": "Veterano", "age": 30, "wage": 9000}],
           "_edited": {"movements": [{"mid": "a", "kind": "signing", "id": "2", "season": 0, "window": "summer"},
                                     {"mid": "b", "kind": "signing", "id": "1", "season": 0, "window": "summer"}]}}
    out: list = []
    inbox._check_restrictions(17, "X", "p", st, ctx, out)
    assert st["rules"][0]["status"] == "active" and not out   # el veterano ya estaba antes; el nuevo es sub-23
    ctx["_edited"]["movements"].append({"mid": "c", "kind": "signing", "id": "2", "season": 0, "window": "summer"})
    inbox._check_restrictions(17, "X", "p", st, ctx, out)
    assert st["rules"][0]["status"] == "broken" and st["meters"]["board"] == 44 and len(out) == 1


def test_encadenados() -> None:
    st = _state()
    eff = inbox._chain_effect({"offset": 0, "moment": "winter"}, 17, "press", "¿Lo mantiene?", "Dijo X.", ["Antes: X"],
                              [inbox.option("a", "Sí", [inbox.meter("fans", 1)])])
    inbox._apply_effects(17, "X", "p", st, [eff], source={})
    ctx = {"game": {"season": "2016/17", "seasonOffset": 0, "window": "winter"}}
    assert inbox._deliver_chains(st, ctx) == []            # su cierre aún no ha pasado
    st["processed"] = [{"offset": 0, "moment": "winter"}]
    got = inbox._deliver_chains(st, ctx)
    assert len(got) == 1 and got[0]["kind"] == "chain" and inbox._deliver_chains(st, ctx) == []


def test_banco_de_voces() -> None:
    from backend.app import event_voices as ev
    for key, bank in ev.VOICES.items():
        assert len(bank["q"]) >= 3, key
        for oid, variants in bank["a"].items():
            assert len(variants) >= 3, (key, oid)
            for text in variants:
                assert not inbox._SIGNED_NUMBER.search(text), text
                assert 3 <= len(text.split()) <= 22, text
    for key, specs in ev.FOLLOWUPS.items():
        for spec in specs:
            assert len(spec["q"]) >= 3 and all("{said}" in q for q in spec["q"]), key
            assert len(spec["options"]) == 3 and any(o["fx"] for o in spec["options"]), key
            assert all(len(o["a"]) >= 3 for o in spec["options"]), key
    # Rotación: en la misma partida no se repite una variante hasta agotar las demás.
    st: dict = {}
    got = {ev.pick(st, "k", ["a", "b", "c"], "x")[1] for _ in range(3)}
    assert got == {"a", "b", "c"}
    assert ev.render("Ante {rival}{score_txt}.", {"rival": "Zenit", "score_txt": " (1-0)"}) == "Ante Zenit (1-0)."
    assert ev.render("Falta {nada}.", {}) == "Falta ."


def test_secuencia_reacciona_a_la_respuesta() -> None:
    st = inbox._empty()
    ctx = {"game": {"season": "2016/17", "seasonOffset": 0, "window": "summer"}, "squad": []}
    first = inbox._message(ctx, key="ev:e1:derby", kind="event_derby", sender="fans", subject="S", body="B", facts=[],
                           options=[inbox.option("castigo", "Algunos no estuvieron a la altura", [inbox.meter("fans", 2)], "señalar a los culpables")],
                           extra={"event": "e1"})
    data = {"rival": "Zenit"}
    inbox._apply_voice(st, first, "derby.Derrota.fans", data, "s")
    first["sequence"] = inbox._followups(st, ctx, "derby.Derrota.fans", data, "e1", single=True)
    nxt = inbox._next_in_sequence(st, first, first["options"][0])
    assert nxt["sender"] == "captain"
    said = first["options"][0]["label"].rstrip(".")
    assert said in nxt["body"] and "señalados" in nxt["body"] or "tocado" in nxt["body"] or "mal dentro" in nxt["body"]
    # Señalar en público pesa más en el vestuario: el siguiente mensaje baja Vestuario en todas sus respuestas.
    assert nxt.get("reactionBase") == [{"m": "dressing", "d": -2}]
    assert nxt["templateBody"] == nxt["body"]  # «Ver texto de plantilla» vuelve a esta pregunta
    # La IA debe conservar los datos y la cita; si no, se queda la pregunta del banco.


def test_propuesta_de_rivales() -> None:
    picks = inbox.rival_proposals(17, "FC Ural Yekaterinburg")
    assert len(picks) == 5 and len({p["club"] for p in picks}) == 5
    near = [p for p in picks if p["group"] == "near"]
    top = [p for p in picks if p["group"] == "top"]
    assert len(near) == 3 and len(top) == 2 and picks[:3] == near
    assert [p["distanceKm"] for p in near] == sorted(p["distanceKm"] for p in near)
    assert min(p["distanceKm"] for p in top) >= max(p["distanceKm"] for p in near)
    assert all(p["reason"] for p in picks)
    ctx = {"game": {"season": "2016/17", "seasonOffset": 0, "window": "summer"}, "squad": []}
    st = inbox._empty()
    msg = inbox._rivals_message(st, ctx, 17, "FC Ural Yekaterinburg", "rivals:auto")
    assert msg["kind"] == "rivals_pick" and len(msg["pick"]["clubs"]) == 5
    assert inbox.has_stakeholder_option(msg) and msg["text"]["ai"] == "off"
    assert inbox._trigger_rivals({**st, "rivals": {"clubs": ["Amkar Perm"]}}, ctx, 17, "FC Ural Yekaterinburg") == []


def test_mensajes_por_movimientos() -> None:
    ctx = {"game": {"season": "2017/18", "seasonOffset": 1, "window": "winter", "windowLabel": "invierno", "best11": 73,
                    "league": "Liga Premier de Rusia"},
           "squad": [{"id": "1", "name": "Nuevo Bueno", "overall": 78, "potential": 82, "age": 25, "positions": "ST", "joinedFrom": "Zenit"},
                     {"id": "2", "name": "Nuevo Menor", "overall": 62, "potential": 66, "age": 22, "positions": "CB", "joinedFrom": "Tom Tomsk"},
                     {"id": "3", "name": "Chaval", "overall": 60, "potential": 84, "age": 17, "positions": "LW"}]}
    moves = [
        {"mid": "a", "season": 1, "window": "winter", "kind": "signing", "id": "1", "name": "Nuevo Bueno", "fee": 3_000_000},
        {"mid": "b", "season": 1, "window": "winter", "kind": "signing", "id": "2", "name": "Nuevo Menor", "fee": 100_000},
        {"mid": "c", "season": 1, "window": "winter", "kind": "youth", "id": "3", "name": "Chaval", "fee": 0},
        {"mid": "d", "season": 1, "window": "winter", "kind": "release", "id": "9", "name": "Veterano", "fee": 0},
    ]
    st = inbox._empty()
    st["snapshot"] = {"9": {"name": "Veterano", "overall": 60, "role": "Suplente"}}
    ctx["_edited"] = {"movements": list(reversed(moves))}
    out = inbox._trigger_moves(st, ctx, 17)
    for m in out:
        inbox._push(st, m)
    kinds = sorted(m["kind"] for m in out)
    assert kinds == ["move_minor", "move_signing", "move_youth"], kinds
    minor = next(m for m in out if m["kind"] == "move_minor")
    assert "Nuevo Menor" in minor["body"] and "Veterano" in minor["body"]
    big = next(m for m in out if m["kind"] == "move_signing")
    assert "Zenit" in " ".join(big["facts"]) and big["sequence"] and inbox.has_stakeholder_option(big)
    # Reabrir: nada nuevo. Deshacer y volver a apuntar el fichaje grande (otro mid): no se repite.
    assert inbox._trigger_moves(st, ctx, 17) == []
    ctx["_edited"] = {"movements": [{**moves[0], "mid": "a2"}] + [m for m in moves[1:]]}
    assert inbox._trigger_moves(st, ctx, 17) == [] and any(m["key"] == big["key"] for m in st["messages"])
    # Borrar el fichaje menor antes de responder: sale del resumen; borrar todo lo menor: se retira.
    ctx["_edited"] = {"movements": [{**moves[0], "mid": "a2"}, moves[2], moves[3]]}
    inbox._trigger_moves(st, ctx, 17)
    minor = next(m for m in st["messages"] if m["kind"] == "move_minor")
    assert "Nuevo Menor" not in minor["body"] and "Veterano" in minor["body"]
    ctx["_edited"] = {"movements": [{**moves[0], "mid": "a2"}, moves[2]]}
    inbox._trigger_moves(st, ctx, 17)
    assert not any(m["kind"] == "move_minor" for m in st["messages"])


def test_ia_no_arrastra_la_temporada_pasada() -> None:
    """Tras un cierre, la IA no debe hablar de la final de copa ni de las últimas jornadas ya jugadas."""
    st = inbox._empty()
    st["chapters"] = [{"id": "c1", "summary": "2017/18, final de temporada: 4º en liga.", "at": "2026-01-02T00:00:00"}]
    st["events"] = [{"summary": "El próximo partido será la final de copa contra el Zenit", "at": "2026-01-01T00:00:00"}]
    mem = inbox.memory_text(st)
    assert "Zenit" not in mem and "ya terminados" in mem
    st["events"].insert(0, {"summary": "Derbi ante Amkar Perm: victoria", "at": "2026-01-03T00:00:00"})
    assert "Amkar Perm" in inbox.memory_text(st)
    msg = {"kind": "contract", "subject": "El contrato de K. Kombarov se acaba", "player": {"id": "1", "name": "K. Kombarov"},
           "facts": ["Contrato hasta 2019"],
           "templateBody": "Represento a K. Kombarov. Su contrato termina en 2019 y todavía no hemos hablado de renovar."}
    bad = "Entrenador, el próximo partido será crucial en nuestro camino hacia la Copa con exigencia ante el Zenit."
    good = "Buenos días, míster. Represento a K. Kombarov: su contrato acaba en 2019 y nadie del club nos ha llamado para renovar."


def test_preguntas_del_tramo_caducan_al_cerrar() -> None:
    st = inbox._empty()
    old = {"id": "a", "key": "ev:x:f0", "kind": "event_press", "status": "pending", "seasonOffset": 1, "window": "winter", "options": []}
    new = {"id": "b", "key": "ev:y:f0", "kind": "event_press", "status": "pending", "seasonOffset": 2, "window": "summer", "options": []}
    contract = {"id": "c", "key": "contract:1:1", "kind": "contract", "status": "pending", "seasonOffset": 1, "window": "winter", "options": []}
    summer = {"id": "d", "key": "mv:z:f0", "kind": "event_captain", "status": "pending", "seasonOffset": 1, "window": "summer", "options": []}
    st["messages"] = [old, new, contract, summer]
    assert inbox._expire_stale(st, {"offset": 1, "moment": "winter"}) == 1 and summer["status"] == "expired"
    assert inbox._expire_stale(st, {"offset": 1, "moment": "end"}) == 1 and old["status"] == "expired"
    assert new["status"] == "pending" and contract["status"] == "pending" and old["answer"]["applied"] == []


def test_medidores_altos_cuestan_mas() -> None:
    # +10 nominal: a 90 se queda en +4 (35 %), a 75 en +6 (60 %), a 40 entero. Los negativos no se reducen: a 90, ×1,2.
    assert inbox.scaled_meter(90, 10) == 4 and inbox.scaled_meter(75, 10) == 6 and inbox.scaled_meter(40, 10) == 10
    assert inbox.scaled_meter(70, 10) == 10 and inbox.scaled_meter(95, 1) == 1
    assert inbox.scaled_meter(90, -5) == -6 and inbox.scaled_meter(60, -5) == -5 and inbox.scaled_meter(99, -15) == -15
    st = inbox._empty()
    st["meters"] = {"board": 90, "dressing": 40, "fans": 50}
    out = inbox._apply_effects(17, "X", "p", st, [inbox.meter("board", 10), inbox.meter("dressing", 10)], source={}, high_meters=True)
    assert st["meters"]["board"] == 94 and st["meters"]["dressing"] == 50 and "cuesta más" in out[0]
    # Sin la marca (promesas, objetivos, sucesos) el efecto es el nominal.
    inbox._apply_effects(17, "X", "p", st, [inbox.meter("dressing", 10)], source={})
    assert st["meters"]["dressing"] == 60


def test_ninguna_carta_sale_gratis() -> None:
    msg = {"key": "k", "sender": "captain", "options": [
        inbox.option("a", "Que estén tranquilos", [inbox.meter("dressing", 4)]),
        inbox.option("b", "Que compitan", [inbox.meter("dressing", -1), inbox.meter("board", 2)]),
        inbox.option("c", "Hacedle sentir uno más", [inbox.meter("dressing", 3), inbox.meter("fans", 1)]),
    ]}
    inbox._balance_options(msg)
    nets = [sum(e["d"] for e in o["effects"] if e["t"] == "meter") for o in msg["options"]]
    assert nets == [4, -2, 4], nets  # la menos premiada (+1) pasa a coste real (−2)
    solo = {"key": "s", "sender": "press", "options": [
        inbox.option("a", "A", [inbox.meter("fans", 5)]), inbox.option("b", "B", [inbox.meter("fans", 2)]), inbox.option("c", "C", [inbox.meter("board", 1)])]}
    inbox._balance_options(solo)
    assert [sum(e["d"] for e in o["effects"] if e["t"] == "meter") for o in solo["options"]] == [4, 2, -2]  # y la más premiada pierde 1
    # El impacto del suceso ya sumado no cuenta como «gratis»: se mira solo la postura.
    ev = {"key": "e", "sender": "fans", "eventBase": [{"m": "fans", "d": 10}], "options": [
        inbox.option("x", "Celebrarlo", [inbox.meter("fans", 12)]), inbox.option("y", "Con mesura", [inbox.meter("fans", 9)])]}
    inbox._balance_options(ev)
    assert any(sum(e["d"] for e in o["effects"] if e["t"] == "meter") - 10 <= -2 for o in ev["options"])
    # Control de expectativas: con la afición en 95 sale casi siempre, con 60 nunca; una tirada por ventana.
    ctx = {"game": {"season": "2017/18", "seasonOffset": 1, "window": "winter", "windowLabel": "invierno"}}
    hits = 0
    for i in range(40):
        st = inbox._empty()
        st["createdAt"] = f"seed-{i}"
        st["meters"] = {"board": 60, "dressing": 60, "fans": 95}
        got = inbox._trigger_expectations(st, ctx, 17)
        hits += len(got)
        assert inbox._trigger_expectations(st, ctx, 17) == []
        for m in got:
            assert m["kind"] == "expectations" and all(sum(e["d"] for e in o["effects"] if e["t"] == "meter") <= 0 for o in m["options"][::2])
    assert 25 <= hits <= 40, hits


def test_cerrar_promesas_a_mano() -> None:
    """Cerrar una promesa desde la bandeja aplica su premio o castigo y la deja anotada en el cierre que toca."""
    st = inbox._empty()
    due = {"offset": 0, "moment": "end"}
    ctx = {"game": {"season": "16/17", "seasonOffset": 0, "window": "summer", "windowLabel": "verano"}, "squad": [], "standings": {}, "rules": {"board": []}}
    saved = {k: getattr(inbox, k) for k in ("load", "_store", "_context")}
    try:
        inbox.load = lambda e, t, p: st
        inbox._store = lambda e, t, p, s: None
        inbox._context = lambda e, t, p: ctx
        for kind, status in (("position", "kept"), ("position", "broken"), ("position", "partial"), ("word", "kept"), ("word", "broken")):
            st["meters"] = {"board": 50, "dressing": 50, "fans": 50}
            eff = inbox._promise_effect("position", "Acabar entre los 5 primeros", due, 17, target=5, kept=[inbox.meter("board", 6)], broken=[inbox.meter("board", -8)])
            if kind == "word":
                eff = inbox._word_promise("win3", "Ganar 3", due, 17, kept=[inbox.meter("fans", 3)], broken=[inbox.meter("fans", -4)])
            st["promises"] = []
            inbox._apply_effects(17, "X", "p", st, [eff], source={"season": "16/17"})
            prom = st["promises"][0]
            out = inbox.close_promise(17, "X", "p", prom["id"], status)
            prom = out["promises"][0]
            assert prom["status"] == status and prom["resolvedClosure"] == {"offset": 0, "moment": "winter"}, (kind, status, prom["status"])
            key = "board" if kind == "position" else "fans"
            delta = out["meters"][key] - 50
            assert {"kept": delta > 0, "broken": delta < 0, "partial": delta <= 0}[status], (kind, status, delta)
            try:
                inbox.close_promise(17, "X", "p", prom["id"], "kept")
                raise AssertionError("no debería poder cerrarse dos veces")
            except ValueError:
                pass
    finally:
        for k, v in saved.items():
            setattr(inbox, k, v)


def test_competicion_y_momento_pesan_en_las_respuestas() -> None:
    from backend.app import inbox as ib

    cat = {"league": {"name": "L", "kind": "league"}, "cups": [{"name": "Copa X", "kind": "cup", "rounds": ["Primeras rondas", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]}],
           "continental": [{"name": "Liga Y", "kind": "continental", "rounds": ["Fase previa", "Fase de grupos", "Octavos", "Final", "Campeón"]}]}
    types = {t["id"]: t for t in ib.event_types_for(cat)}
    for tid in ("derby", "key_match"):
        fields = {f["key"]: f for f in types[tid]["fields"]}
        assert fields["competition"]["options"] == ["L", "Copa X", "Liga Y"], tid
        by = fields["stage"]["byValue"]
        assert by["L"] == ["Inicio de liga", "Mitad de liga", "Final de liga"], by
        assert by["Copa X"] == ["Primeras rondas", "Octavos", "Cuartos", "Semifinal", "Final"], by
        assert by["Liga Y"][0] == "Eliminatorias previas" and "Fase de grupos" in by["Liga Y"], by
    assert ib._stage_stakes("Final de liga") > ib._stage_stakes("Inicio de liga")
    effs = [ib.meter("fans", 10), ib._word_promise("win3", "x", {"offset": 0, "moment": "end"}, 17, kept=[ib.meter("fans", 5)], broken=[ib.meter("fans", -5)])]
    big = ib._scale_effects(effs, ib.STAKES_FACTOR[3])
    small = ib._scale_effects(effs, ib.STAKES_FACTOR[0])
    assert big[0]["d"] > 10 > small[0]["d"] and big[1]["onKept"][0]["d"] > 5 > small[1]["onKept"][0]["d"]


def test_grupos_de_edad() -> None:
    from backend.app import ages

    got = {a: ages.age_group(a) for a in (16, 19, 20, 24, 25, 29, 30, 33, 34, 40)}
    assert got == {16: "muy_joven", 19: "muy_joven", 20: "joven", 24: "joven", 25: "adulto", 29: "adulto",
                   30: "veterano", 33: "veterano", 34: "leyenda", 40: "leyenda"}, got
    assert ages.age_group(None) == "adulto"


def test_sucesos_nuevos_y_extra_de_la_junta() -> None:
    """Los sucesos nuevos dan 3 respuestas con impacto; el extra de la junta se suma entero a las reglas de dinero."""
    import copy
    from backend.app import rules_engine

    st = inbox._empty()
    st["budgetRef"] = 10_000_000
    squad = [{"id": "1", "name": "Pepe Gomez", "positions": "DC", "overall": 80, "role": "Crucial", "age": 28, "contract": "2018", "potential": 80, "value": 1_000_000},
             {"id": "2", "name": "Juan Joven", "positions": "MC", "overall": 62, "role": "Rotación", "age": 19, "potential": 80, "value": 500_000},
             {"id": "3", "name": "Vic Veterano", "positions": "MC", "overall": 75, "role": "Importante", "age": 32, "potential": 75, "value": 400_000},
             {"id": "4", "name": "Leo Leyenda", "positions": "DC", "overall": 74, "role": "Importante", "age": 36, "potential": 74, "value": 100_000},
             {"id": "5", "name": "Ada Adulta", "positions": "EI", "overall": 77, "role": "Importante", "age": 27, "potential": 77, "value": 900_000}]
    ctx = {"game": {"season": "16/17", "seasonOffset": 0, "window": "summer", "windowLabel": "verano"}, "squad": squad,
           "standings": {"predictedPosition": 5}, "rules": {"board": []}}
    saved = {k: getattr(inbox, k) for k in ("sync", "load", "_store", "_context", "_comp_catalog")}
    try:
        inbox.sync = lambda e, t, p: st
        inbox.load = lambda e, t, p: st
        inbox._store = lambda e, t, p, s: None
        inbox._context = lambda e, t, p: ctx
        inbox._comp_catalog = lambda e, t, o: {"league": {"name": "L", "kind": "league", "rounds": []},
                                               "cups": [{"id": "c", "name": "Copa X", "kind": "cup", "rounds": ["Primeras rondas", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]}],
                                               "continental": [{"id": "e", "name": "Liga Y", "kind": "continental", "rounds": ["Fase previa", "Fase de grupos", "Octavos", "Cuartos", "Semifinal", "Final", "Campeón"]}]}
        cases = {
            "key_match": [{"kind": "Final", "rival": "Zenit"}, {"kind": "Derbi", "rival": "Rubin", "competition": "Liga Y", "stage": "Eliminatorias previas"},
                          {"kind": "Eliminatoria de copa", "rival": "Rubin", "competition": "Copa X", "stage": "Semifinal"}],
            "derby": [{"rival": "Rubin", "result": "Victoria", "competition": "L", "stage": "Final de liga"}, {"rival": "Rubin", "result": "Derrota", "competition": "Copa X", "stage": "Octavos"}],
            "big_result": [{"kind": "Remontada épica", "rival": "Rubin"}, {"kind": "Goleada en contra", "rival": "Rubin"}],
            "discipline": [{"player": "1", "kind": "Roja directa"}],
            "youth_debut": [{"player": pid, "kinds": ks, "status": st} for pid in ("2", "1", "3", "4", "5") for ks in ("Primer gol", "Primer gol|Gran actuación|Gol decisivo|Hombre del partido") for st in inbox.ESTADOS],
            "bad_form": [{"player": pid, "kinds": ks, "status": st} for pid in ("2", "1", "3", "4", "5") for ks in ("Debut para olvidar", "Debut para olvidar|Penalti fallado|Autogol|Pitada de la grada") for st in inbox.ESTADOS],
            "rumor": [{"player": "1", "kind": k} for k in ("Un grande pregunta por él", "Quiere salir", "Pide un contrato mejor", "No sabe si quiere renovar")],
            "referee": [{"kind": "Expulsión injusta", "rival": "CSKA"}],
        }
        for etype, variants in cases.items():
            for fields in variants:
                ev = inbox.add_event(17, "X", "p", etype, copy.deepcopy(fields))["event"]
                msgs = [m for m in st["messages"] if m.get("event") == ev["id"]]
                seq = [x for m in msgs for x in m.get("sequence") or []]
                assert msgs, etype
                for m in msgs + seq:
                    assert len(m["options"]) == 3, (etype, m["subject"])
                    assert inbox.has_stakeholder_option(m), (etype, m["subject"])
    finally:
        for k, v in saved.items():
            setattr(inbox, k, v)
    # El extra de la junta: 80 % de 10 M + 0,5 M extra enteros = 8,5 M.
    env = {"spent": 8_600_000, "earned": 0, "budget_start": 10_000_000, "board_extra": 500_000, "arrivals": [], "squad": [], "arrival_players": []}
    assert rules_engine._check("presupuesto", "medium", 0.8, {}, env)["state"] == "bad"
    env["spent"] = 8_500_000
    assert rules_engine._check("presupuesto", "medium", 0.8, {}, env)["state"] != "bad"
    env["arrivals"] = [{"kind": "signing", "fee": 6_500_000, "name": "Z"}]
    assert rules_engine._check("estrella", "medium", 6_000_000, {}, env)["state"] != "bad"


def test_promesas_que_chocan():
    """Avisa solo cuando no se pueden cumplir las dos: mismo jugador y tiene que irse antes de que venza la otra."""
    winter, end = {"offset": 2, "moment": "winter"}, {"offset": 2, "moment": "end"}

    def prom(pid, kind, due, player="1", status="open"):
        return {"id": pid, "kind": kind, "text": f"{kind} {player}", "due": due, "player": {"id": player, "name": player}, "status": status}

    def clash(a, b):
        found = [bool(inbox._clashes(x, {"promises": [a, b]})) for x in (a, b)]
        assert found[0] == found[1]  # el aviso sale en las dos
        return found[0]

    assert clash(prom("a", "loan", winter), prom("b", "minutes", winter))
    assert clash(prom("a", "sell", winter), prom("b", "renew", end))
    assert clash(prom("a", "sell", winter), prom("b", "keep", winter))
    assert not clash(prom("a", "loan", winter), prom("b", "keep", winter))  # un cedido sigue siendo del club
    assert not clash(prom("a", "loan", end), prom("b", "minutes", winter))  # juega en verano y sale en invierno
    assert not clash(prom("a", "loan", winter), prom("b", "minutes", winter, player="2"))
    assert not clash(prom("a", "minutes", winter), prom("b", "renew", winter))
    assert not inbox._clashes(prom("a", "loan", winter), {"promises": [prom("b", "minutes", winter, status="kept")]})
    team = {"id": "a", "kind": "position", "text": "x", "due": end, "player": None, "status": "open"}
    assert not inbox._clashes(team, {"promises": [team, {**team, "id": "b"}]})  # sin jugador no hay choque

    # Regla «No puedes vender a X» y respuestas pendientes.
    rule = {"id": "r", "kind": "no_sell", "text": "No puedes vender a 1", "until": winter, "player": {"id": "1"}, "status": "active"}
    assert inbox._clashes(prom("a", "sell", winter), {"promises": [], "rules": [rule]}) == ["No puedes vender a 1"]
    assert not inbox._clashes(prom("a", "sell", end), {"promises": [], "rules": [rule]})
    msg = {"status": "pending", "options": [{"id": "x", "effects": [{"t": "promise", **prom(None, "minutes", winter)}]}, {"id": "y", "effects": []}]}
    out = inbox._with_clashes(msg, {"promises": [prom("a", "loan", winter)]})["options"]
    assert out[0]["clashes"] == ["loan 1"] and "clashes" not in out[1] and "clashes" not in msg["options"][0]


if __name__ == "__main__":
    test_promesas_que_chocan()
    test_medidores_altos_cuestan_mas()
    test_ninguna_carta_sale_gratis()
    test_preguntas_del_tramo_caducan_al_cerrar()
    test_ia_no_arrastra_la_temporada_pasada()
    test_regla_impacto_en_stakeholders()
    test_impacto_del_suceso_va_en_las_respuestas()
    test_sucesos_sin_numeros_en_el_formulario()
    test_promesas_de_palabra()
    test_animo_y_perfil()
    test_restricciones_de_mercado()
    test_encadenados()
    test_banco_de_voces()
    test_secuencia_reacciona_a_la_respuesta()
    test_propuesta_de_rivales()
    test_mensajes_por_movimientos()
    test_cerrar_promesas_a_mano()
    test_competicion_y_momento_pesan_en_las_respuestas()
    test_grupos_de_edad()
    test_sucesos_nuevos_y_extra_de_la_junta()
    print("OK: reglas de la bandeja")
