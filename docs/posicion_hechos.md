# Posición de los hechos en el texto — especificación v1

Bancos fijados el 2026-12-13, antes de programar:
`tests/fijos/continuidad/casos.json` y `tests/fijos/lector/casos.json`
(migrados a tramos del texto) y `tests/fijos/posiciones/casos.json` (nuevo).
No se modifican para que el código los pase.

## El problema

El almacén sabe en qué fragmento está cada hecho, pero no en qué punto del
fragmento. Dentro de un mismo canto no se sabe si un hecho va antes o
después de un pasaje. Los bancos lo han medido:

- **Continuidad**: D01 y D02 se detectan con la dirección cambiada, y C02
  es un aviso falso entre dos momentos distintos de la misma escena (Helena
  teje en el palacio; después está en la torre).
- **Lector**: con el punto de lectura a mitad de canto, los hechos del canto
  en curso no pueden llegar (P02, 0 de 2).
- **Reescrituras**: si el pasaje sustituye a texto existente, el canon
  conserva los hechos de la versión antigua y no hay forma de descartarlos.

## Decisiones v1

1. **Cada hecho guarda `char_inicio` y `char_fin` dentro de su fragmento.**
   La posición es relativa al fragmento: añadir un fragmento no mueve nada
   de lo anterior, y cambiar el texto de uno solo obliga a reextraer ese.
   El proceso sigue siendo acumulativo.
2. **La posición sale de la misma llamada de extracción.** El fragmento
   entra dividido en frases marcadas (`[F1]`, `[F2]`...) y cada hecho
   devuelve el rango de frases que lo sostiene. El modelo no cuenta
   caracteres: elige frases, y el paso a caracteres es determinista.
3. **Detrás de la posición, una regla que no depende del modelo.** Un rango
   que no existe deja el hecho sin posición. Un hecho que no comparte
   ninguna raíz de contenido con sus frases (sin contar los nombres de
   entidad, que aparecen en muchas) queda como `posicion_dudosa`.
4. **Los bancos citan texto, no hechos.** Un caso ya no dice «se espera el
   hecho 3.15», que cambia en cada reextracción, sino un tramo del texto:
   `{orden, verso, cita}`. La cita es un trozo literal y único del
   fragmento, y el tramo es la frase que la contiene. Un hecho cubre el
   tramo si su posición se solapa con esa frase. `verso` es el comienzo del
   párrafo, solo para leerlo. Así los bancos sobreviven a la reextracción y
   valen para una obra sin números de verso.
5. **Se reextraen los Cantos I-IV** con el glosario actual. El canon nuevo
   sustituye al de `tests/fijos/*/respuestas_canon/`, y las respuestas
   grabadas de los bancos se vuelven a grabar.
6. **Las reescrituras quedan para la v2.** Con la posición basta descartar
   los hechos cuyo rango cae dentro del tramo sustituido, pero no entra en
   esta versión.

## Flujo

### 1. Frases (`src/frases.py`)

- `frases(texto)` → lista de `(inicio, fin)` en caracteres que cubre el
  texto sin huecos ni solapes. Corta tras `.`, `?` o `!` seguidos de espacio
  o salto de línea, tras `.—` y en cada salto de párrafo. Nada propio de la
  Ilíada: el número de verso de un párrafo va en su primera frase.
- `frase_de(texto, cita)` → la frase que contiene la cita. Error si la cita
  no aparece exactamente una vez.

### 2. Extracción (`extraer_canon.py`)

Cada hecho devuelve además `"frases": [inicio, fin]` (extremos incluidos).
Se mantiene `momento_canonico`. Validación:

| Caso | Resultado |
|---|---|
| Rango fuera de `1 ≤ inicio ≤ fin ≤ N` | Hecho sin posición |
| Ninguna raíz de contenido en común con sus frases | `posicion_dudosa = true` |
| Más de 15 frases | Se cuenta en el informe |

`char_inicio` es el comienzo de la frase inicial y `char_fin` el final de
la frase final.

### 3. Almacén

`hechos_canonicos` gana `char_inicio int NULL`, `char_fin int NULL` y
`posicion_dudosa boolean NOT NULL DEFAULT false`, con
`CHECK (char_inicio <= char_fin)`. Un fichero de migración con el `ALTER`
equivalente sirve para el almacén real. `poblar_almacen.py` carga las
posiciones.

### 4. Buscadores

- **Dirección** (Continuidad). Entre fragmentos distintos, por su orden.
  Dentro del mismo fragmento, el hecho es `anterior` si `char_fin <= char`,
  `posterior` si `char_inicio >= char` y `solapa` en otro caso. Sin
  posición, como hasta ahora.
- **Límite del lector.** `hasta` pasa a ser `(orden, char)`. Del fragmento
  en curso entran solo los hechos con posición, no dudosa y con
  `char_fin <= char`. Ante la duda no entra: manda la regla de ninguna fuga.

## Cómo se mide

### Banco de precisión (`tests/fijos/posiciones/casos.json`)

Una entrada por cada tramo de los bancos de Continuidad y del lector (43),
con el texto del hecho del canon anterior como referencia. A ellas se
añaden 4-5 hechos que resumen una escena larga de los Cantos III-IV, con su
tramo inicial y final, porque los 43 salen de frases concretas.

Una entrada acierta si algún hecho del canon nuevo se solapa con su tramo y
comparte al menos el 40 % de las raíces de contenido de la referencia.
**Umbral: ≥ 90 % de las entradas.** Se mide sin API, sobre
`respuestas_canon`. El informe da el resultado por entrada, la mediana de
frases por hecho y cuántos hechos quedan sin posición o dudosos.
En las escenas largas (E01-E05) dice además, solo como información y sin
umbral, si algún hecho que acierta cubre la escena entera (de la frase
«desde» a la frase «hasta») o solo una parte.

### Canon antiguo frente a nuevo

Por canto: número de hechos y reparto de `atribucion_tipo`. Si el número
cae más de un 15 % o algún tipo se mueve más de 10 puntos, el canon nuevo
no sustituye al antiguo hasta que el autor lo revise.

### Bancos de los agentes

Mismos umbrales que antes: Continuidad ≥ 13/16 y ≤ 1 aviso; lector 10/10
sin fugas. Se espera que D01 y D02 tengan la dirección correcta y que P02
cubra (sigue siendo informativo). C02 puede seguir: además de la posición,
el agente tiene que distinguir un cambio de estado de una contradicción.

## Pruebas (a añadir a tests/SPECS.md)

| Spec | Tipo |
|---|---|
| Las frases cubren el texto sin huecos ni solapes, de forma determinista | R |
| `frase_de` encuentra la frase de una cita única y falla con una cita repetida o ausente | R |
| Un rango imposible deja el hecho sin posición; sin raíz en común queda dudoso | R |
| Cargar I-II y después III-IV deja idénticos los hechos de I-II (ids, textos y posiciones) | D |
| Dirección dentro del mismo fragmento: anterior, posterior y solapa | R, D |
| El lector a mitad de fragmento no devuelve nada posterior ni dudoso | D |
| Cada cita de los bancos es única y su verso es el comienzo de su párrafo | R |
| Banco de precisión ≥ 90 % | R (sobre `respuestas_canon`) |
| Bancos de Continuidad y del lector con los tramos | A, D |

## Orden de trabajo

Un commit por paso, en este orden, en una PR que fusiona el autor:

1. Bancos migrados y banco de precisión. **Antes del commit**, el autor
   revisa las 4-5 entradas de escenas largas.
2. `src/frases.py`.
3. Extracción, esquema, migración y carga.
4. Buscadores.
5. Evaluadores de los bancos.
6. Reextracción de los Cantos I-IV. **Antes de llamar a la API**, el autor
   confirma el número de llamadas. Si la comparación con el canon antiguo o
   el banco de precisión no cumplen, se detiene con el informe.
7. Bancos con base de datos y API. **Antes de llamar**, el autor confirma el
   número de llamadas. Voz solo si sus pruebas dependen del canon. Se graban
   de nuevo las respuestas en `tests/fijos/`.
8. Documentación: README, `docs/agente_continuidad.md`,
   `docs/buscador_hibrido.md`, `docs/buscador_lector.md` y `tests/SPECS.md`.

Entre el paso 1 y el 5 las pruebas de los bancos fallan; la PR lo dice.

## Resultados (2026-12-13)

### Reextracción de los Cantos I-IV

| Canto | Hechos antes | Hechos ahora |
|---|---|---|
| I | 88 | 95 |
| II | 98 | 99 |
| III | 59 | 69 |
| IV | 75 | 75 |

Ningún canto pierde hechos, y el mayor cambio en el reparto de
`atribucion_tipo` es de 6,7 puntos (el límite era 10): el canon nuevo
sustituye al antiguo en `tests/fijos/*/respuestas_canon/`. De los 338
hechos, todos tienen posición y 1 queda como dudoso; la mediana es de 2
frases por hecho, y solo uno pasa de 15.

### Banco de precisión

**44 de 48 (92 %; umbral 90 %). Cumple.** Fallan cuatro entradas:

- **T22**: el canon nuevo no tiene el hecho de la arenga de Agamenón.
- **T23, T28 y T34**: hay un hecho en la frase correcta, pero comparte
  menos del 40 % de las raíces de la referencia.

Escenas largas (informativo): E01 y E05 las cubre entera un solo hecho;
E02, E03 y E04, solo en parte.

### Bancos de los agentes

- **Continuidad: 14/16 detectadas y 0 avisos falsos. Cumple** (≥ 13/16,
  ≤ 1 aviso). Gravedad y dirección correctas en las 14. Lo que se
  esperaba de la posición se cumple: D01 y D02 se detectan con la
  dirección correcta, y C02 ya no da aviso. Fallan S03 y S12, los dos del
  agente: el hecho llegó al contexto y no lo citó (S12 cita un hecho
  vecino, el de Macaón arrancando la flecha, que no cubre el tramo).
  Cobertura del contexto 16/16; 27 llamadas.
- **Lector: 9 de 10 en memoria y controles, sin fugas.** Sigue sin
  cumplir el umbral por E02c, el fallo del buscador ya conocido (ver
  `docs/buscador_lector.md`). **P02 cubre** ahora (puesto 1): los hechos
  del canto en curso anteriores al punto ya llegan.

### Pruebas

`pytest -q` sin fallos. Con `--db`, solo falla el umbral del banco del
lector, por E02c.

## Fuera de alcance

- **Reescrituras por tramos** (v2): con la posición ya guardada, basta
  descartar los hechos cuyo rango cae dentro del tramo sustituido. Sigue
  sin hacer.
- **Recalibrar el glosario**: se usa el actual.
- **El almacén real**: se migra y se recarga después de fusionar, no en
  esta PR.
