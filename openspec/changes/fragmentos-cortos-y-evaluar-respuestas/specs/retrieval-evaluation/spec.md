## ADDED Requirements

### Requirement: Comparación a igual cantidad de texto
El sistema MUST poder medir la búsqueda contando como encontrados solo los fragmentos que caben en un presupuesto de caracteres, para comparar tamaños de fragmento distintos.

#### Scenario: Fragmento correcto fuera del presupuesto
- **WHEN** el fragmento correcto está en el puesto 4 y el presupuesto solo admite 3
- **THEN** la pregunta cuenta como fallo

#### Scenario: Respuesta partida
- **WHEN** con un tamaño de fragmento el texto esperado queda repartido entre dos fragmentos y ninguno lo contiene entero
- **THEN** el sistema la señala como pregunta mal definida para ese tamaño, y la comparación usa solo las preguntas válidas en todos
