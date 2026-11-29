# Plan de pruebas

## Nivel 1: pruebas automáticas (ya corren)

`pytest -q` ejecuta, sin datos reales:

| Qué prueba | Archivo |
|---|---|
| Regla central y tolerancia de $1.000 en ambos sentidos | `tests/test_reglas.py` |
| Pago menor, pago mayor, planilla sin pagar, otro mes, otro archivo | `tests/test_reglas.py` |
| Cédula fuera de la liquidación y campos faltantes | `tests/test_reglas.py` |
| Entrega tardía | `tests/test_reglas.py` |
| Comparación de planillas: repetida, distinta o dudosa | `tests/test_reglas.py` |
| Planillas reenviadas en distinto orden, ajustes parciales y R-03 | `tests/test_flujo.py` |
| Quinto día hábil con festivos de Colombia | `tests/test_flujo.py` |
| Lectura por plantilla y formato desconocido | `tests/test_flujo.py` |
| Orden de claves para PDF con contraseña | `tests/test_flujo.py` |
| Ciclo completo: liquidación, soportes, corte, Excel maestro | `tests/test_flujo.py` |
| Borrador de correo con las cifras de la validación | `tests/test_flujo.py` |
| Contrato JSON del tablero: cuadra con el Excel, enlaza correos, es estable | `tests/test_tablero.py` |
| Verificador de cifras: detecta cifras cambiadas, borradas o inventadas | `tests/test_tablero.py` |
| Contrato v2: los grupos suman el total; plazo, ajuste, historial y totales de Contabilidad | `tests/test_tablero.py` |
| Demo del tablero: el motor da 38, 6, 3 y 19 de 66, como el prototipo | `tests/test_tablero.py` |
| Tablero local: funciona sin conexión, ningún dato puede ejecutar código, usa el patrón de cifras del verificador y omite meses dañados | `tests/test_tablero.py` |
| Cambio de mes en la misma carpeta (a tiempo, tarde o temprano): sin 7.1 falsos y con los reales; fecha de recibido en hora de Colombia | `tests/test_carril2.py` |
| Cierre del mes en el adaptador: fecha, repetición sin duplicados, aplazamientos y entregas que no deben quedar en NO ENVIÓ | `tests/test_carril2.py` |
| El adaptador de carpeta deja el tablero local en `Salidas/` | `tests/test_carril2.py` |
| Identidad: remitente de otra persona, cédula fuera de la Base o sin confirmar, PDF que no abre, carril 2 y evidencias sin cédula | `tests/test_identidad.py` |
| Registro de auditoría durante el mes: hechos, copias, enlaces, incidencias, archivos abiertos, y textos y rutas peligrosos | `tests/test_auditoria.py` |
| Planilla reenviada y R-03 en el registro, con sus evidencias | `tests/test_auditoria.py` |
| Controles: misma planilla para dos personas, Base que no cuadra y aprobaciones | `tests/test_auditoria.py` |
| Cierres sellados, versiones y detección de archivos cambiados, borrados o incompletos | `tests/test_auditoria.py` |

GitHub las corre en cada cambio (`.github/workflows/pruebas.yml`).

## Nivel 2: demo con errores sembrados

`python -m validador.demo` genera 14 prestadores ficticios con un caso de cada tipo y
verifica a la vista que cada uno cae en el estado correcto.

`python -m validador.demo_tablero --abrir` genera tres meses con 68 prestadores ficticios para
revisar el tablero. La interacción se revisa a mano; pytest no abre un navegador:

- [ ] Al tocar una tarjeta o un tramo de la barra cambia la lista de personas.
- [ ] Al cambiar una cifra del borrador se bloquean «Marcar como revisado» y «Copiar correo».
- [ ] Al marcar un borrador como revisado se abre el siguiente caso y sube el conteo.
- [ ] El CSV de Contabilidad abre en Excel con tildes y columnas separadas.
- [ ] Las pestañas se recorren con las flechas del teclado.
- [ ] Se ve bien en escritorio, en móvil (375 px), en claro y en oscuro.

`python -m validador.demo_auditoria` recorre un mes con el adaptador de carpeta y deja tres cierres.
Los enlaces y el formato se revisan a mano, porque pytest no abre Excel:

- [ ] El registro y el cierre abren en Excel sin avisos de reparación.
- [ ] Los enlaces abren la evidencia desde la carpeta sincronizada.
- [ ] El acta cabe en una página y tiene espacio para firmar.

## Nivel 3: prueba con meses históricos (pendiente, requiere a la empresa)

1. La empresa crea un buzón de pruebas en su Office 365.
2. Gestión Humana reenvía allí, como adjunto, los correos de dos o tres meses cerrados.
3. Contabilidad deja las liquidaciones de esos meses en una carpeta de prueba.
4. El sistema procesa en modo sombra: no escribe a nadie.
5. Se compara con lo que decidió la auxiliar en su momento.

Métrica: soportes con todos los campos correctos sobre el total.

| Resultado | Decisión |
|---|---|
| Más de 85 % | Continuar |
| Entre 60 y 85 % | Agregar plantillas y encender el carril 2 |
| Menos de 60 % | Replantear la lectura |

Los umbrales son una propuesta del equipo.

## Nivel 4: aceptación con la empresa

- [ ] Gestión Humana reconoce cada estado y su motivo sin explicación.
- [ ] Contabilidad puede usar la hoja de valores sin digitar.
- [ ] Un correo de pago menor muestra la diferencia correcta.
- [ ] Un PDF con contraseña se abre con la cédula.
- [ ] Una planilla sin pagar no queda habilitada.
- [ ] Con PDF reales, un ajuste trae un número distinto al de la original y se suma; la original reenviada no.

## Lo que todavía no tiene prueba

Lectura de PDF reales, conexión a Office 365, escritura en un Excel abierto, inspección con
Claude, y los flujos y la página del tablero en SharePoint. Las pruebas previstas para el tablero y la capa de Claude están en
[TABLERO.md](TABLERO.md), sección 8.
