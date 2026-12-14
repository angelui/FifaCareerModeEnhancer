"""Banco de textos de los sucesos de la Bandeja del despacho: quién pregunta, cómo lo pregunta y
cómo contesta un entrenador de verdad. Solo texto: los efectos de cada respuesta los decide el
motor (inbox.py) según la postura y el interlocutor.

Cada mensaje de suceso tiene una clave de voz («derby.Derrota.fans», «cup_out.press»…):
  - "speaker": quién habla, sin nombres de personas ni medios reales;
  - "q": variantes de la pregunta (citan rival, marcador, ronda, competición, jugadores, puesto…);
  - "a": por cada respuesta (id del motor), al menos 3 variantes de lo que diría el entrenador.
Las variantes rotan dentro de la partida para no repetir frases (state["voiceUse"]).

Además, FOLLOWUPS define el siguiente interlocutor de la secuencia: llega DESPUÉS de responder al
primero y reacciona a lo que dijiste ({said}). Sus efectos son medidores simples (m, d) que aplica
el motor; REACTION_BASE ajusta el impacto según el tono de tu respuesta anterior y quién la oye
(señalar a jugadores en público pesa más en el vestuario que hacerlo en privado).
"""

from __future__ import annotations

import random
from typing import Any

SPEAKERS = {
    "press": ["Un periodista de un diario deportivo local", "El corresponsal de la radio local",
              "Una redactora de la televisión regional", "El enviado de una web de información del club"],
    "fans": ["El portavoz de la peña más antigua del club", "El presidente de la federación de peñas",
             "Un representante de la grada de animación"],
    "captain": ["El capitán", "El capitán, en nombre de los pesos pesados del vestuario", "El segundo capitán"],
    "president": ["El presidente"],
    "agent": ["El agente del jugador"],
}

# ------------------------------------------------------------------------------------------
# Primer mensaje de cada suceso (y segundos mensajes que ya existían: junta tras la copa, capitán
# tras un título). Las claves "a" son los ids de respuesta que fija el motor.
# ------------------------------------------------------------------------------------------
VOICES: dict[str, dict[str, Any]] = {
    "cup_out.press": {
        "q": [
            "Míster, eliminados en {rnd} de {cup} ante {rival}. {early_line} ¿Quién es el responsable de esta eliminación?",
            "Buenas noches. Se acaba el camino en {cup}: {rnd} y fuera ante {rival}. {early_line} ¿Dónde se ha perdido la eliminatoria?",
            "Míster, la afición esperaba bastante más de {cup} y caen en {rnd} ante {rival}. {early_line} ¿Qué explicación le da a la gente?",
        ],
        "a": {
            "culpa": [
                "La responsabilidad es mía. Planteé mal la eliminatoria ante {rival} y lo asumo.",
                "Si hay que señalar a alguien, señálenme a mí: el plan ante {rival} no funcionó.",
                "Esto lo firmo yo. Mis jugadores hicieron lo que les pedí y no bastó ante {rival}.",
            ],
            "liga": [
                "Duele caer en {rnd}, pero ahora toca la liga: vamos a ganar los próximos tres partidos.",
                "Pasamos página de {cup}. Me comprometo a sacar los próximos tres partidos de liga.",
                "Lo de {cup} ya no tiene arreglo. La respuesta la daremos en liga, con tres victorias seguidas.",
            ],
            "liga_pos": [
                "Caer en {rnd} duele, pero nuestro objetivo real es la liga: acabaremos entre los {target} primeros.",
                "Pasamos página de {cup}. En liga vamos a estar entre los {target} primeros, se lo aseguro.",
                "La eliminatoria ante {rival} se nos escapó; en liga acabaremos entre los {target} primeros.",
            ],
            "arbitro": [
                "No voy a esconderlo: el arbitraje nos ha condenado ante {rival} y todos lo han visto.",
                "Hoy no se puede hablar de fútbol sin hablar del árbitro. Nos ha perjudicado ante {rival}.",
                "Con ese arbitraje era muy difícil pasar ante {rival}. Que cada uno saque sus conclusiones.",
            ],
        },
    },
    "cup_out.president": {
        "q": [
            "Le escribo tras la eliminación en {rnd} de {cup} ante {rival}. {goal_line}En la junta hay malestar. ¿Cómo piensa compensarlo?",
            "Míster, lo de {cup} no entraba en los planes: fuera en {rnd} ante {rival}. {goal_line}Necesito saber cómo va a reaccionar el equipo.",
            "La junta ha pedido explicaciones por la eliminación ante {rival} en {rnd}. {goal_line}¿Qué propone para que esto no se repita?",
        ],
        "a": {
            "liga": [
                "La compensación llegará en liga: acabaremos entre los {target} primeros, presidente.",
                "Le doy mi palabra: este equipo terminará entre los {target} primeros de la liga.",
                "Asumo el golpe. A cambio, me comprometo a acabar entre los {target} primeros.",
            ],
            "paciencia": [
                "Caer en {rnd} entra en lo posible. Le pido paciencia: el proyecto va en buena dirección.",
                "No voy a dramatizar una eliminatoria. Necesito tiempo y confianza, presidente.",
                "Fue un mal día ante {rival}. Le pido que no cambiemos el rumbo por un partido.",
            ],
            "refuerzo": [
                "Para competir en todo necesito un refuerzo más. Si me lo dan, lo ficharé en este mercado.",
                "Esta eliminación demuestra que nos falta fondo de armario. Quiero fichar a alguien ya.",
                "Con esta plantilla no llegamos a todo. Pido un refuerzo y me comprometo a traerlo.",
            ],
        },
    },
    "derby.Victoria.fans": {
        "q": [
            "Míster, la ciudad es nuestra: victoria ante {rival}{score_txt}. La grada no ha parado de cantar. ¿Qué le dice a la gente que llenó el estadio?",
            "Le escribo en nombre de las peñas: ganar a {rival}{score_txt} es lo que llevábamos meses pidiendo. ¿Para quién es esta victoria?",
            "Míster, en el bar de la peña aún se celebra el {score_or_win} ante {rival}. ¿Esto es el principio de algo grande?",
        ],
        "a": {
            "celebrar": [
                "Esta victoria ante {rival} es vuestra. Habéis empujado los noventa minutos.",
                "Se la dedico a la grada: ante {rival} se notó que jugábamos en casa.",
                "Ganar a {rival} es para vosotros, que nunca dejáis solo al equipo.",
            ],
            "humildad": [
                "Ganar a {rival} da tres puntos, nada más. Mañana volvemos al trabajo.",
                "Disfrutadlo hoy, pero el derbi no nos da ningún título. Pies en el suelo.",
                "Contento, claro, pero ganar a {rival} no cambia nuestros objetivos.",
            ],
            "vuelta": [
                "Y la próxima vez ante {rival} también ganaremos, os lo prometo.",
                "Esto no se queda aquí: el próximo partido ante {rival} también será nuestro.",
                "Os doy mi palabra: volveremos a ganar a {rival} en el próximo cruce.",
            ],
        },
    },
    "derby.Derrota.fans": {
        "q": [
            "Míster, perder ante {rival}{score_txt} duele el doble. Hay gente muy enfadada en la grada. ¿Qué tiene que decirnos?",
            "Le escribo en nombre de las peñas: el {score_or_loss} ante {rival} es un golpe muy duro. ¿Cree que el equipo estuvo a la altura?",
            "Míster, ayer muchos se fueron antes del final tras caer ante {rival}{score_txt}. ¿Qué les dice a los que pagan su abono?",
        ],
        "a": {
            "perdon": [
                "Os pido perdón por lo de {rival}. No volveremos a perder en casa hasta el cierre.",
                "Lo siento de verdad. Os prometo que en casa no se nos escapa nada más este tramo.",
                "Perdón a la afición. A partir de ahora, nuestro estadio vuelve a ser un fortín.",
            ],
            "defender": [
                "Mis jugadores lo dieron todo ante {rival}. La próxima vez les ganaremos.",
                "No voy a señalar a nadie: el grupo compitió. El próximo derbi será nuestro.",
                "El equipo se vació ante {rival}. Doy la cara por ellos y prometo revancha.",
            ],
            "castigo": [
                "Hay jugadores que no estuvieron a la altura ante {rival} y lo saben.",
                "No todos dieron lo que el derbi exigía ante {rival}. Habrá consecuencias.",
                "Algunos no entendieron lo que significa jugar ante {rival}. Tomaré decisiones.",
            ],
        },
    },
    "derby.Empate.press": {
        "q": [
            "Míster, tablas ante {rival}{score_txt}. Su equipo tuvo fases buenas pero no lo cerró. ¿Le sabe a poco el empate?",
            "Buenas tardes. Un punto ante {rival}{score_txt} en un partido tan señalado. ¿Lo firma o se va con mal sabor de boca?",
            "Míster, la grada pitó el final tras el empate ante {rival}. ¿Es un resultado suficiente?",
        ],
        "a": {
            "bien": [
                "Un punto ante {rival} es un buen resultado. Hay que valorarlo.",
                "Sumar ante {rival} siempre es positivo. No todo es ganar o fracasar.",
                "Me quedo con el punto: ante {rival} nunca es fácil sumar.",
            ],
            "mas": [
                "Merecimos ganar a {rival}. Tuvimos ocasiones de sobra para llevárnoslo.",
                "Me voy con rabia: este partido ante {rival} teníamos que haberlo ganado.",
                "El empate es corto. Fuimos mejores que {rival} y no lo supimos rematar.",
            ],
            "vuelta": [
                "La próxima vez ante {rival} lo ganamos, se lo aseguro.",
                "Queda pendiente: el próximo partido ante {rival} será para nosotros.",
                "Tomo nota del empate. En el siguiente cruce ante {rival} ganaremos.",
            ],
        },
    },
    "position.captain": {
        "q": [
            "Míster, vamos {pos}º y quedan {left} jornadas. {gap_line} El grupo quiere saber qué nos pide para el tramo final.",
            "Le hablo en nombre de los veteranos: {pos}º a falta de {left} jornadas. {gap_line} ¿Cuál es el plan hasta el final?",
            "Míster, en el vestuario solo se habla de las {left} jornadas que quedan. Vamos {pos}º. {gap_line} ¿Qué espera de nosotros?",
        ],
        "a": {
            "esfuerzo": [
                "Os pido el último esfuerzo en estas {left} jornadas, y el club os lo premiará.",
                "Dejaos todo hasta el final. He hablado con la directiva: habrá prima.",
                "Son {left} finales. Si las sacamos, habrá recompensa para todo el grupo.",
            ],
            "prometer": [
                "Vamos a acabar entre los {target} primeros, y lo diré en público.",
                "Mañana en rueda de prensa me comprometo: entre los {target} primeros.",
                "No me escondo: el objetivo es acabar entre los {target} primeros y lo voy a decir.",
            ],
            "rotar": [
                "Rotaremos: estas {left} jornadas serán para que jueguen los canteranos.",
                "Es momento de dar minutos a la cantera en estas {left} jornadas.",
                "Voy a dar la titularidad a chavales de la casa en estas {left} jornadas.",
            ],
        },
    },
    "injury.president": {
        "q": [
            "Me dicen los médicos que {player} estará {months_txt} fuera. {key_line}¿Cómo piensa cubrir su hueco?",
            "Míster, la baja de {player} ({months_txt}) preocupa en la junta. {key_line}¿Necesita algo del club?",
            "Le escribo por {player}: {months_txt} de baja según el parte médico. {key_line}¿Cuál es su plan sin él?",
        ],
        "a": {
            "fichar": [
                "Necesito un fichaje de emergencia para cubrir a {player}. No hay alternativa en casa.",
                "Le pido dinero para traer a alguien: sin {player} nos falta un jugador de nivel.",
                "Con {months_txt} sin {player}, hay que fichar. Le pido un esfuerzo al club.",
            ],
            "casa": [
                "Es la oportunidad de {sub}. Jugará mientras {player} se recupera.",
                "No hace falta fichar: {sub} ocupará el sitio de {player} y le daré minutos.",
                "Confío en {sub}. Tendrá el puesto de {player} estos {months_txt}.",
            ],
            "aguantar": [
                "Aguantaremos con lo que tenemos. La plantilla está para estos momentos.",
                "No quiero gastar por una lesión. El grupo sabrá cubrir a {player}.",
                "Haremos ajustes tácticos. Con esta plantilla nos sobra para aguantar.",
            ],
        },
    },
    "streak.good.press": {
        "q": [
            "Míster, {count} {kind} y la ciudad empieza a ilusionarse. ¿Hasta dónde puede llegar este equipo?",
            "Buenos días. Con {count} {kind}, ¿se atreve a hablar de objetivos más altos?",
            "Míster, en la calle ya se habla de este equipo tras {count} {kind}. ¿Cuál es el techo de este grupo?",
        ],
        "a": {
            "soñar": [
                "Con {count} {kind}, la gente tiene derecho a soñar. Yo también sueño.",
                "Que la afición se ilusione: este equipo puede darnos muchas alegrías.",
                "No voy a frenar la ilusión. Con este nivel, todo es posible.",
            ],
            "pies": [
                "{count_cap} {kind} no nos dan nada todavía. Partido a partido.",
                "La racha está bien, pero no hemos ganado nada. Pies en el suelo.",
                "Prudencia: las rachas se acaban y hay que estar preparados.",
            ],
            "meta": [
                "Con esta racha vamos a por los {target} primeros, no me escondo.",
                "El listón sube: el objetivo ahora es acabar entre los {target} primeros.",
                "Este equipo tiene que terminar entre los {target} primeros. Lo digo claro.",
            ],
        },
    },
    "streak.bad.president": {
        "q": [
            "Míster, llevamos {count} {kind}. {serious_line}¿Qué piensa hacer para cortar esta racha?",
            "Le escribo preocupado: {count} {kind}. {serious_line}Quiero escuchar su plan, y lo quiero ya.",
            "Esto no puede seguir así: {count} {kind}. {serious_line}¿Qué va a cambiar a partir de ahora?",
        ],
        "a": {
            "reaccion": [
                "Habrá reacción, presidente: acabaremos entre los {target} primeros.",
                "Me comprometo a darle la vuelta: entre los {target} primeros a final de temporada.",
                "Asumo el reto: este equipo terminará entre los {target} primeros.",
            ],
            "cambios": [
                "Voy a cambiar el estilo de juego. Lo de ahora no funciona.",
                "Toca cambiar la forma de jugar: más orden y menos riesgo.",
                "Cambiaremos el sistema. Hay que romper la dinámica como sea.",
            ],
            "confianza": [
                "Pido confianza en este grupo: saldremos sin fichar a nadie.",
                "No necesito fichajes, necesito tiempo. El grupo saldrá de esta.",
                "Confíe en estos jugadores. Saldremos de la racha con lo que hay, sin fichar.",
            ],
        },
    },
    "title.president": {
        "q": [
            "Enhorabuena, míster. {feat_cap}{detail_txt} es historia del club. La junta quiere premiarle. ¿Qué le pide al club?",
            "Le escribo todavía emocionado: {feat}{detail_txt}. Este es su momento. ¿Qué necesita para seguir creciendo?",
            "Míster, la junta está de celebración tras {feat}{detail_txt}. Antes de que empiece el próximo reto, ¿qué le pide al club?",
        ],
        "a": {
            "dinero": [
                "Quiero más presupuesto para dar otro salto. Esto tiene que ser el principio.",
                "Pido recursos para fichar: después de {feat} hay que crecer.",
                "Si queremos repetir, necesitamos invertir. Le pido más presupuesto.",
            ],
            "plantilla": [
                "Lo primero es retener a {star}: es el pilar de todo esto.",
                "Pido que no se venda a {star}. Sin él no habríamos llegado aquí.",
                "Mi prioridad es que {star} siga con nosotros la próxima temporada.",
            ],
            "afición": [
                "Nada para mí: {feat} es mérito de la afición.",
                "No pido nada. Esto es de la gente que nos ha empujado todo el año.",
                "El premio es para la grada. Yo solo quiero seguir trabajando.",
            ],
        },
    },
    "title.captain": {
        "q": [
            "Míster, el grupo está como nunca después de {feat}. Esto también es suyo. ¿Nos da un par de días libres?",
            "Le hablo en nombre del vestuario: tras {feat} los chicos quieren celebrarlo. ¿Qué nos dice?",
            "Míster, después de {feat} el ambiente es increíble. ¿Podemos celebrarlo como merece?",
        ],
        "a": {
            "si": [
                "Os habéis ganado dos días libres. Disfrutadlo.",
                "Dos días de descanso para todos. Os lo merecéis.",
                "Tenéis dos días libres. A la vuelta, a por más.",
            ],
            "no": [
                "Celebradlo hoy; mañana se entrena a la hora de siempre.",
                "Una noche de fiesta y mañana al trabajo. Esto no se ha acabado.",
                "Hoy, celebración. Mañana, entrenamiento. No hay más.",
            ],
            "prima": [
                "Mejor una prima para todo el grupo. Lo habéis ganado.",
                "Hablaré con el club: habrá prima para toda la plantilla.",
                "En lugar de días libres, os conseguiré una prima a todos.",
            ],
        },
    },
    "other.press": {
        "q": [
            "Míster, en el entorno del club se comenta esto: {text}. ¿Qué tiene que decir?",
            "Buenos días. Le pregunto por lo que se cuenta estos días: {text}. ¿Es cierto?",
            "Míster, la noticia ha corrido como la pólvora: {text}. ¿Cómo lo valora?",
        ],
        "a": {
            "comentar": [
                "Prefiero dar la cara y explicarlo aquí, con transparencia.",
                "Voy a dar explicaciones: la gente merece saber lo que ha pasado.",
                "No tengo nada que esconder. Les explico cómo lo vemos desde dentro.",
            ],
            "callar": [
                "De eso no voy a hablar. Pregúntenme por el partido.",
                "No voy a entrar en ese tema. Siguiente pregunta.",
                "Sin comentarios. Hablemos de fútbol.",
            ],
            "dentro": [
                "Lo arreglaremos de puertas adentro, en el vestuario.",
                "Eso se habla dentro, no en una sala de prensa.",
                "Son asuntos internos y se resolverán en casa.",
            ],
        },
    },
}

# ------------------------------------------------------------------------------------------
# Siguiente interlocutor de la secuencia: reacciona a lo que respondiste. {said} es tu respuesta.
# fx: medidores (el motor los aplica). word: promesa de palabra opcional que monta el motor.
# ------------------------------------------------------------------------------------------
FOLLOWUPS: dict[str, list[dict[str, Any]]] = {
    "cup_out.press": [{
        "when": "no_board",
        "sender": "captain", "subject": "El vestuario tras caer en {cup}",
        "q": [
            "Míster, ayer en rueda de prensa dijo: «{said}». En el vestuario hay opiniones para todos los gustos. ¿Qué le digo al grupo?",
            "Le hablo como capitán. Después de que dijera «{said}», los chicos quieren saber en qué punto estamos. ¿Cómo lo afrontamos?",
            "Míster, el grupo leyó lo que dijo tras caer ante {rival}: «{said}». ¿Qué mensaje quiere que transmita dentro?",
        ],
        "options": [
            {"id": "unidos", "stance": "unir al grupo con calma", "fx": [("dressing", 3)],
             "a": ["Que estamos juntos en esto. Nadie se queda atrás.", "Diles que confío en todos y que esto nos hará más fuertes.",
                   "El mensaje es simple: unidos salimos de esta."]},
            {"id": "exigir", "stance": "exigir más al grupo", "fx": [("dressing", -2), ("board", 2)],
             "a": ["Que quiero más compromiso. Ante {rival} no fue suficiente.", "Diles que el nivel de exigencia sube desde mañana.",
                   "Que el que no esté dispuesto a dar más, lo diga ya."]},
            {"id": "charla", "stance": "hablarlo en privado con el grupo", "fx": [("dressing", 2), ("fans", -1)],
             "a": ["Mañana hablaré con ellos antes del entrenamiento.", "Prefiero decírselo yo, cara a cara, en el vestuario.",
                   "Reúne a los veteranos: lo hablamos los cinco antes de entrenar."]},
        ],
    }],
    "derby.Victoria.fans": [{
        "sender": "captain", "subject": "El vestuario tras ganar a {rival}",
        "q": [
            "Míster, los chicos leyeron lo que dijo a la afición: «{said}». El ambiente es muy bueno. ¿Cómo gestionamos la euforia?",
            "Le escribo como capitán. Tras ganar a {rival} y oírle decir «{said}», el grupo está arriba. ¿Qué nos pide ahora?",
            "Míster, el vestuario está feliz con lo de {rival}. Usted dijo «{said}». ¿Seguimos con la misma idea?",
        ],
        "options": [
            {"id": "disfrutar", "stance": "dejar disfrutar al grupo", "fx": [("dressing", 3), ("board", -1)],
             "a": ["Que disfruten esta noche. Se lo han ganado.", "Hoy toca celebrar ganar a {rival}; mañana ya veremos.",
                   "Dejadles disfrutar. Un derbi así no se gana todos los días."]},
            {"id": "foco", "stance": "mantener el foco en el siguiente partido", "fx": [("board", 2), ("dressing", 1)],
             "a": ["Mañana a las diez, todos a entrenar. El siguiente partido también cuenta.", "Que no se nos suba: hay más partidos que ganar.",
                   "Euforia controlada: el próximo rival no entiende de derbis."]},
            {"id": "premio", "stance": "premiar al grupo con una cena", "fx": [("dressing", 2), ("fans", 1)],
             "a": ["Esta semana cena de equipo, invito yo.", "Organizamos una comida con las familias para celebrarlo.",
                   "Vamos a celebrarlo juntos con una cena de toda la plantilla."]},
        ],
    }],
    "derby.Derrota.fans": [{
        "sender": "captain", "subject": "Lo que dijo tras perder ante {rival}",
        "q": [
            "Míster, ayer dijo a la afición: «{said}». El vestuario sigue tocado tras perder ante {rival}. ¿Qué nos pide esta semana?",
            "Le hablo en nombre de los pesos pesados. Después de oírle decir «{said}», el grupo quiere pasar página. ¿Cómo lo hacemos?",
            "Míster, lo de {rival} duele a todos y lo que dijo («{said}») se ha comentado dentro. ¿Lo hablamos?",
        ],
        # Si señalaste a los jugadores en público, el capitán lo dice claro.
        "q_by": {
            "castigo": [
                "Míster, ayer dijo a la afición: «{said}». Hay jugadores que se han sentido señalados en público. ¿Qué les digo?",
                "Le hablo en nombre de los pesos pesados: después de oírle decir «{said}», el vestuario está muy tocado. ¿Cómo lo arreglamos?",
                "Míster, lo que dijo («{said}») ha sentado muy mal dentro. Algunos no se lo esperaban de usted. ¿Lo hablamos?",
            ],
        },
        "tone_q": {
            "calm": [
                "Míster, el grupo agradeció que dijera «{said}». Aun así, perder ante {rival} pesa. ¿Qué nos pide esta semana?",
                "Le escribo como capitán: su mensaje («{said}») ha calmado al vestuario. ¿Cómo preparamos la reacción?",
                "Míster, lo de {rival} duele, pero que dijera «{said}» nos ha unido. ¿Qué hacemos ahora?",
            ],
        },
        "options": [
            {"id": "disculpa", "stance": "pedir disculpas al grupo en privado", "fx": [("dressing", 3), ("board", -1)],
             "a": ["Me reuniré con ellos y les pediré disculpas si alguien se sintió atacado.", "Lo hablaré en privado: quizá me excedí en caliente.",
                   "Diles que mañana hablamos. Si me pasé, lo reconoceré dentro."]},
            {"id": "mantener", "stance": "mantener lo dicho y exigir", "fx": [("dressing", -3), ("board", 2), ("fans", 1)],
             "a": ["Mantengo cada palabra. Ante {rival} no estuvimos a la altura.", "No retiro nada: el que se sienta aludido, que lo demuestre en el campo.",
                   "Lo dicho, dicho está. Quiero ver reacción, no quejas."]},
            {"id": "pasar", "stance": "pasar página y centrarse en el siguiente partido", "fx": [("dressing", 1), ("fans", 1)],
             "a": ["Pasemos página. El mejor modo de responder es ganar el próximo.", "No le demos más vueltas: toca trabajar y ganar.",
                   "Olvidemos lo de {rival}. Lo que importa es el próximo partido."]},
        ],
    }],
    "derby.Empate.press": [{
        "sender": "fans", "subject": "La grada, tras el empate ante {rival}",
        "q": [
            "Míster, en rueda de prensa dijo «{said}». En la peña no todos lo ven igual. ¿Qué le dice a la grada?",
            "Le escribo desde la peña: leímos lo de «{said}». Queremos saber si el equipo va a ir a por todas en el próximo derbi.",
            "Míster, tras el empate ante {rival} usted dijo «{said}». La grada pide más ambición. ¿Qué responde?",
        ],
        "options": [
            {"id": "ambicion", "stance": "prometer más ambición", "fx": [("fans", 3), ("board", -1)],
             "a": ["Que tengan razón: iremos más a por los partidos.", "La próxima vez saldremos a ganar desde el minuto uno.",
                   "Os prometo un equipo más valiente en los partidos grandes."]},
            {"id": "explica", "stance": "explicar el planteamiento con calma", "fx": [("fans", 1), ("dressing", 1)],
             "a": ["Entiendo la crítica, pero el plan era el correcto ante {rival}.", "Les explico: ante {rival} había que no perder.",
                   "Respeto a la grada, pero el punto tiene valor."]},
            {"id": "pide", "stance": "pedir apoyo a la grada", "fx": [("fans", 2), ("dressing", 2)],
             "a": ["Lo que necesito es a la grada empujando como nunca.", "Os pido apoyo: con vosotros detrás, ganaremos a {rival}.",
                   "Que el próximo partido el estadio esté lleno. Lo necesitamos."]},
        ],
    }],
    "position.captain": [{
        "sender": "press", "subject": "Tramo final: {left} jornadas",
        "q": [
            "Míster, el capitán ha contado que usted les pidió esto en el vestuario: «{said}». ¿Lo confirma en público?",
            "Buenos días. Vamos {pos}º a {left} jornadas y se dice que en el vestuario usted dijo «{said}». ¿Qué objetivo pone en público?",
            "Míster, ¿es verdad que dijo a sus jugadores «{said}»? ¿Cuál es el mensaje para la afición en este tramo final?",
        ],
        "options": [
            {"id": "confirmo", "stance": "confirmar en público", "fx": [("fans", 2), ("board", 1)],
             "a": ["Lo confirmo. Lo que digo dentro lo digo fuera.", "Sí, y lo repito aquí: vamos a por todas.",
                   "Así es. No tengo dos discursos."]},
            {"id": "interno", "stance": "no desvelar lo que se habla dentro", "fx": [("dressing", 2), ("fans", -1)],
             "a": ["Lo que se habla en el vestuario se queda en el vestuario.", "No voy a contar charlas internas.",
                   "Eso queda entre los jugadores y yo."]},
            {"id": "partido", "stance": "ir partido a partido", "fx": [("board", 1), ("dressing", 1)],
             "a": ["Solo pienso en el siguiente partido. Luego, ya veremos.", "Partido a partido; quedan {left} finales.",
                   "No miro la tabla: miro el próximo rival."]},
        ],
    }],
    "injury.president": [{
        "sender": "captain", "subject": "El vestuario y la baja de {player}",
        "q": [
            "Míster, el grupo sabe lo que habló con el presidente: «{said}». {player} está hundido. ¿Le podemos ayudar?",
            "Le hablo como capitán. Con la baja de {player} y su decisión («{said}»), ¿cómo nos reorganizamos?",
            "Míster, los chicos han preguntado por {player}. Usted dijo «{said}». ¿Qué mensaje le damos a él?",
        ],
        "options": [
            {"id": "apoyo", "stance": "apoyar al lesionado con calma", "fx": [("dressing", 3)],
             "a": ["Que sepa que le esperamos. Su sitio estará ahí cuando vuelva.", "Visitadle todos esta semana. Que se sienta parte del grupo.",
                   "Dile a {player} que es importante y que no tenga prisa."]},
            {"id": "competir", "stance": "exigir que otro dé un paso adelante", "fx": [("dressing", -1), ("board", 2)],
             "a": ["Ahora alguien tiene que dar un paso adelante.", "Esta baja es una oportunidad. Quiero ver quién la aprovecha.",
                   "Lesiones hay siempre. El que entre tiene que rendir."]},
            {"id": "recuperar", "stance": "cuidar la recuperación", "fx": [("dressing", 1), ("fans", 1)],
             "a": ["Lo importante es que {player} se recupere bien, sin prisas.", "Los médicos marcan los tiempos, no yo.",
                   "Ni un día antes de lo necesario: que vuelva al cien por cien."]},
        ],
    }],
    "streak.good.press": [{
        "sender": "captain", "subject": "El vestuario y la racha",
        "q": [
            "Míster, leímos lo que dijo en rueda de prensa: «{said}». El grupo está enchufado. ¿Qué nos pide para mantenerlo?",
            "Le escribo como capitán. Tras {count} {kind} y oírle decir «{said}», hay buen ambiente. ¿Cómo evitamos relajarnos?",
            "Míster, usted dijo «{said}». Los veteranos quieren saber si vamos a rotar o mantener el once.",
        ],
        "options": [
            {"id": "mismo", "stance": "mantener el once que funciona", "fx": [("dressing", 2)],
             "a": ["Lo que funciona no se toca. Mismo once.", "Seguiremos con los mismos mientras la racha dure.",
                   "No voy a cambiar nada que esté funcionando."]},
            {"id": "rotar", "stance": "rotar para que todos se sientan importantes", "fx": [("dressing", 1), ("board", 1)],
             "a": ["Rotaré para que todos lleguen frescos al final.", "Todos van a tener minutos; el grupo es de veinticinco.",
                   "Habrá cambios. Esta racha es de todos."]},
            {"id": "exigir", "stance": "exigir más aunque se gane", "fx": [("dressing", -1), ("board", 2)],
             "a": ["Ganar no basta: quiero más intensidad en los entrenamientos.", "La racha no me vale si nos relajamos un solo día.",
                   "Exijo más que nunca. Ahora es cuando hay que apretar."]},
        ],
    }],
    "streak.bad.president": [{
        "sender": "captain", "subject": "El vestuario tras {count} {kind}",
        "q": [
            "Míster, sabemos lo que le dijo al presidente: «{said}». El grupo quiere salir de esta. ¿Qué cambia esta semana?",
            "Le hablo como capitán. Tras {count} {kind}, y con su decisión («{said}»), algunos tienen miedo de perder el sitio. ¿Qué les digo?",
            "Míster, el vestuario sabe que usted dijo «{said}». ¿Nos va a dar confianza o habrá cambios?",
        ],
        "options": [
            {"id": "confianza", "stance": "dar confianza al grupo", "fx": [("dressing", 3), ("board", -1)],
             "a": ["Diles que confío en ellos. Saldremos juntos.", "Nadie pierde su sitio por una mala racha.",
                   "Este grupo me ha dado mucho: ahora me toca protegerlo."]},
            {"id": "competencia", "stance": "abrir la competencia por el puesto", "fx": [("dressing", -2), ("board", 2)],
             "a": ["El que no rinda, no juega. Así de claro.", "Todos los puestos están abiertos desde hoy.",
                   "Habrá cambios en el once. El que entre, que lo aproveche."]},
            {"id": "concentracion", "stance": "concentrar al equipo para unirlo", "fx": [("dressing", 2), ("fans", 1)],
             "a": ["Nos vamos dos días de concentración para hablar a solas.", "Hacemos una comida de equipo y lo hablamos todo.",
                   "Esta semana, charla de grupo antes de cada entrenamiento."]},
        ],
    }],
    "title.captain": [{
        "sender": "fans", "subject": "La grada quiere celebrarlo con el equipo",
        "q": [
            "Míster, nos ha llegado lo que le dijo al vestuario: «{said}». La ciudad está en la calle tras {feat} y las peñas quieren celebrarlo con el equipo. ¿Contamos con ustedes?",
            "Le escribo en nombre de las peñas. Sabemos que al capitán le dijo «{said}». Después de {feat}, queremos rúa con la plantilla. ¿Qué nos dice?",
            "Míster, nunca habíamos vivido algo así: {feat}. Ya sabemos lo que habló con el vestuario («{said}»). ¿Habrá celebración con la afición?",
        ],
        "options": [
            {"id": "rua", "stance": "celebrar con la afición en la calle", "fx": [("fans", 4), ("board", -1)],
             "a": ["Claro que sí. Este título es de la ciudad.", "Allí estaremos todos, sin excepción.",
                   "Haremos la celebración más grande que se recuerde."]},
            {"id": "estadio", "stance": "celebrarlo en el estadio con orden", "fx": [("fans", 2), ("board", 1)],
             "a": ["Lo celebraremos en el estadio, con toda la afición.", "Mejor una fiesta en casa, con las puertas abiertas.",
                   "Os esperamos en el estadio para ofreceros el título."]},
            {"id": "discreto", "stance": "celebrar con discreción y mirar al siguiente reto", "fx": [("board", 2), ("fans", -1)],
             "a": ["Lo celebraremos con mesura: ya pensamos en lo siguiente.", "Una celebración sencilla y a seguir trabajando.",
                   "Disfrutadlo vosotros; nosotros ya miramos al próximo reto."]},
        ],
    }],
    "other.press": [{
        "sender": "president", "subject": "Lo que dijo en rueda de prensa",
        "q": [
            "Míster, leí su respuesta en rueda de prensa: «{said}». La junta quiere saber cómo vamos a gestionar este asunto.",
            "Le escribo por lo que se publicó. Usted dijo «{said}». ¿Hace falta que el club haga algo más?",
            "Míster, en la junta se ha comentado su respuesta («{said}»). ¿Lo tiene controlado?",
        ],
        "options": [
            {"id": "control", "stance": "tranquilizar a la junta", "fx": [("board", 2)],
             "a": ["Está controlado, presidente. No irá a más.", "Lo tengo bajo control; confíe en mí.",
                   "Tranquilo: es un asunto menor y ya está resuelto."]},
            {"id": "comunicado", "stance": "pedir un comunicado oficial del club", "fx": [("board", -1), ("fans", 2)],
             "a": ["Creo que el club debería sacar un comunicado.", "Me ayudaría una nota oficial del club.",
                   "Que comunicación publique algo y cerramos el tema."]},
            {"id": "mio", "stance": "asumirlo personalmente", "fx": [("dressing", 1), ("board", 1)],
             "a": ["Esto lo gestiono yo personalmente.", "Déjemelo a mí, hablaré con los implicados.",
                   "Es responsabilidad mía y lo resolveré."]},
        ],
    }],
}

# Cuando el siguiente mensaje ya existía (junta tras la copa, capitán tras un título), se antepone
# una frase que recoge lo que respondiste.
REACT_PREFIX = {
    "president": ["He leído lo que dijo: «{said}».", "Me han trasladado su respuesta: «{said}».", "Tomo nota de lo que dijo: «{said}»."],
    "captain": ["Míster, el grupo escuchó lo que dijo: «{said}».", "Míster, en el vestuario se comenta lo que dijo: «{said}».",
                "Míster, todos oímos lo que dijo: «{said}»."],
    "fans": ["En la peña leímos lo que dijo: «{said}».", "La grada escuchó su respuesta: «{said}».", "Nos llegó lo que dijo: «{said}»."],
    "press": ["Usted dijo «{said}».", "Sus palabras fueron: «{said}».", "Antes declaró: «{said}»."],
    "agent": ["Mi cliente sabe lo que dijo: «{said}».", "He oído su respuesta: «{said}».", "Tomo nota: «{said}»."],
}

# Ajuste del impacto del siguiente mensaje según el tono de tu respuesta anterior y quién la oye.
REACTION_BASE = {
    ("captain", "controversial"): [("dressing", -2)],   # señalar en público pesa en el vestuario
    ("president", "controversial"): [("board", -1)],
    ("fans", "controversial"): [("fans", 1)],
    ("captain", "calm"): [("dressing", 1)],
    ("president", "ambitious"): [("board", 1)],
}

# Ejemplos de buen tono para la IA (no se copian: solo orientan).
AI_EXAMPLES = """Ejemplos de buen tono (no los copies):
- Pregunta de un periodista: «Míster, eliminados en octavos ante el Rubin. La afición esperaba más. ¿Quién es el responsable?»
  Respuestas del entrenador: «La responsabilidad es mía: planteé mal la eliminatoria.» / «Ahora toca la liga y vamos a ganar los próximos tres.»
- Mensaje del capitán: «Míster, ayer dijo en rueda de prensa que algunos no estuvieron a la altura. El vestuario está tocado. ¿Qué les digo?»
  Respuestas: «Lo hablaré en privado: quizá me excedí en caliente.» / «Mantengo cada palabra; quiero ver reacción.»"""


def _safe(text: str, data: dict) -> str:
    class Default(dict):
        def __missing__(self, key: str) -> str:
            return ""

    try:
        return " ".join(str(text).format_map(Default(data)).split())
    except (ValueError, IndexError):
        return text


def pick(state: dict, key: str, variants: list[str], seed: str = "") -> tuple[int, str]:
    """Elige la variante menos usada en esta partida (desempata al azar, de forma estable)."""
    use = state.setdefault("voiceUse", {}).setdefault(key, [0] * len(variants))
    if len(use) != len(variants):
        use[:] = (use + [0] * len(variants))[: len(variants)]
    low = min(use)
    choices = [i for i, n in enumerate(use) if n == low]
    i = random.Random(f"{key}|{seed}").choice(choices)
    use[i] += 1
    return i, variants[i]


def speaker(state: dict, sender: str, seed: str) -> str:
    options = SPEAKERS.get(sender) or [""]
    return pick(state, f"speaker.{sender}", options, seed)[1]


def render(text: str, data: dict) -> str:
    return _safe(text, data)


# ------------------------------------------------------------------------------------------
# Movimientos de la plantilla (fichajes, ventas, cesiones, canteranos). Mismo formato que los
# sucesos: un interlocutor pregunta con los datos reales y el motor fija el efecto de cada respuesta.
# ------------------------------------------------------------------------------------------
VOICES.update({
    "move.signing.press": {
        "q": [
            "Bienvenido {player} a la {league}. Míster, {age} años, {ovr} de media y llega de {from_club}{fee_txt}. ¿Qué papel va a tener?",
            "Míster, en la presentación de {player} ({pos}, {ovr} de media, {pot} de potencial) todos preguntan lo mismo: ¿viene a ser titular?",
            "Buenas tardes. {player} deja {from_club}{fee_txt} con {wage_txt} de sueldo. ¿Por qué él y qué espera de su fichaje?",
        ],
        "a": {
            "titular": [
                "{player} viene a jugar. Con {ovr} de media, será titular desde el primer día.",
                "No lo hemos traído para el banquillo: {player} tendrá minutos de inicio.",
                "Es un jugador para el once. Le daré la continuidad que necesita.",
            ],
            "competir": [
                "Nadie tiene el puesto regalado. {player} llega para competir con los que ya están.",
                "Sube el nivel del grupo. El que esté mejor, jugará; también {player}.",
                "Viene a competir por su sitio. La plantilla gana con él, y eso es lo que buscaba.",
            ],
            "proyecto": [
                "Es una apuesta de futuro: {age} años y {pot} de potencial. Hay que tener paciencia.",
                "Lo fichamos pensando en los próximos años, no solo en esta temporada.",
                "{player} encaja en lo que queremos construir. Sin prisas con él.",
            ],
        },
    },
    "move.sale.fans": {
        "q": [
            "Míster, la salida de {player} ({ovr} de media) ha caído como un jarro de agua fría en la grada. {fee_line}¿Por qué se ha ido?",
            "En la peña no lo entendemos: {player} {kind_txt}. Era de los nuestros. ¿Qué explicación nos da?",
            "La grada pregunta por {player}. {fee_line}Queremos saber si el equipo sale más fuerte o más débil.",
        ],
        "a": {
            "explicar": [
                "Era una oferta que no se podía rechazar. El club tenía que aceptarla.",
                "Lo hablé con {player} y con la directiva: era lo mejor para todos.",
                "Entiendo el disgusto, pero la operación tenía sentido para el club.",
            ],
            "reinvertir": [
                "El dinero de {player} se reinvierte: al menos {reinvest} irán a un fichaje.",
                "No vendemos para guardar: con lo de {player} traeremos a alguien, os lo prometo.",
                "Os doy mi palabra: {reinvest} de esa venta irán a reforzar el equipo.",
            ],
            "relevo": [
                "Hay relevo en casa. Su salida es una oportunidad para otro.",
                "Tenemos alternativas en la plantilla para cubrir a {player}.",
                "Quien entre en su lugar está preparado. Confío en él.",
            ],
            "silencio": [
                "No voy a entrar en detalles de la operación.",
                "Son decisiones del club y no las voy a comentar.",
                "De {player} ya está todo dicho. Pensemos en el próximo partido.",
            ],
        },
    },
    "move.loan_out.press": {
        "q": [
            "Míster, {player} se marcha cedido. Con {age} años y {ovr} de media, ¿no tenía sitio aquí?",
            "Buenos días. Sorprende la cesión de {player}. ¿Es una salida para que juegue o un adiós encubierto?",
            "Míster, {player} ({pos}) sale cedido. ¿Cuenta con él a la vuelta?",
        ],
        "a": {
            "vuelve": [
                "Sale para jugar y volver mejor. Cuento con {player} a su regreso.",
                "Es una cesión para que crezca. Volverá y tendrá su oportunidad.",
                "Le quiero de vuelta con minutos en las piernas. Es parte del proyecto.",
            ],
            "competencia": [
                "Aquí no iba a tener los minutos que necesita. Así es el fútbol.",
                "Hay mucha competencia en su puesto. Jugar fuera le vendrá bien.",
                "Con la plantilla que tenemos, lo mejor para él era salir.",
            ],
            "nada": [
                "Ya veremos al final de la cesión. Ahora toca pensar en los que están.",
                "Es una decisión deportiva y no tengo más que decir.",
                "Su futuro se decidirá cuando acabe la cesión.",
            ],
        },
    },
    "move.youth.captain": {
        "q": [
            "Míster, {player} sube al primer equipo con {age} años y {pot} de potencial. ¿Qué le digo al grupo de él?",
            "Le hablo como capitán: el chaval, {player} ({pos}), ya entrena con nosotros. ¿Va a tener minutos o viene a aprender?",
            "Míster, en el vestuario hay curiosidad por {player}: {ovr} de media y mucho futuro. ¿Cómo quiere que lo acojamos?",
        ],
        "a": {
            "minutos": [
                "{player} va a jugar. Le daré minutos esta temporada, se los ha ganado.",
                "Que nadie se sorprenda si {player} sale de inicio pronto. Tendrá minutos.",
                "El chaval está preparado. Le daré partidos para que demuestre lo que vale.",
            ],
            "paciencia": [
                "Que aprenda de vosotros. Cuidadle y exigidle, sin prisas.",
                "Viene a aprender. Los minutos llegarán cuando toque.",
                "Paciencia con {player}: con {age} años, lo primero es que crezca.",
            ],
            "ceder": [
                "Si no tiene minutos aquí, saldrá cedido para que juegue.",
                "Lo mejor para {player} quizá sea una cesión. Lo decidiremos pronto.",
                "Prefiero que juegue fuera a que se oxide en el banquillo.",
            ],
        },
    },
    "move.minor.press": {
        "q": [
            "Míster, repasamos el mercado de {window}: {list_txt}. ¿Era lo que buscaba?",
            "Buenos días. Cierre de operaciones menores: {list_txt}. ¿Cómo valora estos movimientos?",
            "Míster, sin hacer ruido ha habido {count_txt}: {list_txt}. ¿Con eso se cierra la plantilla?",
        ],
        "a": {
            "equilibrio": [
                "Son ajustes para equilibrar la plantilla. Era lo que necesitábamos.",
                "Movimientos pequeños pero necesarios. La plantilla queda más compensada.",
                "Hemos cuadrado los números y las posiciones. Estoy satisfecho.",
            ],
            "apuestas": [
                "Son apuestas: jugadores con hambre que pueden darnos mucho.",
                "No todo son grandes fichajes. Aquí hay gente con ganas de demostrar.",
                "Confío en estos chicos. Pueden sorprender a más de uno.",
            ],
            "cerrado": [
                "Con esto, la plantilla está cerrada. No habrá más movimientos.",
                "No espero más operaciones. Ahora toca trabajar con lo que tenemos.",
                "El mercado está hecho. Lo que falte lo suplirá el trabajo.",
            ],
        },
    },
})

FOLLOWUPS.update({
    "move.signing.press": [{
        "sender": "captain", "subject": "El vestuario y la llegada de {player}",
        "q": [
            "Míster, el grupo leyó lo que dijo en la presentación: «{said}». Hay quien teme perder su sitio con {player}. ¿Qué les digo?",
            "Le hablo como capitán. Tras oírle decir «{said}», los de su puesto están inquietos. ¿Cómo lo gestionamos?",
            "Míster, recibimos bien a {player}, pero lo que dijo («{said}») se ha comentado dentro. ¿Lo hablamos?",
        ],
        "options": [
            {"id": "calma", "stance": "tranquilizar al grupo con calma", "fx": [("dressing", 3)],
             "a": ["Diles que aquí juega el que mejor esté, venga de donde venga.", "Nadie pierde nada por un fichaje: hay sitio para todos.",
                   "Que estén tranquilos. Hablaré uno a uno con los de su puesto."]},
            {"id": "exigir", "stance": "exigir competencia", "fx": [("dressing", -2), ("board", 2)],
             "a": ["Que compitan. Si alguien se siente amenazado, que entrene más.", "La competencia nos hace mejores. Quien quiera jugar, que lo demuestre.",
                   "Lo he dicho claro y lo mantengo: el puesto hay que ganárselo."]},
            {"id": "integrar", "stance": "integrar al recién llegado", "fx": [("dressing", 2), ("fans", 1)],
             "a": ["Ayudadle a adaptarse. Cuanto antes esté bien, mejor para todos.", "Hacedle sentir uno más desde el primer día.",
                   "Os pido que lo integréis: es uno de los nuestros desde hoy."]},
        ],
    }],
    "move.sale.fans": [{
        "sender": "captain", "subject": "El vestuario tras la salida de {player}",
        "q": [
            "Míster, en el vestuario se ha leído lo que dijo a la afición: «{said}». Sin {player}, ¿quién da un paso adelante?",
            "Le hablo como capitán. {player} era importante dentro y usted dijo «{said}». El grupo quiere saber qué viene ahora.",
            "Míster, algunos se han quedado tocados con la salida de {player}. Usted dijo «{said}». ¿Qué mensaje les damos?",
        ],
        "options": [
            {"id": "lider", "stance": "pedir un nuevo líder con calma", "fx": [("dressing", 3)],
             "a": ["Diles que confío en ellos. Alguien tomará el relevo.", "Ahora os toca a vosotros tirar del grupo.",
                   "Que nadie se agobie: entre todos cubrimos su hueco."]},
            {"id": "pagina", "stance": "pasar página y exigir", "fx": [("dressing", -1), ("board", 2)],
             "a": ["El fútbol sigue. Quiero ver quién quiere ese sitio.", "Página pasada. El que se lo gane, jugará.",
                   "No hay tiempo para lamentos: a trabajar."]},
            {"id": "explicar", "stance": "explicar la venta al grupo", "fx": [("dressing", 2), ("fans", 1)],
             "a": ["Mañana les explicaré la operación antes del entrenamiento.", "Hablaré con ellos para que entiendan la decisión.",
                   "Les contaré por qué se fue. Merecen saberlo por mí."]},
        ],
    }],
})
