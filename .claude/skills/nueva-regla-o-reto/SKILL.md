---
name: nueva-regla-o-reto
description: Cómo añadir o cambiar una regla de realismo (dificultad Baja/Media/Alta), un reto u objetivo de una historia, o un objetivo de la junta en FIFA Career Companion (backend/app/rules_engine.py, stories.py, realism.py, data.rules_state, season_close.py; frontend views/realism.js). Úsala para cualquier cambio en la página de Reglas, las historias, los retos en peligro o los objetivos de la junta.
---

# Reglas, retos de historia y objetivos de la junta

Antes, lee `fifa-cm-dev` (apartado L de `references/cadenas-de-efectos.md`). Para probar, usa `probar-en-copia`.

## Dónde vive cada cosa

- **Reglas base** (`rules_engine.py`): 13 ids en `BASE_RULE_IDS` (ventanas, presupuesto, jerarquia, prestigio, estrella, vender, plantilla, cantera, identidad, extracomunitarios, renovaciones, rival, junta).
  - Se construyen en `evaluate(...)` con `_rule(id, título, resumen, levels, kind="auto"|"manual", applies=, why=)`.
  - `levels = _level_dict(low, medium, high)`; cada nivel es `{"value": …, "text": …}` más sus campos propios.
  - Estado: `_check(rule_id, level, limit, info, env)` → `_status("ok"|"warn"|"bad", texto, detalles)`. Las reglas `manual` quedan «A tu criterio».
  - Medidas para «retos en peligro»: `_measures` → `_measure(etiqueta, actual, límite, "max"|"min", "count"|"money")`. `risk_report` avisa cuando queda menos del 10 % o 1 unidad (`AT_RISK_*`).
  - Valores propios que edita el usuario: `_base_editable` (campos `_field`, valores actuales por nivel y función `make`). Se guardan en `rules.json → values[rule_id]`.
- **Ajustes** (`rules.json`): `{global, custom, overrides, off, on, story, values}`. Usa siempre `load_settings`/`save_settings` y `rule_level(settings, id)`. Si añades una clave, hazla aditiva en `DEFAULT_SETTINGS`, `default_settings()` y `_clean`.
- **Entorno `env`**: lo construye `evaluate` a partir de `data.rules_state` / `data.club_realism`:
  - `squad`, `start` (= `seasonStart`), `arrivals` y `arrival_players`;
  - `spent`, `earned` y `budget_start` (el presupuesto de ahora menos lo que movió cada movimiento, `budgetFee`);
  - `movements` (con `window`) y `extra_slots`.
  - Si tu regla necesita un dato nuevo, añádelo a `env` en un solo sitio.
- **Historias** (`stories.py → STORIES`):
  - cada historia: `title`, `tagline`, `description`, `budget` (factor por nivel), `tier` (ajuste de exigencia), `rules` (retos) y `objectives` (objetivos de la junta que sustituyen a los de su categoría);
  - cada reto u objetivo es `{id?, title?, category?, importance?, kind, p: _p(baja, media, alta), q?, text}`, con `{p}`, `{q}` y `{pct}` en el texto;
  - la comprobación va en `check(item, p, env, q)` → `(True|False|None, detalle)`, con `None` = a criterio; la medida, en `measures`.
  - La historia «Personalizado» (`MIX_STORY = "custom"`) deja elegir retos de todas (`build_mix_rules`, `settings["on"]`).
- **Objetivos de la junta** (`realism.board_objectives`): se calculan por tier, prestigio, liga y presupuesto; las historias sustituyen Finanzas, Cantera y Marca. El seguimiento se hace contra `seasonStart` (se reinicia al pasar de temporada). La masa salarial sale de `game_context.wage_bill`.

## Pasos para una regla base nueva

1. Id nuevo en `BASE_RULE_IDS` (el orden es el de la página).
2. Construye la regla en `evaluate` con sus tres niveles. El texto de cada nivel debe decir el límite en claro («Como mucho 3 fichajes en verano»).
3. Estado en `_check` con textos coherentes: ok «Llevas X de Y», warn «Has agotado…», bad «Te pasas: …».
4. Si se puede medir con un número: `_measures` (entra sola en retos en peligro, en la Bandeja con `_trigger_risk` y la promesa `rule_ok`, y en el resumen IA de retos).
5. Si el usuario puede editar el límite: `_base_editable` y `_apply_user_values`.
6. Si la regla limita el Mercado (cupos, topes de sueldo o traspaso): `_market_limits`, que leen `data.annotate_feasibility` y el Mercado.
7. Si cambia el paso de temporada (como `renovaciones` y `junta`): helper con nivel → valor (estilo `renewal_age_limit`, `board_cut`) y úsalo en `main.squad_editor_post` (`advance`).
8. ¿Debe preguntarse al cerrar la temporada? Las `manual` (salvo `junta`) entran solas en `season_close.questions` con `RULE_EFFECTS`.
9. Front: `views/realism.js` pinta las reglas desde la respuesta. Solo hace falta tocarlo si añades un tipo de campo o de pantalla.

## Pasos para un reto u objetivo de historia nuevo

1. Añade el item a `STORIES[<historia>]["rules"]` u `["objectives"]` con `kind` nuevo o existente y `_p(...)` con los tres niveles.
2. Si el `kind` es nuevo: rama en `check` (con detalle que nombre a los jugadores implicados, como hacen `arrival_age_max` y los demás), formato en `_format` si usa algo más que `{p}`/`{q}`/`{pct}`, y medida en `measures` si es numérico.
3. Si debe poder editarse: `editable`.
4. `story_applies` si la historia no encaja con todos los clubes (y su `why`).
5. Un objetivo `manual` se pregunta al cerrar la temporada.

## Lo que se mueve al guardar ajustes (`POST /api/rules-settings`)

- Cambia el `mtime` de `rules.json`, así que la huella de `ai_jobs` cambia y Ojeador y Director salen «Desactualizada». También queda viejo `retos_ia.json` (`challenge_ai`).
- El factor de presupuesto de la historia solo cuenta si el usuario no ha fijado presupuesto en el Editor.
- El front (`saveRulesSettings`) limpia el memo y lanza `career-data-changed`.

## Comprobación

- Una regla nueva no debe romper partidas sin `rules.json` ni con `rules.json` antiguos: prueba con `default_settings()`.
- Prueba los tres niveles y «Personalizada» en una copia (`probar-en-copia`): estado ok, warn y bad, retos en peligro y mensaje de la Bandeja si es medible.
- Añade un test (en `backend/tests/test_inbox_rules.py`, o en un nuevo `test_rules_engine.py` con el mismo estilo de script) que llame a `evaluate` con un `env` en memoria.
- CAMBIOS.md: la regla en palabras del jugador, los tres niveles y un ejemplo con el FC Ural.
