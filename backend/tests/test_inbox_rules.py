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


def test_respuestas_de_la_ia_validadas() -> None:
    o = inbox.option
    derrota = [
        o("perdon", "«Os pido perdón por lo de Spartak, ese 0-2 no se repetirá»", [], "pedir perdón a la grada"),
        o("defender", "«Los jugadores lo dieron todo ante Spartak»", [], "defender a los jugadores"),
        o("castigo", "«Algunos no estuvieron a la altura ante Spartak»", [], "señalar a los culpables"),
    ]
    got = inbox._match_answers({"1": "Pido perdón a la grada por ese 0-2 ante Spartak",
                                "2": "Mis jugadores lo dieron todo, no hay reproche",
                                "3": "Hubo culpables que no estuvieron a la altura"}, derrota)
    assert got and got[0].startswith("Pido perdón")
    # Desordenadas: se recolocan según la postura.
    otro = [o("comentar", "Dar explicaciones en rueda de prensa sobre lo ocurrido", [], "dar explicaciones en público"),
            o("callar", "«De eso no voy a hablar»", [], "no hacer declaraciones")]
    got = inbox._match_answers(["Prefiero no hablar de ese tema", "Daré explicaciones en rueda de prensa"], otro)
    assert got == ["Daré explicaciones en rueda de prensa", "Prefiero no hablar de ese tema"]
    # Caso real de qwen2.5:3b: una frase de «humildad» puesta en «dedicar a la afición» -> plantilla.
    victoria = [o("celebrar", "«Esta victoria ante Spartak Moscow es vuestra»", [], "dedicar la victoria a la afición"),
                o("humildad", "«Ganar a Spartak Moscow vale tres puntos, nada más»", [], "humildad, pies en el suelo")]
    assert inbox._match_answers(["Ganar a Spartak Moscow vale tres puntos, nada más.",
                                 "Esto no cambiará nada si seguimos trabajando duro."], victoria) is None
    assert inbox._match_answers(["Una sola respuesta válida aquí"], otro) is None             # número distinto
    assert inbox._match_answers(["Pedir perdón: Afición +3", "No voy a hablar de eso"], otro) is None  # habla de efectos
    assert inbox._body_leaks_answers("Pedir paciencia: caer en octavos entra en lo posible. ¿Planes?",
                                     [o("p", "Pedir paciencia: caer en octavos entra en lo posible", [])], [])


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
    assert nxt["sender"] == "captain" and nxt["receiving"]
    said = first["options"][0]["label"].rstrip(".")
    assert said in nxt["body"] and "señalados" in nxt["body"] or "tocado" in nxt["body"] or "mal dentro" in nxt["body"]
    # Señalar en público pesa más en el vestuario: el siguiente mensaje baja Vestuario en todas sus respuestas.
    assert nxt.get("reactionBase") == [{"m": "dressing", "d": -2}]
    assert nxt["templateBody"] == nxt["body"]  # «Ver texto de plantilla» vuelve a esta pregunta
    # La IA debe conservar los datos y la cita; si no, se queda la pregunta del banco.
    assert not inbox._keeps_facts("El vestuario está molesto. ¿Qué hacemos?", nxt)
    assert inbox._keeps_facts(f"Míster, usted dijo «{said}» tras perder ante Zenit. ¿Lo hablamos?", nxt)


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
    assert "Nuevo Menor" in minor["body"] and "Veterano" in minor["body"] and minor["receiving"]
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
    assert not inbox._keeps_core(bad, msg, "FC Ural Yekaterinburg")
    assert inbox._keeps_core(good, msg, "FC Ural Yekaterinburg")
    assert inbox._keeps_core(msg["templateBody"], msg, "FC Ural Yekaterinburg")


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


if __name__ == "__main__":
    test_preguntas_del_tramo_caducan_al_cerrar()
    test_ia_no_arrastra_la_temporada_pasada()
    test_regla_impacto_en_stakeholders()
    test_impacto_del_suceso_va_en_las_respuestas()
    test_sucesos_sin_numeros_en_el_formulario()
    test_respuestas_de_la_ia_validadas()
    test_promesas_de_palabra()
    test_animo_y_perfil()
    test_restricciones_de_mercado()
    test_encadenados()
    test_banco_de_voces()
    test_secuencia_reacciona_a_la_respuesta()
    test_propuesta_de_rivales()
    test_mensajes_por_movimientos()
    print("OK: reglas de la bandeja")
