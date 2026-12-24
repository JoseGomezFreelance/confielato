# SPDX-License-Identifier: GPL-3.0-or-later
"""El arranque (2.1): mira la versión de Python, crea las cuatro fronteras reales y llama a `principal`. Se lanza desde la raíz
del repositorio con `PYTHONPATH=src python3 -m confielato`.

Arriba solo se importa lo que carga con cualquier Python 3 reciente: los demás módulos usan piezas nuevas (`tomllib`) y con uno
antiguo se caerían antes de poder avisar."""
import sys

from .ajustes import CODIGO_DE_SALIDA_SIN_EMPEZAR, PYTHON_MINIMO


def aviso_de_python_antiguo(version):
    """La versión (como `sys.version_info`) -> el aviso si es anterior a la mínima; ninguno si vale."""
    if tuple(version[:len(PYTHON_MINIMO)]) >= PYTHON_MINIMO:
        return None
    minima = ".".join(str(numero) for numero in PYTHON_MINIMO)
    esta = ".".join(str(numero) for numero in version[:len(PYTHON_MINIMO) + 1])
    return f"ConFielato necesita Python {minima} o posterior; este es el {esta}."


def main(version=sys.version_info):
    """La versión de Python -> el código de salida: 2 con uno antiguo; si no, el de `principal.arrancar` con las fronteras reales
    (los módulos `disco`, `red`, `reloj` y `terminal`)."""
    aviso = aviso_de_python_antiguo(version)
    if aviso is not None:
        print(aviso)  # aquí y no en `terminal`, que con un Python antiguo puede no cargar
        return CODIGO_DE_SALIDA_SIN_EMPEZAR
    from . import disco, principal, red, reloj, terminal
    return principal.arrancar(None, disco, red, reloj, terminal)


if __name__ == "__main__":
    sys.exit(main())
