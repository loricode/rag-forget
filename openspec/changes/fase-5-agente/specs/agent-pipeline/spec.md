## ADDED Requirements

### Requirement: Búsqueda obligatoria
El agente MUST buscar en el índice antes de la primera respuesta. El modelo MUST NOT poder saltarse ese paso.

#### Scenario: Pregunta que el modelo cree conocer
- **WHEN** se pregunta «¿Cómo se derrota al erizo?»
- **THEN** la primera llamada al modelo ya contiene los fragmentos encontrados

#### Scenario: Agente no instalado
- **WHEN** se elige `agent` y LangGraph no está instalado
- **THEN** el sistema muestra la orden para instalarlo y no usa otra versión en silencio

### Requirement: Segundo intento
Si la primera respuesta dice que la información no está, el agente MUST intentarlo una sola vez más con los 2 fragmentos más relevantes. MUST aceptar el segundo resultado solo si cita un fragmento entregado en ese intento y aporta algo más que una negación. MUST presentarlo como el dato más cercano, no como una respuesta exacta.

#### Scenario: Dato recuperado
- **WHEN** la primera respuesta es «No lo encuentro en los documentos.» y la segunda, «No hay archivos de audio: el sonido se sintetiza [1]»
- **THEN** se muestra «Lo más cercano en los documentos: No hay archivos de audio: el sonido se sintetiza [1]», con su fuente

#### Scenario: Información ausente
- **WHEN** los dos intentos dicen que no está
- **THEN** se responde que no se encuentra y no se hace un tercer intento

#### Scenario: Segundo intento sin cita válida
- **WHEN** la segunda respuesta da un dato sin citar o cita un fragmento que no recibió
- **THEN** se mantiene la primera

#### Scenario: Respuesta a la primera
- **WHEN** la primera respuesta contiene el dato
- **THEN** no hay segundo intento y el modelo se llama una sola vez

#### Scenario: Numeración
- **WHEN** el segundo intento cita `[2]`
- **THEN** la fuente mostrada es el mismo fragmento 2 de la búsqueda

### Requirement: Herramientas limitadas
La variante `agent-tools` MUST ofrecer solo `buscar` y `leer_archivo`, ambas de lectura, y ejecutar como mucho una por pregunta. `leer_archivo` MUST leer únicamente contenido indexado.

#### Scenario: Archivo fuera del proyecto
- **WHEN** el modelo pide leer `../../.ssh/id_rsa` o un archivo no indexado
- **THEN** la herramienta responde que no está en el índice y no accede al disco

#### Scenario: Contraseña enmascarada
- **WHEN** el modelo lee unas líneas que contienen una contraseña
- **THEN** recibe el texto enmascarado

#### Scenario: Petición mal formada
- **WHEN** el modelo pide una herramienta inexistente o con argumentos no válidos
- **THEN** no se ejecuta nada y se mantiene la mejor respuesta disponible

### Requirement: Límites de pasos y tiempo
El agente MUST terminar siempre, con un máximo de llamadas al modelo por pregunta y un tiempo a partir del cual no empieza otro paso.

#### Scenario: Tiempo agotado
- **WHEN** la primera respuesta niega tener el dato y ya se ha superado el límite de tiempo
- **THEN** se devuelve esa respuesta sin más intentos

#### Scenario: Fallo del modelo en el segundo intento
- **WHEN** Ollama deja de responder en el segundo intento
- **THEN** se informa del error del proveedor

### Requirement: Recorrido visible
Con `--debug`, el agente MUST mostrar los pasos dados, el motivo de cada decisión y lo que tardó cada uno, sin enviar datos fuera del equipo.

#### Scenario: Segundo intento mostrado
- **WHEN** se usa `--debug` en una pregunta que necesita un segundo intento
- **THEN** se ven los dos intentos y por qué se eligió la respuesta final

#### Scenario: Trazas activadas en el equipo
- **WHEN** `LANGSMITH_TRACING` vale `true`
- **THEN** el agente no envía ninguna petición al servidor de trazas
