# retrieval-evaluation Specification

## Purpose
Mide si la búsqueda encuentra el fragmento correcto, para decidir los cambios con datos y no por impresiones.
## Requirements
### Requirement: Medición sin LLM
El sistema MUST evaluar la búsqueda con un archivo de preguntas que indique, para cada una, el archivo y el texto que debe contener el fragmento correcto. MUST calcular recall@k y MRR sin llamar a ningún LLM.

#### Scenario: Fragmento correcto encontrado
- **WHEN** el fragmento esperado aparece en el puesto 2
- **THEN** la pregunta cuenta como acierto y suma 1/2 al cálculo del MRR

#### Scenario: Archivo correcto pero fragmento equivocado
- **WHEN** aparece el archivo esperado sin el texto esperado
- **THEN** la pregunta cuenta como fallo

#### Scenario: Resultado por pregunta
- **WHEN** termina la evaluación
- **THEN** se muestra el puesto de cada pregunta, o que no se encontró, junto con las métricas globales

#### Scenario: Archivo sin preguntas
- **WHEN** el archivo de evaluación está vacío
- **THEN** el sistema informa del error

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

### Requirement: Comparación a igual cantidad de texto
El sistema MUST poder medir la búsqueda contando como encontrados solo los fragmentos que caben en un presupuesto de caracteres, para comparar tamaños de fragmento distintos.

#### Scenario: Fragmento correcto fuera del presupuesto
- **WHEN** el fragmento correcto está en el puesto 4 y el presupuesto solo admite 3
- **THEN** la pregunta cuenta como fallo

#### Scenario: Respuesta partida
- **WHEN** con un tamaño de fragmento el texto esperado queda repartido entre dos fragmentos y ninguno lo contiene entero
- **THEN** el sistema la señala como pregunta mal definida para ese tamaño, y la comparación usa solo las preguntas válidas en todos

