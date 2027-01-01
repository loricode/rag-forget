# hybrid-search Specification

## Purpose
Combina la búsqueda por significado con la búsqueda por palabras para encontrar tanto ideas como identificadores exactos del código.
## Requirements
### Requirement: Búsqueda por palabras
El sistema MUST encontrar fragmentos por las palabras de la pregunta, teniendo en cuenta las variaciones del español y los identificadores exactos del código. MUST NOT exigir que aparezcan todas las palabras.

#### Scenario: Identificador exacto
- **WHEN** se busca `WATER_Y`
- **THEN** el primer resultado contiene `WATER_Y`

#### Scenario: Variación de una palabra
- **WHEN** se busca «jugador» y un fragmento contiene «jugadores»
- **THEN** ese fragmento aparece en los resultados

#### Scenario: Caracteres especiales
- **WHEN** la pregunta contiene comillas, `&`, `|`, `!` o `'`
- **THEN** la búsqueda termina sin error y el texto no se interpreta como SQL ni como operadores

### Requirement: Fusión de resultados
El sistema MUST combinar la búsqueda vectorial y la de palabras según el puesto de cada fragmento en cada lista, sin duplicados.

#### Scenario: Presente en ambas listas
- **WHEN** un fragmento ocupa el puesto 2 en las dos listas y otro ocupa el puesto 2 en una sola
- **THEN** el primero queda por delante

#### Scenario: Ninguna palabra coincide
- **WHEN** la búsqueda por palabras no devuelve resultados
- **THEN** se conserva el orden de la búsqueda vectorial

### Requirement: Elección del modo de búsqueda
El sistema MUST permitir elegir entre búsqueda vectorial, por palabras e híbrida tanto al buscar como al preguntar.

#### Scenario: Modo no disponible
- **WHEN** se pide búsqueda híbrida con el índice en archivos
- **THEN** el sistema indica que ese modo necesita PostgreSQL

### Requirement: Reordenación opcional
El sistema MUST poder reordenar los primeros resultados con un modelo local que lea juntos la pregunta y cada fragmento. MUST poder desactivarse y, desactivada, MUST NOT cargar el modelo.

#### Scenario: Reordenación activada
- **WHEN** se busca con la reordenación activada
- **THEN** los resultados se ordenan por la puntuación del reranker y conservan su archivo y líneas

#### Scenario: Reordenación desactivada
- **WHEN** se busca con la reordenación desactivada
- **THEN** el modelo no se descarga ni se carga en memoria

