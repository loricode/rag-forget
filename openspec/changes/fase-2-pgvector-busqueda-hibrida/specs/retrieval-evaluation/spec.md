## ADDED Requirements

### Requirement: Preguntas de ajuste y de comprobación
El sistema MUST distinguir entre preguntas de ajuste (`dev`) y de comprobación (`test`). MUST usar las de ajuste por defecto y evaluar las de comprobación solo cuando se pidan expresamente.

#### Scenario: Evaluación habitual
- **WHEN** se ejecuta la evaluación sin indicar el conjunto
- **THEN** solo se evalúan las preguntas `dev`

#### Scenario: Comprobación final
- **WHEN** se pide el conjunto `test`
- **THEN** solo se evalúan esas preguntas y el resultado indica qué conjunto se usó

#### Scenario: Pregunta imposible de acertar
- **WHEN** ningún fragmento del índice contiene el archivo y el texto esperados
- **THEN** el sistema la señala como pregunta mal definida en lugar de contarla como fallo de la búsqueda

### Requirement: Comparación de variantes
El sistema MUST comparar en una sola ejecución las variantes disponibles con las mismas preguntas y el mismo `k`. MUST mostrar recall@k, MRR y tiempo medio por pregunta de cada una, además del puesto de cada pregunta.

#### Scenario: Comparar variantes
- **WHEN** se ejecuta la comparación
- **THEN** aparece una fila por variante con sus métricas y su tiempo medio

#### Scenario: Pregunta que empeora
- **WHEN** una pregunta acertada por la búsqueda vectorial falla con la híbrida
- **THEN** el resultado por pregunta permite identificarla
