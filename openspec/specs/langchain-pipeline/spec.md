# langchain-pipeline Specification

## Purpose
Ofrece el mismo RAG construido con LangChain para compararlo con el propio, sin enviar datos fuera del equipo.
## Requirements
### Requirement: Versión seleccionable
El sistema MUST permitir elegir con `--pipeline` entre `native`, `langchain` y `langchain-basic`, y MUST usar `native` si no se indica. Sin LangChain instalado, `native` MUST funcionar igual.

#### Scenario: LangChain no instalado
- **WHEN** se elige `langchain` y sus paquetes no están instalados
- **THEN** el sistema muestra la orden para instalarlos y no usa otra versión en silencio

#### Scenario: Sin cambios por defecto
- **WHEN** se hace una pregunta sin indicar `--pipeline`
- **THEN** responde el RAG propio y no se importa LangChain

### Requirement: Equivalencia con el RAG propio
La versión `langchain` MUST entregar al modelo los mismos mensajes y opciones que `native` para la misma pregunta y los mismos fragmentos.

#### Scenario: Misma petición
- **WHEN** se hace la misma pregunta con las dos versiones
- **THEN** el modelo, los mensajes, la temperatura y el tamaño de contexto enviados a Ollama son iguales

#### Scenario: Código con llaves
- **WHEN** un fragmento contiene `{` y `}`
- **THEN** llega al modelo sin cambios y no se interpreta como una variable

#### Scenario: Respuesta vacía
- **WHEN** el modelo contesta solo con citas
- **THEN** se hace un único reintento, como en `native`

#### Scenario: Cita inventada
- **WHEN** el modelo cita un fragmento que no recibió
- **THEN** el sistema avisa de que esa cita no existe

#### Scenario: Ollama no disponible
- **WHEN** se hace una pregunta con Ollama cerrado
- **THEN** el sistema muestra el mismo tipo de mensaje que `native`, sin la traza interna de LangChain

### Requirement: Versión básica citable
La versión `langchain-basic` MUST trocear y buscar con piezas de LangChain, e indicar el archivo y las líneas de cada fragmento.

#### Scenario: Líneas correctas
- **WHEN** se trocea un archivo
- **THEN** las líneas indicadas en cada fragmento contienen su texto en el archivo original

#### Scenario: Secretos
- **WHEN** un archivo contiene una contraseña que el cargador enmascara
- **THEN** el fragmento tampoco la contiene

### Requirement: Sin envío de trazas
El sistema MUST NOT enviar preguntas, fragmentos ni respuestas a LangSmith.

#### Scenario: Trazas activadas en el equipo
- **WHEN** `LANGSMITH_TRACING` o `LANGCHAIN_TRACING_V2` valen `true` y se hace una pregunta con `langchain`
- **THEN** no se envía ninguna petición al servidor de trazas

### Requirement: Evaluación por versión
Las órdenes `eval` y `answers` MUST aceptar `--pipeline` y guardar por separado los resultados de cada versión.

#### Scenario: Resultados separados
- **WHEN** se evalúan `native` y `langchain` con la misma configuración
- **THEN** ninguna reutiliza las respuestas de la otra

#### Scenario: Evaluaciones anteriores
- **WHEN** se repite la evaluación de `native` después de este cambio
- **THEN** se reutilizan las respuestas que ya estaban guardadas

