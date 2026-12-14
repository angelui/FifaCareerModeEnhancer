import { escapeHtml } from "../ui.js";

/*
 * Piezas comunes de la interfaz (sistema de paneles, fase 1).
 * Todas las vistas deberían pintar con estas funciones para que un mismo tipo de panel
 * se vea igual en todas las páginas. Los estilos están en panels.css.
 */

/**
 * Panel: cabecera (título + subtítulo + acciones a la derecha), cuerpo y pie opcional.
 * `title`, `sub` se escapan; `actions`, `body` y `foot` son HTML ya preparado.
 * tone: "" | "ok" | "warn" | "bad" | "accent" (borde de color arriba).
 */
export function panel({ title = "", sub = "", actions = "", body = "", foot = "", tone = "", flush = false, cls = "", id = "" } = {}) {
  const classes = ["card", "ui-panel", tone ? `ui-panel-${tone}` : "", flush ? "ui-panel-flush" : "", cls].filter(Boolean).join(" ");
  const head =
    title || actions
      ? `<header class="card-head ui-panel-head">
          <div class="ui-panel-titles">${title ? `<h2>${escapeHtml(title)}</h2>` : ""}${sub ? `<p class="ui-panel-sub">${escapeHtml(sub)}</p>` : ""}</div>
          ${actions ? `<div class="ui-panel-actions">${actions}</div>` : ""}
        </header>`
      : "";
  return `<section class="${classes}"${id ? ` id="${escapeHtml(id)}"` : ""}>${head}<div class="ui-panel-body">${body}</div>${foot ? `<footer class="ui-panel-foot">${foot}</footer>` : ""}</section>`;
}

/**
 * Sección de página: título fuera de las tarjetas que agrupa varias tarjetas (p. ej. «Eventos de temporada»).
 * `title`, `sub` se escapan; `actions` y `body` son HTML.
 */
export function section({ title = "", sub = "", actions = "", body = "", cls = "" } = {}) {
  return `<section class="ui-section${cls ? ` ${cls}` : ""}">
      <header class="ui-section-head">
        <div>${title ? `<h2>${escapeHtml(title)}</h2>` : ""}${sub ? `<p class="ui-section-sub">${escapeHtml(sub)}</p>` : ""}</div>
        ${actions ? `<div class="ui-panel-actions">${actions}</div>` : ""}
      </header>
      ${body}
    </section>`;
}

/** Etiqueta. tone: "" | "ok" | "warn" | "bad" | "info" | "accent". */
export function tag(text, tone = "") {
  return `<span class="ui-tag${tone ? ` ui-tag-${tone}` : ""}">${escapeHtml(text)}</span>`;
}

/**
 * Aviso. tone: "info" | "ok" | "warn" | "bad".
 * `body` es HTML ya preparado; `title` se escapa.
 */
export function notice({ tone = "info", title = "", body = "" } = {}) {
  return `<div class="ui-notice ui-notice-${tone}" role="note">${title ? `<p class="ui-notice-title">${escapeHtml(title)}</p>` : ""}${body}</div>`;
}

/** Estado vacío: «no hay datos», con acción opcional (HTML). */
export function emptyState(text, action = "") {
  return `<div class="empty-state ui-empty"><p>${escapeHtml(text)}</p>${action}</div>`;
}

/**
 * Error de carga con botón «Reintentar». El botón vuelve a pintar la sección actual
 * (mismo evento que «Actualizar datos»), así que no hace falta conectar nada en cada vista.
 */
export function errorState(message, { title = "No se pudo cargar" } = {}) {
  return `<div class="ui-error" role="alert">
      <div><p class="ui-error-title">${escapeHtml(title)}</p><p class="ui-error-detail">${escapeHtml(message || "Error desconocido.")}</p></div>
      <button type="button" class="btn btn-ghost btn-sm" data-ui-retry>Reintentar</button>
    </div>`;
}

document.addEventListener("click", (event) => {
  if (!event.target.closest?.("[data-ui-retry]")) return;
  window.dispatchEvent(new Event("career-refresh"));
});

/**
 * Avisos de la página: van en el hueco fijo de la cabecera (section-shell) y no empujan el contenido.
 * Se muestran plegados en una línea; al abrirlos se despliegan por encima de la página.
 * `key` evita duplicados si la vista vuelve a pintar.
 */
export function setViewNotice(key, { tone = "warn", summary = "", body = "" } = {}) {
  const slot = document.querySelector("[data-view-notices]");
  if (!slot) return false;
  slot.querySelector(`[data-notice-key="${CSS.escape(key)}"]`)?.remove();
  if (!summary && !body) return true;
  slot.insertAdjacentHTML(
    "beforeend",
    `<details class="ui-view-notice ui-notice-${tone}" data-notice-key="${escapeHtml(key)}">
      <summary>${escapeHtml(summary)}</summary>
      <div class="ui-view-notice-body">${body}</div>
    </details>`,
  );
  return true;
}

/**
 * Mensaje breve que aparece abajo y se va solo (guardado, actualizado, error de una acción).
 * `html` debe venir ya escapado. tone: "ok" | "bad" | "info".
 */
export function toast(html, tone = "ok", { ms } = {}) {
  let stack = document.getElementById("ui-toasts");
  if (!stack) {
    stack = document.createElement("div");
    stack.id = "ui-toasts";
    stack.className = "ui-toasts";
    stack.setAttribute("aria-live", "polite");
    document.body.appendChild(stack);
  }
  const item = document.createElement("div");
  item.className = `ui-toast ui-toast-${tone}`;
  item.innerHTML = `<span>${html}</span><button type="button" class="ui-toast-close" aria-label="Cerrar">×</button>`;
  const close = () => {
    item.classList.add("is-leaving");
    window.setTimeout(() => item.remove(), 200);
  };
  item.querySelector("button").addEventListener("click", close);
  stack.appendChild(item);
  window.setTimeout(close, ms ?? (tone === "bad" ? 9000 : 4000));
}
