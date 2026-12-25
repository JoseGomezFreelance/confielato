# SPDX-License-Identifier: GPL-3.0-or-later
"""T82 · `ajustes.py` (norma N64).

Se corre desde la raíz del repositorio:
    python3 -m unittest discover -s tests -v
"""
import ast
import io
import tempfile
import tokenize
import unittest
from pathlib import Path

import _ruta
from confielato import ajustes

RAIZ = _ruta.RAIZ
PAQUETE = RAIZ / "src" / "confielato"

# Números que pueden aparecer fuera de ajustes.py: solo el 0 y el 1 (índices, cortes y
# contadores). Cualquier otro número va a ajustes.py. Los valores 0 y 1 que sí decidan algo
# (REINTENTOS, VERSION_DEL_FORMATO_DEL_INFORME, el código de salida 0) no se pueden vigilar
# por su valor: los cubren las pruebas de comportamiento.
NUMEROS_PERMITIDOS_FUERA = {0, 1}

# Textos que pueden aparecer fuera de ajustes.py aunque sean igual a un valor suyo, cada uno
# con su motivo. Hoy ninguno.
TEXTOS_PERMITIDOS_FUERA = {}

def _constantes_de_ajustes():
    return {n for n in dir(ajustes) if n.isupper()}


def _docstrings(arbol):
    """Los nodos que son cadenas de documentación (módulo, clases y funciones)."""
    docs = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            primero = nodo.body[0] if nodo.body else None
            if isinstance(primero, ast.Expr) and isinstance(primero.value, ast.Constant) \
                    and isinstance(primero.value.value, str):
                docs.add(id(primero.value))
    return docs


def numeros_fuera(carpeta):
    """Números sueltos en los .py de la carpeta, salvo ajustes.py y __init__.py."""
    fuera = []
    for ruta in sorted(Path(carpeta).glob("*.py")):
        if ruta.name in ("ajustes.py", "__init__.py"):
            continue
        for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
            if isinstance(nodo, ast.Constant) and type(nodo.value) in (int, float) \
                    and nodo.value not in NUMEROS_PERMITIDOS_FUERA:
                fuera.append(f"{ruta.name}:{nodo.lineno}: {nodo.value}")
    return fuera


def textos_fuera(carpeta):
    """Literales de texto iguales a un valor de ajustes.py, fuera de ajustes.py y sin docstrings."""
    valores = set()
    for nombre in _constantes_de_ajustes():
        valor = getattr(ajustes, nombre)
        elementos = valor if isinstance(valor, tuple) else (valor,)
        valores |= {e for e in elementos if isinstance(e, str)}
    fuera = []
    for ruta in sorted(Path(carpeta).glob("*.py")):
        if ruta.name in ("ajustes.py", "__init__.py"):
            continue
        arbol = ast.parse(ruta.read_text(encoding="utf-8"))
        docs = _docstrings(arbol)
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) \
                    and id(nodo) not in docs and nodo.value in valores \
                    and nodo.value not in TEXTOS_PERMITIDOS_FUERA:
                fuera.append(f"{ruta.name}:{nodo.lineno}: «{nodo.value}»")
    return fuera


class PruebasDeAjustes(unittest.TestCase):

    def test_T82_una_extension_no_esta_en_dos_clases_a_la_vez(self):
        """Normas: N64. Datos: ninguno."""
        clases = [ajustes.EXTENSIONES_DE_DATOS, ajustes.EXTENSIONES_DE_PESOS_CON_PICKLE, ajustes.EXTENSIONES_DE_CODIGO]
        todas = [extension for clase in clases for extension in clase]
        self.assertEqual(len(todas), len(set(todas)))

    def test_T82_cada_carga_condicionada_es_una_carga_y_lleva_la_posicion_de_su_allow_pickle(self):
        """Normas: N64. Datos: ninguno."""
        self.assertTrue(set(ajustes.CARGAS_DE_PICKLE_CONDICIONADAS) <= set(ajustes.CARGAS_DE_PICKLE))
        self.assertEqual(ajustes.POSICION_DE_ALLOW_PICKLE, {"numpy.load": 3, "numpy.lib.format.read_array": 2})
        self.assertEqual(set(ajustes.POSICION_DE_ALLOW_PICKLE), set(ajustes.CARGAS_DE_PICKLE_CONDICIONADAS))

    def test_T82_una_constante_por_linea_y_con_su_comentario(self):
        """Normas: N64. Datos: ninguno."""
        fuente = (PAQUETE / "ajustes.py").read_text(encoding="utf-8")
        arbol = ast.parse(fuente)
        comentarios = {t.start[0] for t in tokenize.generate_tokens(io.StringIO(fuente).readline)
                       if t.type == tokenize.COMMENT}
        lineas, nombres = [], []
        for nodo in arbol.body:
            if isinstance(nodo, ast.Expr) and isinstance(nodo.value, ast.Constant) \
                    and isinstance(nodo.value.value, str):
                continue  # la cabecera del módulo
            self.assertIsInstance(nodo, ast.Assign, f"línea {nodo.lineno}: solo se admiten asignaciones")
            self.assertEqual(len(nodo.targets), 1)
            self.assertIsInstance(nodo.targets[0], ast.Name)
            self.assertRegex(nodo.targets[0].id, r"^[A-Z][A-Z0-9_]*$")
            self.assertEqual(nodo.lineno, nodo.end_lineno, f"{nodo.targets[0].id}: ocupa más de una línea")
            self.assertIn(nodo.lineno, comentarios, f"{nodo.targets[0].id}: falta su comentario")
            lineas.append(nodo.lineno)
            nombres.append(nodo.targets[0].id)
        self.assertEqual(len(lineas), len(set(lineas)), "dos constantes en una línea")
        self.assertEqual(len(nombres), len(set(nombres)), "una constante definida dos veces")
        self.assertGreater(len(lineas), 40)

    def test_T82_ningun_numero_que_decide_algo_esta_fuera_de_ajustes(self):
        """Normas: N64. Datos: ninguno."""
        self.assertEqual(numeros_fuera(PAQUETE), [], "números fuera de ajustes.py (N64)")

    def test_T82_el_detector_de_numeros_ve_un_range_de_tres_y_un_codigo_de_salida(self):
        """Normas: N64. Datos: ficheros escritos en una carpeta temporal."""
        with tempfile.TemporaryDirectory() as carpeta:
            (Path(carpeta) / "falso.py").write_text(
                "for i in range(3):\n    pass\nraise SystemExit(130)\nx = 0\ny = 1\n", encoding="utf-8")
            fuera = numeros_fuera(carpeta)
        self.assertEqual(len(fuera), 2, fuera)
        self.assertTrue(any(": 3" in f for f in fuera) and any(": 130" in f for f in fuera))

    def test_T82_ningun_texto_igual_a_un_valor_de_ajustes_esta_fuera(self):
        """Normas: N64. Datos: ninguno."""
        self.assertEqual(textos_fuera(PAQUETE), [], "textos de ajustes.py escritos a mano fuera (N64)")

    def test_T82_el_detector_de_textos_ve_un_anfitrion_y_una_version_pero_no_los_docstrings(self):
        """Normas: N64. Datos: ficheros escritos en una carpeta temporal."""
        with tempfile.TemporaryDirectory() as carpeta:
            (Path(carpeta) / "falso.py").write_text(
                '"""api.github.com"""\n'
                'def f():\n    """2.6.0"""\n    return "api.github.com", "2.6.0", "otra cosa", ".json"\n',
                encoding="utf-8")
            fuera = textos_fuera(carpeta)
        self.assertEqual(len(fuera), 3, fuera)
        self.assertEqual(sum("api.github.com" in f for f in fuera), 1)
        self.assertEqual(sum("2.6.0" in f for f in fuera), 1)
        self.assertEqual(sum(".json" in f for f in fuera), 1)

    def test_T82_los_anfitriones_son_exactamente_dos(self):
        """Normas: N64. Datos: ninguno."""
        self.assertEqual(sorted(ajustes.ANFITRIONES_PERMITIDOS), ["api.comfy.org", "api.github.com"])


if __name__ == "__main__":
    unittest.main()
