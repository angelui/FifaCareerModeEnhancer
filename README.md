# FIFA Career Companion

Compañero de escritorio para el modo carrera de FIFA, de FIFA 15 a FIFA 22. Tú juegas en tu consola o PC, y la app añade realismo, reglas, un mercado con criterio y una historia con consecuencias.

> La app **no lee ni modifica la partida de FIFA**. Lo que pasa en el juego (fichajes, clasificación, goleadores, derbis…) lo apuntas tú.

- [Instalación](#instalación)
- [Arranque diario](#arranque-diario)
- [Primeros pasos](#primeros-pasos)
- [Qué incluye](#qué-incluye)
- [Dónde se guarda la partida](#dónde-se-guarda-la-partida)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Desarrollo y pruebas](#desarrollo-y-pruebas)

## Instalación

Necesitas:

- **Python 3.10 o superior**
- **Node.js 18 o superior**
- **Ollama** (opcional), para los textos escritos con IA local

Los comandos son para PowerShell y se ejecutan desde la raíz del proyecto.

```powershell
# Backend (Python)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Frontend (Node)
cd frontend
npm.cmd install
```

En Git Bash, el entorno se activa con `source .venv/Scripts/activate`.

### IA local (opcional)

1. Instala [Ollama](https://ollama.com) y déjalo abierto.
2. Descarga el modelo que usa la app:

   ```powershell
   ollama pull qwen2.5:3b
   ```

Para usar otro modelo instalado, elígelo en «Herramientas de IA», en el menú. Mientras no elijas uno, se usa la variable de entorno `OLLAMA_MODEL` o, si no existe, `ai.ollamaModel` de `frontend/public/config/app.json`. Si Ollama está en otra dirección, usa `OLLAMA_BASE_URL` (por defecto, `http://127.0.0.1:11434`).

Sin Ollama la app funciona igual: la Bandeja, el chat y el Informe de fichaje usan textos o cálculos propios con los datos de tu partida.

## Arranque diario

Hacen falta dos terminales, las dos abiertas en la raíz del proyecto.

**Terminal 1, backend:**

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2, frontend:**

```powershell
cd frontend
npm.cmd run dev
```

Abre **http://localhost:5173** en el navegador. El puerto 8000 es el servidor de datos, no la web.

Al abrirla, una pantalla de carga prepara los jugadores de todas las ediciones. Si algo falla, mira la solución de problemas en [`commands.txt`](commands.txt).

## Primeros pasos

1. En **Empezar carrera**, elige la edición de FIFA y tu club. Puedes tener varios perfiles por club.
2. Si no te decides, usa **Selección aleatoria** (club o jugador al azar) o mira el **Archivo de clubes**, que compara cada club entre ediciones.
3. En **Reglas**, elige la dificultad y, si quieres, una historia.
4. Sigue la **Ruta de la temporada**, la barra de arriba. Te lleva por los pasos de verano, invierno y final de temporada.
5. Apunta en la app lo que haces en FIFA: fichajes y salidas en el Editor o el Mercado, y sucesos en la Bandeja.

## Qué incluye

| Sección | Para qué sirve |
| --- | --- |
| **Inicio** | Panel con lo esencial de tu club y los mensajes pendientes. |
| **Mapa del club** | Acceso visual a todas las secciones, con el siguiente paso de la ruta. Tiene una pestaña de Resumen. |
| **Bandeja del despacho** | Mensajes de la junta, la prensa, los agentes, el vestuario y la afición. Tus respuestas mueven los medidores de Junta, Vestuario y Afición, y pueden traer promesas, restricciones o cambios de presupuesto. También apuntas aquí sucesos como derbis, lesiones o copas. |
| **Contexto de la partida** | Historia de la carrera (arcos y capítulos), clasificación, cambios en la plantilla, goleadores y progresión. |
| **Club** | Historia, plantilla y leyendas, finanzas, identidad y evolución entre ediciones. |
| **Editor de plantilla y ventana** | Editar jugadores y presupuesto, registrar llegadas y salidas, abrir el mercado de invierno y pasar de temporada. |
| **Cantera** | Juveniles y subida al primer equipo. |
| **Mercado** | Sugerencias, buscador y preselección, con la viabilidad de cada fichaje según tu club. Incluye Ojeador, Director deportivo e Informe de fichaje. |
| **Junta y rivales** | Objetivos de la junta, rivales y tabla prevista de tu liga. |
| **Reglas** | Reglas de mercado y plantilla con dificultad (Baja, Media o Alta), historias como La Fábrica o Moneyball, retos propios de tu club según su historia real, y cupos de extranjeros por liga. |

Además, en todas las secciones:

- **Preguntar**: chat sobre tu partida, abajo a la derecha.
- **Guardar partida** y **Cargar partida**: copias de seguridad, al pie del menú lateral.

Los demás clubes también evolucionan: sus jugadores cumplen años, progresan y cambian de valor. Puedes desactivarlo en el Editor.

## Dónde se guarda la partida

Los cambios se guardan solos en tu ordenador, en una carpeta por partida:

```text
data/career_saves/<edición>/<club>/<perfil>/
```

Los datos originales de los jugadores no se modifican.

### Copias de la partida

- **Guardar partida** crea una copia completa. Si no hay cambios desde la última, no la duplica.
- **Cargar partida** muestra las 3 copias más nuevas. Antes de cargar una, guarda la partida actual como «Antes de la última carga», por si quieres recuperarla.
- **Copias automáticas**: la app también guarda sola la partida antes de abrir el invierno, pasar de temporada o restaurar la plantilla. Están en «Cargar partida», con el botón «Recuperar».
- Las copias están en `_backups/partidas/<edición>/<club>/<perfil>/`. Se conservan las 3 más nuevas y la última automática de cada tipo; las anteriores se borran.

> `_backups/` no entra en git. Si cambias de ordenador, copia esa carpeta a mano.

## Estructura del proyecto

```text
├── backend/
│   ├── app/                  # API (FastAPI) y lógica de la partida
│   │   ├── main.py           # Rutas de la API
│   │   ├── data.py           # Carga y búsqueda de jugadores
│   │   ├── overlay.py        # Plantilla editada de cada partida
│   │   ├── realism.py        # Prestigio y viabilidad de fichajes
│   │   ├── rules_engine.py   # Reglas con dificultad
│   │   ├── stories.py        # Historias de carrera
│   │   ├── club_challenges.py # Retos del club: deber y temporadas épicas
│   │   ├── inbox.py          # Bandeja del despacho
│   │   ├── career_story.py   # Arcos y capítulos
│   │   ├── genai.py          # IA local (Ollama)
│   │   ├── saves.py          # Partidas guardadas
│   │   └── save_copies.py    # Guardar y cargar copias
│   └── tests/                # Pruebas
├── data/
│   ├── players_15…20.csv     # Jugadores de FIFA 15 a 20
│   ├── other_dataset_15_22/  # Ligas y datos extra; jugadores de FIFA 21 y 22
│   └── career_saves/         # Tus partidas
├── docs/                     # Cupos de extranjeros y sus fuentes
├── frontend/                 # Web (Vite y JavaScript, sin framework)
│   ├── public/config/app.json  # Ediciones, menú y modelo de IA
│   └── src/
│       ├── views/            # Una vista por sección
│       └── ui/               # Componentes compartidos
├── _backups/                 # Copias locales (fuera de git)
├── CAMBIOS.md                # Historial detallado de cambios
├── commands.txt              # Arranque rápido y solución de problemas
└── requirements.txt          # Dependencias de Python
```

## Desarrollo y pruebas

Con el entorno activado y desde la raíz, cada archivo de `backend/tests` se ejecuta como módulo:

```powershell
python -m backend.tests.test_save_copies
```

Con el backend en marcha, la lista completa de rutas de la API está en http://127.0.0.1:8000/docs (esa página necesita internet).

## Privacidad

Los datos de jugadores y tus partidas están en tu ordenador, y la IA se ejecuta en local con Ollama. Solo necesitas internet para instalar las dependencias y descargar el modelo.
