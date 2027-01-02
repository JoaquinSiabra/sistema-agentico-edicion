"""reunir_contexto contra la base de datos de prueba (Cantos I-IV).

Detección de entidades, dirección de los hechos, mismo criterio que
recuperar.hechos_hasta y, sin modelo ni coste, la cobertura del contexto
en el banco: en cada caso con contradicción, ¿llegó algún hecho esperado,
y por qué vía? La cobertura es informativa (sin umbral en v1): se escribe
en .cache/continuidad/cobertura.json y se imprime (ver con -s).

Buscador híbrido (docs/buscador_hibrido.md): las vías de entorno y léxica
sobre S11, y el informe del buscador que compara combinaciones de vías y
tope (.cache/continuidad/buscador.txt).
"""

import pytest

from banco import (CON_CONTRADICCION, COMBINACIONES, OBRA, SALIDA, cargar_casos, cobertura,
                   construir_caso, escribir, medir_buscador, obra_del_banco,
                   resumen_cobertura, tabla_buscador, tramos)
from continuidad import reunir_contexto, texto_fragmento
from medidas import MEDIDA
from recuperar import hechos_hasta
from tramos import cubre_alguno

pytestmark = pytest.mark.db

# Pruebas del código, no de una medida: dependen de casos del banco de los
# Cantos I-IV o de lo que solo hay cargado en M0.
solo_m0 = pytest.mark.skipif(MEDIDA.nombre != "M0", reason="solo con la medida M0")


@pytest.fixture(scope="module", autouse=True)
def obra_cargada(bd, modelo, tmp_path_factory):
    with obra_del_banco(bd, modelo, tmp_path_factory.mktemp("continuidad") / "exports"):
        yield


def contexto(cur, pasaje, orden=4, char=0, **opciones):
    return reunir_contexto(cur, OBRA, pasaje, orden, char, **opciones)


def caso(identificador):
    return next(c for c in cargar_casos() if c["id"] == identificador)


def del_tramo(hechos, identificador):
    """Los hechos que cubren algún tramo esperado del caso del banco:
    S04, Cástor y Pólux ya muertos (3·243); S11, la espada rota (3·355);
    S12, Macaón cura a Menelao (4·207)."""
    return [h for h in hechos if cubre_alguno(h, tramos(caso(identificador)))]


@solo_m0
def test_epiteto_o_forma_compartida_no_trae_entidades(cur):
    ctx = contexto(cur, "Llegó el domador de caballos, valiente en la pelea.", vias=("entidades",))
    assert ctx.candidatos == {} and ctx.hechos == []
    control = contexto(cur, "Llegó Cástor.")
    assert "entidad: Cástor" in control.candidatos
    assert del_tramo(control.hechos, "S04")     # Cástor y Pólux ya estaban muertos


@solo_m0
def test_el_contexto_incluye_hechos_posteriores_con_su_direccion(cur):
    # Desde el Canto III: Macaón sale en el catálogo del II y cura a
    # Menelao en el IV.
    macaon = contexto(cur, "Llegó Macaón.", orden=3).hechos
    assert {h.direccion for h in del_tramo(macaon, "S12")} == {"posterior"}
    assert {h.direccion for h in macaon if h.orden_fragmento < 3} == {"anterior"}
    castor_en_iv = del_tramo(contexto(cur, "Cástor.", orden=4).hechos, "S04")
    castor_en_iii = del_tramo(contexto(cur, "Cástor.", orden=3).hechos, "S04")
    assert castor_en_iv and {h.direccion for h in castor_en_iv} == {"anterior"}
    # Mismo canto, punto al comienzo (char 0): el hecho va después.
    assert castor_en_iii and {h.direccion for h in castor_en_iii} == {"posterior"}


@solo_m0
def test_entre_fragmentos_la_direccion_es_correcta(cur):
    for orden in (1, 2, 3, 4):
        for h in contexto(cur, "Menelao y Agamenón.", orden=orden).hechos:
            # Mismo fragmento con el punto en el char 0: todo hecho situado va
            # después; sin posición, lo decide el modelo.
            esperada = ("anterior" if h.orden_fragmento < orden else
                        "posterior" if h.orden_fragmento > orden or h.char_inicio is not None
                        else "mismo_fragmento")
            assert h.direccion == esperada


@solo_m0
def test_mismo_criterio_que_hechos_hasta_sin_limite_de_posicion(cur):
    ctx = contexto(cur, "Pándaro hirió al rey de hombres Agamenón.", tope=10**6,
                   vias=("entidades",))
    assert set(ctx.candidatos) == {"entidad: Agamenón", "entidad: Pándaro"}
    for origen, n in ctx.candidatos.items():
        termino = origen.removeprefix("entidad: ")
        esperados = {h.orden_fragmento * 10000 + h.orden_en_fragmento
                     for h in hechos_hasta(cur, OBRA, 4, entidad=termino)}
        assert {h.id for h in ctx.hechos if origen in h.origen} == esperados
        assert n == len(esperados)


@solo_m0
def test_cada_hecho_indica_por_que_via_llego(cur):
    ctx = contexto(cur, "Menelao, Helena y los aqueos.")
    assert ctx.hechos
    assert all(h.origen and all(o in ctx.candidatos for o in h.origen) for h in ctx.hechos)


@solo_m0
def test_el_tope_omite_y_lo_informa(cur):
    ctx = contexto(cur, "Los aqueos y los troyanos.", tope=20)
    assert len(ctx.hechos) == 20 and ctx.hechos_omitidos > 0


@solo_m0
def test_pasajes_parecidos_de_toda_la_obra_y_entorno(cur, modelo):
    texto = texto_fragmento(cur, OBRA, 1)
    ctx = contexto(cur, "Pándaro dispara una flecha contra Menelao y rompe los juramentos.",
                   orden=1, char=3000, modelo_embeddings=modelo)
    assert len(ctx.pasajes) == 5
    assert any(p.orden_fragmento == 4 for p in ctx.pasajes)     # posterior al punto
    assert ctx.entorno_antes == texto[1500:3000] and ctx.entorno_despues == texto[3000:4500]


@solo_m0
def test_posicion_fuera_del_fragmento(cur):
    with pytest.raises(ValueError):
        contexto(cur, "Menelao.", orden=9)
    with pytest.raises(ValueError):
        contexto(cur, "Menelao.", orden=4, char=10**7)


def test_cobertura_del_contexto_en_el_banco(cur):
    filas = []
    for caso in cargar_casos():
        if caso["categoria"] not in CON_CONTRADICCION:
            continue
        pasaje, char = construir_caso(caso, texto_fragmento(cur, OBRA, caso["orden"]))
        filas.append(cobertura(caso, pasaje, contexto(cur, pasaje, caso["orden"], char)))
    ruta = escribir("cobertura.json", filas)
    print("\n" + resumen_cobertura(filas) + f"\n(detalle en {ruta})")
    assert len(filas) == sum(c["categoria"] in CON_CONTRADICCION for c in cargar_casos())
    assert all(f["llegaron"] or f["motivo"] for f in filas)


# --- Buscador híbrido ---------------------------------------------------------

def contexto_del_caso(cur, c, **opciones):
    pasaje, char = construir_caso(c, texto_fragmento(cur, OBRA, c["orden"]))
    return contexto(cur, pasaje, c["orden"], char, **opciones)


@solo_m0
def test_la_via_lexica_encuentra_la_espada_rota_para_s11(cur):
    ctx = contexto_del_caso(cur, caso("S11"), vias=("lexica",))
    espada = del_tramo(ctx.hechos, "S11")
    assert espada and all(h.origen == ["lexica"] for h in espada)
    assert 0 < ctx.candidatos["lexica"] <= 30


@solo_m0
def test_la_via_de_entorno_detecta_a_menelao_para_s11(cur):
    ctx = contexto_del_caso(cur, caso("S11"), vias=("entidades", "entorno"))
    assert "entorno: Menelao" in ctx.candidatos
    # El pasaje no nombra a nadie: el sujeto está en el párrafo anterior.
    assert not [o for o in ctx.candidatos if o.startswith("entidad: ")]
    assert del_tramo(ctx.hechos, "S11")


@solo_m0
def test_la_via_de_entorno_no_repite_lo_que_nombra_el_pasaje(cur):
    ctx = contexto_del_caso(cur, caso("S02"), vias=("entidades", "entorno"))
    assert "entidad: Menelao" in ctx.candidatos and "entorno: Menelao" not in ctx.candidatos


@solo_m0
def test_un_pasaje_solo_de_palabras_vacias_no_trae_hechos_lexicos(cur):
    ctx = contexto(cur, "y de la que en el", vias=("lexica",))
    assert ctx.hechos == []


def test_informe_del_buscador(cur):
    casos = cargar_casos()
    medidas = {nombre: {} for nombre in COMBINACIONES}
    for c in casos:
        for nombre, (vias, tope) in COMBINACIONES.items():
            medidas[nombre][c["id"]] = medir_buscador(
                c, contexto_del_caso(cur, c, vias=vias, tope=tope))
    escribir("buscador.json", medidas)
    tabla = tabla_buscador(medidas, casos)
    (SALIDA / "buscador.txt").write_text(tabla + "\n", encoding="utf-8")
    print("\n" + tabla + f"\n(en {SALIDA / 'buscador.txt'})")
    assert all(len(m) == len(casos) for m in medidas.values())
    if MEDIDA.nombre == "M0":
        # La combinación actual reproduce la medida del banco (15/16, falla S11).
        con = [c for c in casos if c["categoria"] in CON_CONTRADICCION]
        assert [c["id"] for c in con if not medidas["actual"][c["id"]]["llega"]] == ["S11"]

