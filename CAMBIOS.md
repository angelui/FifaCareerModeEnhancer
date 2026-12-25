# Rediseño v2 (diciembre 2026)

Copia de seguridad de lo anterior: carpeta `_backup_antes_rediseno/`.

## Qué cambia
- **Navegación**: un único sidebar fijo con todas las secciones (Inicio, Club, Plantilla, Mercado, Junta y rivales, Reglas, Historias) y el Despacho IA aparte. Al cambiar de sección solo se repinta el contenido; dentro de cada sección hay pestañas horizontales. Las peticiones se cachean, así que volver a una sección es instantáneo.
- **Inicio**: panel tipo dashboard que cabe en una pantalla (prestigio, presupuesto, tope salarial, fichajes por ventana, objetivos, eventos y vestuario).
- **Motor de realismo** (`backend/app/realism.py`, endpoint `/api/editions/{e}/realism`):
  - Prestigio del club 1-10 según once ideal, estrellas de la liga y posición prevista en su liga.
  - Viabilidad de cada fichaje (Viable / Difícil / Improbable) con reputación internacional, presupuesto, jerarquía salarial, contrato, edad y vínculo con el club.
  - Roles de plantilla tipo promesas de FIFA (Crucial, Importante, Rotación, Promesa, Suplente, Transferible) con avisos de contrato y relevo.
  - Objetivos de la junta por categorías e importancia, tabla prevista de la liga y retos opcionales activables.
- **Narrativa** en español con muchas más variantes, eventos de temporada tipo carta y botón «Nuevas historias».
- **Sin seguimiento de partidos**: se quitó el formulario de partidos; Junta y rivales es solo consulta.
- **Despacho IA**: Narrador, Ojeador, Director deportivo, Sala de prensa y Presidente. Prompts en español con los datos de realismo como contexto.
- **Visual**: paleta nueva, medias con color tipo carta, escudo con color por club, sin Google Fonts (100% offline), esqueletos de carga y solo las tablas tienen scroll propio.
- Arreglado un fallo en `saves.py` que daba error 500 al leer una partida guardada.

## Editor de plantilla y mejoras del Mercado

- Nueva sección **Editor** (menú Club): editar media, potencial, edad, valor, sueldo, contrato y posiciones; quitar jugadores; añadir con autocompletar; fijar presupuesto de fichajes y tope salarial; pasar a la temporada siguiente (misma edición FIFA) eligiendo a quién renovar; historial y botón para restaurar.
- Los cambios se guardan solo en la partida: `data/career_saves/<edición>/<club>/<perfil>/squad.json`. La base raíz no se toca.
- El frontend envía `ctx=edición|club|perfil` en cada petición y el backend usa esa plantilla en todas las secciones (Plantilla, Club, Mercado, Reglas, Junta, Historias e IA). Al pasar de temporada también sube el contador de temporada de la partida.
- Mercado: plus de fichaje por compatriotas (más de 1 jugador de su nacionalidad en el club), filtro de edad y check "Priorizar nacionalidades del club" (más de 1 / más de 0).

## Movimientos con dinero, cesiones y diario automático

- Editor: las llegadas pueden ser traspaso, cesión o libre; las salidas, venta, cesión, salida libre o rescisión. Fichar descuenta del presupuesto y vender suma.
- Las cesiones de entrada vuelven a su club y las de salida regresan al pasar de temporada.
- Cada movimiento del Editor o del Mercado se apunta solo en el Diario de fichajes (Plantilla).
- Mercado: botón «Ya lo he fichado» en cada sugerencia; el reto «Ventanas realistas» avisa cuando ya has llegado al límite.
- Editor y Reglas muestran fichajes de la temporada frente al límite realista, y lo gastado e ingresado.
- Los jugadores cedidos no cuentan para el tope salarial (jerarquía).

## IA bajo demanda

- La IA ya no se ejecuta sola al abrir la app. En el Despacho IA cada parte (Narrador, Ojeador, Director deportivo, Sala de prensa y Presidente) tiene su botón **Ejecutar IA**.
- La última ejecución de cada parte se guarda en la partida (`ai_cache.json`) con su fecha, y se ve al volver al Despacho IA. Un punto junto a cada parte indica si está al día (verde) o desactualizada (naranja).
- Si cambias datos (Editor, fichajes, reglas, nueva temporada), el Despacho IA avisa de que las generaciones no están actualizadas y de cuáles son, pero sigue mostrando la última. No se regenera nada hasta que pulses «Ejecutar IA».
- El botón **Actualizar datos** de la barra lateral se enciende al cambiar datos. Al pulsarlo se recarga la sección actual y todas las demás con los datos nuevos (plantilla, club, prestigio, presupuesto recomendado, narrativa, mercado, reglas, junta e historias). No ejecuta la IA. Aunque no lo pulses, las demás secciones ya leen los datos nuevos al abrirlas.

## Reglas con dificultad (Nada / Baja / Media / Alta)

- Nueva pantalla **Reglas**: dificultad general y nivel propio para cada una de las 13 reglas. Se guarda en la partida (`rules.json`).
- Los límites se calculan para tu club (prestigio, liga, presupuesto y plantilla) y se comprueban solos con el Editor: «Cumples», «En el límite», «Te pasas» o «A tu criterio» (las que no se pueden medir).
- Reglas: ventanas de fichajes, presupuesto usable, jerarquía salarial, respeta el prestigio, un solo fichaje estrella, vender a tus estrellas (clubes pequeños), tamaño y edad de la plantilla, cantera, identidad nacional (clubes con base nacional clara), extracomunitarios, renovaciones de veteranos, no fichar al rival y castigo de la junta.
- El Mercado marca en rojo lo que rompería cada candidato con tus reglas activas.
- El Editor avisa de las reglas que rompes, aplica solo la renovación de 1 año a los veteranos y, al pasar de temporada, pregunta si cumpliste los objetivos críticos para recortar el presupuesto.
- La IA recibe las reglas activas y las que estás rompiendo; cambiar la dificultad enciende «Actualizar datos».

## Historias de carrera

- En Reglas puedes elegir una **historia**: La Fábrica (cantera), La Vieja Guardia (veteranos), Profunda deuda, Nuevo rico, Reconstrucción, Orgullo local o Moneyball. «Sin historia» deja la carrera libre.
- Cada historia añade reglas propias que se comprueban solas, cambia el presupuesto de fichajes (salvo que lo fijes tú en el Editor) y sustituye los objetivos de finanzas, cantera y marca de la junta por otros acordes. La exigencia en liga también se ajusta (Profunda deuda baja, Nuevo rico sube).
- Todo depende de la dificultad general (Baja, Media o Alta). Con «Nada» la historia usa los valores de Baja.
- Los objetivos de la junta muestran su progreso («Cumplido», «En curso», «A tu criterio»), medido contra el inicio de la temporada. Pasar de temporada reinicia esa referencia.
- La IA conoce la historia elegida y sus objetivos.

## Editor: ordenar, colores de media y marcas de salida

- Clic en el título de una columna del Editor para ordenar: primer clic descendente, segundo ascendente, tercero vuelve al orden original. El orden se mantiene al guardar y no borra lo que estés editando en otras filas.
- La media (MED) del Editor tiene el fondo de color tipo carta, igual que en el resto de pantallas, y cambia al momento mientras la editas.
- Nueva franja de color para menos de 60 (gris pizarra) en toda la app; el bronce va de 60 a 69.
- Nueva columna **Estado**: Transferible (lista de traspasos), Cedible (lista de cesiones) o Se retira. Se guarda en la partida con «Guardar» como el resto de campos y aparece como etiqueta junto al nombre. Al pasar de temporada, los marcados «Se retira» se retiran y los que vuelven de cesión pierden la marca de cedible.

## Cupos de extranjeros reales por liga y temporada

- Nuevo `backend/app/foreign_rules.py`: cada liga define quién cuenta como extranjero (fuera de UE/EEE/Suiza con Cotonú en España y Francia, o simplemente no nacional en Turquía, Rusia, Arabia Saudí, MLS, Japón, Corea, Argentina...), el cupo de cada temporada y si se aplica a la plantilla, a los fichajes (Italia) o solo por partido (Brasil, Liga MX, China, Rusia hasta 2019/20).
- Antes se usaba la lista de la UE para todas las ligas (un alemán no contaba como extranjero en Turquía) y una cifra fija sin temporada.
- Reglas, Mercado, Inicio y la viabilidad de fichajes usan la regla nueva. Detalle y fuentes en `docs/cupos_extranjeros.md`.

## Viabilidad en «Buscar jugador» (Mercado)

- Cada resultado de «Buscar jugador» muestra ahora la misma valoración que Sugerencias: veredicto (Viable / Difícil / Improbable), precio estimado, rol esperado, motivos y las reglas de dificultad que rompería. También tiene el botón «+ Ya lo he fichado».
- Los jugadores que ya son de tu plantilla salen marcados como «Ya en tu plantilla», sin valoración.
- Backend: `/api/editions/{e}/players/search` acepta `?club=` y añade `feasibility` a cada resultado (`data.annotate_feasibility`, que reutiliza `assess_record` calculando la base del club una sola vez). Sin `club`, la respuesta es la de siempre.

## Mercado más rápido, nacionalidades y sección Resumen

- **Mercado más rápido**: la carga de Sugerencias pasa de ~1,9 s a ~0,2 s y la búsqueda de jugadores de ~0,4 s a ~0,02 s (medido con la partida de FC Ural Yekaterinburg). El CSV ya se leía una sola vez; lo lento era el trabajo por jugador: para cada uno de los ~11.000 candidatos se recalculaba la media del once de todos los clubes y se consultaba `squad.json` en disco varias veces. Ahora esa tabla se calcula una vez por petición (`data.py`), los clubes-selección se cachean por edición y `overlay.load` memoriza la plantilla editada durante la petición (`overlay.py`). Los resultados son idénticos.
- **Nacionalidad** en su propia columna en Sugerencias, Recomendados y Buscar jugador. El buscador ahora también encuentra por nacionalidad (como ya decía su texto).
- Nueva sección **Resumen** (primera del menú): una tarjeta por sección (Inicio, Club, Plantilla, Editor, Diario de fichajes, Mercado, Junta y rivales, Reglas, Historias y Archivo de clubes) con lo esencial y un botón «Abrir». Si hay generaciones de IA guardadas, resume cada parte (Narrador, Ojeador, Director deportivo, Sala de prensa, Presidente) con su fecha y el aviso de «Desactualizada». Usa los mismos endpoints que cada sección y que la hoja resumen .xlsx (`frontend/src/views/summary.js`).
- **Búsquedas sin mayúsculas ni acentos**: «radosevic» encuentra a Radošević, «muller» a Müller y «odegaard» a Ødegaard. Vale para Buscar jugador (Mercado, Editor, Despacho IA, Plantilla) en el backend (`fold_text` y un índice por edición en `data.py`) y para los selectores de club del frontend (`foldText` en `ui.js`, usado por `combobox.js`).

## Sala de prensa arreglada y chat de la carrera

- **Sala de prensa**: los titulares salían como `{'titulo': '…'}` y a veces con texto roto («gran poten015151525253 promesa»). Ahora toda la salida de la IA pasa por una limpieza (`genai.clean_text` y `genai.sanitize_result`): saca el texto de los objetos, corta el texto donde el modelo se rompe (termina en «…») y quita etiquetas sobrantes como «Muy calmada:». El prompt pide cadenas de texto con un ejemplo de formato, la temperatura baja de 0,9 a 0,7 y se penalizan las repeticiones.
- Los titulares se muestran con su tono (Elogioso, Crítico, Rumores) y las respuestas con el suyo (Calmada, Ambiciosa, Polémica). Si la IA no devuelve nada legible, pide volver a ejecutarla.
- Las generaciones ya guardadas (`ai_cache.json`) se limpian al leerlas; la de FC Ural Yekaterinburg (FIFA 17) se ha limpiado también en disco.
- **Chat de la carrera**: botón «Preguntar» abajo a la derecha en todas las secciones. Preguntas libres («¿por qué no cumplo este objetivo?», «¿qué significa esta regla?», «¿cuánto me queda para fichar?»). La IA local responde en 2-5 frases con los datos de la partida: plantilla, objetivos de la junta y apuntados, partidos, fichajes de la temporada, diario de fichajes, reglas activas con su estado e historia. Recuerda las últimas preguntas.
- Sin IA (Ollama apagado o sin modelo), el chat lo dice claramente y responde con los datos de la partida que encajan con la pregunta (objetivos, reglas, dinero o partidos).
- La conversación se guarda en la partida (`chat.json`) y se puede borrar. Backend: `backend/app/career_chat.py` y `GET/POST /api/career-chat`. Frontend: `frontend/src/ui/career-chat.js`.

## Editor: sueldos, cesiones de dos años y cantera

- Al añadir un jugador se pide también su sueldo (viene el de la base y se puede cambiar).
- Nueva llegada «Cesión de dos años»: se queda la temporada siguiente y vuelve a su club al acabar la segunda.
- Los cedidos a tu club se marcan en violeta (etiqueta «Cedido» y fila resaltada).
- **Salario disponible** (antes «Tope de sueldo por jugador»): al fichar o subir un canterano se resta su sueldo; al vender, ceder, dejar libre o rescindir, se suma automáticamente.
- **Subir un canterano creado por el juego**: formulario en «Añadir jugador» para dar de alta a los juveniles que no están en la base (nombre, posiciones, edad, media, potencial, nacionalidad, sueldo y contrato). Llevan la etiqueta «Cantera».
- Con la regla «Vender a tus estrellas» activa, el Editor muestra debajo del valor de cada jugador el precio desde el que aceptas venderlo (valor × el múltiplo de la regla).
- **Mercado · Buscar jugador**: nuevo desplegable «Nacionalidad». Arriba salen las nacionalidades que ya tienen representación en tu plantilla (con cuántos jugadores), luego el resto. Se puede buscar solo por nacionalidad o combinarla con el texto (endpoint `/api/editions/{e}/nationalities` y parámetro `nationality` en la búsqueda).
- **Mercado · avisos de dinero**: en Sugerencias, Recomendados y Buscar jugador cada jugador avisa (⚠, sin excluirlo) si su precio supera tu presupuesto usable o su sueldo supera tu tope semanal, con las cifras. Los campos Presupuesto y Sueldo máx. de Sugerencias ya no vienen rellenos (eran un filtro que excluía); muestran tus límites como referencia y siguen sirviendo de filtro opcional.
- **Mercado · Sugerencias**: también tiene desplegable de Nacionalidad (mismo orden: primero las de tu plantilla). Filtra en el backend (`nationality` en `signing-suggestions`).
- **Mercado · liga y orden**: cada jugador de las listas del Mercado muestra su liga (columna Liga, a partir de la liga de su club). Todas las columnas de Sugerencias, Recomendados y Buscar jugador se ordenan con un clic en el título (desc → asc → orden original), con la misma lógica de ordenación que el Editor (`frontend/src/ui/table-sort.js`, compartido por ambos).
- **Mercado · posiciones**: el campo Posición pasa a ser multiselección. Se añaden posiciones desde un desplegable, una a una, y quedan como etiquetas que se quitan con ×. La casilla decide si el jugador debe tener todas (AND) o basta con una (OR). Está en Sugerencias y en Buscar jugador y el filtro se aplica en el servidor (`position=CB,CM&position_mode=and`), así que vale para todas las listas (`frontend/src/ui/position-filter.js`).
- La tarjeta «Fichajes esta temporada» del Editor usa ya el mismo cálculo que Reglas (regla «Ventanas de fichajes», con tus valores y nivel), y muestra cuántos te quedan.
- Al vender a un titular (el mejor de la plantilla en su posición) se marca solo «Titular: +1 fichaje»: tienes un fichaje más esta temporada para reemplazarlo. Se puede marcar o desmarcar en cualquier salida, y también sumar o quitar fichajes extra a mano desde la tarjeta. Reglas y Mercado cuentan esos extra.

### Buscar jugador: alineado con el resto de la app

- El panel de búsqueda del Mercado usa la misma barra de filtros (`.filter-bar`) que Sugerencias: etiquetas arriba, campos a la misma altura y casilla AND/OR en la misma línea.
- Los selects de los filtros del Mercado comparten el estilo de los campos de texto (`.filter-bar select`).
- El campo de búsqueda ya no empuja la posición ni la casilla fuera de la tarjeta (`.filter-bar .field-grow`).
- Tabla de resultados sin cambios de estilo: usa la misma `data-table` que Sugerencias.
- Despacho IA: botón **Ejecutar todas**, que lanza en orden Narrador, Ojeador, Director deportivo, Sala de prensa y Presidente, muestra el progreso («2 de 5») y guarda cada resultado. Si una falla sigue con las demás y lo indica al final. El Ojeador solo se ejecuta si has elegido un jugador.
- Los jugadores cedidos a tu club no se pueden vender ni ceder: en el Editor solo aparece «Fin de cesión (vuelve a su club)», y el backend rechaza venta o cesión.
- Nueva columna **Rol** en el Editor y campo «Rol en el equipo» al añadir un jugador o subir un canterano: Crucial, Importante, Rotación, Promesa o Suplente (lo que dice su contrato). «Automático» deja que la app lo calcule. El rol fijado se usa también en Plantilla y Reglas.
- Despacho IA › Director deportivo: mismos filtros que Mercado › Sugerencias (presupuesto, sueldo, posiciones con AND/OR, nacionalidad con las de tu plantilla primero, edad, priorizar nacionalidades del club, ocultar improbables y sin agentes libres). Se usan también con «Ejecutar todas».

## Preselección de fichajes e Informe fichaje

- **Mercado › Preselección** (pestaña nueva): fichajes a punto de firmar. Se añaden con «☆ Preseleccionar» en Sugerencias, Recomendados y Buscar jugador (pasa a «★ En preselección»; otro clic lo quita). La tabla es la misma que la de «Buscar jugador»: nacionalidad, club, liga, posición, edad, MED, POT, precio estimado, sueldo, contrato, viabilidad, rol, avisos de dinero y reglas que rompería, con «+ Ya lo he fichado», orden por columnas y «Vaciar» (pide una segunda pulsación). Los que ya has fichado salen como «Ya en tu plantilla».
- Se guarda en la partida (`shortlist.json`, máximo 40 jugadores). Solo se guardan los ids; los datos y la viabilidad se recalculan al abrirla, así que siempre están al día con tu plantilla, presupuesto y reglas.
- **Despacho IA › Informe fichaje** (parte nueva): usa la misma preselección (lo que añadas o quites allí cambia también en el Mercado; tiene su propio buscador para añadir). Marca de 1 a 6 jugadores y «Generar informe». Para cada uno opinan **ojeador, director deportivo, cuerpo técnico, junta directiva, vestuario, afición y prensa**, con postura (A favor / Con dudas / En contra), nota de 0 a 10 y un texto. Al final, un veredicto ponderado (Fichar / Negociar con cautela / Descartar / Bloqueado por la junta) y quién está en contra.
- Con varios jugadores: **comparativa** ordenada por nota y bloque «Si los fichas a todos» (traspasos frente al presupuesto usable, ventanas, tamaño de plantilla, sueldos frente al tope, cupo de extranjeros y jugadores del mismo puesto). Con uno, el mismo bloque como «Impacto en tus límites».
- **IA local con alternativa clara**: si Ollama está listo, el modelo escribe las opiniones con los datos calculados del fichaje (mejor de tu plantilla en su puesto, compatriotas, reglas que rompe, dinero…). Sin Ollama, sin modelo, si tarda demasiado o si devuelve algo ilegible, cada actor usa la **evaluación automática** con los datos de la partida, y el informe dice cuál se usó y por qué («Sin IA local (…)», «La IA falló (…)», «La IA escribió 4 de 7 opiniones…»). Cada tarjeta indica si la escribió la IA o es automática. La casilla «Usar IA local» permite generar al momento sin IA.
- Se evalúa jugador a jugador (progreso «Evaluando 2 de 3: …»); puedes cambiar de parte del Despacho o de sección y la evaluación sigue y se guarda.
- Los informes se guardan en la partida (`transfer_reports.json`, los 15 últimos) para dejar **varias simulaciones** y compararlas en pestañas. Se pueden volver a evaluar o borrar, y avisan si has cambiado datos de la partida desde que se generaron.
- No entra en «Ejecutar todas» (necesita que elijas jugadores).
- Backend: `backend/app/transfer_report.py`; endpoints `GET/POST /api/shortlist` (add, remove, clear) y `GET/POST /api/transfer-reports` (create, evaluate, delete). Frontend: `frontend/src/views/transfer-report.js`, cambios en `roster-tools.fixed.js`, `ai-lab.js`, `api.js` y `styles.css`.

## Saldo por temporada en el Diario de fichajes

- Plantilla > Diario de fichajes muestra arriba una tabla **Saldo por temporada**: compras, ventas, saldo (ventas − compras) y variación de la masa salarial semanal, una fila por temporada y total de la carrera.
- Usa los mismos movimientos que Reglas y el Resumen (`overlay.season_balance`, junto a `season_movements`), servidos en `/api/editions/{e}/realism` como `seasonBalance`. Los apuntes a mano del diario no cuentan, igual que no tocan el presupuesto.
- La masa salarial sigue la lógica del salario disponible del Editor: sueldos que llegan menos sueldos que se van (ventas, cesiones y salidas). Los fichajes guardan ahora el sueldo en el movimiento; en movimientos antiguos se toma el sueldo actual del jugador si sigue en la plantilla. Los canteranos y las salidas libres al pasar de temporada no entran.

## Mercado de invierno, mercado que evoluciona y cierres de temporada

- **Ventanas**: la partida está en el mercado de verano o en el de invierno. Cada fichaje o salida guarda su ventana (los movimientos y partidas anteriores cuentan como verano). La regla «Ventanas de fichajes» comprueba el cupo de verano y el de invierno por separado; el Mercado, el Editor y los informes de fichaje miran la ventana abierta. Los fichajes extra (titular vendido o a mano) cuentan en la ventana en la que se dan.
- **Abrir mercado de invierno** (Editor > Temporada y ventanas): el interruptor «Progresión automática» calcula media temporada de progresión (medias, valor y cláusula; la edad no cambia) y la muestra en una tabla donde puedes corregir la media y el valor de cada jugador antes de abrir el invierno; tus correcciones se respetan al pasar de temporada. Si lo desactivas, la plantilla sigue con los valores que ya tenía («Mantener los valores actuales») o repartes el valor total que marca el juego («Lo pongo yo»). Al pasar de temporada se aplica la otra media: la progresión total de la temporada es la misma pases o no por el invierno. Resumen del verano y avisos de último año de contrato.
- **Mercado que evoluciona** (`backend/app/market_evolution.py`): los jugadores de otros clubes cumplen años, progresan o decaen, cambian de valor, sueldo y cláusula, y renuevan contratos vencidos según las temporadas avanzadas y la ventana abierta. Se puede desactivar en el Editor. Los atributos detallados de la ficha siguen siendo los de la base.
- **Cierres** (`season_log.json`): al abrir el invierno o pasar de temporada puedes ordenar la clasificación de tu liga y apuntar tus 5 máximos goleadores, los 5 con más partidos y los 5 con más asistencias (todo opcional). También se puede guardar sin cambiar de ventana. La IA (chat de carrera) los recibe.
- Diario de fichajes: saldo por temporada con el reparto verano / invierno y apuntes de invierno marcados.

## Contexto de la partida, retos en peligro y masa salarial

- **Nueva sección «Contexto de la partida»** (menú, debajo de Resumen): reúne la información que usan las narrativas y la IA, en pestañas:
  - **Clasificación**: posición actual (último cierre apuntado), prevista por la media del once y tendencia; tabla con una columna por cada cierre (invierno / final de temporada) más la prevista.
  - **Cambios en la plantilla**: llegadas y salidas de cada ventana (verano / invierno) con traspaso y sueldo, cedidos fuera, saldo por temporada y todos los movimientos de la carrera.
  - **Goleadores y progresión**: goleadores, los que más juegan y asistentes del último cierre (y el total de la carrera si hay varias temporadas); los que más progresan y los que bajan (media, potencial y valor frente al inicio de la carrera), cambios al pasar de temporada y canteranos subidos.
  - **Reglas y objetivos**: dificultad, historia, retos activos con su estado, retos en peligro, objetivos de la junta, cupo de extranjeros y masa salarial con su máximo.
  - **Para la IA**: las frases y el resumen JSON que reciben las narrativas, el Despacho IA y el chat.
- Backend: `backend/app/game_context.py` (un solo constructor del contexto) y `GET /api/game-context?edition=&team=&profileId=` (solo lectura).
- **Las narrativas usan el contexto**: el Despacho IA (Narrador, Ojeador, Director deportivo, Sala de prensa, Presidente), el Informe fichaje y el chat de la carrera reciben el bloque `partida` (clasificación real, cambios, goleadores, progresión, masa salarial, retos rotos y en peligro) y se les pide que mande sobre las previsiones. Historias añade arcos «Tu partida» (por encima / por debajo de lo esperado, máximo goleador, el que más crece, la junta vigila los números). El chat sin IA también responde con estos datos (clasificación, goleadores, progresión, masa salarial).
- **Editor › Retos en peligro**: retos activos que ya no se cumplen y los que se cumplen por poco, con valor actual frente al límite. Margen: en € y porcentajes, 10% del límite o menos; en recuentos, 1 o menos si el límite es de 5 o más, y justo en el límite si es menor (constantes `AT_RISK_PCT`, `AT_RISK_UNITS` y `AT_RISK_SMALL_LIMIT` en `rules_engine.py`). Cada regla y reto de historia expone ahora sus medidas (`measures`).
- **Editor › Masa salarial total y máxima permitida**: suma de sueldos de la plantilla (se actualiza al momento al tocar un sueldo, aunque no lo guardes) frente a la máxima de las reglas: la más estricta entre los retos de masa salarial activos (p. ej. «Masa salarial congelada», recortes de historia) y el objetivo de finanzas de la junta. Muestra el margen que queda o lo que te pasas.
- El objetivo de la junta «Mantener la masa salarial por debajo de…» se calcula ahora sobre la masa salarial del inicio de temporada (antes se recalculaba con la plantilla actual y siempre se cumplía) y muestra su progreso.

### Editor en dos pestañas, cierre que se recuerda y orden por posición

- **Editor en dos pestañas**: «Info general» (avisos de reglas, datos de la temporada, masa salarial, retos en peligro, presupuesto y sueldos, historial de cambios y restaurar) y «Plantilla» (añadir jugador, tabla de la plantilla, temporada y ventanas con los botones de abrir el invierno y pasar de temporada, y los cierres apuntados). Al guardar se queda en la pestaña en la que estabas.
- **La página ya no salta al pulsar «Progresión automática»**: el checkbox oculto del interruptor tenía `position: absolute` sin un contenedor posicionado, así que quedaba al final de la página y el navegador bajaba hasta él al enfocarlo. Ahora está dentro del interruptor (`.ed-switch { position: relative }`) y además se conserva el scroll al pintar la vista previa.
- **El cierre (clasificación, goleadores, partidos y asistencias) se recuerda**: el formulario sale relleno con lo último que apuntaste aunque no lo guardaras (borrador por partida en el navegador) o, si no hay borrador, con el último cierre guardado (`season_log.json`). Se edita y se guarda; «Vaciar» lo deja en blanco.
- **Ordenar por posición** va de portero a delantero (primer clic) y de delantero a portero (segundo clic), no por orden alfabético: Editor, Plantilla y Mercado (`positionRank` en `frontend/src/ui/table-sort.js`, con los códigos de la base y sus equivalentes en español).

## Bandeja del despacho y sucesos manuales

- **Nueva sección «Bandeja del despacho»** (menú, debajo de Resumen): sustituye al Narrador, la Sala de prensa, el Presidente y los eventos de Historias por una sola bandeja de mensajes con consecuencias. Historias sale del menú (sigue abriéndose desde Inicio y Resumen) y el Despacho IA se queda con Ojeador, Director deportivo e Informe fichaje; las generaciones antiguas de las partes retiradas se siguen viendo en Resumen y ya no avisan de «desactualizada». El chat de carrera no cambia.
- **El motor decide, la IA solo redacta** (`backend/app/inbox.py`): cada mensaje tiene remitente (presidente, prensa, agente, capitán o afición) y 2-3 respuestas con su efecto visible antes de elegir: medidores, presupuesto de fichajes, objetivo extra de la junta, regla temporal («No puedes vender a X hasta…») o promesa. La IA local (Ollama) reescribe el texto en segundo plano con los hechos y la memoria de la partida; si no está o falla, queda el texto de plantilla. Botones «Redactar con IA» / «Ver texto de plantilla» en cada mensaje. La IA nunca toca los efectos.
- **Tres medidores** (0-100): Junta, Vestuario y Afición. Empiezan en 50 o según cómo vayas frente a lo previsto si ya hay clasificación apuntada. Un solo efecto mueve como mucho 15 puntos; los efectos de presupuesto, como mucho ±10 % del presupuesto de referencia y ±25 % en total (se apuntan en el historial del Editor).
- **Mensajes automáticos**: bienvenida con tu tipo de reto, venta de una figura, oferta por tu estrella (una por ventana), contrato a punto de acabar, canterano que pide paso (uno por ventana), reto en peligro (máx. 2 por ventana), reunión de la junta en el cierre de invierno y balance de final de temporada, y avisos por medidor en zona roja (ultimátum de la junta, vestuario roto, pañolada) o muy alto (premio de la junta). Como mucho 12 pendientes a la vez: el resto espera hueco.
- **Seguimiento en cada cierre** (abrir el invierno o pasar de temporada en el Editor): el motor revisa las promesas que vencen (¿jugó?, ¿renovó?, ¿lo vendiste?, ¿lo cediste?, ¿reinvertiste?, ¿acabaste entre los N primeros?, ¿cumples el reto?) y los objetivos extra, aplica el premio o el castigo y manda el siguiente mensaje: promesa cumplida, enfado, petición de salida o ultimátum. Vender a un jugador protegido por una regla temporal la rompe al momento (Afición −10, Vestuario −6, Junta −3).
- **Sucesos manuales**: botón «Añadir suceso» en la bandeja y en el Editor para apuntar lo que la app no ve del FIFA, con formulario corto: eliminación en copa (ronda y rival), posición a X jornadas del final (abre la promesa «acabar entre los N primeros»), derbi o partido clave, lesión larga, racha, título o plaza europea, y «Otro» con texto libre (efecto opcional de una lista). Mueven los medidores, lanzan 1-2 mensajes y, si tocan un objetivo de la junta (copa, liga), lo marcan cumplido o fallado. Se pueden borrar (deshace sus medidores y quita sus mensajes sin responder).
- **Memoria**: cada cierre deja un capítulo con la posición, los sucesos, tus decisiones, las promesas resueltas y los medidores. La IA de la bandeja recibe los últimos capítulos, y el contexto de la partida (Despacho IA, Informe fichaje y chat) incluye `historiaDeLaPartida` (medidores, promesas, reglas temporales, objetivos extra, sucesos y capítulos).
- Se guarda por partida en `data/career_saves/<edición>/<club>/<perfil>/story_state.json`, aparte de la plantilla editada (no se borra con «Restaurar plantilla original»).
- API: `GET /api/inbox?edition=&team=&profileId=` (revisa la partida y devuelve la bandeja; `sync=false` solo lee) y `POST /api/inbox` con `action` = `answer`, `event`, `event_delete`, `rewrite` o `template`. Tras abrir el invierno, pasar de temporada, guardar un cierre o quitar un jugador en el Editor, la bandeja se revisa sola en segundo plano.
- Inicio: la tarjeta «Esta temporada» pasa a ser la Bandeja del despacho (medidores y mensajes pendientes).

### Bandeja del despacho: cuánto duran las decisiones

- **Presupuesto solo para el mercado en que se pide**: el dinero extra (o el recorte) de la junta vale para el mercado abierto. Al cerrarlo (abrir el invierno o pasar de temporada) se retira lo que no hayas gastado en fichajes desde que lo pediste, y un recorte se devuelve. El tope de ±25 % se cuenta por temporada y se reinicia en cada una. Se apunta en el historial del Editor.
- **Regla «No puedes vender a X»**: dura hasta que cierra el mercado actual. El Editor y el Mercado muestran un aviso con las reglas activas y el dinero extra del mercado. Si quitas en el Editor a un jugador protegido, se pide confirmación antes.
- **Objetivos extra de la junta**: se siguen revisando a final de temporada. Ahora se ven en «Junta y rivales» (tarjeta de la junta, con el historial de temporadas anteriores) y entran en el balance de la junta al pasar de temporada.
- **Copas y ligas marcadas por sucesos** (cumplido o fallado): al pasar de temporada cuentan en el balance de esa temporada (Junta ±4 cada una) y luego quedan solo como historial.
- **Promesas**: sin cambios.
- **Medidores**: al pasar de temporada cada medidor vuelve un **40 %** del camino hacia 50 (p. ej., 80 → 68 y 20 → 32). Por eso los efectos de los sucesos manuales también se suavizan de una temporada a otra.
- Los `story_state.json` que ya existen siguen valiendo: las claves nuevas (`grants`, `budgetSeason`) empiezan vacías. El dinero extra que se pidió antes de este cambio no se retira.

### Bandeja: contador en el menú y sucesos cuyo impacto se descubre al responder

- **Numerito junto a «Bandeja del despacho» en el menú**: mensajes sin responder de la partida activa. Si hay alguno sale en rojo, y si no hay ninguno sale un 0 apagado. Se actualiza al responder, al añadir o borrar un suceso, al cambiar de pantalla o de partida, al revisarse la bandeja (Inicio o Bandeja) y unos segundos después de los cambios del Editor. Usa una lectura ligera nueva, `GET /api/inbox/count`, que no revisa la partida ni crea mensajes (`frontend/src/ui/inbox-badge.js`).
- **Al apuntar un suceso ya no se ve su impacto**: el formulario y el aviso de «Guardado» no muestran números, y la lista de sucesos tampoco. El suceso no mueve los medidores al guardarlo. Su impacto (p. ej. caer en octavos: Junta −8, Afición −5) se suma a cada respuesta del primer mensaje que genera, así que solo se conoce y se aplica al elegir respuesta. Lo que no son medidores sigue igual: marcar el objetivo de copa o liga y la promesa de posición.
- «Otro» ya no tiene la lista «Junta +5…». En su lugar pregunta «¿A quién afecta?» (bueno o malo para la junta, el vestuario o la afición), sin números.
- **Regla para todos los mensajes**: siempre hay al menos una respuesta que mueve la Junta, el Vestuario o la Afición. El motor lo comprueba al crear cada mensaje y al leer la bandeja. Si una carta no lo cumple, añade un efecto pequeño según quién escribe. Comprobación: `python -m backend.tests.test_inbox_rules`.
- Borrar un suceso sigue deshaciendo lo que aplicó: si ya respondiste su mensaje, se quita la parte del suceso y se queda la de tu respuesta. Los sucesos guardados antes de este cambio, que movían los medidores directamente, se dejan como estaban y al borrarlos se deshacen como antes.

### Sucesos: «Recibiendo mensaje…» y respuestas que contestan a la pregunta

- **Al guardar un suceso**, la bandeja muestra enseguida una tarjeta «Recibiendo mensaje…» animada (también en Inicio). Cuenta como pendiente en el numerito del menú y no se puede responder hasta que llega. La bandeja se refresca cada 3 s mientras tanto.
- **La IA local redacta la pregunta y las respuestas** a partir de los datos del suceso (rival, ronda, resultado, jugador, meses, puesto, jornadas…). El motor fija cuántas respuestas hay, la **postura** de cada una (p. ej. «autocrítica», «defender a los jugadores», «señalar a los culpables») y su impacto. La IA solo escribe una frase por postura y nunca decide efectos.
- Se valida lo que devuelve la IA: el texto acaba en pregunta, hay el mismo número de respuestas, cada una tiene entre 3 y 22 palabras, no hay repetidas y ninguna habla de efectos ni de «+5». Si no cumple, si Ollama no está o si tarda más de **40 s**, el mensaje llega con la plantilla. «Ver texto de plantilla» recupera también las respuestas de plantilla.
- **Plantillas de respaldo revisadas** en los 7 tipos de suceso: cada mensaje acaba en una pregunta concreta, y las respuestas la contestan con los datos del suceso. Por ejemplo, «¿Quién es el responsable de caer ante Spartak Moscow?» → «La eliminación ante Spartak Moscow es culpa mía» / «Hemos caído en octavos; ahora toca la liga» / «El arbitraje nos ha condenado ante Spartak Moscow».
- **Comprobación de que cada frase va con su postura**: se comparan las palabras propias de cada postura y de su plantilla. Si la IA las desordena se recolocan, y si alguna no encaja o hay empate se usa la plantilla. Con qwen2.5:3b pasaba a menudo que una frase de «humildad» acababa en «dedicar la victoria»; ahora eso se descarta. Si la IA copia la respuesta del entrenador dentro del mensaje, también se descarta. En los sucesos se conserva el asunto de plantilla (con los datos), y si la IA olvida la pregunta se añade la de la plantilla.
- El límite de 40 s cuenta desde que se guarda el suceso: si genera dos mensajes, el segundo suele llegar con la plantilla.
- Se mantiene lo anterior: el impacto no se ve al guardar, solo en las respuestas, y siempre hay al menos una que mueve Junta, Vestuario o Afición.
- Arreglo: un mensaje que entraba en cola justo cuando terminaba el hilo de la IA podía quedarse sin redactar. Ahora el hilo vuelve a mirar la cola antes de salir.

### Sucesos con 3 respuestas, algunas con promesa, y «Cancelar promesa»

- **Todos los mensajes de sucesos tienen 3 respuestas**, también el segundo mensaje de un suceso (junta tras la copa, capitán tras un título) y «Otro».
- **Algunas respuestas añaden una promesa**, decidida por el motor y nunca por la IA. Se ve en la respuesta junto a los medidores y se revisa en el cierre que le toca, con premio o castigo:
  - Eliminación en copa: «acabar entre los N primeros» y, en el mensaje de la junta, «fichar un refuerzo en el próximo mercado».
  - Posición a X jornadas: la promesa de posición ya no se abre al guardar; está en la respuesta «lo diré en público».
  - Derbi (ganado, empatado o perdido): «ganar el próximo partido ante {rival}». Es un tipo nuevo: se comprueba con el siguiente derbi que apuntes ante ese rival y, si no apuntas ninguno, queda «sin comprobar».
  - Lesión larga: «dar minutos a {sustituto}», un jugador de la misma posición, a ser posible joven.
  - Racha de victorias: «acabar entre los N primeros», más arriba de lo previsto. La racha de derrotas mantiene la suya.
  - Título: «retener a {figura}», que se revisa al cerrar el siguiente mercado de verano.
- Borrar un suceso cancela también las promesas abiertas que salieron de responder sus mensajes.
- **Botón «Cancelar promesa»** (×) en la lista de promesas abiertas de la bandeja: la quita sin premio ni castigo y queda en el historial como «Cancelada» (`POST /api/inbox` con `action: "promise_cancel"`).
- Arreglo: en Windows, leer la bandeja justo mientras se guardaba podía fallar un instante. Ahora la lectura y la escritura se reintentan.

### Bandeja: promesas de palabra y seis consecuencias nuevas

El motor decide siempre los efectos; la IA solo redacta. Cada mensaje sigue teniendo 3 respuestas y al menos una mueve los medidores. Las partidas antiguas siguen funcionando: los campos nuevos (`moods`, `profile`, `scheduled`) se añaden vacíos.

- **Promesas de palabra.** Son promesas que los datos no pueden comprobar. En la respuesta pone «Promesa de palabra» y en la lista aparece la etiqueta «De palabra». Su premio es algo menor que el de una promesa comprobable.
  - Al vencer llega «¿Cumpliste tu palabra?» con tres respuestas: Sí, A medias (la mitad del castigo) o No. Después llega la reacción de quien te lo preguntó: presidente, capitán, afición o prensa.
  - Algunas se cierran solas, sin preguntar, si apuntas un suceso que lo resuelve:
    - un derbi ante el mismo rival;
    - una eliminación en copa o una copa ganada;
    - una racha de 3 o más victorias, o una mala racha.
  - Hay siete tipos:
    - ganar el próximo partido ante un rival (derbi);
    - pasar la siguiente ronda de copa (reunión de mitad de temporada, «Seguir igual»);
    - ganar los próximos 3 de liga (rueda de prensa tras la copa, o mensaje de perfil polémico);
    - no perder en casa hasta el cierre (derbi perdido, «perdón»);
    - dar la titularidad a canteranos (tramo final, «Rotaremos», o mensaje de perfil calmado);
    - cambiar el estilo de juego (racha mala);
    - sentar a un jugador 3 partidos (ultimátum de un jugador que pide salir).
  - Se cancelan con la × como las demás.
- **Ánimo de jugadores: Descontento, Pide salir o Comprometido.**
  - Cambia por varias causas:
    - responder «Que espere su turno» a un canterano;
    - multar a un jugador;
    - una promesa de minutos o de renovación incumplida (Descontento) o cumplida (Comprometido);
    - una promesa de palabra sobre la cantera.
  - Una segunda decepción convierte Descontento en Pide salir.
  - En cada cierre, quien sigue descontento hace que su agente vuelva a escribir: minutos, buscarle salida o multarle. Quien pide salir lanza un ultimátum: venderle, renovarle o sentarle.
  - Desaparece si el jugador se va.
  - Se ve como etiqueta junto al nombre en Plantilla y en el Editor, y en la bandeja.
- **Restricciones de la junta para un mercado:** no fichar, tope de sueldo para los fichajes o solo fichajes sub-23.
  - Salen de algunas respuestas: racha mala «Pedir confianza… sin fichajes», título «Más presupuesto» (con tope de sueldo) y junta «Pedir paciencia» (sub-23).
  - Se avisan en Mercado y en el Editor.
  - Al apuntar un fichaje que las incumple, se rompen al momento: Junta −6 y un mensaje del presidente (uno solo aunque rompa varias).
  - Terminan al cerrar el mercado.
- **La junta te obliga a escuchar ofertas.** Pasa una vez por temporada, con la confianza de la junta en 55 o menos, por el segundo jugador más caro de 26 años o más. La oferta es de 0,95 a 1,2 veces su valor y viene de un club de su liga.
  - Aceptar: promesa de venta comprobable.
  - Negociar: promesa de venta con menos castigo.
  - Rechazar: Junta −6.
- **Perfil de entrenador: Calmado, Ambicioso o Polémico.**
  - Cada respuesta suma según su postura.
  - El perfil dominante (desde 3 respuestas) cambia el tono que se pide a la IA.
  - También trae un mensaje extra por mercado:
    - Polémico: más prensa;
    - Ambicioso: la junta sube el listón;
    - Calmado: el capitán pide algo.
  - Se ve en la bandeja y en Junta y rivales.
- **Mensajes encadenados.** Algunas respuestas programan un seguimiento para el siguiente cierre, que recuerda lo que decidiste:
  - culpar al árbitro: la prensa vuelve a preguntar;
  - dejar que un jugador se vaya libre: su agente vuelve;
  - «Que espere su turno»: el agente del canterano vuelve.
  - La bandeja muestra quién volverá a escribirte y cuándo.
- **Primas y castigos internos.**
  - Prima al vestuario: sale del presupuesto de fichajes, dentro del tope de la temporada, y sube el Vestuario. Está en «El vestuario lo celebra» y en «Dejaos todo… habrá prima».
  - Multar a un jugador baja el Vestuario y cambia su ánimo.
  - Sentarle 3 partidos es una promesa de palabra.

### Copas y nombres oficiales de competiciones

- **Nuevo catálogo** (`backend/app/competitions.py`).
  - Para cada país guarda la liga, las copas nacionales y las competiciones continentales de su confederación.
  - Los nombres son los oficiales de cada temporada (FIFA 15–22), con los cambios de nombre de la época, por ejemplo:
    - Liga BBVA → LaLiga Santander;
    - Football League Cup → EFL Cup;
    - Tippeligaen → Eliteserien;
    - Ligue 1 Conforama / Uber Eats.
  - La UEFA Europa Conference League solo aparece desde 2021/22 y la Coupe de la Ligue solo hasta 2019/20.
  - Cubre todas las ligas de los datos del proyecto. Para un país sin entrada hay una «Copa nacional» genérica a la que se le puede poner nombre.
- **Cierre de temporada del Editor:** bloque «Copas {temporada}».
  - Para cada copa de su país (Rusia: Copa de Rusia y Supercopa de Rusia; Inglaterra: FA Cup, EFL Cup y Community Shield; España: Copa del Rey y Supercopa de España…) y para su competición continental, eliges hasta dónde llegaste: no participó, fase previa, fase de grupos, rondas, final o campeón.
  - Es opcional. Solo se rellena con lo apuntado si ese cierre es de la temporada abierta.
  - Se guarda en `season_log.json`, en campos nuevos (`cups`, `league`) que no afectan a las partidas que ya existían.
- **Dónde se ve:**
  - en «Cierres apuntados» del Editor;
  - en Contexto de la partida → Clasificación, en la tabla «Copas por temporada»;
  - en la línea de la Bandeja (nombre oficial de la liga);
  - en los hechos del balance de la junta;
  - en el capítulo de cada cierre, que es lo que lee la IA;
  - en el chat de la IA (liga oficial y lista de competiciones).
  - Los objetivos de liga de la junta también usan el nombre oficial (p. ej. «Terminar en la mitad alta de Liga Premier de Rusia»).
- **El motor usa estos resultados en cada cierre:**
  - Marca solos los objetivos de copa de la junta: cuartos o más cuenta como buena ronda; en una supercopa, ganarla.
  - Marca también el objetivo continental y, a final de temporada, el de liga según la posición.
  - Un suceso ya apuntado para ese objetivo manda sobre lo apuntado en el cierre.
  - Resuelve sin preguntar la promesa de palabra «pasar la siguiente ronda de copa»: semifinal o más la cumple; caer en las primeras rondas la incumple.
- **Sucesos «Eliminación en copa» y «Título o plaza europea»:** tienen un selector «Competición» con los nombres oficiales.
  - El texto del suceso y de los mensajes usa ese nombre (p. ej. «Eliminados de la UEFA Europa League en octavos ante Ajax»).
  - Una eliminación continental marca el objetivo continental, no el de copa.

## Bandeja: preguntas de stakeholders con voz propia y respuestas realistas

- **Cada suceso es una pregunta de alguien concreto.** Quién pregunta se ve en la cabecera del mensaje: un periodista de un diario deportivo local, una redactora de la televisión regional, el capitán, el segundo capitán, el portavoz de una peña, el presidente… No se usan nombres reales de periodistas ni de medios.
  - La pregunta cita los datos del suceso: rival, resultado, ronda, nombre oficial de la competición, posición y jornadas que quedan, jugador lesionado y meses de baja, racha, objetivo de la junta.
- **Las respuestas suenan a entrenador.** Cada respuesta tiene al menos 3 redacciones (1–2 frases, primera persona, con el rival o el jugador concretos). El registro cambia según quién escucha: rueda de prensa, vestuario, peña o junta.
  - Dentro de una partida se rotan: no se repite una redacción hasta haber usado las otras.
  - El efecto de cada respuesta lo sigue decidiendo el motor, igual que antes.
- **Secuencias de 2–3 stakeholders.** Al responder, llega la pregunta del siguiente, que reacciona a lo que dijiste («Míster, ayer dijo a la afición: «…». ¿Qué les digo?»). Ejemplos:
  - derrota en el derbi: afición → capitán;
  - eliminación en copa: prensa → junta, o prensa → segundo capitán;
  - título: junta → capitán → grada;
  - lesión: presidente → segundo capitán.
  - Cada mensaje de la secuencia tiene 3 respuestas y al menos una mueve un medidor.
- **Coherencia de efectos.** Señalar a los jugadores en público hace que el capitán lo diga claro y que todo el mensaje siguiente pese más en el vestuario (Vestuario −2 extra). Una respuesta tranquila al capitán suma Vestuario; una ambiciosa al presidente suma Junta.
- **IA.** Reescribe la pregunta con la voz de quien pregunta y las respuestas en primera persona (4–18 palabras), con 3 ejemplos de tono en el prompt. Si lo que devuelve no mantiene la postura de cada respuesta, se usa el texto del banco.
- Archivos: `backend/app/event_voices.py` (nuevo; banco de voces y secuencias) y `backend/app/inbox.py`. En la Bandeja la cabecera muestra quién pregunta.

## Ojeador, Director deportivo e Informe de fichaje, ahora en Mercado

- Las tres partes del Despacho IA son secciones de Mercado, después de «Buscar jugador», con una pequeña etiqueta «IA» junto al nombre.
- Funcionan igual que antes: «Ejecutar IA», «Ejecutar todas», la última generación guardada y el aviso de generaciones desactualizadas.
- El botón «Informe fichaje» de Preselección abre ahora la sección de Mercado.
- «Despacho IA» ya no sale en el menú. Los enlaces antiguos (Resumen, mapa del club) llevan a Mercado, a la sección equivalente.

## Rivales de la partida: los eliges en la Bandeja

- **Mensaje «Elige a vuestros rivales»** del portavoz de la federación de peñas, con 5 propuestas y selección múltiple (uno o varios) y el botón «Confirmar rivales» (Afición +1).
  - Opciones 1–3: los 3 clubes del mismo país más cercanos por distancia entre ciudades. Usa las ciudades y coordenadas que ya tenía el proyecto (`data/teams_15_20.csv` y `data/city_coords.csv`).
  - Opciones 4–5: los 2 de media del once más alta entre los 8 más cercanos, sin repetir los 3 primeros.
  - Cada opción explica por qué se propone (ciudad y km, o «el más potente entre los 8 más cercanos» con su media).
  - Si un club no tiene datos de ciudad, se usan los clubes de su liga de nivel más parecido y los 2 más fuertes.
  - Ejemplo, FC Ural: Amkar Perm (291 km), FC Ufa (372 km), FC Orenburg (667 km), PFC CSKA Moscow (media 79) y Lokomotiv Moscow (media 78).
- **Cuándo llega:** una vez, al abrir la Bandeja si la partida no tiene rivales. También con el botón «Elegir rivales» o «Cambiar rivales» de Junta y rivales → Rivales. Se pueden cambiar cuando quieras; solo hay una propuesta pendiente a la vez.
- **Dónde se usan:**
  - se guardan en la partida (`story_state.json`, campo nuevo `rivals`) y se ven en Junta y rivales;
  - en «Añadir suceso → Derbi o partido clave» el rival sale preseleccionado y los elegidos van primero en la lista, así que las promesas de derbi también los usan;
  - en la regla «No se ficha al rival» van primero, y después los detectados automáticamente.
- El mensaje es de configuración: no lo reescribe la IA.

## Bandeja: mensajes por fichajes, ventas, cesiones y canteranos

- Cada movimiento apuntado en el Editor o en el Mercado (fichaje, fichaje libre, cesión que llega, venta, salida, rescisión, cesión que sale, subida de la cantera) genera un mensaje en la Bandeja con el formato de los sucesos:
  - pregunta alguien concreto;
  - cita datos reales: jugador, posición, edad, media, potencial, club de origen, precio, sueldo y nombre oficial de la liga;
  - hay 3 respuestas del banco, con variantes que rotan. Al menos una mueve un medidor y, cuando encaja, hay promesa: «Dar minutos a…», «Reinvertir al menos… en un fichaje» o «Ceder a…».
- **Movimientos importantes → mensaje propio:** fichajes con media ≥ media del once − 1 o de 1,5 M€ o más; ventas de titulares, figuras o de 1,5 M€ o más; canteranos con potencial 75 o más.
  - Fichaje: la prensa en la presentación y, después, el capitán (reacciona a lo que dijiste).
  - Venta de una figura: la afición y, después, el capitán.
  - Canterano: el capitán.
  - Cesión de salida: la prensa.
- **Movimientos menores** de la misma ventana → un único mensaje «Cierre de operaciones menores», que se va ampliando mientras no lo respondas.
- Estos mensajes no esperan al tope de 4 por revisión. Si ya hay 12 pendientes, los importantes pasan al resumen.
- **Sin duplicados:** un movimiento = un mensaje, aunque reabras la Bandeja o deshagas y vuelvas a apuntar el movimiento.
  - Si borras el movimiento antes de responder, su mensaje se retira o el movimiento sale del resumen.
- Llegan «Recibiendo mensaje…» mientras la IA redacta, con el impacto oculto hasta elegir respuesta. La IA pasa los mismos controles que en los sucesos.
- La foto de la plantilla que guarda la Bandeja añade edad, posición, potencial y sueldo (campos nuevos), para poder citar a los jugadores que ya se fueron.

## Historia de la carrera (antes «Historias»)

- **Dónde está:** vuelve al menú de la izquierda, justo debajo de la Bandeja del despacho. También aparece en el Mapa del club (quiosco de prensa) y en Resumen.
  - Antes estaba oculta en el menú y solo se llegaba desde el Mapa y el Resumen.
- **Qué se quita:**
  - las cartas de «Eventos de temporada» sin botón, ya cubiertas por la Bandeja;
  - los arcos de frases de plantilla sin continuidad;
  - el botón «Nuevas historias».
  - No se borra ningún módulo: `narrative.py` lo siguen usando Inicio, Club y Resumen.
- **Arcos vivos:** los crea el motor a partir de la Bandeja (`story_state.json`) y de tu partida. Si algo no ha pasado, su arco no sale.
  - **Rivalidad** con cada rival elegido: derbis apuntados con su balance y promesas de derbi.
  - **Fichaje, venta y canterano** de cada movimiento con mensaje propio: preguntas, respuestas, promesas y ánimo del jugador.
  - **Jugador descontento** o que pide salir.
  - **Liga y copas:** clasificación en cada cierre con el nombre oficial, objetivos de la junta y promesas de puestos, rachas y copas.
  - **Relación con la junta:** confianza en cada cierre, ultimátums y restricciones.
  - **Perfil de entrenador**, según el tono de tus respuestas.
- **Qué muestra cada arco:**
  - estado: en curso, en riesgo, resuelto bien o resuelto mal;
  - barra de progreso;
  - hitos con temporada y ventana, cada uno con «Ver en la Bandeja», que abre y resalta ese mensaje;
  - el siguiente paso, p. ej. «Te queda por cumplir: dar minutos a Q. Promes antes del cierre de invierno 2017/18».
- **Desde cada arco** puedes:
  - responder el mensaje pendiente;
  - apuntar el suceso relacionado: «Apuntar derbi vs FC Ufa» abre el formulario con el rival ya elegido;
  - cancelar una promesa abierta;
  - seguir el arco (★): los que sigues salen destacados en Inicio.
  - Hay filtros por temporada y por tipo.
- **Capítulos:** uno por cada cierre, más el capítulo en curso. Cada uno muestra:
  - posición y copas;
  - medidores con la diferencia respecto al cierre anterior, y un mini gráfico de su evolución;
  - decisiones que tomaste, con sus efectos;
  - sucesos y promesas cumplidas o incumplidas.
- **«Narrar capítulo»:** la IA local redacta una crónica solo con esos hechos.
  - Si la IA cambia la posición, convierte una promesa incumplida en cumplida o no responde, se usa una crónica de plantilla con los mismos hechos.
  - La crónica se guarda en el capítulo para no regenerarla; también se puede volver a narrar.
- **Datos guardados**, de forma aditiva, en `story_state.json`: `followedArcs` y `chapters[i].chronicle`.
- **Archivos:**
  - nuevos: `backend/app/career_story.py`, `backend/tests/test_career_story.py`;
  - endpoints `GET/POST /api/story` en `main.py`;
  - `frontend/src/views/journal.js` (rehecho), `api.js`, `home.js`, `summary.js`, `inbox.js` (abre un mensaje concreto), `ui/event-dialog.js` (campos ya rellenos), `styles.css` y `public/config/app.json`.

## Edad desde la fecha de nacimiento

- La edad ya no se guarda fija: se calcula con la fecha de nacimiento de la base (`dob`) y la fecha del periodo. Mercado de verano de la temporada AAAA/AA+1: 1 de agosto de AAAA. Mercado de invierno: 1 de enero de AAAA+1. Al abrir el invierno cumplen años los nacidos de agosto a diciembre; al pasar de temporada, los de enero a julio.
- Aplica a tu plantilla (`overlay`), a los cedidos fuera y al mercado que evoluciona (`market_evolution`). La base a ~1 de julio se recalcula al 1 de agosto (solo cambian los nacidos en julio).
- Sin fecha de nacimiento (canteranos creados a mano) se mantiene la regla de +1 por temporada. Si corriges la edad a mano en el Editor, ese jugador queda con edad manual (`ageManual`); enviar `age: "auto"` la vuelve a calcular.
- Histórico: cada vez que se guarda la partida se apunta la edad de la plantilla del periodo actual en `data/career_saves/<edición>/<club>/<perfil>/edades_por_periodo.json` y `.csv` (separado por `;`, se abre en Excel). Un periodo se completa mientras dura: quien se va queda con la edad que tenía. Endpoint: `GET /api/ages-history?edition=&team=&profileId=` (incluye el periodo actual calculado al momento).
- Código: `backend/app/ages.py`.

## Ruta de la temporada (walkthrough por hitos)

- Barra fina fija arriba en todas las secciones: temporada, periodo actual (Verano → Invierno → Final) y los hitos del periodo, con el siguiente paso destacado. Cada hito lleva a su sección; el botón ▾ abre la ruta completa con «Hecho», «Saltar» y «Deshacer».
- Hitos: **verano** (Junta, Plantilla, Salidas, Fichajes, Abrir invierno), **invierno** (Cierre de mitad de temporada, Bandeja al día, Movimientos de invierno, Cerrar el invierno) y **final** (Clasificación y top 5, Bandeja al día, Historia, Contratos, Pasar de temporada).
- Se marcan solos con lo que ya guarda la partida (movimientos de cada ventana, cierres apuntados, bandeja sin pendientes, ventana abierta) o al visitar la sección. «Cerrar el invierno» se marca a mano y pasa al final de temporada; al pasar de temporada la ruta vuelve a empezar en verano.
- Mapa del club: número de cada hito sobre su edificio, bandera amarilla «Siguiente» en el del siguiente paso y resumen de la ruta en la cabecera.
- Archivos: `backend/app/season_path.py`, endpoint `/api/season-path` (GET y POST) en `main.py`, `frontend/src/ui/season-path.js`, `frontend/src/season-path.css`; cambios pequeños en `router.js`, `api.js` y `views/map-menu.js`. Se guarda en `data/career_saves/<edición>/<club>/<perfil>/season_path.json`.

## Historia de la carrera, dentro de Contexto de la partida

- «Historia de la carrera» pasa a ser una sección más de **Contexto de la partida**, en la última pestaña, junto a Clasificación, Cambios en la plantilla, Goleadores y progresión, Reglas y objetivos y Para la IA. Sale del menú de la izquierda.
- La vista es la misma, sin reescribir:
  - arcos y capítulos;
  - «Añadir suceso», «Ver en la Bandeja», «Apuntar derbi vs …», seguir ★, cancelar promesa y «Narrar capítulo».
  - Se carga al abrir su pestaña.
- Los enlaces antiguos (`#/section?id=journal`, Mapa del club, Resumen, arcos seguidos en Inicio) llevan a `#/section?id=game-context&pane=gctx-story` y conservan el arco resaltado (`arc`) y la pestaña de capítulos (`tab=chapters`).
- La barra de secciones se desplaza en horizontal cuando no cabe, como en Mercado. Ahora, además, la pestaña activa se desplaza hasta quedar a la vista (vale para todas las páginas con pestañas).
- Archivos: `views/game-context.js` (nueva pestaña), `views/journal.js` (`mountCareerStory` y `renderCareerStoryPane`), `views/section.js` (redirección), `views/home.js`, `ui/section-nav.js`, `styles.css` y `public/config/app.json` (journal oculto en el menú).
- Después: «Historia de la carrera» pasa a ser la **primera** pestaña de Contexto de la partida y la que se abre por defecto.

## Bandeja: mensajes de la temporada nueva que hablaban de la final de copa pasada

- **Fallo:** al pasar de temporada llegaban mensajes de contrato, ofertas, balance, retos y promesas que hablaban de «la final de copa ante el Zenit» o de «los próximos partidos de liga», como si la temporada anterior siguiera en juego.
  - El mensaje correcto (plantilla) sí se generaba en su momento.
  - Lo estropeaba la IA al redactarlo:
    - la «memoria de la partida» que recibe incluía los últimos sucesos apuntados sin mirar la temporada, por ejemplo «El próximo partido será la final de copa contra el Zenit»;
    - en los mensajes que no son de sucesos no se comprobaba que la IA conservara el asunto.
  - Así, la IA reescribía, por ejemplo, la oferta del Spartak por Kanunnikov como una arenga sobre la final.
- **Arreglo:**
  - la memoria solo incluye los sucesos desde el último cierre. Lo anterior va en los resúmenes de capítulo, marcados como «ya terminados».
  - Además, todo texto de la IA debe conservar el jugador y alguna cifra de la plantilla, y no puede meter nombres (clubes, jugadores, copas) que no estén en el mensaje. Si no, se queda el texto de plantilla.
- **Segunda causa:** las preguntas encadenadas a un suceso seguían pendientes tras el cierre y aparecían en la temporada nueva. Por ejemplo, la de la prensa sobre el «Tramo final» o la del capitán «El vestuario lo celebra» tras la copa.
  - Ahora, al llegar un cierre, las preguntas del momento (sucesos, sus secuencias y movimientos de la plantilla) del tramo que se cierra y sin responder pasan a **«Caducado»**, sin efectos.
  - Se ven en «Respondidos» y en la Historia de la carrera, y el cierre lo anota.
- Si se cierran varios tramos de golpe (pasar la temporada entera), solo llega el balance de la junta del último. Ya no llega la «Reunión de mitad de temporada» con la temporada acabada.
- Los mensajes ya afectados de una partida no se tocan solos: el botón «Ver texto de plantilla» de cada mensaje recupera el texto correcto.
- Archivos: `backend/app/inbox.py` (`memory_text` y `_keeps_core`) y el test `test_ia_no_arrastra_la_temporada_pasada`.

## Editor: el cierre final se guardaba como cierre de mitad de temporada

- **Fallo:** con el invierno ya cerrado en la ruta de la temporada (fase «Final de temporada»), «Guardar solo el cierre» en Editor › Temporada apuntaba la clasificación final como cierre de **mitad** de temporada y borraba el que ya había. Además, el paso «Clasificación final y top 5» de la ruta no se marcaba nunca solo.
- **Causa:** el momento del cierre se decidía solo por la ventana del mercado, que sigue en invierno hasta pasar de temporada. El único cierre de final se guardaba al pulsar «Pasar de temporada», que en el mismo paso cambia de temporada, y la ruta solo mira la temporada actual.
- **Arreglo:**
  - con el mercado de invierno abierto, el cierre es de mitad de temporada mientras el invierno no se haya cerrado en la ruta. Una vez cerrado, es el **cierre final**, se guarda aparte y no toca el de mitad de temporada;
  - el botón dice cuál guarda: «Guardar solo el cierre de mitad de temporada» o «…de final de temporada»;
  - el paso «Clasificación final y top 5» se marca solo en cuanto guardas el cierre final;
  - pasar de temporada no cambia: si mandas el cierre con el avance, sustituye al final que ya hubieras guardado;
  - las promesas y objetivos que miran la clasificación final (al pasar de temporada) ya la encuentran guardada.
- Partidas existentes: un cierre de mitad de temporada que ya se hubiera pisado no se recupera solo; vuelve a apuntarlo si lo necesitas. Si vuelves a abrir el invierno en la ruta, los cierres siguientes vuelven a ser de mitad de temporada.
- Ejemplo con el FC Ural: invierno de la temporada 2018/19 cerrado en la ruta → guardas la clasificación final (5.º) → en «Cierres guardados» aparecen «2018/19 · mitad de temporada» y «2018/19 · final de temporada», y la ruta marca «Cierre».
- Archivos: `backend/app/main.py` (`_checkpoint_moment`, acción `checkpoint` y `checkpointMoment` en la vista del Editor), `frontend/src/views/squad-editor.js` (texto del botón) y el test `backend/tests/test_checkpoint_moment.py`.

## Junta y rivales: los objetivos se renuevan al pasar de temporada
- Fallo: al pasar de año, «Mis objetivos» seguía con los de la junta de la temporada anterior y el botón «+» no dejaba volver a copiar un objetivo con el mismo texto (por ejemplo «Hacer una buena ronda en la copa nacional»), porque comparaba el texto sin mirar la temporada. Los rivales elegidos se quedaban marcados con la temporada en que se eligieron.
- Causa: nada regeneraba esos datos en el avance; los objetivos de la junta se calculaban en vivo, pero la copia en «Mis objetivos» y los rivales no.
- Arreglo:
  - Al pasar de temporada se copian a «Mis objetivos» los objetivos de la junta de la temporada nueva (calculados con la plantilla y el `seasonStart` ya reiniciados), con la etiqueta «Junta». Los de temporadas anteriores no se borran: quedan debajo como historial, agrupados por temporada. No se duplican si ya tienes uno igual en esa temporada.
  - El botón «+» solo marca ✓ si el objetivo ya está en la temporada actual.
  - Rivales: en la primera sincronización de la Bandeja de la temporada nueva, los mismos rivales pasan a la temporada nueva (siguen valiendo para derbis, promesas y la regla «No se ficha al rival») y llega el mensaje «Rivales para la nueva temporada» para confirmarlos o cambiarlos. Los anteriores se guardan en `rivals.history`.
- Ejemplo con el FC Ural (2018/19, temporada 3): se añadieron «Hacer una buena ronda en la copa nacional», «Mantener la masa salarial semanal por debajo de 366.960 €», «Dar minutos a 2 jugadores sub-21 de la plantilla» y «Firmar a un jugador del país de la liga…» (la de «mitad alta» ya estaba). CSKA de Moscú pasa de rival de 2017/18 a rival de 2018/19.
- Partidas antiguas: siguen valiendo; `objectives.csv` gana las columnas opcionales `source` y `category`. Para renovar a mano una partida a mitad de temporada, usa la API de abajo.
- Archivos: `backend/app/season_goals.py` (nuevo), `backend/app/main.py` (avance y endpoint), `backend/app/saves.py` (columnas opcionales), `backend/app/inbox.py` (`renew_rivals`, `_trigger_rivals`, `pick_rivals` conserva el historial), `frontend/src/views/objectives-matches.js` y el test `backend/tests/test_season_goals.py`.
- API: `POST /api/career-saves/renew-goals` {edition, team, profileId} → {season, seasonLabel, added}. El avance (`/api/squad-editor` con `advance`) devuelve además `boardGoals`.

## Canteranos: nacionalidad con buscador y posiciones con desplegable

- Al apuntar un juvenil (Cantera) o subir un canterano creado por el juego (Editor), la **nacionalidad** se elige en un buscador con los países de la edición (los de tu plantilla primero, sin importar tildes ni mayúsculas) y la **posición** con un desplegable: primero la principal y, si quieres, otras con «+ Otra posición…» (quedan como etiquetas). Ejemplo: escribes «rus» y eliges «Russia».
- Ya no se pueden guardar textos mal escritos: el front no deja enviar sin un país de la lista y el backend rechaza nacionalidades que no existan en la edición («Rusia») y posiciones desconocidas («DC»). Si llega «russia », se guarda como «Russia».
- Por defecto queda elegida la nacionalidad más repetida de tu plantilla.
- Partidas antiguas: siguen valiendo. Los juveniles ya apuntados se suben como estaban, sin validar.

Archivos: `frontend/src/ui/youth-pickers.js` (nuevo), `frontend/src/views/academy.js`, `frontend/src/views/squad-editor.js`, `frontend/src/styles.css`, `backend/app/overlay.py` (`check_youth_fields`, `YOUTH_POSITIONS`), `backend/app/main.py`.
API: sin endpoints nuevos; `POST /api/squad-editor` con `youth` y `academy_add` devuelve 400 si la nacionalidad o la posición no son válidas. La lista sale de `GET /api/editions/{e}/nationalities`.

## Bandeja: Junta, Vestuario y Afición cuestan más de mantener altos

Cada medidor va por su cuenta. Solo cambian los efectos directos de las respuestas de la Bandeja: promesas, objetivos de la junta, presupuesto, reglas y el impacto de un suceso no se tocan.

- **Rendimientos decrecientes:** el efecto se reduce cuando el medidor ya está alto.
  - Desde 71: los positivos de una respuesta sobre ese medidor quedan al **60 %**.
  - Desde 85: quedan al **35 %**, redondeando y como mínimo +1.
  - Los negativos nunca se reducen; desde 85 se multiplican por **×1,2**, con el tope de ±15.
  - Ejemplos con +10 nominal: a 90 queda en +4; a 75, en +6; a 40, +10.
  - En las respuestas pendientes se ve el efecto real y, tachado, el nominal. Al responder, el historial lo indica: «Afición +4 (ya estaba muy alto: cuesta más)».
- **Control de expectativas**, mensaje nuevo (`_trigger_expectations`):
  - Con un medidor en **75 o más**, esa parte empieza a esperar más:
    - el presidente: «La junta ya da por hecho lo bueno»;
    - el capitán: «El grupo se ve demasiado cómodo»;
    - la peña: «La grada ya no se conforma».
  - Probabilidad: **30 %** a 75, sube **3 puntos** por cada punto del medidor y llega al **90 %** (60 % a 85).
  - Se tira una vez por medidor, ventana y tramo (75, 85 y 95: si sigue subiendo, se vuelve a tirar). Llega como mucho un mensaje por medidor y ventana, sin esperar hueco.
  - Las tres respuestas son neutras o negativas para ese medidor. Mantenerlo arriba exige gestionarlo.
- **Ninguna carta sale gratis** (`_balance_options`, al entrar cada mensaje):
  - Se miran solo los efectos propios de cada respuesta, sin el impacto del suceso ni la reacción ya sumados.
  - Si ninguna tiene un coste real (**−2 o peor** en total), la menos premiada pasa a tenerlo, entre −2 y −6, en el medidor de quien escribe o en otro que no suba.
  - Si una respuesta da **+4 o más** y supera a todas las demás, pierde 1 punto en su medidor principal.
  - La postura de cada respuesta no cambia.
- Prueba en una copia del Ural, repitiendo respuestas «buenas para la afición» de +7 nominal:
  - de 58 a 71 subió +7 cada vez;
  - entre 71 y 84 subió +4;
  - desde 85 subió +2.
  - Al llegar a 88 apareció «La grada ya no se conforma», con «Pedir realismo» (Afición −5, Junta +2), «Alimentar la ilusión» (Afición +1, Junta −3, Vestuario −2) y «No entrar al trapo» (Afición −2).
  - Los 36 mensajes nuevos tenían al menos una respuesta con coste real.
- Partidas existentes: los mensajes ya pendientes no se reequilibran, pero los rendimientos decrecientes se aplican desde ya al responderlos.
- Archivos: `backend/app/inbox.py` (`scaled_meter`, `_balance_options`, `_trigger_expectations` y `_with_real_effects`), `frontend/src/views/inbox.js` (efecto nominal tachado) y los tests `test_medidores_altos_cuestan_mas` y `test_ninguna_carta_sale_gratis`.

## Guardar y cargar la partida

- Dos botones nuevos al pie de la barra lateral:
  - **«Guardar partida»** crea una copia completa (plantilla, reglas, Bandeja, diario, objetivos, IA…). Si no hay cambios desde la última, no la duplica.
  - **«Cargar partida»** enseña las 3 copias más nuevas con su fecha y cómo estaba la partida: temporada y mercado, jugadores y media, dinero para fichar, Junta, Vestuario y Afición, y el último movimiento. Ejemplo: «Hoy, 12:15 · Tras la revisión de octubre · 2018/19 · 28 jugadores (media 69,4)».
- La descripción tiene en cuenta la revisión entre ventanas: después de hacerla dice «Tras la revisión de octubre» (o «de marzo»), no «Mercado de verano». Lo mismo en la barra de la ruta (también la fecha), la etiqueta del Editor, el saldo por temporada, la regla de ventanas y el chat (`overlay.moment_label`). Los fichajes siguen contando en la ventana de verano o invierno, como antes.
- Cargar pide una segunda pulsación y antes guarda sola la partida actual. Esa copia sale aparte, como «Antes de la última carga», con el botón «Recuperar». Si la carga falla a medias, la partida se queda como estaba.
- Las copias van a `_backups/partidas/<edición>/<club>/<perfil>/`, fuera de git. Se conservan las 3 más nuevas de cada partida y la última «Antes de la última carga»; al guardar o cargar bien, las demás se borran.
- Partidas antiguas: siguen valiendo, no cambia su formato. Las copias hechas a mano antes de esto en `_backups/` no salen en la lista.
- Archivos: `backend/app/save_copies.py` (nuevo), `backend/app/main.py`, `frontend/src/ui/save-copies.js` (nuevo), `frontend/src/router.js`, `frontend/src/api.js`, `frontend/src/career-data.js` (`forgetLocalCareerData`), `frontend/src/ui.js` (iconos), `frontend/src/panels.css` y el test `backend/tests/test_save_copies.py`.
- API: `GET /api/save-copies` {edition, team, profileId} → {copies, undo}; `POST /api/save-copies` con `action` «save» o «load» (`copyId`).

## Límite salarial de la junta: una sola cifra

- Fallo: el mismo objetivo salía con dos límites: 376.915 € en «Objetivos de la junta» y 376.200 € en «Mis objetivos».
- Causa: el límite es la masa salarial de inicio de temporada +10 % y se recalcula si corriges sueldos en el Editor. «Mis objetivos» guardaba el texto con la cifra del día en que se añadió y no se actualizaba.
- Arreglo: los objetivos de la junta apuntados en la temporada actual muestran siempre el límite vigente, el mismo con el que se comprueba si se cumple. Vale para «Mis objetivos», las preguntas de cierre y el chat. Tampoco se duplica el objetivo por tener otra cifra.
- Al pasar de temporada se guarda la última cifra vigente y queda fija en el historial. Las temporadas ya cerradas no cambian.
- Partidas antiguas: siguen valiendo. Leer no escribe nada; el texto nuevo se guarda la próxima vez que cambies «Mis objetivos» o pases de temporada.
- Archivos: `backend/app/season_goals.py` (`align_board_goals`, `load_live_state`, `freeze_for_save`), `backend/app/main.py`, `backend/app/season_close.py`, `backend/app/career_chat.py` y el test `test_align_board_goals`.
- API: sin cambios de formato.

## Diseño más fácil de usar (22 de diciembre de 2026)

Mismos colores y mismo menú, con ayudas para encontrar y comparar antes. Las partidas antiguas siguen valiendo: no se guarda ningún dato nuevo en la partida.

- **Buscador**: «Buscar función o jugador» en el menú, o Ctrl + K. Lleva a cualquier función y la señala un momento, y busca jugadores en toda la base. Ejemplo: escribe «simular» y abre Mercado, Preselección, en el simulador.
- **Barra de cifras** bajo la ruta de la temporada: presupuesto total y usable, salario total y disponible, fichajes de la ventana actual, plantilla, límites rotos, formación y medias. Pulsa una cifra para ir a donde se cambia. Al simular un fichaje enseña también cómo quedaría («sim.»).
- **«Límites rotos»** usa el mismo recuento que la franja del Mercado (reglas y objetivo salarial de la junta). En la muestra aparecían dos números distintos.
- **Medias**: «Equipo» es la media de la plantilla y «Once» la de los titulares del campo de Plantilla completa. «Once» cambia al mover jugadores o elegir otra formación. No es el «Once ideal», que usa los 11 mejores sin mirar la posición.
- **Tablas largas**: filtro por nombre, puesto o país, cabecera y primera columna fijas. El formulario de «Quitar» o «Ya lo he fichado» se mantiene a la vista aunque haya un filtro.
- **Ficha del jugador**: en escritorio se abre a la derecha sin tapar la pantalla. Pulsa una fila para abrirla y usa ↑/↓ para pasar al siguiente. También se abre desde el Editor de plantilla.
- **Atributos base**: la ficha avisa de que los atributos son los de la edición de FIFA, sin progresión, y compara la media inicial con la de tu partida. Ejemplo: Jović, 71 y 77, «Ha subido 6 puntos». Canteranos y ficticios no tienen atributos base y la ficha lo dice.
- **«Plegar»** en la cabecera de los paneles, hasta que recargues la app.
- **Menú y móvil**: «Preguntar» va al pie del menú y ya no tapa botones. En pantallas estrechas salen «Guardar partida», «Cargar partida» y «Cambiar de club».

Si mueves o añades una función, actualiza su línea en `FEATURES` (`ui/feature-finder.js`).

Copia de lo anterior: `_backups/antes_diseno_facil/`.

Archivos: nuevos `everyday-tools.css`, `ui/feature-finder.js`, `ui/key-figures.js`, `ui/table-tools.js`; cambian `main.js`, `router.js`, `career-prefs.js`, `ui/player-detail.js`, `ui/story-notices.js`, `views/roster-tools.fixed.js`, `views/section-shell.js`, `views/squad-editor.js`, `views/squad-pitch.js`.

API: sin cambios.

### Ficha de los porteros

- Fallo: en la ficha acoplada de un portero había que desplazarse de lado para verla entera.
- Causa: sus seis atributos principales tienen nombres largos («Colocación», «Velocidad») y no cabían en una fila.
- Arreglo: salen en dos filas de tres. Además, el grupo «Portero» aparece el primero en «Atributos base», no el último.
- Archivos: `ui/player-detail.js`, `everyday-tools.css`.

## Textos de la IA al día (22 de diciembre de 2026)

- **Bandeja del despacho**: la descripción ya no dice que la IA redacta los mensajes, porque salen de los datos de la partida.
- **Reglas**, «Tu tipo de reto · IA»: pide pulsar «Generar ahora» o «Regenerar», no «Actualizar datos», que ya no aparece en el menú.
- Archivos: `views/inbox.js`, `views/realism.js`. API y partidas: sin cambios.

## Herramientas de IA en el menú (22 de diciembre de 2026)

Un solo sitio para todo lo que hace la IA. Las partidas antiguas siguen valiendo: no se guarda ningún dato nuevo en la partida.

- **Seis accesos**: Ojeador, Director deportivo, Informe de fichaje, Resumen de tu reto, Narrar capítulo y Preguntar. Cada uno abre su pantalla en el sitio exacto, sin lanzar la IA, y enseña su estado. Ejemplo: «Desactualizado · 17 dic».
- **Conexión con Ollama**: conectado, sin conexión o sin modelos, con el botón «Comprobar».
- **Modelo**: se elige entre los instalados en Ollama y vale para todas las funciones de IA. Los de «embeddings» no salen porque no escriben texto. La elección es de este ordenador, no de la partida, y manda sobre `OLLAMA_MODEL` y `app.json`.
- **Buscador (Ctrl + K)**: grupo «Herramientas de IA» con los seis accesos, el modelo y la conexión.
- **Mapa del club**: «Herramientas de IA» ocupa el lugar de «Despacho IA».
- `router.js` ya no pinta el indicador antiguo «IA al día» con «Actualizar datos», que estaba oculto y habría reaparecido con el apartado nuevo.

Copia de lo anterior: `_backups/antes_herramientas_ia/`.

Archivos: nuevo `views/ai-tools.js`; cambian `genai.py`, `main.py`, `api.js`, `router.js`, `views/section.js`, `views/map-menu.js`, `ui/feature-finder.js`, `everyday-tools.css`, `app.json`, `.gitignore`, `README.md`, `commands.txt`. El modelo elegido se guarda en `data/ai_settings.json`.

API: nuevo `POST /api/genai/model` {model}. `GET /api/genai/status` devuelve siempre `modelReady` y `models`.

## Barra de carga por sección (22 de diciembre de 2026)

Al abrir la partida, debajo de las cifras de presupuesto, sale una fila con una barra de carga para cada sección del menú. Cuando está todo cargado, desaparece. Las partidas antiguas siguen valiendo.

- **Progreso real**: cada barra avanza con los datos de esa sección que ya han llegado. Ejemplo: «Club 4/5». Al terminar sale «✓».
- **Carga por adelantado**: la app pide los datos de todas las secciones al abrir la partida, primero los de la sección abierta. Junta, Club y Mercado, las más lentas, ya no hacen sus cálculos pesados al abrirlas.
- **Si algo falla**: la barra se queda y esa sección muestra «Reintentar».
- No vuelve a salir al navegar ni después de fichar o editar: movería la pantalla mientras trabajas. Tras un cambio, cada sección carga lo suyo al abrirla, como antes.
- La carga solo lee: no crea mensajes en la Bandeja ni lanza la IA.

Si añades una sección o cambias lo que pide al abrirse, actualiza `SECTIONS` y `REQUESTS` (`ui/section-progress.js`).

Copia de lo anterior: `_backups/antes_barra_carga/`.

Archivos: nuevo `ui/section-progress.js`; cambian `router.js` y `everyday-tools.css`.

API: sin cambios.

## Guardar todo, copias automáticas y promesas que chocan (22 de diciembre de 2026)

Las partidas y copias antiguas siguen valiendo.

### «Guardar todo» en el Editor de plantilla

- Barra bajo la tabla con los jugadores que tienen cambios sin guardar y los botones «Guardar todo» y «Descartar». El botón «Guardar» de cada fila sigue igual.
- O se guardan todas las filas o ninguna. Ejemplo: si dejas vacío un sueldo, dice «Bruno Paulista: el sueldo tiene que ser un número. No se ha guardado nada».
- Fallo: si tocabas varias filas y guardabas una, se perdía lo que no habías guardado en las demás.
- Causa: al guardar se vuelve a pintar la tabla con los datos guardados.
- Arreglo: lo pendiente se conserva al repintar y también al ir a otra sección y volver. Se pierde si recargas o cierras la app.
- Con cambios sin guardar no se puede abrir el invierno ni pasar de temporada: avisa para que los guardes o los descartes.

### Copia automática antes de los pasos sin vuelta atrás

- Antes de abrir el invierno, pasar de temporada o restaurar la plantilla, la app guarda sola una copia. Está en «Cargar partida», en «Copias automáticas», con el botón «Recuperar».
- Se conserva la última de cada paso. No ocupan el sitio de tus 3 copias.
- Si la copia no se puede hacer, el paso no se da y la partida no cambia.
- Al pasar de temporada, la copia se hace después de las preguntas de cierre: incluye lo que ya hayas contestado.

### Aviso de promesas que chocan

- La Bandeja avisa cuando dos promesas abiertas sobre el mismo jugador no se pueden cumplir a la vez, con un botón para cancelar una sin castigo. Ejemplo: «Ceder a Artem Kravchuk» y «Dar continuidad a Artem Kravchuk», las dos hasta el cierre de invierno.
- También avisa antes de responder, si una respuesta promete algo que choca con lo que ya tienes. Solo avisa: puedes elegirla.
- Chocan vender o ceder con dar minutos o renovar, y vender con retener al jugador o con la regla «No puedes vender a X». No avisa si da tiempo a las dos, por ejemplo jugar hasta el invierno y salir a final de temporada.

Archivos: `overlay.py` (`update_players`), `save_copies.py` (`before_step`), `inbox.py` (`_clashes`), `main.py`, `views/squad-editor.js`, `views/inbox.js`, `ui/save-copies.js`, `ui/feature-finder.js`, `everyday-tools.css`, `panels.css`, `README.md` y los tests `test_save_all` (nuevo), `test_save_copies` y `test_inbox_rules`.

API: `POST /api/squad-editor` admite `action: "update_many"` con `updates` {id: cambios} y devuelve `stepCopy` tras `winter`, `advance` y `reset`. `GET /api/save-copies` añade `steps`. `GET /api/inbox` añade `clashes` en promesas y respuestas.

## Sueldos de la base corregidos (24 de diciembre de 2026)

Las partidas con plantilla guardada no cambian: cada jugador conserva su sueldo, incluidos los corregidos a mano. Los CSV de `data/` tampoco se tocan; la corrección se aplica al cargarlos.

- Fallo: en FIFA 17 casi todos los sueldos estaban mal. Ejemplo: Fontanello (Ural) cobraba 5.000 €/semana y Messi, 340.000 €.
- Causa: los de `data/players_17.csv` no siguen la fórmula del juego.
- Arreglo: en FIFA 17 mandan los sueldos de `other_dataset_15_22`: Fontanello, 40.000 €, y Messi, 575.000 €. FIFA 18, 19 y 20 siguen con la base principal.
- Fallo: clubes buenos con todos los sueldos entre 500 y 3.000 €: Shakhtar, Olympiacos, PAOK y Panathinaikos (FIFA 17 a 20), AEK y Sparta de Praga (18 a 20), y Dinamo de Kiev, Dinamo de Zagreb, Slavia, Viktoria Plzeň, CSKA, Spartak y Lokomotiv (19 y 20).
- Causa: las dos fuentes traen mal esos clubes.
- Arreglo: se calculan con la fórmula del modo carrera (media, edad, posición y un factor por club ajustado con FIFA Index).
- Sin plantilla guardada (`squad.json`), la plantilla se lee de la base, así que muestra los sueldos nuevos.
- Sin cambios en FIFA 15, 16, 21 y 22.

Archivos: `wage_fixes.py` (nuevo), `dataset_extra.py` (`enrich_base`), `data.py` (`load_players_frame`) y el test `test_wage_fixes` (nuevo).

## Retos del club (24 de diciembre de 2026)

Los tienen los 1.016 clubes de FIFA 15 a 22, de 46 países. Las partidas antiguas siguen igual: nada está activo hasta que lo enciendes.

- **Reglas** tiene la pestaña «Retos del club», con el deber del club y sus hazañas.
- **El deber** sale del estatus del club y de la división en la que juega. Ejemplo: el Zaragoza de FIFA 17 está en Segunda y es un «Histórico caído», así que su deber es «Ascender a Primera».
- Si activas el deber, sustituye al objetivo de liga de la junta: cumplirlo suma Junta +4 y fallarlo resta Junta −4. Nunca es más fácil que lo que ya pide la junta. Ejemplo: al Ural se le mantiene «Terminar en la mitad alta».
- El deber cambia con tu partida: tras ascender toca salvarse y, con buenos puestos, pide más.
- **Temporadas épicas** son hazañas reales anteriores a tu versión, por liga, copa, Europa, ascenso y dobletes. **Lo que pasó después** son las posteriores. **Hacer historia** es lo que el club nunca ha logrado; al conseguirlo puede aparecer el siguiente escalón.
- Las hazañas se comprueban con la clasificación y las copas que apuntas en el cierre. Cuentan desde que las activas y dan los puntos al pasar de temporada, una sola vez: Junta +3 y Afición +3, o +5 y +5 en «Hacer historia». No lograrlas no resta.
- Lo que ya habías logrado sale como hecho y sin puntos. Ejemplo: la Copa de Rusia de 2017/18 en el Ural.
- Al cerrar la temporada, la app pregunta en qué división jugarás. No lo pregunta si tu deber es ganar la liga o quedar entre los 4 primeros, ni si ya apuntaste un puesto lejos del descenso.
- Límite: tras un ascenso o un descenso cambian el deber y las hazañas, pero la liga, los rivales y el mercado siguen siendo los de tu versión.
- Los datos llegan hasta 2024/25 y cada club enlaza sus fuentes en «De dónde salen los datos». La IA no añade nada.

Archivos: `club_challenges.py`, `data/club_history.json`, `views/club-challenges.js`, `club-challenges.css` y el test `test_club_challenges` (nuevos); `data.py` (`club_realism`), `inbox.py` (`_cup_board_marks`), `season_close.py`, `main.py`, `api.js`, `ui/season-close.js`, `ui/feature-finder.js`, `views/realism.js`, `views/squad-editor.js` y `README.md`. La partida guarda sus retos en `club_challenges.json`.

API: `GET` y `POST /api/club-challenges` (`duty`, o `feat` y `active`). `GET /api/season-close` puede traer una pregunta `division` con `options`, y su respuesta admite `up`, `stay` y `down`. `POST /api/squad-editor` con `advance` devuelve `clubFeats`.

## Retos del club para todos los clubes (24 de diciembre de 2026)

«Retos del club» pasa de 64 clubes a los 1.016 de FIFA 15 a 22. Las partidas antiguas siguen igual y los retos de los 64 primeros no cambian, salvo dos detalles: un filial que baja ya no tiene como deber ascender, porque la app no le deja apuntar un ascenso, y su explicación es otra.

- **Cada país habla su idioma**: divisiones, copa y competición continental propias. Ejemplo: a Boca se le pide la Libertadores y al Al Hilal la Liga de Campeones de Asia. El Ural sigue con la Liga Premier y la Copa de Rusia.
- **Inglaterra y Alemania** llegan hasta la League Two y la 3. Liga. Un club que ya empieza en tercera o cuarta no tiene siempre como deber ascender: depende de dónde ha jugado antes. Ejemplo: el Sunderland de FIFA 19 debe «Ascender a la Championship» y el Fleetwood, «Evitar el descenso en la League One».
- **Ligas sin descenso** (Estados Unidos, México, Australia e India): no se pregunta la división en el cierre ni se pide la permanencia.
- **Ligas desaparecidas**: los títulos soviéticos y de Alemania Oriental cuentan para el estatus. Ejemplo: el Dynamo Dresden en 3. Liga es un «Histórico caído».
- **Para cualquier club**: grupo nuevo con retos generales (Junta +3 y Afición +3). Completa la lista de los clubes con poca historia o sin datos fiables, como los de la India. No se inventa ninguna hazaña.
- **Qué se da por seguro**: los puestos se calculan con los resultados de cada temporada. Cuando son aproximados (segunda fase, empates a puntos, sanciones, dos torneos al año) solo sirven para medir el nivel reciente y se dice «en torno al puesto». Si algo no sale en las fuentes, pone «no consta».
- **Nombres**: se reconocen todos los que usa la app en cada edición. Ejemplo: «Milan» y «AC Milan» son el mismo club.
- **Clubes sin liga en FIFA 20** («Rest of World», como el Spartak o el Olympiacos): el cierre ya ofrece la copa y las competiciones de su país en vez de una copa genérica.

Archivos: `data/club_history.json`, `club_challenges.py`, `competitions.py` (`catalog` y `for_club`), `views/club-challenges.js` y los tests `test_club_challenges` y `test_competitions`.

API: sin cambios. `GET /api/club-challenges` puede traer el grupo `general` y la categoría `Continental`.

## Ficha completa en el Archivo de clubes (25 de diciembre de 2026)

En el **Archivo de clubes**, al hacer clic en una versión del juego (o en su botón «Ver ficha completa») se abre un pop-up con todo lo de ese club en esa edición. Las partidas no cambian.

- Une los datos de la tarjeta (medias, jugadores, liga, jóvenes y mayores de 32) con los de **Selección aleatoria**: nacionalidades, jugadores clave, dos promesas con su potencial y dos veteranos. Ejemplo: en el Barcelona de FIFA 17 salen S. Umtiti y Paco Alcácer como promesas.
- Funciona igual en la pantalla de inicio y en la sección «Archivo de clubes» de la partida.
- Los títulos de esos bloques en **Selección aleatoria** pasan al español.
- **Fallo**: el club de la partida abierta salía con la plantilla de esa partida. Ejemplo: el Leganés de FIFA 17 aparecía con 16 jugadores en vez de 25.
- **Causa**: las dos vistas leían la plantilla editada. Además, los fichajes de la partida desaparecían de sus clubes de origen.
- **Arreglo**: las dos leen siempre la base original de cada juego. También la tarjeta del archivo en **Resumen**. La partida no se toca.

Archivos: `ui/club-sheet.js` (nuevo), `views/club-archive.js`, `views/setup.js`, `utils/csv.js`, `styles.css` y `data.py` (`squad_highlights`, `club_archive` y `random_club`).

API: `GET /api/clubs/archive` añade `prospects` y `seniors` en cada edición.
