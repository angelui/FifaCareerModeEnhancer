// Buscador de jugadores compartido por todas las secciones (Mercado, Plantilla, Editor, Despacho IA).
//
// - Una sola caché en memoria: la misma búsqueda hecha en otra sección se reutiliza al instante.
// - Si ya tenemos la lista completa de una búsqueda más corta («kan» con menos resultados que el
//   límite), la más larga («kante») se filtra aquí mismo sin volver a preguntar al backend.
// - Las peticiones iguales en vuelo se comparten.
// - Se vacía con clearApiMemo() (cambios en la plantilla, reglas, ventana de mercado…) y caduca sola.

const TTL_MS = 5 * 60 * 1000;
const MAX_ENTRIES = 300;

const cache = new Map(); // key -> { at, players, limit, folded }
const inflight = new Map(); // key -> Promise<players>

// Igual que fold_text() del backend: sin mayúsculas ni acentos.
const FOLD_EXTRA = { ø: "o", Ø: "o", ł: "l", Ł: "l", đ: "d", Đ: "d", ð: "d", Ð: "d", ß: "ss", æ: "ae", Æ: "ae", œ: "oe", Œ: "oe", ı: "i", þ: "th", Þ: "th" };
export function foldText(value) {
  return String(value ?? "")
    .replace(/[øØłŁđĐðÐßæÆœŒıþÞ]/g, (ch) => FOLD_EXTRA[ch] ?? ch)
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .trim();
}

export function clearPlayerSearchCache() {
  cache.clear();
  inflight.clear();
}

function scopeKey(ctx, edition, params) {
  const { club, nationality, positions, positionMode } = params;
  return [ctx, edition, club ?? "", foldText(nationality), positions ?? "", positions ? positionMode : ""].join("|");
}

function fresh(entry) {
  return entry && Date.now() - entry.at < TTL_MS;
}

function haystack(player) {
  return foldText([player.name, player.fullName, player.club, player.nationality].join("\u001f"));
}

/** Resultado ya disponible sin red: la misma búsqueda, o una más corta que vino completa. */
function fromCache(scope, query, limit) {
  const exact = cache.get(`${scope}#${query}`);
  // Sirve si pidió al menos tantos como ahora, o si vino completa.
  if (fresh(exact) && (exact.limit >= limit || exact.players.length < exact.limit)) return exact.players.slice(0, limit);
  if (query.length < 2) return null;
  for (const [key, entry] of cache) {
    if (!key.startsWith(`${scope}#`) || !fresh(entry)) continue;
    const prev = key.slice(scope.length + 1);
    // Completa = el backend devolvió menos que el límite: no hay más coincidencias.
    if (prev.length < 2 || !query.includes(prev) || entry.players.length >= entry.limit) continue;
    entry.folded ??= entry.players.map(haystack);
    const players = entry.players.filter((_, i) => entry.folded[i].includes(query)).slice(0, limit);
    remember(scope, query, players, limit);
    return players;
  }
  return null;
}

function remember(scope, query, players, limit) {
  if (cache.size >= MAX_ENTRIES) cache.delete(cache.keys().next().value);
  cache.set(`${scope}#${query}`, { at: Date.now(), players, limit, folded: null });
}

/**
 * Devuelve los jugadores de la búsqueda, usando la caché compartida si se puede.
 * `load()` hace la petición real al backend.
 */
export function cachedPlayerSearch(ctx, edition, rawQuery, params, load) {
  const query = foldText(rawQuery);
  const scope = scopeKey(ctx, edition, params);
  const hit = fromCache(scope, query, params.limit);
  if (hit) return Promise.resolve(hit.map((p) => ({ ...p })));

  const key = `${scope}#${query}#${params.limit}`;
  if (!inflight.has(key)) {
    const promise = load()
      .then((players) => {
        if (inflight.get(key) === promise) remember(scope, query, players, params.limit);
        return players;
      })
      .finally(() => {
        if (inflight.get(key) === promise) inflight.delete(key);
      });
    inflight.set(key, promise);
  }
  return inflight.get(key).then((players) => players.map((p) => ({ ...p })));
}
