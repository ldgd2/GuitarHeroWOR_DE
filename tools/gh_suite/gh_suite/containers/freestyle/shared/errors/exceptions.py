"""Excepciones tipadas de `djhero`."""
from __future__ import annotations


class DjHeroError(Exception):
    """Error base del paquete djhero."""


class DjHeroFormatError(DjHeroError):
    """Error al validar cabecera o estructura binaria."""


class UnsupportedAssetError(DjHeroError):
    """Formato o variante aún no soportada."""
