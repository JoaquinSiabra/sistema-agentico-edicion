"""Las medidas de los bancos (medidas.py) y la recogida de los Cantos V y VI."""

import json

import pytest

import fijar_cantos
from medidas import CANON_I_IV, CASOS_I_IV, CASOS_V_VI, III_IV, MEDIDAS, V_VI, elegir


def test_cada_medida_es_la_de_la_especificacion():
    m0, m1, m2, m3 = (MEDIDAS[n] for n in ("M0", "M1", "M2", "M3"))
    assert [m.glosario for m in (m0, m1, m2, m3)] == [III_IV, V_VI, V_VI, V_VI]
    assert m0.canon_de == m1.canon_de == CANON_I_IV
    assert sorted(m2.canon_de) == sorted(m3.canon_de) == [1, 2, 3, 4, 5, 6]
    assert [m.casos for m in (m0, m1, m2, m3)] == [CASOS_I_IV] * 3 + [CASOS_V_VI]
    assert [m.minimo_detectados for m in (m0, m1, m2, m3)] == [13, 13, 13, 10]


def test_cada_medida_tiene_sus_carpetas():
    assert MEDIDAS["M0"].salida("continuidad").name == "continuidad"
    assert len({m.salida("continuidad") for m in MEDIDAS.values()}) == 4
    assert len({m.grabadas for m in MEDIDAS.values()}) == 4


def test_medida_desconocida():
    with pytest.raises(ValueError, match="M9"):
        elegir("M9")


def test_preparar_parte_del_glosario_tras_el_canto_iv_y_no_sobrescribe(tmp_path):
    exports = tmp_path / "exports"
    fijar_cantos.preparar(exports)
    for nombre in fijar_cantos.GLOSARIO:
        assert (exports / nombre).read_bytes() == (III_IV / nombre).read_bytes()
    assert (exports / fijar_cantos.TAXONOMIA).exists()
    with pytest.raises(SystemExit):
        fijar_cantos.preparar(exports)


def test_recoger_quita_lo_que_anade_la_extraccion(tmp_path):
    exports, destino = tmp_path / "exports", tmp_path / "destino"
    fijar_cantos.preparar(exports)
    destino.mkdir()
    with pytest.raises(SystemExit, match="incompleta"):
        fijar_cantos.recoger(exports, destino)
    for canto in ("v", "vi"):
        for n in (1, 2, 3):
            (exports / f"calibracion_iliada_canto_{canto}_pasada_{n}.json").write_text("{}")
    (exports / "canon").mkdir()
    hecho = {"hecho": "h", "frases": [1, 1]}
    for orden in (5, 6):
        (exports / "canon" / f"{orden:04d}.json").write_text(json.dumps({
            "personajes": ["Héctor"], "orden_fragmento": orden, "ruta_fragmento_origen": "x",
            "hechos_canonicos": [{**hecho, "char_inicio": 0, "char_fin": 5,
                                  "posicion_dudosa": False}]}), encoding="utf-8")
    fijar_cantos.recoger(exports, destino)
    canon = json.loads((destino / "respuestas_canon" / "0005.json").read_text(encoding="utf-8"))
    assert canon == {"personajes": ["Héctor"], "hechos_canonicos": [hecho]}
    assert len(list(destino.glob("calibracion_*.json"))) == 6
