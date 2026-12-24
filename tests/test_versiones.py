# SPDX-License-Identifier: GPL-3.0-or-later
"""T42 y T43 · `versiones.py` (normas N34 y N35). Sin datos de muestra: todo escrito aquí.

Se corre desde la raíz del repositorio:
    python3 -m unittest discover -s tests -v
"""
import sys
import unittest

import _ruta  # noqa: F401  (pone src/ en la ruta de importación)
from confielato.ajustes import LARGO_MAXIMO_DE_UN_NUMERO_DE_VERSION
from confielato.versiones import cumple, evaluar_marca, leer_condicion, leer_version, se_pueden_cumplir_a_la_vez


def V(texto):
    version = leer_version(texto)
    assert version is not None, texto
    return version


def C(texto):
    condicion = leer_condicion(texto)
    assert condicion is not None, texto
    return condicion


# La casa de muestra, escrita aquí: Python 3.12.0 (el `pyvenv.cfg` de CASA-BASE) y una
# máquina inventada; ningún dato de ninguna máquina real (N65).
CASA_BASE = {
    "python_version": "3.12",
    "python_full_version": "3.12.0",
    "sys_platform": "linux",
    "platform_machine": "x86_64",
    "os_name": "posix",
    "platform_system": "Linux",
    "extra": "",  # quien arma el entorno (disco.py) pone `extra` vacío: no se pide ningún extra
}


class PruebasDeVersiones(unittest.TestCase):

    def test_T42_el_orden_de_pep_440(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        # El orden que da la propia PEP 440, de menor a mayor.
        en_orden = ["1.dev0", "1.0.dev456", "1.0a1", "1.0a2.dev456", "1.0a12.dev456", "1.0a12",
                    "1.0b1.dev456", "1.0b2", "1.0b2.post345.dev456", "1.0b2.post345",
                    "1.0rc1.dev456", "1.0rc1", "1.0", "1.0+abc.5", "1.0+abc.7", "1.0+5",
                    "1.0.post456.dev34", "1.0.post456", "1.1.dev1"]
        al_reves = list(reversed(en_orden))  # si ya vinieran en orden, no se probaría nada
        mezcladas = sorted(al_reves, key=lambda t: V(t))
        self.assertEqual([V(t).texto for t in mezcladas], [V(t).texto for t in en_orden])
        self.assertTrue(V("1.10") > V("1.9"))
        self.assertTrue(V("2.10") > V("2.9"))
        self.assertTrue(V("1!1.0") > V("2024.1"))  # la época manda

    def test_T42_los_ceros_finales_y_las_grafias_no_cuentan(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        for a, b in [("1.0", "1.0.0"), ("1.0", "1.0.0.0"), ("0", "0.0"), ("V1.0", "1.0"),
                     ("1.0-1", "1.0.post1"), ("1.0ALPHA1", "1.0a1"), ("1.0c1", "1.0rc1"),
                     ("1.0_RC_1", "1.0rc1"), ("1.0.dev", "1.0.dev0"), ("1.0.r2", "1.0.post2"),
                     ("1.0 ", "1.0"), ("1.0+CU121", "1.0+cu121")]:
            with self.subTest(a=a, b=b):
                self.assertEqual(V(a), V(b))
                self.assertEqual(hash(V(a)), hash(V(b)))
        self.assertEqual(V("1.0-1").texto, "1.0.post1")

    def test_T42_la_version_local(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        self.assertTrue(V("2.6.0+cu121") > V("2.6.0"))
        self.assertTrue(V("1.0+abc") < V("1.0+abd"))
        self.assertTrue(V("1.0+1") > V("1.0+abc"))  # numérico después que letras
        self.assertEqual(V("2.6.0+cu121").local, ("cu121",))
        self.assertEqual(V("1.0+ubuntu.1").local, ("ubuntu", 1))

    def test_T42_lo_ilegible_es_ninguno_y_no_lanza(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        for texto in ["", " ", "abc", "1..0", "1.0.", ".1", "1.0x", "1.0-", "1.0+", "1.0+_a", "1.*",
                      "==1.0", "1.0 beta", "1,0", "1.0\n2.0", "9" * 5000, "1." + "9" * 5000, None, 7]:
            with self.subTest(texto=str(texto)[:20]):
                self.assertIsNone(leer_version(texto))

    def test_T42_condiciones_de_rango(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        casos = [
            (">=1.4,<2", {"1.4": True, "1.9": True, "1.10": True, "2.0": False, "1.3.9": False,
                          "2.0rc1": False}),  # `<2` no deja pasar el prelanzamiento de 2
            ("<2", {"1.9.9": True, "2.0.dev1": False, "2.0a1": False, "2.0": False}),
            ("<2.0rc2", {"2.0rc1": True, "2.0rc2": False, "1.9": True}),
            (">=1.0", {"1.0": True, "1.0+abc": True, "1.0rc1": False, "1.0.post1": True}),
            ("<=1.0", {"1.0": True, "1.0+abc": True, "1.0rc1": True, "1.0.post1": False}),
            (">1.7", {"1.7": False, "1.7.post1": False, "1.7+abc": False, "1.7.1": True, "1.8": True}),
            (">1.7.post2", {"1.7.post2": False, "1.7.post3": True, "1.7.post2+abc": False}),
            (">=1.0,<2.0,!=1.5", {"1.5": False, "1.5.0": False, "1.6": True, "1.4": True}),
            (">= 1.0 , < 2.0", {"1.5": True, "2.0": False}),
            ("(>=1.0)", {"1.5": True, "0.9": False}),
            # Exclusiones de PEP 440 que antes se resolvían por orden puro.
            ("<1.0.post1", {"1.0.post1.dev1": False, "1.0.post1.dev0": False, "1.0.post1": False,
                            "1.0.post0": True, "1.0": True, "0.9": True}),
            (">1.0rc1", {"1.0rc1.post1": False, "1.0rc1.post1.dev1": False, "1.0rc1+abc": False,
                         "1.0rc1": False, "1.0rc2": True, "1.0": True}),
            ("<1.0.post1.dev2", {"1.0.post1.dev1": True, "1.0.post1.dev2": False}),  # V es un desarrollo
            (">1.0rc1.post1", {"1.0rc1.post1": False, "1.0rc1.post2": True}),  # V es un posterior
        ]
        for texto, esperado in casos:
            for version, valor in esperado.items():
                with self.subTest(condicion=texto, version=version):
                    self.assertIs(cumple(V(version), C(texto)), valor)

    def test_T42_igual_distinto_compatible_comodin_y_texto(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        casos = [
            ("==1.0", {"1.0": True, "1.0.0": True, "1.0+local": True, "1.0.1": False}),
            ("==1.0+cu121", {"1.0+cu121": True, "1.0": False, "1.0+cu118": False}),
            ("!=1.5", {"1.5.0": False, "1.6": True}),
            ("~=1.4.2", {"1.4.2": True, "1.4.9": True, "1.5.0": False, "1.4.1": False}),
            ("~=2.2", {"2.9": True, "3.0": False, "2.1": False}),
            ("~=2.2.post3", {"2.2.post3": True, "2.9": True, "3.0": False}),
            ("==1.*", {"1.0": True, "1.9.3": True, "2.0": False, "0.9": False}),
            ("==1.0.*", {"1.0": True, "1.0.5": True, "1": True, "1.1": False, "0.9": False}),
            ("!=1.*", {"2.0": True, "1.5": False, "0.9": True}),
            ("===1.0", {"1.0": True, "1.0.0": False}),  # igualdad de texto: 1.0.0 no es 1.0
            ("", {"0.1": True, "99": True}),  # sin condición: cualquiera
        ]
        for texto, esperado in casos:
            for version, valor in esperado.items():
                with self.subTest(condicion=texto, version=version):
                    self.assertIs(cumple(V(version), C(texto)), valor)

    def test_T42_una_condicion_ilegible_es_ninguno_y_no_lanza(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        for texto in [">=", "1.0", "=1.0", ">=1.0,", ",>=1.0", ">=1.0,,<2", "~=1", ">=1.*", "<1.*",
                      "<1.0+abc", ">=abc", "==1.0a1.*", "==1.0+x.*", "><1", ">=1.0 <2.0", "==", "===",
                      ">=" + "9" * 5000, None, 3]:
            with self.subTest(texto=str(texto)[:20]):
                self.assertIsNone(leer_condicion(texto))

    def test_T42_cuando_dos_condiciones_se_pueden_cumplir_a_la_vez(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        casos = [
            ([">=1.4", "<2"], True), ([">=2", "<2"], False), ([">=2", "<2.0rc1"], False),
            (["<2", ">=2.0rc1"], False),  # `<2` excluye los prelanzamientos de 2
            (["==1.0", "!=1.0"], False), (["==1.0", ">=1.0"], True), (["<1.0", "==1.0"], False),
            (["~=1.4.2", "<1.5"], True), (["~=1.4.2", "==1.5.*"], False),
            (["==1.*", ">=2"], False), (["==1.*", ">=1.5"], True),
            (["!=1.*", "==1.5"], False), (["!=1.*", "==2.0"], True),
            (["===1.0", ">=1.0"], True), (["===1.0", "===1.0.0"], False),
            (["===foo", ">=1"], False), (["===foo", "!=1"], True),
            (["==1.0+cu121", "==1.0"], True), (["==1.0+cu121", "==1.0+cu118"], False),
            ([">1.7", "<1.7.1"], True),  # cabe 1.7.0.1
            ([">=1", "<=1"], True), ([">1", "<=1"], False), ([">=1", "<1"], False), ([">1", "<2"], True),
            (["numpy"[:0]], True), ([], True),
        ]
        for textos, esperado in casos:
            with self.subTest(condiciones=textos):
                self.assertIs(se_pueden_cumplir_a_la_vez([C(t) for t in textos]), esperado)

    def test_T42_si_una_version_las_cumple_las_dos_se_pueden_cumplir(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        versiones = [V(t) for t in ["0.9", "1.0.dev1", "1.0a1", "1.0rc1", "1.0", "1.0+cu121", "1.0.post1",
                                    "1.0.1", "1.4.2", "1.5", "1.5.0rc1", "1.7", "1.7.post1", "1.9", "1.10",
                                    "2.0.dev1", "2.0rc1", "2.0", "2.1", "1!1.0", "3.0"]]
        condiciones = [C(t) for t in ["==1.0", "!=1.0", "<2", "<=1.0", ">1.7", ">=1.0", "~=1.4.2", "==1.*",
                                      "==1.0.*", "!=1.*", ">=2", "<2.0rc1", "==1.0+cu121", ">1", "<1.5", "===1.0"]]
        encontradas = 0
        for a in condiciones:
            for b in condiciones:
                hay = any(cumple(v, a) and cumple(v, b) for v in versiones)
                if hay:
                    encontradas += 1
                    with self.subTest(a=a[0].texto, b=b[0].texto):
                        self.assertTrue(se_pueden_cumplir_a_la_vez([a, b]))
        self.assertGreater(encontradas, 100)  # que la prueba no sea vacía

    def test_T42_miles_de_condiciones_y_numeros_gigantes_no_tumban_nada(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        muchas = [C(">=1")] * 3000
        self.assertTrue(se_pueden_cumplir_a_la_vez(muchas))
        self.assertIsNone(leer_condicion(">=1.0," * 3000 + "<"))
        self.assertTrue(V("1." * 3000 + "1") > V("1"))

    def test_T42_el_largo_maximo_de_un_numero_no_depende_del_interprete(self):
        """Normas: N34. Datos: casos escritos en la prueba."""
        anterior = sys.get_int_max_str_digits()
        sys.set_int_max_str_digits(0)  # sin límite en el intérprete: lo decide el programa
        self.addCleanup(sys.set_int_max_str_digits, anterior)
        justo = "9" * LARGO_MAXIMO_DE_UN_NUMERO_DE_VERSION
        de_mas = "9" * (LARGO_MAXIMO_DE_UN_NUMERO_DE_VERSION + 1)
        gigante = "9" * 5000
        sitios = ["{}", "1.{}", "{}.1", "{}!1.0", "1!{}", "1.0a{}", "1.0rc{}", "1.0.post{}", "1.0.dev{}",
                  "1.0+{}", "1.0+abc.{}"]
        for sitio in sitios:
            with self.subTest(sitio=sitio):
                self.assertIsNotNone(leer_version(sitio.format(justo)))
                self.assertIsNone(leer_version(sitio.format(de_mas)))
                self.assertIsNone(leer_version(sitio.format(gigante)))
        for operador in ["==", "!=", "<=", ">=", "<", ">", "~=1.0,==", "==1.*,<"]:
            with self.subTest(operador=operador):
                self.assertIsNotNone(leer_condicion(operador + "1." + justo))
                self.assertIsNone(leer_condicion(operador + "1." + de_mas))
        self.assertIsNone(leer_condicion(">=1.0," + "<" + de_mas))
        self.assertIsNone(leer_condicion("==" + de_mas + ".*"))
        # Los ceros a la izquierda cuentan como cifras escritas.
        self.assertIsNone(leer_version("0" * LARGO_MAXIMO_DE_UN_NUMERO_DE_VERSION + "1"))

    def test_T43_marcas_contra_la_casa_base(self):
        """Normas: N35. Datos: CASA-BASE escrita en la prueba."""
        casos = [
            ('sys_platform == "linux"', True), ('sys_platform == "win32"', False),
            ('sys_platform != "darwin"', True), ("sys_platform == 'linux'", True),
            ('platform_machine == "x86_64"', True), ('platform_machine == "arm64"', False),
            ('os_name == "nt"', False), ('platform_system == "Linux"', True),
            ('python_version < "3.12"', False), ('python_version >= "3.12"', True),
            ('python_version > "3.9"', True),  # como versiones: 3.12 > 3.9 (como texto, no)
            ('python_version < "3.9"', False), ('python_full_version == "3.12.0"', True),
            ('python_version == "3.12.*"', True), ('python_version ~= "3.10"', True),
            ('"x86" in platform_machine', True), ('"arm" not in platform_machine', True),
            ('"arm" in platform_machine', False),
            ('"linux" == sys_platform', True),
            ('sys.platform == "linux"', True), ('os.name == "posix"', True),  # grafías antiguas
            ('extra == "x"', False), ('extra == "gpu"', False),  # una dependencia opcional no aplica aquí
            ('extra == ""', True), ('extra != "x"', True),
        ]
        for marca, esperado in casos:
            with self.subTest(marca=marca):
                self.assertIs(evaluar_marca(marca, CASA_BASE), esperado)

    def test_T43_and_or_y_parentesis(self):
        """Normas: N35. Datos: CASA_BASE escrita en la prueba."""
        verdadero = 'sys_platform == "linux"'
        falso = 'sys_platform == "win32"'
        casos = [
            (f"{verdadero} and {verdadero}", True), (f"{verdadero} and {falso}", False),
            (f"{falso} or {verdadero}", True), (f"{falso} or {falso}", False),
            (f"{falso} and {verdadero} or {verdadero}", True),  # `and` antes que `or`
            (f"{verdadero} or {falso} and {falso}", True),
            (f"({verdadero} or {falso}) and {falso}", False),
            (f"(({verdadero}))", True), (f"({falso} or ({verdadero} and {verdadero}))", True),
            ('sys_platform == "linux" and python_version < "3.12"', False),
            # `extra` vacío: la marca se evalúa entera, como manda PEP 508.
            (f'{verdadero} and extra == "gpu"', False), (f'{verdadero} or extra == "gpu"', True),
            (f'{falso} or extra == "gpu"', False), (f'extra == "gpu" or {falso}', False),
            (f'(extra == "a" or extra == "b") and {verdadero}', False),
        ]
        for marca, esperado in casos:
            with self.subTest(marca=marca):
                self.assertIs(evaluar_marca(marca, CASA_BASE), esperado)

    def test_T43_una_variable_desconocida_es_ninguno_y_lo_que_falta_solo_se_traga_si_no_cambia_nada(self):
        """Normas: N35. Datos: CASA-BASE escrita en la prueba."""
        verdadero = 'sys_platform == "linux"'
        falso = 'sys_platform == "win32"'
        desconocida = 'inventada == "1"'
        casos = [
            (desconocida, None), ('platform_version == "1"', None),
            ('sys_platform == otra_cosa', None),
            (f"{falso} and {desconocida}", False), (f"{verdadero} or {desconocida}", True),
            (f"{verdadero} and {desconocida}", None), (f"{falso} or {desconocida}", None),
            (f"{desconocida} and {falso}", False), (f"{desconocida} or {verdadero}", True),
        ]
        for marca, esperado in casos:
            with self.subTest(marca=marca):
                self.assertIs(evaluar_marca(marca, CASA_BASE), esperado)
        self.assertIsNone(evaluar_marca('sys_platform == "linux"', {}))  # entorno vacío
        # `versiones.py` no inventa `extra`: es quien arma el entorno quien lo pone vacío.
        sin_extra = {k: v for k, v in CASA_BASE.items() if k != "extra"}
        self.assertIsNone(evaluar_marca('extra == "x"', sin_extra))
        self.assertIs(evaluar_marca(f'{falso} and extra == "x"', sin_extra), False)

    def test_T43_una_marca_ilegible_es_ninguno_y_no_lanza(self):
        """Normas: N35. Datos: casos escritos en la prueba."""
        for marca in ["", "   ", 'python_version <', "(", ")", '()', 'sys_platform == "linux" and',
                      'and sys_platform == "linux"', 'sys_platform "linux"', 'a b c',
                      '(sys_platform == "linux"', 'sys_platform == "linux")', 'sys_platform = "linux"',
                      'sys_platform == "linux', 'sys_platform == "linux" & x', 'not in', None, 5]:
            with self.subTest(marca=str(marca)[:30]):
                self.assertIsNone(evaluar_marca(marca, CASA_BASE))

    def test_T43_miles_de_parentesis_no_tumban_nada(self):
        """Normas: N35. Datos: casos escritos en la prueba."""
        profundo = "(" * 50000 + 'sys_platform == "linux"' + ")" * 50000
        self.assertIs(evaluar_marca(profundo, CASA_BASE), True)
        largo = " or ".join(['sys_platform == "win32"'] * 20000) + ' or sys_platform == "linux"'
        self.assertIs(evaluar_marca(largo, CASA_BASE), True)
        self.assertIsNone(evaluar_marca("(" * 50000, CASA_BASE))

    def test_T43_el_entorno_no_se_toca(self):
        """Normas: N35. Datos: CASA-BASE escrita en la prueba."""
        copia = dict(CASA_BASE)
        evaluar_marca('python_version >= "3.9" and "x86" in platform_machine', copia)
        self.assertEqual(copia, CASA_BASE)


if __name__ == "__main__":
    unittest.main()
