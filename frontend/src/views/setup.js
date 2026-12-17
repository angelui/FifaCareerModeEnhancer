import { loadClubsFromPlayersCsv } from "../utils/csv.js";
import { getCachedClubs } from "../data-cache.js";
import { saveCareer } from "../state.js";
import { navigate } from "../router.js";
import { escapeHtml, icon, nationalitiesToShow, positionTags, ratingBadge } from "../ui.js";
import { formatLoadError, mountCombobox, renderCombobox } from "../ui/combobox.js";
import {
  fetchCareerSaveProfiles,
  fetchCareerSaves,
  fetchHealth,
  saveCareerSaveState,
  fetchRandomClub,
  fetchRandomPlayer,
} from "../api.js";
import { bindClubArchive } from "./club-archive.js";
import { renderClubPicker, formatMoney } from "./section-shell.js";

const SETUP_RESTORE_KEY = "fcm-setup-restore";

function saveSetupRandomRestore(payload) {
  try {
    sessionStorage.setItem(SETUP_RESTORE_KEY, JSON.stringify(payload));
  } catch {
    // ignore storage errors
  }
}

function consumeSetupRandomRestore() {
  try {
    const raw = sessionStorage.getItem(SETUP_RESTORE_KEY);
    if (!raw) return null;
    sessionStorage.removeItem(SETUP_RESTORE_KEY);
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function renderShell(config, content) {
  return `
    <div class="page setup-page">
      <div class="ambient ambient-a"></div>
      <div class="ambient ambient-b"></div>
      <header class="hero">
        <p class="eyebrow">Compañero offline del modo carrera</p>
        <h1>${escapeHtml(config.appName)}</h1>
        <p class="lead">${escapeHtml(config.tagline)}</p>
      </header>
      ${content}
    </div>
  `;
}

function renderSetupActions(config) {
  return config.setupActions
    .map(
      (action) => `
        <button
          type="button"
          class="setup-action"
          data-nav="section"
          data-nav-params="id,origin"
          data-id="${escapeHtml(action.id)}"
          data-origin="setup"
        >
          <span class="setup-action-icon">${icon(action.icon ?? "archive")}</span>
          <span>
            <strong>${escapeHtml(action.label)}</strong>
            <small>${escapeHtml(action.description)}</small>
          </span>
        </button>
      `,
    )
    .join("");
}


function renderRandomClubInfo(data) {
  const { club, edition, league, best11Overall, nationalityCounts, topPlayers, prospects, seniors } = data;

  const sortedNations = nationalitiesToShow(Object.entries(nationalityCounts), 8);
  const moreNationsCount = Math.max(0, Object.keys(nationalityCounts).length - sortedNations.length);
  const nationsHtml = sortedNations
    .map(([nation, count]) => `<span class="pill pill-muted">${escapeHtml(nation)} (${count})</span>`)
    .join(" ");
  const moreNationsHtml = moreNationsCount ? `<span class="pill pill-muted">+${moreNationsCount} más</span>` : "";

  const topPlayersHtml = topPlayers
    .map(p => `
      <li class="su-1">
        <span><strong>${escapeHtml(p.name)}</strong> <small class="su-2">${positionTags(p.positions)}</small></span>
        <span><span class="rating">${p.overall}</span> OVR</span>
      </li>
    `).join("");

  const prospectsHtml = prospects.length ? prospects
    .map(p => `
      <li class="su-1">
        <span><strong>${escapeHtml(p.name)}</strong> <small class="su-2">${positionTags(p.positions)} (Age ${p.age})</small></span>
        <span><span class="rating">${p.overall}</span> OVR · ${ratingBadge(p.potential)} POT</span>
      </li>
    `).join("") : `<p class="status status-muted">No hay promesas sub-23.</p>`;

  const seniorsHtml = seniors.length ? seniors
    .map(p => `
      <li class="su-1">
        <span><strong>${escapeHtml(p.name)}</strong> <small class="su-2">${positionTags(p.positions)} (Age ${p.age})</small></span>
        <span><span class="rating">${p.overall}</span> OVR</span>
      </li>
    `).join("") : `<p class="status status-muted">Sin veteranos.</p>`;

  return `
    <div class="panel section-panel su-38">
      <div class="su-4">
        <div>
          <h3 class="su-5">${escapeHtml(club)}</h3>
          <p class="su-6">FIFA ${edition} Dataset · ${escapeHtml(league ?? "Unknown")}</p>
        </div>
        <div class="su-7">
          <span class="stat-label su-39">Media once ideal</span>
          <span class="stat-value su-40">${best11Overall}</span>
        </div>
      </div>

      <div class="su-8">
        <h4 class="su-9">Nacionalidades</h4>
        <div class="su-10">
          ${nationsHtml}
          ${moreNationsHtml}
        </div>
      </div>

      <div class="su-11">
        <div>
          <h4 class="su-12">
            ${icon("shield", "icon-inline")} Key Players (Top 3)
          </h4>
          <ul class="su-13">
            ${topPlayersHtml}
          </ul>
        </div>
      </div>

      <div class="su-14">
        <div>
          <h4 class="su-12">
            ${icon("target", "icon-inline")} Prospects (Under 23)
          </h4>
          <ul class="su-13">
            ${prospectsHtml}
          </ul>
        </div>
        <div>
          <h4 class="su-12">
            ${icon("users", "icon-inline")} Senior Leaders
          </h4>
          <ul class="su-13">
            ${seniorsHtml}
          </ul>
        </div>
      </div>

      <div class="su-15">
        <button type="button" class="btn btn-ghost su-41" id="random-club-inspect-btn">
          ${icon("archive", "icon-inline")} View in Archivo de clubes
        </button>
        <button type="button" class="btn btn-primary su-41" id="random-club-select-btn">
          ${icon("arrow", "icon-inline")} Select for Career
        </button>
      </div>
    </div>
  `;
}


function renderRandomPlayerInfo(player) {
  const { name, fullName, club, overall, potential, value, wage, positions, nationality, age, isGoalkeeper, stats } = player;

  const statBars = Object.entries(stats)
    .map(([key, val]) => {
      const label = key.replace("gk_", "GK ").replace("_", " ").toUpperCase();
      let ratingColor = "#ff4d4d";
      if (val >= 80) ratingColor = "var(--accent-strong)";
      else if (val >= 70) ratingColor = "var(--accent)";
      else if (val >= 60) ratingColor = "var(--gold)";
      else if (val >= 50) ratingColor = "#ffa64d";

      return `
        <div class="su-16">
          <div class="su-17">
            <span class="su-18">${escapeHtml(label)}</span>
            <span style="font-weight: bold; color: ${ratingColor};">${val}</span>
          </div>
          <div class="su-19">
            <div style="height: 100%; width: ${val}%; background: ${ratingColor}; border-radius: 4px; transition: width 0.6s ease-out;"></div>
          </div>
        </div>
      `;
    }).join("");

  return `
    <div class="panel section-panel su-38">
      <div class="su-20">
        <div class="su-21">
          <div class="su-22">
            ${overall}
          </div>
          <div class="su-23">
            <h3 class="su-24">${escapeHtml(name)}</h3>
            <p class="su-25">${escapeHtml(fullName)}</p>
            <div class="su-10">
              <span class="pill">${positionTags(positions)}</span>
              <span class="pill pill-muted">${escapeHtml(nationality)}</span>
              <span class="pill pill-muted">Age ${age}</span>
            </div>
          </div>
          <div class="su-26">
            <p class="su-27">Potencial</p>
            <p class="su-28">${ratingBadge(potential, { size: "lg" })} POT</p>
          </div>
        </div>

        <div class="su-29">
          <div class="su-30">
            <div>
              <h4 class="su-31">Club actual</h4>
              <p class="su-32">${escapeHtml(club || "Free Agent")}</p>
            </div>
            <div class="su-33">
              <div>
                <h4 class="su-31">Valor</h4>
                <p class="su-34">${formatMoney(value)}</p>
              </div>
              <div>
                <h4 class="su-31">Sueldo semanal</h4>
                <p class="su-34">${formatMoney(wage)}</p>
              </div>
            </div>
            <div class="su-35">
              <button type="button" class="btn btn-ghost su-42" id="random-player-club-inspect-btn" ${club ? "" : "disabled"}>
                ${icon("shield", "icon-inline")} Inspect ${escapeHtml(club || "Club")}
              </button>
            </div>
          </div>

          <div>
            <h4 class="su-36">
              <span>Atributos clave</span>
              <span class="su-37">${isGoalkeeper ? "Goalkeeper Stats" : "Outfield Stats"}</span>
            </h4>
            ${statBars}
          </div>
        </div>
      </div>
    </div>
  `;
}


function formatSaveDate(iso) {
  if (!iso) return "";
  try {
    return new Intl.DateTimeFormat("es-ES", { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));
  } catch {
    return iso;
  }
}

function renderSavedCareerCard(save, activeCareer) {
  const isActive =
    Number(activeCareer?.edition) === Number(save.edition) &&
    activeCareer?.team === save.team &&
    (activeCareer?.profileName ?? "Default") === (save.profileName ?? "Default");

  const updatedLabel = formatSaveDate(save.updatedAt);
  const metaParts = [
    `FIFA ${save.edition}`,
    save.profileName && save.profileName !== "Default" ? save.profileName : null,
    save.season > 1 ? `Temporada ${save.season}` : null,
    updatedLabel ? `Guardada el ${updatedLabel}` : null,
  ].filter(Boolean);

  return `
    <button
      type="button"
      class="saved-career-card${isActive ? " is-active" : ""}"
      data-edition="${save.edition}"
      data-team="${escapeHtml(save.team)}"
      data-profile-name="${escapeHtml(save.profileName ?? "Default")}"
    >
      <span class="saved-career-icon">${icon("shield", "icon-inline")}</span>
      <span class="saved-career-body">
        <strong>${escapeHtml(save.team)}</strong>
        <span>${escapeHtml(metaParts.join(" · "))}</span>
      </span>
      <span class="saved-career-arrow">${icon("arrow", "icon-inline")}</span>
    </button>
  `;
}

function renderSavedCareersPanel() {
  return `
    <section id="saved-careers-panel" class="panel setup-panel setup-saved-careers">
      <div class="panel-header">
        <h2>Tus carreras guardadas</h2>
        <p>Continúa una carrera que ya empezaste.</p>
      </div>
      <div id="saved-careers-list" class="saved-careers-list">
        <p class="form-hint">Cargando carreras guardadas…</p>
      </div>
    </section>
  `;
}


export async function renderSetup({ config, career }) {
  const editionOptions = config.editions
    .map(
      (edition) =>
        `<option value="${edition}" ${Number(career.edition) === Number(edition) ? "selected" : ""}>FIFA ${edition}</option>`,
    )
    .join("");

  const hasEdition = Number(career.edition) > 0;

  const html = renderShell(
    config,
    `
      <div class="setup-container">
        <aside class="setup-sidebar">
          <button type="button" id="menu-btn-career" class="setup-menu-btn active">
            ${icon("arrow", "icon-inline")} Empezar carrera
          </button>
          <button type="button" id="menu-btn-archive" class="setup-menu-btn">
            ${icon("archive", "icon-inline")} Archivo de clubes
          </button>
          <button type="button" id="menu-btn-random" class="setup-menu-btn">
            ${icon("users", "icon-inline")} Selección aleatoria
          </button>
        </aside>

        <div class="setup-content">
          <!-- Pane 1: Empezar carrera -->
          <div id="pane-career" class="setup-pane active">
            <section id="setup-panel" class="panel setup-panel">
              <div class="panel-header">
                <h2>Empieza tu carrera</h2>
                <p>Elige la edición de FIFA y el club que vas a dirigir.</p>
              </div>

              <form id="setup-form" class="setup-form">
                <p id="backend-status" class="setup-backend-status" hidden role="alert"></p>
                <p class="setup-env-note">
                  Abre la app siempre en <strong>http://localhost:5173</strong>.
                  El puerto 8000 es el servidor (backend), no la web.
                </p>
                <div id="edition-field" class="field field-edition">
                  <label for="edition-select">
                    <span>Edición de FIFA</span>
                  </label>
                  <div class="edition-control">
                    <select id="edition-select" name="edition" required>
                      <option value="" disabled ${hasEdition ? "" : "selected"}>Elige edición</option>
                      ${editionOptions}
                    </select>
                    <button type="button" id="edition-apply-btn" class="btn btn-primary edition-apply-btn" disabled>
                      Load edition
                    </button>
                    <span id="edition-spinner" class="edition-spinner" hidden aria-hidden="true"></span>
                  </div>

                  <div id="edition-feedback" class="edition-feedback edition-feedback-idle" aria-live="assertive">
                    <p id="edition-feedback-title" class="edition-feedback-title">
                      Step 1 — choose your FIFA year
                    </p>
                    <p id="edition-feedback-detail" class="edition-feedback-detail">
                      Pick a year in the dropdown, then click <strong>Cargar edición</strong>. Progress appears here.
                    </p>
                    <div id="edition-progress" class="edition-progress edition-progress-idle">
                      <div id="edition-progress-fill" class="edition-progress-fill"></div>
                    </div>
                    <p id="edition-elapsed" class="edition-elapsed edition-elapsed-idle">Esperando a que elijas edición…</p>
                    <button type="button" id="setup-retry-btn" class="btn btn-primary setup-retry-btn" hidden>Reintentar</button>
                  </div>
                </div>

                <div id="club-field-wrap" class="club-field-wrap club-field-wrap-locked">
                  ${renderCombobox({
                    idPrefix: "team",
                    label: "Club",
                    placeholder: "Elige antes una edición de FIFA",
                    disabled: true,
                    hint: "Elige un año y pulsa el botón de cargar de arriba.",
                    hintVariant: "info",
                    selectedValue: career.team ?? "",
                    required: true,
                    inputName: "team",
                  })}
                </div>

                <div id="profile-field-wrap" style="opacity: ${career.team ? 1 : 0.72}; ${career.team ? "" : "pointer-events: none;"}">
                  <label for="profile-name" class="field">
                    <span>Perfil de carrera (por club)</span>
                    <input
                      id="profile-name"
                      type="text"
                      placeholder="Default"
                      list="profile-list"
                      value="${escapeHtml(career.profileName ?? "Default")}"
                      autocomplete="off"
                    />
                  </label>
                  <datalist id="profile-list"></datalist>
                  <p class="form-hint">Tus objetivos y preferencias se guardan solo en este perfil.</p>
                </div>

                <button type="submit" class="btn btn-primary btn-wide" id="continue-btn" disabled>
                  Entrar en la carrera
                  ${icon("arrow", "icon-inline")}
                </button>
              </form>
            </section>

            ${renderSavedCareersPanel()}
          </div>

          <!-- Pane 2: Archivo de clubes -->
          <div id="pane-archive" class="setup-pane">
            <section class="panel setup-panel">
              <div class="panel-header">
                <h2>Archivo de clubes</h2>
                <p>Cómo evolucionó cada club entre ediciones.</p>
              </div>
              <div class="archive-controls su-43">
                <div id="archive-club-picker">
                  ${renderClubPicker({
                    idPrefix: "archive-club",
                    selectedClub: career.team ?? "",
                    label: "Club a consultar",
                    placeholder: career.team ? career.team : "Elige un club…",
                    hint: "Preparando el índice de clubes…",
                    hintVariant: "loading",
                    disabled: true,
                  })}
                </div>
                <div class="su-44" id="archive-status"></div>
              </div>
              <div class="su-43" id="archive-timeline"></div>
            </section>
          </div>

          <!-- Pane 3: Selección aleatoria -->
          <div id="pane-random" class="setup-pane">
            <section class="panel setup-panel">
              <div class="panel-header">
                <h2>Selección aleatoria</h2>
                <p>Genera un club o jugador al azar de una edición.</p>
              </div>
              <div class="random-controls su-45">
                <div class="field">
                  <label for="random-edition-select">
                    <span>Edición de FIFA</span>
                  </label>
                  <select id="random-edition-select" class="select-field su-46">
                    ${config.editions.map(edition => `<option value="${edition}">FIFA ${edition}</option>`).join("")}
                  </select>
                </div>
                <div class="su-33">
                  <button type="button" id="random-club-btn" class="btn btn-ghost su-47">
                    ${icon("shield", "icon-inline")} Club al azar
                  </button>
                  <button type="button" id="random-player-btn" class="btn btn-ghost su-47">
                    ${icon("users", "icon-inline")} Jugador al azar
                  </button>
                </div>
              </div>
              <div class="su-44" id="random-result"></div>
            </section>
          </div>
        </div>
      </div>
    `,
  );

  return html;
}

async function loadSavedCareersList(activeCareer, onSelect) {
  const listEl = document.getElementById("saved-careers-list");
  if (!listEl) return;

  try {
    const payload = await fetchCareerSaves();
    const saves = payload?.saves ?? [];

    if (!saves.length) {
      listEl.innerHTML = `<p class="form-hint">Aún no hay carreras guardadas. Crea una arriba.</p>`;
      return;
    }

    listEl.innerHTML = saves.map((save) => renderSavedCareerCard(save, activeCareer)).join("");

    listEl.querySelectorAll(".saved-career-card").forEach((button) => {
      button.addEventListener("click", () => {
        onSelect({
          edition: Number(button.dataset.edition),
          team: button.dataset.team,
          profileName: button.dataset.profileName || "Default",
        });
      });
    });
  } catch {
    listEl.innerHTML = `<p class="status status-error">No se pudieron cargar las carreras. Revisa que el backend esté arrancado.</p>`;
  }
}

function updateContinueState() {
  const edition = document.getElementById("edition-select")?.value;
  const team = document.getElementById("team-value")?.value;
  const continueBtn = document.getElementById("continue-btn");

  if (continueBtn) {
    continueBtn.disabled = !(edition && team);
  }
}

function updateEditionApplyState() {
  const editionSelect = document.getElementById("edition-select");
  const applyBtn = document.getElementById("edition-apply-btn");
  if (!applyBtn) return;

  const edition = Number(editionSelect?.value);
  if (edition) {
    applyBtn.disabled = false;
    applyBtn.textContent = `Cargar FIFA ${edition}`;
  } else {
    applyBtn.disabled = true;
    applyBtn.textContent = "Cargar edición";
  }
}

function setEditionApplyLoading(isLoading) {
  const applyBtn = document.getElementById("edition-apply-btn");
  if (!applyBtn) return;

  if (isLoading) {
    applyBtn.disabled = true;
    applyBtn.textContent = "Loading…";
    return;
  }

  updateEditionApplyState();
}

function setEditionFeedback(phase, details = {}) {
  const field = document.getElementById("edition-field");
  const feedback = document.getElementById("edition-feedback");
  const title = document.getElementById("edition-feedback-title");
  const detail = document.getElementById("edition-feedback-detail");
  const progress = document.getElementById("edition-progress");
  const progressFill = document.getElementById("edition-progress-fill");
  const elapsed = document.getElementById("edition-elapsed");
  const spinner = document.getElementById("edition-spinner");
  const select = document.getElementById("edition-select");
  const retryBtn = document.getElementById("setup-retry-btn");
  const clubWrap = document.getElementById("club-field-wrap");
  const profileWrap = document.getElementById("profile-field-wrap");
  const panel = document.getElementById("setup-panel");

  if (!feedback || !title || !detail || !progress) return;

  feedback.className = `edition-feedback edition-feedback-${phase}`;
  field?.classList.toggle("field-edition-loading", phase === "loading");
  panel?.classList.toggle("setup-panel-loading", phase === "loading");
  clubWrap?.classList.toggle("club-field-wrap-locked", phase !== "success" && phase !== "loading");
  clubWrap?.classList.toggle("club-field-wrap-loading", phase === "loading");
  clubWrap?.classList.toggle("club-field-wrap-ready", phase === "success");

  if (profileWrap) {
    const enabled = phase === "success" || phase === "loading";
    profileWrap.style.opacity = enabled ? "1" : "0.72";
    profileWrap.style.pointerEvents = enabled ? "auto" : "none";
  }

  if (select) {
    select.classList.toggle("is-loading", phase === "loading");
  }

  if (spinner) spinner.hidden = phase !== "loading";
  if (retryBtn) retryBtn.hidden = phase !== "error";

  if (phase === "idle") {
    progress.className = "edition-progress edition-progress-idle";
    progressFill?.classList.remove("is-active");
    elapsed.className = "edition-elapsed edition-elapsed-idle";
    elapsed.textContent = "Esperando edición…";
    title.textContent = "Step 1 — choose your FIFA year";
    detail.textContent = "Elige un año en la lista y pulsa el botón de cargar. Aquí verás el progreso.";
    return;
  }

  const editionLabel = details.edition ? `FIFA ${details.edition}` : "your edition";

  if (phase === "loading") {
    progress.className = "edition-progress edition-progress-loading";
    progressFill?.classList.add("is-active");
    elapsed.className = "edition-elapsed edition-elapsed-loading";
    title.textContent = `Cargando clubes de ${editionLabel}…`;
    detail.textContent = "Leyendo clubes de los datos precargados.";
    elapsed.textContent = details.elapsedSec != null ? `${String(details.elapsedSec).replace(".", ",")} s` : "Empezando…";
    return;
  }

  if (phase === "success") {
    progress.className = "edition-progress edition-progress-success is-complete";
    progressFill?.classList.remove("is-active");
    elapsed.className = "edition-elapsed edition-elapsed-success";
    title.textContent = `${editionLabel} listo`;
    detail.textContent = `${details.clubCount ?? 0} clubes cargados. Ya puedes elegir tu club abajo.`;
    elapsed.textContent = details.elapsedSec != null ? `Terminado en ${String(details.elapsedSec).replace(".", ",")} s` : "Done";
    return;
  }

  if (phase === "error") {
    progress.className = "edition-progress edition-progress-error";
    progressFill?.classList.remove("is-active");
    elapsed.className = "edition-elapsed edition-elapsed-error";
    elapsed.textContent = "Error al cargar";
    title.textContent = `Could not load ${editionLabel} clubs`;
    detail.textContent = details.message || "Comprueba que el servidor está arrancado y vuelve a intentarlo.";
  }
}

async function checkBackendStatus() {
  const banner = document.getElementById("backend-status");
  if (!banner) return;

  try {
    await fetchHealth();
    banner.hidden = true;
    banner.textContent = "";
  } catch {
    banner.hidden = false;
    banner.textContent =
      "No se puede conectar con el servidor. En otra terminal ejecuta: uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000";
  }
}

function showImmediateEditionLoading(edition, combobox) {
  setEditionFeedback("loading", { edition, elapsedSec: "0.0" });
  combobox?.setValue("", { notify: false });
  combobox?.setDisabled(true);
  combobox?.setPlaceholder("Cargando clubes…");
  combobox?.setStatus(`Cargando clubes de FIFA ${edition}…`, "loading");
  updateContinueState();
}

async function populateTeams(config, edition, selectedTeam, combobox) {
  if (!combobox) {
    setEditionFeedback("error", {
      edition,
      message: "No se pudo iniciar la búsqueda de clubes. Recarga la página y vuelve a intentarlo.",
    });
    return;
  }

  const startedAt = Date.now();
  let elapsedTimer = window.setInterval(() => {
    const elapsedSec = ((Date.now() - startedAt) / 1000).toFixed(1);
    setEditionFeedback("loading", { edition, elapsedSec });
  }, 200);

  try {
    let clubs = getCachedClubs(edition);
    if (!clubs) {
      clubs = await loadClubsFromPlayersCsv(null, config.clubColumn, edition);
    }

    await new Promise((resolve) => window.requestAnimationFrame(resolve));

    const elapsedSec = ((Date.now() - startedAt) / 1000).toFixed(1);

    combobox.setDisabled(false);
    combobox.setPlaceholder("Escribe un club y pulsa Enter…");
    combobox.updateItems(clubs, selectedTeam || "", { renderList: false });

    if (selectedTeam) {
      combobox.setStatus(`Elegido: ${selectedTeam}`, "success");
    } else {
      combobox.setStatus(`${clubs.length} clubes · escribe para buscar y pulsa Enter.`, "success");
    }

    setEditionFeedback("success", { edition, clubCount: clubs.length, elapsedSec });
    updateContinueState();
  } catch (error) {
    const { message, hint } = formatLoadError(error);
    combobox.updateItems([], "", { renderList: false });
    combobox.setDisabled(true);
    combobox.setPlaceholder("Lista de clubes no disponible");
    combobox.setStatus(`${message} ${hint}`, "error");
    setEditionFeedback("error", { edition, message: `${message} ${hint}` });
    updateContinueState();
  } finally {
    window.clearInterval(elapsedTimer);
    document.getElementById("edition-select")?.classList.remove("is-loading");
    setEditionApplyLoading(false);
    updateEditionApplyState();
  }
}

export function bindSetupForm(config, career) {
  const form = document.getElementById("setup-form");
  const editionSelect = document.getElementById("edition-select");
  const applyBtn = document.getElementById("edition-apply-btn");
  const retryBtn = document.getElementById("setup-retry-btn");

  if (!form || !editionSelect || !applyBtn) {
    return;
  }

  const profileList = document.getElementById("profile-list");
  let profileFetchGeneration = 0;
  const localCareerDataKey = "fifa-cm-career-data";

  const populateProfileSuggestions = (teamValue) => {
    if (!profileList) return;
    profileList.innerHTML = "";

    const edition = Number(editionSelect.value);
    const team = teamValue ?? combobox?.getValue?.() ?? "";
    if (!edition || !team) return;

    const currentGen = ++profileFetchGeneration;
    fetchCareerSaveProfiles(edition, team)
      .then((payload) => {
        if (!profileList) return;
        if (currentGen !== profileFetchGeneration) return;
        const profiles = payload?.profiles ?? [];
        const renderProfiles = (items) => {
          profileList.innerHTML = items.map((p) => `<option value="${escapeHtml(p.profileName)}"></option>`).join("");
        };

        if (profiles.length) {
          renderProfiles(profiles);
          return;
        }

        const migrateAndReload = async () => {
          try {
            const raw = localStorage.getItem(localCareerDataKey);
            const store = raw ? JSON.parse(raw) : {};
            const prefix = `${edition}|${team}|`;

            const keys = Object.keys(store);
            const relevant = keys.filter((k) => k === `${edition}|${team}` || k.startsWith(prefix));
            if (!relevant.length) return;

            const savePromises = relevant.map((key) => {
              if (key === `${edition}|${team}`) {
                const value = store[key] ?? {};
                return saveCareerSaveState({
                  edition,
                  team,
                  profileId: "default",
                  profileName: "Default",
                  season: Number(value.season ?? 1),
                  objectives: Array.isArray(value.objectives) ? value.objectives : [],
                  matches: Array.isArray(value.matches) ? value.matches : [],
                });
              }

              const profileId = key.split("|")[2] ?? "default";
              const value = store[key] ?? {};
              return saveCareerSaveState({
                edition,
                team,
                profileId,
                profileName: profileId === "default" ? "Default" : profileId,
                season: Number(value.season ?? 1),
                objectives: Array.isArray(value.objectives) ? value.objectives : [],
                matches: Array.isArray(value.matches) ? value.matches : [],
              });
            });

            await Promise.all(savePromises);

            const retry = await fetchCareerSaveProfiles(edition, team);
            const nextProfiles = retry?.profiles ?? [];
            if (currentGen !== profileFetchGeneration) return;
            renderProfiles(nextProfiles);
          } catch {
            // ignore migration errors, keep suggestions empty
          }
        };

        migrateAndReload();
      })
      .catch(() => {
        if (currentGen !== profileFetchGeneration) return;
        profileList.innerHTML = "";
      });
  };

  const combobox = mountCombobox("team", {
    items: [],
    selectedValue: career.team ?? "",
    disabled: true,
    onSelect: (value) => {
      updateContinueState();
      populateProfileSuggestions(value);
    },
  });

  // Tab switching logic
  const menuBtnCareer = document.getElementById("menu-btn-career");
  const menuBtnArchive = document.getElementById("menu-btn-archive");
  const menuBtnRandom = document.getElementById("menu-btn-random");

  const paneCareer = document.getElementById("pane-career");
  const paneArchive = document.getElementById("pane-archive");
  const paneRandom = document.getElementById("pane-random");

  let archiveBound = false;

  const switchTab = (tabId) => {
    menuBtnCareer?.classList.remove("active");
    menuBtnArchive?.classList.remove("active");
    menuBtnRandom?.classList.remove("active");

    if (paneCareer) paneCareer.style.display = "none";
    if (paneArchive) paneArchive.style.display = "none";
    if (paneRandom) paneRandom.style.display = "none";

    if (tabId === "career") {
      menuBtnCareer?.classList.add("active");
      if (paneCareer) paneCareer.style.display = "block";
    } else if (tabId === "archive") {
      menuBtnArchive?.classList.add("active");
      if (paneArchive) paneArchive.style.display = "block";

      if (!archiveBound) {
        archiveBound = true;
        bindClubArchive({
          config,
          career,
          scope: {
            isActive: () => paneArchive && paneArchive.style.display !== "none"
          },
          params: {
            team: combobox?.getValue() || career.team || ""
          }
        });
      }
    } else if (tabId === "random") {
      menuBtnRandom?.classList.add("active");
      if (paneRandom) paneRandom.style.display = "block";
    }
  };

  menuBtnCareer?.addEventListener("click", () => switchTab("career"));
  menuBtnArchive?.addEventListener("click", () => switchTab("archive"));
  menuBtnRandom?.addEventListener("click", () => switchTab("random"));

  let loadGeneration = 0;

  const loadForCurrentEdition = async (selectedTeam = null) => {
    const edition = Number(editionSelect.value);
    if (!edition) {
      setEditionFeedback("idle");
      combobox?.setDisabled(true);
      combobox?.setPlaceholder("Elige antes una edición de FIFA");
      combobox?.setStatus("Elige arriba una edición de FIFA y pulsa el botón de cargar.", "info");
      updateContinueState();
      updateEditionApplyState();
      return;
    }

    showImmediateEditionLoading(edition, combobox);
    setEditionApplyLoading(true);

    try {
      const generation = ++loadGeneration;
      await populateTeams(config, edition, selectedTeam, combobox);
      if (generation !== loadGeneration) return;
    } catch (error) {
      setEditionFeedback("error", {
        edition,
        message: error?.message || "Error inesperado al cargar clubes.",
      });
      setEditionApplyLoading(false);
      updateEditionApplyState();
    }
  };

  const onEditionSelectChange = () => {
    updateEditionApplyState();
    setEditionFeedback("idle");
    combobox?.setDisabled(true);
    combobox?.setPlaceholder("Pulsa el botón de cargar para ver los clubes");
    combobox?.setStatus("Elige un año y pulsa el botón de cargar de arriba.", "info");
    updateContinueState();
  };

  editionSelect.addEventListener("change", onEditionSelectChange);
  applyBtn.addEventListener("click", () => loadForCurrentEdition(null));
  retryBtn?.addEventListener("click", () => loadForCurrentEdition(combobox?.getValue() || null));

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const edition = Number(editionSelect.value);
    const team = combobox?.getValue();
    const profileName = document.getElementById("profile-name")?.value?.trim() || "Default";

    if (!edition || !team) {
      combobox?.setStatus("Elige una edición de FIFA y un club antes de seguir.", "error");
      return;
    }

    saveCareer({ edition, team, profileName });
    navigate("home");
  });

  const resumeSavedCareer = async (save) => {
    if (!save?.edition || !save?.team) return;

    editionSelect.value = String(save.edition);
    updateEditionApplyState();

    const profileInput = document.getElementById("profile-name");
    if (profileInput) {
      profileInput.value = save.profileName || "Default";
    }

    await loadForCurrentEdition(save.team);
    combobox?.setValue(save.team, { notify: true });
    populateProfileSuggestions(save.team);
    updateContinueState();

    saveCareer({
      edition: save.edition,
      team: save.team,
      profileName: save.profileName || "Default",
    });
    navigate("home");
  };

  loadSavedCareersList(career, resumeSavedCareer);

  // Selección aleatoria tab logic
  const randomClubBtn = document.getElementById("random-club-btn");
  const randomPlayerBtn = document.getElementById("random-player-btn");
  const randomEditionSelect = document.getElementById("random-edition-select");
  const randomResult = document.getElementById("random-result");

  if (randomClubBtn && randomPlayerBtn && randomEditionSelect && randomResult) {
    const persistRandomState = (kind, edition, payload) => {
      saveSetupRandomRestore({
        tab: "random",
        edition,
        kind,
        player: kind === "player" ? payload : null,
        clubData: kind === "club" ? payload : null,
      });
    };

    const openClubArchive = (edition, team, kind, payload) => {
      persistRandomState(kind, edition, payload);
      navigate("section", {
        id: "club-archive",
        origin: "setup",
        edition,
        team,
      });
    };

    const bindRandomClubResult = (data, edition) => {
      const inspectBtn = document.getElementById("random-club-inspect-btn");
      const selectBtn = document.getElementById("random-club-select-btn");

      inspectBtn?.addEventListener("click", () => openClubArchive(edition, data.club, "club", data));

      selectBtn?.addEventListener("click", () => {
        switchTab("career");
        const editionSelectEl = document.getElementById("edition-select");
        if (editionSelectEl) {
          editionSelectEl.value = edition;
          editionSelectEl.dispatchEvent(new Event("change"));
          loadForCurrentEdition(data.club);
        }
      });
    };

    const bindRandomPlayerResult = (player, edition) => {
      const inspectClubBtn = document.getElementById("random-player-club-inspect-btn");
      if (inspectClubBtn && player.club) {
        inspectClubBtn.addEventListener("click", () => openClubArchive(edition, player.club, "player", player));
      }
    };

    randomClubBtn.addEventListener("click", async () => {
      const edition = Number(randomEditionSelect.value);
      randomResult.innerHTML = `
        <div class="panel section-panel su-48">
          <span class="edition-spinner su-49"></span>
          <p class="status">Eligiendo un club al azar de FIFA ${edition}…</p>
        </div>
      `;

      try {
        const data = await fetchRandomClub(edition);
        randomResult.innerHTML = renderRandomClubInfo(data);
        bindRandomClubResult(data, edition);
      } catch (error) {
        randomResult.innerHTML = `
          <div class="panel section-panel su-50">
            <p class="status status-error">Error: ${escapeHtml(error.message)}</p>
          </div>
        `;
      }
    });

    randomPlayerBtn.addEventListener("click", async () => {
      const edition = Number(randomEditionSelect.value);
      randomResult.innerHTML = `
        <div class="panel section-panel su-48">
          <span class="edition-spinner su-49"></span>
          <p class="status">Eligiendo un jugador al azar de FIFA ${edition}…</p>
        </div>
      `;

      try {
        const player = await fetchRandomPlayer(edition);
        randomResult.innerHTML = renderRandomPlayerInfo(player);
        bindRandomPlayerResult(player, edition);
      } catch (error) {
        randomResult.innerHTML = `
          <div class="panel section-panel su-50">
            <p class="status status-error">Error: ${escapeHtml(error.message)}</p>
          </div>
        `;
      }
    });

    const restore = consumeSetupRandomRestore();
    if (restore?.tab === "random") {
      switchTab("random");
      if (restore.edition) randomEditionSelect.value = String(restore.edition);
      if (restore.kind === "player" && restore.player) {
        randomResult.innerHTML = renderRandomPlayerInfo(restore.player);
        bindRandomPlayerResult(restore.player, restore.edition);
      } else if (restore.kind === "club" && restore.clubData) {
        randomResult.innerHTML = renderRandomClubInfo(restore.clubData);
        bindRandomClubResult(restore.clubData, restore.edition);
      }
    }
  }

  checkBackendStatus();
  updateEditionApplyState();

  if (Number(career.edition) > 0 && combobox) {
    loadForCurrentEdition(career.team).then(() => populateProfileSuggestions(career.team)).catch(() => {});
  } else {
    setEditionFeedback("idle");
    updateContinueState();
  }
}
