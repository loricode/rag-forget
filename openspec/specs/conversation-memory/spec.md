# conversation-memory Specification

## Purpose
Permite hacer preguntas de seguimiento que solo se entienden con la conversación, sin que lo dicho antes sustituya a las fuentes.
## Requirements
### Requirement: Memoria a petición
El sistema MUST tratar cada pregunta por separado salvo que el usuario indique que sigue el tema anterior.

#### Scenario: Sin indicarlo
- **WHEN** se hace una segunda pregunta sin marcar que sigue el tema
- **THEN** la búsqueda y el prompt son los mismos que en una conversación nueva

#### Scenario: Primera pregunta de la conversación
- **WHEN** todavía no hay ninguna respuesta completa
- **THEN** la opción no está disponible

### Requirement: Último turno como contexto
Cuando la pregunta sigue el tema anterior, el sistema MUST entregar al modelo la última pregunta y su respuesta, con un límite de caracteres y sin números de cita. Los turnos interrumpidos o con error MUST NOT usarse.

#### Scenario: Pregunta de seguimiento
- **WHEN** tras «¿Cómo se derrota al erizo?» se pregunta «¿Y al tiburón?»
- **THEN** el modelo recibe el turno anterior junto con los fragmentos de la pregunta nueva

#### Scenario: Turno anterior interrumpido
- **WHEN** la última respuesta se detuvo a medias
- **THEN** se usa el último turno completo o, si no hay ninguno, no se envía contexto

#### Scenario: Respuesta anterior larga
- **WHEN** el turno anterior supera el límite
- **THEN** se recorta sin quitar fragmentos de la pregunta nueva

### Requirement: Búsqueda con las dos preguntas
Cuando la pregunta sigue el tema anterior, el sistema MUST buscar con la pregunta nueva y con la anterior y la nueva unidas, y MUST alternar los resultados sin repetir fragmentos, empezando por los de la pregunta nueva. En los demás casos MUST hacer una sola búsqueda.

#### Scenario: Pregunta sin palabras que buscar
- **WHEN** tras «¿Cómo se abre el arco en la isla de un jefe?» se pregunta «¿Y eso cómo se hace?»
- **THEN** se entregan también fragmentos encontrados con la pregunta anterior

#### Scenario: Cambio de tema
- **WHEN** la pregunta nueva no tiene relación con la anterior
- **THEN** el primer fragmento es el mismo que en una conversación nueva

#### Scenario: Primera pregunta
- **WHEN** no hay turno anterior
- **THEN** se hace una búsqueda y los fragmentos no cambian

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

