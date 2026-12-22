import { loadConfig } from "./config.js";
import { beginSectionScope } from "./section-scope.js";
import { isCareerReady, loadCareer } from "./state.js";
import { renderSetup, bindSetupForm } from "./views/setup.js";
import { renderHome, bindHome } from "./views/home.js";
import { renderSection, bindSection } from "./views/section.js";
import { renderMapMenu, bindMapMenu } from "./views/map-menu.js";
import { clubHue, clubInitials, escapeHtml, icon } from "./ui.js";
import { initAiBackground } from "./ui/ai-background.js";
import { initCareerChat } from "./ui/career-chat.js";
import { initInboxBadge } from "./ui/inbox-badge.js";
import { checkSeasonReview } from "./ui/season-review.js";
import { initSaveCopies } from "./ui/save-copies.js";
import { initSeasonPath } from "./ui/season-path.js";
import { openFeatureFinder } from "./ui/feature-finder.js";
import { initKeyFigures } from "./ui/key-figures.js";
import { initSectionProgress } from "./ui/section-progress.js";
import { initTableTools } from "./ui/table-tools.js";
import "./season-path.css";

const routes = {
  setup: renderSetup,
  home: renderHome,
  section: renderSection,
  map: renderMapMenu,
};

function parseRoute() {
  const hash = window.location.hash.replace(/^#\/?/, "");
  const [path, queryString = ""] = hash.split("?");
  const segments = path.split("/").filter(Boolean);
  const params = Object.fromEntries(new URLSearchParams(queryString));
  return { segments, params };
}

function defaultRoute(career) {
  return isCareerReady(career) ? "home" : "setup";
}

export async function navigate(routeName, params = {}, { replace = false } = {}) {
  const query = new URLSearchParams(params).toString();
  const hash = query ? `#/${routeName}?${query}` : `#/${routeName}`;
  if (replace) {
    window.location.replace(hash);
  } else {
    window.location.hash = hash.slice(1);
  }
}

/* ------------------------------------------------------------------------------------
 * Shell de la carrera: sidebar fijo + barra superior. Se pinta una sola vez por carrera
 * y al navegar solo se sustituye el contenido central (#app-main), sin recargar todo.
 * ---------------------------------------------------------------------------------- */

function careerKey(career) {
  return `${career.edition}|${career.team}|${career.profileId ?? "default"}`;
}

function renderNavItem({ id, label, iconName, route, active }) {
  const params = route === "section" ? `data-nav-params="id" data-id="${escapeHtml(id)}"` : "";
  return `
    <button type="button" class="nav-item${active ? " active" : ""}" data-nav="${route}" ${params} data-nav-key="${escapeHtml(id)}">
      ${icon(iconName, "nav-icon")}
      <span>${escapeHtml(label)}</span>
    </button>`;
}

function renderAppShell(config, career) {
  // Las secciones con "hidden" siguen abriéndose por enlace, pero no salen en el menú.
  const sections = (config.sections ?? []).filter((s) => !s.hidden);
  const clubItems = sections.filter((s) => s.group !== "ai");
  const aiItems = sections.filter((s) => s.group === "ai");
  const hue = clubHue(career.team);

  return `
    <div id="app-shell" class="app-shell" data-career="${escapeHtml(careerKey(career))}" style="--club-hue:${hue}">
      <aside class="app-sidebar">
        <div class="club-badge-block">
          <div class="club-crest">${escapeHtml(clubInitials(career.team))}</div>
          <div class="club-badge-text">
            <strong title="${escapeHtml(career.team)}">${escapeHtml(career.team)}</strong>
            <span>FIFA ${escapeHtml(String(career.edition))}${career.profileName && career.profileName !== "Default" ? ` · ${escapeHtml(career.profileName)}` : ""}</span>
          </div>
        </div>

        <button type="button" class="finder-open" id="open-finder" title="Ctrl + K">Buscar función o jugador</button>

        <nav class="app-nav" aria-label="Secciones">
          ${renderNavItem({ id: "home", label: "Inicio", iconName: "home", route: "home" })}
          ${renderNavItem({ id: "map", label: "Mapa del club", iconName: "map", route: "map" })}
          ${clubItems.map((s) => renderNavItem({ id: s.id, label: s.label, iconName: s.icon, route: "section" })).join("")}
          ${aiItems.length ? `<p class="nav-group-label">Inteligencia artificial</p>` : ""}
          ${aiItems.map((s) => renderNavItem({ id: s.id, label: s.label, iconName: s.icon, route: "section" })).join("")}
        </nav>

        <div class="app-sidebar-footer">
          <button type="button" class="nav-item nav-item-ghost" id="save-game">
            ${icon("save", "nav-icon")}<span>Guardar partida</span>
          </button>
          <button type="button" class="nav-item nav-item-ghost" id="load-game">
            ${icon("history", "nav-icon")}<span>Cargar partida</span>
          </button>
          <button type="button" class="nav-item nav-item-ghost" id="change-career">
            ${icon("swap", "nav-icon")}<span>Cambiar de club</span>
          </button>
        </div>
      </aside>

      <div class="app-column">
        <div id="season-path" class="sp-bar" hidden></div>
        <div id="key-figures" class="kf-bar" role="group" aria-label="Cifras de la partida" hidden></div>
        <div id="section-progress" class="ld-bar" role="group" aria-label="Carga de las secciones" hidden></div>
        <main id="app-main" class="app-main" tabindex="-1"></main>
      </div>
    </div>
  `;
}

function setActiveNav(key) {
  document.querySelectorAll("#app-shell .nav-item[data-nav-key]").forEach((btn) => {
    const active = btn.getAttribute("data-nav-key") === key;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-current", active ? "page" : "false");
  });
}

function bindNavHandlers(root) {
  root.querySelectorAll("[data-nav]").forEach((element) => {
    if (element.dataset.navBound) return;
    element.dataset.navBound = "1";
    element.addEventListener("click", (event) => {
      event.preventDefault();
      const route = element.getAttribute("data-nav");
      const paramKeys = (element.getAttribute("data-nav-params") || "")
        .split(",")
        .map((key) => key.trim())
        .filter(Boolean);
      const params = {};
      paramKeys.forEach((key) => {
        const value = element.getAttribute(`data-${key}`);
        if (value) params[key] = value;
      });
      navigate(route, params);
    });
  });
}

async function render() {
  const scope = beginSectionScope();
  const app = document.getElementById("app");
  const config = await loadConfig();
  const career = loadCareer();
  const { segments, params } = parseRoute();

  let routeName = segments[0] || defaultRoute(career);
  if ((routeName === "home" || routeName === "map") && !isCareerReady(career)) routeName = "setup";

  const ctx = { config, career, params, segments, scope };
  const useShell = isCareerReady(career) && (routeName === "home" || routeName === "map" || (routeName === "section" && params.origin !== "setup"));

  if (useShell) {
    let shell = document.getElementById("app-shell");
    if (!shell || shell.getAttribute("data-career") !== careerKey(career)) {
      app.innerHTML = renderAppShell(config, career);
      shell = document.getElementById("app-shell");
      bindNavHandlers(shell);
      document.getElementById("change-career")?.addEventListener("click", () => navigate("setup"));
      document.getElementById("open-finder")?.addEventListener("click", openFeatureFinder);
      initTableTools(document.getElementById("app-main"));
      initSaveCopies(career);
    }
    initAiBackground(career);
    initCareerChat(career);
    initInboxBadge(career);
    checkSeasonReview(career);
    initSeasonPath(career, { route: routeName, section: routeName === "section" ? params.id : undefined });
    initKeyFigures(career);
    initSectionProgress(config, career, routeName === "section" ? params.id : routeName);
    const main = document.getElementById("app-main");
    const renderer = routes[routeName];
    main.classList.add("is-loading");
    const result = await renderer(ctx);
    if (!scope.isActive()) return;
    main.innerHTML = typeof result === "string" ? result : result.html;
    main.classList.remove("is-loading");
    main.scrollTop = 0;
    setActiveNav(routeName === "home" || routeName === "map" ? routeName : params.id);
    bindNavHandlers(main);
    if (routeName === "home") bindHome(ctx);
    if (routeName === "map") bindMapMenu(ctx);
    if (routeName === "section" && typeof result === "object" && result.itemId) bindSection(ctx, result.itemId);
    return;
  }

  const renderer = routes[routeName] ?? routes.setup;
  const result = await renderer(ctx);
  if (!scope.isActive()) return;
  app.innerHTML = typeof result === "string" ? result : result.html;
  bindNavHandlers(app);
  if (routeName === "setup") bindSetupForm(config, career);
  if (routeName === "section" && typeof result === "object" && result.itemId) bindSection(ctx, result.itemId);
}

export function startRouter() {
  window.addEventListener("hashchange", render);
  // «Actualizar datos»: vuelve a pintar la sección actual con los datos nuevos.
  window.addEventListener("career-refresh", render);
  render();
}
