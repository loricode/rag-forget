## ADDED Requirements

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
