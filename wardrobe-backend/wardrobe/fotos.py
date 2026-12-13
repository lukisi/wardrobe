"""Helpers for FotoCostume ordering (principal = ordine 0)."""

from __future__ import annotations

from django.db import transaction
from django.db.models import Max

from .models import FotoCostume, Inventario


def next_foto_ordine(costume: Inventario) -> int:
    max_ordine = costume.foto.aggregate(m=Max('ordine'))['m']
    if max_ordine is None:
        return 0
    return int(max_ordine) + 1


@transaction.atomic
def renumber_foto(costume: Inventario) -> None:
    """Normalize ordine to 0..n-1 preserving current relative order."""
    for index, foto in enumerate(costume.foto.order_by('ordine', 'id')):
        if foto.ordine != index:
            foto.ordine = index
            foto.save(update_fields=['ordine'])


@transaction.atomic
def set_foto_principale(foto: FotoCostume) -> FotoCostume:
    """Make ``foto`` ordine=0; shift others while keeping relative order."""
    costume = foto.costume
    others = list(
        FotoCostume.objects.filter(costume=costume)
        .exclude(pk=foto.pk)
        .order_by('ordine', 'id')
    )
    if foto.ordine != 0:
        foto.ordine = 0
        foto.save(update_fields=['ordine'])
    for index, other in enumerate(others, start=1):
        if other.ordine != index:
            other.ordine = index
            other.save(update_fields=['ordine'])
    return foto


@transaction.atomic
def delete_foto(foto: FotoCostume) -> None:
    costume = foto.costume
    foto.delete()
    renumber_foto(costume)
