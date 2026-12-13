# Respuestas reales de Claude sobre la Ilíada (Cantos I y II)

Copias congeladas de lo que devolvió `claude-sonnet-4-6` el 2026-10-03 al
ejecutar las fases 0a, 0b y 1 sobre los Cantos I y II de `tests/fijos/textos/`
(traducción de Segalá). Sirven para probar todo lo que
el código hace con las respuestas del modelo sin llamar a la API.

| Fichero | Qué es |
|---|---|
| `calibracion_pasada_{1,2,3}.json` | Respuestas en bruto de las 3 pasadas de `calibrar_glosario.py` |
| `personajes_obra.json`, `lugares_obra.json`, `glosario_obra.json`, `discrepancias_calibracion.json` | Lo que `calibrar_glosario.py` generó a partir de esas 3 pasadas |
| `taxonomia_pasada_1.json` | Respuesta en bruto de `calibrar_taxonomia.py` (`--n=1`) |
| `tipos_documentales_obra.json` | Copia de la pasada única, como la escribe `calibrar_taxonomia.py` |
| `respuestas_canon/000N.json` | Respuesta en bruto de `extraer_canon.py` para el canto N (sin `orden_fragmento`, `ruta_fragmento_origen`, `char_inicio`, `char_fin` ni `posicion_dudosa`, que añade el script). Reextraída el 2026-12-13; ver abajo |

**Las calibraciones no se regeneran.** Documentan cómo era la salida en
esa fecha.

**Reextracción del canon (2026-12-13).** `respuestas_canon/` se volvió a
extraer con `claude-sonnet-4-6` cuando el prompt pasó a pedir el rango de
frases de cada hecho (`docs/posicion_hechos.md`). Se usaron el glosario,
los personajes y los lugares de `../iliada_cantos_iii_iv/` (el glosario
tras el Canto IV), y la taxonomía (`tipos_documentales_obra.json`) de esta
carpeta. Las cuatro respuestas de los Cantos I-IV salieron de la misma
tanda. Frente al canon anterior (del 2026-10-03): el Canto I pasa de 88 a
95 hechos y el II de 98 a 99. Los índices de los hechos cambian, y por eso
los bancos citan tramos de texto y no hechos.
