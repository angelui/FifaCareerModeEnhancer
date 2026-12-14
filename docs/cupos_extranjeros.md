# Cupos de extranjeros / extracomunitarios por liga (FIFA 15–20)

Temporada = año de inicio (FIFA 15 = 2014/15 … FIFA 20 = 2019/20; en ligas de año natural, FIFA 20 = 2019). Implementado en `backend/app/foreign_rules.py`.

Alcance: **plantilla** = máximo de jugadores en el club (se comprueba solo y bloquea fichajes en el Mercado). **Fichajes** = máximo fichado del extranjero por temporada. **Convocatoria / campo** = límite por partido (solo informativo: la plantilla puede tener más).

| Liga | Quién cuenta | Cupo por temporada | Alcance | Fuentes |
|---|---|---|---|---|
| LaLiga | Sin pasaporte UE/EEE/Suiza. Los de países ACP (Cotonú) cuentan como comunitarios | 3 | plantilla | [RFEF](https://www.rfef.es/sites/default/files/images19/primera_y_segunda_division.pdf), [UEFA 2007](https://www.uefa.com/news-media/news/01c6-0f84b8e918c3-6a5d19c241e7-1000--spain-grants-african-players-eu-status) |
| LaLiga 2 | Igual que Primera | 2 | plantilla | [RFEF](https://www.rfef.es/sites/default/files/images19/primera_y_segunda_division.pdf) |
| Serie A | Fuera de UE/EEE (Suiza = UE). Cotonú no exime. Los ya inscritos en Italia no cuentan | 2 fichados del extranjero (3 si el club tenía 0–1) | fichajes | [FIGC 2019/20](https://www.figc.it/media/86120/93-criteri-di-tesseramento-calciatori-extracomunitari.pdf), [FIGC 2020/21](https://figc.it/media/123378/33-criteri-di-tesseramento-calciatori-extracomunitari-20202021.pdf) |
| Serie B | Igual | 0 del extranjero | fichajes | [FIGC 2019/20](https://www.figc.it/media/86120/93-criteri-di-tesseramento-calciatori-extracomunitari.pdf) |
| Ligue 1 | Fuera de UE/EEE y de países con acuerdo de asociación/cooperación (Cotonú, Magreb…) | 4 | plantilla (contratos) | [Ligue 1](https://ligue1.com/en/articles/l1_article_244-transfer-market-now-open-what-are-the-rules-for-french-clubs) |
| Ligue 2 | Igual | 2 | plantilla | [foot01](https://www.foot01.com/st-etienne/la-lfp-plombe-lasse) |
| Süper Lig | No turco | 2014/15: 8 · 2015/16–2019/20: 14 (de 28) · 2020/21: 14 | plantilla | [Goal TR](https://www.goal.com/tr/galeri-listesi/tuerk-futbolunda-yabanci-sinirlamasinin-yillara-goere-dagilimi/1uribgsvp8e5c1tbz7lhhwhrm0), [Goal TR 2020](https://www.goal.com/tr/haber/sueper-lig-ve-tff-1-ligde-yabanci-kurali-degisti/buvpvun01az41r3hji245uz56) |
| Premier rusa | No elegible para Rusia | 2014/15: 7 en el campo · 2015/16–2019/20: 6 en el campo · 2020/21: 8 en la lista de 25 (bielorrusos exentos) | campo → plantilla | [Sport-Express](https://www.sport-express.ru/football/rfpl/reviews/chempionat-rossii-kak-menyalsya-limit-na-legionerov-v-rossiyskom-futbole-1737194/), [Sport-Express 2019](https://www.sport-express.ru/football/rfpl/reviews/novyy-span-class-redcolor-limit-span-chto-ob-etom-nado-znat-1559163/) |
| Liga saudí | No saudí | 2014–16: 3+1 AFC · 2017/18: 6 · 2018/19: 8 · 2019/20: 7 | plantilla | [Goal 2017](https://www.goal.com/en/news/saudi-professional-league-increases-quota-for-foreign-players/ahvqmx4gxv9717uxbq76vwx3b), [Goal](https://www.goal.com/en-gb/news/eight-foreign-players-rule/1oyv4rjq9epv710xhg7ancvqf4) |
| Superliga china | No chino | hasta 2016: 3+1 AFC en el campo · 2017–18: 3 en el campo · 2019: 4 en la convocatoria | campo / convocatoria | [ESPN](https://global.espn.com/football/chinese-super-league/story/3039771/chinese-fa-confirms-limit-on-foreign-players-for-super-league-clubs), [SCMP](https://www.scmp.com/sport/china/article/3015181/chinese-super-league-unveils-latest-rules-fa-looks-strengthen-youth) |
| J1 League | No japonés; países socios (Tailandia, Vietnam, Myanmar, Malasia, Camboya, Singapur, Indonesia, Catar) exentos | hasta 2018: 5 inscritos · 2019: 5 por convocatoria, inscritos ilimitados | plantilla → convocatoria | [J.League](https://www.jleague.jp/sp/news/article/14489/) |
| K League 1 | No surcoreano | 3 + 1 AFC (2020: + ASEAN) | plantilla | [K League United](https://www.kleagueunited.com/2019/04/news-k-league-to-introduce-asean-quota.html) |
| MLS | Clubes de EE. UU.: no estadounidense (ni green card). Clubes canadienses: ni canadiense ni estadounidense | 8 por club (traspasables) | plantilla | [MLS 2020](https://www.mlssoccer.com/news/2020-mls-roster-rules-and-regulations) |
| Liga MX | «No formado en México» (inscrito tras los 18), no el pasaporte | 2016/17: 10 por convocatoria (10/8) · desde 2017/18: 9 (9/9) | convocatoria | [BBVA 2016](https://www.bbva.com/es/eliminan-el-limite-de-jugadores-extranjeros-en-la-liga-bancomer-mx/), [ESPN 2017](https://espndeportes.espn.com/futbol/mexico/nota/_/id/3402974/julio-gomez-no-ve-una-diferencia-real-entre-las-reglas-10-8-y-9-9) |
| Superliga argentina | No argentino (no cuentan los que llevan 30 meses seguidos en el club) | 4 → 5 (ago. 2017) → 6 (2018); 5 en cada partido | plantilla | [Goal AR](https://www.goal.com/es-ar/noticias/cuantos-extranjeros-puede-tener-cada-equipo-de-la-superliga/cho0xrplber11v18degfp0ngi), [Infobae](https://www.infobae.com/deportes-2/2017/12/28/la-afa-confirmo-la-ampliacion-del-cupo-de-extranjeros/) |
| Brasileirão | No brasileño | 5 por convocatoria | convocatoria | [Lance](https://www.lance.com.br/lancepedia/limite-de-estrangeiros-no-brasileirao.html) |
| Primera chilena | No chileno | hasta 2015/16: 7 · desde 2016: 5 | plantilla | [En Cancha](https://www.encancha.cl/futbol-chileno/2016/7/1/colo-colo-afectado-por-nuevo-reglamento-de-los-cupos-extranjeros-1333/), [El Dínamo](https://www.eldinamo.cl/deportes/2018/12/07/clubes-chilenos-buscarian-regreso-de-7-extranjeros-y-torneos-cortos-con-playoffs/) |
| A-League | No australiano (en Wellington tampoco los neozelandeses) | 5 | plantilla | [SBS](https://www.sbs.com.au/sport/article/ffa-introduce-asian-import-quota/6nl8915ry) |
| Premier sudafricana | No sudafricano | 5 contratados | plantilla | [Soccer Laduma](https://www.soccerladuma.co.za/news/local/what-the-psls-rule-change-on-foreign-players-means-20170119) |
| Liga I rumana | Fuera de UE/EEE/Suiza | 3 (desde 2015/16) | plantilla | [Bursa 2015](https://www.bursa.ro/fotbal-si-bani-liga-1-a-inchis-portile-extracomunitarilor-89543629) |

**Sin cupo por nacionalidad** (solo canteranos / permisos de trabajo): Premier League, Championship, League One/Two, Bundesliga y 2. Bundesliga, Eredivisie, Liga portuguesa, Jupiler Pro League, Scottish Premiership.

**Sin cupo aplicado porque no encontré la norma oficial de esas temporadas:** Superliga griega, Ekstraklasa, Superliga danesa, Allsvenskan, Eliteserien, Super League suiza, Bundesliga austriaca, Liga checa, Prva HNL, Veikkausliiga, League of Ireland, Liga ucraniana, Liga colombiana, 3. Liga alemana.

**Brexit:** de 2014/15 a 2019/20 los británicos son comunitarios. A partir de 2021 (si la partida avanza tanto) pasan a extracomunitarios.

**Límite de los datos:** el CSV solo trae una nacionalidad por jugador, así que no se ven pasaportes dobles ni nacionalizaciones (p. ej. el Real Madrid de FIFA 20 sale con 11 extracomunitarios). Por eso la regla tolera el número de la plantilla inicial.
