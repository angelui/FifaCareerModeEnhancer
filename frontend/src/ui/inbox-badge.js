import { fetchInboxCount } from "../api.js";

/*
 * Numerito junto a «Bandeja» en el menú: mensajes sin responder de la partida activa.
 * Usa una lectura ligera (/api/inbox/count) que no revisa la partida ni crea mensajes.
 * Se actualiza al cambiar de pantalla o de partida, al responder o apuntar sucesos
 * (evento "inbox-changed"), cuando la bandeja se revisa al abrirla ("inbox-count")
 * y unos segundos después de los cambios del Editor (la revisión va en segundo plano).
 * Además se refresca solo cada 20 s y al volver a la pestaña, estés en la pantalla que estés.
 */

let current = null;
let requestSeq = 0;
let followTimers = [];

function paint(count) {
  const button = document.querySelector('#app-shell .nav-item[data-nav-key="inbox"]');
  if (!button) return;
  let badge = button.querySelector(".nav-badge");
  if (!badge) {
    badge = document.createElement("span");
    badge.className = "nav-badge";
    button.appendChild(badge);
  }
  const n = Math.max(0, Number(count) || 0);
  badge.textContent = n > 99 ? "99+" : String(n);
  badge.classList.toggle("is-zero", n === 0);
  badge.setAttribute("aria-label", n === 1 ? "1 mensaje sin responder" : `${n} mensajes sin responder`);
  badge.title = badge.getAttribute("aria-label");
}

async function refresh() {
  if (!current) return;
  const seq = ++requestSeq;
  const career = current;
  try {
    const { pending } = await fetchInboxCount(career);
    if (seq === requestSeq && career === current) paint(pending);
  } catch {
    /* sin backend: se deja el último número */
  }
}

function followUp() {
  followTimers.forEach((t) => window.clearTimeout(t));
  followTimers = [4000, 12000, 30000].map((ms) => window.setTimeout(refresh, ms));
}

/** Se llama en cada render con la partida activa: pinta y pide el número. */
export function initInboxBadge(career) {
  current = career;
  refresh();
}

window.addEventListener("inbox-changed", (event) => {
  const pending = event.detail?.pending;
  if (typeof pending === "number") paint(pending);
  else refresh();
});
window.addEventListener("inbox-count", (event) => {
  if (typeof event.detail?.pending === "number") paint(event.detail.pending);
});
window.addEventListener("career-data-changed", () => {
  refresh();
  followUp();
});

// Refresco periódico: los mensajes pueden crearse en segundo plano (Editor, mercado, fin de semana…)
// sin que cambie la pantalla ni salte ningún evento.
const POLL_MS = 20000;
window.setInterval(() => {
  if (document.visibilityState === "visible") refresh();
}, POLL_MS);
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") refresh();
});
window.addEventListener("focus", () => refresh());
