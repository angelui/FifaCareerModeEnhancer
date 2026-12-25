import { escapeHtml, nationalitiesToShow, positionTags } from "../ui.js";
import { openClubSheet } from "../ui/club-sheet.js";
import { formatLoadError } from "../ui/combobox.js";
import { renderLoadComplete, renderLoadingPanel, startLoadTimer } from "../ui/loading.js";
import { resolveClubIndex } from "../utils/clubs.js";
import { loadClubArchiveTimeline } from "../utils/csv.js";
import {
  bindClubPicker,
  renderClubPicker,
  renderSectionShell,
  renderStatus,
} from "./section-shell.js";

function renderEditionCard(edition, summary, activeEdition, league) {
  const activeClass = Number(edition) === Number(activeEdition) ? " era-card-active" : "";
  const count = summary?.count ?? 0;

  if (count === 0) {
    return `
      <article class="era-card era-card-empty${activeClass}">
        <div class="era-card-head">
          <strong>FIFA ${edition}</strong>
          <span class="pill pill-muted">No aparece en esta edición</span>
        </div>
      </article>
    `;
  }

  const topPlayers = summary.topPlayers ?? [];
  const dominantNationalities = summary.dominantNationalities ?? [];
  const nationalityCount = summary.nationalityCount ?? dominantNationalities.length;
  const nationalityCounts = summary.nationalityCounts ?? {};
  const sortedNationals = Object.entries(nationalityCounts)
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], undefined, { sensitivity: "base" }));
  const topNationals = nationalitiesToShow(sortedNationals, 6);
  const moreCount = Math.max(0, sortedNationals.length - topNationals.length);
  const nationalityLine = topNationals.length
    ? `<p class="table-sub">Nacionalidades: ${topNationals
        .map(([n, c]) => `<span class="pill pill-muted">${escapeHtml(n)} (${c})</span>`)
        .join(" ")} <span class="pill pill-muted">${nationalityCount} nacionalidades</span>${
        moreCount ? ` <span class="pill pill-muted">+${moreCount} más</span>` : ""
      }</p>`
    : "";

  const youngCount = summary.youngUnder23Count ?? "—";
  const seniorCount = summary.seniorOver32Count ?? "—";
  const ageLine =
    count > 0
      ? `<p class="table-sub">Youth (&lt;23): ${youngCount} · Senior (&gt;32): ${seniorCount}</p>`
      : "";
  const topList = topPlayers
    .map(
      (player) => `
        <li>
          <span>${escapeHtml(player.name)}</span>
          <span>${player.overall} OVR · ${positionTags(player.positions)}</span>
        </li>
      `,
    )
    .join("");

  return `
    <article class="era-card era-card-clickable${activeClass}" data-era-edition="${edition}">
      <div class="era-card-head">
        <div style="display: flex; flex-direction: column; gap: 0.15rem;">
          <strong>FIFA ${edition}</strong>
          <span style="font-size: 0.8rem; color: var(--text-muted); font-weight: 500; text-transform: uppercase; letter-spacing: 0.03em;">${escapeHtml(league ?? "Unknown")}</span>
        </div>
        <span class="pill">${count} players</span>
      </div>
      <div class="era-stats era-stats-split">
        <div>
          <span class="stat-label">Total OVR</span>
          <span class="stat-value">${summary.avgOverall ?? "—"}</span>
        </div>
        <div>
          <span class="stat-label">Best XI OVR</span>
          <span class="stat-value">${summary.best11Overall ?? "—"}</span>
        </div>
        <div>
          <span class="stat-label">Subs OVR</span>
          <span class="stat-value">${summary.subsOverall ?? "—"}</span>
        </div>
      </div>
      ${nationalityLine}
      ${ageLine}
      <ul class="era-top-list">${topList}</ul>
      <button type="button" class="btn btn-ghost btn-sm era-card-open" aria-haspopup="dialog" aria-label="Ver ficha completa de FIFA ${edition}">Ver ficha completa</button>
    </article>
  `;
}

function renderTimeline(editionData, activeEdition) {
  if (editionData.length === 0) {
    return `<div class="panel section-panel"><p class="status">Elige un club para ver su evolución.</p></div>`;
  }

  const cards = editionData
    .map(({ edition, summary, league }) => renderEditionCard(edition, summary, activeEdition, league))
    .join("");

  return `<section class="era-grid">${cards}</section>`;
}

export async function renderClubArchive({ config, career, params = {} }) {
  const initialClub = params.team ?? career.team ?? "";
  const rawEdition = params.edition;
  const initialEdition = rawEdition === "" || rawEdition == null ? null : Number(rawEdition);
  const priorityEdition = initialEdition || config.editions[config.editions.length - 1];
  const origin = params.origin ?? null;

  return renderSectionShell({
    career,
    title: "Archivo de clubes",
    description: "Cómo han cambiado los clubes de una edición de FIFA a otra.",
    origin,
    content: `
      <section class="panel section-panel archive-controls">
        <div id="archive-club-picker">
          ${renderClubPicker({
            idPrefix: "archive-club",
            selectedClub: initialClub,
            label: "Club a consultar",
            placeholder: initialClub ? initialClub : "Elige un club…",
            hint: "Preparando el índice de clubes…",
            hintVariant: "loading",
            disabled: true,
          })}
        </div>
        <div id="archive-status"></div>
      </section>
      <div id="archive-timeline"></div>
    `,
  });
}

export function bindClubArchive({ config, career, scope, params = {} }) {
  const initialClub = params.team ?? career.team ?? "";
  const rawEdition = params.edition;
  const initialEdition = rawEdition === "" || rawEdition == null ? null : Number(rawEdition);
  const priorityEdition = initialEdition || config.editions[config.editions.length - 1];
  const statusRoot = document.getElementById("archive-status");
  const timeline = document.getElementById("archive-timeline");

  if (!statusRoot) return;

  statusRoot.innerHTML = renderLoadingPanel("Cargando el índice de clubes…", {
    detail: "Cargando los clubes edición a edición (la primera vez puede tardar hasta un minuto).",
    step: "Empezando…",
  });

  // Clic en una versión del juego: ficha completa del club en esa edición.
  let shown = { club: "", editions: [] };
  timeline.addEventListener("click", (event) => {
    const card = event.target.closest("[data-era-edition]");
    if (!card || window.getSelection()?.toString()) return; // seleccionar texto no abre la ficha
    const entry = shown.editions.find(({ edition }) => String(edition) === card.dataset.eraEdition);
    if (!entry) return;
    card.querySelector(".era-card-open")?.focus({ preventScroll: true }); // al cerrar, el foco vuelve aquí
    openClubSheet(shown.club, entry);
  });

  let clubPicker = null;
  let pickerReady = false;

  const ensurePicker = (clubs, { partial = false } = {}) => {
    if (!clubs.length || !scope.isActive()) return;

    if (!pickerReady) {
      clubPicker = bindClubPicker("archive-club", loadTimeline, {
        items: clubs,
        selectedValue: initialClub,
        autoSelectSingle: false,
      });

      if (!clubPicker) return;

      pickerReady = true;
      clubPicker.setDisabled(false);
      clubPicker.setPlaceholder("Escribe un club y pulsa Enter…");
    } else {
      clubPicker.updateItems(clubs, clubPicker.getValue() || initialClub, { renderList: false });
    }

    const suffix = partial ? " (todavía cargando más ediciones…)" : "";
    clubPicker.setStatus(`${clubs.length.toLocaleString("es-ES")} clubes listos: escribe para buscar y pulsa Enter para elegir.${suffix}`, partial ? "info" : "success");
  };

  const loadTimeline = async (clubName) => {
    if (!scope.isActive()) return;

    if (!clubName) {
      statusRoot.innerHTML = renderStatus("Elige un club para comparar su plantilla entre ediciones.", "muted");
      timeline.innerHTML = "";
      return;
    }

    statusRoot.innerHTML = renderLoadingPanel(`Cargando la evolución de ${clubName}…`, {
      detail: `Revisando ${config.editions.length} ediciones de FIFA.`,
      step: "Leyendo las plantillas…",
    });
    timeline.innerHTML = "";
    const timer = startLoadTimer(statusRoot);

    try {
      const editionData = await loadClubArchiveTimeline(clubName);
      if (!scope.isActive()) return;

      timer.stop();
      const present = editionData.filter(({ summary }) => (summary?.count ?? 0) > 0).length;
      statusRoot.innerHTML = renderLoadComplete(`Evolución de ${clubName} lista`, {
        detail: `Aparece en ${present} de ${config.editions.length} ediciones.`,
      });
      shown = { club: clubName, editions: editionData };
      timeline.innerHTML = renderTimeline(editionData, initialEdition ?? career.edition);
    } catch (error) {
      if (!scope.isActive()) return;
      timer.stop();
      statusRoot.innerHTML = renderLoadComplete(error.message, { variant: "error" });
      timeline.innerHTML = "";
    }
  };

  const boot = async () => {
    const indexTimer = startLoadTimer(statusRoot);

    try {
      const clubs = await resolveClubIndex(config.editions, {
        priorityEdition,
        onProgress: (message) => {
          if (!scope.isActive()) return;
          indexTimer.setStep(message);
        },
        onPartial: (clubs, { done }) => {
          if (!scope.isActive() || !clubs.length) return;
          ensurePicker(clubs, { partial: !done });
        },
      });

      if (!scope.isActive()) return;

      ensurePicker(clubs, { partial: false });
      indexTimer.stop();
      statusRoot.innerHTML = renderLoadComplete("Índice de clubes listo", {
        detail: `${clubs.length.toLocaleString("es-ES")} clubes disponibles. ${initialClub ? `Cargando ${initialClub}…` : "Elige un club abajo."}`,
      });

      if (initialClub) {
        await loadTimeline(initialClub);
      } else {
        timeline.innerHTML = "";
      }
    } catch (error) {
      if (!scope.isActive()) return;
      indexTimer.stop();
      const { message, hint } = formatLoadError(error);
      statusRoot.innerHTML = renderLoadComplete(`${message} ${hint}`, { variant: "error" });
    }
  };

  boot();
}