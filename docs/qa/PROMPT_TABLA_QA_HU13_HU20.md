# Prompt para consolidar las QA desde HU-13

## Documentos que deben adjuntarse

Adjunta estos informes como fuentes de datos:

1. [HU13_QA.txt](./HU13_QA.txt)
2. [HU13_QAerick.txt](./HU13_QAerick.txt)
3. [HU14_QA.txt](./HU14_QA.txt)
4. [HU15_QA.txt](./HU15_QA.txt)
5. [HU16_QAerick.txt](./HU16_QAerick.txt)
6. [HU17_QA.txt](./HU17_QA.txt)
7. [HU18_QA.txt](./HU18_QA.txt)
8. [HU20_QA.txt](./HU20_QA.txt)

No se encontró informe ni evidencia QA para HU-19. No inventes una fila ni
infieras su estado a partir de que no aparezca en los documentos.

## Prompt

Actúa como analista de aseguramiento de calidad de software. A partir
exclusivamente de los ocho informes adjuntos, elabora en español una tabla
comparativa de las QA del proyecto desde HU-13 hasta HU-20.

Incluye una fila por historia que tenga evidencia (HU-13, HU-14, HU-15,
HU-16, HU-17, HU-18 y HU-20) y estas columnas:

1. HU y objetivo funcional.
2. Fecha y contexto de ejecución (histórica o revalidación posterior).
3. Cómo se realizó la QA: E2E, API, carga, responsive, Lighthouse, regresión u
   otros tipos reportados.
4. Tecnologías y herramientas utilizadas, explicando brevemente por qué.
5. Escenarios principales cubiertos.
6. Resultados medibles: aprobadas/fallidas/omitidas, duración, latencia,
   puntuaciones u otros umbrales, solo cuando estén documentados.
7. Ventajas de la metodología o de la solución.
8. Limitaciones, advertencias y entorno de prueba.
9. Referencia de evidencia o informe fuente.

Fidelidad y tratamiento de datos:

- No inventes resultados, fechas, métricas, escenarios, tecnologías, ramas,
  ventajas ni conclusiones.
- Si un dato no está documentado, escribe “No registrado”.
- Distingue las pruebas E2E de las pruebas API, frontend, regresión, carga y
  Lighthouse; no presentes una como sustituto de otra.
- Conserva las limitaciones de entorno, como SQLite frente a PostgreSQL,
  servicios externos simulados, autenticación preparada con JWT, advertencias
  de lint/build y vulnerabilidades encontradas o remediadas.
- Separa resultados históricos de revalidaciones posteriores.
- HU13_QA.txt y HU13_QAerick.txt contienen ejecuciones relacionadas y
  resultados que se solapan. No sumes sus totales como si fueran pruebas
  independientes. HU13_QAerick.txt también incluye datos de HU-16; no los
  vuelvas a contar como resultados exclusivos de HU-13.
- HU15_QA.txt es una revalidación local ejecutada el 21/12/2026 porque no se
  encontró un informe histórico. Identifícala como tal.
- HU16_QAerick.txt contiene sus resultados específicos y describe además una
  ejecución backend combinada de HU-13 y HU-16. No dupliques esa ejecución al
  resumir ambas historias.
- No atribuyas a HU-19 una aprobación, fallo o ausencia de QA más allá de
  indicar que no se encontró evidencia en las fuentes disponibles.
- La tabla debe permitir comparar cómo se probó cada historia, qué se usó y
  por qué, qué resultados se obtuvieron y cuáles son sus límites. Mantén las
  unidades y umbrales originales.

Devuelve la tabla en Markdown, seguida únicamente de una breve nota de
integridad que identifique los datos no registrados o las ejecuciones
solapadas que deban tenerse en cuenta.
