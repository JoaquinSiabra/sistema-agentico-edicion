"""Posición de cada hecho en su fragmento (docs/posicion_hechos.md):
situar_hechos en extraer_canon.py, el prompt y la migración del esquema."""

import re
from pathlib import Path

import pytest

from extraer_canon import MAXIMO_FRASES, PROMPT_SISTEMA_BASE, PROMPT_USUARIO, raices, situar_hechos
from frases import frases

RAIZ = Path(__file__).resolve().parents[1]

TEXTO = ("Menelao saltó del carro al suelo. Alejandro retrocedió atemorizado. "
         "Héctor reprendió a su hermano con palabras injuriosas.")
CONFIG = {"personajes": [{"termino": "Alejandro", "categoria": "persona",
                          "variantes": ["Paris"], "alias": []}],
          "lugares": [], "glosario": []}


def situar(*hechos, texto=TEXTO, config=CONFIG, **canon):
    canon = {"personajes": ["Menelao", "Héctor"], **canon,
             "hechos_canonicos": [dict(h) for h in hechos]}
    informe = situar_hechos(canon, texto, config)
    return canon["hechos_canonicos"], informe


def hecho(texto, frases_=None):
    h = {"hecho": texto, "momento_canonico": "", "atribucion": {"tipo": "narrador_documental"}}
    if frases_ is not None:
        h["frases"] = frases_
    return h


def test_el_rango_de_frases_pasa_a_caracteres():
    [h], informe = situar(hecho("Alejandro retrocedió atemorizado ante Menelao.", [2, 3]))
    divididas = frases(TEXTO)
    assert (h["char_inicio"], h["char_fin"]) == (divididas[1][0], divididas[2][1])
    assert h["posicion_dudosa"] is False
    assert informe == {"hechos": 1, "frases": 3, "sin_posicion": 0, "dudosos": 0, "largos": 0}


@pytest.mark.parametrize("rango", [None, [0, 1], [2, 1], [1, 4], [1], [1, 2, 3], "1-2",
                                   [1.0, 2], [True, 1]])
def test_un_rango_imposible_deja_el_hecho_sin_posicion(rango):
    [h], informe = situar(hecho("Menelao saltó del carro.", rango))
    assert (h["char_inicio"], h["char_fin"], h["posicion_dudosa"]) == (None, None, False)
    assert informe["sin_posicion"] == 1


def test_sin_raiz_de_contenido_en_comun_queda_dudoso():
    # Comparte solo nombres de entidad («Menelao», del canon; «Paris»,
    # variante del glosario), que aparecen en muchas frases.
    [h], informe = situar(hecho("Paris hirió a Menelao con la lanza.", [1, 1]))
    assert h["posicion_dudosa"] is True and h["char_inicio"] == 0
    assert informe["dudosos"] == 1


def test_con_una_raiz_en_comun_no_es_dudoso_aunque_cambie_la_flexion():
    [h], _ = situar(hecho("Héctor reprende a Alejandro.", [3, 3]))
    assert h["posicion_dudosa"] is False


def test_un_hecho_que_abarca_demasiadas_frases_se_cuenta():
    texto = " ".join(f"Frase número {n}." for n in range(1, MAXIMO_FRASES + 3))
    [corto, largo], informe = situar(hecho("Frase número uno.", [1, MAXIMO_FRASES]),
                                     hecho("Frase número uno.", [1, MAXIMO_FRASES + 1]),
                                     texto=texto)
    assert informe["largos"] == 1
    assert largo["char_inicio"] is not None


def test_las_palabras_vacias_no_cuentan_como_raiz():
    assert raices("el de la que y en los") == set()
    assert raices("Combatieron", frozenset()) == raices("combate") | raices("combatieron")


def test_el_prompt_pide_el_rango_de_frases_y_conserva_el_momento():
    assert '"frases"' in PROMPT_USUARIO and '"momento_canonico"' in PROMPT_USUARIO
    assert "[F1]" in PROMPT_SISTEMA_BASE and "frases numeradas" in PROMPT_USUARIO


def columnas(sql):
    return set(re.findall(r"(char_inicio|char_fin|posicion_dudosa)\s+(INT|BOOLEAN NOT NULL DEFAULT false)", sql))


def test_la_migracion_da_las_mismas_columnas_y_restriccion_que_schema_sql():
    esquema = (RAIZ / "schema.sql").read_text(encoding="utf-8")
    migracion = (RAIZ / "migraciones" / "2026-12-posicion_hechos.sql").read_text(encoding="utf-8")
    assert columnas(esquema) == columnas(migracion) and len(columnas(esquema)) == 3
    restriccion = re.compile(r"CONSTRAINT hechos_posicion_check CHECK \((.*?<= char_fin)\)", re.S)
    normalizar = lambda s: " ".join(s.split())     # noqa: E731
    assert normalizar(restriccion.search(esquema).group(1)) == \
        normalizar(restriccion.search(migracion).group(1))
