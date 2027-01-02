"""Banco de precisión de la posición de los hechos
(tests/fijos/posiciones/casos.json, docs/posicion_hechos.md, «Cómo se mide») y
banco nuevo de los Cantos V y VI (tests/fijos/iliada_cantos_v_vi/posiciones.json,
docs/cantos_v_vi.md).

Sin API ni base de datos: se sitúa el canon grabado (respuestas_canon) con
extraer_canon.situar_hechos y el glosario actual, y cada entrada acierta si
algún hecho de su canto se solapa con su tramo y comparte al menos el 40 %
de las raíces de contenido de la referencia (el hecho del canon anterior).

El informe va a NOVELA_SALIDA_POSICIONES (por defecto .cache/posiciones/):
resultado por entrada, mediana de frases por hecho, hechos sin posición o
dudosos y, solo como información, si en las escenas largas (E) algún
hecho que acierta cubre la escena entera o solo una parte.
"""

from __future__ import annotations

import json
import os
import statistics
from pathlib import Path

from extraer_canon import cargar_config_obra, raices, situar_hechos
from medidas import CANON_I_IV, CANON_V_VI, III_IV, V_VI
from tramos import intervalo, intervalo_escena, solapa, texto

RAIZ = Path(__file__).resolve().parents[2]
CASOS = RAIZ / "tests" / "fijos" / "posiciones" / "casos.json"
SALIDA = Path(os.environ.get("NOVELA_SALIDA_POSICIONES", RAIZ / ".cache" / "posiciones"))
CASOS_V_VI = V_VI / "posiciones.json"
CANON_DE = CANON_I_IV
CANON_DE_V_VI = CANON_V_VI
GLOSARIO = III_IV          # el glosario tras el Canto IV
GLOSARIO_V_VI = V_VI       # y tras el Canto VI

UMBRAL = 0.9               # entradas que aciertan
MINIMO_RAICES = 0.4        # parte de las raíces de la referencia en común


def cargar_entradas(ruta: Path = CASOS) -> list[dict]:
    return json.loads(ruta.read_text(encoding="utf-8"))["entradas"]


def es_escena(entrada: dict) -> bool:
    return "desde" in entrada


def zona(entrada: dict) -> tuple[int, int, int]:
    if es_escena(entrada):
        return intervalo_escena(entrada["desde"], entrada["hasta"])
    return intervalo(entrada["tramo"])


def canon_situado(canon_de: dict[int, Path] = CANON_DE,
                  glosario: Path = GLOSARIO) -> dict[int, dict]:
    """{orden: canon con posiciones}, como lo dejaría extraer_canon.py; cada
    canon lleva además su informe de posiciones en "_informe"."""
    config = cargar_config_obra(str(glosario))
    resultado = {}
    for orden, carpeta in canon_de.items():
        canon = json.loads((carpeta / "respuestas_canon" / f"{orden:04d}.json")
                           .read_text(encoding="utf-8"))
        canon["_informe"] = situar_hechos(canon, texto(orden), config)
        resultado[orden] = canon
    return resultado


def en_comun(referencia: str, hecho: str) -> float:
    """Parte de las raíces de contenido de la referencia que están en el hecho."""
    propias = raices(referencia)
    return len(propias & raices(hecho)) / len(propias) if propias else 0.0


def medir_entrada(entrada: dict, hechos: list[dict]) -> dict:
    """hechos: los del canto de la entrada, con su posición."""
    orden, inicio, fin = zona(entrada)
    aciertos = []
    for i, h in enumerate(hechos):
        if solapa(orden, h.get("char_inicio"), h.get("char_fin"), (orden, inicio, fin)):
            parte = en_comun(entrada["referencia"], h["hecho"])
            if parte >= MINIMO_RAICES:
                aciertos.append((i, parte, h))
    fila = {"id": entrada["id"], "acierta": bool(aciertos),
            "hechos": [f"{orden}.{i}" for i, _, _ in aciertos],
            "en_comun": round(max((p for _, p, _ in aciertos), default=0.0), 2)}
    if es_escena(entrada):
        fila["escena"] = None if not aciertos else (
            "entera" if any(h["char_inicio"] <= inicio and h["char_fin"] >= fin
                            for _, _, h in aciertos) else "parte")
    return fila


def medir(canon: dict[int, dict], entradas: list[dict]) -> dict:
    filas = []
    for e in entradas:
        filas.append(medir_entrada(e, canon[zona(e)[0]]["hechos_canonicos"]))
    rangos = [h["frases"][1] - h["frases"][0] + 1 for c in canon.values()
              for h in c["hechos_canonicos"] if h.get("char_inicio") is not None]
    totales = {k: sum(c["_informe"][k] for c in canon.values())
               for k in ("hechos", "sin_posicion", "dudosos", "largos")}
    return {
        "aciertos": sum(f["acierta"] for f in filas), "entradas": len(filas),
        "proporcion": sum(f["acierta"] for f in filas) / len(filas) if filas else 0.0,
        "mediana_frases": statistics.median(rangos) if rangos else None,
        **totales, "filas": filas,
    }


def resumen(medida: dict) -> str:
    lineas = [
        f"Aciertos: {medida['aciertos']}/{medida['entradas']} "
        f"({100 * medida['proporcion']:.0f} %; umbral {100 * UMBRAL:.0f} %).",
        f"Hechos: {medida['hechos']}; sin posición: {medida['sin_posicion']}; "
        f"dudosos: {medida['dudosos']}; de más de 15 frases: {medida['largos']}; "
        f"mediana de frases por hecho: {medida['mediana_frases']}.",
        "",
        "entrada  acierta  en común  hechos",
    ]
    for f in medida["filas"]:
        escena = f"  (escena: {f['escena']})" if f.get("escena") else ""
        lineas.append(f"{f['id']:8} {'sí' if f['acierta'] else 'NO':8} {f['en_comun']:<9} "
                      f"{', '.join(f['hechos']) or '—'}{escena}")
    escenas = [f for f in medida["filas"] if "escena" in f]
    if escenas:
        lineas += ["", "Escenas largas (informativo, sin umbral): "
                   + "; ".join(f"{f['id']} {f['escena'] or 'sin acierto'}" for f in escenas)
                   + ". «entera»: algún hecho que acierta va de la frase «desde» a la «hasta»."]
    return "\n".join(lineas)


def escribir(medida: dict, nombre: str = "precision") -> Path:
    SALIDA.mkdir(parents=True, exist_ok=True)
    (SALIDA / f"{nombre}.json").write_text(json.dumps(medida, ensure_ascii=False, indent=2),
                                           encoding="utf-8")
    ruta = SALIDA / f"{nombre}.txt"
    ruta.write_text(resumen(medida) + "\n", encoding="utf-8")
    return ruta
