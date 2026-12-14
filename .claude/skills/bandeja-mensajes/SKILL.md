---
name: bandeja-mensajes
description: Cómo añadir o cambiar mensajes, sucesos, promesas, voces, disparadores y efectos de la Bandeja de FIFA Career Companion (backend/app/inbox.py, event_voices.py, career_story.py; frontend views/inbox.js, ui/event-dialog.js, ui/inbox-badge.js). Úsala cuando el cambio toque la Bandeja, la Historia, los medidores Junta/Vestuario/Afición, las promesas, los sucesos manuales, los rivales o la redacción con IA de los mensajes.
---

# Bandeja: mensajes, sucesos y promesas

Principio: **el motor decide, la IA redacta.** Cada mensaje nace con un texto de plantilla, unas `facts` y unas opciones con efectos ya fijados por el motor. La IA (Ollama) solo reescribe el cuerpo. Si la IA falla o tarda, se queda la plantilla. Nada de lo que escriba la IA cambia los efectos.

Lee también `fifa-cm-dev` (sobre todo `references/cadenas-de-efectos.md`, apartados «Lo común», J y K) y, para probar, `probar-en-copia`.

## Topes (constantes al principio de `inbox.py`; no los cambies sin decirlo en CAMBIOS.md)

| Constante | Valor | Qué limita |
|---|---|---|
| `METER_STEP_MAX` | 15 | lo máximo que mueve un medidor un solo efecto |
| `BUDGET_STEP_PCT` | 0,10 | un efecto de presupuesto, sobre `budgetRef` |
| `BUDGET_TOTAL_PCT` | 0,25 | la suma de una temporada (`budgetSeason`) |
| `METER_DRIFT` | 0,40 | al pasar de temporada, los medidores se acercan a 50 |
| `BOARD_MARK_POINTS` | 4 | copa o liga marcada por un suceso: Junta ±4 en el balance final |
| `MAX_PENDING` | 12 | mensajes pendientes a la vez |
| `MAX_NEW_PER_SYNC` | 4 | mensajes automáticos nuevos por revisión |
| `AI_EVENT_DEADLINE_SEC` | 40 | espera máxima a la IA en un suceso |

Las ventas de figuras y los mensajes `move_*` son urgentes y no esperan hueco. Los demás esperan; si cae uno `youth`, se le devuelve el turno.

## Piezas para construir un mensaje

- `_message(ctx, key=, kind=, sender=, subject=, body=, facts=[...], options=[...], extra={...})`:
  - `key` es **único y estable** (p. ej. `youth:{id}:{offset}`); se guarda en `state["fired"]` para no repetirlo;
  - `sender`: `president`, `captain`, `fans`, `press` o `agent` (`SENDERS`); con voz variada, `event_voices.speaker`;
  - `facts`: datos verdaderos que la IA debe conservar (lo comprueban `_keeps_facts` y `_keeps_core`).
- `option(id, "Texto de la respuesta", [efectos], stance)`:
  - `stance` es una frase corta con la postura, para la IA y el historial;
  - pon **tres opciones** con posturas distintas (una calmada, una ambiciosa, una polémica) y que ninguna sea gratis.
- Efectos (siempre por helper, nunca diccionarios a mano):
  - `meter("board"|"dressing"|"fans", ±n)`;
  - `_budget_effect(state, pct)`: positivo = dinero extra, que caduca al cerrar el mercado si no se gasta;
  - `_bonus_effect(state, pct)`;
  - `_promise_effect(kind, texto, due, edition, player=, target=, kept=[...], broken=[...])`, con `kind` en `keep|sell|loan|renew|minutes|signing|position|rule_ok|derby|cup`;
  - `_word_promise(wkind, texto, due, edition, sender=, kept=, broken=)`: promesas de palabra que se preguntan al cierre (`season_close`);
  - `_rule_effect("no_sell", player, until, edition)`;
  - `_restriction_effect(kind, due, edition, value)`, con `kind` en `no_signing|wage_cap|u23`;
  - `_objective_effect(texto, check, due, edition, kept, broken)`;
  - `_mood_effect(player, "unhappy"|"wants_out"|…, razón)`;
  - `_chain_effect(due, edition, sender, asunto, cuerpo, facts, [opciones])`: mensaje que llega en el siguiente cierre.
- Plazos: `next_closure(offset, window)` (siguiente cierre) o `{"offset": o, "moment": "end"}`.

## Añadir un disparador automático

1. Escribe `_trigger_<nombre>(state, ctx, edition) -> list[dict]` en `inbox.py`, junto a los demás. Usa `ctx` (`_context`: plantilla, `game`, `progression`, `standings`…), no leas archivos a mano.
2. Evita repeticiones: comprueba `key in state["fired"]` (y un marcador por ventana si debe salir una vez por ventana, como `youthwin:`).
3. Regístralo en la tupla de lambdas de `sync` (después de `_trigger_profile`). Cada disparador va en `try/except`: uno roto apunta un aviso en el historial y no tumba la Bandeja.
4. Si la acción que lo provoca viene del Editor, comprueba que esa acción llama a `_inbox_sync_later` en `main.py`. Si no, el mensaje llegará al abrir Bandeja, Inicio o Historia.
5. Si el mensaje encaja en la ruta de la temporada (`inbox_clear`) o en un hito, revisa `season_path.MILESTONES`.

## Añadir un tipo de suceso manual

1. `EVENT_TYPES` en `inbox.py`: `label`, `hint` (sin cifras de impacto: «El impacto lo sabrás al responder») y `fields` (`select`, `number`, `text`, `textarea`, `club` o `player`). El formulario lo pinta solo `ui/event-dialog.js`.
2. Rama `if etype == "..."` en `add_event`:
   - limpia los campos con `_text_field` y los límites;
   - fija el impacto del suceso en `effects` (se suma a cada respuesta con `_fold_meters` y queda en `eventBase` para poder deshacerlo);
   - marca objetivos de la junta con `_mark_board` si corresponde;
   - crea 1 o 2 mensajes con `key=f"ev:{eid}:<quién>"` y `extra={"event": eid}`.
3. Voces: añade en `event_voices.VOICES` la clave `"<tipo>.<sender>"` (o `"<tipo>.<variante>.<sender>"`) con `q` (variantes de la pregunta) y `a` (variantes por id de respuesta, que deben ser **los mismos ids** que fija el motor). Placeholders con `{llave}`; `render` y `_safe` toleran los que falten. Seguimientos en `FOLLOWUPS`.
4. `event_delete` debe poder deshacerlo todo: si guardas algo nuevo en el estado, quítalo también allí.
5. Test en `backend/tests/test_inbox_rules.py`.

## Añadir un tipo de promesa

- Comprobación en `_check_promise`: devuelve `(True|False|None, nota)`; `None` = sin comprobación automática, se pregunta al cerrar.
- Si es de palabra, añádela a `_word_promise` y revisa que `season_close.questions` la pregunte.
- Revisa `_followup_for_promise` (mensaje de seguimiento) y la vista de promesas del front (`views/inbox.js`).

## Texto e IA

- Plantilla en español de España, tratando de usted al entrenador. Remitentes genéricos («El corresponsal de la radio local»), nunca medios ni personas reales.
- Nombres de jugadores, clubes y cifras siempre en `facts`; la IA los debe conservar o se descarta su texto.
- Prompt: `_ai_prompt` o `_event_ai_prompt` + `memory_text` + `event_voices.AI_EXAMPLES` + `genai.STYLE_RULES`. Limpieza con `genai.clean_text`.
- La IA trabaja en un hilo (`_queue_ai` → `_ai_worker`); el mensaje sale como «Recibiendo mensaje…» (`receiving`) y no se puede responder hasta que termine o venza el plazo.

## Frontend

- `views/inbox.js`: lista, respuesta, sucesos, promesas e historial. Tras escribir lanza `inbox-changed`.
- `ui/inbox-badge.js`: contador (`GET /api/inbox/count`, que solo lee), sondeo tras `career-data-changed`.
- `ui/event-dialog.js`: formulario de sucesos a partir de `eventTypes`.
- Si un efecto nuevo cambia `squad.json` (dinero, plantilla), el front debe además hacer `clearApiMemo()` + `career-data-changed` (hoy no lo hace: hueco conocido).
- Historia (`career_story.py`, `views/…` de Historia) lee `chapters`, `history` y `followedArcs`: si añades un tipo de mensaje que cuente una trama, decide su arco allí.

## Antes de terminar

- `python -m backend.tests.test_inbox_rules` en verde.
- Prueba manual en una copia (`probar-en-copia`): crea el suceso, responde las tres opciones (en copias distintas o borrando el suceso), pasa un cierre y comprueba promesas y medidores.
- CAMBIOS.md: qué mensaje nuevo llega, cuándo, quién lo envía, un ejemplo con el FC Ural y qué pasa con las partidas existentes.
