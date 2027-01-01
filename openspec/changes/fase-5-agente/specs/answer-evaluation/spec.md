## ADDED Requirements

### Requirement: Aciertos claros
El resumen MUST indicar cuántas de las respuestas correctas a preguntas con respuesta o con premisa falsa son claras, es decir, no dicen que la información no está. Este recuento MUST NOT cambiar la corrección de la respuesta.

#### Scenario: Acierto confuso
- **WHEN** se pregunta «¿Unity o Unreal?» y la respuesta es «No lo encuentro en los documentos. Usa raylib [1]»
- **THEN** cuenta como correcta, pero no como clara

#### Scenario: Acierto claro
- **WHEN** la respuesta es «Ninguno de los dos: usa raylib [1]»
- **THEN** cuenta como correcta y como clara

### Requirement: Pasos del agente
Al evaluar un agente, el sistema MUST guardar las respuestas intermedias y el número de llamadas al modelo, y sumar el tiempo de todas.

#### Scenario: Respuesta cambiada
- **WHEN** el segundo intento sustituye a la primera respuesta
- **THEN** se guardan las dos y el resumen cuenta cuántas cambiaron

#### Scenario: Tiempo total
- **WHEN** una pregunta necesita dos llamadas al modelo
- **THEN** su tiempo es la suma de ambas, y el resumen muestra la media y el máximo
