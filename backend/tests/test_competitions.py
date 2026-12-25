"""Catálogo de competiciones: nombres oficiales por temporada y validación del cierre.

Ejecutar desde la raíz del proyecto:  python -m backend.tests.test_competitions   (o con pytest)
"""
from backend.app import competitions as c


def test_nombres_por_temporada() -> None:
    assert c.official_league("Spain Primera Division", 2015) == "Liga BBVA"
    assert c.official_league("Spain Primera Division", 2016) == "LaLiga Santander"
    assert c.official_league("Russian Premier League", 2016) == "Liga Premier de Rusia"
    assert c.official_league("Norwegian Eliteserien", 2015) == "Tippeligaen"
    eng = c.catalog("English Premier League", 2015)
    assert [x["name"] for x in eng["cups"]] == ["FA Cup", "Football League Cup", "FA Community Shield"]
    assert "EFL Cup" in [x["name"] for x in c.catalog("English Premier League", 2017)["cups"]]
    # La Conference League solo existe desde 2021/22.
    assert "UEFA Europa Conference League" not in [x["name"] for x in c.catalog("French Ligue 1", 2020)["continental"]]
    assert "UEFA Europa Conference League" in [x["name"] for x in c.catalog("French Ligue 1", 2021)["continental"]]
    # La Coupe de la Ligue desapareció tras 2019/20.
    assert "Coupe de la Ligue" not in [x["name"] for x in c.catalog("French Ligue 1", 2020)["cups"]]
    # Fuera de Europa: competiciones de su confederación.
    assert c.catalog("Argentina Primera División", 2018)["continental"][0]["name"] == "Copa Libertadores"
    # País sin catálogo: copa genérica con nombre editable.
    gen = c.catalog("Rest of World", 2016)
    assert gen["generic"] and gen["cups"][0]["id"] == "copa_nacional"
    # «Rest of World» en FIFA 20: el país sale de la historia del club.
    piraeus = c.catalog("Rest of World", 2019, country_of_club="greece")
    assert not piraeus["generic"] and piraeus["cups"][0]["id"] == "copa_grecia"


def test_limpieza_del_cierre() -> None:
    cat = c.catalog("Russian Premier League", 2017)
    got = c.clean_results([
        {"id": "copa_rusia", "result": "Semifinal"},
        {"id": "copa_rusia", "result": "Final"},          # repetida: se ignora
        {"id": "uel", "result": "Inventada"},             # ronda que no existe
        {"id": "falsa", "result": "Final"},               # competición que no es de su país
        {"id": "supercopa_rusia", "result": ""},          # no participó
    ], cat)
    assert got == [{"id": "copa_rusia", "name": "Copa de Rusia", "kind": "cup", "result": "Semifinal"}]
    assert c.is_good(got[0]) and c.result_text(got[0]) == "Copa de Rusia: eliminado en semifinal"
    gen = c.catalog(None, 2016)
    assert c.clean_results([{"id": "copa_nacional", "name": "Copa de Gales", "result": "Campeón"}], gen)[0]["name"] == "Copa de Gales"


if __name__ == "__main__":
    test_nombres_por_temporada()
    test_limpieza_del_cierre()
    print("OK: catálogo de competiciones")
