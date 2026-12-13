"""Buscadores con la posición de los hechos (docs/posicion_hechos.md), sobre
los Cantos I-IV con posiciones inventadas (almacen_prueba.con_posiciones_inventadas):
el hecho i de cada canto ocupa los caracteres 10·i a 10·i+7 y uno de cada
cinco es dudoso."""

import pytest

from almacen_prueba import (FIJOS, FIJOS_III_IV, con_posiciones_inventadas, exports_de_prueba,
                            obra_aparte)
from continuidad import reunir_contexto
from recuperar import consultar, hechos_hasta

pytestmark = pytest.mark.db

OBRA = "iliada_posiciones"


@pytest.fixture(scope="module")
def con(bd, modelo, tmp_path_factory):
    exports = exports_de_prueba(tmp_path_factory.mktemp("posiciones") / "exports",
                                glosario=FIJOS_III_IV, canon_de={
                                    1: FIJOS, 2: FIJOS, 3: FIJOS_III_IV, 4: FIJOS_III_IV})
    with obra_aparte(bd, modelo, OBRA, con_posiciones_inventadas(exports)) as conexion:
        yield conexion


@pytest.fixture
def cur(con):
    with con.cursor() as cursor:
        yield cursor
    con.rollback()


def test_direccion_dentro_del_mismo_fragmento(cur):
    # char 303: el hecho 30 (300-307) lo abarca.
    ctx = reunir_contexto(cur, OBRA, "Menelao y Agamenón. Los aqueos y los troyanos.", 4, 303,
                          tope=10**6)
    del_cuarto = {h.id % 10000: h.direccion for h in ctx.hechos if h.orden_fragmento == 4}
    assert {"anterior", "posterior"} <= set(del_cuarto.values())
    for i, d in del_cuarto.items():
        assert d == ("anterior" if i < 30 else "solapa" if i == 30 else "posterior")
    assert all(h.direccion == "anterior" for h in ctx.hechos if h.orden_fragmento < 4)


@pytest.mark.parametrize("char", [0, 155, 303])
def test_el_lector_a_mitad_de_fragmento_no_devuelve_nada_posterior_ni_dudoso(cur, char):
    for hechos in (hechos_hasta(cur, OBRA, 3, char),
                   consultar(cur, OBRA, "¿Qué pasó con Menelao y Alejandro?", 3, char,
                             tope=10**6).hechos):
        del_tercero = [h for h in hechos if h.orden_fragmento == 3]
        assert all(h.orden_fragmento <= 3 for h in hechos)
        assert all(h.char_fin <= char and not h.posicion_dudosa for h in del_tercero)
    # Y sí llegan los ya leídos del canto en curso.
    esperados = {i for i in range(char // 10) if i % 5 and 10 * i + 7 <= char}
    assert {h.orden_en_fragmento for h in hechos_hasta(cur, OBRA, 3, char)
            if h.orden_fragmento == 3} == esperados
