# Instalación en el stack compatible

Esta guía es solo para el [stack compatible](STACK_MINIMO.md): Microsoft 365, Power Automate y un
equipo Windows con Python. Usa el adaptador de carpeta y **no necesita registrar una aplicación ni
usar Microsoft Graph o Azure**. [Otros stacks no están incluidos](STACK_MINIMO.md#otros-stacks-no-incluidos).

> **Hoy se puede instalar y probar con datos ficticios (parte A).** No uses correos ni datos reales:
> el [Flujo 1](AUTOMATIZACION_O365.md#flujo-1--recibir-planillas) todavía no se puede activar.

## Parte A: instalar y probar hoy

Se necesita una persona que pueda instalar programas en el equipo. No hacen falta permisos de
administrador de Microsoft 365.

```powershell
git clone https://github.com/felipegarcian/validador-ss.git C:\validador-ss
cd C:\validador-ss
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev,pdf]"
pytest -q
python -m validador.demo
python -m validador.demo_auditoria
```

- [ ] Las pruebas pasan y las dos demos terminan sin errores.
- [ ] `demo_auditoria` muestra «sin cambios».
- [ ] Se abrieron en Excel el registro y un cierre, y funcionan los enlaces.
- [ ] El tablero local abre con `python -m validador.demo_tablero --abrir`.

La instalación no usa `.env`: sus variables son para integraciones que no están incluidas.

## Parte B: preparar el uso real

**Empieza después de que se implemente el Flujo 1 en el motor.** TI necesita permisos para
administrar Exchange, SharePoint, Power Automate y grupos de Entra ID. Prueba todo con datos
ficticios antes de usar datos reales.

1. **Licencias y responsables.** Confirmar los [requisitos](STACK_MINIMO.md#requisitos) con TI y
   las áreas que usarán el sistema.
2. **Buzón y biblioteca.** Crear el buzón compartido y las carpetas de
   [AUTOMATIZACION_O365.md](AUTOMATIZACION_O365.md). Crear la carpeta «Procesados» en el buzón.
3. **Permisos.** Dar a cada grupo solo el acceso que necesita. `Auditoria/` tiene sus
   [propios permisos](AUDITORIA.md#permisos-y-conservación).
4. **Sincronización.** Iniciar sesión en OneDrive con la cuenta de servicio y elegir **Mantener
   siempre en este dispositivo**.
5. **Motor.** Crear una tarea en el Programador de tareas que ejecute cada 10 minutos, con la cuenta
   de servicio, el comando de [El motor](AUTOMATIZACION_O365.md#el-motor). Usar el Python de `.venv` y
   no permitir dos ejecuciones a la vez.
6. **Flujos.** Montarlos con una cuenta administrada por la empresa y completar las
   [pruebas del Flujo 1](AUTOMATIZACION_O365.md#pruebas-antes-de-activarlo). Comprobar también que
   los borradores sincronizados activan el Flujo 2; si no, hay que corregirlo antes de usarlo.
7. **Mes en paralelo.** Procesar un mes **sin activar el Flujo 2** y comparar los resultados.
   Antes de usar datos reales, la empresa aprueba su tratamiento, los accesos y la retención.
8. **Activación.** Solo cuando esté completa la
   [lista para usarlo con datos reales](STACK_MINIMO.md#lista-para-usarlo-con-datos-reales).

## Componentes opcionales

- **Tablero:** el local está incluido, pero sus pestañas no son permisos. La página de SharePoint es
  una [propuesta](TABLERO.md) y no está incluida.
- **Carril 2:** necesita un plan de Claude para organizaciones con uso de datos aprobado
  ([guía](CARRIL2_CLAUDE.md)). La variante con API no está incluida.

## Lo que esta instalación no pide

Permisos de aplicación en Microsoft Graph, acceso del motor al buzón, acceso a otros buzones o a
todo SharePoint, ni credenciales guardadas en el repositorio. Las conexiones de Power Automate usan
los permisos de su cuenta: limítalos al buzón y a la biblioteca de este proceso.
