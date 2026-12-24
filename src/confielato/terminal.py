# SPDX-License-Identifier: GPL-3.0-or-later
"""La frontera de la pantalla y del teclado (2.2): la línea de órdenes, las preguntas y lo que se dice.

Solo este fichero usa `input`, `print`, `sys.argv` y `sys.stdin` (T76). Las opciones se leen a mano, sin `argparse`,
que escribe sus mensajes en inglés y sale por su cuenta (5.1).
"""
import sys

from .ajustes import (
    AVISO_DE_OPCION_NO_VALIDA,
    CODIGO_DE_SALIDA_SIN_EMPEZAR,
    OPCION_CASA,
    OPCION_ENTORNO,
    OPCION_NUCLEO,
    OPCION_REPOSITORIO,
    OPCION_SIN_RED,
    OPCION_ZIP,
    USO_DE_LA_LINEA_DE_ORDENES,
)
from .registros import ErrorDeEntrada, Peticion

OPCIONES_CON_VALOR = (OPCION_CASA, OPCION_NUCLEO, OPCION_ENTORNO, OPCION_ZIP, OPCION_REPOSITORIO)
TODAS_LAS_OPCIONES = OPCIONES_CON_VALOR + (OPCION_SIN_RED,)


def _opcion_mala(opcion):
    return ErrorDeEntrada(f"{AVISO_DE_OPCION_NO_VALIDA} {opcion}.\n{USO_DE_LA_LINEA_DE_ORDENES}", CODIGO_DE_SALIDA_SIN_EMPEZAR)


def leer_orden(argumentos=None):
    """La línea de órdenes (sin el nombre del programa) -> `Peticion` parcial. Sin argumentos, lee `sys.argv`.

    Una opción desconocida, repetida o sin valor: `ErrorDeEntrada` con X07 y la salida 2, sin preguntar nada (N67).
    """
    if argumentos is None:
        argumentos = sys.argv[1:]
    valores = {}
    sin_red = False
    pendientes = list(argumentos)
    while pendientes:
        opcion, separador, valor = pendientes.pop(0).partition("=")
        if opcion == OPCION_SIN_RED and not separador:
            if sin_red:
                raise _opcion_mala(opcion)
            sin_red = True
            continue
        if opcion not in OPCIONES_CON_VALOR or opcion in valores:
            raise _opcion_mala(opcion)
        if not separador and pendientes and pendientes[0].partition("=")[0] not in TODAS_LAS_OPCIONES:
            valor = pendientes.pop(0)  # el valor es el argumento que sigue, si no es el nombre de otra opción
        if not valor:
            raise _opcion_mala(opcion)
        valores[opcion] = valor
    return Peticion(casa=valores.get(OPCION_CASA), ruta_del_nucleo=valores.get(OPCION_NUCLEO), ruta_del_entorno=valores.get(OPCION_ENTORNO),
                    zip=valores.get(OPCION_ZIP), repositorio=valores.get(OPCION_REPOSITORIO), sin_red=sin_red,
                    con_preguntas=not (OPCION_CASA in valores and OPCION_ZIP in valores))


def preguntar(texto):
    """Texto de la pregunta -> la respuesta tal como se escribió. Ctrl-C: deja pasar `KeyboardInterrupt` (N47)."""
    return input(texto)


def decir(texto):
    """Escribe el texto y un salto de línea. No falla."""
    print(texto)
