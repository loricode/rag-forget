# corpus-indexing Specification

## Purpose
Convierte una carpeta de código y documentos en un índice de fragmentos con sus vectores, sin perder de qué archivo y líneas sale cada uno.
## Requirements
### Requirement: Selección de archivos
El sistema MUST indexar solo archivos con extensiones de una lista permitida y de hasta 500 000 bytes. MUST NOT entrar en carpetas generadas, de terceros u ocultas.

#### Scenario: Proyecto con carpetas generadas
- **WHEN** se indexa un proyecto con `README.md`, `src/main.cpp`, `build/x.md`, `node_modules/z.js` y `.env`
- **THEN** solo se indexan `README.md` y `src/main.cpp`

#### Scenario: Carpeta inexistente
- **WHEN** se intenta indexar una carpeta que no existe
- **THEN** el sistema informa del error y no crea ningún índice

#### Scenario: Nada que indexar
- **WHEN** la carpeta no contiene ningún archivo admitido
- **THEN** el sistema informa del error y no modifica el índice existente

### Requirement: Enmascarado de secretos
El sistema MUST sustituir por `***` las contraseñas evidentes escritas en los archivos antes de crear los fragmentos. MUST NOT alterar el código que solo menciona una contraseña sin contener su valor.

#### Scenario: Contraseña en una orden
- **WHEN** un archivo contiene `keytool -storepass abc123 -alias x`
- **THEN** el fragmento contiene `keytool -storepass *** -alias x`

#### Scenario: Llamada a una función
- **WHEN** un archivo contiene `password = read_password()`
- **THEN** el texto se conserva sin cambios

### Requirement: Fragmentos localizables
El sistema MUST dividir cada archivo por líneas completas y conservar en cada fragmento la ruta relativa y las líneas inicial y final. Todas las líneas con texto MUST quedar en algún fragmento, y los fragmentos vecinos MUST compartir líneas.

#### Scenario: Líneas citables
- **WHEN** se divide un archivo de 300 líneas
- **THEN** el texto de cada fragmento coincide con las líneas que indica del archivo original

#### Scenario: Línea más larga que el tamaño máximo
- **WHEN** una sola línea supera el tamaño máximo de un fragmento
- **THEN** la línea se conserva entera en un fragmento y el proceso termina

### Requirement: Vectores calculados en local
El sistema MUST calcular los embeddings en el equipo del usuario. MUST NOT enviar el contenido del corpus a servicios externos durante la indexación o la búsqueda.

#### Scenario: Indexar sin red
- **WHEN** se indexa un proyecto sin conexión y con el modelo ya descargado
- **THEN** el índice se crea correctamente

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

