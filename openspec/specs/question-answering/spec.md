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

### Requirement: Límite de texto entregado al LLM
El sistema MUST entregar los fragmentos por orden de relevancia sin superar un presupuesto de caracteres configurable. MUST entregar siempre al menos el primero y MUST NOT cortar fragmentos por la mitad.

#### Scenario: Presupuesto agotado
- **WHEN** el presupuesto es de 2400 caracteres y los resultados miden 1000 cada uno
- **THEN** se entregan los dos primeros

#### Scenario: Primer fragmento mayor que el presupuesto
- **WHEN** el primer resultado supera por sí solo el presupuesto
- **THEN** se entrega ese fragmento completo y ningún otro

#### Scenario: Numeración de las citas
- **WHEN** el presupuesto deja fuera algunos resultados
- **THEN** solo los fragmentos entregados tienen número, y citar uno excluido se detecta como cita inventada

### Requirement: Respuestas vacías
El sistema MUST considerar vacía una respuesta que, sin sus citas, no contenga letras ni números. Ante una respuesta vacía MUST pedir al LLM, una sola vez, que conteste con una frase completa. MUST NOT reintentar las respuestas que tengan contenido.

#### Scenario: Reintento con éxito
- **WHEN** el LLM responde «[5][1]» y en el segundo intento «Empieza con cinco vidas [5]»
- **THEN** se muestra la segunda respuesta con sus fuentes y sin avisos

#### Scenario: Sigue vacía
- **WHEN** los dos intentos contienen solo citas
- **THEN** el sistema avisa de que el modelo no redactó una respuesta, muestra las fuentes citadas y no hace un tercer intento

#### Scenario: Respuesta corta
- **WHEN** el LLM responde «5 [3]»
- **THEN** se acepta sin reintentar

#### Scenario: Información no encontrada
- **WHEN** el LLM responde «No lo encuentro en los documentos.»
- **THEN** se acepta sin reintentar

#### Scenario: Error durante el reintento
- **WHEN** el LLM deja de responder en el segundo intento
- **THEN** el sistema informa del error del proveedor y no muestra la respuesta vacía como válida

#### Scenario: Coste del reintento
- **WHEN** se hace un reintento
- **THEN** los tokens y tiempos de la respuesta incluyen los dos intentos

