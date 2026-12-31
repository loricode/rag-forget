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
