# SPDX-License-Identifier: GPL-3.0-or-later
"""Pone `src/` en la ruta de importación para que las pruebas encuentren `confielato`.

No es una prueba (su nombre no empieza por `test_`). Cada prueba lo importa antes que el paquete:
    import _ruta  # noqa: F401
"""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
