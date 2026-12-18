# Football Data Engineering

**De una API REST a un modelo analítico validado.** Proyecto independiente del portfolio Football Intelligence. [Documentación técnica en inglés](README.md).

## Resultados reproducidos

- Bundesliga 2023/24: 306 partidos finalizados, 985 goles.
- Bundesliga 2024/25: 306 partidos finalizados, 959 goles.
- 612 partidos, 1.944 goles y 1.224 filas equipo-partido.
- Siete controles de calidad por temporada superados; nueve pruebas automatizadas ejecutadas correctamente en el entorno de desarrollo.

## Flujo y reproducibilidad

1. **Extracción:** OpenLigaDB ofrece JSON por temporada. Se conserva una copia local con recibo, URL, fecha UTC y huella SHA-256.
2. **Transformación:** se validan tipos, fechas, identificadores, equipos distintos, jornadas, calendario esperado y marcador final. Los encuentros pendientes no se convierten en empates 0–0.
3. **Carga:** SQLite con tablas `season`, `team` y `fixture`, claves y restricciones. El modelo se reconstruye a partir de las fuentes, sin duplicar registros al repetir una ejecución. Los resultados se sustituyen únicamente después de validar la nueva ejecución.
4. **Capa analítica:** vistas SQL `team_match` y `standings`, exportaciones CSV, auditoría JSON y explorador bilingüe.
5. **Calidad:** conciliación del calendario, IDs, resultados, goles, puntos y relaciones. No certifica la precisión de un dato erróneo de origen que sea coherente internamente.

```bash
python src/pipeline.py --offline
python -m unittest discover -s tests -v
python -m http.server 8000
```

Abre http://localhost:8000/?lang=es. Para volver a consultar la API de manera explícita: `python src/pipeline.py --seasons 2023 2024 --refresh`. El sistema reutiliza la caché en una ejecución normal. Los datos se pueden importar en Power BI mediante CSV. La automatización de pruebas mediante GitHub Actions está preparada, no se ha desplegado infraestructura en Azure ni desarrollado un informe de Power BI en esta versión.

## Fuente y limitaciones

Datos de [OpenLigaDB](https://www.openligadb.de), bajo [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Los ficheros de datos y la base derivada mantienen dicha licencia. Los resultados corresponden a las capturas históricas incluidas, no al estado en directo de una API. Los datos de origen se mantienen por una comunidad. El orden de la clasificación usa puntos, diferencia y goles a favor; no pretende reproducir todos los criterios oficiales de desempate. El proyecto no emplea material interno ni datos del Sevilla FC.
