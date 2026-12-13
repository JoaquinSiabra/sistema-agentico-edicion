# Respuestas reales de Claude sobre la Ilíada (Cantos III y IV)

Continuación de `../iliada_cantos_i_ii/`: lo que devolvió `claude-sonnet-4-6`
al incorporar los Cantos III (2026-10-12) y IV (2026-10-18) de la traducción
de Segalá con la calibración incremental. Son los datos del agente de
Continuidad (`docs/agente_continuidad.md`, banco en `../continuidad/`).

| Fichero | Qué es |
|---|---|
| `calibracion_iliada_canto_iii_pasada_{1,2,3}.json` | Respuestas en bruto de la calibración incremental del Canto III (prompt anterior a la separación de epítetos: sin campo `epitetos`) |
| `calibracion_iliada_canto_iv_pasada_{1,2,3}.json` | Ídem del Canto IV, ya con `epitetos` |
| `personajes_obra.json`, `lugares_obra.json`, `glosario_obra.json`, `discrepancias_calibracion.json` | Glosario de la obra tras el Canto IV (ver abajo cómo se llegó a él) |
| `respuestas_canon/000{3,4}.json` | Respuesta en bruto de `extraer_canon.py` para los Cantos III y IV (sin `orden_fragmento`, `ruta_fragmento_origen`, `char_inicio`, `char_fin` ni `posicion_dudosa`). Reextraída el 2026-12-13; ver abajo |

Cómo se llegó al glosario, en orden:

1. Glosario de los Cantos I-II recalibrado y Canto III incorporado (2026-10-12).
2. Saneado con `calibrar_glosario.py --sanear`: 4 formas compartidas
   retiradas a discrepancias; 53 epítetos revisados a mano y pasados con
   `--epitetos` de alias a `epitetos`.
3. Canto IV incorporado, con la corrección del orden de `incorporar`
   (PR #7).

**Reextracción del canon (2026-12-13).** `respuestas_canon/` se volvió a
extraer con `claude-sonnet-4-6` cuando el prompt pasó a pedir el rango de
frases de cada hecho (`docs/posicion_hechos.md`). Se usaron el glosario,
los personajes y los lugares de esta carpeta (el glosario tras el Canto
IV), y la taxonomía de `../iliada_cantos_i_ii/`. Salieron de la misma tanda
que los Cantos I-II. Frente al canon anterior, el Canto III pasa de 59 a 69
hechos y el IV se queda en 75. Los índices de los hechos cambian, y los
bancos citan tramos de texto en vez de hechos.

Sin retoques manuales: las respuestas son tal cual. El canon anterior
tenía uno: en `0004.json` el modelo escribió «Eritogenia» y se corrigió a
mano a «Tritogenia». En la reextracción, la lista de personajes de
`0004.json` no trae ni una forma ni la otra; trae solo «Minerva». Se deja
así.

**Las calibraciones no se regeneran.**
