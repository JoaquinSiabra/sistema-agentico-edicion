"""
frases.py

División de un fragmento en frases, la unidad con que se sitúa cada hecho
en el texto (docs/posicion_hechos.md). La extracción numera las frases
([F1], [F2]...) y el modelo devuelve el rango de frases de cada hecho; el
paso de frases a caracteres es este módulo, determinista.

Regla: se corta tras «.», «?» o «!» seguidos de espacio o salto de línea,
tras «.—» y en cada salto de línea (párrafo). El espacio que sigue a un
corte pertenece a la frase anterior, así que las frases cubren el texto
entero, sin huecos ni solapes. Nada depende de la obra: un número al
comienzo de un párrafo (un verso, un epígrafe) queda en su primera frase.
"""

from __future__ import annotations

import re

_CORTE = re.compile(r"[.?!](?=\s)|\.—|\n")


def frases(texto: str) -> list[tuple[int, int]]:
    """(inicio, fin) en caracteres de cada frase, en orden; `fin` excluido."""
    cortes = []
    for m in _CORTE.finditer(texto):
        fin = m.end()
        while fin < len(texto) and texto[fin].isspace():
            fin += 1
        if fin < len(texto) and (not cortes or fin > cortes[-1]):
            cortes.append(fin)
    limites = [0, *cortes, len(texto)] if texto else []
    return list(zip(limites, limites[1:]))


def frase_de(texto: str, cita: str, divididas: list[tuple[int, int]] | None = None) -> tuple[int, int]:
    """La frase que contiene `cita`. ValueError si la cita no aparece
    exactamente una vez o si cruza el límite entre dos frases."""
    veces = texto.count(cita) if cita else 0
    if veces != 1:
        raise ValueError(f"La cita aparece {veces} veces (debe ser una): {cita!r}")
    inicio = texto.index(cita)
    fin = inicio + len(cita)
    for a, b in divididas if divididas is not None else frases(texto):
        if a <= inicio < b:
            if fin > b:
                raise ValueError(f"La cita cruza el final de una frase: {cita!r}")
            return a, b
    raise AssertionError("las frases cubren todo el texto")


def numeradas(texto: str, divididas: list[tuple[int, int]] | None = None) -> str:
    """El texto con cada frase precedida de su número ([F1], [F2]...),
    tal como se envía a la extracción."""
    return "".join(f"[F{n}] {texto[a:b]}" for n, (a, b) in
                   enumerate(divididas if divididas is not None else frases(texto), 1))
