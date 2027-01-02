"""Prepara la extracción de los Cantos V y VI y recoge lo que devuelve.

    python tests/fijar_cantos.py preparar   # antes de calibrar y extraer
    python tests/fijar_cantos.py recoger    # después, a tests/fijos/

`preparar` deja en data/iliada_v_vi/exports el glosario tras el Canto IV y
la taxonomía: el punto de partida de la calibración incremental. `recoger`
copia a tests/fijos/iliada_cantos_v_vi/ las pasadas, el glosario tras el
Canto VI y el canon de los dos cantos, sin lo que añade extraer_canon.py
(como en las otras carpetas de respuestas_canon). Ninguno llama a la API.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from medidas import I_II, III_IV, RAIZ, V_VI

EXPORTS = RAIZ / "data" / "iliada_v_vi" / "exports"
GLOSARIO = ("personajes_obra.json", "lugares_obra.json", "glosario_obra.json",
            "discrepancias_calibracion.json")
TAXONOMIA = "tipos_documentales_obra.json"
ANADIDAS_CANON = ("orden_fragmento", "ruta_fragmento_origen")
ANADIDAS_HECHO = ("char_inicio", "char_fin", "posicion_dudosa")


def preparar(exports: Path = EXPORTS) -> None:
    if exports.exists():
        raise SystemExit(f"Ya existe {exports}: no se sobrescribe una calibración.")
    exports.mkdir(parents=True)
    for nombre in GLOSARIO:
        shutil.copy(III_IV / nombre, exports)
    shutil.copy(I_II / TAXONOMIA, exports)


def sin_anadidos(canon: dict) -> dict:
    limpio = {k: v for k, v in canon.items() if k not in ANADIDAS_CANON}
    limpio["hechos_canonicos"] = [{k: v for k, v in h.items() if k not in ANADIDAS_HECHO}
                                  for h in canon["hechos_canonicos"]]
    return limpio


def recoger(exports: Path = EXPORTS, destino: Path = V_VI) -> None:
    pasadas = sorted(exports.glob("calibracion_iliada_canto_*_pasada_*.json"))
    canones = {f"{orden:04d}.json": exports / "canon" / f"{orden:04d}.json" for orden in (5, 6)}
    faltan = [str(r) for r in canones.values() if not r.exists()]
    if faltan or len(pasadas) != 6:
        raise SystemExit(f"Extracción incompleta: {len(pasadas)}/6 pasadas; "
                         f"canon que falta: {', '.join(faltan) or 'ninguno'}.")
    for ruta in (*pasadas, *(exports / n for n in GLOSARIO)):
        shutil.copy(ruta, destino)
    (destino / "respuestas_canon").mkdir(exist_ok=True)
    for nombre, ruta in canones.items():
        canon = sin_anadidos(json.loads(ruta.read_text(encoding="utf-8")))
        (destino / "respuestas_canon" / nombre).write_text(
            json.dumps(canon, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ordenes = {"preparar": preparar, "recoger": recoger}
    if len(sys.argv) != 2 or sys.argv[1] not in ordenes:
        raise SystemExit("Uso: python tests/fijar_cantos.py preparar|recoger")
    ordenes[sys.argv[1]]()
