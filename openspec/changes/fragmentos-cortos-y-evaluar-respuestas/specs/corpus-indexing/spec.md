## ADDED Requirements

### Requirement: Tamaño de fragmento configurable
El sistema MUST permitir configurar el tamaño máximo de los fragmentos sin cambiar el código. MUST rechazar los valores que no sean enteros positivos.

#### Scenario: Otro tamaño
- **WHEN** se indexa con un tamaño máximo de 600 caracteres
- **THEN** ningún fragmento supera los 600, salvo los formados por una sola línea más larga

#### Scenario: Cambio de tamaño en un índice existente
- **WHEN** se vuelve a indexar en PostgreSQL con un tamaño distinto
- **THEN** se recalculan todos los archivos

#### Scenario: Valor no válido
- **WHEN** el tamaño configurado es `0`, negativo o no es un número
- **THEN** el sistema informa del error y no modifica el índice
