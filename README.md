# Sistema agéntico de evaluación editorial de textos narrativos

Un lector automático al que le pides un informe de lectura —¿la trama es
coherente?, ¿los personajes son consistentes?, ¿hay agujeros argumentales?—
tiene el mismo problema de fondo que un corrector de estilo: no tiene memoria
fiable del resto de la obra. Puede señalar como contradicción algo que el
propio texto ya resolvió cien páginas antes, o dar por hecho objetivo lo que
no era sino la fanfarronada de un personaje.

Este proyecto construye la base que un sistema de evaluación editorial
necesita para no cometer ese error: **analiza** el texto, sin reescribirlo,
apoyándose en un canon fijado de antemano y no en lo que el modelo recuerde
a bulto del contexto. La v1 cubre dos de los ejes que miraría un lector
profesional de editorial: la consistencia interna y la voz. La estructura,
la trama, el ritmo o los temas quedan para el futuro (ver
[Estado del proyecto](#estado-del-proyecto-v1)).

La arquitectura tiene dos partes bien separadas — el diagrama las agrupa en
dos cajas para que se distingan a simple vista: **Bootstrapping**
(determinista) y **Runtime agéntico**. El borde continuo marca lo que
incluye la v1 y el discontinuo lo que queda como futuro:

![Arquitectura del sistema agéntico de evaluación editorial](docs/arquitectura.svg)

1. **Bootstrapping** (determinista, no agente): todo lo que correría una
   sola vez sobre la obra (y después, fragmento a fragmento, a medida que
   la obra crece). El pipeline de extracción, el almacén y la parte
   semántica del retriever están implementados:
   - **Fase 0a — taxonomía documental** *(implementado)*: identifica qué
     tipos de documento contiene la obra (narración, diálogo, documentos
     insertados, paratexto editorial...), a partir de fragmentos reales de
     esa obra, no de una lista genérica fija.
   - **Fase 0b — glosario calibrado** *(implementado)*: identifica
     personajes, lugares, pueblos, objetos y conceptos, fusionando las
     distintas formas en que la obra nombra al mismo referente (epítetos,
     patronímicos, apelativos). Es **incremental**: al añadir un fragmento
     nuevo, conserva todos los términos ya fijados y solo añade lo nuevo.
   - **Fase 1 — extracción con atribución** *(implementado)*: usa esa
     calibración como contexto y extrae hechos canónicos, marcando quién
     respalda cada uno: `narrador_documental` (el narrador o un documento),
     `testimonio_directo_narrador` (el narrador en primera persona, sin
     nada en juego) o `afirmacion_interesada` (alguien con algo que ganar
     en que se le crea, sin verificación independiente).
   - **Almacén — Postgres + pgvector** *(implementado)*: guarda lo
     anterior en dos formas — la prosa de la obra troceada en pasajes de
     ~380 tokens y vectorizada (para recuperación semántica) y las fichas
     canónicas de la Fase 1, ambas con su posición en el orden de lectura.
   - **Buscador del lector** *(implementado; en su banco con base de
     datos, 9 de 10 sin ninguna fuga)*: `recuperar.consultar` da en una sola respuesta los
     hechos más relevantes para una consulta y los pasajes más parecidos,
     con un **filtro anti-spoiler**: dado un punto de lectura, nunca
     devuelve nada posterior. Especificación en
     [`docs/buscador_lector.md`](docs/buscador_lector.md).
   - **Buscador híbrido del agente de Continuidad** *(implementado)*:
     hechos por entidad y búsqueda léxica sobre los hechos (texto completo
     de Postgres), fusionados por rango recíproco. Las vías y la fusión
     están en `buscador.py`, compartidas con el del lector. Sin filtro anti-spoiler,
     porque trabaja para el autor y le importa también lo que viene
     después. Su diseño salió del banco del agente: ver
     [`docs/buscador_hibrido.md`](docs/buscador_hibrido.md).
2. **Runtime agéntico** *(la v1 incluye dos agentes de los cuatro
   diseñados)*: los agentes consultan el almacén y producen un informe; no
   reescriben el texto.
   - **Continuidad** *(implementado, v1)*: `continuidad.py`, especificación
     en [`docs/agente_continuidad.md`](docs/agente_continuidad.md). Una
     herramienta del autor: dado un pasaje que se va a insertar, avisa de lo
     que contradice el canon, antes o después del punto de inserción. Solo
     un hecho del narrador puede fundar un aviso; lo que afirma un personaje
     da, como mucho, una nota. Usa el mismo modelo que el resto de fases.
     En su banco de 27 casos (Cantos III y IV), con el buscador híbrido y
     la posición de los hechos, detectó 14 de 16 contradicciones sin
     ningún aviso falso; en otro de 20 casos con cantos que no se habían
     usado para desarrollar (V y VI), 12 de 12 y ningún aviso falso.
   - **Voz y edición** *(implementado, v1)*:
     [`docs/agente_voz.md`](docs/agente_voz.md). Avisa de lo que se aparta
     de la voz de la obra, pero solo de lo que se puede medir en ella: las
     normas de la edición (en la Segalá, «á», «fué», el diálogo entre «»)
     y las palabras que la obra no usa nunca y que suenan anacrónicas o
     coloquiales en ella.
   - **Informe para el autor** *(implementado)*: `revisar.py` pasa un
     pasaje nuevo por Continuidad y por Voz y edición y reúne sus informes.
     No añade criterio propio; si un agente falla, el informe lo dice y el
     otro sigue.
   - **Estructura y ritmo, crítica de conjunto** *(futuro)*: los otros dos
     agentes del diseño, y el grafo (LangGraph) que integraría los cuatro
     en un informe de análisis editorial.

## Por qué calibrar antes de extraer

Pedirle a un modelo que extraiga personajes y hechos directamente funciona,
hasta que ejecutas el mismo fragmento dos veces y decide categorías distintas,
o segmenta el mismo personaje bajo dos nombres como si fueran dos entidades.

Por eso el pipeline calibra primero, específicamente para la obra que se le
dé — sin listas fijas inventadas a mano. Cada fase de la Fase 0/1 anterior
corresponde a un script:

| Fase | Script | Detalle |
|---|---|---|
| 0a | `calibrar_taxonomia.py` | Una pasada suele bastar: los marcadores de tipo documental (mayúsculas, notas al pie, etiquetas de hablante) son explícitos. |
| 0b | `calibrar_glosario.py` | Ejecuta N pasadas independientes (por defecto 3) y reconcilia por mayoría, registrando el disenso en vez de ocultarlo — la categoría de una entidad es más ambigua y el modelo no converge igual dos veces. Si la obra ya tiene glosario, solo calibra los fragmentos nuevos y no toca lo ya fijado (`--desde-cero` para recalibrar todo). |
| 1 | `extraer_canon.py` | Carga la calibración de 0a y 0b como contexto del prompt de sistema, con prompt caching para no volver a pagar ese contexto en cada fragmento. |

## Caso de estudio: Canto I de la Ilíada

`data/ejemplos/iliada-canto-i/` contiene el fragmento fuente
(`iliada_canto_i.txt`, traducción en prosa del siglo XIX) y la calibración
real (Fases 0a y 0b) ejecutada sobre él — un texto ajeno a cualquier obra
propia, usado como caso de prueba neutral para comprobar que el sistema no
está sobreajustado a un único estilo o estructura narrativa.

Resultados destacables:

- La Fase 0a distinguió, sin que se le pidiera explícitamente, entre la
  narración del poema y el aparato editorial de la edición (encabezados de
  canto, pies de ilustración) — con confianza más baja para este último,
  correctamente, por ser un añadido del editor y no del poema.
- La Fase 0b fusionó correctamente cinco formas distintas de referirse a
  Agamenón ("Atrida", "Atrida Agamenón", "hijo de Atreo", "rey de hombres
  Agamenón"...) en las tres pasadas, sin disenso.
- También registró un desacuerdo real: el término "hecatombe" se dividió
  entre las pasadas que lo clasificaron como objeto ritual concreto y las
  que lo trataron como concepto abstracto — ver
  `discrepancias_calibracion.json`. Ambigüedad legítima del texto, no ruido
  del modelo.

## Estructura del repo

```
src/
  calibrar_taxonomia.py   # Fase 0a
  calibrar_glosario.py    # Fase 0b
  extraer_canon.py        # Fase 1
  frases.py               # División en frases: posición de cada hecho en su fragmento
  poblar_almacen.py       # Fase 2: carga en Postgres + pgvector
  recuperar.py            # Búsqueda con filtro anti-spoiler (buscador del lector)
  buscador.py             # Vías de hechos y fusión, comunes a los dos buscadores
  continuidad.py          # Agente de Continuidad v1 y su buscador híbrido
  voz.py                  # Agente de Voz y edición v1 (docs/agente_voz.md)
  revisar.py              # Informe para el autor: Continuidad + Voz y edición
docs/
  agente_continuidad.md   # Especificación del agente de Continuidad
  buscador_hibrido.md     # Especificación del buscador, con la medida que lo decidió
  buscador_lector.md      # Especificación del buscador del lector
  agente_voz.md           # Especificación del agente de Voz y edición
  posicion_hechos.md      # Posición de los hechos en el texto, con sus resultados
  cantos_v_vi.md          # Medición con cantos no usados para desarrollar
tests/
  SPECS.md                # Qué debe cumplir cada fase y qué prueba lo comprueba
  continuidad/            # Banco de casos del agente de Continuidad
  voz/                    # Banco de casos del agente de Voz y edición
  posiciones/             # Banco de precisión de la posición de los hechos
  medidas.py              # Qué almacén, glosario y banco usa cada medida
  fijos/                  # Cantos I-VI de la Ilíada y respuestas reales de Claude
data/
  ejemplos/
    iliada-canto-i/       # Salida real de calibración sobre el Canto I
  <obra>/exports/         # (no versionado) salida de tus propias ejecuciones
```

## Uso

Requiere Python 3.11+, [`uv`](https://github.com/astral-sh/uv), y una
`ANTHROPIC_API_KEY` en el entorno.

```bash
# Fase 0a — taxonomía documental (una pasada suele bastar)
uv run python src/calibrar_taxonomia.py --obra=mi_obra --n=1 data/novelas/fragmento.txt

# Fase 0b — glosario calibrado (varias pasadas + reconciliación).
# La primera vez calibra desde cero; las siguientes, solo los fragmentos nuevos.
uv run python src/calibrar_glosario.py --obra=mi_obra --n=3 data/novelas/fragmento.txt

# Fase 1 — extracción con atribución (usa la config generada arriba)
# --orden=N es la posición de lectura de este fragmento en la obra
uv run python src/extraer_canon.py --obra=mi_obra --orden=1 data/novelas/fragmento.txt

# Fase 2 — carga en el Almacén (ver INSTALL.md)
uv run python src/poblar_almacen.py --obra=mi_obra --exports=data/mi_obra/exports

# Búsqueda: lo que se sabe hasta el final del fragmento 1, sin spoilers
uv run python src/recuperar.py --obra=mi_obra --hasta-fragmento=1 "consulta"

# Continuidad: qué contradice el canon un pasaje que se insertaría en el
# carácter 12345 del fragmento 4
uv run python src/continuidad.py --obra=mi_obra --orden=4 --char=12345 --fichero=pasaje.txt
# Por defecto busca por entidades y léxica, con un tope de 60 hechos.
# Se pueden elegir otras vías (docs/buscador_hibrido.md) y otro tope:
uv run python src/continuidad.py --obra=mi_obra --orden=4 --char=12345 --fichero=pasaje.txt \
    --vias=entidades,entorno,lexica --tope=200

# Las dos revisiones del autor juntas (o solo algunas, con --agentes=voz)
uv run python src/revisar.py --obra=mi_obra --orden=4 --char=12345 --fichero=pasaje.txt

# Voz y edición: normas de la edición y palabras ajenas a la obra
uv run python src/voz.py --obra=mi_obra --orden=4 --char=12345 --fichero=pasaje.txt
```

Cada obra escribe en su propia carpeta, `data/<obra>/exports/`. Si
`extraer_canon.py` no encuentra la config de la Fase 0, avisa por consola y
extrae igualmente, sin esa ayuda.

## Pruebas

Tres niveles, de más rápido a más caro (detalle en
[`tests/SPECS.md`](tests/SPECS.md)). La suite rápida se ejecuta en cada PR
y en cada push a `main` (GitHub Actions, Python 3.11 y 3.13):

```bash
uv pip install -r requirements-dev.txt

# Rápido (segundos): sin base de datos ni API. Incluye las fases que
# llaman a Claude, con respuestas reales grabadas en tests/fijos/.
uv run pytest

# Con base de datos (Postgres + pgvector): carga, recarga y filtro anti-spoiler.
# Crea su propia base de datos, almacen_test; nunca toca almacen.
uv run pytest --db

# Contra la API real (con coste): las mismas specs sobre respuestas nuevas.
uv run pytest --api tests/api

# Banco del agente de Continuidad (base de datos + API real, 27 llamadas).
uv run pytest --db --api tests/continuidad

# ... llamando solo en los casos cuyo contexto cambió respecto a la
# respuesta grabada (al cambiar el buscador).
NOVELA_BANCO_SOLO_CAMBIADOS=1 uv run pytest --db --api tests/continuidad

# El mismo banco con los seis cantos cargados (M2) y el banco nuevo de los
# Cantos V y VI (M3): docs/cantos_v_vi.md
NOVELA_MEDIDA=M3 uv run pytest --db --api tests/continuidad

# Banco del agente de Voz y edición (solo API, sin base de datos).
uv run pytest --api tests/voz

# Informe del buscador: cobertura del contexto por combinación de vías,
# sin API (.cache/continuidad/buscador.txt).
uv run pytest --db -s tests/continuidad/test_contexto_db.py -k buscador
```

## Estado del proyecto: v1

La v1 es un **revisor de continuidad y de voz**. Extrae los hechos de una
obra, los guarda con quién los afirma y en qué punto del texto están, y ante
un pasaje nuevo avisa de lo que los contradice y de lo que se aparta de la
voz de la obra. El informe editorial completo del diseño inicial queda como
futuro.

### Resultados

Medido con la Ilíada (traducción de Segalá), con base de datos y API. Cada
banco y su umbral se fijaron antes de medir.

| Banco | Resultado | Umbral | |
|---|---|---|---|
| Continuidad, cantos no usados para desarrollar (V-VI) | **12/12**, 0 avisos falsos | ≥ 10/12, ≤ 1 | Cumple |
| Continuidad, Cantos III-IV, con I-IV en el almacén | **14/16**, 0 avisos falsos | ≥ 13/16, ≤ 1 | Cumple |
| Continuidad, los mismos casos, con I-VI en el almacén | **13/16** en dos pasadas, 0 avisos falsos | ≥ 13/16, ≤ 1 | Cumple, en el límite |
| Posición de los hechos, Cantos I-IV | 44/48 | ≥ 90 % | Cumple |
| Posición de los hechos, Cantos V-VI | 20/20 | ≥ 90 % | Cumple |
| Voz y edición | normas 4/4, léxico 6/6, 0 avisos falsos | léxico ≥ 5/6, ≤ 1 | Cumple |
| Buscador del lector | 9/10, ninguna fuga | 10/10 y ninguna fuga | **No cumple** |

Detalle en [`docs/cantos_v_vi.md`](docs/cantos_v_vi.md),
[`docs/agente_continuidad.md`](docs/agente_continuidad.md),
[`docs/posicion_hechos.md`](docs/posicion_hechos.md),
[`docs/agente_voz.md`](docs/agente_voz.md) y
[`docs/buscador_lector.md`](docs/buscador_lector.md).

### Qué no demuestran

- **Los bancos son pequeños.** El de los cantos nuevos tiene 12
  contradicciones y 8 casos limpios.
- **Claude está en los dos lados**: redactó los casos del banco nuevo y es
  también el modelo del agente.
- **El modelo ya conoce la Ilíada.** Una obra inédita puede dar otro
  resultado.
- **Falta la comparación con la alternativa sencilla**: dar al modelo el
  texto completo y preguntarle qué contradice el pasaje. Mientras no se
  haga, no se puede afirmar que este sistema la mejore.

### Fallos conocidos

- **S03** (Continuidad): la herida de Menelao llega al contexto y el agente
  no avisa de ella.
- **S12** (Continuidad): el agente ve la contradicción, pero cita un hecho
  vecino al esperado, y el banco lo cuenta como fallo.
- **E02c** (buscador del lector): una pregunta que no nombra a nadie no
  encuentra su respuesta.

### Futuro

Nada de esto está construido:

- los agentes de Estructura y ritmo y de Crítica de conjunto, y el grafo
  (LangGraph) que los integraría;
- la comparación con la alternativa sencilla;
- descartar los hechos de un tramo reescrito (hoy, el canon conserva los de
  la versión antigua);
- trazas de las llamadas (LangFuse) y extracción por lotes (Batch API);
- el Canto XIII, con una incoherencia real de la obra: Pilémenes muere en el
  V y reaparece vivo.

## Licencia

MIT. Ver [LICENSE](LICENSE).
