# Cantos V y VI: qué medimos

Diseño y umbrales de la medición, fijados antes de extraer los cantos.

## Preguntas

1. ¿Funciona el sistema con cantos que no ha visto?
2. ¿Aguantan los resultados de los Cantos I-IV con más hechos en el almacén?

## Datos

- Fixtures aparte, en `tests/fijos/iliada_cantos_v_vi/`.
- El canon de los Cantos I-IV no se reextrae y sus bancos no se tocan.
- Se mantiene `claude-sonnet-4-6`, para no cambiar dos cosas a la vez.

## Banco nuevo

Se escribe y se fija antes de extraer, a partir del texto y no de los
hechos.

- **Continuidad**: 20 casos, 12 con contradicción y 8 limpios. Al menos 3
  dependen de hechos de los Cantos I-IV, y uno de ellos del I o del II.
- **Posiciones**: 20 pasajes.

## Medidas

| | Almacén | Glosario | Banco | API |
|---|---|---|---|---|
| M0 | I-IV | tras el Canto IV | actual | no, ya medido |
| M1 | I-IV | tras el Canto VI | actual, solo los buscadores | no |
| M2 | I-VI | tras el Canto VI | actual | sí |
| M3 | I-VI | tras el Canto VI | nuevo | sí |

De M0 a M1 se ve el efecto del glosario; de M1 a M2, el de los hechos
nuevos.

El banco del lector se pasa en M1 y en M2, sin API. El de posiciones de los
Cantos I-IV no se repite: sus aciertos no dependen del glosario ni de los
cantos nuevos.

## Umbrales

- **M1**: informativa, sin umbral para la cobertura de Continuidad.
- **M2**: al menos 13/16 contradicciones detectadas y 1 aviso como máximo
  en controles y trampas (referencia, M0: 14/16 y ninguno). Con 13 se
  repite la pasada una vez: si la segunda da 13 o más, cumple; si da 12 o
  menos, la caída se da por real. Se publican las dos. Con 12 o menos en
  la primera, la caída se da por real sin repetir.
- **Lector, en M1 y en M2**: cero fugas y ningún fallo nuevo aparte de
  E02c, que ya fallaba.
- **M3**: al menos 10/12 contradicciones detectadas, 1 aviso como máximo
  en controles y trampas, y 18/20 posiciones.

## Extracción

Canto a canto: tres pasadas de glosario y una de canon, 8 llamadas en
total. `max_tokens` sube a 20.000 en `extraer_canon.py`, porque la
respuesta del Canto V puede acercarse al tope actual de 16.000.

El glosario se usa tal como sale de la calibración, sin retoques a mano,
como en el Canto IV. Si aparece un alias equivocado, se anota y no se
corrige: se mide el sistema, no nuestras correcciones.

## Coste

Entre 5 y 7 $ de API. Si el gasto llega a 8 $, se para. La repetición de
M2, si hace falta, cuesta entre 1 y 2 $ más y se decide aparte.

## Cómo se ejecuta

La variable `NOVELA_MEDIDA` elige el almacén, el glosario y el banco
(`tests/medidas.py`); sin ella se mide M0, como hasta ahora. Cada medida
escribe sus informes en su carpeta: `.cache/continuidad_M2/`, por ejemplo.

```bash
# 1. Extracción: 8 llamadas
python tests/fijar_cantos.py preparar
python src/calibrar_glosario.py --obra=iliada_v_vi --n=3 tests/fijos/textos/iliada_canto_v.txt
python src/extraer_canon.py --obra=iliada_v_vi --orden=5 tests/fijos/textos/iliada_canto_v.txt
python src/calibrar_glosario.py --obra=iliada_v_vi --n=3 tests/fijos/textos/iliada_canto_vi.txt
python src/extraer_canon.py --obra=iliada_v_vi --orden=6 tests/fijos/textos/iliada_canto_vi.txt
python tests/fijar_cantos.py recoger

# 2. Posiciones de V-VI: sin API ni base de datos
python -m pytest tests/posiciones -s

# 3. Medidas
NOVELA_MEDIDA=M1 python -m pytest --db tests/continuidad tests/lector -s
NOVELA_MEDIDA=M2 python -m pytest --db --api tests/continuidad tests/lector -s   # 27 llamadas
NOVELA_MEDIDA=M3 python -m pytest --db --api tests/continuidad -s                # 20 llamadas
```

## Resultados (2027-01-02)

| | Resultado | Umbral | |
|---|---|---|---|
| Posiciones de V-VI | 20/20 | ≥ 18/20 | Cumple |
| M1, cobertura del contexto | 16/16 | informativa | — |
| M1 y M2, lector | 9/10, cero fugas; falla solo E02c | ningún fallo nuevo | Cumple |
| M2, primera pasada | 13/16, 0 avisos en limpios | ≥ 13/16, ≤ 1 | Se repite |
| M2, segunda pasada | 13/16, 0 avisos en limpios | ≥ 13/16, ≤ 1 | Cumple |
| M3 | 12/12, 0 avisos en limpios | ≥ 10/12, ≤ 1 | Cumple |

En todos los casos detectados, la gravedad y la dirección son correctas.

### Las dos preguntas

1. **Con cantos que no había visto, funciona**: 12 de 12, sin avisos falsos.
2. **Con más hechos en el almacén, los Cantos I-IV aguantan en el límite**:
   de 14/16 en M0 a 13/16 en las dos pasadas de M2.

### Los fallos de M2

| Caso | M0 | Primera | Segunda | Qué pasó |
|---|---|---|---|---|
| S03 | falla | falla | falla | La herida de Menelao llega al contexto y el agente no la cita en un aviso |
| S12 | falla | falla | falla | Ve la contradicción, pero cita a Macaón arrancando la flecha, un hecho vecino al esperado |
| D02 | detecta | falla | detecta | En la primera ve la contradicción, pero cita dos hechos vecinos a los esperados |
| S08 | detecta | detecta | sin respuesta | La llamada a la API agotó el tiempo de espera; cuenta como no detectado |

El banco exige citar un hecho que cubra el tramo esperado, así que S12 y D02
cuentan como fallos aunque el aviso sea correcto. No se ha cambiado el
criterio ni se ha repetido la llamada de S08.

### Extracción

| Canto | Hechos | Sin posición | Dudosos |
|---|---|---|---|
| V | 133 | 0 | 0 |
| VI | 87 | 0 | 0 |

El glosario se usó tal como salió, con dos fallos anotados y sin corregir:
«Janto» y «Esepo» ya estaban fijados como lugares y en estos cantos
nombran también a personas; quedan en discrepancias.

Un fallo de red cortó la primera calibración del Canto VI después de una
llamada. No se guardó nada de ella y se repitió entera.

### Hasta dónde llegan estos resultados

- **Son pocos casos**: 12 con contradicción y 8 limpios.
- **Los casos los redactó Claude** a partir del texto, y el agente también
  es Claude. Se fijaron antes de extraer los cantos.
- **El modelo ya conoce la Ilíada.** Una obra inédita puede dar otro
  resultado.
- **No se ha comparado con la alternativa sencilla**: dar al modelo el texto
  completo y preguntarle qué contradice el pasaje.
- **Las posiciones de V-VI no son del todo comparables** con las de I-IV:
  sus referencias son más cortas.

### Coste

Unos 3,7 $ de API, estimados a partir de los tokens, incluida la repetición
de M2.
