"""Catálogo: importação de cardápios externos."""

from . import kicardapio
from .kicardapio import CatalogImportError

__all__ = ["kicardapio", "CatalogImportError"]
