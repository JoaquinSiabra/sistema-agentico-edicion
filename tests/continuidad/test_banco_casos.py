"""Banco de Continuidad sin base de datos ni API.

Que cada caso se construye sobre el texto del fragmento, que sus tramos
esperados citan el texto de forma única, que la puntuación clasifica los
fallos, y (S) que con las respuestas grabadas el informe se reproduce igual.
"""

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import pytest

from banco import (CON_CONTRADICCION, RAIZ, cargar_casos, construir_caso,
                   medir_buscador, motivo_fallo_buscador, obtener_respuesta, puntuar,
                   tabla_buscador, tramos)
from continuidad import Aviso, Contexto, Informe, combinar, validar
from medidas import CASOS_I_IV, CASOS_V_VI, MEDIDAS
from recuperar import Hecho
from tramos import intervalo, verso_del_parrafo

TEXTOS = RAIZ / "tests" / "fijos" / "textos"
CANTOS = {3: "iii", 4: "iv", 5: "v", 6: "vi"}
BANCO_I_IV, BANCO_V_VI = cargar_casos(CASOS_I_IV), cargar_casos(CASOS_V_VI)
CASOS = BANCO_I_IV + BANCO_V_VI    # los dos, sea cual sea la medida
GRABADAS = MEDIDAS["M0"].grabadas
por_caso = pytest.mark.parametrize("caso", CASOS, ids=[c["id"] for c in CASOS])


def texto(orden: int) -> str:
    return (TEXTOS / f"iliada_canto_{CANTOS[orden]}.txt").read_text(encoding="utf-8")


def test_el_banco_tiene_los_casos_de_la_especificacion():
    assert Counter(c["categoria"] for c in BANCO_I_IV) == {
        "sembrado": 12, "direccion": 4, "control": 6, "trampa": 5}
    assert Counter(c["categoria"] for c in BANCO_V_VI) == {
        "sembrado": 10, "direccion": 2, "control": 4, "trampa": 4}
    assert len({c["id"] for c in CASOS}) == len(CASOS)


def test_el_banco_nuevo_depende_tambien_de_los_cantos_anteriores():
    ordenes = [{t["orden"] for t in tramos(c)} for c in BANCO_V_VI if tramos(c)]
    assert sum(min(o) <= 4 for o in ordenes) >= 3
    assert sum(min(o) <= 2 for o in ordenes) >= 1


@por_caso
def test_la_direccion_esperada_es_la_de_sus_tramos(caso):
    _, char = construir_caso(caso, texto(caso["orden"]))
    for esperado in caso["esperado"]:
        for tramo in esperado["tramos"]:
            orden, inicio, _ = intervalo(tramo)
            anterior = (orden, inicio) < (caso["orden"], char)
            assert esperado["direccion"] == ("anterior" if anterior else "posterior"), tramo


@por_caso
def test_cada_caso_se_construye_sobre_su_fragmento(caso):
    fragmento = texto(caso["orden"])
    pasaje, char = construir_caso(caso, fragmento)
    verso = caso.get("tras_verso", caso.get("verso"))
    if "tras_verso" in caso:
        assert pasaje == caso["texto"]
        # Al final del párrafo de ese verso: justo antes del salto de línea.
        inicio = fragmento.rindex("\n", 0, char) + 1
        assert fragmento[inicio:].startswith(f"{verso} ")
        assert fragmento[char:char + 1] in ("\n", "")
    else:
        assert pasaje.startswith(f"{verso} ") and fragmento[char:].startswith(pasaje)
        assert char == 0 or fragmento[char - 1] == "\n"


def test_verso_inexistente():
    with pytest.raises(ValueError, match="9999"):
        construir_caso({"id": "X", "orden": 3, "verso": 9999}, texto(3))


@por_caso
def test_cada_cita_es_unica_y_su_verso_es_el_comienzo_de_su_parrafo(caso):
    for tramo in tramos(caso):
        intervalo(tramo)    # falla si la cita no aparece una sola vez o cruza dos frases
        assert verso_del_parrafo(tramo) == tramo["verso"], tramo


# --- Puntuación y clasificación de fallos -----------------------------------

def contexto_con(*hechos) -> Contexto:
    lista, omitidos = combinar({"entidad: Menelao": list(hechos)}, orden=4)
    return Contexto(obra="x", orden=4, char=0, hechos=lista,
                    candidatos={"entidad: Menelao": len(hechos)}, hechos_omitidos=omitidos)


def informe_con(*ids) -> Informe:
    return Informe(avisos=[Aviso("c", i, "t", "narrador", "estado", "contradiccion",
                                 "anterior", "e") for i in ids],
                   notas=[], descartados=[], hechos_omitidos=0)


S12 = next(c for c in CASOS if c["id"] == "S12")
CONTROL = next(c for c in CASOS if c["categoria"] == "control")
_, INICIO_S12, FIN_S12 = intervalo(tramos(S12)[0])


def en_s12(indice=30):
    """Un hecho que cubre el primer tramo de S12 (solapa con su frase)."""
    return Hecho(4, indice, "t", "m", "narrador_documental", None,
                 char_inicio=INICIO_S12 - 5, char_fin=INICIO_S12 + 1)


def fuera_de_s12(indice=1):
    return Hecho(4, indice, "t", "m", "narrador_documental", None,
                 char_inicio=FIN_S12, char_fin=FIN_S12 + 50)


def test_un_hecho_cubre_el_tramo_si_su_posicion_solapa_con_la_frase():
    sin_posicion = Hecho(4, 2, "t", "m", "narrador_documental", None)
    otro_canto = Hecho(3, 30, "t", "m", "narrador_documental", None,
                       char_inicio=INICIO_S12, char_fin=FIN_S12)
    ctx = contexto_con(en_s12(), fuera_de_s12(), sin_posicion, otro_canto)
    assert puntuar(S12, ctx, informe_con())["fallo"] == "agente"
    assert medir_buscador(S12, contexto_con(fuera_de_s12(), sin_posicion, otro_canto))[
        "llega"] is False


def test_detectado_si_algun_aviso_cita_un_hecho_esperado():
    r = puntuar(S12, contexto_con(en_s12()), informe_con(40030))
    assert r["detectado"] and r["gravedad_correcta"] and r["direccion_correcta"]


def test_fallo_del_agente_si_el_hecho_llego_y_no_lo_cito():
    r = puntuar(S12, contexto_con(en_s12()), informe_con())
    assert not r["detectado"] and r["fallo"] == "agente"


def test_fallo_del_buscador_si_el_hecho_no_llego():
    r = puntuar(S12, contexto_con(fuera_de_s12()), informe_con(40001))
    assert not r["detectado"] and r["fallo"] == "buscador"


def test_un_control_con_avisos_no_es_correcto():
    assert puntuar(CONTROL, contexto_con(), informe_con())["correcto"]
    assert not puntuar(CONTROL, contexto_con(), informe_con(30001))["correcto"]


def test_motivo_observable_de_cada_fallo_del_buscador():
    sin_nadie = Contexto(obra="x", orden=4, char=0, hechos=[], candidatos={}, hechos_omitidos=0)
    assert motivo_fallo_buscador("Y blandía la espada.", sin_nadie) == \
        "ninguna entidad detectada en el pasaje"
    assert "epíteto o una forma compartida" in motivo_fallo_buscador(
        "Llegó el domador de caballos.", sin_nadie)
    assert "revisar a mano" in motivo_fallo_buscador("Habló Menelao.", contexto_con())


# --- Respuestas grabadas del banco (S) ---------------------------------------

GRABADOS = sorted(GRABADAS.glob("*.json")) if GRABADAS.exists() else []
DE_TODAS = [r for m in MEDIDAS.values() for r in sorted(m.grabadas.glob("*.json"))]


@pytest.mark.skipif(not GRABADOS, reason=f"aún no hay respuestas grabadas en {GRABADAS}")
@pytest.mark.parametrize("ruta", DE_TODAS, ids=[f"{r.parent.name}/{r.stem}" for r in DE_TODAS])
def test_con_respuestas_grabadas_el_informe_se_reproduce_igual(ruta: Path):
    grabado = json.loads(ruta.read_text(encoding="utf-8"))
    contexto = Contexto.desde_dict(grabado["contexto"])
    informe = validar(grabado["respuesta"], contexto, grabado["pasaje"])
    assert json.loads(json.dumps(asdict(informe))) == grabado["informe"]


def test_las_categorias_con_contradiccion_esperan_hechos():
    for caso in CASOS:
        assert bool(tramos(caso)) == (caso["categoria"] in CON_CONTRADICCION)


# --- NOVELA_BANCO_SOLO_CAMBIADOS (cliente falso) ----------------------------

def grabado(caso_id: str) -> dict:
    return json.loads((GRABADAS / f"{caso_id}.json").read_text(encoding="utf-8"))


@pytest.mark.skipif(not GRABADOS, reason=f"aún no hay respuestas grabadas en {GRABADAS}")
def test_con_el_mismo_contexto_no_se_llama_a_la_api(api):
    cliente = api([])
    g = grabado(GRABADOS[0].stem)
    contexto = Contexto.desde_dict(g["contexto"])
    # Mismos hechos aunque cambie el orden o el puesto en la fusión.
    contexto.hechos = list(reversed(contexto.hechos))
    respuesta, llamada = obtener_respuesta(g["id"], contexto, g["pasaje"], solo_cambiados=True,
                                          grabadas=GRABADAS)
    assert (respuesta, llamada) == (g["respuesta"], False)
    assert cliente.peticiones == []


@pytest.mark.skipif(not GRABADOS, reason=f"aún no hay respuestas grabadas en {GRABADAS}")
def test_con_otro_contexto_o_sin_la_opcion_si_se_llama(api):
    nueva = {"avisos": [], "notas": []}
    cliente = api([json.dumps(nueva)] * 3)
    g = next(grabado(r.stem) for r in GRABADOS if grabado(r.stem)["contexto"]["hechos"])
    distinto = Contexto.desde_dict(g["contexto"])
    distinto.hechos = distinto.hechos[1:]
    assert obtener_respuesta(g["id"], distinto, g["pasaje"], solo_cambiados=True,
                                          grabadas=GRABADAS) == (nueva, True)
    igual = Contexto.desde_dict(g["contexto"])
    assert obtener_respuesta(g["id"], igual, g["pasaje"], solo_cambiados=False,
                                          grabadas=GRABADAS) == (nueva, True)
    # Un caso sin respuesta grabada también llama.
    assert obtener_respuesta("X99", igual, g["pasaje"], solo_cambiados=True,
                                          grabadas=GRABADAS) == (nueva, True)
    assert len(cliente.peticiones) == 3


# --- Informe del buscador ----------------------------------------------------

def test_medida_del_buscador_por_caso():
    hechos, _ = combinar({"entidad: Menelao": [fuera_de_s12(), en_s12()]}, orden=4)
    ctx = Contexto(obra="x", orden=4, char=0, hechos=hechos, candidatos={}, hechos_omitidos=0)
    assert medir_buscador(S12, ctx) == {"llega": True, "puesto": 2, "hechos": 2}
    assert medir_buscador(S12, contexto_con())["llega"] is False


def test_tabla_del_buscador_con_criterio():
    casos = [S12, CONTROL]
    medidas = {
        "actual": {"S12": {"llega": True, "puesto": 70, "hechos": 100},
                   CONTROL["id"]: {"llega": False, "puesto": None, "hechos": 90}},
        "híbrido": {"S12": {"llega": True, "puesto": 3, "hechos": 120},
                    CONTROL["id"]: {"llega": False, "puesto": None, "hechos": 110}},
        "híbrido-60": {"S12": {"llega": True, "puesto": 3, "hechos": 60},
                       CONTROL["id"]: {"llega": False, "puesto": None, "hechos": 60}},
    }
    tabla = tabla_buscador(medidas, casos)
    assert "#70 / 100 h" in tabla and "#3 / 60 h" in tabla
    assert "cobertura" in tabla and "1/1" in tabla
    assert "-> CUMPLE" in tabla
    medidas["híbrido"]["S12"]["puesto"] = 61
    assert "-> no cumple" in tabla_buscador(medidas, casos)

