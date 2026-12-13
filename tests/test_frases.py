"""frases.py: división en frases y localización de citas (docs/posicion_hechos.md)."""

from pathlib import Path

import pytest

from frases import frase_de, frases, numeradas

TEXTOS = Path(__file__).parent / "fijos" / "textos"


def trozos(texto):
    return [texto[a:b] for a, b in frases(texto)]


def test_corta_tras_punto_interrogacion_y_exclamacion_seguidos_de_espacio():
    assert trozos("Dijo esto. ¿Vendrás? ¡Ven! Y vino.") == [
        "Dijo esto. ", "¿Vendrás? ", "¡Ven! ", "Y vino."]


def test_no_corta_sin_espacio_detras():
    assert trozos("Pesaba 3.5 talentos. Fin.") == ["Pesaba 3.5 talentos. ", "Fin."]
    assert trozos("«¿Vendrás?» Y vino.") == ["«¿Vendrás?» Y vino."]


def test_corta_tras_punto_y_raya_y_en_cada_salto_de_linea():
    assert trozos("JURAMENTOS.—DESDE LA MURALLA.—COMBATE\nDE DOS\n\n1 Empieza así") == [
        "JURAMENTOS.—", "DESDE LA MURALLA.—", "COMBATE\n", "DE DOS\n\n", "1 Empieza así"]


def test_el_numero_de_un_parrafo_va_en_su_primera_frase():
    assert trozos("Fin del anterior.\n12 Comienza el párrafo. Sigue.") == [
        "Fin del anterior.\n", "12 Comienza el párrafo. ", "Sigue."]


@pytest.mark.parametrize("texto", ["", "Sin punto final", "  Espacio inicial. Y final.  \n\n",
                                   "Uno.\n\n\nDos.", "¡Ah!\n¿Eh?\n"])
def test_cubren_el_texto_sin_huecos_ni_solapes(texto):
    divididas = frases(texto)
    assert "".join(texto[a:b] for a, b in divididas) == texto
    assert all(a < b for a, b in divididas)
    assert all(b == c for (_, b), (c, _) in zip(divididas, divididas[1:]))


@pytest.mark.parametrize("ruta", sorted(TEXTOS.glob("*.txt")), ids=lambda r: r.stem)
def test_en_los_cantos_cubren_el_texto_y_son_deterministas(ruta):
    texto = ruta.read_text(encoding="utf-8")
    divididas = frases(texto)
    assert "".join(texto[a:b] for a, b in divididas) == texto
    assert divididas == frases(texto)
    assert not any(texto[a:b].isspace() for a, b in divididas)


def test_frase_de_encuentra_la_frase_de_una_cita_unica():
    texto = "Primera frase. La segunda tiene la cita buscada. Tercera."
    a, b = frase_de(texto, "la cita")
    assert texto[a:b] == "La segunda tiene la cita buscada. "


@pytest.mark.parametrize("cita", ["frase", "no está", ""])
def test_frase_de_falla_con_una_cita_repetida_o_ausente(cita):
    with pytest.raises(ValueError):
        frase_de("Una frase. Otra frase.", cita)


def test_frase_de_falla_si_la_cita_cruza_dos_frases():
    with pytest.raises(ValueError, match="cruza"):
        frase_de("Una frase. Otra más.", "frase. Otra")


def test_numeradas_marca_cada_frase_en_orden():
    assert numeradas("Uno. Dos.\nTres") == "[F1] Uno. [F2] Dos.\n[F3] Tres"
