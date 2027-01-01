## ADDED Requirements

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
