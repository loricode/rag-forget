# chat-api Specification

## Purpose
Permite preguntar por HTTP desde el propio equipo, recibir la respuesta mientras se escribe y conservar las conversaciones con sus fuentes.
## Requirements
### Requirement: Conversaciones guardadas
El sistema MUST permitir crear, listar, abrir y borrar conversaciones, y MUST conservarlas al reiniciar. Cada respuesta MUST guardar los fragmentos que recibió el modelo.

#### Scenario: Recuperar una conversación
- **WHEN** se reinicia el sistema y se abre una conversación anterior
- **THEN** aparecen sus mensajes en orden, con las mismas fuentes

#### Scenario: Índice actualizado después
- **WHEN** un archivo citado cambia y se vuelve a indexar
- **THEN** la respuesta antigua sigue mostrando el fragmento que leyó el modelo

#### Scenario: Borrar
- **WHEN** se borra una conversación
- **THEN** desaparecen también sus mensajes y fuentes, y abrirla devuelve «no encontrada»

### Requirement: Respuesta progresiva
El sistema MUST enviar las fuentes al terminar la búsqueda, después el texto según se genera y, al final, las citas comprobadas. El texto final MUST coincidir con el guardado.

#### Scenario: Respuesta normal
- **WHEN** se envía una pregunta
- **THEN** llegan las fuentes antes que el texto, el texto llega en varios trozos y el último evento indica qué citas son válidas

#### Scenario: Respuesta vacía
- **WHEN** el modelo escribe solo citas y se repite la petición
- **THEN** se avisa de que hay que descartar lo escrito, y solo se guarda el segundo texto

#### Scenario: Cita inventada
- **WHEN** el modelo cita un fragmento que no recibió
- **THEN** el evento final la incluye como inventada

### Requirement: Interrupción
El sistema MUST dejar de generar cuando el cliente detiene la respuesta o se desconecta. MUST guardar el texto parcial marcado como interrumpido.

#### Scenario: Usuario que detiene la respuesta
- **WHEN** el cliente corta la conexión a mitad de una respuesta
- **THEN** la petición al modelo se cancela y el sistema acepta otra pregunta

### Requirement: Una respuesta a la vez
El sistema MUST rechazar una pregunta mientras genera otra, con un mensaje que lo explique.

#### Scenario: Dos pestañas
- **WHEN** se pregunta desde una segunda pestaña durante una respuesta
- **THEN** la segunda recibe «ocupado» y la primera termina con normalidad

### Requirement: Errores comprensibles
El sistema MUST comunicar los fallos con un mensaje que diga cómo resolverlos y MUST NOT incluir detalles internos, rutas ni contraseñas.

#### Scenario: Ollama cerrado
- **WHEN** se pregunta con Ollama cerrado
- **THEN** se recibe un error que lo indica y la pregunta queda guardada para poder repetirla

#### Scenario: Fallo a mitad de la respuesta
- **WHEN** el modelo falla después de haber enviado texto
- **THEN** llega un evento de error y la respuesta no se guarda como completa

#### Scenario: Pregunta no válida
- **WHEN** se envía una pregunta vacía o de más de 2000 caracteres
- **THEN** se rechaza sin llamar al modelo

### Requirement: Acceso local
El sistema MUST aceptar conexiones solo desde el propio equipo y MUST rechazar las peticiones que otra página web envíe desde el navegador.

#### Scenario: Otra página web
- **WHEN** llega una petición con un `Origin` o un `Host` que no es el del chat
- **THEN** se rechaza y no se guarda ni se genera nada

### Requirement: Estado de los servicios
El sistema MUST informar de si la base de datos, el índice y el modelo están listos, indicando qué hacer con lo que falte.

#### Scenario: Índice vacío
- **WHEN** se consulta el estado sin haber indexado ningún proyecto
- **THEN** la respuesta indica la orden para indexar

