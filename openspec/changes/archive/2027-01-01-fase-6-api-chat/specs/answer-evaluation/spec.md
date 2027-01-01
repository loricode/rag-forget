## ADDED Requirements

### Requirement: Evaluación de seguimientos
El sistema MUST evaluar parejas de preguntas, una inicial y otra de seguimiento, con y sin memoria, usando las mismas reglas que las preguntas sueltas. MUST separar los resultados de las que continúan el tema, las que lo cambian y las que no tienen respuesta.

#### Scenario: Comparar con y sin memoria
- **WHEN** se evalúan las mismas parejas de las dos formas
- **THEN** el resumen muestra aciertos, invenciones y tiempo de cada una por tipo de pareja

#### Scenario: Turno anterior fijo
- **WHEN** se repite la evaluación
- **THEN** el turno inicial usa una respuesta escrita en el archivo, para que solo cambie lo que se mide

#### Scenario: Conjunto de prueba protegido
- **WHEN** se evalúa sin indicar el conjunto
- **THEN** se usan solo las parejas `dev`
