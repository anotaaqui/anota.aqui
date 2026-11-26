"""Triagem por LLM configurável."""

from . import deepseek, settings, worker
from .settings import AIError

__all__ = ["AIError", "deepseek", "settings", "worker"]
