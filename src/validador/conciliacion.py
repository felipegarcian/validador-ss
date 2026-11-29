"""Une lectura, identificación, reglas y estado del mes. Es el corazón del proceso."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from . import calendario
from .esquema import Estado, Expectativa, Reglas, Resultado, Soporte
from .lectura import plantillas
from .lectura.claves import cedula_en_texto, identificar
from .reglas import comparar_planillas, evaluar


@dataclass
class Mes:
    periodo: str  # "AAAA-MM"
    expectativas: dict[str, Expectativa]
    reglas: Reglas = field(default_factory=Reglas)
    validar_documento: bool = True  # False solo con Bases anonimizadas (cédulas de prueba)
    estados: dict[str, Resultado] = field(default_factory=dict)
    soportes: dict[str, list[Soporte]] = field(default_factory=dict)
    # Planillas cuyo IBC forma parte del estado actual: ninguna se suma dos veces.
    contadas: dict[str, list[Soporte]] = field(default_factory=dict)
    recibidos: dict[str, date] = field(default_factory=dict)
    bitacora: list[dict] = field(default_factory=list)
    # Soportes que no se pudieron asignar a nadie de la Base: van a revisión manual con correo al remitente.
    sin_identificar: list[dict] = field(default_factory=list)
    # Dirección desde la que escribió cada prestador; respaldo si la Base no trae CORREO.
    remitentes: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        anio, mes = calendario.mes_siguiente(self.periodo)
        self.fecha_limite = calendario.n_esimo_dia_habil(anio, mes, self.reglas.dia_habil_corte)
        for cedula, exp in self.expectativas.items():
            if self.reglas.ibc_requerido(exp) is None:
                self.estados[cedula] = Resultado(estado=Estado.SIN_HONORARIOS, motivo="Sin honorarios en el mes.")
            else:
                self.estados.setdefault(cedula, Resultado(
                    estado=Estado.ESPERADO, motivo="Sin planilla recibida.",
                    ibc_requerido=self.reglas.ibc_requerido(exp)))

    def _anotar(self, cedula: str | None, evento: str, detalle: str, cuando: date | None) -> None:
        self.bitacora.append({"fecha": str(cuando or date.today()), "cedula": cedula or "",
                              "evento": evento, "detalle": detalle})

    def recibir_texto(self, texto: str, recibido: date | None = None, remitente: str = "",
                      es_ajuste: bool = False) -> tuple[str | None, Resultado]:
        """Procesa el texto de una planilla. Carril 1; si no hay plantilla, revisión manual."""
        soporte = plantillas.leer(texto)
        if soporte is None:
            resultado = Resultado(estado=Estado.REVISION_MANUAL, codigo_error="L-01",
                                  motivo="Ninguna plantilla reconoce este formato.")
            cedula = cedula_en_texto(texto, self.expectativas) or (
                identificar(remitente, self.expectativas) if remitente else None)
            if cedula and self.estados[cedula].estado == Estado.ESPERADO:
                self.estados[cedula] = resultado
            self._anotar(cedula, "LECTURA", resultado.motivo, recibido)
            return cedula, resultado
        return self.recibir(soporte, recibido, remitente, es_ajuste)

    def identificar_remitente(self, remitente: str = "", correo_remitente: str = "") -> str | None:
        """Cédula de la Base por la dirección de correo (exacta) o por el nombre de quien envía."""
        correo = (correo_remitente or "").strip().lower()
        if correo:
            for cedula, exp in self.expectativas.items():
                if (exp.correo or "").strip().lower() == correo:
                    return cedula
        return identificar(remitente, self.expectativas) if remitente else None

    def recibir_sin_abrir(self, remitente: str = "", correo_remitente: str = "", recibido: date | None = None,
                          archivo: str = "") -> tuple[str | None, Resultado]:
        """PDF con contraseña que no abrió con ninguna cédula de la Base ni del correo (procedimiento 4.3).

        Queda en REVISIÓN MANUAL (L-04) y se deja el borrador que pide la contraseña. Si no se sabe quién
        es, el caso queda en `sin_identificar` y el borrador va a la dirección del remitente.
        """
        resultado = Resultado(estado=Estado.REVISION_MANUAL, codigo_error="L-04",
                              motivo="El PDF tiene contraseña y no abrió con ninguna cédula de la Base ni del correo.")
        cedula = self.identificar_remitente(remitente, correo_remitente)
        detalle = f"{resultado.motivo} Archivo: {archivo or 'sin nombre'}."
        if cedula is None:
            self.sin_identificar.append({"fecha": str(recibido or date.today()), "remitente": remitente,
                                         "correo": correo_remitente, "archivo": archivo, "resultado": resultado})
            self._anotar(None, "LECTURA", f"{detalle} Remitente sin identificar: {remitente or correo_remitente or '?'}.",
                         recibido)
            return None, resultado
        if correo_remitente:
            self.remitentes[cedula] = correo_remitente
        resultado.ibc_requerido = self.estados[cedula].ibc_requerido
        # Un PDF que no abre no reemplaza una planilla ya validada.
        if self.estados[cedula].estado == Estado.ESPERADO:
            self.estados[cedula] = resultado
        else:
            detalle += f" Se conserva el estado {self.estados[cedula].estado.value}."
        self._anotar(cedula, "LECTURA", detalle, recibido)
        if recibido:
            self.recibidos.setdefault(cedula, recibido)
        return cedula, resultado

    def dejar_en_revision(self, cedula: str, resultado: Resultado, recibido: date | None = None,
                          archivo: str = "") -> None:
        """Esta persona envió algo que no se pudo validar: que el corte no la marque como NO ENVIÓ.

        Solo cambia a quien sigue ESPERADO; una planilla ya validada se conserva. No significa que el
        archivo sea suyo: puede ser quien lo envió o quien aparece en el documento.
        """
        if self.estados[cedula].estado != Estado.ESPERADO:
            return
        self.estados[cedula] = resultado.model_copy(
            update={"ibc_requerido": self.estados[cedula].ibc_requerido})
        if recibido:
            self.recibidos.setdefault(cedula, recibido)
        self._anotar(cedula, "LECTURA", f"{resultado.motivo} Se revisa de quién es el archivo. "
                                        f"Archivo: {archivo or 'sin nombre'}.", recibido)

    def _es_de_otra_persona(self, cedula: str, remitente: str, correo_remitente: str) -> bool:
        """¿Quien envía figura como otra persona de la Base? Si no se sabe quién es, no hay conflicto."""
        correo = (correo_remitente or "").strip().lower()
        duenos = {c for c, e in self.expectativas.items() if correo and (e.correo or "").strip().lower() == correo}
        if duenos:  # la dirección exacta manda sobre el nombre visible, y la pueden compartir varias personas
            return cedula not in duenos
        # Aquí el parecido de nombre solo sirve para pedir una revisión, nunca para asignar.
        return identificar(remitente, self.expectativas) not in (None, cedula)

    def _quien(self, soporte: Soporte, remitente: str, correo_remitente: str) -> tuple[str | None, str, str]:
        """(cédula confirmada, código, motivo). Sin cédula confirmada, la entrega no se le asigna a nadie."""
        if not self.validar_documento:
            # Solo con Bases anonimizadas, que no traen las cédulas de los documentos: se cruza por nombre.
            cedula = soporte.cedula if soporte.cedula in self.expectativas else (
                identificar(remitente, self.expectativas) or identificar(soporte.nombre or "", self.expectativas))
            return cedula, "I-01", "La persona no está en la Base del mes."
        if not (soporte.cedula or "").isdigit():
            return None, "I-03", "No se pudo confirmar la cédula del documento."
        if soporte.cedula not in self.expectativas:
            return None, "I-01", "La cédula del documento no está en la Base del mes."
        if self._es_de_otra_persona(soporte.cedula, remitente, correo_remitente):
            return None, "I-03", ("El remitente figura como una persona distinta a la del documento. "
                                  "La analista confirma de quién es.")
        return soporte.cedula, "", ""

    def _conservar(self, cedula: str, previo: Resultado, motivo: str, recibido: date | None) -> Resultado:
        """Anota una entrega que no cambia el estado. Devuelve una copia con el motivo, para el registro."""
        self._anotar(cedula, "LECTURA", f"{motivo} Se conserva el estado {previo.estado.value}.", recibido)
        return previo.model_copy(update={"motivo": motivo})

    def recibir(self, soporte: Soporte, recibido: date | None = None, remitente: str = "",
                es_ajuste: bool = False, correo_remitente: str = "") -> tuple[str | None, Resultado]:
        cedula, codigo, motivo = self._quien(soporte, remitente, correo_remitente)
        if cedula is None:
            # Identificar va antes que validar: sin identidad confirmada no hay estado, suma ni correo.
            resultado = Resultado(estado=Estado.REVISION_MANUAL, codigo_error=codigo, motivo=motivo,
                                  tardio=bool(recibido and recibido > self.fecha_limite))
            self._anotar(None, "IDENTIDAD", motivo, recibido)
            for posible in (soporte.cedula, self.identificar_remitente(remitente, correo_remitente)):
                if posible in self.expectativas:
                    self.dejar_en_revision(posible, resultado, recibido)
            return None, resultado
        esperado = self.expectativas.get(cedula or "")
        previo = self.estados.get(cedula or "")
        ibc_previo = 0
        if esperado and previo and previo.estado == Estado.PENDIENTE_AJUSTE:
            ibc_previo = previo.ibc_pagado or 0  # 4.8: se suma la planilla original y la de ajuste
        evaluado = soporte if self.validar_documento else soporte.model_copy(update={"cedula": None})
        # El indicador cuenta el primer correo recibido.
        primero = self.recibidos.get(cedula or "", recibido)
        resultado = evaluar(evaluado, esperado, self.periodo, self.reglas, primero, self.fecha_limite, ibc_previo)
        if previo and previo.habilita and resultado.estado == Estado.OTRO_PERIODO:
            # La planilla de otro mes (por ejemplo, la siguiente, anticipada) no anula la de este.
            self._anotar(cedula, "LECTURA", f"{resultado.motivo} Se conserva el estado {previo.estado.value}.", recibido)
            return cedula, resultado
        if esperado and previo and previo.codigo_error == "R-03":
            # Ya hay una duda sobre qué planillas contar: otra entrega no la resuelve.
            return cedula, self._conservar(cedula, previo, "El caso sigue en revisión (R-03); esta entrega no lo "
                                                           "cambia y la analista debe revisarla.", recibido)
        contadas = self.contadas.get(cedula or "", [])
        if (previo and previo.estado in (Estado.PENDIENTE_AJUSTE, Estado.AJUSTADO)
                and resultado.ibc_pagado is not None):
            parecidas = {comparar_planillas(soporte, c) for c in contadas}
            if "repetida" in parecidas:
                return cedula, self._conservar(cedula, previo, "Planilla repetida: ya se tuvo en cuenta y no se "
                                                               "suma otra vez.", recibido)
            if "dudosa" in parecidas:
                ibc_previo = 0
                resultado = resultado.model_copy(update={
                    "estado": Estado.REVISION_MANUAL, "codigo_error": "R-03", "ibc_pagado": None, "diferencia": None,
                    "motivo": "No se sabe si es una planilla de ajuste o una que ya se tuvo en cuenta; no se sumó. "
                              "La analista compara las planillas."})
        if esperado is not None:
            self.contadas[esperado.cedula] = ([] if resultado.ibc_pagado is None
                                              else (contadas if ibc_previo else []) + [soporte])
            self.estados[esperado.cedula] = resultado
            self.soportes.setdefault(esperado.cedula, []).append(soporte)
            if recibido:
                self.recibidos.setdefault(esperado.cedula, recibido)
        tipo = "Ajuste. " if (es_ajuste or ibc_previo) and resultado.codigo_error != "R-03" else ""
        self._anotar(cedula, resultado.estado.value,
                     f"{tipo}{resultado.motivo} Lectura: {soporte.origen_lectura} ({soporte.operador}).", recibido)
        return (esperado.cedula if esperado else None), resultado

    def cerrar_corte(self, hoy: date | None = None) -> list[str]:
        """Al cierre del día de corte, quienes siguen ESPERADO pasan a NO ENVIÓ."""
        pendientes = [c for c, r in self.estados.items() if r.estado == Estado.ESPERADO]
        for cedula in pendientes:
            self.estados[cedula] = Resultado(estado=Estado.NO_ENVIO, motivo="No llegó planilla a la fecha límite.",
                                             ibc_requerido=self.estados[cedula].ibc_requerido)
            self._anotar(cedula, Estado.NO_ENVIO.value, "Corte del plazo.", hoy)
        return pendientes

    def resumen(self) -> dict[str, int]:
        cuenta: dict[str, int] = {}
        for resultado in self.estados.values():
            cuenta[resultado.estado.value] = cuenta.get(resultado.estado.value, 0) + 1
        return cuenta

    def indicador(self) -> dict[str, int | None]:
        return {c: r.indicador for c, r in self.estados.items()}
