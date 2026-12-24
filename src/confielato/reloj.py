# SPDX-License-Identifier: GPL-3.0-or-later
"""La frontera del reloj (2.2): la hora y la espera. Solo este fichero toca `time` y `datetime` (T76).

Sin prueba propia (6.4): son dos funciones de una línea; en las pruebas se usa siempre un reloj falso (2.3).
"""
import datetime
import time


def ahora():
    """Nada -> la hora actual, con su huso. No falla."""
    return datetime.datetime.now().astimezone()


def dormir(segundos):
    """Espera `segundos`. Si lo interrumpe Ctrl-C, deja pasar `KeyboardInterrupt` (N47)."""
    time.sleep(segundos)
