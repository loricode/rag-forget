# chat-web Specification

## Purpose
Ofrece un chat en el navegador para preguntar sobre el proyecto indexado y comprobar cada afirmación en su fuente.
## Requirements
### Requirement: Conversar
La interfaz MUST permitir empezar una conversación, continuar una anterior y borrarla tras confirmarlo. MUST mostrar la respuesta según llega y ofrecer un botón para detenerla.

#### Scenario: Espera visible
- **WHEN** se envía una pregunta
- **THEN** se indica si está buscando o escribiendo, y el texto aparece poco a poco

#### Scenario: Detener
- **WHEN** se pulsa «Detener»
- **THEN** se conserva lo escrito, marcado como interrumpido, y se puede volver a preguntar

#### Scenario: Recargar la página
- **WHEN** se recarga con una conversación abierta
- **THEN** se vuelve a mostrar esa conversación

### Requirement: Fuentes comprobables
Cada cita válida MUST abrir su fragmento, con archivo, líneas y texto. La interfaz MUST avisar de las citas inventadas y de las respuestas sin citas.

#### Scenario: Abrir una cita
- **WHEN** se pulsa `[2]` en una respuesta
- **THEN** se ve el fragmento 2 con su archivo y sus líneas

#### Scenario: Cita inventada
- **WHEN** la respuesta cita un fragmento que no existe
- **THEN** esa cita no se puede abrir y aparece un aviso

### Requirement: Contenido seguro
La interfaz MUST NOT ejecutar ni interpretar como HTML el contenido de respuestas o fragmentos.

#### Scenario: Código malicioso en un archivo indexado
- **WHEN** un fragmento contiene `<img src=x onerror=alert(1)>`
- **THEN** se muestra como texto y no se ejecuta nada

### Requirement: Errores y estado
La interfaz MUST mostrar los errores junto a la pregunta afectada y permitir repetirla.

#### Scenario: Modelo no disponible
- **WHEN** una pregunta falla porque Ollama está cerrado
- **THEN** se ve el motivo y un botón para repetirla sin escribirla de nuevo

### Requirement: Accesibilidad básica
La interfaz MUST poder usarse solo con el teclado, en una pantalla de 360 píxeles de ancho y con los modos claro y oscuro del sistema.

#### Scenario: Solo teclado
- **WHEN** se usa sin ratón
- **THEN** se puede preguntar, detener, abrir una fuente y cambiar de conversación, y siempre se ve qué elemento está activo

