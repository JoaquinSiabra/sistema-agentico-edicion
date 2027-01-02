"""Tramos del texto en los bancos (docs/posicion_hechos.md, decisión 4).

Un tramo es {orden, verso, cita}: la cita es un trozo literal y único del
fragmento `orden`, y el tramo es la frase que la contiene (frases.frase_de).
`verso` es el número con que empieza su párrafo, solo para leerlo. Un hecho
cubre un tramo si es del mismo fragmento y su posición se solapa con esa
frase. Lo comparten los bancos de Continuidad, del lector y de precisión.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from frases import frase_de, frases

TEXTOS = Path(__file__).resolve().parent / "fijos" / "textos"
CANTOS = {1: "i", 2: "ii", 3: "iii", 4: "iv", 5: "v", 6: "vi"}


@cache
def texto(orden: int) -> str:
    return (TEXTOS / f"iliada_canto_{CANTOS[orden]}.txt").read_text(encoding="utf-8")


@cache
def _frases(orden: int) -> list[tuple[int, int]]:
    return frases(texto(orden))


def intervalo(tramo: dict) -> tuple[int, int, int]:
    """(orden, inicio, fin) de la frase del tramo; fin excluido."""
    inicio, fin = frase_de(texto(tramo["orden"]), tramo["cita"], _frases(tramo["orden"]))
    return tramo["orden"], inicio, fin


def intervalo_escena(desde: dict, hasta: dict) -> tuple[int, int, int]:
    """De la frase de `desde` a la de `hasta`, ambas incluidas."""
    orden, inicio, _ = intervalo(desde)
    orden_hasta, _, fin = intervalo(hasta)
    if orden_hasta != orden or fin <= inicio:
        raise ValueError(f"Escena mal formada: {desde} … {hasta}")
    return orden, inicio, fin


def verso_del_parrafo(tramo: dict) -> int | None:
    """El número con que empieza el párrafo (la línea) de la cita."""
    t = texto(tramo["orden"])
    linea = t.rfind("\n", 0, t.index(tramo["cita"])) + 1
    m = re.match(r"(\d+) ", t[linea:])
    return int(m.group(1)) if m else None


def solapa(orden: int, inicio: int | None, fin: int | None, zona: tuple[int, int, int]) -> bool:
    z_orden, z_inicio, z_fin = zona
    return orden == z_orden and inicio is not None and fin is not None \
        and inicio < z_fin and fin > z_inicio


def cubre(hecho, zona: tuple[int, int, int]) -> bool:
    """Un hecho (con orden_fragmento, char_inicio y char_fin) cubre la zona."""
    return solapa(hecho.orden_fragmento, hecho.char_inicio, hecho.char_fin, zona)


def cubre_alguno(hecho, tramos: list[dict]) -> bool:
    return any(cubre(hecho, intervalo(t)) for t in tramos)
