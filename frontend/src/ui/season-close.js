import { answerSeasonClose, fetchSeasonClose } from "../api.js";
import { escapeHtml } from "../ui.js";

/*
 * Pop-ups seguidos de cierre de temporada: antes de pasar de temporada se contesta, uno a uno,
 * lo que la app no puede comprobar (promesas de palabra, retos «a tu criterio», objetivos de la
 * junta sin seguimiento, encargos de la bandeja y tus objetivos). Cada respuesta se aplica al
 * momento con sus consecuencias. Si cierras la secuencia, no se pasa de temporada (lo ya
 * contestado se queda contestado).
 */

const esc = (v) => escapeHtml(v ?? "");
const KIND_ICON = { division: "↕️", promise: "🤝", rule: "📜", board: "🏛️", inbox_objective: "📬", own: "🎯" };

function effects(list, tone) {
  return list?.length ? `<span class="sc-eff sc-${tone}">${list.map(esc).join(", ")}</span>` : `<span class="sc-eff muted">sin efecto</span>`;
}

/** Respuestas propias de la pregunta (p. ej. la división) o, si no trae, Sí / A medias / No. */
function options(q) {
  if (q.options?.length) {
    return q.options.map((o) => `<li><button type="button" class="btn btn-ghost" data-sc="${esc(o.value)}">${esc(o.label)}</button> ${o.effects?.length ? effects(o.effects, o.value === "up" ? "up" : "down") : ""}</li>`).join("");
  }
  return `
        <li><button type="button" class="btn btn-primary" data-sc="yes">Sí, lo cumplí</button> ${effects(q.ifYes, "up")}</li>
        ${q.partial ? `<li><button type="button" class="btn btn-ghost" data-sc="partial">A medias</button> ${effects(q.ifPartial, "mid")}</li>` : ""}
        <li><button type="button" class="btn btn-ghost" data-sc="no">No</button> ${effects(q.ifNo, "down")}</li>`;
}

function card(q, index, total) {
  return `
    <div class="app-dialog-header">
      <p class="sr-kicker">Cierre de temporada · ${index + 1} de ${total}</p>
      <h3 id="sc-title"><span aria-hidden="true">${KIND_ICON[q.kind] ?? "•"}</span> ${esc(q.title)}</h3>
    </div>
    <div class="app-dialog-body">
      <p class="sc-text">${esc(q.text)}</p>
      ${q.context ? `<p class="muted small">${esc(q.context)}</p>` : ""}
      <ul class="sc-options">${options(q)}</ul>
      <p class="small" id="sc-status" aria-live="polite"></p>
      <div class="sc-progress" aria-hidden="true"><span style="width:${Math.round(((index) / total) * 100)}%"></span></div>
      <div class="app-dialog-actions"><button type="button" class="btn btn-ghost" data-sc-cancel>Ahora no (no pasar de temporada)</button></div>
    </div>`;
}

/** Devuelve true si no queda nada por contestar (se puede pasar de temporada). */
export async function runSeasonClose(career) {
  let data;
  try {
    data = await fetchSeasonClose(career);
  } catch {
    return true; // sin preguntas que cargar: no se bloquea el paso de temporada
  }
  const todo = (data.questions ?? []).filter((q) => !q.answer);
  if (!todo.length) return true;

  const overlay = document.createElement("div");
  overlay.id = "season-close-overlay";
  overlay.className = "app-dialog-overlay";
  overlay.innerHTML = `<div class="app-dialog season-close" role="dialog" aria-modal="true" aria-labelledby="sc-title"></div>`;
  document.body.appendChild(overlay);
  document.body.classList.add("app-dialog-open");
  const box = overlay.querySelector(".season-close");

  const finish = (ok) => {
    overlay.remove();
    document.body.classList.remove("app-dialog-open");
    return ok;
  };

  for (let i = 0; i < todo.length; i += 1) {
    const q = todo[i];
    box.innerHTML = card(q, i, todo.length);
    box.querySelector("[data-sc]")?.focus();
    // eslint-disable-next-line no-await-in-loop
    const verdict = await new Promise((resolve) => {
      box.querySelectorAll("[data-sc]").forEach((b) => b.addEventListener("click", () => resolve(b.getAttribute("data-sc"))));
      box.querySelector("[data-sc-cancel]").addEventListener("click", () => resolve(null));
    });
    if (!verdict) return finish(false);
    box.querySelectorAll("button").forEach((b) => (b.disabled = true));
    try {
      // eslint-disable-next-line no-await-in-loop
      const res = await answerSeasonClose(career, q.key, verdict);
      const status = box.querySelector("#sc-status");
      status.innerHTML = res.applied?.length ? `Aplicado: <strong>${res.applied.map(esc).join(", ")}</strong>` : "Apuntado.";
      // eslint-disable-next-line no-await-in-loop
      await new Promise((r) => window.setTimeout(r, 900));
    } catch (error) {
      box.querySelector("#sc-status").innerHTML = `<span class="status-error">${esc(error.message || "No se pudo guardar.")}</span>`;
      box.querySelectorAll("button").forEach((b) => (b.disabled = false));
      i -= 1; // se repite la misma pregunta
      // eslint-disable-next-line no-await-in-loop
      await new Promise((r) => window.setTimeout(r, 1500));
    }
  }
  window.dispatchEvent(new CustomEvent("inbox-changed", { detail: {} }));
  return finish(true);
}
