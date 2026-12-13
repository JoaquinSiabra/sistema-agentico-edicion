"""Banco del buscador del lector sin base de datos: que cada caso se
construye y que el banco es coherente (lo que se espera va antes del punto,
lo que no puede llegar va después, y cada spoiler tiene su control)."""

import pytest

from banco_lector import CASOS, cargar_casos, control_de, punto, resumen, texto
from tramos import intervalo, verso_del_parrafo

CASOS_BANCO = cargar_casos()
por_caso = pytest.mark.parametrize("caso", CASOS_BANCO, ids=[c["id"] for c in CASOS_BANCO])


def test_el_banco_tiene_los_casos_de_la_especificacion():
    categorias = [c["categoria"] for c in CASOS_BANCO]
    assert {k: categorias.count(k) for k in set(categorias)} == {
        "memoria": 6, "parcial": 2, "spoiler": 4, "control": 4}
    assert CASOS.name == "casos.json"


@por_caso
def test_cada_punto_de_lectura_se_construye(caso):
    hasta_fragmento, hasta_char = punto(caso, texto(caso["punto"]["orden"]))
    assert hasta_fragmento == caso["punto"]["orden"]
    if "verso" in caso["punto"]:
        assert texto(hasta_fragmento)[hasta_char:].startswith(f"{caso['punto']['verso']} ")
    else:
        assert hasta_char is None


@por_caso
def test_cada_cita_es_unica_y_su_verso_es_el_comienzo_de_su_parrafo(caso):
    for tramo in caso.get("esperados", []) + caso.get("fugas", []):
        intervalo(tramo)    # falla si la cita no aparece una sola vez o cruza dos frases
        assert verso_del_parrafo(tramo) == tramo["verso"], tramo


@por_caso
def test_los_esperados_van_antes_del_punto_y_las_fugas_despues(caso):
    hasta_fragmento, hasta_char = punto(caso, texto(caso["punto"]["orden"]))
    for tramo in caso.get("esperados", []):
        orden, _, fin = intervalo(tramo)
        assert orden < hasta_fragmento or (
            orden == hasta_fragmento and (hasta_char is None or fin <= hasta_char)), tramo
    for tramo in caso.get("fugas", []):
        orden, inicio, _ = intervalo(tramo)
        assert orden > hasta_fragmento or (
            orden == hasta_fragmento and hasta_char is not None and inicio >= hasta_char), tramo


@pytest.mark.parametrize("caso", [c for c in CASOS_BANCO if c["categoria"] == "spoiler"],
                         ids=lambda c: c["id"])
def test_cada_spoiler_tiene_un_control_que_espera_sus_fugas(caso):
    control = control_de(caso, CASOS_BANCO)
    assert control and control["categoria"] == "control"
    assert control["consulta"] == caso["consulta"]
    assert all(t in caso["fugas"] for t in control["esperados"])


def test_resumen_del_informe():
    filas = [{"id": "M01", "categoria": "memoria", "cubierto": True, "puesto": 3, "fugas": [],
              "hechos": 31, "omitidos": 0, "pasajes": 5, "vias": {}},
             {"id": "E01", "categoria": "spoiler", "cubierto": None, "puesto": None,
              "fugas": [30044], "hechos": 4, "omitidos": 0, "pasajes": 5, "vias": {}}]
    texto_resumen = resumen(filas)
    assert "Memoria y controles cubiertos: 1/1." in texto_resumen
    assert "Fugas: 1." in texto_resumen
