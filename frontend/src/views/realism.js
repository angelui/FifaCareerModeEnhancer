import { fetchChallengeSummary, fetchClubRealism, saveRulesSettings } from "../api.js";
import { errorState } from "../ui/components.js";
import { getChallengeSummaryRun, runChallengeSummary } from "../ui/ai-background.js";
import { escapeHtml, stars } from "../ui.js";
import { assertCareerReady } from "../ui/section-loader.js";
import { formatMoney, renderSectionShell, renderStatus } from "./section-shell.js";
import { clubChallengesTab, mountClubChallenges } from "./club-challenges.js";

const LEVELS = [
  { id: "low", label: "Baja", hint: "Límites holgados, solo lo imprescindible." },
  { id: "medium", label: "Media", hint: "Realista: lo que haría un club como el tuyo." },
  { id: "high", label: "Alta", hint: "Exigente: poco margen de error." },
];
const customHint = (base) => `Eliges el nivel de cada regla por separado. Las que no toques usan ${LEVEL_NAME[base] ?? "Media"}.`;
const SHOWN_LEVELS = ["low", "medium", "high"];
const LEVEL_NAME = { low: "Baja", medium: "Media", high: "Alta" };

const STATE_LABEL = {
  ok: "Cumples",
  warn: "En el límite",
  bad: "Te pasas",
  manual: "A tu criterio",
  na: "No aplica",
  off: "No lo juegas",
};

const GROUPS = [
  { title: "Reglas de tu historia", story: true },
  { title: "Mercado y dinero", ids: ["ventanas", "presupuesto", "jerarquia", "estrella", "prestigio", "rival", "vender"] },
  { title: "Plantilla e identidad", ids: ["plantilla", "cantera", "identidad", "extracomunitarios"] },
  { title: "Contratos y junta", ids: ["renovaciones", "junta"] },
];

export async function renderRealism({ career }) {
  return renderSectionShell({
    career,
    title: "Reglas de realismo",
    description:
      "Elige la dificultad y los retos que quieres jugar. Los límites se calculan para tu club (prestigio, liga, presupuesto y plantilla) y se comprueban solos con los datos del Editor.",
    content: `<div id="realism-root"><div class="skeleton skeleton-block"></div></div>`,
  });
}

function storyChips(story) {
  const chips = [];
  if (story.applies === false) return `<span class="story-chip story-chip-warn">No encaja con tu club</span>`;
  const factor = Number(story.budgetFactor ?? 1);
  if (factor !== 1) chips.push(`Presupuesto ×${String(factor).replace(".", ",")}`);
  const nr = story.rules?.length ?? 0;
  const no = story.objectives?.length ?? 0;
  chips.push(`${nr} ${nr === 1 ? "regla" : "reglas"}`, `${no} ${no === 1 ? "objetivo" : "objetivos"}`);
  return chips.map((c) => `<span class="story-chip">${escapeHtml(c)}</span>`).join("");
}

function renderStories(rulesState) {
  const selected = rulesState.story?.id ?? null;
  const stories = rulesState.stories ?? [];
  const cards = [
    `<button type="button" class="story-card ${selected ? "" : "is-on"}" data-story="">
      <strong>Sin historia</strong>
      <span class="muted small">Carrera libre: solo las reglas generales.</span>
    </button>`,
    ...stories.map(
      (story) => `
      <button type="button" class="story-card ${selected === story.id ? "is-on" : ""}" data-story="${escapeHtml(story.id)}">
        <strong>${escapeHtml(story.title)}</strong>
        <span class="muted small">${escapeHtml(story.tagline)}</span>
        <span class="story-chips">${storyChips(story)}</span>
      </button>`,
    ),
    `<button type="button" class="story-card story-card-custom ${selected === "custom" ? "is-on" : ""}" data-story="custom">
      <strong>Personalizado</strong>
      <span class="muted small">Mezcla retos de todas las historias y quédate con los que más te gusten.</span>
      <span class="story-chips"><span class="story-chip">Eliges tú los retos</span></span>
    </button>`,
  ].join("");
  const detail = rulesState.story
    ? `<div class="story-detail">
        <h3>${escapeHtml(rulesState.story.title)}</h3>
        <p class="muted">${escapeHtml(rulesState.story.description)}</p>
        ${
          rulesState.story.id === "custom"
            ? `<p class="muted small">Activa abajo, con el interruptor de cada tarjeta, los retos de cada historia que quieras jugar (${rulesState.story.rules.length} ${rulesState.story.rules.length === 1 ? "elegido" : "elegidos"}).</p>`
            : rulesState.story.applies === false
            ? `<p class="rules-banner is-warn">${escapeHtml(rulesState.story.why)}</p>`
            : `<div class="two-col">
                <div><h4>Reglas de la historia</h4><ul>${rulesState.story.rules.map((t) => `<li>${escapeHtml(t)}</li>`).join("")}</ul></div>
                <div><h4>Objetivos de la junta</h4><ul>${rulesState.story.objectives.map((t) => `<li>${escapeHtml(t)}</li>`).join("")}</ul></div>
              </div>
              <p class="muted small">${
                Number(rulesState.story.budgetFactor) !== 1
                  ? `El presupuesto de fichajes se multiplica por ${String(rulesState.story.budgetFactor).replace(".", ",")} (salvo que lo fijes tú en el Editor). `
                  : ""
              }Todo depende de la dificultad general.</p>`
        }
      </div>`
    : "";
  return `
    <section class="card">
      <header class="card-head"><h2>Tu historia</h2></header>
      <p class="muted small">Elige un escenario: cambia las reglas, el presupuesto y los objetivos de la junta para que tengan sentido juntos. Los números dependen de la dificultad.</p>
      <div class="story-grid">${cards}</div>
      ${detail}
    </section>`;
}

function kpi(label, value, sub) {
  return `<div class="kpi"><span class="kpi-label">${escapeHtml(label)}</span><span class="kpi-value">${value}</span><span class="kpi-sub">${escapeHtml(sub)}</span></div>`;
}

function levelButtons(current, attr) {
  return LEVELS.map(
    (level) =>
      `<button type="button" class="seg seg-${level.id} ${current === level.id ? "is-on" : ""}" ${attr}="${level.id}" title="${escapeHtml(level.hint)}">${level.label}</button>`,
  ).join("");
}

/** Selector principal: Baja · Media · Alta · Personalizada. */
function modeButtons(settings) {
  const custom = Boolean(settings.custom);
  const presets = LEVELS.map(
    (level) =>
      `<button type="button" class="seg seg-${level.id} ${!custom && settings.global === level.id ? "is-on" : ""}" data-mode="${level.id}" title="${escapeHtml(level.hint)}">${level.label}</button>`,
  ).join("");
  return `${presets}<button type="button" class="seg seg-custom ${custom ? "is-on" : ""}" data-mode="custom" title="${escapeHtml(customHint(settings.global))}">Personalizada</button>`;
}

function modeName(settings) {
  return settings.custom ? "Personalizada" : LEVEL_NAME[settings.global] ?? "Media";
}

/**
 * Grupos de retos. Con la historia «Personalizado» los retos de historia se agrupan por su
 * historia de origen.
 */
function ruleGroups(rulesState) {
  const byId = Object.fromEntries(rulesState.rules.map((r) => [r.id, r]));
  const groups = [];
  for (const group of GROUPS) {
    if (!group.story) {
      groups.push({ title: group.title, items: group.ids.map((id) => byId[id]).filter(Boolean) });
      continue;
    }
    const storyRules = rulesState.rules.filter((r) => r.story);
    const mixed = storyRules.filter((r) => r.optIn);
    if (!mixed.length) {
      groups.push({ title: group.title, items: storyRules });
      continue;
    }
    const byStory = new Map();
    mixed.forEach((r) => byStory.set(r.storyTitle, [...(byStory.get(r.storyTitle) ?? []), r]));
    byStory.forEach((items, title) => groups.push({ title: `Historia: ${title}`, items }));
  }
  return groups.filter((group) => group.items.length);
}


/* Reglas en pestañas: la página era una sola columna de ~7 pantallas. */
let activeRealismTab = "setup";

const RULE_TABS = [
  { id: "story", label: "Retos de la historia", match: (title) => title === "Reglas de tu historia" || title.startsWith("Historia:") },
  { id: "market", label: "Mercado y dinero", match: (title) => title === "Mercado y dinero" },
  { id: "squad", label: "Plantilla e identidad", match: (title) => title === "Plantilla e identidad" },
  { id: "board", label: "Contratos y junta", match: (title) => title === "Contratos y junta" },
];

function ruleTabs(rulesState, custom, explainHtml) {
  const groups = ruleGroups(rulesState);
  return RULE_TABS.map((tab) => {
    const mine = groups.filter((g) => tab.match(g.title));
    const items = mine.flatMap((g) => g.items);
    if (!items.length && tab.id !== "market") return null;
    const states = items.map((r) => r.status?.state);
    const mark = states.includes("bad") ? "bad" : states.includes("warn") ? "warn" : "";
    const showTitles = mine.length > 1;
    return {
      id: tab.id,
      label: tab.label,
      count: items.length,
      mark,
      content: `${mine
        .map(
          (group) => `
          <section class="rule-group">
            ${showTitles ? `<h2 class="rule-group-title">${escapeHtml(group.title)}</h2>` : ""}
            <div class="rule-grid">${group.items.map((rule) => renderRule(rule, custom)).join("")}</div>
          </section>`,
        )
        .join("")}${tab.id === "market" ? explainHtml : ""}`,
    };
  }).filter(Boolean);
}

function renderRealismTabs(tabs) {
  if (!tabs.some((t) => t.id === activeRealismTab)) activeRealismTab = tabs[0]?.id ?? "setup";
  const buttons = tabs
    .map(
      (t) => `<button type="button" role="tab" class="subtab${t.id === activeRealismTab ? " active" : ""}" data-realism-tab="${t.id}" aria-selected="${t.id === activeRealismTab}">
        ${escapeHtml(t.label)}${t.count ? ` <span class="subtab-count">${t.count}</span>` : ""}${t.mark ? ` <span class="subtab-mark subtab-mark-${t.mark}" title="${t.mark === "bad" ? "Te pasas en alguna regla" : "Alguna regla está en el límite"}"></span>` : ""}
      </button>`,
    )
    .join("");
  const panes = tabs
    .map((t) => `<div class="subtab-pane${t.id === activeRealismTab ? " active" : ""}" data-realism-pane="${t.id}"${t.id === activeRealismTab ? "" : " hidden"}>${t.content}</div>`)
    .join("");
  return `<div class="subtab-layout realism-tabs"><nav class="subtabs" role="tablist" aria-label="Apartados de las reglas">${buttons}</nav><div class="subtab-content">${panes}</div></div>`;
}

function bindRealismTabs(root) {
  root.querySelectorAll("[data-realism-tab]").forEach((btn) =>
    btn.addEventListener("click", () => {
      activeRealismTab = btn.getAttribute("data-realism-tab");
      root.querySelectorAll("[data-realism-tab]").forEach((b) => {
        const on = b === btn;
        b.classList.toggle("active", on);
        b.setAttribute("aria-selected", String(on));
      });
      root.querySelectorAll("[data-realism-pane]").forEach((pane) => {
        const on = pane.getAttribute("data-realism-pane") === activeRealismTab;
        pane.hidden = !on;
        pane.classList.toggle("active", on);
      });
    }),
  );
}

/** Cabecera de tus retos: resumen IA, recuento y activar o quitar todos. Cada reto se activa en su tarjeta. */
function renderPicker(rulesState) {
  const playable = rulesState.rules.filter((r) => r.applies);
  const chosen = playable.filter((r) => r.chosen).length;
  return `
    <section class="card challenge-card">
      <div id="challenge-summary-slot">${renderSummary()}</div>
      <header class="card-head">
        <h2>Tus retos</h2>
        <div class="challenge-actions">
          <button type="button" class="btn-link" data-challenges="all">Activar todos</button>
          <button type="button" class="btn-link" data-challenges="none">Quitar todos</button>
        </div>
      </header>
      <p class="muted small">Juegas ${chosen} de ${playable.length} retos. Activa o quita cada uno con el interruptor de su tarjeta; los que quites no cuentan en el Mercado ni en el Editor.</p>
    </section>`;
}

/** Editor de las cantidades de un reto (sustituyen al valor del nivel). */
function renderEdit(rule) {
  const edit = rule.edit;
  if (!edit) return "";
  const values = edit.own ?? edit.current?.[rule.level] ?? {};
  const fields = edit.fields
    .map(
      (f) => `<label class="rule-param">${escapeHtml(f.label)}
        <span class="rule-param-row"><input type="number" min="${f.min}" max="${f.max}" step="${f.step}" value="${escapeHtml(String(values[f.key] ?? ""))}" data-edit-key="${escapeHtml(f.key)}" />${f.unit ? ` ${escapeHtml(f.unit)}` : ""}</span>
      </label>`,
    )
    .join("");
  return `<details class="rule-edit" ${rule.userValue ? "open" : ""}>
      <summary>${rule.userValue ? "Cantidad tuya (editar)" : "Editar cantidades"}</summary>
      <div class="rule-edit-fields">${fields}</div>
      <div class="rule-edit-actions">
        <button type="button" class="btn-small" data-edit-save>Guardar</button>
        ${rule.userValue ? `<button type="button" class="btn-link" data-edit-reset>Volver al valor del nivel</button>` : ""}
      </div>
      <p class="muted small">Tu cantidad se aplica en cualquier dificultad.</p>
    </details>`;
}

let summaryState = { data: null, run: null };

/** Resumen IA del tipo de reto que forman los retos activos. */
function renderSummary() {
  const { data, run } = summaryState;
  const s = data?.summary;
  let status = "";
  if (run?.state === "running") status = `<p class="muted small">La IA está resumiendo tus retos…</p>`;
  else if (run?.state === "error") status = `<p class="rules-banner is-warn">No se pudo generar el resumen: ${escapeHtml(run.message)}</p>`;
  else if (!s) status = `<p class="muted small">Activa tus retos y pulsa «Generar ahora»: la IA te resume qué tipo de reto vas a jugar.</p>`;
  else if (data.stale) status = `<p class="muted small">Has cambiado los retos: pulsa «Regenerar» para un resumen nuevo.</p>`;
  return `
    <div class="challenge-summary ${data?.stale && s ? "is-stale" : ""}">
      <div class="challenge-summary-head">
        <span class="challenge-summary-label">Tu tipo de reto · IA</span>
        <button type="button" class="btn-link" data-summary-run ${run?.state === "running" ? "disabled" : ""}>${s ? "Regenerar" : "Generar ahora"}</button>
      </div>
      ${
        s
          ? `<h3>${escapeHtml(s.tipo || "Tu reto")}${s.dificultad ? ` <span class="story-chip">${escapeHtml(s.dificultad)}</span>` : ""}</h3>
             <p>${escapeHtml(s.resumen || "")}</p>
             ${s.claves?.length ? `<ul class="rule-details">${s.claves.map((c) => `<li>${escapeHtml(c)}</li>`).join("")}</ul>` : ""}`
          : ""
      }
      ${status}
    </div>`;
}

// Insignia pequeña: la regla lleva un extra de la junta (promesas u objetivos cumplidos). El detalle va en el texto emergente.
function extraBadge(rule) {
  const extra = rule.boardExtra;
  if (!extra?.amount) return "";
  const tip = ["Esta regla incluye un extra de la junta, que se gasta entero:", ...(extra.notes ?? [])].join("\n");
  return ` <span class="rule-extra" tabindex="0" title="${escapeHtml(tip)}" aria-label="${escapeHtml(tip)}">▲ extra</span>`;
}

function renderRule(rule, custom) {
  const state = rule.status?.state ?? "off";
  const levelText = rule.active ? rule.levels[rule.level]?.text : "";
  const details = rule.status?.details ?? [];
  const off = !rule.applies || !rule.active;
  return `
    <article class="rule-card ${off ? "is-off" : ""} rule-${state}" data-rule="${escapeHtml(rule.id)}">
      <header class="rule-head">
        <div>
          <h3>${escapeHtml(rule.title)}${extraBadge(rule)}</h3>
          <p class="muted small">${escapeHtml(rule.summary)}</p>
        </div>
        <div class="rule-head-side">
          <span class="rule-state rule-state-${state}">${escapeHtml(STATE_LABEL[state] ?? state)}</span>
          ${
            rule.applies
              ? `<button type="button" class="rule-switch ${rule.chosen ? "is-on" : ""}" role="switch" aria-checked="${rule.chosen ? "true" : "false"}" data-challenge="${escapeHtml(rule.id)}" title="${rule.chosen ? "Quitar este reto" : "Jugar este reto"}"><span class="rule-switch-knob" aria-hidden="true"></span><span class="rule-switch-text">${rule.chosen ? "Activo" : "Inactivo"}</span></button>`
              : ""
          }
        </div>
      </header>
      ${
        rule.applies && rule.active
          ? custom
            ? `<div class="seg-group" role="group" aria-label="Dificultad de ${escapeHtml(rule.title)}">${levelButtons(rule.level, "data-rule-level")}</div>`
            : rule.userValue
              ? `<span class="rule-level-tag">Cantidad tuya</span>`
              : `<span class="rule-level-tag seg-${rule.level}">Nivel ${escapeHtml(rule.levelLabel ?? LEVEL_NAME[rule.level] ?? "")}</span>`
          : ""
      }
      ${levelText ? `<p class="rule-limit">${escapeHtml(levelText)}</p>` : ""}
      ${rule.active ? renderEdit(rule) : ""}
      ${rule.status?.text && rule.active ? `<p class="rule-status">${escapeHtml(rule.status.text)}</p>` : rule.applies ? `<p class="muted small">No lo juegas. Actívalo con el interruptor.</p>` : `<p class="muted small">${escapeHtml(rule.why || "")}</p>`}
      ${details.length ? `<ul class="rule-details">${details.map((d) => `<li>${escapeHtml(d)}</li>`).join("")}</ul>` : ""}
      ${
        rule.applies && rule.active && !rule.userValue
          ? `<details class="rule-levels"><summary>Ver los tres niveles para tu club</summary>
              <ul>${SHOWN_LEVELS.map((lv) => `<li class="${rule.level === lv ? "is-on" : ""}"><strong>${LEVEL_NAME[lv]}:</strong> ${escapeHtml(rule.levels[lv].text)}</li>`).join("")}</ul>
            </details>`
          : ""
      }
    </article>`;
}

export function bindRealism({ career, scope }) {
  const root = document.getElementById("realism-root");
  if (!assertCareerReady(career, root)) return;

  let real = null;
  let busy = false;
  summaryState = { data: null, run: getChallengeSummaryRun() };

  const paintSummary = () => {
    const slot = document.getElementById("challenge-summary-slot");
    if (!slot) return;
    slot.innerHTML = renderSummary();
    bindSummaryButton();
  };
  const loadSummary = () =>
    fetchChallengeSummary(career)
      .then((data) => {
        if (!scope.isActive()) return;
        summaryState.data = data;
        paintSummary();
      })
      .catch(() => {});
  function bindSummaryButton() {
    root.querySelector("[data-summary-run]")?.addEventListener("click", () => runChallengeSummary(career, { force: true }));
  }
  const onSummary = (event) => {
    if (!scope.isActive()) {
      window.removeEventListener("challenge-summary", onSummary);
      return;
    }
    summaryState.run = event.detail;
    if (event.detail.state === "done") summaryState.data = event.detail.result;
    paintSummary();
  };
  window.addEventListener("challenge-summary", onSummary);

  const apply = async (patch) => {
    if (busy) return;
    busy = true;
    root.classList.add("is-busy");
    try {
      const result = await saveRulesSettings(career, patch);
      if (!scope.isActive()) return;
      real = { ...real, rules: result.rules };
      paint();
      loadSummary();
    } catch (error) {
      if (scope.isActive()) root.insertAdjacentHTML("afterbegin", renderStatus(error.message, "error"));
    } finally {
      busy = false;
      root.classList.remove("is-busy");
    }
  };

  const paint = () => {
    const rulesState = real.rules ?? { rules: [], settings: { global: "medium", custom: false, overrides: {}, off: [] } };
    const settings = rulesState.settings;
    const prestige = real.prestige ?? {};
    const league = real.league ?? {};
    const violations = rulesState.violations ?? [];
    const warnings = rulesState.warnings ?? [];

    root.innerHTML = `
      <section class="kpi-row">
        ${kpi("Prestigio del club", `${prestige.value ?? "—"}<small>/10</small>`, `${prestige.label ?? ""} · ${league.short ?? ""}`)}
        ${kpi("Liga", stars(league.stars), league.name ?? "")}
        ${kpi("Reglas activas", `${rulesState.activeCount ?? 0}<small>/${rulesState.rules.length}</small>`, `${modeName(settings)}${rulesState.story ? ` · ${rulesState.story.title}` : " · sin historia"}`)}
        <div class="kpi ${violations.length ? "kpi-bad" : warnings.length ? "kpi-warn" : ""}">
          <span class="kpi-label">Estado</span>
          <span class="kpi-value">${violations.length ? `${violations.length}<small> te pasas</small>` : warnings.length ? `${warnings.length}<small> en el límite</small>` : "Todo bien"}</span>
          <span class="kpi-sub">${escapeHtml(violations[0]?.text ?? warnings[0]?.text ?? "Cumples todas las reglas activas")}</span>
        </div>
      </section>

      ${renderRealismTabs([
        {
          id: "setup",
          label: "Historia y dificultad",
          content: `
            ${renderStories(rulesState)}
            <section class="card difficulty-card">
              <header class="card-head"><h2>Dificultad</h2></header>
              <div class="seg-group seg-big" role="group" aria-label="Dificultad">${modeButtons(settings)}</div>
              <p class="muted small">${escapeHtml(settings.custom ? customHint(settings.global) : `${LEVELS.find((l) => l.id === settings.global)?.hint ?? ""} Todas las reglas usan este nivel; con «Personalizada» eliges el de cada una.`)}</p>
            </section>
            ${renderPicker(rulesState)}`,
        },
        clubChallengesTab(),
        ...ruleTabs(rulesState, Boolean(settings.custom), `
      <section class="card">
        <header class="card-head"><h2>Cómo se calcula la viabilidad de un fichaje</h2></header>
        <ul class="explain-list">
          <li><span class="verdict verdict-ok">Viable</span> El nivel del jugador (media + reputación internacional) no supera el prestigio de tu club.</li>
          <li><span class="verdict verdict-warn">Difícil</span> Está 1-2 escalones por encima: tendrás que pagar más o prometerle minutos.</li>
          <li><span class="verdict verdict-bad">Improbable</span> Muy por encima de tu club o fuera de presupuesto.</li>
          <li>El sueldo solo deja un aviso: los sueldos del juego son orientativos y no cambian el veredicto.</li>
          <li>Ayudan: ser exjugador del club, estar libre, tener 31 años o más, tener 2 o más compatriotas en tu vestuario, o estar en el último año de contrato (precio estimado al 60%).</li>
        </ul>
      </section>`),
      ])}`;

    bindRealismTabs(root);
    mountClubChallenges(root, career, scope);
    root.querySelectorAll("[data-story]").forEach((btn) =>
      btn.addEventListener("click", () => apply({ story: btn.getAttribute("data-story") || null })),
    );
    root.querySelectorAll("[data-mode]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-mode");
        // Personalizada parte del nivel que tenías; los niveles por regla que ya eligieras se conservan.
        apply(mode === "custom" ? { custom: true } : { custom: false, global: mode });
      }),
    );
    root.querySelectorAll("[data-rule-level]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const id = btn.closest("[data-rule]").getAttribute("data-rule");
        const overrides = { ...(settings.overrides ?? {}), [id]: btn.getAttribute("data-rule-level") };
        // Elegir un nivel quita tu cantidad propia: si no, el nivel no cambiaría nada en la tarjeta.
        const rule = rulesState.rules.find((r) => r.id === id);
        apply(rule?.userValue ? { overrides, values: { [id]: null } } : { overrides });
      }),
    );
    root.querySelectorAll("[data-edit-save]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const card = btn.closest("[data-rule]");
        const values = {};
        card.querySelectorAll("[data-edit-key]").forEach((input) => {
          if (input.value.trim() !== "") values[input.getAttribute("data-edit-key")] = Number(input.value);
        });
        apply({ values: { [card.getAttribute("data-rule")]: values } });
      }),
    );
    root.querySelectorAll("[data-edit-reset]").forEach((btn) =>
      btn.addEventListener("click", () => apply({ values: { [btn.closest("[data-rule]").getAttribute("data-rule")]: null } })),
    );
    bindSummaryButton();
    root.querySelectorAll("[data-challenge]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-challenge");
        const rule = rulesState.rules.find((r) => r.id === id);
        // Los retos de «Personalizado» se eligen (lista on); el resto se quitan (lista off).
        const key = rule?.optIn ? "on" : "off";
        const list = new Set(settings[key] ?? []);
        if (list.has(id)) list.delete(id);
        else list.add(id);
        apply({ [key]: [...list] });
      }),
    );
    root.querySelectorAll("[data-challenges]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const all = btn.getAttribute("data-challenges") === "all";
        const playable = rulesState.rules.filter((r) => r.applies);
        const off = new Set(settings.off ?? []);
        const on = new Set(settings.on ?? []);
        playable.forEach((r) => {
          if (r.optIn) all ? on.add(r.id) : on.delete(r.id);
          else all ? off.delete(r.id) : off.add(r.id);
        });
        apply({ off: [...off], on: [...on] });
      }),
    );
  };

  // Cualquier cambio de la partida (fichajes, salidas, cesiones, diario, presupuesto) vuelve a
  // calcular las reglas sin recargar. Los cambios hechos desde esta misma vista ya se pintan solos.
  const onDataChanged = () => {
    if (!scope.isActive()) {
      window.removeEventListener("career-data-changed", onDataChanged);
      return;
    }
    if (busy) return;
    fetchClubRealism(career.edition, career.team)
      .then((payload) => {
        if (!scope.isActive()) return;
        real = payload;
        paint();
        loadSummary();
      })
      .catch(() => {});
  };
  window.addEventListener("career-data-changed", onDataChanged);

  fetchClubRealism(career.edition, career.team)
    .then((payload) => {
      if (!scope.isActive()) return;
      real = payload;
      paint();
      loadSummary();
    })
    .catch((error) => {
      if (!scope.isActive()) return;
      root.innerHTML = errorState(error.message);
    });
}
