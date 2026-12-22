---
name: probar-en-copia
description: Cómo probar cambios de FIFA Career Companion con datos reales sin tocar la partida del usuario. Copia la partida del FC Ural (perfil «aur») a un perfil de prueba, la usa y la borra al terminar. Úsala SIEMPRE antes de ejecutar acciones que escriben en data/career_saves (Editor, Bandeja, sucesos, pasar de temporada, reglas, IA) o de probar en el navegador.
---

# Probar en una copia de la partida

La partida real del usuario es **`data/career_saves/17/fc_ural_yekaterinburg/aur/`** (FIFA 17, FC Ural, perfil «AuR»). **Nunca escribas en ella**: ni con la app, ni con scripts, ni con tests. Tampoco en las demás partidas del usuario. `data/career_saves` está versionado en git.

## 1. Crear la copia

Elige un perfil de prueba con el prefijo `zz_` (por ejemplo `zz_prueba_<tema>`). Si ya existe, usa otro nombre: no lo sobrescribas sin mirar qué contiene.

```bash
SRC="data/career_saves/17/fc_ural_yekaterinburg/aur"
DST="data/career_saves/17/fc_ural_yekaterinburg/zz_prueba_tema"
test -e "$DST" && echo "YA EXISTE" || cp -r "$SRC" "$DST"
```

Ajusta la identidad de la copia, porque la app usa el nombre de la carpeta y lo que hay dentro:
- `meta.csv`: `profileId` = `zz_prueba_tema` y `profileName` = «Prueba tema» (solo la fila de datos);
- `squad.json`: `"profile": "zz_prueba_tema"`;
- no borres `meta.csv` (el contador de temporada volvería a 1) ni dejes `aur` en él (Setup mostraría la copia con el identificador de la partida real);
- borra las copias de seguridad que no hagan falta (`story_state.backup-*.json`).

```bash
python - "$DST" zz_prueba_tema "Prueba tema" <<'PY'
import csv, json, sys, pathlib
d, pid, name = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
rows = list(csv.DictReader(open(d / "meta.csv", encoding="utf-8")))
for r in rows: r["profileId"], r["profileName"] = pid, name
with open(d / "meta.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
sq = d / "squad.json"
if sq.exists():
    data = json.loads(sq.read_text(encoding="utf-8")); data["profile"] = pid
    sq.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
PY
```

## 2. Usarla

- **API**: pasa `profileId: "zz_prueba_tema"` en el body o `?ctx=17|FC Ural Yekaterinburg|zz_prueba_tema`. Comprueba antes de cada POST que el perfil es el de prueba.
- **Navegador**: en Setup («Cambiar de club»), elige la partida «Prueba tema». Hazlo también para cambios solo visuales: abrir la Bandeja, Inicio o Historia ya escribe en la partida. Al acabar, vuelve a dejar elegida la partida real del usuario (se guarda en localStorage `fifa-cm-career`).
- **Python directo**: llama a las funciones con `(17, "FC Ural Yekaterinburg", "zz_prueba_tema")`.
- **Servidor**: si no lo has arrancado tú, no lo pares ni lo reinicies. Puede haber otra sesión trabajando a la vez. Las `lru_cache` de `data.py` solo se limpian reiniciando; si necesitas reiniciar, pregunta.
- Para repetir una prueba desde cero, borra la copia y vuelve a crearla. No intentes «deshacer» a mano.
- Para probar algo puntual sin disco, mejor un test en `backend/tests/` con estado en memoria (sustituye `inbox.load` y `inbox._store`, como en `test_inbox_rules.py`).

## 3. Qué comprobar después de una acción

Repasa la cadena de la acción en `fifa-cm-dev/references/cadenas-de-efectos.md` y mira los archivos de la copia:
- `squad.json`: `players`, `movements[0]` (`mid`, `budgetFee`, `budgetWage`), `budget`, `seasonOffset`, `window`, `reviews`, `shortlistRef`, `log[0]`;
- `transactions.csv`: el apunte con su `movementId`;
- `story_state.json`: mensajes nuevos (`key`, `status`), `meters`, `promises`, `processed`;
- `season_log.json`, `season_path.json`, `season_reviews.json`, `edades_por_periodo.json`;
- tras la revisión de octubre o marzo: cambian `reviews` y el registro; ventana, medias, `seasonOffset` y `meta.csv` siguen igual;
- tras guardar y cargar partida: los archivos quedan idénticos a los de la copia y aparece «Antes de la última carga»;
- en la app: «Actualizar datos» encendido, insignia de la Bandeja, IA «Desactualizada», ruta de la temporada.

## 4. Al terminar

- Borra la copia si ya no hace falta, o dile al usuario cómo se llama y dónde está para que decida.
- Si probaste «Guardar partida» o «Cargar partida», borra también `_backups/partidas/17/fc_ural_yekaterinburg/zz_prueba_<tema>/`. No toques `_backups/partidas/…/aur`: son las copias del usuario.
- `git status -- data/career_saves`: la partida `aur` no debe tener cambios hechos por ti. Si los tiene, avisa al usuario en lugar de revertirlos por tu cuenta.
- No hagas commit de perfiles `zz_*`.
