# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de las fronteras (2.2): T68, T77."""
import ast
import builtins
import os
import unittest
from unittest import mock

import _ruta  # noqa: F401
from _casas import fabricar_casa
from _falsos import Escenario, lanzar, red_de_un_nodo_normal
from confielato import disco, reloj, terminal

PAQUETE = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "src", "confielato")


def _ficheros():
    return sorted(n for n in os.listdir(PAQUETE) if n.endswith(".py"))


def _atrapa_ctrl_c(arbol):
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ExceptHandler) and nodo.type is not None:
            tipos = nodo.type.elts if isinstance(nodo.type, ast.Tuple) else [nodo.type]
            if any(isinstance(t, ast.Name) and t.id == "KeyboardInterrupt" for t in tipos):
                return True
    return False


class PruebasDeLasFronteras(unittest.TestCase):
    def test_T68_ningun_except_keyboardinterrupt_fuera_de_principal(self):
        """Normas: N47. Datos: ninguno."""
        for nombre in _ficheros():
            with open(os.path.join(PAQUETE, nombre), encoding="utf-8") as fichero:
                arbol = ast.parse(fichero.read())
            self.assertEqual(_atrapa_ctrl_c(arbol), nombre == "principal.py", nombre)

    def test_T68_preguntar_y_dormir_dejan_pasar_ctrl_c(self):
        """Normas: N47. Datos: ninguno."""
        with mock.patch.object(builtins, "input", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            terminal.preguntar("¿? ")
        with mock.patch("time.sleep", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            reloj.dormir(1)

    def _foto(self, raiz):
        foto = {}
        for carpeta, carpetas, nombres in os.walk(raiz):
            for nombre in carpetas + nombres:
                ruta = os.path.join(carpeta, nombre)
                datos = os.stat(ruta)
                foto[ruta] = (datos.st_size, datos.st_mtime_ns)
        return foto

    def test_T77_casa_y_zip_quedan_igual_y_solo_se_escribe_en_la_carpeta_de_datos(self):
        """Normas: N10, N35. Datos: CASA-BASE; MZ01."""
        e = Escenario(self)
        antes = (self._foto(e.casa), self._foto(e.zip) if os.path.isdir(e.zip) else os.stat(e.zip).st_mtime_ns)
        abiertos_para_escribir = []
        abrir = builtins.open

        def vigilante(ruta, modo="r", *a, **k):
            if isinstance(modo, str) and any(c in modo for c in "wax+"):
                abiertos_para_escribir.append(str(ruta))
            return abrir(ruta, modo, *a, **k)
        f = e.fronteras(red=red_de_un_nodo_normal())
        with mock.patch.object(builtins, "open", vigilante):
            self.assertEqual(lanzar(e.peticion(repositorio="autor-ejemplo/nodo-ejemplo"), f), 0)
        despues = (self._foto(e.casa), self._foto(e.zip) if os.path.isdir(e.zip) else os.stat(e.zip).st_mtime_ns)
        self.assertEqual(antes, despues)
        self.assertTrue(all(r.startswith(e.datos) for r in abiertos_para_escribir), abiertos_para_escribir)

    def test_T77_la_casa_leida_trae_su_entorno_sin_fijar_el_sistema(self):
        """Normas: N35. Datos: CASA-BASE."""
        import tempfile
        with tempfile.TemporaryDirectory() as base:
            casa, _nucleo, _entorno = fabricar_casa(base)
            leida = disco.leer_casa(casa)
        self.assertEqual(leida.entorno["python_version"], "3.12")
        self.assertEqual(leida.entorno["extra"], "")
        self.assertTrue(leida.entorno["sys_platform"] and leida.entorno["platform_machine"] is not None)


if __name__ == "__main__":
    unittest.main()


# --- T76: cada frontera solo en su fichero ----------------------------------------------------------------------------------

PROHIBIDO_EN_TODO_EL_PROGRAMA = {"subprocess", "pickle", "marshal", "ctypes", "importlib"}
LLAMADAS_PROHIBIDAS = {"exec", "eval", "compile"}
SOLO_EN_RED = {"socket", "ssl"}
URLLIB_QUE_ABRE_CONEXIONES = ("urllib.request", "urllib.error")  # `urllib.parse` trocea textos: es puro y vale en cualquier fichero
SOLO_EN_TERMINAL_LAS_LLAMADAS = {"input", "print", "open"}
SOLO_EN_DISCO = {"listdir", "scandir", "walk", "stat", "makedirs", "mkdir", "replace", "remove", "unlink", "environ", "getenv", "chmod"}


def _importados(arbol):
    nombres = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            nombres += [a.name for a in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0 and nodo.module:
            nombres.append(nodo.module + ("." + nodo.names[0].name if nodo.module == "http" else ""))
    return nombres


class PruebasDeCadaFronteraEnSuFichero(unittest.TestCase):
    def _arboles(self):
        for nombre in _ficheros():
            with open(os.path.join(PAQUETE, nombre), encoding="utf-8") as fichero:
                yield nombre, ast.parse(fichero.read())

    def test_T76_lo_prohibido_no_esta_en_ningun_fichero(self):
        """Normas: N12. Datos: ninguno."""
        for nombre, arbol in self._arboles():
            raiz = {i.split(".")[0] for i in _importados(arbol)}
            self.assertEqual(raiz & PROHIBIDO_EN_TODO_EL_PROGRAMA, set(), nombre)
            llamadas = {n.func.id for n in ast.walk(arbol) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
            self.assertEqual(llamadas & LLAMADAS_PROHIBIDAS, set(), nombre)

    def test_T76_la_red_solo_en_red_py(self):
        """Normas: N12. Datos: ninguno. `http.HTTPStatus` y `http.HTTPMethod` son constantes y `urllib.parse` trocea textos: se pueden nombrar fuera."""
        for nombre, arbol in self._arboles():
            importados = _importados(arbol)
            if nombre != "red.py":
                self.assertEqual({i.split(".")[0] for i in importados} & SOLO_EN_RED, set(), nombre)
                self.assertFalse([i for i in importados if i.startswith(URLLIB_QUE_ABRE_CONEXIONES)], nombre)
                self.assertFalse([i for i in importados if i.startswith("http") and i not in ("http.HTTPStatus", "http.HTTPMethod")], nombre)

    def test_T76_el_reloj_solo_en_reloj_py(self):
        """Normas: N12. Datos: ninguno. Leer una fecha ya escrita no es tocar el reloj."""
        for nombre, arbol in self._arboles():
            if nombre == "reloj.py":
                continue
            self.assertNotIn("time", {i.split(".")[0] for i in _importados(arbol)}, nombre)
            preguntan_la_hora = [n for n in ast.walk(arbol) if isinstance(n, ast.Attribute) and n.attr in ("now", "today", "utcnow", "sleep", "time")]
            self.assertEqual(preguntan_la_hora, [], nombre)

    def test_T76_la_pantalla_y_el_teclado_solo_en_terminal_py(self):
        """Normas: N12. Datos: ninguno."""
        for nombre, arbol in self._arboles():
            llamadas = {n.func.id for n in ast.walk(arbol) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
            if nombre == "__main__.py":  # el aviso de Python antiguo sale antes de poder cargar `terminal`
                llamadas -= {"print"}
            if nombre != "terminal.py":
                self.assertEqual(llamadas & {"input", "print"}, set(), nombre)
            if nombre not in ("disco.py", "terminal.py"):
                self.assertNotIn("open", llamadas, nombre)
            usos_de_sys = [n for n in ast.walk(arbol) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "sys"
                           and n.attr in ("argv", "stdin", "stdout", "stderr")]
            if nombre != "terminal.py":
                self.assertEqual(usos_de_sys, [], nombre)

    def test_T76_el_disco_y_la_maquina_solo_en_disco_py(self):
        """Normas: N12. Datos: ninguno. `platform` y `sys.platform` solo se leen en `disco.py`."""
        for nombre, arbol in self._arboles():
            if nombre == "disco.py":
                continue
            self.assertNotIn("platform", {i.split(".")[0] for i in _importados(arbol)}, nombre)
            usos = [n for n in ast.walk(arbol) if isinstance(n, ast.Attribute) and ((n.attr in SOLO_EN_DISCO and isinstance(n.value, ast.Name) and n.value.id == "os")
                    or (n.attr == "platform" and isinstance(n.value, ast.Name) and n.value.id == "sys"))]
            self.assertEqual([(n.attr, n.lineno) for n in usos], [], nombre)
