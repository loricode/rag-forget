## Why

El asistente busca una vez, responde una vez y termina. De sus 5 fallos en `dev`, 4 son un «No lo encuentro» (o equivalente) con el dato delante. Un agente puede darse cuenta y hacer algo más antes de contestar.

Una prueba previa con `ministral-3:3b` indica qué merece la pena:

- **Un segundo intento con solo los 2 primeros fragmentos** sacó el dato en los 4 fallos y no inventó nada en 4 preguntas sin respuesta. Cuesta entre 4 y 11 segundos.
- **Dejar que el modelo decida si busca** es peligroso: en una de las preguntas no buscó y respondió con un personaje de *Overwatch*.

Por eso el agente será un grafo con pasos y límites fijados en el código, no un modelo con libertad total.

## What Changes

- Añadir `--pipeline agent`, hecho con LangGraph: busca siempre, responde, comprueba la respuesta y, si niega tener el dato, lo intenta una vez más con menos texto.
- Añadir una variante, `agent-tools`, en la que el modelo puede además pedir una búsqueda o leer unas líneas de un archivo del índice. Se conserva solo si mejora los resultados.
- Limitar los pasos y el tiempo, y mostrar el recorrido con `--debug`.
- Distinguir en la evaluación los aciertos claros de los que dicen «No lo encuentro» y luego dan el dato.
- Escribir 12 preguntas de comprobación nuevas, porque las anteriores ya se han visto.
- Cambiar la versión predeterminada solo si mejora también en esas preguntas.

Fuera de alcance: herramientas que escriban archivos, ejecuten código o usen internet; varios agentes; otro modelo. La memoria de conversación, prevista para esta fase, pasa a la 6: tiene sentido con el chat, y reformular preguntas es justo lo que peor hace este modelo.

## Capabilities

### New Capabilities

- `agent-pipeline`: agente con pasos limitados que revisa su respuesta antes de darla.

### Modified Capabilities

- `answer-evaluation`: recuento de aciertos claros y de pasos del agente.

## Impact

- Código: un módulo nuevo, `answers.py` y la línea de comandos.
- Dependencias: opcionales, `pip install -e "core[agent]"`. Añade 5 paquetes a los de LangChain, con `langgraph` 1.3 (licencia MIT).
- Datos: 12 preguntas nuevas. No hay que reindexar.
- Tiempo: unos segundos más solo en las preguntas que el modelo no responde a la primera. Evaluar cada variante son unos 7 minutos de LLM.
