# Cantos V y VI de la Ilíada: bancos y respuestas reales de Claude

Diseño, umbrales y resultados en `docs/cantos_v_vi.md`. Los dos bancos se
fijaron antes de extraer los cantos; lo demás es lo que devolvió
`claude-sonnet-4-6` el 2027-01-02, sin retoques manuales.

| Fichero | Qué es |
|---|---|
| `continuidad.json`, `posiciones.json` | Bancos nuevos, escritos a partir del texto |
| `calibracion_iliada_canto_{v,vi}_pasada_{1,2,3}.json` | Respuestas en bruto de la calibración incremental |
| `personajes_obra.json`, `lugares_obra.json`, `glosario_obra.json`, `discrepancias_calibracion.json` | Glosario de la obra tras el Canto VI |
| `respuestas_canon/000{5,6}.json` | Respuesta de `extraer_canon.py`, sin lo que añade el script |
| `respuestas_m2/`, `respuestas_m2_repeticion/` | Las dos pasadas del banco de los Cantos I-IV con los seis cantos cargados. En la repetición falta S08: la llamada agotó el tiempo de espera |
| `respuestas_m3/` | El banco nuevo de Continuidad |

**No se regeneran ni se ajustan.**
