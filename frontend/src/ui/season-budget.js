import { postSquadEditor } from "../api.js";
import { escapeHtml } from "../ui.js";
import { formatMoney } from "../views/section-shell.js";

/*
 * Último pop-up al pasar de temporada: después del resumen y la celebración (si la hay), antes
 * de soltar al jugador en el mercado de verano. Un texto breve cierra la temporada que se va
 * como recuerdo y dos campos fijan el presupuesto de fichajes y el salario disponible de la
 * temporada nueva (ya traen lo que tenía la plantilla al pasar de temporada). Es modal: solo se
 * cierra guardando, para asegurar que el presupuesto queda fijado antes de fichar o vender.
 */

const esc = (v) => escapeHtml(v ?? "");

function card(review) {
  const n = review.next ?? {};
  const bridge = (review.bridge ?? []).map((t) => `<p>${esc(t)}</p>`).join("");
  return `
    <div class="app-dialog-header sb-header">
      <p class="sr-kicker">Antes de empezar</p>
      <h3 id="sb-title">Presupuesto de la ${esc(review.newSeason ?? "temporada")}</h3>
    </div>
    <div class="app-dialog-body sb-body">
      <div class="sb-bridge">${bridge}</div>
      <div class="sb-fields">
        <label class="field"><span>Presupuesto de fichajes (€)</span><input class="form-control" type="number" min="0" step="100000" id="sb-transfer" value="${esc(n.budget ?? 0)}" /></label>
        <label class="field"><span>Salario disponible (€/semana)</span><input class="form-control" type="number" min="0" step="500" id="sb-wage" value="${esc(n.wageBudget ?? 0)}" /></label>
      </div>
      <p class="muted small">Ahora mismo: ${esc(formatMoney(n.budget ?? 0))} de fichajes y ${esc(formatMoney(n.wageBudget ?? 0))}/sem de salario.</p>
      <p class="small status-error" id="sb-status" aria-live="polite" hidden></p>
      <div class="app-dialog-actions"><button type="button" class="btn btn-primary" id="sb-save">Empezar la ${esc(review.newSeason ?? "temporada")}</button></div>
    </div>`;
}

/**
 * Abre el pop-up. onSaved(result) recibe la vista del Editor ya actualizada (igual que
 * postSquadEditor), para que quien lo abre pueda repintar sin esperar a la siguiente pantalla.
 */
export function openSeasonBudget(career, review, { onSaved } = {}) {
  if (!review) return;
  document.getElementById("season-budget-overlay")?.remove();
  const overlay = document.createElement("div");
  overlay.id = "season-budget-overlay";
  overlay.className = "app-dialog-overlay";
  overlay.innerHTML = `<div class="app-dialog season-budget" role="dialog" aria-modal="true" aria-labelledby="sb-title">${card(review)}</div>`;
  document.body.appendChild(overlay);
  document.body.classList.add("app-dialog-open");
  const box = overlay.querySelector(".season-budget");
  const close = () => {
    overlay.remove();
    document.body.classList.remove("app-dialog-open");
  };
  box.querySelector("#sb-save").addEventListener("click", async () => {
    const btn = box.querySelector("#sb-save");
    const status = box.querySelector("#sb-status");
    btn.disabled = true;
    status.hidden = true;
    try {
      const result = await postSquadEditor(career, "budget", {
        maxTransfer: Number(box.querySelector("#sb-transfer").value || 0),
        maxWage: Number(box.querySelector("#sb-wage").value || 0),
      });
      close();
      onSaved?.(result);
    } catch (error) {
      status.hidden = false;
      status.textContent = error.message || "No se pudo guardar el presupuesto.";
      btn.disabled = false;
    }
  });
  box.querySelector("#sb-transfer")?.focus();
}
