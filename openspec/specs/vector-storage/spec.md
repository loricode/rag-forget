# vector-storage Specification

## Purpose
Guarda fragmentos y vectores en archivos o en PostgreSQL, y actualiza el índice recalculando solo lo que ha cambiado.
## Requirements
### Requirement: Almacenamiento intercambiable
El sistema MUST poder guardar el índice en archivos locales o en PostgreSQL con pgvector, según la configuración. Con el mismo corpus, la búsqueda vectorial MUST devolver los mismos fragmentos en ambos, salvo el orden entre empates.

#### Scenario: Mismos resultados
- **WHEN** se hace la misma búsqueda vectorial en los dos almacenamientos
- **THEN** ambos devuelven los mismos fragmentos

#### Scenario: Base de datos apagada
- **WHEN** se elige PostgreSQL y no está disponible
- **THEN** el sistema informa del error e indica cómo iniciarlo, sin usar el otro almacenamiento en silencio

### Requirement: Indexación incremental
El sistema MUST calcular embeddings solo para los archivos nuevos o modificados desde la última indexación en PostgreSQL. MUST retirar los fragmentos de los archivos que ya no existen o no se admiten.

#### Scenario: Sin cambios
- **WHEN** se indexa dos veces el mismo proyecto sin modificarlo
- **THEN** la segunda vez no se calcula ningún embedding de documentos

#### Scenario: Un archivo modificado
- **WHEN** cambia uno de los archivos indexados
- **THEN** solo se recalculan los fragmentos de ese archivo

#### Scenario: Archivo eliminado
- **WHEN** se elimina un archivo y se vuelve a indexar
- **THEN** sus fragmentos dejan de aparecer en las búsquedas

#### Scenario: Cambio de modelo
- **WHEN** el modelo de embeddings o el troceado son distintos de los usados en el índice
- **THEN** se recalculan todos los fragmentos

### Requirement: Actualización sin estados intermedios
El sistema MUST sustituir los fragmentos de cada archivo en una sola transacción.

#### Scenario: Interrupción durante la escritura
- **WHEN** el proceso se interrumpe mientras actualiza un archivo
- **THEN** se conserva completa la versión anterior de ese archivo y la siguiente indexación lo actualiza

### Requirement: Base de datos local
La base de datos MUST publicarse solo en `127.0.0.1`. Las credenciales MUST poder configurarse por variables de entorno.

#### Scenario: Acceso desde otro equipo
- **WHEN** otro equipo de la red intenta conectar con el puerto de la base de datos
- **THEN** la conexión no es posible

