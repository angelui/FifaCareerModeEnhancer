const icons = {
  map: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2V6Zm6-2v14m6-12v14" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>`,
  academy: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21v-9M12 12c0-4 3-7 7-7 0 4-3 7-7 7Zm0 2c0-3-2.5-5.5-6-5.5 0 3 2.5 5.5 6 5.5Z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/></svg>`,
  edit: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16v4Zm9-13 4 4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/></svg>`,
  shield: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2 4 5v6c0 5 3.4 9.7 8 11 4.6-1.3 8-6 8-11V5l-8-3Z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>`,
  target: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.6"/><circle cx="12" cy="12" r="5" fill="none" stroke="currentColor" stroke-width="1.6"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/></svg>`,
  users: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M16 11a3 3 0 1 0-3-3 3 3 0 0 0 3 3ZM8 11a3 3 0 1 0-3-3 3 3 0 0 0 3 3Zm8 2c2.2 0 4 1.2 4 3v1H12v-1c0-1.8 1.8-3 4-3ZM4 16c0-1.8 1.8-3 4-3s4 1.2 4 3v1H4v-1Z" fill="currentColor"/></svg>`,
  book: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h8a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4Zm10 0h4v16h-4V4Z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>`,
  archive: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="4" rx="1" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M5 8v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8M10 12h4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>`,
  arrow: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h12M13 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  back: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 12H7M11 6l-6 6 6 6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  spark: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Zm7 11 .9 2.1L22 17l-2.1.9L19 20l-.9-2.1L16 17l2.1-.9L19 14Z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>`,
  context: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 3 8l9 5 9-5-9-5Z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="m3 13 9 5 9-5M3 17.5 12 22l9-4.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" opacity="0.7"/></svg>`,
  summary: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="7" height="7" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.6"/><rect x="13" y="4" width="7" height="7" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.6"/><rect x="4" y="13" width="7" height="7" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M13 14h7M13 17h7M13 20h4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>`,
  home: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 11 12 4l8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1v-8Z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>`,
  scale: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v16M6 20h12M5 8h14M5 8l-3 6a3 3 0 0 0 6 0L5 8Zm14 0-3 6a3 3 0 0 0 6 0l-3-6Z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/></svg>`,
  swap: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7h12l-3-3M17 17H5l3 3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  save: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h11l3 3v13H5V4Zm3 0v5h7V4M8 20v-6h8v6" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>`,
  history: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12a8 8 0 1 0 2.6-5.9L4 8.5M4 4v4.5h4.5M12 8v4.5l3 1.8" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/></svg>`,
  dice: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="3" fill="none" stroke="currentColor" stroke-width="1.6"/><circle cx="9" cy="9" r="1.3" fill="currentColor"/><circle cx="15" cy="15" r="1.3" fill="currentColor"/><circle cx="15" cy="9" r="1.3" fill="currentColor"/><circle cx="9" cy="15" r="1.3" fill="currentColor"/></svg>`,
  table: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M3 10h18M9 10v9M15 10v9" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>`,
  inbox: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16v12H4V6Zm0 0 8 7 8-7" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>`,
};

export function icon(name, className = "icon") {
  const markup = icons[name] ?? icons.shield;
  return `<span class="${className}">${markup}</span>`;
}

export function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function button(label, { type = "button", variant = "primary", className = "", attrs = "" } = {}) {
  return `<button type="${type}" class="btn btn-${variant} ${className}" ${attrs}>${label}</button>`;
}

export function ratingClass(value) {
  const ovr = Number(value);
  if (!Number.isFinite(ovr)) return "rt-none";
  if (ovr >= 85) return "rt-elite";
  if (ovr >= 78) return "rt-gold";
  if (ovr >= 70) return "rt-silver";
  if (ovr >= 60) return "rt-bronze";
  return "rt-low";
}

export function ratingBadge(value, { size = "" } = {}) {
  return `<span class="rating ${ratingClass(value)}${size ? ` rating-${size}` : ""}">${escapeHtml(String(value ?? "—"))}</span>`;
}

/**
 * Línea de una posición: "gk" (portero), "def" (defensa), "mid" (mediocentro), "att" (delantero).
 * Fuente única de la clasificación; los colores están en panels.css (.pos-gk / .pos-def / .pos-mid / .pos-att).
 */
const POSITION_LINES = {
  GK: "gk",
  CB: "def", LB: "def", RB: "def", LWB: "def", RWB: "def", SW: "def",
  CDM: "mid", CM: "mid", CAM: "mid", LM: "mid", RM: "mid", LCM: "mid", RCM: "mid", LDM: "mid", RDM: "mid", LAM: "mid", RAM: "mid",
  LW: "att", RW: "att", LF: "att", CF: "att", RF: "att", ST: "att", LS: "att", RS: "att",
};

export function positionLine(code) {
  return POSITION_LINES[String(code ?? "").trim().toUpperCase()] ?? "";
}

/** Una posición como etiqueta de color según su línea. */
export function positionTag(code, extraClass = "") {
  const text = String(code ?? "").trim();
  if (!text) return "";
  const line = positionLine(text);
  return `<span class="pos-tag${line ? ` pos-${line}` : ""}${extraClass ? ` ${extraClass}` : ""}">${escapeHtml(text)}</span>`;
}

/** Varias posiciones ("ST, CF" o lista) como etiquetas de color. Si no hay ninguna, muestra «—». */
export function positionTags(value, { empty = "—" } = {}) {
  const list = (Array.isArray(value) ? value : String(value ?? "").split(/[,/]/)).map((v) => String(v).trim()).filter(Boolean);
  if (!list.length) return empty ? escapeHtml(empty) : "";
  return `<span class="pos-tags">${list.map((p) => positionTag(p)).join("")}</span>`;
}

export function stars(count, max = 5) {
  const filled = Math.max(0, Math.min(max, Number(count) || 0));
  return `<span class="stars" aria-label="${filled} de ${max}">${"★".repeat(filled)}<span class="stars-off">${"★".repeat(max - filled)}</span></span>`;
}

/** Color de acento estable por club (para dar identidad visual a cada partida). */
export function clubHue(name) {
  let hash = 0;
  for (const ch of String(name ?? "")) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return hash % 360;
}

export function clubInitials(name) {
  const words = String(name ?? "")
    .replace(/[^\p{L}\p{N} ]/gu, " ")
    .split(/\s+/)
    .filter((w) => w && !/^(fc|cf|cd|ud|sc|ac|afc|rcd|sd|ca|club|de|del|la|el)$/i.test(w));
  const picked = (words.length ? words : [String(name ?? "?")]).slice(0, 2);
  if (picked.length === 1) return picked[0].slice(0, 2).toUpperCase();
  return picked.map((w) => w[0]).join("").toUpperCase();
}

/** Nacionalidades a mostrar: todas las que tienen más de 1 jugador y como mínimo las `minimum` principales. */
export function nationalitiesToShow(entries, minimum = 3) {
  const sorted = [...entries].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0]), undefined, { sensitivity: "base" }));
  return sorted.filter(([, count], index) => count > 1 || index < minimum);
}

// Texto para buscar sin mayúsculas ni acentos: «Barça» -> «barca», «Radošević» -> «radosevic».
const FOLD_EXTRA = { ø: "o", ł: "l", đ: "d", ð: "d", ß: "ss", æ: "ae", œ: "oe", ı: "i", þ: "th" };
export function foldText(value) {
  return String(value ?? "")
    .toLowerCase()
    .replace(/[øłđðßæœıþ]/g, (ch) => FOLD_EXTRA[ch])
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim();
}
