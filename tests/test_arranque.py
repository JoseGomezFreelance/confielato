# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del arranque (`__main__.py`): con un Python antiguo, un aviso y la salida 2, antes de cargar nada que se caiga."""
import ast
import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import _ruta
from confielato import __main__ as arranque
from confielato import disco, principal, red, reloj, terminal

FICHERO = _ruta.RAIZ / "src" / "confielato" / "__main__.py"


class PruebasDeLaVersionDePython(unittest.TestCase):
    def test_con_la_minima_o_una_posterior_no_hay_aviso(self):
        for version in ((3, 12, 0), (3, 12, 1), (3, 13, 0), (4, 0, 0)):
            with self.subTest(version):
                self.assertIsNone(arranque.aviso_de_python_antiguo(version))

    def test_con_una_anterior_dice_cual_hace_falta_y_cual_es_esta(self):
        for version, escrita in (((3, 11, 9), "3.11.9"), ((3, 9, 0), "3.9.0")):
            with self.subTest(version):
                self.assertEqual(arranque.aviso_de_python_antiguo(version), f"ConFielato necesita Python 3.12 o posterior; este es el {escrita}.")

    def test_con_una_anterior_sale_con_2_y_una_linea_sin_empezar_la_revision(self):
        salida = io.StringIO()
        with mock.patch.object(principal, "arrancar") as arrancar, redirect_stdout(salida):
            codigo = arranque.main((3, 11, 9))
        self.assertEqual(codigo, 2)
        self.assertEqual(salida.getvalue(), "ConFielato necesita Python 3.12 o posterior; este es el 3.11.9.\n")
        arrancar.assert_not_called()

    def test_con_la_minima_llama_al_programa_con_las_fronteras_de_verdad(self):
        with mock.patch.object(principal, "arrancar", return_value=0) as arrancar:
            self.assertEqual(arranque.main((3, 12, 0)), 0)
        arrancar.assert_called_once_with(None, disco, red, reloj, terminal)

    def test_al_cargarse_no_importa_nada_que_un_python_antiguo_no_tenga(self):
        """Los demás módulos usan `tomllib` y otras cosas nuevas: si se importan arriba, el programa se cae antes de avisar."""
        arbol = ast.parse(FICHERO.read_text(encoding="utf-8"))
        importados = []
        for nodo in arbol.body:
            if isinstance(nodo, ast.Import):
                importados += [alias.name for alias in nodo.names]
            elif isinstance(nodo, ast.ImportFrom):
                importados.append("." * nodo.level + (nodo.module or ""))
        self.assertEqual(sorted(importados), [".ajustes", "sys"])


if __name__ == "__main__":
    unittest.main()
