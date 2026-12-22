#!/usr/bin/env bash
#
# FIFA CM Enhancer: instala lo que falte y arranca la app en Linux.
#
#   bash arrancar.sh
#
# La primera vez instala Python (si no está), el entorno virtual, los
# requirements dentro de ese entorno, Node.js y las dependencias del frontal.
# Las siguientes veces comprueba que todo sigue ahí y solo arranca.
# Para cerrar la app: Ctrl+C.

set -uo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$RAIZ" || exit 1

LOCAL="$RAIZ/.linux"          # lo que se descarga solo para este proyecto
VENV="$RAIZ/.venv"
NODE_LOCAL="$LOCAL/node"
NODE_RAMA="v24"               # versión de Node que se descarga si hace falta
PUERTO_BACK=8000
PUERTO_FRONT=5173
URL_WEB="http://localhost:$PUERTO_FRONT"
URL_SALUD="http://127.0.0.1:$PUERTO_BACK/api/health"

PID_BACK=""
PID_FRONT=""

# ---------------------------------------------------------------- Mensajes

if [ -t 1 ]; then
  AZUL=$'\e[1;36m'; VERDE=$'\e[32m'; ROJO=$'\e[1;31m'; FIN=$'\e[0m'
else
  AZUL=""; VERDE=""; ROJO=""; FIN=""
fi

paso()  { printf '\n%s[%s/6] %s%s\n' "$AZUL" "$1" "$2" "$FIN"; }
info()  { printf '   ... %s\n' "$*"; }
ok()    { printf '   %sOK%s  %s\n' "$VERDE" "$FIN" "$*"; }
error() { printf '\n%sERROR%s  %s\n' "$ROJO" "$FIN" "$*" >&2; exit 1; }

# ---------------------------------------------------------------- Utilidades

# Instala paquetes del sistema con el gestor de la distribución.
instalar_sistema() {
  local sudo=()
  if [ "$(id -u)" -ne 0 ]; then
    command -v sudo >/dev/null || error "Hace falta instalar $* y no tienes sudo. Instálalo como root y vuelve a ejecutar el script."
    sudo=(sudo)
    info "Puede que te pida tu contraseña para instalar: $*"
  fi
  case "$GESTOR" in
    apt)    "${sudo[@]}" apt-get update && "${sudo[@]}" apt-get install -y "$@" ;;
    dnf)    "${sudo[@]}" dnf install -y "$@" ;;
    pacman) "${sudo[@]}" pacman -S --needed --noconfirm "$@" ;;
    zypper) "${sudo[@]}" zypper --non-interactive install "$@" ;;
    *)      return 1 ;;
  esac
}

detectar_gestor() {
  GESTOR=""
  if   command -v apt-get >/dev/null; then GESTOR=apt
  elif command -v dnf     >/dev/null; then GESTOR=dnf
  elif command -v pacman  >/dev/null; then GESTOR=pacman
  elif command -v zypper  >/dev/null; then GESTOR=zypper
  fi
}

# Deja en PYTHON el primer Python 3.10 o superior que encuentre.
buscar_python() {
  local candidato
  for candidato in python3 python3.14 python3.13 python3.12 python3.11 python3.10 python; do
    if "$candidato" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      PYTHON="$(command -v "$candidato")"
      return 0
    fi
  done
  return 1
}

huella() { sha256sum "$1" | cut -d' ' -f1; }

# Las comprobaciones de red usan Python para no depender de curl.
responde() {
  "$PY" - "$1" 2>/dev/null <<'PYEOF'
import sys, urllib.request
abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
abrir(sys.argv[1], timeout=3).read(1)
PYEOF
}

puerto_ocupado() {
  "$PY" - "$1" 2>/dev/null <<'PYEOF'
import socket, sys
for host in ("127.0.0.1", "::1"):
    try:
        socket.create_connection((host, int(sys.argv[1])), timeout=1).close()
        sys.exit(0)
    except OSError:
        pass
sys.exit(1)
PYEOF
}

abrir_navegador() {
  if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null; then
    xdg-open "$URL_WEB" >/dev/null 2>&1 &
  fi
}

parar() {
  trap '' INT TERM HUP PIPE
  local pid
  if [ -n "$PID_BACK$PID_FRONT" ]; then
    printf '\n%sCerrando la app...%s\n' "$AZUL" "$FIN"
    # Cada servidor va en su propio grupo: así se cierran también sus hijos.
    for pid in $PID_FRONT $PID_BACK; do kill -TERM -- "-$pid" 2>/dev/null; done
    for _ in {1..50}; do
      sleep 0.1
      for pid in $PID_FRONT $PID_BACK; do kill -0 -- "-$pid" 2>/dev/null && continue 2; done
      break
    done
    for pid in $PID_FRONT $PID_BACK; do kill -KILL -- "-$pid" 2>/dev/null; done
    ok "Backend y frontal cerrados."
  fi
}
trap parar EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP PIPE

# Espera a que una dirección responda, mientras el proceso siga vivo.
esperar() {
  local url="$1" pid="$2" nombre="$3" s
  for s in {1..120}; do
    responde "$url" && return 0
    kill -0 "$pid" 2>/dev/null || error "El $nombre se ha cerrado al arrancar. Mira el mensaje que ha dejado justo encima."
    [ $((s % 10)) -eq 0 ] && info "El $nombre sigue arrancando..."
    sleep 1
  done
  error "El $nombre no responde después de 2 minutos."
}

# ---------------------------------------------------------------- Comienzo

printf '%s=== FIFA CM Enhancer ===%s\n' "$AZUL" "$FIN"
info "Carpeta: $RAIZ"

[ "$(uname -s)" = "Linux" ] || error "Este script es para Linux. En Windows sigue los pasos del README."
if [ ! -f requirements.txt ] || [ ! -f backend/app/main.py ] || [ ! -f frontend/package.json ]; then
  error "No encuentro la app. El script tiene que estar en la carpeta principal del proyecto."
fi

detectar_gestor
{ mkdir -p "$LOCAL" && printf '*\n' > "$LOCAL/.gitignore"; } || error "No puedo escribir en $RAIZ."

# ---------------------------------------------------------------- 1. Python

paso 1 "Python"
PYTHON=""
if buscar_python; then
  ok "Ya instalado: $("$PYTHON" --version) ($PYTHON)"
else
  info "No hay Python 3.10 o superior. Lo instalo..."
  case "$GESTOR" in
    apt)    instalar_sistema python3 python3-venv ca-certificates ;;
    dnf)    instalar_sistema python3; buscar_python || instalar_sistema python3.12 || instalar_sistema python3.11 ;;
    pacman) instalar_sistema python ;;
    zypper) instalar_sistema python3; buscar_python || instalar_sistema python312 || instalar_sistema python311 ;;
    *)      error "No reconozco tu distribución. Instala Python 3.10 o superior a mano y vuelve a ejecutar el script." ;;
  esac
  buscar_python || error "No he podido instalar Python 3.10 o superior (tu distribución puede traer uno más antiguo). Instálalo a mano y vuelve a ejecutar el script."
  ok "Instalado: $("$PYTHON" --version)"
fi

# ---------------------------------------------------------------- 2. Entorno virtual

paso 2 "Entorno virtual"
if [ -d "$VENV/Scripts" ] && [ ! -d "$VENV/bin" ]; then
  VENV="$LOCAL/venv"
  info "La carpeta .venv es de Windows. No la toco y uso .linux/venv."
fi
PY="$VENV/bin/python"

# El entorno vale si su Python funciona y si 'activate' apunta a esta carpeta
# (deja de hacerlo cuando se mueve o se copia el proyecto).
venv_valido() {
  [ -f "$VENV/bin/activate" ] && "$PY" -m pip --version >/dev/null 2>&1 || return 1
  local activo
  # shellcheck disable=SC1091
  activo="$(source "$VENV/bin/activate" && python -c 'import sys; print(sys.prefix)')" || return 1
  [ "$activo" -ef "$VENV" ]
}

if venv_valido; then
  ok "Ya creado: $VENV"
else
  if [ -e "$VENV" ]; then
    info "El entorno está incompleto, o el proyecto ha cambiado de sitio. Lo creo de nuevo..."
  else
    info "Creando el entorno en $VENV ..."
  fi
  if ! "$PYTHON" -c 'import venv, ensurepip' 2>/dev/null; then
    info "A tu Python le falta el módulo venv. Lo instalo..."
    if [ "$GESTOR" = apt ]; then
      instalar_sistema "python$("$PYTHON" -c 'import sys; print("%d.%d" % sys.version_info[:2])')-venv" ||
        error "No he podido instalar el módulo venv de Python."
    else
      error "Instala el módulo venv de Python con el gestor de paquetes de tu distribución y vuelve a ejecutar el script."
    fi
  fi
  "$PYTHON" -m venv --clear "$VENV" || error "No he podido crear el entorno virtual."
  venv_valido || error "El entorno virtual se ha creado, pero no funciona."
  ok "Entorno creado."
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"
ok "Entorno activado: lo de Python se instala aquí dentro, no en tu máquina."

# ---------------------------------------------------------------- 3. Requirements

paso 3 "Dependencias del backend (requirements.txt)"
MARCA_PY="$VENV/.requirements.sha256"
if [ "$(cat "$MARCA_PY" 2>/dev/null)" = "$(huella requirements.txt)" ] &&
   python -c 'import fastapi, uvicorn, pandas' 2>/dev/null; then
  ok "Ya instaladas."
else
  info "Instalando con pip. La primera vez puede tardar unos minutos..."
  python -m pip install --disable-pip-version-check -r requirements.txt ||
    error "Ha fallado la instalación con pip. ¿Tienes conexión a internet?"
  huella requirements.txt > "$MARCA_PY"
  ok "Dependencias del backend instaladas."
fi

# ---------------------------------------------------------------- 4. Node.js

# Vite 6 funciona con Node 18, 20 y 22 o superior.
node_valido() {
  command -v npm >/dev/null &&
    node -e 'const v = +process.versions.node.split(".")[0]; process.exit(v === 18 || v === 20 || v >= 22 ? 0 : 1)' 2>/dev/null
}

paso 4 "Node.js"
if ! node_valido && [ -x "$NODE_LOCAL/bin/node" ]; then
  PATH="$NODE_LOCAL/bin:$PATH"; hash -r
fi
if node_valido; then
  ok "Ya instalado: Node $(node --version) ($(command -v node))"
else
  if command -v node >/dev/null; then
    info "Tu Node ($(node --version 2>/dev/null)) no sirve para esta app, o le falta npm. No lo toco."
  fi
  case "$(uname -m)" in
    x86_64)        ARQ=x64 ;;
    aarch64|arm64) ARQ=arm64 ;;
    *)             error "No hay descarga de Node para tu procesador ($(uname -m)). Instala Node 22 o superior a mano." ;;
  esac
  info "Descargando Node $NODE_RAMA de nodejs.org, solo para este proyecto (.linux/node)..."
  python - "$NODE_RAMA" "$ARQ" "$NODE_LOCAL" <<'PYEOF' || error "No he podido descargar Node. ¿Tienes conexión a internet?"
import hashlib, os, shutil, sys, tarfile, tempfile, urllib.request

rama, arq, destino = sys.argv[1:]
base = f"https://nodejs.org/dist/latest-{rama}.x/"
sumas = urllib.request.urlopen(base + "SHASUMS256.txt", timeout=60).read().decode()
suma, nombre = next(
    linea.split() for linea in sumas.splitlines() if linea.endswith(f"-linux-{arq}.tar.gz")
)
with tempfile.TemporaryDirectory(dir=os.path.dirname(destino)) as tmp:
    fichero = os.path.join(tmp, nombre)
    with urllib.request.urlopen(base + nombre, timeout=60) as origen, open(fichero, "wb") as salida:
        shutil.copyfileobj(origen, salida)
    with open(fichero, "rb") as descargado:
        if hashlib.sha256(descargado.read()).hexdigest() != suma:
            sys.exit("La descarga de Node está dañada. Vuelve a ejecutar el script.")
    with tarfile.open(fichero) as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extraction_filter = tarfile.data_filter
        tar.extractall(tmp)
    shutil.rmtree(destino, ignore_errors=True)
    os.rename(os.path.join(tmp, nombre[: -len(".tar.gz")]), destino)
PYEOF
  PATH="$NODE_LOCAL/bin:$PATH"; hash -r
  node_valido || error "Node se ha descargado, pero no funciona en este sistema. Instala Node 22 o superior a mano."
  ok "Instalado: Node $(node --version)"
fi

# ---------------------------------------------------------------- 5. Frontal

paso 5 "Dependencias del frontal (npm)"
MARCA_JS="frontend/node_modules/.package-lock.sha256"
# Cargar vite falla si node_modules viene de Windows, porque trae binarios de cada sistema.
if [ "$(cat "$MARCA_JS" 2>/dev/null)" = "$(huella frontend/package-lock.json)" ] &&
   (cd frontend && node --input-type=module -e 'await import("vite")') >/dev/null 2>&1; then
  ok "Ya instaladas."
else
  info "Instalando con npm en frontend/node_modules..."
  (cd frontend && npm ci --no-audit --no-fund) || error "Ha fallado la instalación con npm. ¿Tienes conexión a internet?"
  huella frontend/package-lock.json > "$MARCA_JS"
  ok "Dependencias del frontal instaladas."
fi

# ---------------------------------------------------------------- 6. Arranque

paso 6 "Arranque"
if responde "$URL_SALUD" && responde "$URL_WEB"; then
  ok "La app ya estaba en marcha: $URL_WEB"
  abrir_navegador
  exit 0
fi
for puerto in $PUERTO_BACK $PUERTO_FRONT; do
  if puerto_ocupado "$puerto"; then
    error "El puerto $puerto está ocupado por otro programa, o por una copia de la app a medio cerrar. Mira cuál es con:  ss -ltnp | grep :$puerto"
  fi
done

if responde "${OLLAMA_BASE_URL:-http://127.0.0.1:11434}"; then
  ok "Ollama está abierto: la IA local está disponible."
else
  info "Ollama no está abierto. Es opcional: la app funciona sin él."
fi

info "Comprobando el backend..."
# Con --reload, uvicorn se queda abierto aunque el código falle: mejor saberlo antes.
python -c 'import backend.app.main' || error "El backend tiene un fallo y no puede arrancar. Mira el mensaje de encima."

info "Arrancando el backend (puerto $PUERTO_BACK)..."
PYTHONUNBUFFERED=1 setsid python -m uvicorn backend.app.main:app --reload --reload-dir backend \
  --host 127.0.0.1 --port "$PUERTO_BACK" > >(sed -u 's/^/[backend] /') 2>&1 &
PID_BACK=$!
esperar "$URL_SALUD" "$PID_BACK" "backend"
ok "Backend en marcha."

info "Arrancando el frontal (puerto $PUERTO_FRONT)..."
setsid npm --prefix frontend run dev > >(sed -u 's/^/[frontal] /') 2>&1 &
PID_FRONT=$!
esperar "$URL_WEB" "$PID_FRONT" "frontal"
ok "Frontal en marcha."

printf '\n%s=== Todo listo. Abre %s ===%s\n' "$VERDE" "$URL_WEB" "$FIN"
printf 'Deja esta terminal abierta mientras juegas. Para cerrar la app, pulsa Ctrl+C.\n\n'
abrir_navegador

wait -n "$PID_BACK" "$PID_FRONT"
error "Uno de los dos servidores se ha cerrado. Mira el último mensaje de [backend] o [frontal]."
