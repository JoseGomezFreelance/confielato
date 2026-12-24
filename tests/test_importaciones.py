# SPDX-License-Identifier: GPL-3.0-or-later
"""T28 a T31 · `importaciones.py` (normas N63 y N27). Sin datos de muestra: los casos de MZ50, escritos aquí.

Se corre desde la raíz del repositorio:
    python3 -m unittest discover -s tests -v
"""
import ast
import unittest

import _ruta
from confielato.ajustes import CARGAS_DE_PICKLE, MAXIMO_DE_PASOS_DE_RESOLUCION_POR_FICHERO, PROFUNDIDAD_MAXIMA_DE_RESOLUCION
from confielato.importaciones import (
    Tabla,
    _alias_de,
    armar_tabla,
    cargas_de_pickle,
    contexto_del_zip,
    hallazgo_de_tabla_incompleta,
    no_mirado_de_la_tabla,
    traducir_llamada,
)
from confielato.registros import ILEGIBLE, FicheroDelZip

PROF = PROFUNDIDAD_MAXIMA_DE_RESOLUCION
A = "nodo/a.py"


def zip_de(codigos):
    """{ruta: código} -> lista de FicheroDelZip con el contenido en bytes (o ninguno, o bytes tal cual)."""
    ficheros = []
    for ruta, codigo in codigos.items():
        contenido = codigo.encode("utf-8") if isinstance(codigo, str) else codigo
        ficheros.append(FicheroDelZip(ruta=ruta, contenido=contenido))
    return ficheros


def analizar(codigo, otros=None, ruta=A):
    """Código de un fichero (y los demás del zip) -> (tabla, cargas, dudosas)."""
    arbol = ast.parse(codigo)
    tabla = armar_tabla(arbol, ruta, zip_de({ruta: codigo, **(otros or {})}))
    cargas, dudosas = cargas_de_pickle(arbol, tabla)
    return tabla, cargas, dudosas


def tabla_de(codigo, otros=None, ruta=A):
    return analizar(codigo, otros, ruta)[0]


def nombres_de_las_cargas(cargas):
    return [c.nombre_completo for c in cargas]


class PruebasDeLaTabla(unittest.TestCase):

    def test_T28_import_con_puntos_y_con_as(self):
        """Normas: N63. Datos: casos de MZ50 escritos en la prueba."""
        tabla = tabla_de("import a.b.c\nimport d.e as f\nimport g\n")
        self.assertEqual(tabla.nombres["a"], ("a",))  # así `a.b.c.x` es `a.b.c.x`
        self.assertEqual(tabla.nombres["f"], ("d.e",))
        self.assertEqual(tabla.nombres["g"], ("g",))
        self.assertNotIn("d", tabla.nombres)
        self.assertNotIn("b", tabla.nombres)
        self.assertEqual(traducir_llamada("a.b.c.x", tabla).nombres, ("a.b.c.x",))
        self.assertEqual(traducir_llamada("f.x", tabla).nombres, ("d.e.x",))

    def test_T28_from_con_y_sin_as(self):
        """Normas: N63. Datos: casos de MZ50 escritos en la prueba."""
        tabla = tabla_de("from a import b\nfrom a.m import c as d\nfrom numpy import load as cargar\n")
        self.assertEqual(tabla.nombres["b"], ("a.b",))
        self.assertEqual(tabla.nombres["d"], ("a.m.c",))
        self.assertEqual(tabla.nombres["cargar"], ("numpy.load",))
        self.assertNotIn("c", tabla.nombres)
        self.assertNotIn("load", tabla.nombres)

    def test_T28_las_relativas_se_buscan_en_el_zip_y_lo_demas_es_externo(self):
        """Normas: N63. Datos: casos de MZ50 escritos en la prueba."""
        otros = {"nodo/m.py": "def f():\n    pass\n", "nodo/sub/__init__.py": "", "nodo/util.py": "x = 1\n",
                 "nodo/sub/b.py": "def g():\n    pass\n"}
        tabla = tabla_de("from .m import f\nfrom . import m\nimport util\nfrom .sub import b\n", otros)
        self.assertEqual(tabla.nombres["f"], ("nodo/m.py.f",))  # <ruta del fichero m dentro del zip>.f
        self.assertEqual(tabla.nombres["m"], ("nodo/m.py",))
        self.assertEqual(tabla.nombres["util"], ("util",))  # `import util` es el módulo externo `util`
        self.assertEqual(tabla.nombres["b"], ("nodo/sub/b.py",))  # un submódulo del paquete
        # Con dos puntos se sube una carpeta.
        tabla = tabla_de("from ..m import f\nfrom .. import m\n", otros, ruta="nodo/sub/b.py")
        self.assertEqual(tabla.nombres["f"], ("nodo/m.py.f",))
        self.assertEqual(tabla.nombres["m"], ("nodo/m.py",))
        # Lo que no está en el zip, o sale de su raíz, queda fuera de la tabla.
        tabla = tabla_de("from .falta import f\nfrom ...fuera import g\nfrom .. import h\n", otros)
        self.assertEqual(tabla.nombres, {})
        self.assertEqual(tabla.sin_resolver, {})

    def test_T28_asignacion_simple_y_su_limite(self):
        """Normas: N63. Datos: casos de MZ50 escritos en la prueba."""
        lineas = ["import numpy as np", "a0 = np.load"] + [f"a{k} = a{k - 1}" for k in range(1, PROF + 1)]
        tabla = tabla_de("\n".join(lineas) + "\nb = np\nc = b.load\nd = algo_que_no_es_un_import\ne = 3\n")
        for k in range(PROF):  # una asignación por salto: hasta PROF seguidas
            with self.subTest(k=k):
                self.assertEqual(tabla.nombres[f"a{k}"], ("numpy.load",))
        self.assertNotIn(f"a{PROF}", tabla.nombres)  # una más y ya no se sigue
        self.assertIn(f"a{PROF}", tabla.sin_resolver)
        self.assertEqual(tabla.nombres["c"], ("numpy.load",))
        self.assertNotIn("d", tabla.nombres)  # lo asignado no viene de ningún import: ni traducible ni dudoso
        self.assertNotIn("d", tabla.sin_resolver)
        self.assertNotIn("e", tabla.nombres)
        # Una cadena larga que no nace de ningún import tampoco es dudosa: no hay nada que seguir.
        sin_import = ["x0 = algo"] + [f"x{k} = x{k - 1}" for k in range(1, PROF + 2)]
        tabla = tabla_de("\n".join(sin_import) + "\n")
        self.assertEqual((tabla.nombres, tabla.sin_resolver), ({}, {}))

    def test_T28_import_module_y_dunder_import_con_literal_cuentan_como_import(self):
        """Normas: N63. Datos: casos de MZ50 escritos en la prueba."""
        codigo = ("import importlib\nfrom importlib import import_module as im\n"
                  "m = importlib.import_module('numpy')\nj = __import__('joblib.externals')\n"
                  "t = im('torch')\nraro = importlib.import_module(nombre)\n")
        tabla = tabla_de(codigo)
        self.assertEqual(tabla.nombres["numpy"], ("numpy",))
        self.assertEqual(tabla.nombres["m"], ("numpy",))
        self.assertEqual(tabla.nombres["joblib"], ("joblib",))
        self.assertEqual(tabla.nombres["j"], ("joblib.externals",))
        self.assertEqual(tabla.nombres["t"], ("torch",))
        self.assertNotIn("raro", tabla.nombres)  # nombre calculado: no se puede traducir
        # Sin `import importlib`, `importlib.import_module` no se supone.
        self.assertNotIn("numpy", tabla_de("m = importlib.import_module('numpy')\n").nombres)

    def test_T28_try_except_y_un_alias_en_dos_sitios_guardan_las_dos_traducciones(self):
        """Normas: N63. Datos: casos de MZ50 escritos en la prueba."""
        tabla = tabla_de("try:\n    import ujson as json\nexcept ImportError:\n    import json\n")
        self.assertEqual(tabla.nombres["json"], ("ujson", "json"))
        tabla = tabla_de("import a as x\n\ndef f():\n    import b as x\n    return x\n")
        self.assertEqual(tabla.nombres["x"], ("a", "b"))  # la tabla es de fichero, no de ámbito
        self.assertEqual(traducir_llamada("x.y", tabla).nombres, ("a.y", "b.y"))

    def test_T28_import_asterisco(self):
        """Normas: N63. Datos: casos de MZ50 escritos en la prueba."""
        otros = {"nodo/util.py": "import pickle\ncargar = pickle.load\n_privado = pickle.loads\n"}
        tabla = tabla_de("from .util import *\nfrom modelo import *\nfrom .falta import *\n", otros)
        self.assertEqual(tabla.nombres["cargar"], ("pickle.load",))  # lo público de un módulo del zip entra
        self.assertEqual(tabla.nombres["pickle"], ("pickle",))
        self.assertNotIn("_privado", tabla.nombres)
        self.assertEqual(tabla.estrellas, ("modelo", ".falta"))  # lo que no está en el zip queda anotado

    def test_T28_la_tabla_no_falla_con_datos_raros(self):
        """Normas: N63. Datos: casos escritos en la prueba."""
        self.assertEqual(armar_tabla(None, A, []).nombres, {})
        self.assertEqual(armar_tabla(ast.parse(""), A, None).nombres, {})
        self.assertEqual(armar_tabla(ast.parse("import os"), A, [FicheroDelZip(ruta=A)]).nombres, {"os": ("os",)})
        miles = "\n".join(f"import m{i}" for i in range(20000))
        self.assertEqual(len(tabla_de(miles).nombres), 20000)
        profundo = "a" + ".b" * 500 + "(x)\n"
        self.assertEqual(cargas_de_pickle(ast.parse(profundo), tabla_de(profundo))[0], [])


class PruebasDeLaTraduccion(unittest.TestCase):

    def test_T29_se_traduce_el_primer_segmento_y_se_compara_por_igualdad_exacta(self):
        """Normas: N63, N27. Datos: casos de MZ50 escritos en la prueba."""
        codigo = ("import numpy as np\nimport joblib as jl\nimport pickle\nfrom torch import load\n"
                  "from numpy import load as cargar\n\n"
                  "np.load(f, allow_pickle=True)\ncargar(f, allow_pickle=True)\njl.load(f)\nload(f)\n"
                  "np.loadtxt(f)\njl.loader(f)\npickle.loads(b)\nnp.lib.format.read_array(f, allow_pickle=True)\n")
        tabla, cargas, dudosas = analizar(codigo)
        self.assertEqual(traducir_llamada("np.load", tabla).nombres, ("numpy.load",))
        self.assertEqual(traducir_llamada("np", tabla).nombres, ("numpy",))
        self.assertEqual(traducir_llamada("load", tabla).nombres, ("torch.load",))
        self.assertEqual(nombres_de_las_cargas(cargas),
                         ["numpy.load", "numpy.load", "joblib.load", "torch.load",
                          "pickle.loads", "numpy.lib.format.read_array"])
        self.assertEqual([c.linea for c in cargas], [7, 8, 9, 10, 13, 14])  # `loadtxt` y `loader` no son cargas
        self.assertEqual(dudosas, [])
        for c in cargas:
            self.assertIn(c.nombre_completo, CARGAS_DE_PICKLE)
            self.assertEqual(c.fichero, A)
            self.assertIsNone(c.protegida)  # lo rellena `descargas`

    def test_T29_nunca_se_supone_que_np_es_numpy(self):
        """Normas: N63, N27. Datos: casos de MZ50 escritos en la prueba."""
        tabla = tabla_de("import numpy\n")
        traduccion = traducir_llamada("np.load", tabla)
        self.assertEqual(traduccion.nombres, ())
        self.assertIn("np", traduccion.motivo)
        self.assertEqual(traducir_llamada("numpy.load", tabla).nombres, ("numpy.load",))

    def test_T29_numpy_load_solo_cuenta_con_allow_pickle_verdadero_o_ilegible(self):
        """Normas: N27. Datos: casos de MZ50 escritos en la prueba."""
        casos = [
            ("np.load(f)", False), ("np.load(f, allow_pickle=False)", False), ("np.load(f, allow_pickle=0)", False),
            ("np.load(f, mmap_mode='r')", False),
            ("np.load(f, allow_pickle=True)", True), ("np.load(f, allow_pickle=1)", True),
            ("np.load(f, allow_pickle=permitir)", True),  # un valor que no se puede leer
            ("np.load(f, None, True)", True),  # el tercer argumento sin nombre: no se puede saber
            ("np.load(*argumentos)", True), ("np.load(f, **opciones)", True),
            ("np.lib.format.read_array(f)", False), ("np.lib.format.read_array(f, allow_pickle=True)", True),
            ("pickle.load(f)", True), ("pickle.load(f, allow_pickle=False)", True),  # las demás no se condicionan
        ]
        for llamada, es_carga in casos:
            with self.subTest(llamada=llamada):
                _, cargas, _ = analizar("import numpy as np\nimport pickle\n" + llamada + "\n")
                self.assertEqual(len(cargas), 1 if es_carga else 0)

    def test_T29_allow_pickle_se_lee_en_el_lugar_que_le_toca_a_cada_funcion(self):
        """Normas: N27. Datos: casos de MZ50 escritos en la prueba."""
        casos = [
            # numpy.load(file, mmap_mode, allow_pickle): el tercer argumento
            ('np.load(f, "r")', False), ('np.load(f, "r", False)', False), ('np.load(f, "r", True)', True),
            ('np.load(f, "r", permitir)', True),  # no se puede leer: se da por carga
            ('np.load(f, None, None)', False), ('np.load(f, "r", allow_pickle=False)', False),
            ('np.load(f, "r", False, allow_pickle=True)', True),  # con nombre manda el nombre
            ('np.load(f, *resto)', True),  # lo desempaquetado puede traer el tercero
            ('np.load(f, "r", **opciones)', True),
            ('np.load(*argumentos, True)', True),  # detrás de un desempaquetado no se sabe el lugar
            ('np.load(*argumentos, g, "r", False)', True),  # ni el lugar en que cae el tercero
            # numpy.lib.format.read_array(fp, allow_pickle): el segundo
            ('np.lib.format.read_array(f, True)', True), ('np.lib.format.read_array(f, False)', False),
            ('np.lib.format.read_array(f, permitir)', True),
            ('np.lib.format.read_array(f, allow_pickle=False)', False),
            ('np.lib.format.read_array(f, *resto)', True),
        ]
        for llamada, es_carga in casos:
            with self.subTest(llamada=llamada):
                _, cargas, _ = analizar("import numpy as np\n" + llamada + "\n")
                self.assertEqual(len(cargas), 1 if es_carga else 0)

    def test_T29_la_carga_guarda_los_argumentos_de_la_llamada(self):
        """Normas: N27. Datos: casos escritos en la prueba (los lee `descargas`, N28)."""
        codigo = ("import torch\ntorch.load(f, weights_only=True)\ntorch.load(f, 'cpu', pm)\n"
                  "torch.load(f, weights_only=False, pickle_module=pm, mmap=None)\ntorch.load(f)\n")
        _, cargas, _ = analizar(codigo)
        self.assertEqual([c.posicionales for c in cargas], [1, 3, 1, 1])
        self.assertEqual(cargas[0].argumentos, {"weights_only": True})
        self.assertEqual(cargas[1].argumentos, {})
        self.assertEqual(cargas[2].argumentos, {"weights_only": False, "pickle_module": ILEGIBLE, "mmap": None})
        self.assertEqual(cargas[3].argumentos, {})

    def test_T29_getattr_con_un_literal_se_lee_como_el_nombre_escrito(self):
        """Normas: N63. Datos: casos escritos en la prueba."""
        _, cargas, dudosas = analizar("import pickle\ngetattr(pickle, 'load')(f)\ngetattr(pickle, nombre)(f)\n")
        self.assertEqual(nombres_de_las_cargas(cargas), ["pickle.load"])
        self.assertEqual(dudosas, [])  # sin literal no hay nombre escrito: no se puede mirar

    def test_T29_traducir_no_falla_con_datos_raros(self):
        """Normas: N63. Datos: casos escritos en la prueba."""
        tabla = tabla_de("import numpy as np\n")
        for escrito in [None, "", 3, ".", "..", "np.", ".load", "np..load"]:
            with self.subTest(escrito=escrito):
                traduccion = traducir_llamada(escrito, tabla)
                self.assertIsInstance(traduccion.nombres, tuple)


class PruebasDeLaCadenaEntreFicheros(unittest.TestCase):

    @staticmethod
    def cadena(saltos, ultimo="import pickle\ncargar = pickle.load\n"):
        """a.py -> m1.py -> ... -> m<saltos>.py; el último fichero trae `ultimo`."""
        otros = {f"nodo/m{i}.py": f"from .m{i + 1} import cargar\n" for i in range(1, saltos)}
        otros[f"nodo/m{saltos}.py"] = ultimo
        return "from .m1 import cargar\n\ncargar(f)\n", otros

    def test_T30_un_salto(self):
        """Normas: N63. Datos: casos de MZ50 escritos en la prueba."""
        codigo, otros = self.cadena(1)
        tabla, cargas, dudosas = analizar(codigo, otros)
        self.assertEqual(tabla.nombres["cargar"], ("pickle.load",))
        self.assertEqual(nombres_de_las_cargas(cargas), ["pickle.load"])
        self.assertEqual(cargas[0].linea, 3)
        self.assertEqual(cargas[0].fichero, A)
        self.assertEqual(dudosas, [])

    def test_T30_se_sigue_hasta_la_profundidad_maxima_y_un_salto_mas_queda_sin_resolver(self):
        """Normas: N63. Datos: casos de MZ50 escritos en la prueba."""
        for saltos in range(1, PROF + 1):
            with self.subTest(saltos=saltos):
                codigo, otros = self.cadena(saltos)
                _, cargas, dudosas = analizar(codigo, otros)
                self.assertEqual(nombres_de_las_cargas(cargas), ["pickle.load"])
                self.assertEqual(dudosas, [])
        codigo, otros = self.cadena(PROF + 1)
        tabla, cargas, dudosas = analizar(codigo, otros)
        self.assertNotIn("cargar", tabla.nombres)
        self.assertIn(str(PROF), tabla.sin_resolver["cargar"])
        self.assertEqual(cargas, [])
        # Aunque `cargar` no acabe en un nombre de alerta, es un alias de una cadena que no se pudo
        # seguir: un reparo, no una carga dada por segura (MZ50, «el mismo a cuatro saltos»).
        self.assertEqual(len(dudosas), 1)
        self.assertEqual((dudosas[0].fichero, dudosas[0].lineas), (A, [3]))

    def test_T30_un_fichero_que_no_se_pudo_leer_no_se_resuelve(self):
        """Normas: N63. Datos: casos escritos en la prueba."""
        for contenido in [None, b"def (:\n", b"x = 1\x00\n"]:
            with self.subTest(contenido=contenido):
                codigo, otros = self.cadena(1)
                otros["nodo/m1.py"] = contenido
                tabla, cargas, dudosas = analizar(codigo, otros)
                self.assertIn("nodo/m1.py", tabla.sin_resolver["cargar"])
                self.assertEqual(cargas, [])
                self.assertEqual(len(dudosas), 1)

    def test_T30_un_ciclo_entre_ficheros_acaba(self):
        """Normas: N63. Datos: casos escritos en la prueba."""
        otros = {"nodo/b.py": "from .a import cargar\n"}
        tabla, cargas, dudosas = analizar("from .b import cargar\ncargar(f)\n", otros)
        self.assertIn("cargar", tabla.sin_resolver)
        self.assertEqual((cargas, len(dudosas)), ([], 1))

    def test_T30_un_modulo_del_zip_se_sigue_por_su_atributo(self):
        """Normas: N63. Datos: casos escritos en la prueba."""
        otros = {"nodo/util.py": "import pickle\ncargar = pickle.load\n\ndef propia(f):\n    return 1\n"}
        _, cargas, dudosas = analizar("from . import util\nutil.cargar(f)\nutil.propia(f)\n", otros)
        self.assertEqual(nombres_de_las_cargas(cargas), ["pickle.load"])
        self.assertEqual(dudosas, [])

    def test_T30_lo_definido_en_otro_fichero_es_un_nombre_opaco_y_no_una_carga(self):
        """Normas: N63. Datos: casos escritos en la prueba."""
        otros = {"nodo/util.py": "def cargar(f):\n    return 1\n"}
        tabla, cargas, dudosas = analizar("from .util import cargar\ncargar(f)\n", otros)
        self.assertEqual(tabla.nombres["cargar"], ("nodo/util.py.cargar",))
        self.assertEqual((cargas, dudosas), ([], []))


TOPE = MAXIMO_DE_PASOS_DE_RESOLUCION_POR_FICHERO
ALIAS_POR_FICHERO = 20


def zip_con_asteriscos(n, vecinos):
    """n ficheros `m<i>.py`, cada uno con `import numpy as np`, veinte alias y un `from .m<j> import *`
    por cada j que `vecinos(i, n)` devuelva. Se genera al correr."""
    codigos = {}
    for i in range(n):
        lineas = ["import os", "import numpy as np"]
        lineas += [f"from .m{j} import *" for j in vecinos(i, n)]
        lineas += [f"a{i}_{q} = os.path" for q in range(ALIAS_POR_FICHERO)]
        codigos[f"m{i}.py"] = "\n".join(lineas) + "\n"
    return zip_de(codigos), codigos


def todos_los_demas(i, n):
    return [j for j in range(n) if j != i]


def el_siguiente(i, n):
    return [(i + 1) % n]


def tablas_del_zip(ficheros, codigos, compartir=True):
    """Una tabla por fichero, en el orden del zip; con un contexto único del zip, o con uno por tabla."""
    contexto = contexto_del_zip(ficheros) if compartir else None
    return [armar_tabla(ast.parse(codigos[f.ruta]), f.ruta, ficheros, contexto) for f in ficheros]


class PruebasDelTopeDePasos(unittest.TestCase):
    """N68: lo que cuesta resolver los nombres de un fichero se cuenta en pasos, nunca en segundos."""

    def test_T30_un_zip_hostil_se_corta_en_el_tope_en_cada_fichero_y_los_pasos_crecen_en_linea(self):
        """Normas: N68. Datos: zip hostil generado al correr (cada fichero importa con `*` a todos los demás)."""
        totales = {}
        for n in (16, 32):
            ficheros, codigos = zip_con_asteriscos(n, todos_los_demas)
            tablas = tablas_del_zip(ficheros, codigos)
            with self.subTest(ficheros=n):
                self.assertTrue(all(t.incompleta for t in tablas))
                self.assertLessEqual(max(t.pasos for t in tablas), TOPE + 1)
                totales[n] = sum(t.pasos for t in tablas)
        # Doblar los ficheros no pasa de doblar los pasos: cada fichero paga como mucho el tope.
        self.assertLessEqual(totales[32], 2 * totales[16])

    def test_T30_sin_llegar_al_tope_los_pasos_de_un_fichero_no_dependen_del_tamano_del_zip(self):
        """Normas: N68. Datos: zip generado al correr (cada fichero importa con `*` solo al siguiente)."""
        maximos = {}
        for n in (50, 100, 200):
            ficheros, codigos = zip_con_asteriscos(n, el_siguiente)
            tablas = tablas_del_zip(ficheros, codigos)
            self.assertFalse(any(t.incompleta for t in tablas))
            maximos[n] = max(t.pasos for t in tablas)
        self.assertEqual(maximos[50], maximos[100])
        self.assertEqual(maximos[100], maximos[200])
        self.assertLess(maximos[200], TOPE)

    def test_T30_bajo_el_tope_el_resultado_es_el_de_siempre(self):
        """Normas: N68, N63. Datos: zips escritos en la prueba y generados al correr."""
        # Un anillo de tres ficheros que se importan con `*`: lo escrito a mano, salto a salto.
        codigos = {"a.py": "import pickle\nfrom .b import *\nusar = pickle.load\n",
                   "b.py": "from .c import *\nimport os\n_oculto = os\n",
                   "c.py": "from .a import *\n"}
        ficheros = zip_de(codigos)
        a, b, c = tablas_del_zip(ficheros, codigos)
        self.assertEqual(a.nombres, {"pickle": ("pickle",), "usar": ("pickle.load",), "os": ("os",)})
        self.assertEqual(b.nombres, {"os": ("os",), "_oculto": ("os",),  # `_oculto` es suyo y no pasa por un `*`
                                     "pickle": ("pickle",), "usar": ("pickle.load",)})
        self.assertEqual(c.nombres, {"pickle": ("pickle",), "usar": ("pickle.load",), "os": ("os",)})
        self.assertEqual((a.sin_resolver, b.sin_resolver, c.sin_resolver), ({}, {}, {}))
        self.assertFalse(any(t.incompleta for t in (a, b, c)))
        # Y con un contexto por tabla da lo mismo que con uno por zip.
        for compartido, suelta in zip(tablas_del_zip(ficheros, codigos), tablas_del_zip(ficheros, codigos, False)):
            self.assertEqual((compartido.nombres, compartido.sin_resolver, compartido.estrellas),
                             (suelta.nombres, suelta.sin_resolver, suelta.estrellas))
        # Un zip mediano, generado: los dos modos coinciden fila a fila.
        ficheros, codigos = zip_con_asteriscos(6, todos_los_demas)
        juntas = tablas_del_zip(ficheros, codigos)
        sueltas = tablas_del_zip(ficheros, codigos, False)
        self.assertFalse(any(t.incompleta for t in juntas + sueltas))
        for compartido, suelta in zip(juntas, sueltas):
            self.assertEqual((compartido.nombres, compartido.sin_resolver), (suelta.nombres, suelta.sin_resolver))
        self.assertEqual(len(juntas[0].nombres), 2 + 6 * ALIAS_POR_FICHERO)  # os, np y los veinte de cada uno

    def test_T30_en_el_tope_la_tabla_queda_incompleta_con_lo_ya_resuelto_y_lo_dice(self):
        """Normas: N68, N63, N27. Datos: zip hostil generado al correr."""
        ficheros, codigos = zip_con_asteriscos(16, todos_los_demas)
        todos = [f"a{i}_{q}" for i in range(16) for q in range(ALIAS_POR_FICHERO)]
        previa = armar_tabla(ast.parse(codigos["m0.py"]), "m0.py", ficheros)
        ausente = next(a for a in todos if a not in previa.nombres)  # un alias que el corte dejó sin resolver
        presente = "a1_0"  # los de los primeros ficheros importados se resuelven antes
        self.assertIn(presente, previa.nombres)
        codigos["m0.py"] += ("np.load(f, allow_pickle=True)\nos.getcwd()\nload(f)\nleer(f)\n"
                             f"{presente}.load(f)\n{ausente}.load(f)\ndef g():\n    json.load(f)\n")
        ficheros = zip_de(codigos)
        arbol = ast.parse(codigos["m0.py"])
        tabla = armar_tabla(arbol, "m0.py", ficheros)
        self.assertTrue(tabla.incompleta)
        self.assertGreater(tabla.pasos, TOPE)
        self.assertEqual(tabla.nombres["np"], ("numpy",))  # los alias propios van primero
        self.assertEqual(tabla.nombres["os"], ("os",))
        self.assertLess(len(tabla.nombres), 2 + 16 * ALIAS_POR_FICHERO)  # faltan alias
        cargas, dudosas = cargas_de_pickle(arbol, tabla)
        self.assertEqual(nombres_de_las_cargas(cargas), ["numpy.load"])  # lo resuelto sigue valiendo
        # Un primer segmento que no está en la tabla y un nombre de alerta: reparo; un alias que sí se
        # resolvió (`presente`), una llamada sin nombre de alerta (`leer`) y lo resuelto (`np.load`), nada.
        self.assertEqual(sorted(d.evidencias[0] for d in dudosas), sorted(["json.load", "load", f"{ausente}.load"]))
        self.assertIn("incompleta", next(d for d in dudosas if d.evidencias[0] == f"{ausente}.load").que_es)
        for d in dudosas:
            self.assertEqual((d.familia, d.gravedad, d.norma), ("F4", "reparo", "N63"))
            self.assertIn("N68", d.que_es)
        # El reparo de familia Z y la línea de «Lo que no he podido mirar».
        z = hallazgo_de_tabla_incompleta(tabla)
        self.assertEqual((z.familia, z.gravedad, z.norma, z.fichero), ("Z", "reparo", "N68", "m0.py"))
        for explicacion in (z.que_es, z.por_que_importa, z.que_seria_normal, z.que_abrir):
            self.assertTrue(explicacion)
        que, motivo = no_mirado_de_la_tabla(tabla)
        self.assertIn("m0.py", que)
        self.assertIn(str(TOPE), motivo)

    def test_T30_una_tabla_completa_no_da_reparo_z_ni_linea_de_no_mirado(self):
        """Normas: N68. Datos: casos escritos en la prueba."""
        tabla = tabla_de("import numpy as np\n")
        self.assertFalse(tabla.incompleta)
        self.assertGreater(tabla.pasos, 0)
        self.assertIsNone(hallazgo_de_tabla_incompleta(tabla))
        self.assertIsNone(no_mirado_de_la_tabla(tabla))

    def test_T30_los_import_asterisco_se_recorren_con_un_conjunto_de_visitados(self):
        """Normas: N68. Datos: zip hostil generado al correr."""
        for n in (8, 16):
            ficheros, _codigos = zip_con_asteriscos(n, todos_los_demas)
            contexto = contexto_del_zip(ficheros)
            tabla = Tabla(ruta="m0.py")
            contexto.cuenta = tabla
            alias = list(_alias_de(contexto.crudo("m0.py"), contexto))
            self.assertEqual(len(alias), 2 + n * ALIAS_POR_FICHERO)  # os, np y los alias de cada fichero
            # Cada `import *` se mira una vez por fichero que lo escribe y cada fichero se lee una vez:
            # sin visitados serían del orden de n al cubo.
            self.assertLessEqual(tabla.pasos, n * n + n)

    def test_T30_un_fichero_que_se_corta_no_arrastra_a_los_siguientes(self):
        """Normas: N68. Datos: zip hostil generado al correr, más un fichero sencillo."""
        ficheros, codigos = zip_con_asteriscos(16, todos_los_demas)
        codigos["limpio.py"] = "import pickle as p\n"
        ficheros = zip_de(codigos)
        contexto = contexto_del_zip(ficheros)
        hostiles = [armar_tabla(ast.parse(codigos[f"m{i}.py"]), f"m{i}.py", ficheros, contexto) for i in range(16)]
        limpio = armar_tabla(ast.parse(codigos["limpio.py"]), "limpio.py", ficheros, contexto)
        self.assertTrue(all(t.incompleta for t in hostiles))
        self.assertFalse(limpio.incompleta)
        self.assertEqual(limpio.nombres, {"p": ("pickle",)})

    def test_T30_el_tope_se_cuenta_en_pasos_y_el_modulo_no_lee_el_reloj(self):
        """Normas: N68. Datos: el código de importaciones.py."""
        fuente = (_ruta.SRC / "confielato" / "importaciones.py").read_text(encoding="utf-8")
        modulos = set()
        for nodo in ast.walk(ast.parse(fuente)):
            if isinstance(nodo, ast.Import):
                modulos |= {n.name.split(".")[0] for n in nodo.names}
            elif isinstance(nodo, ast.ImportFrom) and nodo.module:
                modulos.add(nodo.module.split(".")[0])
        self.assertEqual(modulos & {"time", "datetime", "sched", "signal", "threading"}, set())


class PruebasDeLoQueNoSePuedeResolver(unittest.TestCase):

    def reparos(self, codigo, otros=None):
        _, cargas, dudosas = analizar(codigo, otros)
        for d in dudosas:  # cada reparo lleva el fichero, la línea y el nombre tal como está escrito
            self.assertEqual((d.familia, d.gravedad, d.norma, d.fichero), ("F4", "reparo", "N63", A))
            self.assertEqual(len(d.lineas), 1)
            self.assertEqual(len(d.evidencias), 1)
            for explicacion in (d.que_es, d.por_que_importa, d.que_seria_normal, d.que_abrir):
                self.assertTrue(explicacion)
        return cargas, [(d.lineas[0], d.evidencias[0]) for d in dudosas]

    def test_T31_a_un_nombre_que_llega_por_un_asterisco_de_un_modulo_fuera_del_zip(self):
        """Normas: N63, N27. Datos: casos de MZ50 escritos en la prueba."""
        cargas, reparos = self.reparos("from modelo import *\n\ndef f(p):\n    load(p)\n    leer(p)\n")
        self.assertEqual((cargas, reparos), ([], [(4, "load")]))  # `leer` no acaba en un nombre de alerta
        _, _, dudosas = analizar("from modelo import *\nload(p)\n")
        self.assertIn("modelo", dudosas[0].que_es)

    def test_T31_b_un_primer_segmento_que_no_esta_en_la_tabla(self):
        """Normas: N63, N27. Datos: casos de MZ50 escritos en la prueba."""
        cargas, reparos = self.reparos("def f(p):\n    np.load(p)\n    np.sum(p)\n    np.loadtxt(p)\n")
        self.assertEqual((cargas, reparos), ([], [(2, "np.load")]))  # `np.load` sin `import numpy as np`

    def test_T31_c_un_atributo_de_un_objeto_que_no_es_un_modulo(self):
        """Normas: N63, N27. Datos: casos de MZ50 escritos en la prueba."""
        codigo = "def f(modelo, p):\n    modelo.load(p)\n    modelo.save(p)\n    obtener().load(p)\n"
        cargas, reparos = self.reparos(codigo)
        self.assertEqual((cargas, reparos), ([], [(2, "modelo.load"), (4, "(expresión).load")]))

    def test_T31_d_un_alias_que_llega_por_parametro_getattr_o_un_contenedor(self):
        """Normas: N63, N27. Datos: casos escritos en la prueba."""
        codigo = ("def f(load, p):\n    load(p)\n\ndef g(o, p):\n    getattr(o, 'load')(p)\n\n"
                  "def h(p):\n    funciones[0](p)\n    funciones['load'](p)\n")
        cargas, reparos = self.reparos(codigo)
        # Una llamada sin nombre escrito (`funciones[0](p)`) no se puede ni traducir ni avisar.
        self.assertEqual((cargas, reparos), ([], [(2, "load"), (5, "o.load")]))

    def test_T31_e_una_cadena_mas_honda_que_la_profundidad_maxima(self):
        """Normas: N63, N27. Datos: casos escritos en la prueba."""
        lineas = ["import pickle", "a0 = pickle.load"] + [f"a{k} = a{k - 1}" for k in range(1, PROF + 1)]
        llamadas = [f"a{k}(f)" for k in range(PROF + 1)]
        cargas, reparos = self.reparos("\n".join(lineas + llamadas) + "\n")
        primera = len(lineas) + 1
        self.assertEqual(nombres_de_las_cargas(cargas), ["pickle.load"] * PROF)
        self.assertEqual(reparos, [(primera + PROF, f"a{PROF}")])  # la que pasa de la profundidad

    def test_T31_lo_resuelto_que_no_es_una_carga_no_dice_nada(self):
        """Normas: N63, N27. Datos: casos escritos en la prueba."""
        cargas, reparos = self.reparos("import json\nimport numpy as np\njson.load(f)\nnp.save(f, x)\nnp.load(f)\n")
        self.assertEqual((cargas, reparos), ([], []))

    def test_T31_lo_resuelto_y_lo_dudoso_de_un_mismo_fichero_salen_juntos(self):
        """Normas: N63, N27. Datos: casos de MZ50 escritos en la prueba."""
        codigo = ("import numpy as np\nfrom torch import load\nfrom modelo import *\n"
                  "np.load(f, allow_pickle=True)\nload(f)\nmodelo.load(f)\nleer(f)\n")
        cargas, reparos = self.reparos(codigo)
        self.assertEqual(nombres_de_las_cargas(cargas), ["numpy.load", "torch.load"])
        self.assertEqual(reparos, [(6, "modelo.load")])

    def test_T31_una_evidencia_no_pasa_de_su_largo_maximo(self):
        """Normas: N19, N63. Datos: casos escritos en la prueba."""
        nombre = ".".join(["x"] * 400) + ".load"
        _, reparos = self.reparos(f"def f(x):\n    {nombre}(p)\n")
        self.assertEqual(len(reparos), 1)
        self.assertLess(len(reparos[0][1]), len(nombre))


if __name__ == "__main__":
    unittest.main()
