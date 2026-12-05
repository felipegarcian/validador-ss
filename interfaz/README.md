# Inspector Pila · interfaz web

Interfaz web hecha con Streamlit sobre el motor de este repositorio (`src/validador`). **No cambia el motor**. Solo hace tres cosas:

- muestra el contrato de datos del tablero (`salidas/tablero.construir`);
- deja aprobar los borradores de correo;
- automatiza el carril 2.

▶ Video de la demostración: [`docs/demo/demo-inspector-pila.mp4`](../docs/demo/demo-inspector-pila.mp4) (1 min 17 s, narrado en español y subtitulado en inglés).

## Qué tiene

| Vista | Qué muestra |
|---|---|
| **Dirección** | Avance del mes contra el plazo, las 4 tarjetas de estado (habilitados, deben corregir, en revisión y sin enviar) y los correos llegando en vivo |
| **Gestión Humana** | Lo que leyó Claude esperando visto bueno, los correos redactados para aprobar, revisión manual, al día y sin enviar |
| **Contabilidad** | El IBC real de los habilitados y el CSV para la retención |
| **⚙️ Cómo funciona** | Parámetros, formatos aprendidos (los activa TI), el .zip del mes y la bitácora |

## Carril 2 automático

Es el mismo diseño de [`docs/CARRIL2_CLAUDE.md`](../docs/CARRIL2_CLAUDE.md). Lo único que cambia es **quién copia y pega**: `agente_claude.py` lo hace en lugar de la analista.

1. El motor deja `03_Por_revisar/<caso>/paquete_claude.txt`, con los datos personales tapados.
2. `agente_claude.py` le manda el paquete a Claude y valida la respuesta con `carril2_asistido.leer_respuesta`. Si falta un dato, vuelve a preguntar, máximo 3 veces.
3. La analista ve una explicación en lenguaje simple y lo que **calcularían las reglas**. Solo cuando aprueba se escribe `respuesta_claude.txt` y el motor la toma en el siguiente ciclo. **Claude nunca decide un estado ni calcula una cifra.**
4. Con el caso aprobado, Claude propone la plantilla YAML de ese formato:
   - se prueba campo por campo contra lo confirmado, **incluida la cédula**;
   - si un campo falla, la corrige sola;
   - queda para que **TI la active**.

> **Hallazgo:** las plantillas que pide `generar_paquete_plantilla` no incluyen la cédula. Si se activan así, el motor no puede confirmar de quién es la planilla y ese formato vuelve a revisión manual. La interfaz agrega la cédula a la petición y a la prueba; vale la pena llevarlo al motor.

**Cómo llama a Claude:** en la demostración usa `claude -p` (Claude Code con suscripción) y no necesita clave de API. En producción, TI tendría que habilitar una clave de API o Claude Code, con el plan de Claude de la organización, en el equipo del motor.

## Demostración

`demo_interfaz.py` arma octubre de 2026 visto el 5 de noviembre:
- 68 prestadores ficticios, con nombres y cédulas inventados;
- casos de todo tipo;
- 2 planillas de un formato inventado («PlanillaYa») para el carril 2.

Los estados, las cifras y los correos los calcula el motor.

```bash
pip install streamlit pandas          # además de pip install -e ".[dev]"
cd interfaz
streamlit run app.py --server.port 8510 --server.address 127.0.0.1
```

En Windows basta con doble clic en `abrir-inspector-pila.bat`. Usa el `.venv` de la raíz del repositorio.

- Ventana principal: `http://127.0.0.1:8510`
- Panel del presentador: `http://127.0.0.1:8510/?control=1`. Va en otra ventana y hace lo que haría Power Automate al recibir correos: uno, los del día o una planilla del formato aprendido. También vuelve a empezar el mes.

El buzón de la demostración se crea en `interfaz/buzon-demo/` y git lo ignora. Prototipo con datos de ejemplo.
