# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de la carpeta de datos (T80): dónde está y que nada se escribe fuera de la que se elige."""
import os
import tempfile
import unittest
from unittest import mock

import _ruta  # noqa: F401
from confielato import disco

RAIZ_DE_PRUEBAS = os.path.dirname(os.path.abspath(__file__))


def _ficheros(raiz):
    for carpeta, _, nombres in os.walk(raiz):
        for nombre in sorted(nombres):
            yield os.path.join(carpeta, nombre)


def _carpeta_por_defecto():
    return disco.CARPETA_DE_LOS_DATOS_POR_DEFECTO


def _foto(ruta):
    """Una carpeta -> {ruta: (tamaño, fecha de modificación)} de todo lo que contiene; vacío si no existe."""
    salida = {}
    for fichero in _ficheros(ruta):
        estado = os.stat(fichero)
        salida[fichero] = (estado.st_size, estado.st_mtime_ns)
    return salida


class PruebasDeLaCarpetaDeDatos(unittest.TestCase):
    def test_T80_con_la_variable_puesta_no_se_escribe_nada_en_la_carpeta_por_defecto(self):
        """Normas: N65. Datos: ninguno."""
        antes = _foto(_carpeta_por_defecto())
        with tempfile.TemporaryDirectory() as temporal:
            datos = os.path.join(temporal, "datos")
            anterior = os.environ.get(disco.VARIABLE_DE_LA_CARPETA_DE_DATOS)
            os.environ[disco.VARIABLE_DE_LA_CARPETA_DE_DATOS] = datos
            try:
                self.assertEqual(disco.carpeta_de_datos(), datos)
                disco.guardar_informe("# x\n", "{}\n", disco.carpeta_de_datos(), "2026-01-02_120000_nodo-x")
            finally:
                if anterior is None:
                    del os.environ[disco.VARIABLE_DE_LA_CARPETA_DE_DATOS]
                else:
                    os.environ[disco.VARIABLE_DE_LA_CARPETA_DE_DATOS] = anterior
            self.assertTrue(os.path.isdir(datos))
        self.assertEqual(_foto(_carpeta_por_defecto()), antes)

    def test_T80_sin_la_variable_o_con_ella_vacia_la_carpeta_es_data_dentro_del_programa(self):
        """Normas: N65. Datos: ninguno."""
        esperada = os.path.join(os.path.dirname(RAIZ_DE_PRUEBAS), "data")
        with mock.patch.dict(os.environ):
            os.environ.pop(disco.VARIABLE_DE_LA_CARPETA_DE_DATOS, None)
            self.assertEqual(disco.carpeta_de_datos(), esperada)
            os.environ[disco.VARIABLE_DE_LA_CARPETA_DE_DATOS] = ""
            self.assertEqual(disco.carpeta_de_datos(), esperada)

    def test_T80_la_carpeta_por_defecto_no_depende_de_desde_donde_se_lanza(self):
        """Normas: N65. Datos: ninguno."""
        self.assertTrue(os.path.isabs(disco.CARPETA_DE_LOS_DATOS_POR_DEFECTO))

    def test_T80_git_no_sube_la_carpeta_por_defecto(self):
        """Normas: N65. Datos: el `.gitignore`. Los informes son datos personales."""
        with open(os.path.join(os.path.dirname(RAIZ_DE_PRUEBAS), ".gitignore"), encoding="utf-8") as fichero:
            self.assertIn("data/", fichero.read().splitlines())


if __name__ == "__main__":
    unittest.main()
