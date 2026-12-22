// Preferencias locales por carrera (no es seguimiento de partidos: solo cómo quieres consultar).
const KEY = "fifa-cm-prefs";

function store() {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "{}");
  } catch {
    return {};
  }
}

function careerKey(career) {
  return `${career?.edition}|${career?.team}|${career?.profileId ?? "default"}`;
}

function read(career) {
  return store()[careerKey(career)] ?? {};
}

function write(career, patch) {
  const all = store();
  all[careerKey(career)] = { ...(all[careerKey(career)] ?? {}), ...patch };
  localStorage.setItem(KEY, JSON.stringify(all));
}

export function getNarrativeVariant(career) {
  return Number(read(career).narrativeVariant ?? 0);
}

export function nextNarrativeVariant(career) {
  const next = getNarrativeVariant(career) + 1;
  write(career, { narrativeVariant: next });
  return next;
}

// Último cierre apuntado en el Editor (clasificación y top 5) aunque no se haya guardado aún.
export function getCheckpointDraft(career) {
  return read(career).checkpointDraft ?? null;
}

export function setCheckpointDraft(career, draft) {
  write(career, { checkpointDraft: draft ?? null });
}

// Vista de campo de «Plantilla completa»: formación y reparto de jugadores por posición.
export function getPitch(career) {
  return read(career).pitch ?? null;
}

export function setPitch(career, pitch) {
  write(career, { pitch: pitch ?? null });
  window.dispatchEvent(new CustomEvent("lineup-changed"));
}

export function getActiveChallenges(career) {
  return new Set(read(career).challenges ?? []);
}

export function setChallenge(career, id, active) {
  const set = getActiveChallenges(career);
  if (active) set.add(id);
  else set.delete(id);
  write(career, { challenges: [...set] });
}
