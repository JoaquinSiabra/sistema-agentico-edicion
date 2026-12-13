"""Agente de Continuidad (continuidad.py) sin base de datos ni API.

Lo determinista del agente: detección de entidades, unión de las vías con
su origen y el tope, el prompt y la validación de lo que devuelve el
modelo. La llamada al modelo va con el ClienteFalso de conftest.py.
"""

import json
from pathlib import Path

import pytest

import buscador
import calibrar_glosario
import continuidad
from continuidad import (Contexto, combinar, construir_prompt, consulta_lexica,
                         consultar_modelo, detectar_entidades, fusionar,
                         ordenar_por_cercania, parrafo_anterior, validar)
from recuperar import Hecho, Pasaje

RAIZ = Path(__file__).resolve().parents[1]
FIJOS = RAIZ / "tests" / "fijos" / "iliada_cantos_iii_iv"


def glosario_tras_canto_iv() -> list[dict]:
    return [e for nombre in ("personajes_obra.json", "lugares_obra.json", "glosario_obra.json")
            for e in json.loads((FIJOS / nombre).read_text(encoding="utf-8"))]


def hecho(orden, indice, texto="Un hecho.", tipo="narrador_documental", quien=None):
    return Hecho(orden, indice, texto, "en algún momento", tipo, quien)


PASAJE = "Menelao,   caro á Marte, arremetió el primero contra los teucros."


def contexto(orden=4) -> Contexto:
    """Tres hechos: uno anterior del narrador, uno del mismo fragmento del
    narrador y uno posterior que afirma un personaje."""
    hechos, omitidos = combinar({"entidad: Menelao": [
        hecho(3, 44, "Menelao venció a Alejandro."),
        hecho(4, 30, "Macaón arrancó la flecha del cinturón de Menelao."),
        hecho(5, 2, "Menelao ha muerto.", "afirmacion_interesada", "Héctor"),
    ]}, orden)
    return Contexto(obra="iliada", orden=orden, char=100, hechos=hechos,
                    candidatos={"entidad: Menelao": 3}, hechos_omitidos=omitidos,
                    pasajes=[Pasaje(3, 7, 0, 50, "Texto de un pasaje parecido.", 0.9)],
                    entorno_antes="…lo que hay antes.", entorno_despues="Lo que hay después…")


def aviso(**cambios) -> dict:
    return {"cita": "arremetió el primero", "hecho": 30044, "tipo": "estado",
            "gravedad": "contradiccion", "direccion": "anterior",
            "explicacion": "No cuadra.", **cambios}


# --- Entidades del pasaje ----------------------------------------------------

ENTIDADES = [
    {"termino": "Agamenón", "alias": ["Atrida Agamenón"], "variantes": ["rey de hombres"]},
    {"termino": "Ida", "alias": [], "variantes": []},
    {"termino": "Cástor", "alias": [], "variantes": [], "epitetos": ["domador de caballos"]},
]


@pytest.mark.parametrize("pasaje", [
    "Habló Agamenón.", "habló agamenón.", "Lo dijo el Atrida Agamenón.",
    "Llegó el REY DE HOMBRES con su lanza.",
])
def test_entidad_por_termino_alias_o_variante_sin_mayusculas(pasaje):
    assert detectar_entidades(pasaje, ENTIDADES) == ["Agamenón"]


def test_entidad_solo_como_palabra_completa():
    assert detectar_entidades("Idomeneo y los idos.", ENTIDADES) == []
    assert detectar_entidades("Bajaron del Ida.", ENTIDADES) == ["Ida"]   # control


def test_variante_de_la_obra():
    assert detectar_entidades("Llegaron los teucros.", glosario_tras_canto_iv()) == ["troyanos"]


def test_epiteto_o_forma_compartida_no_trae_entidades():
    glosario = glosario_tras_canto_iv()
    # «domador de caballos» es epíteto de Cástor; «valiente en la pelea» y
    # «famoso por su lanza», formas compartidas ya retiradas de los alias.
    pasaje = "Llegó el domador de caballos, valiente en la pelea, famoso por su lanza."
    assert detectar_entidades(pasaje, glosario) == []
    assert detectar_entidades(pasaje, ENTIDADES) == []
    assert detectar_entidades("Llegó Cástor.", glosario) == ["Cástor"]     # control


# --- Combinación de vías, origen y tope -------------------------------------

def test_cada_hecho_indica_por_que_via_llego():
    comun = hecho(3, 1)
    hechos, _ = combinar({"entidad: Helena": [comun, hecho(3, 2)],
                          "entidad: Menelao": [comun]}, orden=4)
    assert {h.id: h.origen for h in hechos} == {
        30001: ["entidad: Helena", "entidad: Menelao"],
        30002: ["entidad: Helena"],
    }


def test_direccion_respecto_al_punto_de_insercion():
    hechos, _ = combinar({"entidad: X": [hecho(3, 1), hecho(4, 1), hecho(5, 1)]}, orden=4)
    assert [h.direccion for h in hechos] == ["anterior", "mismo_fragmento", "posterior"]


def situado(indice, inicio, fin, dudosa=False):
    return Hecho(4, indice, f"hecho {indice}", "m", "narrador_documental", None,
                 char_inicio=inicio, char_fin=fin, posicion_dudosa=dudosa)


def test_en_el_mismo_fragmento_la_posicion_fija_la_direccion():
    lista = [situado(1, 0, 100), situado(2, 100, 200), situado(3, 150, 300),
             situado(4, 400, 500), situado(5, None, None)]
    hechos, _ = combinar({"entidad: X": lista}, orden=4, char=200)
    assert [h.direccion for h in hechos] == [
        "anterior", "anterior", "solapa", "posterior", "mismo_fragmento"]
    assert (hechos[0].char_inicio, hechos[0].char_fin) == (0, 100)
    # Sin punto en caracteres no hay con qué comparar.
    sin_char, _ = combinar({"entidad: X": lista}, orden=4)
    assert {h.direccion for h in sin_char} == {"mismo_fragmento"}


def test_con_mas_hechos_que_el_tope_se_omiten_los_peor_situados_y_se_informa():
    # Los de una entidad general («aqueos») al fondo de su lista puntúan
    # poco: entran antes los primeros de cada lista.
    especifica = [hecho(3, i) for i in range(3)]
    general = [hecho(4, i) for i in range(10)]
    hechos, omitidos = combinar({"entidad: aqueos": general,
                                 "entidad: Macaón": especifica}, orden=4, tope=5)
    ids = [h.id for h in hechos]
    assert len(ids) == 5 and omitidos == 8
    assert not {40003, 40004, 40009} & set(ids)        # el fondo de la general, fuera
    ctx = Contexto(obra="iliada", orden=4, char=0, hechos=hechos, candidatos={},
                   hechos_omitidos=omitidos)
    assert validar({}, ctx, "").hechos_omitidos == 8   # y el informe lo dice


@pytest.mark.parametrize("tope", [-1, -60])
def test_un_tope_negativo_es_un_error(tope):
    with pytest.raises(ValueError, match="negativo"):
        combinar({"entidad: X": [hecho(3, i) for i in range(5)]}, orden=4, tope=tope)


def test_sin_pasar_el_tope_no_se_omite_nada():
    hechos, omitidos = combinar({"entidad: X": [hecho(3, i) for i in range(5)]}, orden=4, tope=5)
    assert len(hechos) == 5 and omitidos == 0


def test_via_desconocida():
    with pytest.raises(ValueError, match="Vías desconocidas"):
        continuidad.reunir_contexto(None, "iliada", "", 1, 0, vias=("semantica",))


# --- Buscador híbrido: fusión por rango recíproco ---------------------------

def test_rrf_un_hecho_en_varias_listas_puntua_mas():
    comun = hecho(3, 9)
    ranking = fusionar({"entidad: aqueos": [hecho(4, 1), hecho(4, 2), comun],
                        "lexica": [hecho(2, 5), comun]})
    assert ranking[0] == 30009
    # 1/(60+1) por el primer puesto de cada lista; el común suma dos.
    hechos, _ = combinar({"a": [hecho(4, 1), comun], "b": [comun]}, orden=4)
    assert {h.id: h.puesto for h in hechos} == {30009: 1, 40001: 2}


def test_rrf_a_igual_puntuacion_en_orden_de_lectura():
    assert fusionar({"a": [hecho(4, 1)], "b": [hecho(3, 1)]}) == [30001, 40001]


def test_el_tope_se_aplica_despues_de_fusionar():
    # El último de una lista larga entra porque otra vía también lo trae;
    # sin la fusión, el tope lo dejaría fuera.
    general = [hecho(4, i) for i in range(20)]
    hechos, omitidos = combinar({"entidad: aqueos": general,
                                 "lexica": [hecho(4, 19)]}, orden=4, tope=3)
    assert [h.id for h in hechos] == [40000, 40001, 40019]
    assert omitidos == 17


def test_el_contexto_sale_en_orden_de_lectura():
    hechos, _ = combinar({"lexica": [hecho(5, 1), hecho(2, 7), hecho(4, 3)]}, orden=4)
    assert [h.id for h in hechos] == [20007, 40003, 50001]
    assert [h.puesto for h in hechos] == [2, 3, 1]


def test_las_listas_de_entidades_se_ordenan_por_cercania_al_punto_de_insercion():
    hechos = [hecho(2, 9), hecho(3, 5), hecho(4, 70), hecho(5, 0), hecho(4, 1)]
    assert [continuidad.posicion_global(h) for h in ordenar_por_cercania(hechos, 4)] == [
        40001, 40070, 30005, 50000, 20009]


# --- Buscador híbrido: vía de entorno ---------------------------------------

TEXTO = ("CANTO III\n\n1 Avanzaban los teucros.\n\n"
         "449 El Atrida buscaba a Alejandro. Menelao, caro á Marte, no lo halló.\n"
         "  \n456 Dijo Agamenón: «¡Oíd!»\n")


@pytest.mark.parametrize("punto, esperado", [
    # Al final de un párrafo (casos tras_verso): ese mismo párrafo.
    (TEXTO.index("\n  \n456"), "449 El Atrida buscaba a Alejandro. Menelao, caro á Marte, "
                                "no lo halló."),
    # Al comienzo de un párrafo (casos de solo verso): el de antes.
    (TEXTO.index("456"), "449 El Atrida buscaba a Alejandro. Menelao, caro á Marte, "
                         "no lo halló."),
    # A mitad de párrafo: lo ya escrito de ese párrafo.
    (TEXTO.index(" no lo halló"), "449 El Atrida buscaba a Alejandro. Menelao, caro á Marte,"),
    # Al principio del fragmento: nada.
    (0, ""),
    (TEXTO.index("1 Avanzaban"), "CANTO III"),
])
def test_parrafo_anterior_al_punto_de_insercion(punto, esperado):
    assert parrafo_anterior(TEXTO, punto) == esperado


def test_parrafo_anterior_sin_lineas_en_blanco():
    texto = "a" * 2000 + "\n" + "b" * 2000
    assert parrafo_anterior(texto, len(texto)) == texto[-continuidad.CARACTERES_ENTORNO:]
    assert parrafo_anterior("Una sola línea.", 15) == "Una sola línea."


def test_la_via_de_entorno_no_repite_entidades_del_pasaje(monkeypatch):
    # Las vías viven en buscador.py: es ahí donde buscan estas funciones.
    monkeypatch.setattr(buscador, "entidades_de_obra", lambda cur, obra: ENTIDADES)
    monkeypatch.setattr(buscador, "hechos_de_entidad",
                        lambda cur, obra, t, hasta=None: [hecho(3, len(t))])
    texto = "Habló Agamenón en el Ida.\n\n"
    via = continuidad.via_entorno(None, "iliada", "Y Agamenón calló.", 3, texto, len(texto))
    assert list(via) == ["entorno: Ida"]
    assert continuidad.via_entorno(None, "iliada", "Agamenón, en el Ida.", 3, texto,
                                   len(texto)) == {}


# --- Buscador híbrido: vía léxica -------------------------------------------

class CursorFalso:
    def __init__(self):
        self.consultas = []

    def execute(self, sql, params):
        self.consultas.append((sql, params))

    def fetchall(self):
        return [(3, 45, "La espada se rompió.", "verso 361", "narrador_documental", None)]


def test_consulta_lexica_con_las_palabras_del_pasaje_unidas_con_or():
    assert consulta_lexica("Y blandía la espada, la espada de 3 filos…") == \
        "y | blandía | la | espada | de | filos"
    assert consulta_lexica("«Á  Menelao»") == "á | menelao"


@pytest.mark.parametrize("pasaje", ["", "  …¡! 123 — «»", "_"])
def test_un_pasaje_sin_palabras_no_consulta_nada(pasaje):
    assert consulta_lexica(pasaje) is None
    cur = CursorFalso()
    assert continuidad.via_lexica(cur, "iliada", pasaje, 3, "", 0) == {}
    assert cur.consultas == []


def test_la_via_lexica_ordena_por_rango_y_toma_30():
    cur = CursorFalso()
    via = continuidad.via_lexica(cur, "iliada", "La espada rota.", 3, "", 0)
    assert [continuidad.posicion_global(h) for h in via["lexica"]] == [30045]
    [(sql, params)] = cur.consultas
    assert params == ("la | espada | rota", "iliada", 30)
    assert "to_tsquery('spanish', %s)" in sql and "ts_rank_cd" in sql
    assert "to_tsvector('spanish', h.hecho) @@ q" in sql


def test_el_indice_del_texto_de_los_hechos_usa_la_misma_expresion():
    schema = (RAIZ / "schema.sql").read_text(encoding="utf-8")
    assert "USING gin (to_tsvector('spanish', hecho))" in schema


# --- Prompt ------------------------------------------------------------------

def test_el_prompt_lleva_cada_hecho_con_identificador_atribucion_y_direccion():
    ctx = contexto()
    sistema, usuario = construir_prompt(ctx, PASAJE)
    assert sistema == continuidad.PROMPT_SISTEMA
    lineas = {h.id: next(l for l in usuario.splitlines() if l.startswith(f"[{h.id}]"))
              for h in ctx.hechos}
    for h in ctx.hechos:
        assert h.atribucion_tipo in lineas[h.id] and h.direccion in lineas[h.id]
        assert h.hecho in lineas[h.id]
    assert "NARRADOR" in lineas[30044]
    assert "PERSONAJE: Héctor" in lineas[50002] and "NARRADOR" not in lineas[50002]


def test_el_prompt_lleva_el_pasaje_el_entorno_y_los_pasajes_como_contexto():
    _, usuario = construir_prompt(contexto(), PASAJE)
    assert PASAJE in usuario
    assert "…lo que hay antes." in usuario and "Lo que hay después…" in usuario
    assert "no se citan como prueba" in usuario and "Texto de un pasaje parecido." in usuario
    assert usuario.index("PASAJE NUEVO") > usuario.index("HECHOS CANÓNICOS")


def test_el_prompt_de_sistema_explica_las_reglas():
    for regla in ("NARRADOR", "notas", '"contradiccion"', '"tension"', "LITERAL",
                  "listas vacías"):
        assert regla in continuidad.PROMPT_SISTEMA


# --- Validar -----------------------------------------------------------------

def test_aviso_valido_lleva_el_texto_del_hecho_y_quien_lo_afirma():
    informe = validar({"avisos": [aviso()]}, contexto(), PASAJE)
    [a] = informe.avisos
    assert (a.hecho, a.texto_hecho, a.afirmado_por) == (30044, "Menelao venció a Alejandro.",
                                                       "narrador")
    assert informe.descartados == [] and informe.notas == []


def test_cita_con_otros_espacios_vale():
    informe = validar({"avisos": [aviso(cita="Menelao, caro á\nMarte")]}, contexto(), PASAJE)
    assert len(informe.avisos) == 1


@pytest.mark.parametrize("cita", ["arremetió el último", "", None, "MENELAO, CARO Á MARTE"])
def test_aviso_con_cita_no_literal_se_descarta(cita):
    informe = validar({"avisos": [aviso(cita=cita)]}, contexto(), PASAJE)
    assert informe.avisos == []
    assert [d["motivo"] for d in informe.descartados] == ["cita no literal"]


@pytest.mark.parametrize("identificador", [99999, None, "no es un número"])
def test_aviso_con_hecho_fuera_del_contexto_se_descarta(identificador):
    informe = validar({"avisos": [aviso(hecho=identificador)]}, contexto(), PASAJE)
    assert informe.avisos == []
    assert [d["motivo"] for d in informe.descartados] == ["hecho fuera del contexto"]


def test_aviso_apoyado_en_un_hecho_de_personaje_pasa_a_notas():
    informe = validar({"avisos": [aviso(hecho=50002, direccion="posterior")]}, contexto(), PASAJE)
    assert informe.avisos == [] and informe.descartados == []
    [nota] = informe.notas
    assert (nota.hecho, nota.afirmado_por, nota.cita) == (50002, "Héctor", "arremetió el primero")


@pytest.mark.parametrize("dicho", ["posterior", "anterior", "mismo_fragmento", "hacia atrás", None])
def test_entre_fragmentos_la_direccion_la_fija_el_codigo(dicho):
    informe = validar({"avisos": [aviso(direccion=dicho)]}, contexto(), PASAJE)
    assert [a.direccion for a in informe.avisos] == ["anterior"]


@pytest.mark.parametrize("dicho", ["anterior", "posterior"])
def test_en_el_mismo_fragmento_la_direccion_la_decide_el_modelo(dicho):
    informe = validar({"avisos": [aviso(hecho=40030, direccion=dicho)]}, contexto(), PASAJE)
    assert [a.direccion for a in informe.avisos] == [dicho]


@pytest.mark.parametrize("dicho", ["anterior", "posterior", None])
def test_en_el_mismo_fragmento_con_posicion_la_direccion_la_fija_el_codigo(dicho):
    hechos, _ = combinar({"entidad: Menelao": [situado(30, 0, 50)]}, orden=4, char=100)
    ctx = Contexto(obra="iliada", orden=4, char=100, hechos=hechos,
                   candidatos={"entidad: Menelao": 1}, hechos_omitidos=0)
    informe = validar({"avisos": [aviso(hecho=40030, direccion=dicho)]}, ctx, PASAJE)
    assert [a.direccion for a in informe.avisos] == ["anterior"]


@pytest.mark.parametrize("dicho", ["anterior", "posterior"])
def test_si_el_hecho_solapa_el_punto_la_direccion_la_decide_el_modelo(dicho):
    hechos, _ = combinar({"entidad: Menelao": [situado(30, 50, 150)]}, orden=4, char=100)
    ctx = Contexto(obra="iliada", orden=4, char=100, hechos=hechos,
                   candidatos={"entidad: Menelao": 1}, hechos_omitidos=0)
    assert hechos[0].direccion == "solapa"
    informe = validar({"avisos": [aviso(hecho=40030, direccion=dicho)]}, ctx, PASAJE)
    assert [a.direccion for a in informe.avisos] == [dicho]


@pytest.mark.parametrize("cambio", [
    {"tipo": "caracterizacion"}, {"gravedad": "grave"}, {"tipo": None},
    {"hecho": 40030, "direccion": "mismo_fragmento"}, {"hecho": 40030, "direccion": None},
])
def test_valores_no_permitidos_descartan_el_aviso(cambio):
    informe = validar({"avisos": [aviso(**cambio)]}, contexto(), PASAJE)
    assert informe.avisos == []
    assert [d["motivo"] for d in informe.descartados] == ["valor no permitido"]


def test_todo_lo_descartado_se_cuenta():
    respuesta = {"avisos": [aviso(), aviso(cita="inventada"), aviso(hecho=1), "basura",
                            aviso(gravedad="leve")]}
    informe = validar(respuesta, contexto(), PASAJE)
    assert len(informe.avisos) == 1 and len(informe.descartados) == 4


def test_respuesta_vacia_no_da_avisos():
    for respuesta in ({}, {"avisos": [], "notas": []}, {"avisos": None}):
        informe = validar(respuesta, contexto(), PASAJE)
        assert informe.avisos == informe.notas == informe.descartados == []


def test_las_notas_del_modelo_se_conservan_con_su_hecho():
    respuesta = {"notas": [{"cita": "Menelao", "hecho": 50002, "explicacion": "Lo dice Héctor."},
                           {"cita": "teucros", "hecho": None, "explicacion": "Sin hecho."}]}
    notas = validar(respuesta, contexto(), PASAJE).notas
    assert [(n.hecho, n.texto_hecho, n.afirmado_por) for n in notas] == [
        (50002, "Menelao ha muerto.", "Héctor"), (None, None, None)]


# --- Consultar al modelo (API simulada) -------------------------------------

def test_consulta_una_llamada_con_el_modelo_del_resto_de_fases(api):
    respuesta = {"avisos": [aviso()], "notas": []}
    cliente = api([json.dumps(respuesta)])
    assert consultar_modelo(contexto(), PASAJE) == respuesta
    [peticion] = cliente.peticiones
    assert peticion["model"] == calibrar_glosario.MODELO
    sistema, usuario = construir_prompt(contexto(), PASAJE)
    assert peticion["system"] == sistema
    assert peticion["messages"] == [{"role": "user", "content": usuario}]


def test_consulta_con_cliente_explicito_y_json_envuelto(api):
    cliente = api(['```json\n{"avisos": [], "notas": []}\n```'])
    assert consultar_modelo(contexto(), PASAJE, cliente=cliente) == {"avisos": [], "notas": []}


@pytest.mark.parametrize("cierre", ["\n```", "\n```\n", ""])
def test_consulta_con_razonamiento_antes_del_json(api, cierre):
    # Caso real del banco (S03, C02): prosa primero y el JSON al final.
    api(["Analizando el pasaje nuevo contra los hechos canónicos:\n\n"
         "- [40030]: Macaón trató la herida.\n\nNo hay contradicción.\n\n"
         '```json\n{"avisos": [], "notas": []}' + cierre])
    assert consultar_modelo(contexto(), PASAJE) == {"avisos": [], "notas": []}


def test_consulta_con_json_roto_falla(api):
    api(["{no es json"])
    with pytest.raises(json.JSONDecodeError):
        consultar_modelo(contexto(), PASAJE)


def test_el_contexto_se_puede_guardar_y_recuperar():
    from dataclasses import asdict
    ctx = contexto()
    assert Contexto.desde_dict(json.loads(json.dumps(asdict(ctx)))) == ctx
