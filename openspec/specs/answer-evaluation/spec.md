# answer-evaluation Specification

## Purpose
Mide con reglas fijas si las respuestas del LLM son correctas, citan bien y reconocen lo que no está en los documentos, sin usar otro LLM como juez.
## Requirements
### Requirement: Corrección con reglas
El sistema MUST evaluar las respuestas del LLM con un archivo de preguntas que indique el tipo de cada una, lo que debe y lo que no debe aparecer en la respuesta y, si procede, el texto que debe contener algún fragmento citado. MUST NOT usar otro LLM para corregir.

#### Scenario: Respuesta correcta
- **WHEN** se espera `5` o `cinco` y la respuesta es «Empieza con cinco vidas [3]»
- **THEN** la respuesta cuenta como correcta

#### Scenario: Número dentro de otro
- **WHEN** se espera `5` y la respuesta solo contiene `15`
- **THEN** la respuesta cuenta como incorrecta

#### Scenario: Cita equivocada
- **WHEN** la respuesta es correcta pero ningún fragmento citado contiene el texto esperado
- **THEN** cuenta como respuesta correcta con cita incorrecta, y ambas cosas se informan por separado

#### Scenario: Premisa falsa
- **WHEN** se pregunta si el juego usa Unity o Unreal y la respuesta es que usa raylib
- **THEN** la respuesta cuenta como correcta

### Requirement: Tipos de fallo
El sistema MUST distinguir si el fallo se debe a la búsqueda, a la lectura del LLM o a una invención.

#### Scenario: Fragmento no encontrado
- **WHEN** la respuesta es incorrecta y ningún fragmento entregado contiene el texto esperado
- **THEN** se clasifica como fallo de búsqueda

#### Scenario: Fragmento encontrado y no usado
- **WHEN** el fragmento correcto se entregó y el LLM contesta que no lo encuentra
- **THEN** se clasifica como fallo de lectura

#### Scenario: Respuesta inventada
- **WHEN** la información no está en los documentos y el LLM da una respuesta en lugar de reconocerlo
- **THEN** se clasifica como invención

### Requirement: Resultados completos y reanudables
El sistema MUST guardar cada respuesta al terminar, con los fragmentos entregados, la configuración y los tiempos de lectura y escritura. Al repetir la evaluación con la misma configuración MUST continuar con las preguntas pendientes.

#### Scenario: Evaluación interrumpida
- **WHEN** se interrumpe después de 7 de 16 preguntas y se vuelve a ejecutar igual
- **THEN** solo se hacen las 9 que faltan

#### Scenario: Configuración distinta
- **WHEN** cambia el modelo, el prompt, el tamaño de fragmento o el presupuesto
- **THEN** no se reutilizan las respuestas anteriores

#### Scenario: Fallo del LLM
- **WHEN** el LLM deja de responder durante la evaluación
- **THEN** el sistema informa del error, conserva lo ya evaluado y no cuenta esa pregunta como incorrecta

#### Scenario: Resumen
- **WHEN** termina la evaluación
- **THEN** se muestran los aciertos, las citas correctas, los fallos por tipo y el tiempo medio

### Requirement: Privacidad de los resultados
El sistema MUST guardar las respuestas y los fragmentos fuera de los archivos versionados.

#### Scenario: Estado del repositorio
- **WHEN** termina una evaluación
- **THEN** `git status` no muestra archivos nuevos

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

