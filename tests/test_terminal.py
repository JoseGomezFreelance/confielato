# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de `terminal.py`: la línea de órdenes (T83, N67, N60) y las tres funciones de la pantalla (2.2, 4.1)."""
import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import _ruta  # noqa: F401
from confielato import terminal
from confielato.registros import ErrorDeEntrada, Peticion

# X07, palabra por palabra (5.2)
USO = "Uso: python3 -m confielato [--casa RUTA] [--nucleo RUTA] [--entorno RUTA] [--zip RUTA] [--repositorio PROPIETARIO/REPO] [--sin-red]"

CON_VALOR = [("--casa", "casa", "/home/c"), ("--nucleo", "ruta_del_nucleo", "/home/n"), ("--entorno", "ruta_del_entorno", "/home/e"),
             ("--zip", "zip", "/home/z.zip"), ("--repositorio", "repositorio", "dueno/repo")]


def sin_preguntar():
    """Si algo pregunta, la prueba falla (N67: una opción mala sale sin preguntar nada)."""
    return mock.patch("builtins.input", side_effect=AssertionError("no debía preguntar"))


class PruebasDeLaLineaDeOrdenes(unittest.TestCase):

    def test_T83_cada_opcion_con_valor_en_sus_dos_formas(self):
        """Normas: N67. Datos: argumentos escritos en la prueba."""
        for opcion, campo, valor in CON_VALOR:
            for forma in ([opcion, valor], [f"{opcion}={valor}"]):
                with self.subTest(forma=forma):
                    peticion = terminal.leer_orden(forma)
                    self.assertEqual(getattr(peticion, campo), valor)
                    otros = {c for _, c, _ in CON_VALOR} - {campo}
                    self.assertTrue(all(getattr(peticion, c) is None for c in otros))
                    self.assertFalse(peticion.sin_red)

    def test_T83_sin_red_es_una_opcion_sin_valor(self):
        """Normas: N67. Datos: argumentos escritos en la prueba."""
        self.assertTrue(terminal.leer_orden(["--sin-red"]).sin_red)
        self.assertFalse(terminal.leer_orden([]).sin_red)

    def test_T83_las_seis_juntas_y_en_cualquier_orden(self):
        """Normas: N67. Datos: argumentos escritos en la prueba."""
        peticion = terminal.leer_orden(["--sin-red", "--zip=z.zip", "--repositorio", "a/b", "--casa", "c", "--entorno=e", "--nucleo", "n"])
        self.assertEqual((peticion.casa, peticion.ruta_del_nucleo, peticion.ruta_del_entorno, peticion.zip, peticion.repositorio, peticion.sin_red),
                         ("c", "n", "e", "z.zip", "a/b", True))

    def test_T83_un_valor_puede_llevar_un_igual_dentro(self):
        """Normas: N67. Datos: argumentos escritos en la prueba."""
        self.assertEqual(terminal.leer_orden(["--casa=/a=b"]).casa, "/a=b")

    def test_T83_sin_argumentos_no_hay_nada_y_se_pregunta_todo(self):
        """Normas: N67, N01. Datos: ninguno."""
        peticion = terminal.leer_orden([])
        self.assertEqual(peticion, Peticion(con_preguntas=True))
        self.assertIsNone(peticion.casa)
        self.assertTrue(peticion.con_preguntas)

    def test_T83_con_preguntas_es_falso_solo_si_se_dan_casa_y_zip(self):
        """Normas: N46, N67. Datos: argumentos escritos en la prueba."""
        self.assertFalse(terminal.leer_orden(["--casa", "c", "--zip", "z"]).con_preguntas)
        self.assertTrue(terminal.leer_orden(["--casa", "c"]).con_preguntas)
        self.assertTrue(terminal.leer_orden(["--zip", "z"]).con_preguntas)
        self.assertTrue(terminal.leer_orden(["--sin-red"]).con_preguntas)

    def _error(self, argumentos):
        with sin_preguntar(), self.assertRaises(ErrorDeEntrada) as contexto:
            terminal.leer_orden(argumentos)
        return contexto.exception

    def test_T83_una_opcion_desconocida_da_x07_y_salida_2(self):
        """Normas: N67, N60. Datos: argumentos escritos en la prueba."""
        error = self._error(["--casa", "c", "--colores"])
        self.assertEqual(error.mensaje, f"Opción no válida: --colores.\n{USO}")
        self.assertEqual(error.codigo, 2)

    def test_T83_ayuda_es_una_opcion_desconocida(self):
        """Normas: N67. Datos: argumentos escritos en la prueba."""
        for ayuda in ("--ayuda", "-h", "--help"):
            with self.subTest(ayuda=ayuda):
                self.assertEqual(self._error([ayuda]).mensaje, f"Opción no válida: {ayuda}.\n{USO}")

    def test_T83_un_argumento_suelto_es_una_opcion_desconocida(self):
        """Normas: N67. Datos: argumentos escritos en la prueba."""
        self.assertEqual(self._error(["nodo.zip"]).mensaje, f"Opción no válida: nodo.zip.\n{USO}")

    def test_T83_una_opcion_repetida_da_x07_con_su_nombre_en_las_dos_formas(self):
        """Normas: N67. Datos: argumentos escritos en la prueba."""
        for argumentos in (["--zip", "a", "--zip", "b"], ["--zip=a", "--zip=b"], ["--zip", "a", "--zip=b"], ["--sin-red", "--sin-red"]):
            with self.subTest(argumentos=argumentos):
                error = self._error(argumentos)
                nombre = argumentos[-1].split("=")[0] if argumentos[-1].startswith("--") else "--zip"
                self.assertEqual(error.mensaje, f"Opción no válida: {nombre}.\n{USO}")
                self.assertEqual(error.codigo, 2)

    def test_T83_una_opcion_sin_valor_da_x07(self):
        """Normas: N67. Datos: argumentos escritos en la prueba."""
        casos = [["--casa"], ["--casa="], ["--zip", "--sin-red"], ["--zip", "--casa", "c"], ["--sin-red", "--repositorio"]]
        for argumentos in casos:
            with self.subTest(argumentos=argumentos):
                error = self._error(argumentos)
                self.assertTrue(error.mensaje.endswith(USO))
                self.assertEqual(error.codigo, 2)
        self.assertEqual(self._error(["--zip", "--sin-red"]).mensaje, f"Opción no válida: --zip.\n{USO}")

    def test_T83_sin_red_con_valor_no_vale(self):
        """Normas: N67. Datos: argumentos escritos en la prueba."""
        self.assertEqual(self._error(["--sin-red=si"]).mensaje, f"Opción no válida: --sin-red.\n{USO}")

    def test_T83_sin_argumentos_explicitos_lee_los_de_sys_argv(self):
        """Normas: N67. Datos: argumentos escritos en la prueba."""
        with mock.patch("sys.argv", ["confielato", "--sin-red"]):
            self.assertTrue(terminal.leer_orden().sin_red)


class PruebasDeLaPantalla(unittest.TestCase):

    def test_preguntar_muestra_el_texto_tal_cual_y_devuelve_lo_que_se_escribe(self):
        """Normas: N01. Datos: el texto de X01."""
        with mock.patch("builtins.input", return_value="/home/c") as entrada:
            self.assertEqual(terminal.preguntar("Carpeta de ComfyUI: "), "/home/c")
        entrada.assert_called_once_with("Carpeta de ComfyUI: ")

    def test_preguntar_deja_pasar_ctrl_c(self):
        """Normas: N47 (T68). Datos: ninguno."""
        with mock.patch("builtins.input", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            terminal.preguntar("Zip del nodo: ")

    def test_decir_escribe_el_texto_y_un_salto_de_linea(self):
        """Normas: N60. Datos: un texto."""
        salida = io.StringIO()
        with redirect_stdout(salida):
            terminal.decir("Listo.")
        self.assertEqual(salida.getvalue(), "Listo.\n")


if __name__ == "__main__":
    unittest.main()
