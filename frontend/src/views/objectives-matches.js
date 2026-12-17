import { createId, loadCareerData, saveCareerData } from "../career-data.js";
import { emptyState, errorState, panel, tag } from "../ui/components.js";
import { fetchClubRealism, fetchFixtureHints, postInbox } from "../api.js";
import { loadStoryState, renderStoryBoard } from "../ui/story-notices.js";
import { escapeHtml, ratingBadge } from "../ui.js";
import { assertCareerReady } from "../ui/section-loader.js";
import { bindSectionNav } from "../ui/section-nav.js";
import { renderSectionShell } from "./section-shell.js";
import { renderBoardList } from "./home.js";
import { renderRivalMap, bindRivalMapTooltip } from "./rival-map.js";

function renderObjectiveItem(objective) {
  return `
    <li class="check-item ${objective.gold ? "check-item-gold" : ""} ${objective.done ? "is-done" : ""}">
      <label>
        <input type="checkbox" data-action="toggle-objective" data-id="${escapeHtml(objective.id)}" ${objective.done ? "checked" : ""} />
        <span>${escapeHtml(objective.text)}</span>
        ${objective.source === "board" ? tag("Junta", "accent") : ""}
      </label>
      <button type="button" class="icon-btn" data-action="delete-objective" data-id="${escapeHtml(objective.id)}" title="Quitar">×</button>
    </li>`;
}

// Temporada actual arriba; las anteriores quedan debajo como historial (de la más reciente a la más antigua).
function renderObjectiveList(objectives, season) {
  const current = objectives.filter((o) => Number(o.season) === Number(season));
  const older = objectives.filter((o) => Number(o.season) !== Number(season));
  const seasons = [...new Set(older.map((o) => Number(o.season) || 1))].sort((a, b) => b - a);
  const head = (text) => `<li class="muted small check-list-head">${escapeHtml(text)}</li>`;
  return [
    current.length
      ? current.map(renderObjectiveItem).join("")
      : `<li class="muted small">Todavía no tienes objetivos para la temporada ${escapeHtml(season)}. Puedes añadir los de la junta con el botón +.</li>`,
    ...seasons.map((s) => head(`Temporada ${s} · historial`) + older.filter((o) => (Number(o.season) || 1) === s).map(renderObjectiveItem).join("")),
  ].join("");
}

function renderRivalCard(hint, isRival = Boolean(hint.isRivalry)) {
  const badges = [
    isRival ? tag("Rival", "bad") : "",
    hint.isTopSide ? tag("Grande", "warn") : "",
    hint.distanceKm != null ? tag(`${hint.distanceKm} km`) : "",
  ]
    .filter(Boolean)
    .join("");
  return `
    <article class="rival-card${isRival ? " is-rival" : ""}">
      ${ratingBadge(hint.best11Overall ?? hint.avgOverall)}
      <div>
        <strong>${escapeHtml(hint.club)}</strong>
        <span class="muted small">${hint.city ? `${escapeHtml(hint.city)} · ` : ""}${hint.topPlayer ? `Figura: ${escapeHtml(hint.topPlayer)}` : ""}</span>
        <div class="tag-row">${badges}</div>
      </div>
    </article>`;
}

export async function renderObjectivesMatches({ career }) {
  return renderSectionShell({
    career,
    title: "Junta y rivales",
    description: "Lo que espera la junta, tus propios objetivos y los rivales que marcan la temporada.",
    defaultPane: "board",
    panes: [
      {
        id: "board",
        label: "Objetivos",
        content: `
          <div class="two-col">
            ${panel({
              title: "Objetivos de la junta",
              sub: "Como en FIFA: por categorías y con importancia. Calculados con el prestigio del club y su posición prevista en la liga.",
              body: `
                <div id="board-root"><div class="skeleton skeleton-block"></div></div>
                <h3 class="ib-sub">Bandeja del despacho: objetivos extra y objetivos marcados por sucesos</h3>
                <p class="muted small">Duran hasta final de temporada y cuentan en el balance de la junta; después quedan como historial.</p>
                <div id="story-board-root"><div class="skeleton skeleton-line"></div></div>`,
            })}
            ${panel({
              title: "Mis objetivos",
              sub: "Tus propios retos para la temporada. Puedes copiar los de la junta con el botón +.",
              actions: `<label class="season-field">Temporada <input id="season-input" type="number" min="1" value="1" /></label>`,
              body: `
                <form id="objective-form" class="inline-form">
                  <input id="objective-input" type="text" placeholder="Añade un objetivo propio…" required />
                  <button type="submit" class="btn btn-primary">Añadir</button>
                </form>
                <ul id="objectives-list" class="check-list"></ul>`,
            })}
          </div>`,
      },
      {
        id: "rivals",
        label: "Rivales",
        content: `
          ${panel({
            title: "Rivales de la temporada",
            sub: "Los partidos que marcan la temporada: rivalidades, grandes de la liga y clubes cercanos.",
            body: `
              <div id="chosen-rivals-root" class="chosen-rivals"><div class="skeleton skeleton-line"></div></div>
              <div class="segmented" id="rival-tabs">
                <button type="button" class="active" data-fixtab="nearest">Cercanos</button>
                <button type="button" data-fixtab="top">Grandes</button>
                <button type="button" data-fixtab="rivals">Rivalidades</button>
              </div>
              <div id="rivals-root" class="rival-grid"><div class="skeleton skeleton-block"></div></div>`,
          })}`,
      },
      {
        id: "table",
        label: "Tabla prevista",
        content: `
          ${panel({
            title: "Tabla prevista",
            sub: `Clubes de tu liga ordenados por la media de su once ideal en FIFA ${career.edition}. Es la referencia de dónde «debería» acabar cada uno.`,
            body: `<div id="table-root"><div class="skeleton skeleton-block"></div></div>`,
          })}`,
      },
    ],
  });
}

export async function bindObjectivesMatches({ career, scope }) {
  const boardRoot = document.getElementById("board-root");
  if (!assertCareerReady(career, boardRoot)) return;
  bindSectionNav("section-nav");

  const objectivesList = document.getElementById("objectives-list");
  const seasonInput = document.getElementById("season-input");
  let state = await loadCareerData(career);
  if (!scope.isActive()) return;
  seasonInput.value = state.season ?? 1;

  const persist = () => saveCareerData(career, state);
  const refresh = () => {
    objectivesList.innerHTML = state.objectives.length
      ? renderObjectiveList(state.objectives, state.season ?? 1)
      : `<li class="muted small">Todavía no tienes objetivos propios. Puedes añadir los de la junta con el botón +.</li>`;
  };
  refresh();

  seasonInput.addEventListener("change", () => {
    state.season = Math.max(1, Number(seasonInput.value) || 1);
    persist();
    refresh();
  });

  document.getElementById("objective-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = document.getElementById("objective-input");
    const text = input.value.trim();
    if (!text) return;
    state.objectives.unshift({ id: createId("obj"), text, done: false, season: state.season });
    persist();
    refresh();
    input.value = "";
  });

  objectivesList.addEventListener("click", (event) => {
    const target = event.target.closest('[data-action="delete-objective"]');
    if (!target) return;
    state.objectives = state.objectives.filter((o) => o.id !== target.getAttribute("data-id"));
    persist();
    refresh();
  });

  objectivesList.addEventListener("change", (event) => {
    const target = event.target.closest('[data-action="toggle-objective"]');
    if (!target) return;
    const item = state.objectives.find((o) => o.id === target.getAttribute("data-id"));
    if (!item) return;
    item.done = target.checked;
    persist();
    refresh();
  });

  loadStoryState(career).then((story) => {
    const slot = document.getElementById("story-board-root");
    if (scope.isActive() && slot) slot.innerHTML = renderStoryBoard(story);
  });

  fetchClubRealism(career.edition, career.team)
    .then((real) => {
      if (!scope.isActive()) return;
      const objectives = real.boardObjectives ?? [];
      const story = real.rules?.story;
      boardRoot.innerHTML =
        (story ? `<p class="story-banner"><strong>Historia: ${escapeHtml(story.title)}</strong> · ${escapeHtml(story.tagline)}</p>` : "") +
        renderBoardList(objectives);
      // Botón para copiar cada objetivo de la junta a "Mis objetivos".
      boardRoot.querySelectorAll(".board-list li").forEach((li, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "icon-btn";
        button.title = "Añadir a mis objetivos";
        button.textContent = "+";
        const objective = objectives[index];
        // Solo cuenta como ya añadido si está en «Mis objetivos» de esta temporada.
        if (state.objectives.some((o) => o.text === objective.text && Number(o.season) === Number(state.season))) {
          button.disabled = true;
          button.textContent = "✓";
        }
        button.addEventListener("click", () => {
          state.objectives.unshift({
            id: createId("obj"),
            text: objective.text,
            gold: Boolean(objective.gold),
            done: false,
            season: state.season,
            source: "board",
            category: objective.category ?? "",
          });
          persist();
          refresh();
          button.disabled = true;
          button.textContent = "✓";
        });
        li.appendChild(button);
      });

      const table = real.leagueTable ?? [];
      document.getElementById("table-root").innerHTML = table.length
        ? `<ol class="league-table">${table
            .map(
              (row, i) => `<li class="${row.club === career.team ? "is-me" : ""}"><span class="pos">${i + 1}</span><span class="club">${escapeHtml(row.club)}</span>${ratingBadge(row.best11)}</li>`,
            )
            .join("")}</ol>`
        : emptyState("No hay datos de liga para este club en esta edición.");
    })
    .catch((error) => {
      if (!scope.isActive()) return;
      boardRoot.innerHTML = errorState(error.message);
    });

  // Rivales elegidos en la Bandeja: son los derbis de los sucesos y de las promesas.
  const chosenRoot = document.getElementById("chosen-rivals-root");
  // Clubes marcados como rivales (derbis de la partida o elegidos en la Bandeja): salen en rojo en todas las pestañas.
  let rivalClubs = new Set();
  let repaintRivals = null;
  const paintChosen = (story) => {
    if (!scope.isActive() || !chosenRoot) return;
    const chosen = story?.chosenRivals;
    rivalClubs = new Set((chosen?.clubs ?? []).map((c) => String(c).toLowerCase()));
    repaintRivals?.();
    const pending = (story?.messages ?? []).some((m) => m.kind === "rivals_pick" && m.status === "pending");
    chosenRoot.innerHTML = `
      <div class="chosen-rivals-head">
        <div>
          <h3 class="ib-sub">Tus rivales</h3>
          ${
            chosen?.clubs?.length
              ? `<div class="tag-row">${(chosen.details ?? chosen.clubs.map((club) => ({ club })))
                  .map((d) => `<span class="ui-tag ui-tag-bad" title="${escapeHtml(d.reason ?? "")}">${escapeHtml(d.club)}</span>`)
                  .join("")}</div>
                <p class="muted small">${chosen.renewedAt ? "Renovados para" : "Elegidos en la Bandeja para"} ${escapeHtml(chosen.season ?? "")}. Se usan en los derbis de los sucesos, en las promesas de derbi y en la regla «No se ficha al rival».</p>`
              : `<p class="muted small">Aún no has elegido rivales. Te llegará un mensaje a la Bandeja con 5 propuestas: los 3 clubes más cercanos y los 2 más potentes de la zona.</p>`
          }
        </div>
        ${
          pending
            ? `<a class="btn btn-ghost" href="#/section?id=inbox">Responder en la Bandeja</a>`
            : `<button type="button" class="btn btn-primary" id="ask-rivals">${chosen?.clubs?.length ? "Cambiar rivales" : "Elegir rivales"}</button>`
        }
      </div>`;
    chosenRoot.querySelector("#ask-rivals")?.addEventListener("click", async (event) => {
      event.currentTarget.disabled = true;
      try {
        await postInbox(career, "rivals_ask");
        window.location.hash = "/section?id=inbox";
      } catch (error) {
        event.currentTarget.disabled = false;
        window.alert(error.message || "No se pudo pedir la propuesta de rivales.");
      }
    });
  };
  loadStoryState(career).then(paintChosen);

  const rivalsRoot = document.getElementById("rivals-root");
  fetchFixtureHints(career.edition, career.team, 60)
    .then((payload) => {
      if (!scope.isActive()) return;
      const hints = payload.hints ?? [];
      const subsets = {
        rivals: hints.filter((h) => h.isRivalry),
        top: hints.filter((h) => h.isTopSide),
        nearest: [...hints].filter((h) => h.distanceKm != null).sort((a, b) => a.distanceKm - b.distanceKm),
      };
      let currentTab = "nearest";
      const isRivalHint = (h) => Boolean(h.isRivalry) || rivalClubs.has(String(h.club).toLowerCase());
      const paint = (tab) => {
        const list = subsets[tab].slice(0, 12);
        currentTab = tab;
        rivalsRoot.innerHTML = list.length
          ? list.map((h) => renderRivalCard(h, isRivalHint(h))).join("")
          : emptyState("Sin datos para esta categoría.");
        if (!list.length) return;
        // Mapa: se prefieren los clubes del mismo país para que el zoom sea útil.
        const sameCountry = tab !== "nearest" ? [] : subsets.nearest.filter((h) => h.sameCountry).slice(0, 12);
        const mapList = sameCountry.length >= 3 ? sameCountry : list;
        const holder = document.createElement("div");
        holder.className = "rival-map";
        holder.innerHTML = '<div class="skeleton skeleton-block"></div>';
        rivalsRoot.prepend(holder);
        renderRivalMap(mapList.map((h) => ({ ...h, isRival: isRivalHint(h) })), payload.own)
          .then((html) => {
            if (!scope.isActive() || !holder.isConnected) return;
            holder.innerHTML = html;
            bindRivalMapTooltip(holder);
          })
          .catch(() => holder.remove());
      };
      document.querySelectorAll("#rival-tabs [data-fixtab]").forEach((btn) =>
        btn.addEventListener("click", () => {
          document.querySelectorAll("#rival-tabs [data-fixtab]").forEach((b) => b.classList.toggle("active", b === btn));
          paint(btn.getAttribute("data-fixtab"));
        }),
      );
      repaintRivals = () => paint(currentTab);
      paint("nearest");
    })
    .catch((error) => {
      if (!scope.isActive()) return;
      rivalsRoot.innerHTML = errorState(error.message);
    });
}
