# SPDX-License-Identifier: GPL-3.0-or-later
"""T81: cada norma N01 a N68 tiene una prueba que la cita o está en `NORMAS_SIN_PRUEBA` con su motivo (N66)."""
import glob
import os
import re
import unittest

import _ruta  # noqa: F401

RAIZ_DEL_REPOSITORIO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRUEBAS = os.path.join(RAIZ_DEL_REPOSITORIO, "tests", "test_*.py")
PRIMERA_NORMA = 1
ULTIMA_NORMA = 68

# Normas sin prueba propia y por qué. Las parciales (N11, N23, N47, N61, N65) tienen prueba y no van aquí.
NORMAS_SIN_PRUEBA = {
    "N40": "Es una negación del programa («no se simula la instalación»): no se puede probar que algo no se hace; lo garantiza T76, que prohíbe subprocess, exec e importlib.",
}

_NORMAS_CITADAS = re.compile(r"Normas:([^\n]*?)\. Datos:")
_UNA_NORMA = re.compile(r"N\d\d")


def normas_citadas_por_las_pruebas(textos):
    """Una lista de textos de ficheros de pruebas -> el conjunto de normas que citan en la primera línea de un docstring."""
    citadas = set()
    for texto in textos:
        for bloque in _NORMAS_CITADAS.findall(texto):
            citadas.update(_UNA_NORMA.findall(bloque))
    return citadas


def fallos_de_cobertura(citadas, sin_prueba):
    """Las normas citadas y las exceptuadas -> la lista de fallos: normas sin prueba ni excepción, o en las dos cosas."""
    esperadas = {f"N{n:02d}" for n in range(PRIMERA_NORMA, ULTIMA_NORMA + 1)}
    fallos = []
    for norma in sorted(esperadas - citadas - set(sin_prueba)):
        fallos.append(f"{norma} no tiene prueba ni motivo en NORMAS_SIN_PRUEBA")
    for norma in sorted(citadas & set(sin_prueba)):
        fallos.append(f"{norma} está en una prueba y en NORMAS_SIN_PRUEBA a la vez")
    for norma in sorted(set(sin_prueba) - esperadas):
        fallos.append(f"{norma} está en NORMAS_SIN_PRUEBA y no es una norma")
    for norma, motivo in sorted(sin_prueba.items()):
        if not motivo.strip():
            fallos.append(f"{norma} está en NORMAS_SIN_PRUEBA sin motivo")
    return fallos


class PruebasDeLaCobertura(unittest.TestCase):
    def test_T81_cada_norma_tiene_prueba_o_motivo_y_nunca_las_dos_cosas(self):
        """Normas: N66. Datos: los test_*.py."""
        textos = []
        for ruta in sorted(glob.glob(PRUEBAS)):
            with open(ruta, encoding="utf-8") as fichero:
                textos.append(fichero.read())
        self.assertEqual(fallos_de_cobertura(normas_citadas_por_las_pruebas(textos), NORMAS_SIN_PRUEBA), [])

    def test_T81_el_detector_ve_cada_clase_de_fallo(self):
        """Normas: N66. Datos: conjuntos escritos en la prueba."""
        self.assertEqual(fallos_de_cobertura(set(), {}).count("N01 no tiene prueba ni motivo en NORMAS_SIN_PRUEBA"), 1)
        todas = {f"N{n:02d}" for n in range(PRIMERA_NORMA, ULTIMA_NORMA + 1)}
        self.assertEqual(fallos_de_cobertura(todas, {}), [])
        self.assertEqual(fallos_de_cobertura(todas, {"N40": "x"}), ["N40 está en una prueba y en NORMAS_SIN_PRUEBA a la vez"])
        self.assertEqual(fallos_de_cobertura(todas - {"N40"}, {"N40": " "}), ["N40 está en NORMAS_SIN_PRUEBA sin motivo"])
        self.assertEqual(fallos_de_cobertura(todas, {"N99": "x"}).count("N99 está en NORMAS_SIN_PRUEBA y no es una norma"), 1)

    def test_T81_el_extractor_lee_la_primera_linea_del_docstring(self):
        """Normas: N66. Datos: textos escritos en la prueba."""
        texto = '"""Normas: N47, N56. Datos: MA11."""\n"""Normas: N60. Datos: ninguno."""'
        self.assertEqual(normas_citadas_por_las_pruebas([texto]), {"N47", "N56", "N60"})


if __name__ == "__main__":
    unittest.main()
