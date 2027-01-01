## ADDED Requirements

### Requirement: Preguntas de desarrollo y de comprobación
El sistema MUST separar las preguntas de respuestas en `dev` y `test`, y MUST usar `dev` salvo que se pida `test` de forma expresa.

#### Scenario: Evaluación normal
- **WHEN** se ejecuta `answers` sin indicar el grupo
- **THEN** solo se hacen las preguntas `dev`

#### Scenario: Grupo no válido
- **WHEN** una pregunta no indica grupo o indica uno distinto de `dev` y `test`
- **THEN** el sistema señala la pregunta y no empieza la evaluación

### Requirement: Identificación del prompt completo
El sistema MUST distinguir los resultados guardados por todo el texto fijo que recibe el LLM: instrucciones, formato y orden de los fragmentos, y texto del reintento.

#### Scenario: Cambio de formato
- **WHEN** cambia la forma de presentar los fragmentos y las instrucciones siguen igual
- **THEN** no se reutilizan las respuestas anteriores

#### Scenario: Mismo prompt
- **WHEN** se repite la evaluación sin cambiar nada
- **THEN** se reutilizan las respuestas guardadas

### Requirement: Recuento de respuestas vacías y contradictorias
El resumen MUST indicar cuántas respuestas necesitaron un reintento, cuántas quedaron vacías y cuántas son contradictorias. Una respuesta es contradictoria si dice «No lo encuentro» y además cita algún fragmento. Este recuento MUST NOT cambiar la corrección de la respuesta.

#### Scenario: Respuesta contradictoria
- **WHEN** la respuesta es «No lo encuentro en los documentos. Se necesitan 100 borojós [1]»
- **THEN** se cuenta como contradictoria

#### Scenario: Premisa corregida
- **WHEN** la respuesta es «No usa Unity ni Unreal, sino raylib [1]»
- **THEN** no se cuenta como contradictoria

#### Scenario: Reintento en la evaluación
- **WHEN** una respuesta vacía se corrige en el segundo intento
- **THEN** se puntúa la segunda, se cuenta un reintento y se guarda también la primera
