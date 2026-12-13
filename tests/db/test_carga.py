"""Ingesta (poblar_almacen.py) sobre la base de datos de prueba."""

import json
import shutil

import psycopg2
import pytest

from almacen_prueba import FIJOS, FIJOS_III_IV, exports_de_prueba, obra_aparte
from poblar_almacen import poblar

pytestmark = pytest.mark.db


def leer_json(ruta):
    return json.loads(ruta.read_text(encoding="utf-8"))


def huella(cur) -> dict:
    """Todo lo que la carga escribe, en forma comparable."""
    consultas = {
        "obras": "SELECT slug FROM obras ORDER BY slug",
        "entidades": "SELECT termino, categoria FROM entidades ORDER BY termino",
        "fragmentos": "SELECT orden_fragmento, md5(texto) FROM fragmentos ORDER BY 1",
        "pasajes": """SELECT posicion_global, inicio_char, fin_char, md5(texto)
                      FROM pasajes ORDER BY posicion_global""",
        "hechos": """SELECT posicion_global, hecho, atribucion_tipo,
                            char_inicio, char_fin, posicion_dudosa
                     FROM hechos_canonicos ORDER BY posicion_global""",
        "menciones": """SELECT f.orden_fragmento, e.termino FROM fragmento_entidad fe
                        JOIN fragmentos f ON f.id = fe.fragmento_id
                        JOIN entidades e ON e.id = fe.entidad_id ORDER BY 1, 2""",
    }
    resultado = {}
    for nombre, sql in consultas.items():
        cur.execute(sql)
        resultado[nombre] = cur.fetchall()
    return resultado


def test_un_fragmento_por_fichero_de_canon(cur, exports):
    canon = sorted((exports / "canon").glob("*.json"))
    cur.execute("SELECT orden_fragmento FROM fragmentos ORDER BY 1")
    assert [f for (f,) in cur.fetchall()] == [leer_json(r)["orden_fragmento"] for r in canon]


def test_todos_los_hechos_se_cargan_en_orden(cur, exports):
    for ruta in sorted((exports / "canon").glob("*.json")):
        canon = leer_json(ruta)
        cur.execute(
            """SELECT h.hecho, h.posicion_global FROM hechos_canonicos h
               JOIN fragmentos f ON f.id = h.fragmento_id
               WHERE f.orden_fragmento = %s ORDER BY h.posicion_global""",
            (canon["orden_fragmento"],),
        )
        filas = cur.fetchall()
        assert [h for h, _ in filas] == [h["hecho"] for h in canon["hechos_canonicos"]]
        assert [p for _, p in filas] == [
            canon["orden_fragmento"] * 10000 + i for i in range(len(filas))]


def test_glosario_completo_como_entidades(cur, exports):
    terminos = {
        e["termino"]
        for nombre in ("personajes_obra.json", "lugares_obra.json", "glosario_obra.json")
        for e in leer_json(exports / nombre)
    }
    cur.execute("SELECT termino FROM entidades")
    assert {t for (t,) in cur.fetchall()} == terminos


def test_quien_afirma_queda_enlazado_a_su_entidad(cur):
    cur.execute(
        """SELECT count(*) FILTER (WHERE atribucion_tipo <> 'narrador_documental'
                                   AND atribucion_personaje_id IS NULL),
                  count(*) FILTER (WHERE atribucion_tipo = 'narrador_documental'
                                   AND atribucion_personaje_id IS NOT NULL)
           FROM hechos_canonicos""")
    sin_enlace, enlace_de_mas = cur.fetchone()
    assert sin_enlace == 0
    assert enlace_de_mas == 0


def test_pasajes_reproducen_el_texto_del_fragmento(cur):
    cur.execute(
        """SELECT f.texto, array_agg(p.inicio_char ORDER BY p.orden_en_fragmento),
                  array_agg(p.fin_char ORDER BY p.orden_en_fragmento),
                  array_agg(p.texto ORDER BY p.orden_en_fragmento)
           FROM fragmentos f JOIN pasajes p ON p.fragmento_id = f.id
           GROUP BY f.id""")
    for texto, inicios, fines, textos in cur.fetchall():
        for a, b, t in zip(inicios, fines, textos):
            assert texto[a:b] == t   # cita exacta por desplazamiento
        assert texto[:inicios[0]].strip() == "" and texto[fines[-1]:].strip() == ""
        for b, a in zip(fines, inicios[1:]):
            assert texto[b:a].strip() == ""   # sin huecos (si se solapan, b > a y es vacío)


def test_ningun_pasaje_supera_el_limite_de_e5(cur, modelo):
    # El límite real del modelo son 512 tokens con especiales y el prefijo.
    cur.execute("SELECT texto FROM pasajes")
    for (texto,) in cur.fetchall():
        tokens = modelo.tokenizer(f"passage: {texto}")["input_ids"]
        assert len(tokens) <= 512


def test_recargar_no_cambia_nada(bd, modelo, exports, obra):
    con = psycopg2.connect(bd)
    try:
        with con.cursor() as cur:
            antes = huella(cur)
        con.rollback()
        poblar(con, modelo, obra, exports)
        with con.cursor() as cur:
            assert huella(cur) == antes
    finally:
        con.close()


def test_carga_fallida_no_deja_nada_a_medias(bd, modelo, exports, tmp_path):
    roto = tmp_path / "exports"
    (roto / "canon").mkdir(parents=True)
    canon = leer_json(exports / "canon" / "0001.json")
    canon["ruta_fragmento_origen"] = str(tmp_path / "no_existe.txt")
    (roto / "canon" / "0001.json").write_text(json.dumps(canon), encoding="utf-8")

    con = psycopg2.connect(bd)
    try:
        with con.cursor() as cur:
            antes = huella(cur)
        con.rollback()
        with pytest.raises(FileNotFoundError):
            poblar(con, modelo, "obra_rota", roto)
        with con.cursor() as cur:
            assert huella(cur) == antes
    finally:
        con.close()


def test_glosario_ampliado_actualiza_las_entidades(bd, modelo, exports, tmp_path):
    # Como tras una calibración incremental: un alias nuevo en un término
    # fijado y un término nuevo. Se carga como otra obra y se borra al final
    # para no alterar la base de datos que usan las demás pruebas.
    ampliado = tmp_path / "exports"
    shutil.copytree(exports, ampliado)
    personajes = leer_json(ampliado / "personajes_obra.json")
    aquiles = next(e for e in personajes if e["termino"] == "Aquiles")
    aquiles["alias"] = aquiles["alias"] + ["Pelida divino"]
    personajes.append({"termino": "Alejandro", "categoria": "persona",
                       "alias": ["Paris"], "variantes": ["Paris"], "confianza": "alta"})
    (ampliado / "personajes_obra.json").write_text(json.dumps(personajes), encoding="utf-8")

    con = psycopg2.connect(bd)
    try:
        poblar(con, modelo, "iliada_ampliada", exports)
        poblar(con, modelo, "iliada_ampliada", ampliado)
        with con.cursor() as cur:
            cur.execute("""SELECT e.termino, e.alias FROM entidades e JOIN obras o ON o.id = e.obra_id
                           WHERE o.slug = 'iliada_ampliada' AND e.termino IN ('Aquiles', 'Alejandro')""")
            alias = dict(cur.fetchall())
        assert "Pelida divino" in alias["Aquiles"]
        assert alias["Alejandro"] == ["Paris"]
    finally:
        with con.cursor() as cur:
            cur.execute("DELETE FROM obras WHERE slug = 'iliada_ampliada'")
        con.commit()
        con.close()


def _con_posiciones(exports):
    """Da a cada hecho del canon una posición inventada pero válida, como
    la dejaría situar_hechos con un canon que trae rangos de frases."""
    for ruta in (exports / "canon").glob("*.json"):
        canon = leer_json(ruta)
        for i, h in enumerate(canon["hechos_canonicos"]):
            h.update(char_inicio=10 * i, char_fin=10 * i + 7, posicion_dudosa=i % 5 == 0)
        ruta.write_text(json.dumps(canon, ensure_ascii=False), encoding="utf-8")


def hechos_de_i_ii(con, slug):
    with con.cursor() as cur:
        cur.execute("""SELECT h.posicion_global, h.hecho, h.char_inicio, h.char_fin, h.posicion_dudosa
                       FROM hechos_canonicos h JOIN obras o ON o.id = h.obra_id
                       JOIN fragmentos f ON f.id = h.fragmento_id
                       WHERE o.slug = %s AND f.orden_fragmento <= 2
                       ORDER BY h.posicion_global""", (slug,))
        filas = cur.fetchall()
    con.rollback()     # solo lectura: cierra la transacción antes de la carga siguiente
    return filas


def test_cargar_iii_iv_despues_deja_identicos_los_hechos_de_i_ii(bd, modelo, tmp_path):
    slug = "iliada_acumulativa"
    solo_i_ii = exports_de_prueba(tmp_path / "i_ii", glosario=FIJOS_III_IV,
                                  canon_de={1: FIJOS, 2: FIJOS})
    i_iv = exports_de_prueba(tmp_path / "i_iv", glosario=FIJOS_III_IV, canon_de={
        1: FIJOS, 2: FIJOS, 3: FIJOS_III_IV, 4: FIJOS_III_IV})
    _con_posiciones(solo_i_ii)
    _con_posiciones(i_iv)
    with obra_aparte(bd, modelo, slug, solo_i_ii) as con:
        antes = hechos_de_i_ii(con, slug)
        assert antes and all(fila[2] is not None for fila in antes)
        poblar(con, modelo, slug, i_iv)
        assert hechos_de_i_ii(con, slug) == antes
