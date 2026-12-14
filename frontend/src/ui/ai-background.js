import { clearApiMemo, fetchAiBackground, fetchChallengeSummary, generateChallengeSummary } from "../api.js";
import { escapeHtml } from "../ui.js";

/*
 * Estado de la IA y botón «Actualizar datos».
 *
 * La IA ya no se ejecuta sola: cada parte del Despacho IA tiene su botón «Ejecutar IA» y la
 * última generación queda guardada en la partida. Cuando cambias datos (Editor, fichajes,
 * reglas…), se enciende «Actualizar datos»: al pulsarlo se recargan todas las secciones con
 * los datos nuevos y el Despacho IA avisa de qué generaciones han quedado desactualizadas,
 * pero no lanza nada hasta que tú lo pidas.
 */

let state = { key: null, career: null, status: null, pending: false };

const keyOf = (career) => `${career.edition}|${career.team}|${career.profileId ?? "default"}`;

export function getAiBackground() {
  return state.status;
}

function publish(status) {
  state.status = status;
  renderIndicator();
  window.dispatchEvent(new CustomEvent("ai-background-status", { detail: status }));
}

export async function refreshAiBackground() {
  if (!state.career) return;
  const key = state.key;
  try {
    const status = await fetchAiBackground(state.career);
    if (key === state.key) publish(status);
  } catch {
    // Sin backend no hay nada que mostrar; se reintenta en el próximo cambio.
  }
}

/*
 * Resumen IA del tipo de reto. Es la única IA que se lanza con «Actualizar datos», y solo si
 * los retos han cambiado desde el último resumen. El resultado llega con el evento
 * «challenge-summary» ({ state: "running" | "done" | "error", ... }).
 */
let challengeRun = null;

export function getChallengeSummaryRun() {
  return challengeRun;
}

function publishChallenge(detail) {
  challengeRun = detail;
  window.dispatchEvent(new CustomEvent("challenge-summary", { detail }));
}

export async function runChallengeSummary(career = state.career, { force = false } = {}) {
  if (!career || challengeRun?.state === "running") return;
  try {
    if (!force) {
      const current = await fetchChallengeSummary(career);
      if (!current.stale) return;
    }
    publishChallenge({ state: "running" });
    const result = await generateChallengeSummary(career);
    publishChallenge({ state: "done", result });
  } catch (error) {
    publishChallenge({ state: "error", message: error.message });
  }
}

/** Botón «Actualizar datos»: recarga todas las secciones y, si cambiaron los retos, pide su resumen IA. */
export function applyDataUpdate() {
  clearApiMemo();
  state.pending = false;
  renderIndicator();
  refreshAiBackground();
  window.dispatchEvent(new CustomEvent("career-refresh"));
  runChallengeSummary();
}

export function initAiBackground(career) {
  const key = keyOf(career);
  if (state.key === key) {
    renderIndicator();
    return;
  }
  state = { key, career, status: null, pending: false };
  renderIndicator();
  refreshAiBackground();
}

window.addEventListener("career-data-changed", () => {
  state.pending = true;
  renderIndicator();
  window.setTimeout(refreshAiBackground, 300);
});

export function aiStatusLine(status) {
  if (!status) return { tone: "off", html: "Comprobando la IA…" };
  const total = status.tools?.length ?? 5;
  const done = status.done?.length ?? 0;
  if (status.stale) {
    const n = status.staleTools?.length ?? 0;
    return { tone: "stale", html: `IA desactualizada (${n}/${done})` };
  }
  if (done) return { tone: "ok", html: `IA al día (${done}/${total} generadas)` };
  return { tone: "off", html: "IA sin ejecutar" };
}

function renderIndicator() {
  const slot = document.getElementById("ai-bg-indicator");
  if (!slot) return;
  const line = aiStatusLine(state.status);
  slot.innerHTML = `
    <div class="ai-bg-line ai-bg-${line.tone}">
      <span class="ai-bg-dot"></span><span>${line.html}</span>
    </div>
    <button type="button" class="ai-refresh-btn ${state.pending ? "is-lit" : ""}" data-ai-refresh
      title="${state.pending ? "Has cambiado datos: recarga todas las secciones con ellos. Si cambiaste los retos, la IA resume el tipo de reto." : "Recarga todas las secciones con los datos actuales de la partida."}">Actualizar datos</button>`;
  slot.querySelector("[data-ai-refresh]")?.addEventListener("click", applyDataUpdate);
}

// Compatibilidad con código antiguo: ya no regenera nada en segundo plano.
export const regenerateAi = applyDataUpdate;
