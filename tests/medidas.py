"""Qué se mide en cada pasada de los bancos (docs/cantos_v_vi.md, «Medidas»).

NOVELA_MEDIDA elige el glosario, los cantos cargados y el banco de
Continuidad. Por defecto, M0: los Cantos I-IV, como hasta ahora.

    M0  almacén I-IV, glosario tras el Canto IV, banco de I-IV
    M1  almacén I-IV, glosario tras el Canto VI, banco de I-IV (sin API)
    M2  almacén I-VI, glosario tras el Canto VI, banco de I-IV
    M3  almacén I-VI, glosario tras el Canto VI, banco nuevo de V-VI

Cada medida escribe sus informes en su propia carpeta de .cache/ (M0, en
la de siempre).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FIJOS = RAIZ / "tests" / "fijos"
I_II = FIJOS / "iliada_cantos_i_ii"
III_IV = FIJOS / "iliada_cantos_iii_iv"
V_VI = FIJOS / "iliada_cantos_v_vi"

CANON_I_IV = {1: I_II, 2: I_II, 3: III_IV, 4: III_IV}
CANON_V_VI = {5: V_VI, 6: V_VI}
CASOS_I_IV = FIJOS / "continuidad" / "casos.json"
CASOS_V_VI = V_VI / "continuidad.json"


@dataclass(frozen=True)
class Medida:
    nombre: str
    glosario: Path
    canon_de: dict[int, Path]
    casos: Path
    grabadas: Path
    minimo_detectados: int

    def salida(self, agente: str) -> Path:
        """Carpeta por defecto de los informes de un agente en .cache/."""
        sufijo = "" if self.nombre == "M0" else f"_{self.nombre}"
        return RAIZ / ".cache" / f"{agente}{sufijo}"


MEDIDAS = {m.nombre: m for m in (
    Medida("M0", III_IV, CANON_I_IV, CASOS_I_IV, FIJOS / "continuidad" / "respuestas", 13),
    Medida("M1", V_VI, CANON_I_IV, CASOS_I_IV, V_VI / "respuestas_m1", 13),
    Medida("M2", V_VI, CANON_I_IV | CANON_V_VI, CASOS_I_IV, V_VI / "respuestas_m2", 13),
    Medida("M3", V_VI, CANON_I_IV | CANON_V_VI, CASOS_V_VI, V_VI / "respuestas_m3", 10),
)}


def elegir(nombre: str) -> Medida:
    if nombre not in MEDIDAS:
        raise ValueError(f"NOVELA_MEDIDA={nombre!r}: debe ser una de {', '.join(MEDIDAS)}.")
    return MEDIDAS[nombre]


MEDIDA = elegir(os.environ.get("NOVELA_MEDIDA") or "M0")
