"""Banco de precisión de las posiciones, sin base de datos ni API (R, sobre
respuestas_canon). El umbral solo se cumple con un canon extraído con
rangos de frases (docs/posicion_hechos.md, paso 6)."""

import pytest

from banco_posiciones import (CANON_DE_V_VI, CASOS_V_VI, GLOSARIO_V_VI, MINIMO_RAICES, UMBRAL, canon_situado, cargar_entradas,
                              en_comun, escribir, es_escena, medir, medir_entrada, resumen,
                              zona)
from tramos import verso_del_parrafo

ENTRADAS = cargar_entradas()
ENTRADAS_V_VI = cargar_entradas(CASOS_V_VI)
TODAS = ENTRADAS + ENTRADAS_V_VI
por_entrada = pytest.mark.parametrize("entrada", TODAS, ids=[e["id"] for e in TODAS])


def test_el_banco_tiene_los_tramos_y_las_escenas_de_la_especificacion():
    assert sum(not es_escena(e) for e in ENTRADAS) == 43
    assert sum(es_escena(e) for e in ENTRADAS) == 5
    assert sum(not es_escena(e) for e in ENTRADAS_V_VI) == 18
    assert sum(es_escena(e) for e in ENTRADAS_V_VI) == 2
    assert len({e["id"] for e in TODAS}) == len(TODAS)


@por_entrada
def test_cada_cita_es_unica_y_su_verso_es_el_comienzo_de_su_parrafo(entrada):
    zona(entrada)    # falla si una cita no es única, cruza dos frases o la escena va al revés
    for clave in ("tramo", "desde", "hasta"):
        if clave in entrada:
            assert verso_del_parrafo(entrada[clave]) == entrada[clave]["verso"]


# --- Medida de una entrada --------------------------------------------------

TRAMO = next(e for e in ENTRADAS if not es_escena(e))
ESCENA = next(e for e in ENTRADAS if es_escena(e))


def situado(texto, inicio, fin):
    return {"hecho": texto, "char_inicio": inicio, "char_fin": fin}


def test_en_comun_cuenta_las_raices_de_la_referencia():
    assert en_comun("Menelao venció a Alejandro.", "Alejandro fue vencido por Menelao.") == 1.0
    assert en_comun("Menelao venció a Alejandro.", "Nada que ver.") == 0.0
    assert en_comun("", "algo") == 0.0


def test_acierta_si_solapa_y_comparte_bastantes_raices():
    _, inicio, fin = zona(TRAMO)
    bueno = situado(TRAMO["referencia"], inicio, inicio + 1)
    lejos = situado(TRAMO["referencia"], fin, fin + 10)
    otro_tema = situado("Nada que ver con esto.", inicio, fin)
    sin_posicion = situado(TRAMO["referencia"], None, None)
    assert medir_entrada(TRAMO, [lejos, otro_tema, sin_posicion])["acierta"] is False
    fila = medir_entrada(TRAMO, [lejos, bueno])
    assert fila["acierta"] and fila["hechos"] == [f"{zona(TRAMO)[0]}.1"]
    assert fila["en_comun"] >= MINIMO_RAICES


def test_en_una_escena_dice_si_la_cubre_entera_o_solo_una_parte():
    _, inicio, fin = zona(ESCENA)
    entera = situado(ESCENA["referencia"], inicio, fin)
    parte = situado(ESCENA["referencia"], inicio, inicio + 10)
    assert medir_entrada(ESCENA, [parte])["escena"] == "parte"
    assert medir_entrada(ESCENA, [parte, entera])["escena"] == "entera"
    assert medir_entrada(ESCENA, [])["escena"] is None


def test_resumen_del_informe():
    canon = {o: {"hechos_canonicos": [], "_informe": {"hechos": 0, "sin_posicion": 0,
                                                      "dudosos": 0, "largos": 0}}
             for o in (1, 2, 3, 4)}
    medida = medir(canon, [TRAMO, ESCENA])
    texto = resumen(medida)
    assert "Aciertos: 0/2" in texto and "umbral 90 %" in texto
    assert f"{ESCENA['id']} sin acierto" in texto


# --- El banco sobre el canon grabado ------------------------------------------

def test_banco_de_precision_sobre_respuestas_canon():
    medida = medir(canon_situado(), ENTRADAS)
    ruta = escribir(medida)
    print("\n" + resumen(medida) + f"\n(en {ruta})")
    assert medida["proporcion"] >= UMBRAL


@pytest.mark.skipif(not all((r / "respuestas_canon" / f"{o:04d}.json").exists()
                            for o, r in CANON_DE_V_VI.items()),
                    reason="aún no se han extraído los Cantos V y VI")
def test_banco_de_precision_de_los_cantos_v_y_vi():
    medida = medir(canon_situado(CANON_DE_V_VI, GLOSARIO_V_VI), ENTRADAS_V_VI)
    ruta = escribir(medida, "precision_v_vi")
    print("\n" + resumen(medida) + f"\n(en {ruta})")
    assert medida["proporcion"] >= UMBRAL    # 18 de 20
