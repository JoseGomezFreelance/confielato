# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de `forma.py`: la forma del nodo (T09), el fichero ilegible (T10) y lo que corre solo (0.6)."""
import unittest

import _ruta  # noqa: F401
from confielato.analisis_codigo import analizar_fichero
from confielato.forma import _relativas, decidir_la_forma, decidir_la_raiz, ficheros_que_corren_solos, hallazgos_del_zip
from confielato.registros import FicheroDelZip, ZipLeido

CLASICO = "NODE_CLASS_MAPPINGS = {'A': A}\n"
CLASE_DE_NODO = "class A:\n    INPUT_TYPES = None\n    RETURN_TYPES = ()\n    def FUNCTION(self): pass\n"


def zip_de(archivos):
    """Un `ZipLeido` con estos ficheros `{ruta: texto}` y su raíz decidida."""
    return ZipLeido(raiz=decidir_la_raiz(list(archivos)), ficheros=[FicheroDelZip(ruta=r, contenido=t.encode()) for r, t in archivos.items()])


def forma(archivos):
    return decidir_la_forma(zip_de(archivos))


class PruebasDeT09(unittest.TestCase):

    def test_T09_un_nodo_clasico_registra_con_node_class_mappings_de_cualquier_manera(self):
        """Normas: N08. Datos: ficheros escritos en la prueba (MZ01)."""
        for texto in (CLASICO, "NODE_CLASS_MAPPINGS: dict = {}\n", "NODE_CLASS_MAPPINGS = {}\nNODE_CLASS_MAPPINGS.update({'a': 1})\n",
                      "NODE_CLASS_MAPPINGS = {}\nNODE_CLASS_MAPPINGS['a'] = 1\n", "NODE_CLASS_MAPPINGS = {}\nNODE_CLASS_MAPPINGS |= {}\n",
                      "NODE_CLASS_MAPPINGS = {**a, **b}\n", "try:\n    NODE_CLASS_MAPPINGS = {}\nexcept ImportError:\n    pass\n",
                      "if True:\n    NODE_CLASS_MAPPINGS = {}\n", "a, NODE_CLASS_MAPPINGS = 1, {}\n"):
            with self.subTest(texto=texto):
                f = forma({"nodo-main/__init__.py": texto})
                self.assertEqual((f.resultado, "clásica" in f.motivo), ("nodo", True))

    def test_T09_se_acepta_importarlo_de_otro_fichero_del_propio_zip_y_no_de_fuera(self):
        """Normas: N08. Datos: ficheros escritos en la prueba (MZ01)."""
        for importacion in ("from .nodos import NODE_CLASS_MAPPINGS", "from . import NODE_CLASS_MAPPINGS", "from nodos import NODE_CLASS_MAPPINGS",
                            "from nodos import X as NODE_CLASS_MAPPINGS", "from sub.nodos import NODE_CLASS_MAPPINGS", "from sub import NODE_CLASS_MAPPINGS"):
            with self.subTest(importacion=importacion):
                f = forma({"n/__init__.py": importacion + "\n", "n/nodos.py": "x = 1\n", "n/sub/__init__.py": "", "n/sub/nodos.py": "x = 1\n"})
                self.assertEqual(f.resultado, "nodo")
        self.assertNotEqual(forma({"n/__init__.py": "from otro import NODE_CLASS_MAPPINGS\n", "n/a.py": "x = 1\n"}).resultado, "nodo")

    def test_T09_un_nodo_nuevo_define_comfy_entrypoint(self):
        """Normas: N08. Datos: ficheros escritos en la prueba (MZ02)."""
        for texto in ("async def comfy_entrypoint():\n    pass\n", "def comfy_entrypoint():\n    pass\n", "comfy_entrypoint = f\n"):
            with self.subTest(texto=texto):
                f = forma({"n/__init__.py": texto})
                self.assertEqual((f.resultado, "nueva" in f.motivo, "clásica" in f.motivo), ("nodo", True, False))
        f = forma({"n/__init__.py": CLASICO + "def comfy_entrypoint(): pass\n"})
        self.assertIn("clásica y nueva", f.motivo)

    def test_T09_un_nombre_solo_nombrado_o_dentro_de_una_funcion_no_registra(self):
        """Normas: N08. Datos: ficheros escritos en la prueba."""
        for texto in ("# NODE_CLASS_MAPPINGS = {}\n", "'''NODE_CLASS_MAPPINGS'''\n", "x = NODE_CLASS_MAPPINGS\n", "def f():\n    NODE_CLASS_MAPPINGS = {}\n",
                      "class C:\n    NODE_CLASS_MAPPINGS = {}\n", "print(NODE_CLASS_MAPPINGS)\n", "x.update(1)\n", "import NODE_CLASS_MAPPINGS\n",
                      "NODE_CLASS_MAPPINGS.get('a')\n", "a.NODE_CLASS_MAPPINGS.update({})\n", "pass\n"):
            with self.subTest(texto=texto):
                self.assertNotEqual(forma({"n/__init__.py": texto}).resultado, "nodo")

    def test_T09_un_py_suelto_en_la_raiz_vale_como_nodo_si_no_hay_init(self):
        """Normas: N08. Datos: ficheros escritos en la prueba (borde de 0.3)."""
        self.assertEqual(forma({"mi_nodo.py": CLASICO, "LICENSE": "x"}).resultado, "nodo")
        self.assertNotEqual(forma({"mi_nodo.py": CLASICO, "__init__.py": "x = 1\n"}).resultado, "nodo")
        self.assertNotEqual(forma({"n/sub/mi_nodo.py": CLASICO, "n/a.py": "x = 1\n"}).resultado, "nodo")

    def test_T09_parece_nodo_incompleto_dice_la_subcarpeta_que_si_lo_cargaria(self):
        """Normas: N08. Datos: ficheros escritos en la prueba (MZ04)."""
        f = forma({"repo/__init__.py": "x = 1\n", "repo/nodos/__init__.py": CLASICO, "repo/nodos/a.py": CLASE_DE_NODO})
        self.assertEqual((f.resultado, f.subcarpeta), ("parece_nodo_incompleto", "nodos"))
        self.assertIn("ComfyUI no lo cargaría tal cual", f.motivo)
        self.assertIn("`nodos`", f.motivo)

    def test_T09_la_subcarpeta_mas_cercana_a_la_raiz_gana_y_sin_registro_no_se_nombra(self):
        """Normas: N08. Datos: ficheros escritos en la prueba (MZ04)."""
        f = forma({"r/a/b/__init__.py": CLASICO, "r/a/b/x.py": CLASE_DE_NODO, "r/a/__init__.py": CLASICO, "r/z/__init__.py": CLASICO, "r/z/y.py": CLASE_DE_NODO})
        self.assertEqual(f.subcarpeta, "a")  # «a», «z» y «a/b» registran: la menos honda, y entre iguales la primera por nombre
        f = forma({"r/a/b/__init__.py": CLASICO, "r/a/b/x.py": CLASE_DE_NODO, "r/z/__init__.py": CLASICO, "r/z/y.py": CLASE_DE_NODO})
        self.assertEqual(f.subcarpeta, "z")
        f = forma({"r/a/x.py": CLASE_DE_NODO})
        self.assertEqual((f.resultado, f.subcarpeta), ("parece_nodo_incompleto", None))
        self.assertIn("Ninguna subcarpeta", f.motivo)

    def test_T09_las_clases_que_heredan_de_comfynode_o_un_pyproject_de_comfy_parecen_un_nodo(self):
        """Normas: N08. Datos: ficheros escritos en la prueba (MZ02)."""
        for archivos in ({"n/a.py": "class A(io.ComfyNode):\n    pass\n"}, {"n/a.py": "class A(ComfyExtension):\n    pass\n"},
                         {"n/pyproject.toml": "[tool.comfy]\nPublisherId = 'x'\n"}):
            with self.subTest(archivos=archivos):
                self.assertEqual(forma(archivos).resultado, "parece_nodo_incompleto")
        for archivos in ({"n/a.py": "class A:\n    INPUT_TYPES = 1\n    RETURN_TYPES = ()\n"}, {"n/a.py": "class A(Otra):\n    pass\n"},
                         {"n/pyproject.toml": "[tool.otro]\n"}):
            with self.subTest(archivos=archivos):
                self.assertEqual(forma(archivos).resultado, "sin_forma_de_nodo")

    def test_T09_sin_forma_de_nodo_dice_que_parece(self):
        """Normas: N08. Datos: ficheros escritos en la prueba (MZ05)."""
        casos = ({"n/app.py": "x = 1\n", "n/l.py": "x = 1\n"}, "una aplicación"), ({"n/l.py": "x = 1\n", "n/setup.py": "x = 1\n"}, "una biblioteca"), \
               ({"n/m.safetensors": "x", "n/readme.txt": "x"}, "un modelo"), ({"n/f.json": "{}", "n/g.json": "{}"}, "unos flujos de trabajo"), \
               ({"n/LEEME": "x"}, None), ({"n/m.safetensors": "x", "n/f.json": "{}"}, "un modelo"), ({"n/f.json": "{}", "n/a.py": "x"}, "una biblioteca"), \
               ({"n/f.json": "{}", "n/leeme.txt": "x"}, "unos flujos de trabajo")
        for archivos, parece in casos:
            with self.subTest(archivos=list(archivos)):
                f = forma(archivos)
                self.assertEqual((f.resultado, f.parece_ser), ("sin_forma_de_nodo", parece))

    def test_T09_un_zip_vacio_o_con_ficheros_sin_leer_no_falla(self):
        """Normas: N08. Datos: ninguno."""
        self.assertEqual(decidir_la_forma(ZipLeido()).resultado, "sin_forma_de_nodo")
        sin_leer = ZipLeido(raiz="", ficheros=[FicheroDelZip(ruta="__init__.py", contenido=None, motivo_de_no_leido="cifrado")])
        self.assertEqual(decidir_la_forma(sin_leer).resultado, "sin_forma_de_nodo")

    def test_T08_los_ficheros_sin_leer_dicen_la_causa_de_cada_uno_debajo_y_no_nombran_solo_el_primero(self):
        """Normas: N06. Datos: tres ficheros escritos en la prueba."""
        ficheros = [FicheroDelZip(ruta=f"n/{n}.py", motivo_de_no_leido=m) for n, m in (("a", "CRC mal"), ("b", "no se abre"), ("c", "método raro"))]
        hallazgo = next(h for h in hallazgos_del_zip(ZipLeido(raiz="n/", ficheros=ficheros)) if "no_leido" in h.rasgos)
        self.assertEqual(hallazgo.que_abrir, "La causa de cada uno, debajo.")
        self.assertEqual(hallazgo.evidencias, ["'n/a.py: CRC mal'", "'n/b.py: no se abre'", "'n/c.py: método raro'"])
        self.assertEqual(hallazgo.cuantas_veces, 3)

    def test_T08_un_fichero_cortado_por_el_tope_no_es_uno_que_no_se_pudo_leer(self):
        """Normas: N06, N33. Datos: ficheros escritos en la prueba."""
        cortado = FicheroDelZip(ruta="n/pesos.pt", contenido=b"x", cortado_por_el_tope=True, motivo_de_no_leido="pasa del tope de lectura: se leyó hasta 1 de 9 bytes")
        roto = FicheroDelZip(ruta="n/roto.py", motivo_de_no_leido="CRC mal")
        hallazgos = hallazgos_del_zip(ZipLeido(raiz="n/", ficheros=[cortado, roto]))
        sin_leer = next(h for h in hallazgos if "no_leido" in h.rasgos)
        por_el_tope = next(h for h in hallazgos if "cortado_por_el_tope" in h.rasgos)
        self.assertEqual(sin_leer.evidencias, ["'n/roto.py: CRC mal'"])
        self.assertEqual(por_el_tope.evidencias, ["'n/pesos.pt: pasa del tope de lectura: se leyó hasta 1 de 9 bytes'"])
        self.assertIn("principio", por_el_tope.que_es)

    def test_T09_los_restos_del_finder_y_la_raiz_no_cambian_la_forma(self):
        """Normas: N08. Datos: ficheros escritos en la prueba (MZ03)."""
        f = forma({"n/__init__.py": CLASICO, "__MACOSX/n/__init__.py": "x = 1\n", "n/.DS_Store": ""})
        self.assertEqual(f.resultado, "nodo")
        f = forma({"__init__.py": CLASICO, "__MACOSX/a": "", "otro/a.py": "x = 1\n"})
        self.assertEqual(f.resultado, "nodo")


class PruebasDeT10(unittest.TestCase):

    ILEGIBLE = "NODE_CLASS_MAPPINGS = {}\nmatch x:\n    case 1 +:\n"  # sintaxis rota

    def test_T10_un_init_que_no_se_lee_se_busca_por_texto_y_el_motivo_lo_dice(self):
        """Normas: N09. Datos: un `__init__.py` con sintaxis rota escrito en la prueba (MZ51)."""
        f = forma({"n/__init__.py": self.ILEGIBLE})
        self.assertEqual(f.resultado, "nodo")
        self.assertIn("buscó por texto", f.motivo)
        self.assertIn("la confianza es menor", f.motivo)

    def test_T10_si_ni_por_texto_se_encuentra_se_dice_igual(self):
        """Normas: N09. Datos: un `__init__.py` con sintaxis rota escrito en la prueba."""
        f = forma({"n/__init__.py": "def (:\n"})
        self.assertEqual(f.resultado, "sin_forma_de_nodo")
        self.assertIn("buscó por texto", f.motivo)

    def test_T10_un_init_legible_no_lleva_el_aviso(self):
        """Normas: N09. Datos: ficheros escritos en la prueba."""
        self.assertNotIn("texto", forma({"n/__init__.py": CLASICO}).motivo)
        self.assertNotIn("texto", forma({"n/__init__.py": "x = 1\n"}).motivo)

    def test_T10_un_py_ilegible_se_revisa_por_texto_con_la_confianza_rebajada_y_lo_dice(self):
        """Normas: N09. Datos: un fichero con sintaxis rota y la palabra `subprocess` escrito en la prueba (MZ51)."""
        hallazgos = analizar_fichero("n/util.py", "import subprocess\nsubprocess.run('ls')\ndef (:\n")
        self.assertIn("ilegible", [r for h in hallazgos for r in h.rasgos])
        self.assertTrue(any("no se pudo leer como código" in h.que_es for h in hallazgos))
        self.assertTrue(all(h.rebajado_por for h in hallazgos if "texto" in h.rasgos))


class PruebasDeLosFicherosQueCorrenSolos(unittest.TestCase):

    def test_0_6_los_cuatro_de_la_raiz_corren_solos_y_los_de_dentro_no(self):
        """Normas: N17. Datos: rutas escritas en la prueba (0.6)."""
        z = zip_de({"n/install.py": "", "n/prestartup_script.py": "", "n/__init__.py": "", "n/setup.py": "", "n/a.py": "",
                    "n/sub/install.py": "", "n/sub/__init__.py": "", "n/README.md": ""})
        self.assertEqual(ficheros_que_corren_solos(z), ["n/install.py", "n/prestartup_script.py", "n/__init__.py", "n/setup.py"])

    def test_0_6_sin_carpeta_unica_la_raiz_es_el_zip_y_los_restos_del_finder_no_cuentan(self):
        """Normas: N17. Datos: rutas escritas en la prueba (0.6)."""
        z = zip_de({"install.py": "", "otro/a.py": "", "__MACOSX/install.py": ""})
        self.assertEqual(ficheros_que_corren_solos(z), ["install.py"])
        self.assertEqual(ficheros_que_corren_solos(ZipLeido()), [])


class PruebasDeLaForma(unittest.TestCase):
    """Un zip de nodo completo, pasando por la raíz, la forma, lo que corre solo y lo raro."""

    def test_el_mismo_zip_da_la_misma_forma_con_o_sin_la_carpeta_unica(self):
        """Normas: N07, N08. Datos: ficheros escritos en la prueba (MZ01)."""
        con = forma({"nodo-main/__init__.py": CLASICO, "nodo-main/a.py": CLASE_DE_NODO})
        sin = forma({"__init__.py": CLASICO, "a.py": CLASE_DE_NODO})
        self.assertEqual((con.resultado, sin.resultado), ("nodo", "nodo"))
        self.assertEqual(hallazgos_del_zip(zip_de({"nodo-main/__init__.py": CLASICO})), [])


class PruebasDeLosCasosLimite(unittest.TestCase):
    """Casos límite de `forma.py` que las demás pruebas no vigilaban (T07, T09)."""

    def test_T09_las_rutas_relativas_dejan_fuera_lo_de_otra_raiz_las_carpetas_y_los_restos_del_finder(self):
        """Normas: N07. Datos: un `ZipLeido` escrito a mano, con una raíz y cuatro entradas que no cuentan."""
        entradas = ["nodo/a.py", "otro/b.py", "nodo/carpeta/", "nodo/.DS_Store", "nodo/sub/.DS_Store", "nodo/sub/c.py"]
        z = ZipLeido(raiz="nodo/", ficheros=[FicheroDelZip(ruta=r, contenido=b"") for r in entradas])
        self.assertEqual(sorted(_relativas(z)), ["a.py", "sub/c.py"])


if __name__ == "__main__":
    unittest.main()
