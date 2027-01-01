## Purpose
Permite hacer preguntas de seguimiento que solo se entienden con la conversación, sin que lo dicho antes sustituya a las fuentes.

## ADDED Requirements

### Requirement: Último turno como contexto
Con la memoria activada, el sistema MUST entregar al modelo la última pregunta y su respuesta, con un límite de caracteres y sin números de cita. Los turnos interrumpidos o con error MUST NOT usarse.

#### Scenario: Pregunta de seguimiento
- **WHEN** tras «¿Cómo se derrota al erizo?» se pregunta «¿Y al tiburón?»
- **THEN** el modelo recibe el turno anterior junto con los fragmentos de la pregunta nueva

#### Scenario: Turno anterior interrumpido
- **WHEN** la última respuesta se detuvo a medias
- **THEN** se usa el último turno completo o, si no hay ninguno, no se envía contexto

#### Scenario: Respuesta anterior larga
- **WHEN** el turno anterior supera el límite
- **THEN** se recorta sin quitar fragmentos de la pregunta nueva

### Requirement: Búsqueda sin historial
El sistema MUST buscar solo con la pregunta nueva.

#### Scenario: Cambio de tema
- **WHEN** tras preguntar por el tiburón se pregunta por la biblioteca de red
- **THEN** los fragmentos son los mismos que en una conversación nueva

### Requirement: El historial no es una fuente
El sistema MUST indicar al modelo que el turno anterior solo sirve para entender la pregunta. Las citas MUST referirse únicamente a los fragmentos de la pregunta actual.

#### Scenario: Cita del turno anterior
- **WHEN** la respuesta cita un número que solo existía en el turno anterior
- **THEN** se marca como cita inventada

### Requirement: Sin historial, mismo comportamiento
Sin turno anterior, el sistema MUST enviar al modelo exactamente el mismo texto que la línea de comandos.

#### Scenario: Primera pregunta
- **WHEN** se hace la primera pregunta de una conversación
- **THEN** el prompt es idéntico al de `ask` con los mismos fragmentos
