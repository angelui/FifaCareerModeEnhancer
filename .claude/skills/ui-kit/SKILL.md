---
name: ui-kit
description: Componentes, estilos y patrones compartidos del frontend de FIFA Career Companion (Vite + JS sin framework, frontend/src). Úsala al crear o cambiar una pantalla, panel, tabla, formulario, botón, aviso o pop-up para reutilizar las piezas comunes (ui/components.js, ui.js, section-shell, section-nav, section-loader, table-sort, position-filter, combobox, player-detail) y las variables de styles.css/panels.css, en lugar de copiar HTML o CSS.
---

# Kit de interfaz

Regla: **antes de escribir HTML o CSS nuevo, busca la pieza que ya existe.** Un mismo tipo de panel debe verse igual en todas las páginas. Lee también `fifa-cm-dev` (sección «Nueva sección del menú» y «Textos de la interfaz»).

## Piezas en JS

**`ui.js`**
- `escapeHtml(v)`: úsalo en **todo** dato que pintes.
- `icon(nombre, clase)` (iconos en `icons`), `button(label, {variant: primary|ghost|danger|link, className, attrs})`.
- `ratingBadge(valor)` y `ratingClass` (color de la media), `stars(n)`.
- `clubHue`/`clubInitials` (escudo genérico), `foldText` (búsqueda sin tildes), `nationalitiesToShow`.

**`ui/components.js`** (sistema de paneles; estilos en `panels.css`)
- `panel({title, sub, actions, body, foot, tone: ""|ok|warn|bad|accent, flush, cls, id})`.
- `section({title, sub, actions, body})`: sub-bloque dentro de un panel.
- `tag(texto, tone)`, `notice({tone: info|ok|warn|bad, title, body})`.
- `emptyState(texto, acción)`, `errorState(mensaje)`: trae «Reintentar», que relanza la sección.
- `setViewNotice(key, {tone, summary, body})`: aviso plegable en la cabecera de la vista.
- `toast(html, tone, {ms})`.

**Estructura de sección**
- `views/section-shell.js`:
  - `renderSectionShell({career, title, description, content | panes, defaultPane, navId, actions})`;
  - `formatMoney` («1,5 M€»), `renderStatus`;
  - `renderClubPicker`/`bindClubPicker`, `renderPlayerTable`.
- `ui/section-nav.js`: `renderSectionNav(panes, activo, navId)` y `bindSectionNav(root, {onActivate, defaultPane})`. Las pestañas se recuerdan; se pinta al activar.
- `ui/section-loader.js`: `runSectionLoader(scope, root, task, {message, detail})`, `renderCareerRequiredPanel`, `assertCareerReady`.
- `ui/loading.js`: `renderLoadingPanel`, `runWithLoading`, `startLoadTimer`.
- `section-scope.js`: `beginSectionScope()` → `scope.isActive()` tras cada `await`.

**Tablas, filtros y jugadores**
- `ui/table-sort.js`:
  - `nextSort`, `orderRows(items, state, columns, valueOf)`;
  - `sortButton(column, state)`, `paintSortIndicators`;
  - `positionRank`, `SORT_TITLE` (descendente → ascendente → original).
- `ui/position-filter.js`: `renderPositionFilter(id)` + `bindPositionFilter(scope, id, onChange)` (`POSITION_OPTIONS`).
- `ui/combobox.js`: `renderCombobox` + `mountCombobox(idPrefix, opciones)` para buscar clubes o jugadores; `formatLoadError`.
- `ui/player-detail.js`: `playerLink(player)` abre la ficha; llama a `rememberPlayers(lista)` al pintar.
- `ui/genai.js`: `bindGenAiButton({btn, statusRoot, career, scope, onSuccess})` para botones de IA, y `renderGenAiStatus`.

**Diálogos ya hechos (no dupliques):**
- `ui/event-dialog.js`: sucesos;
- `ui/season-close.js`: preguntas de cierre;
- `ui/season-review.js`: resumen de temporada;
- `ui/career-chat.js`: chat;
- `ui/story-notices.js`;
- `ui/season-path.js`: ruta de la temporada.

## Estilos

- Variables en `styles.css :root`:
  - fondos: `--bg`, `--bg-elevated`, `--bg-card`, `--bg-soft`;
  - líneas y texto: `--line`, `--line-strong`, `--text`, `--text-muted`;
  - colores: `--accent` (verde), `--gold`, `--danger`, `--warn`, `--info`;
  - color del club: `--club-hue`, `--club`, `--club-soft`;
  - radios: `--radius`, `--radius-sm`; fuentes: `--font-sans`, `--font-display`.
- En `panels.css`: espacios `--space-1…6`, panel `--panel-pad-*` y `--panel-gap`, radios `--r-sm|md|lg`, etiquetas `--tag-*`.
- **No pongas colores ni medidas a mano**: usa las variables. Tonos: ok = `--accent`, warn = `--warn`, bad = `--danger`, info = `--info`.
- Clases existentes:
  - botones: `.btn` + `.btn-primary|ghost|danger|link`, tamaños `.btn-sm|xs`, `.btn-icon`;
  - `.ui-tag`, `.pill`, `.segmented` / `.seg-group`, `.form-group`, `.form-control`, `.filter-bar`, `.data-table`, `.empty-state`.
- CSS de una vista: añade al final de `styles.css` un bloque con comentario `/* ── Nombre de la vista ── */` y prefijo propio (`.ib-` Bandeja, `.ed-` Editor, `.gctx-` Contexto…). Si es grande, crea un `.css` y lo importas en `main.js` (como `season-path.css`).
- `styles.css` ya tiene reglas duplicadas (`.btn-primary`, `.data-table`, `.rating`, `.pill`). Al tocar una, busca todas sus definiciones (`grep -n "^\.btn-primary" frontend/src/*.css`) antes de cambiarla.

## Patrón de vista

```js
import { escapeHtml } from "../ui.js";
import { panel, emptyState } from "../ui/components.js";
import { renderSectionShell } from "./section-shell.js";
import { bindSectionNav } from "../ui/section-nav.js";
import { runSectionLoader } from "../ui/section-loader.js";
import { beginSectionScope } from "../section-scope.js";

export function renderMiVista({ career }) {
  return renderSectionShell({ career, title: "Mi vista", description: "Qué ves aquí, en una frase.",
    panes: [{ id: "uno", label: "Uno" }, { id: "dos", label: "Dos" }], defaultPane: "uno", navId: "mi-nav" });
}

export function bindMiVista({ career }) {
  const scope = beginSectionScope();
  bindSectionNav("mi-nav", {
    onActivate: async (paneId) => {           // se llama una vez por pestaña, al abrirla
      const root = document.querySelector(`[data-pane-panel="${paneId}"]`);
      const data = await runSectionLoader(scope, root, () => fetchAlgo(career), { message: "Cargando…" });
      if (!data || !scope.isActive()) return;   // runSectionLoader pinta la carga y el error; el resultado lo pintas tú
      root.innerHTML = data.items.length ? panel({ title: "…", body: "…" }) : emptyState("Aún no hay nada.");
    },
  });
}
```

`bindSectionNav` acepta el id o el elemento y llama a `onActivate(paneId)` solo la primera vez que se abre cada pestaña. `runSectionLoader` devuelve el resultado de la tarea (o `null` si cambiaste de sección) y, si falla, pinta `errorState`. Mira una vista parecida (`views/academy.js`, `views/realism.js`) antes de copiar el patrón.

## Comprobar en el navegador

- Arranca el front y el backend si no lo están, o usa los que ya corren; no pares lo que no arrancaste. Usa una copia de la partida (`probar-en-copia`).
- Mira la vista a 1280 px y a 375 px (móvil), con la consola sin errores.
- Prueba el estado vacío, el de error (backend parado o 400) y el de carga.
