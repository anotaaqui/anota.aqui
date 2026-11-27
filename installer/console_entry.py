"""Entrada do console anota.aqui para o executável do instalador.

O PyInstaller congela este arquivo junto com o pacote anota_core e os
arquivos estáticos de anota_core/web.
"""

from __future__ import annotations

import sys

from anota_core.web.server import main

if __name__ == "__main__":
    raise SystemExit(main())
