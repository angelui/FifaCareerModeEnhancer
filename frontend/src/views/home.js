import { fetchClubNarrative, fetchClubRealism, fetchInbox, fetchStory } from "../api.js";
import { emptyState, errorState, tag } from "../ui/components.js";
import { escapeHtml, icon, ratingBadge, stars, positionTags } from "../ui.js";
import { getNarrativeVariant } from "../career-prefs.js";
import { formatMoney } from "./section-shell.js";
import { playerLink } from "../ui/player-detail.js";

function skeleton() {
  return `
    <div class="view home-view">
      <section class="hero-card" id="home-hero">
        <div class="skeleton skeleton-title"></div>
        <div class="skeleton skeleton-line"></div>
      </section>
      <section class="kpi-row" id="home-kpis">
        ${'<div class="kpi skeleton-kpi"></div>'.repeat(4)}
      </section>
      <section class="dash-grid">
        <article class="card" id="home-board"><div class="skeleton skeleton-block"></div></article>
        <article class="card" id="home-events"><div class="skeleton skeleton-block"></div></article>
        <article class="card" id="home-roles"><div class="skeleton skeleton-block"></div></article>
      </section>
    </div>`;
}

export async function renderHome() {
  return skeleton();
}

function importanceClass(importance) {
  return {
    "Crítico": "imp-critical",
    "Muy alto": "imp-high",
    Alto: "imp-mid",
    Medio: "imp-low",
    Bajo: "imp-min",
  }[importance] ?? "imp-low";
}

export function renderBoardList(objectives = [], { compact = false } = {}) {
  if (!objectives.length) return emptyState("Sin objetivos.");
  return `<ul class="board-list${compact ? " board-list-compact" : ""}">${objectives
    .map(
      (o) => `
        <li>
          <span class="imp-dot ${importanceClass(o.importance)}" title="${escapeHtml(o.importance)}"></span>
          <div>
            <span class="board-cat">${escapeHtml(o.category)} · ${escapeHtml(o.importance)}</span>
            <span class="board-text">${escapeHtml(o.text)}</span>
            ${
              o.progress
                ? `<span class="board-progress board-progress-${escapeHtml(o.progress.state)}">${
                    o.progress.state === "done" ? "✓ Cumplido" : o.progress.state === "manual" ? "A tu criterio" : "En curso"
                  }${o.progress.text ? ` · ${escapeHtml(o.progress.text)}` : ""}</span>`
                : ""
            }
          </div>
        </li>`,
    )
    .join("")}</ul>`;
}

const ROLE_CLASS = {
  Crucial: "role-crucial",
  Importante: "role-important",
  "Rotación": "role-rotation",
  Promesa: "role-prospect",
  Suplente: "role-sub",
  Transferible: "role-sell",
};

export function roleTag(role) {
  return `<span class="role-tag ${ROLE_CLASS[role] ?? "role-sub"}">${escapeHtml(role)}</span>`;
}

function paintHomeInbox(career, scope) {
  const box = document.getElementById("home-events");
  if (!box) return;
  const head = (pending) => `<header class="card-head"><h2>${icon("inbox", "icon-inline")} Bandeja del despacho${pending ? ` ${tag(String(pending), "accent")}` : ""}</h2>
      <button type="button" class="link-btn" data-nav="section" data-nav-params="id" data-id="inbox">Abrir</button></header>`;
  box.innerHTML = `${head(0)}<div class="skeleton skeleton-block"></div>`;
  fetchInbox(career)
    .then((view) => {
      if (!scope.isActive()) return;
      const pending = view.messages.filter((m) => m.status === "pending").slice(0, 3);
      box.innerHTML = `${head(view.pending)}
        <p class="small">${view.meters.map((m) => `${escapeHtml(m.label)} <strong>${m.value}</strong>`).join(" · ")}</p>
        <div class="event-mini-list">${pending
          .map((m) => `<div class="event-mini"><span class="event-tag">${escapeHtml(m.speaker || m.senderLabel)}</span>${m.receiving ? `<strong>Recibiendo mensaje…</strong>` : `<strong>${escapeHtml(m.aiSubject || m.subject)}</strong><p>${escapeHtml(m.body)}</p>`}</div>`)
          .join("") || emptyState("No hay mensajes pendientes.")}</div>`;
      box.querySelectorAll("[data-nav]").forEach((el) =>
        el.addEventListener("click", () => (window.location.hash = "/section?id=inbox")),
      );
      paintFollowedArcs(career, scope, box);
    })
    .catch((error) => {
      if (scope.isActive()) box.innerHTML = `${head(0)}${errorState(error.message || "No se pudo cargar la bandeja.")}`;
    });
}

/** Arcos de la Historia de la carrera que sigues (★): salen destacados aquí. */
function paintFollowedArcs(career, scope, box) {
  fetchStory(career)
    .then((story) => {
      if (!scope.isActive()) return;
      const arcs = (story.arcs ?? []).filter((a) => a.followed).slice(0, 3);
      if (!arcs.length) return;
      const tone = { ongoing: "accent", risk: "warn", good: "ok", bad: "bad" };
      box.insertAdjacentHTML(
        "beforeend",
        `<div class="home-arcs"><p class="eyebrow">${icon("book", "icon-inline")} Historias que sigues</p>${arcs
          .map(
            (a) => `<button type="button" class="home-arc" data-home-arc="${escapeHtml(a.id)}"><span>${tag(a.statusLabel, tone[a.status])} <strong>${escapeHtml(a.title)}</strong></span>
              <span class="small muted">${escapeHtml(a.next?.text ?? a.progressLabel)}</span></button>`,
          )
          .join("")}</div>`,
      );
      box.querySelectorAll("[data-home-arc]").forEach((el) =>
        el.addEventListener("click", () => (window.location.hash = `/section?${new URLSearchParams({ id: "game-context", pane: "gctx-story", arc: el.dataset.homeArc })}`)),
      );
    })
    .catch(() => {});
}

export function bindHome({ career, scope }) {
  const variant = getNarrativeVariant(career);
  Promise.all([fetchClubNarrative(career.edition, career.team, variant), fetchClubRealism(career.edition, career.team)])
    .then(([narrative, real]) => {
      if (!scope.isActive()) return;
      const philosophy = narrative.philosophy ?? {};
      const prestige = real.prestige ?? {};
      const league = real.league ?? {};
      const budget = real.budget ?? {};
      const rules = real.marketRules ?? {};

      document.getElementById("home-hero").innerHTML = `
        <div class="hero-top">
          <div>
            <p class="eyebrow">Temporada ${escapeHtml(real.season ?? "")} · ${escapeHtml(league.short ?? "")} ${stars(league.stars)}</p>
            <h1 class="hero-title">${escapeHtml(career.team)}</h1>
            <p class="hero-sub">${escapeHtml(philosophy.tierLabel ?? "")} · Prestigio ${escapeHtml(String(prestige.value ?? "—"))}/10 (${escapeHtml(prestige.label ?? "")})</p>
          </div>
          <div class="hero-tags">${(philosophy.tags ?? []).map((t) => `<span class="pill">${escapeHtml(t)}</span>`).join("")}</div>
        </div>
        <p class="hero-lead">${escapeHtml(philosophy.summary ?? "")}</p>
      `;

      const rankText = prestige.leagueRank ? `${prestige.leagueRank}º de ${prestige.leagueSize}` : "—";
      document.getElementById("home-kpis").innerHTML = `
        <div class="kpi"><span class="kpi-label">Once ideal</span><span class="kpi-value">${ratingBadge(prestige.best11, { size: "lg" })}</span><span class="kpi-sub">${rankText} en su liga por media</span></div>
        <div class="kpi"><span class="kpi-label">Presupuesto de fichajes</span><span class="kpi-value">${formatMoney(budget.maxTransfer)}</span><span class="kpi-sub">Máx. por fichaje ${formatMoney(rules.maxSingleFee)}</span></div>
        <div class="kpi"><span class="kpi-label">Tope salarial</span><span class="kpi-value">${formatMoney(rules.wageCap)}</span><span class="kpi-sub">por semana, nuevos fichajes</span></div>
        <div class="kpi"><span class="kpi-label">Fichajes por ventana</span><span class="kpi-value">${rules.maxArrivalsSummer ?? "—"} <small>+ ${rules.maxArrivalsWinter ?? "—"}</small></span><span class="kpi-sub">verano + invierno${rules.foreignRule ? ` · ${rules.foreignRule.limit} ${rules.foreignRule.label} ${rules.foreignRule.scope === "plantilla" ? "" : rules.foreignRule.scopeText}`.trimEnd() : ""}</span></div>
      `;

      document.getElementById("home-board").innerHTML = `
        <header class="card-head"><h2>${icon("target", "icon-inline")} Objetivos de la junta</h2>
          <button type="button" class="link-btn" data-nav="section" data-nav-params="id" data-id="objectives-matches">Ver todo</button></header>
        ${renderBoardList(real.boardObjectives ?? [], { compact: true })}
      `;

      // «Esta temporada»: ahora la Bandeja del despacho (mensajes pendientes y medidores).
      paintHomeInbox(career, scope);

      const keyRoles = (real.roles ?? []).filter((r) => r.role === "Crucial" || r.role === "Promesa" || r.flags?.length).slice(0, 6);
      document.getElementById("home-roles").innerHTML = `
        <header class="card-head"><h2>${icon("users", "icon-inline")} Vestuario</h2>
          <button type="button" class="link-btn" data-nav="section" data-nav-params="id" data-id="squad-info">Plantilla</button></header>
        <ul class="role-list">${keyRoles
          .map(
            (r) => `<li>${ratingBadge(r.overall)}<div>${playerLink(r)}<span class="muted small">${positionTags(r.positions)} · ${r.age} años${r.flags?.length ? ` · ${escapeHtml(r.flags[0])}` : ""}</span></div>${roleTag(r.role)}</li>`,
          )
          .join("")}</ul>
      `;

      // Los enlaces "Ver todo" se pintan después del primer bind del router.
      document.querySelectorAll("#app-main [data-nav]").forEach((el) => {
        if (el.dataset.navBound) return;
        el.dataset.navBound = "1";
        el.addEventListener("click", () => {
          window.location.hash = `/section?id=${el.getAttribute("data-id")}`;
        });
      });
    })
    .catch((error) => {
      if (!scope.isActive()) return;
      document.getElementById("home-hero").innerHTML = errorState(error.message || "No se pudo cargar el resumen del club.");
    });
}
