# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de la entrada (T01 a T04): qué se pregunta, qué vale y qué se lee de la casa.

Aquí van las funciones de `disco.py` que reconocen una casa y un zip (`comprobar_entrada`, `leer_casa`, `armar_entorno`) y,
con las cuatro fronteras falsas, lo que `principal` pregunta y cuántas veces.
"""
import os
import platform
import sys
import tempfile
import unittest
from unittest import mock

import _casas
import _ruta  # noqa: F401
from confielato import disco
from confielato.registros import ESPERADO_EL_ENTORNO, ESPERADO_EL_NUCLEO, ESPERADO_EL_ZIP, ESPERADO_LA_CASA


class EnCarpeta(unittest.TestCase):

    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self.carpeta.cleanup)
        self.base = self.carpeta.name


class PruebasDeComprobarLaEntrada(EnCarpeta):

    def test_T03_una_casa_completa_y_una_parcial_valen(self):
        """Normas: N03. Datos: casas fabricadas en la prueba."""
        completa, _, _ = _casas.fabricar_casa(os.path.join(self.base, "a"))
        parcial, _, _ = _casas.fabricar_casa(os.path.join(self.base, "b"), parcial=True)
        self.assertIsNone(disco.comprobar_entrada(completa, ESPERADO_LA_CASA))
        self.assertIsNone(disco.comprobar_entrada(parcial, ESPERADO_LA_CASA))

    def test_T03_una_casa_que_no_vale_dice_lo_que_ha_mirado(self):
        """Normas: N01, N03. Datos: carpetas fabricadas en la prueba."""
        vacia = os.path.join(self.base, "vacia")
        os.makedirs(vacia)
        self.assertEqual(disco.comprobar_entrada(vacia, ESPERADO_LA_CASA), "no encuentro `main.py` ni `custom_nodes/`")
        self.assertIn("no existe", disco.comprobar_entrada(os.path.join(self.base, "no-esta"), ESPERADO_LA_CASA))
        fichero = os.path.join(self.base, "f.txt")
        open(fichero, "w").close()
        self.assertIn("no es una carpeta", disco.comprobar_entrada(fichero, ESPERADO_LA_CASA))
        self.assertIn("no has escrito nada", disco.comprobar_entrada("", ESPERADO_LA_CASA))
        self.assertIn("no has escrito nada", disco.comprobar_entrada("   ", ESPERADO_LA_CASA))

    def test_T03_el_nucleo_pide_main_py_y_el_entorno_pide_pyvenv_y_site_packages(self):
        """Normas: N03. Datos: carpetas fabricadas en la prueba."""
        casa, nucleo, entorno = _casas.fabricar_casa(os.path.join(self.base, "p"), parcial=True)
        self.assertIsNone(disco.comprobar_entrada(nucleo, ESPERADO_EL_NUCLEO))
        self.assertIsNone(disco.comprobar_entrada(entorno, ESPERADO_EL_ENTORNO))
        self.assertIn("main.py", disco.comprobar_entrada(casa, ESPERADO_EL_NUCLEO))
        self.assertIn("pyvenv.cfg", disco.comprobar_entrada(casa, ESPERADO_EL_ENTORNO))
        sin_site = os.path.join(self.base, "sin-site")
        os.makedirs(sin_site)
        open(os.path.join(sin_site, "pyvenv.cfg"), "w").close()
        self.assertIn("site-packages", disco.comprobar_entrada(sin_site, ESPERADO_EL_ENTORNO))

    def test_T04_solo_se_acepta_un_zip_de_verdad(self):
        """Normas: N04. Datos: ficheros fabricados en la prueba."""
        bueno = _casas.fabricar_zip(os.path.join(self.base, "n.zip"), _casas.NODO_MINIMO)
        self.assertIsNone(disco.comprobar_entrada(bueno, ESPERADO_EL_ZIP))
        falso = os.path.join(self.base, "falso.zip")  # la extensión no manda: manda la estructura
        with open(falso, "wb") as f:
            f.write(b"esto no es un zip")
        self.assertIn("la v1 solo lee zip", disco.comprobar_entrada(falso, ESPERADO_EL_ZIP))
        for nombre in ("n.tar.gz", "n.rar"):
            ruta = os.path.join(self.base, nombre)
            with open(ruta, "wb") as f:
                f.write(b"\x1f\x8b\x08\x00 no es un zip")
            self.assertIn("la v1 solo lee zip", disco.comprobar_entrada(ruta, ESPERADO_EL_ZIP))
        self.assertIn("la v1 solo lee zip", disco.comprobar_entrada(self.base, ESPERADO_EL_ZIP))  # una carpeta
        self.assertIn("no existe", disco.comprobar_entrada(os.path.join(self.base, "no-esta.zip"), ESPERADO_EL_ZIP))
        self.assertIn("no has escrito nada", disco.comprobar_entrada("", ESPERADO_EL_ZIP))

    def test_una_ruta_con_tilde_se_expande(self):
        """Normas: 0.1. Datos: la carpeta personal, falseada: `HOME` en Unix y `USERPROFILE` en Windows."""
        _casas.fabricar_casa(os.path.join(self.base, "h"))
        with mock.patch.dict(os.environ, {"HOME": self.base, "USERPROFILE": self.base}):
            self.assertIsNone(disco.comprobar_entrada("~/h/ComfyUI", ESPERADO_LA_CASA))

    def test_una_carpeta_sin_permiso_de_lectura_se_dice(self):
        """Normas: 0.1. Datos: carpeta fabricada en la prueba."""
        cerrada = os.path.join(self.base, "cerrada")
        os.makedirs(cerrada)
        with mock.patch("os.listdir", side_effect=PermissionError("sin permiso")), mock.patch("os.path.isdir", return_value=True):
            motivo = disco.comprobar_entrada(cerrada, ESPERADO_LA_CASA)
        self.assertIn("no se puede leer", motivo)


class PruebasDeArmarElEntorno(unittest.TestCase):

    def test_T77_el_entorno_trae_python_de_la_casa_y_el_sistema_de_la_maquina(self):
        """Normas: N35. Datos: una versión escrita en la prueba."""
        entorno = disco.armar_entorno("3.12.4")
        self.assertEqual((entorno["python_full_version"], entorno["python_version"], entorno["extra"]), ("3.12.4", "3.12", ""))
        self.assertEqual((entorno["sys_platform"], entorno["os_name"], entorno["platform_system"], entorno["platform_machine"]),
                         (sys.platform, os.name, platform.system(), platform.machine()))

    def test_sin_version_de_python_el_entorno_no_las_trae(self):
        """Normas: N35. Datos: ninguno."""
        for version in (None, "", "tres"):
            with self.subTest(version=version):
                entorno = disco.armar_entorno(version)
                self.assertNotIn("python_version", entorno)
                self.assertNotIn("python_full_version", entorno)
                self.assertEqual(entorno["extra"], "")
                self.assertIn("sys_platform", entorno)


class PruebasDeLeerLaCasa(EnCarpeta):

    def test_T03_una_casa_completa_se_lee_entera(self):
        """Normas: N03, N10. Datos: casa fabricada en la prueba."""
        casa, _, _ = _casas.fabricar_casa(os.path.join(self.base, "c"), paquetes=[("numpy", "1.26.4", ["torch>=2"]), ("Pillow", "10.2.0")],
                                          nodos=[("nodo-a", "1.2.0", "numpy<2\n# nota\n\npillow\n"), ("nodo-b.disabled", None, "requests\n"), ("nodo-c", None, None)])
        leida = disco.leer_casa(casa)
        self.assertEqual((leida.version_del_nucleo, leida.version_de_la_interfaz, leida.version_de_python), ("0.3.50", "1.20.5", "3.12.4"))
        self.assertFalse(leida.es_parcial)
        self.assertEqual(leida.requisitos_del_nucleo, ["torch>=2.1", "numpy"])
        self.assertEqual(sorted((p.nombre, p.version) for p in leida.paquetes), [("comfyui-frontend-package", "1.20.5"), ("numpy", "1.26.4"), ("pillow", "10.2.0")])
        self.assertEqual(next(p for p in leida.paquetes if p.nombre == "numpy").requiere, ["torch>=2"])
        self.assertEqual([(n.carpeta, n.version, n.dependencias, n.desactivado) for n in sorted(leida.nodos, key=lambda n: n.carpeta)],
                         [("nodo-a", "1.2.0", ["numpy<2", "pillow"], False), ("nodo-b.disabled", None, ["requests"], True), ("nodo-c", None, [], False)])
        self.assertEqual(leida.entorno["python_version"], "3.12")
        self.assertEqual(leida.no_leido, [])

    def test_T03_una_casa_parcial_usa_solo_el_nucleo_y_el_entorno_que_se_dan(self):
        """Normas: N03. Datos: casa parcial fabricada en la prueba."""
        casa, nucleo, entorno = _casas.fabricar_casa(os.path.join(self.base, "p"), parcial=True, nodos=[("nodo-a", "1.0", "numpy\n")])
        leida = disco.leer_casa(casa, nucleo, entorno)
        self.assertTrue(leida.es_parcial)
        self.assertEqual((leida.version_del_nucleo, leida.version_de_python), ("0.3.50", "3.12.4"))
        self.assertEqual([n.carpeta for n in leida.nodos], ["nodo-a"])
        self.assertEqual(leida.no_leido, [])

    def test_T03_sin_nucleo_ni_entorno_lo_dice_en_no_leido_y_no_lanza(self):
        """Normas: N03, N06. Datos: casa parcial fabricada en la prueba."""
        casa, _, _ = _casas.fabricar_casa(os.path.join(self.base, "p"), parcial=True)
        leida = disco.leer_casa(casa)
        self.assertIsNone(leida.version_del_nucleo)
        self.assertIsNone(leida.version_de_python)
        self.assertEqual(sorted(q for q, _ in leida.no_leido), ["entorno de Python", "núcleo de ComfyUI"])
        self.assertEqual(leida.paquetes, [])

    def test_T03_lo_que_no_se_puede_leer_va_a_no_leido(self):
        """Normas: N06. Datos: casa fabricada en la prueba."""
        casa, nucleo, _ = _casas.fabricar_casa(os.path.join(self.base, "c"), nodos=[("nodo-a", "1.0", "numpy\n")])
        os.remove(os.path.join(nucleo, "comfyui_version.py"))
        os.remove(os.path.join(nucleo, "requirements.txt"))
        with open(os.path.join(casa, "custom_nodes", "nodo-a", "pyproject.toml"), "w") as f:
            f.write("esto = no es toml [")
        leida = disco.leer_casa(casa)
        quienes = [q for q, _ in leida.no_leido]
        self.assertIn("la versión del núcleo", quienes)
        self.assertIn("los requisitos del núcleo", quienes)
        self.assertIn("la versión de nodo-a", quienes)
        self.assertIsNone(leida.version_del_nucleo)

    def test_T03_no_lee_de_ninguna_otra_ruta(self):
        """Normas: N03, N10. Datos: casa parcial fabricada en la prueba; se apuntan las lecturas."""
        casa, nucleo, entorno = _casas.fabricar_casa(os.path.join(self.base, "p"), parcial=True, nodos=[("nodo-a", "1.0", "numpy\n")])
        otra = os.path.join(self.base, "ajena")  # al lado, parecida a lo que se busca, y sin que nadie la nombre
        _casas.fabricar_casa(otra)
        vistas = []
        abrir, listar, entrar = open, os.listdir, os.scandir

        def con_registro(original):
            def registrada(ruta, *a, **k):
                vistas.append(os.fspath(ruta))
                return original(ruta, *a, **k)
            return registrada

        with mock.patch("builtins.open", con_registro(abrir)), mock.patch("os.listdir", con_registro(listar)), mock.patch("os.scandir", con_registro(entrar)):
            disco.leer_casa(casa, nucleo, entorno)
        permitidas = tuple(os.path.realpath(r) for r in (casa, nucleo, entorno))
        fuera = [v for v in vistas if not os.path.realpath(v).startswith(permitidas)]
        self.assertTrue(vistas)
        self.assertEqual(fuera, [])

    def test_T03_en_una_casa_completa_el_entorno_se_busca_solo_dentro_de_ella(self):
        """Normas: N03. Datos: casa fabricada en la prueba."""
        casa, _, _ = _casas.fabricar_casa(os.path.join(self.base, "c"))
        self.assertEqual(disco.leer_casa(casa).version_de_python, "3.12.4")  # `venv/` dentro de la casa
        sin_entorno = os.path.join(self.base, "s")
        _casas.fabricar_nucleo(sin_entorno)
        os.makedirs(os.path.join(sin_entorno, "custom_nodes"))
        leida = disco.leer_casa(sin_entorno)
        self.assertIsNone(leida.version_de_python)
        self.assertIn("entorno de Python", [q for q, _ in leida.no_leido])


if __name__ == "__main__":
    unittest.main()


# --- T01 a T04: lo que se pregunta y lo que no vale, con la terminal falsa --------------------------------------------------

import os as _os

from _falsos import Escenario, lanzar
from confielato.registros import Peticion

X01 = "Carpeta de ComfyUI: "
X02 = "Dónde está el núcleo de ComfyUI (la carpeta con main.py): "
X03 = "Dónde está el entorno de Python de ComfyUI (la carpeta con pyvenv.cfg): "
X04 = "Zip del nodo: "


class PruebasDeLasPreguntas(unittest.TestCase):
    def test_T01_pregunta_primero_la_casa_y_despues_el_zip_una_cosa_cada_vez(self):
        """Normas: N01. Datos: terminal falsa."""
        e = Escenario(self)
        f = e.fronteras(terminal=__import__("_falsos").TerminalFalsa([e.casa, e.zip]))
        self.assertEqual(lanzar(Peticion(sin_red=True), f), 0)
        self.assertEqual(f.terminal.preguntas, [X01, X04])

    def test_T01_no_pregunta_lo_que_ya_tiene(self):
        """Normas: N01. Datos: terminal falsa."""
        e = Escenario(self)
        f = e.fronteras(terminal=__import__("_falsos").TerminalFalsa([e.zip]))
        self.assertEqual(lanzar(Peticion(casa=e.casa, sin_red=True), f), 0)
        self.assertEqual(f.terminal.preguntas, [X04])
        g = e.fronteras()
        self.assertEqual(lanzar(e.peticion(sin_red=True), g), 0)
        self.assertEqual(g.terminal.preguntas, [])

    def test_T02_una_respuesta_que_no_vale_repite_la_pregunta_y_a_la_tercera_sale_con_dos(self):
        """Normas: N02, N60. Datos: carpeta temporal."""
        e = Escenario(self)
        f = e.fronteras(terminal=__import__("_falsos").TerminalFalsa(["no-existe", e.zip, _os.path.join(e.base, "tampoco")]))
        self.assertEqual(lanzar(Peticion(sin_red=True), f), 2)
        self.assertEqual(f.terminal.preguntas, [X01, X01, X01])
        pantalla = f.terminal.todo()
        self.assertIn("No vale: ", pantalla)
        self.assertIn("Intento 1 de 3.", pantalla)
        self.assertIn("Intento 2 de 3.", pantalla)
        self.assertIn("No se puede empezar: ", pantalla)
        self.assertNotIn("Intento 3 de 3.", pantalla)

    def test_T02_sin_nadie_que_conteste_no_hay_traza_y_sale_con_dos(self):
        """Normas: N02, N60. Datos: terminal falsa."""
        e = Escenario(self)
        f = e.fronteras(terminal=__import__("_falsos").TerminalFalsa([EOFError]))
        self.assertEqual(lanzar(Peticion(sin_red=True), f), 2)
        self.assertIn("No se puede empezar: ", f.terminal.todo())

    def test_T03_una_casa_parcial_pide_el_nucleo_y_el_entorno_en_preguntas_aparte(self):
        """Normas: N03. Datos: CASA-PARCIAL."""
        e = Escenario(self, casa_parcial=True)
        f = e.fronteras(terminal=__import__("_falsos").TerminalFalsa([e.nucleo, e.entorno]))
        self.assertEqual(lanzar(Peticion(casa=e.casa, zip=e.zip, sin_red=True, con_preguntas=True), f), 0)
        self.assertEqual(f.terminal.preguntas, [X02, X03])

    def test_T03_sin_preguntas_una_casa_parcial_sin_nucleo_ni_entorno_no_se_adivina(self):
        """Normas: N03. Datos: CASA-PARCIAL."""
        e = Escenario(self, casa_parcial=True)
        f = e.fronteras()
        self.assertEqual(lanzar(Peticion(casa=e.casa, zip=e.zip, sin_red=True, con_preguntas=False), f), 2)
        self.assertEqual(f.terminal.preguntas, [])
        self.assertIn("No se puede empezar: ", f.terminal.todo())

    def test_T03_con_el_nucleo_y_el_entorno_dados_no_pregunta(self):
        """Normas: N03. Datos: CASA-PARCIAL."""
        e = Escenario(self, casa_parcial=True)
        f = e.fronteras()
        peticion = Peticion(casa=e.casa, ruta_del_nucleo=e.nucleo, ruta_del_entorno=e.entorno, zip=e.zip, sin_red=True, con_preguntas=False)
        self.assertEqual(lanzar(peticion, f), 0)
        self.assertEqual(f.terminal.preguntas, [])

    def test_T04_solo_acepta_zip(self):
        """Normas: N04. Datos: MZ05."""
        e = Escenario(self)
        for nombre in ("nodo.tar.gz", "nodo.rar"):
            falso = _os.path.join(e.base, nombre)
            with open(falso, "wb") as fichero:
                fichero.write(b"no es un zip")
            f = e.fronteras()
            self.assertEqual(lanzar(e.peticion(zip=falso, sin_red=True), f), 2, nombre)
            self.assertIn("solo lee zip", f.terminal.todo())
        f = e.fronteras()
        self.assertEqual(lanzar(e.peticion(zip=e.base, sin_red=True), f), 2)

    def test_T04_un_zip_sin_forma_de_nodo_se_revisa_igual(self):
        """Normas: N04. Datos: MZ05."""
        e = Escenario(self, ficheros={"suelto.txt": "hola"})
        f = e.fronteras()
        self.assertEqual(lanzar(e.peticion(sin_red=True), f), 0)
        self.assertIn("Informe: ", f.terminal.todo())
