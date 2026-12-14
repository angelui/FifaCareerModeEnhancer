import { fetchClubNarrative } from "../api.js";
import { getNarrativeVariant } from "../career-prefs.js";
import { escapeHtml } from "../ui.js";
import { panel, tag } from "../ui/components.js";
import { assertCareerReady, runSectionLoader } from "../ui/section-loader.js";
import { bindSectionNav } from "../ui/section-nav.js";
import { formatMoney, renderSectionShell } from "./section-shell.js";

function renderTags(tags = []) {
  if (!tags.length) return "";
  return `<div class="tag-row">${tags.map((t) => tag(t, "accent")).join("")}</div>`;
}

function renderProfileStats(profile) {
  return `
    <div class="stat-grid">
      <div><span class="stat-label">Jugadores</span><span class="stat-value">${profile.count}</span></div>
      <div><span class="stat-label">Edad media</span><span class="stat-value">${profile.avgAge ?? "—"}</span></div>
      <div><span class="stat-label">Media</span><span class="stat-value">${profile.avgOverall ?? "—"}</span></div>
      <div><span class="stat-label">Sub-23</span><span class="stat-value">${profile.youngUnder23Count ?? profile.youthCount ?? "—"}</span></div>
      <div><span class="stat-label">Mayores de 32</span><span class="stat-value">${profile.seniorOver32Count ?? profile.veteranCount ?? "—"}</span></div>
      <div><span class="stat-label">Estrellas (85+)</span><span class="stat-value">${profile.starCount}</span></div>
      <div><span class="stat-label">Promesas</span><span class="stat-value">${profile.prospectCount}</span></div>
    </div>
  `;
}

function renderPhilosophy(philosophy) {
  const pillars = (philosophy.pillars ?? [])
    .map((pillar) => `<li>${escapeHtml(pillar)}</li>`)
    .join("");

  return panel({
    title: philosophy.title ?? "Identidad del club",
    sub: "Filosofía del club",
    tone: "accent",
    body: `
      ${renderTags(philosophy.tags)}
      <p class="narrative-body">${escapeHtml(philosophy.summary ?? "")}</p>
      ${pillars ? `<ul class="narrative-list">${pillars}</ul>` : ""}`,
  });
}

function renderBudget(budget) {
  return panel({
    title: "Límites de presupuesto",
    sub: "Lo que el club puede gastar en el mercado",
    body: `
      <div class="stat-grid stat-grid-compact">
        <div><span class="stat-label">Máx. traspaso</span><span class="stat-value">${formatMoney(budget.maxTransfer)}</span></div>
        <div><span class="stat-label">Máx. sueldo semanal</span><span class="stat-value">${formatMoney(budget.maxWage)}</span></div>
      </div>
      <p class="narrative-body">${escapeHtml(budget.rationale ?? "")}</p>`,
  });
}

function renderEraTimeline(eras, activeEdition) {
  const cards = eras
    .map((era) => {
      const activeClass = Number(era.edition) === Number(activeEdition) ? " era-card-active" : "";
      const delta =
        era.deltaOverall == null
          ? ""
          : tag(`${era.deltaOverall > 0 ? "+" : ""}${era.deltaOverall} MED`, era.deltaOverall > 0 ? "ok" : era.deltaOverall < 0 ? "bad" : "");

      return `
        <article class="era-card${activeClass}">
          <div class="era-card-head">
            <div class="era-card-title">
              <strong>FIFA ${era.edition}</strong>
              <span class="era-league">${escapeHtml(era.league ?? "Liga desconocida")}</span>
            </div>
            ${delta}
          </div>
          <h4>${escapeHtml(era.headline ?? "")}</h4>
          <p class="narrative-body">${escapeHtml(era.narrative ?? "")}</p>
        </article>
      `;
    })
    .join("");

  return `<section class="era-grid">${cards}</section>`;
}

export async function renderClubContext({ career }) {
  return renderSectionShell({
    career,
    title: "Club",
    description: "Identidad, presupuesto y evolución del club según la base de datos.",
    defaultPane: "philosophy",
    panes: [
      {
        id: "philosophy",
        label: "Filosofía",
        icon: "shield",
        content: `
          <div id="context-loading"></div>
          <div id="context-philosophy-root" hidden></div>
        `,
      },
      {
        id: "budget",
        label: "Presupuesto",
        icon: "target",
        content: `<div id="context-budget-root"></div>`,
      },
      {
        id: "profile",
        label: "Perfil de plantilla",
        icon: "table",
        content: `<div id="context-profile-root"></div>`,
      },
      {
        id: "eras",
        label: "Evolución por ediciones",
        icon: "archive",
        content: `<div id="context-eras-root"></div>`,
      },
    ],
  });
}

export function bindClubContext({ career, scope }) {
  const loading = document.getElementById("context-loading");
  const philosophyRoot = document.getElementById("context-philosophy-root");
  const budgetRoot = document.getElementById("context-budget-root");
  const profileRoot = document.getElementById("context-profile-root");
  const erasRoot = document.getElementById("context-eras-root");

  if (!assertCareerReady(career, loading)) return;

  bindSectionNav("section-nav");

  runSectionLoader(scope, loading, async ({ setStep }) => {
    setStep("Analizando plantilla y ediciones…");
    const payload = await fetchClubNarrative(career.edition, career.team, getNarrativeVariant(career));

    loading.innerHTML = "";

    if (philosophyRoot) {
      philosophyRoot.hidden = false;
      philosophyRoot.innerHTML = renderPhilosophy(payload.philosophy ?? {});
    }
    if (budgetRoot) budgetRoot.innerHTML = renderBudget(payload.budget ?? {});
    if (profileRoot) {
      profileRoot.innerHTML = panel({
        title: `Perfil de plantilla · FIFA ${career.edition}`,
        sub: "Edades, medias y talento de la plantilla actual",
        body: renderProfileStats(payload.profile ?? {}),
      });
    }
    if (erasRoot) {
      erasRoot.innerHTML = panel({
        title: "Evolución por ediciones",
        sub: `Cómo cambia ${career.team} de una edición de FIFA a otra.`,
        body: renderEraTimeline(payload.eraNarratives ?? [], career.edition),
      });
    }

    return payload;
  }, {
    message: "Preparando el contexto del club…",
    detail: "Filosofía, presupuesto y evolución.",
    step: "Empezando…",
  });
}
