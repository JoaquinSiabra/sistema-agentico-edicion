"""
poblar_almacen.py

Fase 2 del bootstrapping: cargar en el Almacén (Postgres + pgvector) la
doble representación de la obra.

  (a) PROSA VECTORIZADA: el texto de cada fragmento, troceado en pasajes
      de ~400 tokens con un embedding cada uno, para recuperación
      semántica ("qué pasajes hablan de X"). No se vectoriza el fragmento
      entero: e5 trunca a 512 tokens y solo representaría su comienzo.
  (b) FICHAS CANÓNICAS: los hechos_canonicos ya extraídos en la Fase 1
      (extraer_canon.py), con su momento_canonico y atribución, para
      filtrado estructurado — la base del filtro anti-spoiler que usará
      el retriever híbrido (fase siguiente, no implementada aquí).

Ambas representaciones comparten la misma clave de orden de lectura
(orden_fragmento, orden_en_fragmento -> posicion_global) para que el
filtrado anti-spoiler sea un WHERE posicion_global <= N, sin re-derivar
el orden narrativo en tiempo de consulta.

PRERREQUISITO — cambio necesario en extraer_canon.py:
Este script asume que la Fase 1 ya NO sobreescribe siempre un único
canon_fragmento.json, sino que escribe un fichero POR FRAGMENTO bajo
    data/<obra>/exports/canon/{orden:04d}.json
y que cada uno incluye dos claves que el esquema actual no trae:
    "orden_fragmento":      <int>   posición de lectura de este fragmento
    "ruta_fragmento_origen": "<ruta al .txt que se le pasó al modelo>"
Sin esas dos claves no hay ni orden ni texto que vectorizar. Es un cambio
pequeño y localizado (los detalles van en el mensaje, no en este fichero,
para no mezclar Fase 1 y Fase 2 en el mismo script).

EMBEDDINGS — modelo local (sentence-transformers,
intfloat/multilingual-e5-large, 1024 dim) en vez de una API de pago: la
obra es un corpus pequeño (una novela), así que el coste en CPU del N100
es asumible como proceso por lotes, no interactivo, y no añade
dependencia de red ni coste variable. Si el volumen crece o la latencia
de indexado molesta, la alternativa es Voyage AI (voyage-3) a cambio de
red + coste por token — cambiar de modelo implica migrar la columna
`embedding` (dimensión fija en schema.sql) y reindexar.

Uso:
    uv run python src/poblar_almacen.py --obra=nombre_obra \
        --exports=data/nombre_obra/exports
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

import psycopg2

if TYPE_CHECKING:
    # Import diferido: sentence_transformers tarda ~10 s en cargar y
    # solo hace falta para el modelo, no para trocear ni filtrar.
    from sentence_transformers import SentenceTransformer

MODELO_EMBEDDING = "intfloat/multilingual-e5-large"
DSN_DEFAULT = "dbname=almacen user=editor password=editor_dev host=localhost port=5432"


def cargar_modelo() -> SentenceTransformer:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(MODELO_EMBEDDING)


def embed_pasajes(modelo: SentenceTransformer, textos: list[str]) -> list[list[float]]:
    # Convención e5: prefijo "passage: " para texto indexado. El futuro
    # retriever deberá usar "query: " para el texto de la consulta —
    # mezclar los dos prefijos es el error más común con esta familia
    # de modelos y degrada silenciosamente la similitud.
    return modelo.encode(
        [f"passage: {t}" for t in textos], normalize_embeddings=True, batch_size=16,
    ).tolist()


# Límite de e5 = 512 tokens, incluidos los especiales y el prefijo
# "passage: ". 380 deja margen porque la suma de tokens por frase sueltas
# aproxima (no iguala) los del pasaje unido.
TOKENS_POR_PASAJE = 380
TOKENS_SOLAPE = 60  # contexto compartido entre pasajes contiguos

# Corte tras fin de frase (con comillas/paréntesis de cierre) o salto de línea.
_FIN_DE_FRASE = re.compile(r"[.!?…][»\"”’)]*(?=\s)|\n")


def _frases(texto: str) -> list[tuple[int, int]]:
    """Spans (inicio, fin) de cada frase no vacía, sobre el texto original."""
    spans, inicio = [], 0
    for m in _FIN_DE_FRASE.finditer(texto):
        spans.append((inicio, m.end()))
        inicio = m.end()
    spans.append((inicio, len(texto)))
    resultado = []
    for a, b in spans:
        while a < b and texto[a].isspace():
            a += 1
        while b > a and texto[b - 1].isspace():
            b -= 1
        if a < b:
            resultado.append((a, b))
    return resultado


def trocear(modelo: SentenceTransformer, texto: str) -> list[tuple[int, int]]:
    """Agrupa frases en pasajes de ~TOKENS_POR_PASAJE tokens, con solape de
    ~TOKENS_SOLAPE. Devuelve spans (inicio_char, fin_char) sobre `texto`.
    Una frase que por sí sola excede el límite se corta por palabras."""
    tokenizador = modelo.tokenizer

    def n_tokens(a: int, b: int) -> int:
        return len(tokenizador(texto[a:b], add_special_tokens=False)["input_ids"])

    unidades = []  # (inicio, fin, tokens)
    for a, b in _frases(texto):
        t = n_tokens(a, b)
        if t <= TOKENS_POR_PASAJE:
            unidades.append((a, b, t))
            continue
        # Frase gigante: partir por palabras en trozos que quepan.
        palabras = [m.span() for m in re.finditer(r"\S+", texto[a:b])]
        inicio_trozo = 0
        while inicio_trozo < len(palabras):
            fin_trozo = inicio_trozo + 1
            while (fin_trozo < len(palabras) and n_tokens(
                    a + palabras[inicio_trozo][0], a + palabras[fin_trozo][1]) <= TOKENS_POR_PASAJE):
                fin_trozo += 1
            ia, ib = a + palabras[inicio_trozo][0], a + palabras[fin_trozo - 1][1]
            unidades.append((ia, ib, n_tokens(ia, ib)))
            inicio_trozo = fin_trozo

    pasajes, actual = [], []
    for unidad in unidades:
        if actual and sum(u[2] for u in actual) + unidad[2] > TOKENS_POR_PASAJE:
            pasajes.append((actual[0][0], actual[-1][1]))
            # Arrastrar las últimas frases como solape, sin pasarse.
            solape, tokens = [], 0
            for u in reversed(actual):
                if tokens + u[2] > TOKENS_SOLAPE:
                    break
                solape.insert(0, u)
                tokens += u[2]
            actual = solape
        actual.append(unidad)
    if actual:
        pasajes.append((actual[0][0], actual[-1][1]))
    return pasajes


def obtener_o_crear_obra(cur, slug: str) -> int:
    cur.execute("SELECT id FROM obras WHERE slug = %s", (slug,))
    fila = cur.fetchone()
    if fila:
        return fila[0]
    cur.execute(
        "INSERT INTO obras (slug, titulo) VALUES (%s, %s) RETURNING id",
        (slug, slug),
    )
    return cur.fetchone()[0]


def guardar_entidad(
    cur, obra_id: int, termino: str, categoria: str,
    alias=None, variantes=None, confianza=None,
) -> int:
    """Inserta la entidad o, si el término ya existe, la actualiza: la
    calibración incremental añade alias y variantes a términos ya fijados,
    y sin actualizar se quedarían fuera de la base de datos."""
    cur.execute(
        """INSERT INTO entidades (obra_id, termino, categoria, alias, variantes, confianza)
           VALUES (%s, %s, %s, %s, %s, %s)
           ON CONFLICT (obra_id, termino) DO UPDATE
               SET categoria = EXCLUDED.categoria,
                   alias     = EXCLUDED.alias,
                   variantes = EXCLUDED.variantes,
                   confianza = EXCLUDED.confianza
           RETURNING id""",
        (obra_id, termino, categoria, alias or [], variantes or [], confianza),
    )
    return cur.fetchone()[0]


def cargar_glosario(cur, obra_id: int, directorio_exports: Path) -> None:
    """Carga personajes/lugares/glosario calibrados (Fase 0b) como
    entidades. Idempotente: guardar_entidad no duplica si el término ya
    existe, solo lo actualiza, así que este script se puede relanzar sin
    miedo tras una nueva pasada de calibración."""
    ficheros = [
        ("personajes_obra.json", "persona"),
        ("lugares_obra.json", "lugar"),
        ("glosario_obra.json", None),  # la categoría viene del propio registro
    ]
    total = 0
    for nombre, categoria_por_defecto in ficheros:
        ruta = directorio_exports / nombre
        if not ruta.exists():
            print(f"  Aviso: no se encontró {ruta}; sigo sin esas entidades.")
            continue
        entradas = json.loads(ruta.read_text(encoding="utf-8"))
        for entrada in entradas:
            categoria = entrada.get("categoria") or categoria_por_defecto
            guardar_entidad(
                cur, obra_id,
                termino=entrada["termino"],
                categoria=categoria,
                alias=entrada.get("alias"),
                variantes=entrada.get("variantes"),
                confianza=entrada.get("confianza"),
            )
            total += 1
    print(f"  {total} entidades cargadas desde el glosario calibrado.")


def indexar_menciones(
    cur, tabla: str, columna_fk: str, id_padre: int,
    obra_id: int, nombres: list[str],
) -> None:
    """Vincula un fragmento con las entidades que menciona, por
    coincidencia exacta de término canónico. Heurística v1: no resuelve
    variantes que el glosario no haya registrado como tales todavía.
    Suficiente para no bloquear el resto del Almacén — revisar
    empíricamente si hace falta un matching más laxo."""
    for nombre in nombres or []:
        cur.execute(
            "SELECT id FROM entidades WHERE obra_id = %s AND termino = %s",
            (obra_id, nombre),
        )
        fila = cur.fetchone()
        if not fila:
            continue
        cur.execute(
            f"""INSERT INTO {tabla} ({columna_fk}, entidad_id)
                VALUES (%s, %s) ON CONFLICT DO NOTHING""",
            (id_padre, fila[0]),
        )


def resolver_ruta(ruta: str) -> Path:
    """La ruta del texto se guarda absoluta, con el formato del sistema que
    ejecutó extraer_canon.py. Si no existe tal cual, prueba su equivalente
    entre Windows (C:\\...) y WSL (/mnt/c/...): la extracción se ejecuta en
    Windows y la ingesta en WSL."""
    if Path(ruta).exists():
        return Path(ruta)
    windows = re.match(r"^([A-Za-z]):[\\/](.*)$", ruta)
    if windows:
        unidad, resto = windows.groups()
        return Path(f"/mnt/{unidad.lower()}/{resto.replace(chr(92), '/')}")
    wsl = re.match(r"^/mnt/([a-z])/(.*)$", ruta)
    if wsl:
        unidad, resto = wsl.groups()
        return Path(f"{unidad.upper()}:/{resto}")
    return Path(ruta)


def cargar_fragmento(
    cur, modelo: SentenceTransformer, obra_id: int,
    canon_json: dict, orden_fragmento: int,
) -> int:
    ruta_origen = canon_json.get("ruta_fragmento_origen")
    if not ruta_origen or not resolver_ruta(ruta_origen).exists():
        raise FileNotFoundError(
            f"canon fragmento {orden_fragmento}: 'ruta_fragmento_origen' ausente "
            f"o no encontrada ({ruta_origen}). Sin el texto no se puede vectorizar."
        )
    texto = resolver_ruta(ruta_origen).read_text(encoding="utf-8")

    cur.execute(
        """INSERT INTO fragmentos
               (obra_id, orden_fragmento, tipo_documental, texto, ruta_origen)
           VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT (obra_id, orden_fragmento) DO UPDATE
               SET tipo_documental = EXCLUDED.tipo_documental,
                   texto           = EXCLUDED.texto,
                   ruta_origen     = EXCLUDED.ruta_origen
           RETURNING id""",
        (obra_id, orden_fragmento, canon_json.get("tipo_documental"),
         texto, ruta_origen),
    )
    fragmento_id = cur.fetchone()[0]

    # Idempotencia: el UPSERT de arriba conserva el id, así que el CASCADE
    # no limpia los pasajes viejos — hay que borrarlos a mano.
    cur.execute("DELETE FROM pasajes WHERE fragmento_id = %s", (fragmento_id,))
    spans = trocear(modelo, texto)
    embeddings = embed_pasajes(modelo, [texto[a:b] for a, b in spans])
    for indice, ((a, b), embedding) in enumerate(zip(spans, embeddings)):
        cur.execute(
            """INSERT INTO pasajes
                   (obra_id, fragmento_id, orden_en_fragmento, posicion_global,
                    inicio_char, fin_char, texto, embedding)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (obra_id, fragmento_id, indice, orden_fragmento * 10000 + indice,
             a, b, texto[a:b], embedding),
        )

    menciones = (
        (canon_json.get("personajes") or [])
        + (canon_json.get("lugares") or [])
        + (canon_json.get("organizaciones") or [])
        + (canon_json.get("objetos") or [])
    )
    indexar_menciones(cur, "fragmento_entidad", "fragmento_id", fragmento_id, obra_id, menciones)

    return fragmento_id


def cargar_hechos(
    cur, obra_id: int, fragmento_id: int, orden_fragmento: int, hechos: list[dict],
) -> None:
    # Idempotencia: el script relee todo canon/*.json en cada ejecución, así
    # que sin esto los hechos de fragmentos ya cargados se duplicarían.
    cur.execute("DELETE FROM hechos_canonicos WHERE fragmento_id = %s", (fragmento_id,))
    for indice, hecho in enumerate(hechos):
        atribucion = hecho.get("atribucion", {})
        atribucion_tipo = atribucion.get("tipo")
        personaje_nombre = atribucion.get("personaje")

        atribucion_personaje_id = None
        if personaje_nombre:
            cur.execute(
                "SELECT id FROM entidades WHERE obra_id = %s AND termino = %s",
                (obra_id, personaje_nombre),
            )
            fila = cur.fetchone()
            atribucion_personaje_id = fila[0] if fila else None

        posicion_global = orden_fragmento * 10000 + indice

        cur.execute(
            """INSERT INTO hechos_canonicos
                   (obra_id, fragmento_id, orden_en_fragmento, posicion_global,
                    hecho, momento_canonico, atribucion_tipo, atribucion_personaje_id,
                    char_inicio, char_fin, posicion_dudosa)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (obra_id, fragmento_id, indice, posicion_global,
             hecho["hecho"], hecho["momento_canonico"], atribucion_tipo,
             atribucion_personaje_id, hecho.get("char_inicio"), hecho.get("char_fin"),
             bool(hecho.get("posicion_dudosa", False))),
        )


def poblar(conexion, modelo: SentenceTransformer, obra: str, directorio_exports: Path) -> None:
    """Carga glosario, fragmentos, pasajes y hechos de una obra en una sola
    transacción: o entra todo o no entra nada."""
    directorio_canon = directorio_exports / "canon"
    if not directorio_canon.exists():
        raise SystemExit(
            f"No existe {directorio_canon}. Este script espera un JSON por "
            f"fragmento ahí dentro (ver prerrequisito en el docstring), no "
            f"el canon_fragmento.json único que produce extraer_canon.py hoy."
        )

    conexion.autocommit = False
    try:
        with conexion.cursor() as cur:
            obra_id = obtener_o_crear_obra(cur, obra)

            print("Cargando glosario calibrado (Fase 0b)...")
            cargar_glosario(cur, obra_id, directorio_exports)

            ficheros_canon = sorted(directorio_canon.glob("*.json"))
            print(f"Cargando {len(ficheros_canon)} fragmentos de canon (Fase 1)...")
            for ruta in ficheros_canon:
                canon_json = json.loads(ruta.read_text(encoding="utf-8"))
                orden_fragmento = canon_json.get("orden_fragmento")
                if orden_fragmento is None:
                    raise ValueError(f"{ruta} no trae 'orden_fragmento'.")

                fragmento_id = cargar_fragmento(cur, modelo, obra_id, canon_json, orden_fragmento)
                cargar_hechos(
                    cur, obra_id, fragmento_id, orden_fragmento,
                    canon_json.get("hechos_canonicos", []),
                )
                cur.execute("SELECT count(*) FROM pasajes WHERE fragmento_id = %s", (fragmento_id,))
                print(f"  fragmento {orden_fragmento}: {ruta.name} cargado "
                      f"({cur.fetchone()[0]} pasajes).")

        conexion.commit()
        print("Almacén poblado.")
    except Exception:
        conexion.rollback()
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--obra", required=True, help="slug de la obra, p.ej. 'iliada'")
    parser.add_argument(
        "--exports", required=True,
        help="directorio data/<obra>/exports producido por la Fase 0/1",
    )
    parser.add_argument("--dsn", default=DSN_DEFAULT)
    args = parser.parse_args()

    print("Cargando modelo de embeddings (puede tardar la primera vez)...")
    modelo = cargar_modelo()

    conexion = psycopg2.connect(args.dsn)
    try:
        poblar(conexion, modelo, args.obra, Path(args.exports))
    finally:
        conexion.close()


if __name__ == "__main__":
    main()
