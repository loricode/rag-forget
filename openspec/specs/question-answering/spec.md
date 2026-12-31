# question-answering Specification

## Purpose
Responde preguntas usando solo los fragmentos encontrados en el corpus y permite comprobar de dónde sale cada afirmación.

## Requirements
### Requirement: Búsqueda por significado
El sistema MUST devolver los `k` fragmentos más parecidos a la pregunta, ordenados de mayor a menor similitud y con su origen. La búsqueda MUST funcionar sin ningún LLM configurado.

#### Scenario: Búsqueda sin LLM
- **WHEN** se ejecuta `search` con una pregunta y un índice creado
- **THEN** se muestran los fragmentos con su puntuación, archivo y líneas

#### Scenario: Índice inexistente
- **WHEN** se busca antes de indexar
- **THEN** el sistema indica la orden necesaria para crear el índice

#### Scenario: Modelo de embeddings distinto
- **WHEN** el índice se creó con un modelo diferente del actual
- **THEN** el sistema rechaza la búsqueda y pide volver a indexar

### Requirement: Respuesta con fuentes
El sistema MUST pedir al LLM que use solo los fragmentos numerados, que los cite y que reconozca cuándo no contienen la respuesta. MUST mostrar el archivo y las líneas de cada fragmento citado.

#### Scenario: Respuesta citada
- **WHEN** el LLM responde citando `[1]`
- **THEN** se muestra la respuesta seguida del archivo y las líneas del fragmento 1

#### Scenario: Respuesta sin citas
- **WHEN** el LLM responde sin citar ningún fragmento
- **THEN** el sistema avisa de que la respuesta no cita ninguna fuente

#### Scenario: Cita inventada
- **WHEN** se entregan 6 fragmentos y el LLM cita `[9]`
- **THEN** el sistema avisa de que esa cita no existe

### Requirement: LLM intercambiable
El sistema MUST permitir elegir entre Ollama y Anthropic por configuración, con Ollama por defecto. Los fallos del proveedor MUST mostrarse con un mensaje que indique cómo resolverlos.

#### Scenario: Ollama no disponible
- **WHEN** se hace una pregunta con Ollama cerrado
- **THEN** el sistema indica que no puede conectar y termina con error

#### Scenario: Modelo sin descargar
- **WHEN** Ollama no tiene el modelo configurado
- **THEN** el sistema muestra la orden para descargarlo

#### Scenario: Proveedor desconocido
- **WHEN** `RAG_LLM` contiene un valor no admitido
- **THEN** el sistema muestra las opciones válidas
