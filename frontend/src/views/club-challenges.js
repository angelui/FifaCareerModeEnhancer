import "../club-challenges.css";
import { fetchClubChallenges, saveClubChallenge } from "../api.js";
import { emptyState, errorState, toast } from "../ui/components.js";
import { escapeHtml } from "../ui.js";

/*
 * Pestaña «Retos del club» de Reglas: el deber según el estatus del club, sus temporadas épicas y lo que
 * nunca ha logrado. Los datos y los puntos salen del backend (club_challenges.py); aquí solo se pinta.
 */

const GROUPS = [
  { id: "epic", title: "Temporadas épicas", hint: "Lo mejor que ha hecho el club hasta esta versión del juego. Repítelo." },
  { id: "first", title: "Hacer historia", hint: "Lo que el club no ha logrado nunca, según las fuentes. Da más puntos." },
  { id: "later", title: "Lo que pasó después", hint: "Ocurrió en la realidad después de esta versión del juego. ¿Puedes adelantarte?" },
  { id: "general", title: "Para cualquier club", hint: "Retos generales: completan la lista cuando la historia del club da para poco o no hay datos fiables." },
];
const CATEGORY_ICON = { Dobletes: "🏅", Liga: "🏆", Ascenso: "⬆️", Copa: "🥇", Europa: "🌍", Continental: "🌎" };

// Reglas se repinta entera cuando cambia la partida: se guarda lo último pintado para que no parpadee ni pierda el foco.
let last = { key: "", view: null, focus: null };
const keyOf = (career) => `${career.edition}|${career.team}|${career.profileId ?? "default"}`;

export function clubChallengesTab() {
  return { id: "club", label: "Retos del club", content: `<div data-club-challenges><div class="skeleton skeleton-block"></div></div>` };
}

function switchButton(on, attr, name) {
  return `<button type="button" class="rule-switch ${on ? "is-on" : ""}" role="switch" aria-checked="${on}" aria-label="${escapeHtml(name)}" ${attr}><span class="rule-switch-knob" aria-hidden="true"></span><span class="rule-switch-text">${on ? "Activo" : "Inactivo"}</span></button>`;
}

function renderDuty(view) {
  const { duty, status, division } = view;
  return `
    <section class="card cc-duty ${duty.active ? "is-on" : ""}">
      <header class="card-head">
        <h2>El deber</h2>
        ${switchButton(duty.active, "data-cc-duty", `El deber: ${duty.text}`)}
      </header>
      <p class="cc-status"><span class="story-chip">${escapeHtml(status.label)}</span> <span class="muted small">${escapeHtml(status.text)} Ahora juega en ${escapeHtml(division.label)}.</span></p>
      <p class="cc-goal">${escapeHtml(duty.text)}</p>
      <p class="muted small">${escapeHtml(duty.why)}</p>
      <p class="muted small">${
        duty.active
          ? "Sustituye al objetivo de liga de la junta: cumplirlo suma Junta +4 y fallarlo resta Junta −4."
          : "Si lo activas, sustituye al objetivo de liga de la junta: cumplirlo suma Junta +4 y fallarlo resta Junta −4."
      }</p>
    </section>`;
}

function renderFeat(feat) {
  const done = feat.state === "done";
  const when = feat.when ? `<span class="cc-when">${escapeHtml(feat.when)}</span>` : "";
  return `
    <article class="rule-card cc-feat ${done ? "is-done" : feat.active ? "is-on" : ""}">
      <header class="rule-head">
        <div>
          <p class="cc-cat muted small"><span aria-hidden="true">${CATEGORY_ICON[feat.category] ?? "⚽"}</span> ${escapeHtml(feat.category)} ${when}</p>
          <h3>${escapeHtml(feat.title)}</h3>
        </div>
        ${done ? `<span class="rule-state rule-state-ok">✓ Logrado</span>` : switchButton(feat.active, `data-cc-feat="${escapeHtml(feat.id)}"`, feat.goal)}
      </header>
      <p>${escapeHtml(feat.goal)}</p>
      <p class="story-chips">${
        done ? `<span class="muted small">${escapeHtml(feat.note ?? "")}</span>` : feat.reward.map((r) => `<span class="story-chip">${escapeHtml(r)}</span>`).join("")
      }${feat.again ? `<span class="story-chip">Lo repitió en ${escapeHtml(feat.again)}</span>` : ""}</p>
    </article>`;
}

function render(view) {
  if (!view.available) {
    return emptyState(
      "Tu club aún no tiene retos propios",
      `<p class="muted small">Los tienen los ${escapeHtml(Number(view.clubs).toLocaleString("es-ES", { useGrouping: "always" }))} clubes de FIFA 15 a 22, pero este nombre no está entre ellos. El resto de reglas funciona igual.</p>`,
    );
  }
  const groups = GROUPS.map((g) => ({ ...g, items: view.feats.filter((f) => f.group === g.id) })).filter((g) => g.items.length);
  return `
    ${renderDuty(view)}
    <p class="muted small cc-how">Las hazañas se comprueban solas con la clasificación y las copas que apuntas al cerrar cada temporada. Cuentan desde que las activas, y no pasa nada si no salen.</p>
    ${groups
      .map(
        (g) => `
      <section class="rule-group">
        <h2 class="rule-group-title">${escapeHtml(g.title)}</h2>
        <p class="muted small">${escapeHtml(g.hint)}</p>
        <div class="rule-grid">${g.items.map(renderFeat).join("")}</div>
      </section>`,
      )
      .join("")}
    <details class="cc-sources">
      <summary>De dónde salen los datos</summary>
      ${view.note ? `<p class="muted small">${escapeHtml(view.note)}</p>` : ""}
      <ul class="muted small">${view.sources.map((s) => `<li>${escapeHtml(s.label)}: <a href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.url)}</a></li>`).join("")}</ul>
    </details>`;
}

/** Carga y pinta la pestaña dentro de Reglas. Se llama cada vez que Reglas se vuelve a pintar. */
export async function mountClubChallenges(root, career, scope) {
  const box = root.querySelector("[data-club-challenges]");
  if (!box) return;
  const alive = () => scope.isActive() && box.isConnected;

  const paint = (view) => {
    box.innerHTML = render(view);
    last = { ...last, key: keyOf(career), view };
    if (last.focus && [document.body, null].includes(document.activeElement)) box.querySelector(last.focus)?.focus({ preventScroll: true });
    const send = async (patch, message) => {
      last.focus = patch.feat ? `[data-cc-feat="${CSS.escape(patch.feat)}"]` : "[data-cc-duty]";
      box.querySelectorAll(".rule-switch").forEach((b) => (b.disabled = true));
      try {
        const next = await saveClubChallenge(career, patch);
        if (!scope.isActive()) return;
        last = { ...last, key: keyOf(career), view: next };
        if (box.isConnected) paint(next);
        toast(message);
      } catch (error) {
        if (!alive()) return;
        box.querySelectorAll(".rule-switch").forEach((b) => (b.disabled = false));
        toast(escapeHtml(error.message || "No se pudo guardar."), "bad");
      }
    };
    box.querySelector("[data-cc-duty]")?.addEventListener("click", () => {
      const on = !view.duty.active;
      send({ duty: on }, on ? `Deber activado: «${escapeHtml(view.duty.text)}».` : "Deber quitado: vuelve el objetivo de liga de la junta.");
    });
    box.querySelectorAll("[data-cc-feat]").forEach((button) =>
      button.addEventListener("click", () => {
        const feat = view.feats.find((f) => f.id === button.getAttribute("data-cc-feat"));
        const on = !feat.active;
        send({ feat: feat.id, active: on }, on ? `Reto activado: «${escapeHtml(feat.goal)}».` : "Reto quitado.");
      }),
    );
  };

  if (last.key === keyOf(career) && last.view) paint(last.view);
  else last.focus = null;
  try {
    const view = await fetchClubChallenges(career);
    if (alive()) paint(view);
  } catch (error) {
    if (alive()) box.innerHTML = errorState(error.message);
  }
}
