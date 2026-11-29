"""Días hábiles en Colombia."""
from __future__ import annotations

from datetime import date, timedelta

import holidays

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")


def es_habil(dia: date) -> bool:
    return dia.weekday() < 5 and dia not in holidays.CO(years=dia.year)


def n_esimo_dia_habil(anio: int, mes: int, n: int = 5) -> date:
    """Fecha del n-ésimo día hábil del mes (por defecto el quinto, el corte de entrega)."""
    dia, cuenta = date(anio, mes, 1), 0
    while True:
        if es_habil(dia):
            cuenta += 1
            if cuenta == n:
                return dia
        dia += timedelta(days=1)


def dias_habiles_hasta(desde: date, hasta: date) -> int:
    """Días hábiles después de `desde` y hasta `hasta` inclusive. 0 si ya pasó."""
    dias, dia = 0, desde + timedelta(days=1)
    while dia <= hasta:
        dias += es_habil(dia)
        dia += timedelta(days=1)
    return dias


def mes_anterior(anio: int, mes: int) -> str:
    """El período AAAA-MM que se entrega en el mes dado (inverso de `mes_siguiente`)."""
    return f"{anio - 1}-12" if mes == 1 else f"{anio}-{mes - 1:02d}"


def mes_siguiente(periodo: str) -> tuple[int, int]:
    """El soporte del período AAAA-MM se entrega en el mes siguiente."""
    anio, mes = (int(x) for x in periodo.split("-"))
    return (anio + 1, 1) if mes == 12 else (anio, mes + 1)
