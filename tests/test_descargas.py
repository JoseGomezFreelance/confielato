# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de `descargas.py` (T32 a T39; T40 se corre con `principal.py`)."""
import ast
import unittest
from unittest import mock

import _ruta  # noqa: F401
from confielato import descargas
from confielato.ajustes import CARGAS_DE_PICKLE, CARGAS_DE_PICKLE_CONDICIONADAS, LARGO_DE_UN_COMMIT_COMPLETO
from confielato.descargas import clasificar_descarga, encontrar_descargas, esta_fijada, hallazgos_de_descargas, relacionar_cargas_y_descargas, valorar_carga
from confielato.importaciones import armar_tabla, cargas_de_pickle
from confielato.registros import FicheroDelZip

COMMIT = "0123456789abcdef0123456789abcdef01234567"


class PruebasDeT33(unittest.TestCase):

    def test_T33_un_commit_de_cuarenta_caracteres_hexadecimales_esta_fijado(self):
        """Normas: N25. Datos: referencias escritas en la prueba (casos de MZ30)."""
        self.assertEqual(len(COMMIT), LARGO_DE_UN_COMMIT_COMPLETO)
        for referencia in (COMMIT, COMMIT.upper(), "a" * LARGO_DE_UN_COMMIT_COMPLETO, "0" * LARGO_DE_UN_COMMIT_COMPLETO,
                           "7" * LARGO_DE_UN_COMMIT_COMPLETO, "aB3" + COMMIT[3:]):
            with self.subTest(referencia=referencia):
                self.assertTrue(esta_fijada(referencia))

    def test_T33_treinta_y_nueve_y_cuarenta_y_uno_no(self):
        """Normas: N25. Datos: referencias escritas en la prueba."""
        self.assertFalse(esta_fijada(COMMIT[:-1]))
        self.assertFalse(esta_fijada(COMMIT + "0"))
        self.assertFalse(esta_fijada(COMMIT[:7]))  # un commit abreviado
        self.assertFalse(esta_fijada(COMMIT * 2))

    def test_T33_una_rama_una_etiqueta_y_latest_no(self):
        """Normas: N25. Datos: referencias escritas en la prueba."""
        for referencia in ("main", "master", "develop", "refs/heads/main", "v1.0", "v1.0.0", "refs/tags/v1.0",
                           "latest", "LATEST", "HEAD", "stable", "1.2.3"):
            with self.subTest(referencia=referencia):
                self.assertFalse(esta_fijada(referencia))

    def test_T33_lo_que_no_es_hexadecimal_aunque_mida_cuarenta_no(self):
        """Normas: N25. Datos: referencias escritas en la prueba."""
        largo = LARGO_DE_UN_COMMIT_COMPLETO
        for referencia in ("g" * largo, "a" * (largo - 1) + "g", "a" * (largo - 1) + "-", "a" * (largo - 1) + " ",
                           "a" * (largo - 1) + "\n", "٣" * largo, "a" * (largo - 1) + "ａ", "é" * largo,
                           "a" * (largo // 2) + "/" + "a" * (largo // 2 - 1)):
            with self.subTest(referencia=referencia):
                self.assertFalse(esta_fijada(referencia))

    def test_T33_lo_que_no_es_un_texto_no_esta_fijado(self):
        """Normas: N25. Datos: valores escritos en la prueba (una dirección que no está escrita da ninguno, N30)."""
        for referencia in (None, "", " ", 0, 1, 12345678901234567890123456789012345678901234567890, b"a" * LARGO_DE_UN_COMMIT_COMPLETO,
                           ["a" * LARGO_DE_UN_COMMIT_COMPLETO]):
            with self.subTest(referencia=referencia):
                self.assertFalse(esta_fijada(referencia))

    def test_T33_el_largo_sale_de_ajustes_y_no_esta_escrito_en_el_codigo(self):
        """Normas: N25, N64. Datos: la prueba cambia el largo."""
        with mock.patch.object(descargas, "LARGO_DE_UN_COMMIT_COMPLETO", 7):
            self.assertTrue(esta_fijada("abc1234"))
            self.assertFalse(esta_fijada(COMMIT))
        with mock.patch.object(descargas, "LARGO_DE_UN_COMMIT_COMPLETO", 64):
            self.assertTrue(esta_fijada("a" * 64))
            self.assertFalse(esta_fijada(COMMIT))


A = "nodo/a.py"
B = "nodo/b.py"
U = "autor/nodo"


def revisar(codigo, version="2.6.0", extra=None, ruta=A):
    """Código de un fichero (y otros ficheros del zip: `{ruta: código}`) -> (descargas, cargas), tal como lo haría `mirada_tecnica`."""
    codigos = {ruta: codigo, **(extra or {})}
    ficheros = [FicheroDelZip(ruta=r, contenido=c.encode("utf-8")) for r, c in codigos.items()]
    descargas_, cargas = [], []
    for r, c in codigos.items():
        arbol = ast.parse(c)
        tabla = armar_tabla(arbol, r, ficheros)
        descargas_ += encontrar_descargas(arbol, tabla, r)
        cargas += cargas_de_pickle(arbol, tabla)[0]
    cargas = [valorar_carga(c, version) for c in cargas]
    relacionar_cargas_y_descargas(cargas, descargas_)
    for d in descargas_:
        clasificar_descarga(d, version, U, cargas)
    return descargas_, cargas


def una(codigo, **claves):
    descargas_, _ = revisar(codigo, **claves)
    assert len(descargas_) == 1, descargas_
    return descargas_[0]


def resumen(d):
    return d.que_es, d.de_quien, d.fijada, d.que_hace, d.gravedad


class PruebasDeT32(unittest.TestCase):
    """La escalera de 0.12, caso a caso (N24). Datos: código escrito en la prueba (casos de MZ30)."""

    def test_T32_un_dato_de_un_tercero_fijado_es_una_nota(self):
        d = una(f'import urllib.request\nurllib.request.urlretrieve("https://raw.githubusercontent.com/otro/repo/{COMMIT}/datos.json", "d")')
        self.assertEqual(resumen(d), ("dato", "tercero", True, "guardar", "nota"))
        self.assertIn("Resultado: nota", d.regla)

    def test_T32_un_dato_de_un_anfitrion_desconocido_o_de_una_ip_es_un_reparo(self):
        for url in ("https://ejemplo.invalid/datos.json", "http://203.0.113.5/datos.json", "http://[2001:db8::1]/datos.json"):
            with self.subTest(url=url):
                d = una(f'import urllib.request\nurllib.request.urlretrieve("{url}", "d")')
                self.assertEqual((d.que_es, d.de_quien, d.gravedad), ("dato", "desconocido", "reparo"))

    def test_T32_pesos_en_safetensors_de_un_sitio_de_pesos_son_una_nota(self):
        d = una('from huggingface_hub import hf_hub_download\nhf_hub_download("autor/modelo", "modelo.safetensors")')
        self.assertEqual(resumen(d), ("dato", "sitio_de_pesos", False, "guardar", "nota"))  # móvil, pero un dato no sube

    def test_T32_codigo_que_solo_se_baja_es_reparo_y_grave_si_es_desconocido_o_si_es_movil(self):
        fijo = f"https://raw.githubusercontent.com/otro/repo/{COMMIT}/ayuda.py"
        casos = {fijo: ("tercero", True, "reparo"), "https://raw.githubusercontent.com/otro/repo/main/ayuda.py": ("tercero", False, "grave"),
                 f"https://ejemplo.invalid/{COMMIT}/ayuda.py": ("desconocido", False, "grave")}
        for url, (de_quien, fijada, gravedad) in casos.items():
            with self.subTest(url=url):
                d = una(f'import urllib.request\nurllib.request.urlretrieve("{url}", "a.py")')
                self.assertEqual((d.que_es, d.de_quien, d.fijada, d.que_hace, d.gravedad), ("codigo", de_quien, fijada, "guardar", gravedad))

    def test_T32_codigo_que_se_ejecuta_es_grave_aunque_este_fijado(self):
        d = una(f'import urllib.request\nurllib.request.urlretrieve("https://raw.githubusercontent.com/otro/repo/{COMMIT}/a.py", "a.py")\nexec(open("a.py").read())')
        self.assertEqual(resumen(d), ("codigo", "tercero", True, "ejecutar", "grave"))

    def test_T32_cada_forma_de_ejecutar_lo_bajado_cuenta(self):
        url = f"https://raw.githubusercontent.com/otro/repo/{COMMIT}/a.py"
        for ejecuta in ("exec(x)", "eval(x)", "compile(x, 'a', 'exec')", "import subprocess\nsubprocess.run(['python', 'a.py'])",
                        "import os\nos.system('python a.py')", "import importlib\nimportlib.import_module('a')", "import runpy\nrunpy.run_path('a.py')"):
            with self.subTest(ejecuta=ejecuta):
                d = una(f'import urllib.request\nurllib.request.urlretrieve("{url}", "a.py")\n{ejecuta}')
                self.assertEqual((d.que_hace, d.gravedad), ("ejecutar", "grave"))

    def test_T32_un_dato_que_se_ejecutara_seria_grave(self):
        d = descargas.Descarga(fichero=A, linea=1, direccion="https://sitio.invalid/datos.json", que_hace="ejecutar")
        clasificar_descarga(d, "2.6.0", U)
        self.assertEqual((d.que_es, d.gravedad), ("dato", "grave"))
        self.assertIn("código disfrazado", d.regla)

    def test_T32_pesos_con_pickle_que_solo_se_bajan_son_reparo_y_grave_si_la_referencia_es_movil(self):
        fijo = una(f'from huggingface_hub import hf_hub_download\nhf_hub_download("autor/modelo", "m.ckpt", revision="{COMMIT}")')
        movil = una('from huggingface_hub import hf_hub_download\nhf_hub_download("autor/modelo", "m.ckpt")')
        self.assertEqual((fijo.que_es, fijo.que_hace, fijo.fijada, fijo.gravedad), ("pesos_con_pickle", "guardar", True, "reparo"))
        self.assertEqual((movil.fijada, movil.gravedad), (False, "grave"))
        self.assertIn("nada en este fichero los carga", fijo.regla)

    def test_T32_cada_extension_de_0_12_cae_en_su_clase(self):
        for extension, clase in ((".safetensors", "dato"), (".gguf", "dato"), (".png", "dato"), (".ckpt", "pesos_con_pickle"),
                                 (".pt", "pesos_con_pickle"), (".bin", "pesos_con_pickle"), (".pkl", "pesos_con_pickle"),
                                 (".py", "codigo"), (".sh", "codigo"), (".whl", "codigo"), (".tar.gz", "codigo"), (".exe", "codigo"),
                                 ("", "desconocido"), (".xyz", "desconocido")):
            with self.subTest(extension=extension):
                d = una(f'import urllib.request\nurllib.request.urlretrieve("https://sitio.invalid/fichero{extension}", "f")')
                self.assertEqual(d.que_es, clase)

    def test_T32_lo_que_no_se_sabe_que_es_es_reparo_nunca_nota(self):
        d = una('from huggingface_hub import snapshot_download\nsnapshot_download("autor/modelo")')
        self.assertEqual((d.que_es, d.de_quien, d.gravedad), ("desconocido", "sitio_de_pesos", "reparo"))
        d = una('from transformers import AutoModel\nAutoModel.from_pretrained("autor/modelo")')
        self.assertEqual((d.que_es, d.de_quien, d.gravedad), ("desconocido", "sitio_de_pesos", "reparo"))

    def test_T32_las_direcciones_de_github_de_0_12(self):
        casos = {"https://github.com/otro/repo/releases/latest/download/x.zip": ("codigo", "tercero", False, "grave"),
                 "https://objects.githubusercontent.com/github-production-release-asset/123/x.zip": ("codigo", "desconocido", False, "grave"),
                 f"https://gist.githubusercontent.com/otro/abc/raw/{COMMIT}/a.py": ("codigo", "tercero", True, "reparo"),
                 "https://gist.githubusercontent.com/otro/abc/raw/a.py": ("codigo", "tercero", False, "grave"),
                 f"https://github.com/otro/repo/archive/{COMMIT}.zip": ("codigo", "tercero", True, "reparo"),
                 "https://github.com/otro/repo/archive/refs/heads/main.zip": ("codigo", "tercero", False, "grave"),
                 f"https://huggingface.co/autor/modelo/resolve/{COMMIT}/m.safetensors": ("dato", "sitio_de_pesos", True, "nota"),
                 "https://civitai.com/api/download/models/1": ("desconocido", "sitio_de_pesos", False, "reparo")}
        for url, (que, quien, fijada, gravedad) in casos.items():
            with self.subTest(url=url):
                d = una(f'import urllib.request\nurllib.request.urlretrieve("{url}", "f")')
                self.assertEqual((d.que_es, d.de_quien, d.fijada, d.gravedad), (que, quien, fijada, gravedad))

    def test_T32_hub_load_y_git_clone_son_codigo_que_se_ejecuta(self):
        casos = ('import torch\ntorch.hub.load("otro/repo", "modelo")',
                 'import subprocess\nsubprocess.run(["git", "clone", "https://github.com/otro/repo"])',
                 'import os\nos.system("pip install git+https://github.com/otro/repo.git")')
        for codigo in casos:
            with self.subTest(codigo=codigo[-40:]):
                d = una(codigo)
                self.assertEqual((d.que_es, d.de_quien, d.que_hace, d.gravedad), ("codigo", "tercero", "ejecutar", "grave"))

    def test_T32_las_llamadas_que_no_bajan_nada_no_son_descargas(self):
        for codigo in ("import urllib.request\nurllib.request.urlopen('https://sitio.invalid/a.json')",  # lee y no escribe: es de F3
                       "import subprocess\nsubprocess.run(['git', 'status'])", "x = open('datos.json')",
                       'from transformers import AutoModel\nAutoModel.from_pretrained("./modelo")',
                       'import torch\ntorch.hub.load("./repo", "m", source="local")', "import urllib.request\nurllib.request.urlretrieve('ruta/local.json', 'd')"):
            with self.subTest(codigo=codigo[-40:]):
                self.assertEqual(revisar(codigo)[0], [])

    def test_T32_urlopen_con_escritura_si_es_una_descarga(self):
        d = una('import urllib.request\nurllib.request.urlopen("https://sitio.invalid/a.json")\nopen("d", "wb").write(b"")')
        self.assertEqual((d.que_es, d.direccion), ("dato", "https://sitio.invalid/a.json"))
        d = una('import requests\nrequests.get("https://sitio.invalid/a.json").content\nopen("d", "wb").write(b"")')
        self.assertEqual(d.que_es, "dato")

    def test_T32_cada_fila_dice_su_regla_con_palabras_y_el_paragrafo_la_raya(self):
        descargas_, cargas = revisar('import urllib.request\nurllib.request.urlretrieve("https://sitio.invalid/a.json", "d")')
        hallazgos, parrafo = hallazgos_de_descargas(descargas_, cargas)
        self.assertEqual([h.familia for h in hallazgos], ["F4"])
        self.assertIn("Resultado: reparo", hallazgos[0].que_es)
        self.assertIn("dato", hallazgos[0].que_es)
        self.assertIn("Dónde he puesto la raya", parrafo)
        self.assertIn("no ha descargado nada", parrafo)
        self.assertIn("Dónde he puesto la raya", hallazgos_de_descargas([], [])[1])  # el párrafo va siempre

    def test_T32_una_fila_por_direccion_con_todas_sus_lineas(self):
        codigo = 'import urllib.request\nu = "https://sitio.invalid/a.json"\nurllib.request.urlretrieve("https://sitio.invalid/a.json", "d")\nurllib.request.urlretrieve("https://sitio.invalid/a.json", "e")'
        descargas_, _ = revisar(codigo)
        self.assertEqual((len(descargas_), descargas_[0].lineas), (1, [3, 4]))


class PruebasDeT34(unittest.TestCase):
    """Los modificadores mueven un escalón (N26). Datos: descargas escritas en la prueba."""

    def gravedad(self, que_es, de_quien, fijada, que_hace="guardar"):
        d = descargas.Descarga(fichero=A, linea=1, direccion="https://github.com/x/y", que_es=que_es, que_hace=que_hace)
        d.de_quien, d.fijada = "x", fijada
        d.de_quien = de_quien
        d.gravedad, d.regla = descargas._gravedad(d, None, "2.6.0")
        return d.gravedad

    def test_T34_la_referencia_movil_sube_un_escalon_con_codigo_y_con_pickle_y_no_con_datos(self):
        self.assertEqual((self.gravedad("codigo", "tercero", True), self.gravedad("codigo", "tercero", False)), ("reparo", "grave"))
        self.assertEqual((self.gravedad("pesos_con_pickle", "tercero", True), self.gravedad("pesos_con_pickle", "tercero", False)), ("reparo", "grave"))
        self.assertEqual((self.gravedad("dato", "tercero", True), self.gravedad("dato", "tercero", False)), ("nota", "nota"))
        self.assertEqual(self.gravedad("desconocido", "tercero", False), "reparo")

    def test_T34_ser_del_propio_nodo_baja_un_escalon(self):
        self.assertEqual(self.gravedad("codigo", "propio", True), "nota")
        self.assertEqual(self.gravedad("codigo", "propio", True, "ejecutar"), "reparo")
        self.assertEqual(self.gravedad("dato", "propio", True), "nota")  # no baja de nota
        self.assertEqual(self.gravedad("desconocido", "propio", True), "nota")

    def test_T34_el_codigo_propio_con_referencia_movil_se_queda_en_reparo_y_se_actualiza_solo(self):
        self.assertEqual(self.gravedad("codigo", "propio", False), "reparo")
        self.assertEqual(self.gravedad("codigo", "propio", False, "ejecutar"), "reparo")
        d = una('import urllib.request\nurllib.request.urlretrieve("https://github.com/autor/nodo/raw/main/a.py", "a")')
        self.assertEqual((d.de_quien, d.gravedad), ("propio", "reparo"))
        self.assertIn("se actualiza solo", d.regla)

    def test_T34_en_los_pesos_con_pickle_ser_del_propio_nodo_baja_solo_si_esta_fijado(self):
        self.assertEqual(self.gravedad("pesos_con_pickle", "propio", True), "nota")
        self.assertEqual(self.gravedad("pesos_con_pickle", "propio", False), "grave")
        movil = una('import urllib.request\nurllib.request.urlretrieve("https://github.com/autor/nodo/raw/main/m.ckpt", "m")')
        fijo = una(f'import urllib.request\nurllib.request.urlretrieve("https://github.com/autor/nodo/raw/{COMMIT}/m.ckpt", "m")')
        self.assertEqual((movil.gravedad, fijo.gravedad), ("grave", "nota"))
        self.assertIn("no baja", movil.regla)

    def test_T34_propio_es_la_cuenta_confirmada_y_no_otra_que_se_le_parece(self):
        for url, quien in (("https://github.com/autor/nodo/raw/main/a.json", "propio"), ("https://github.com/AUTOR/NODO/raw/main/a.json", "propio"),
                           ("https://github.com/autor/nodo-otro/raw/main/a.json", "tercero"), ("https://github.com/autor2/nodo/raw/main/a.json", "tercero"),
                           ("https://sitio.invalid/autor/nodo/a.json", "desconocido")):
            with self.subTest(url=url):
                self.assertEqual(una(f'import urllib.request\nurllib.request.urlretrieve("{url}", "d")').de_quien, quien)
        d = descargas.Descarga(fichero=A, linea=1, direccion="https://github.com/autor/nodo/raw/main/a.json")
        self.assertEqual(clasificar_descarga(d, None, None).de_quien, "tercero")  # sin repositorio confirmado, nadie es propio

    def test_T34_los_dos_modificadores_no_salen_de_nota_ni_de_grave(self):
        self.assertEqual(descargas._subir("grave", 1), "grave")
        self.assertEqual(descargas._subir("nota", -1), "nota")
        self.assertEqual(descargas._subir("reparo", 1), "grave")
        self.assertEqual(descargas._subir("reparo", -1), "nota")


class PruebasDeT35(unittest.TestCase):
    """Una carga por cada puerta de `CARGAS_DE_PICKLE` (N27). Datos: código escrito en la prueba (casos de MZ32)."""

    BAJA = f'import urllib.request\nurllib.request.urlretrieve("https://github.com/otro/modelo/raw/{COMMIT}/m.ckpt", "m")\n'

    def codigo_de(self, puerta, argumentos="f"):
        modulo, _, _nombre = puerta.rpartition(".")
        return f"import {modulo}\n{puerta}({argumentos})\n"

    def test_T35_cada_puerta_de_cargas_de_pickle_es_una_carga_sin_proteccion_menos_torch_y_numpy(self):
        for puerta in CARGAS_DE_PICKLE:
            if puerta in CARGAS_DE_PICKLE_CONDICIONADAS:
                continue
            with self.subTest(puerta=puerta):
                descargas_, cargas = revisar(self.BAJA + self.codigo_de(puerta), version="2.6.0")
                self.assertEqual([c.nombre_completo for c in cargas], [puerta])
                protegida = cargas[0].protegida
                self.assertEqual(protegida, puerta == "torch.load")
                self.assertEqual(descargas_[0].gravedad, "nota" if puerta == "torch.load" else "grave")

    def test_T35_numpy_load_sin_allow_pickle_no_es_carga_y_con_el_o_ilegible_si(self):
        for argumentos, es_carga in (("f", False), ("f, allow_pickle=False", False), ("f, 'r', False", False), ("f, allow_pickle=True", True),
                                     ("f, allow_pickle=x", True), ("f, 'r', True", True), ("f, **k", True)):
            with self.subTest(argumentos=argumentos):
                _, cargas = revisar(self.BAJA + f"import numpy\nnumpy.load({argumentos})\n")
                self.assertEqual(bool(cargas), es_carga)
        descargas_, _ = revisar(self.BAJA + "import numpy\nnumpy.load(f, allow_pickle=True)\n")
        self.assertEqual(descargas_[0].gravedad, "grave")
        descargas_, _ = revisar(self.BAJA + "import numpy\nnumpy.load(f)\n")
        self.assertEqual(descargas_[0].gravedad, "reparo")  # no hay carga: solo se baja

    def test_T35_una_carga_con_proteccion_hace_del_pickle_un_dato(self):
        descargas_, _ = revisar(f'import urllib.request, torch\nurllib.request.urlretrieve("https://github.com/autor/nodo/raw/{COMMIT}/m.pt", "m")\ntorch.load("m", weights_only=True)\n')
        self.assertEqual((descargas_[0].que_hace, descargas_[0].gravedad), ("cargar", "nota"))


class PruebasDeT36(unittest.TestCase):
    """`torch.load` según la versión de `torch` (N28). Datos: código escrito en la prueba (MZ32 en CASA-T1, CASA-BASE y CASA-T3)."""

    def protegida(self, argumentos, version):
        _, cargas = revisar(f"import torch\ntorch.load({argumentos})\n", version=version)
        return cargas[0].protegida

    def test_T36_sin_weights_only_protege_desde_la_2_6_0(self):
        self.assertEqual([self.protegida("f", v) for v in ("2.5.1", "2.5.9", "2.6.0", "2.6.1", "2.7.0", "3.0.0", "2.6.0+cu121")],
                         [False, False, True, True, True, True, True])

    def test_T36_weights_only_verdadero_solo_vale_desde_la_2_6_0(self):
        self.assertEqual([self.protegida("f, weights_only=True", v) for v in ("2.5.1", "2.6.0", "2.7.0")], [False, True, True])

    def test_T36_weights_only_falso_nunca_protege(self):
        self.assertEqual([self.protegida("f, weights_only=False", v) for v in ("2.5.1", "2.6.0", None)], [False, False, False])

    def test_T36_con_pickle_module_y_sin_weights_only_no_hay_proteccion_ni_en_la_2_6_0(self):
        for argumentos in ("f, pickle_module=m", "f, None, m"):
            with self.subTest(argumentos=argumentos):
                self.assertEqual([self.protegida(argumentos, v) for v in ("2.5.1", "2.6.0")], [False, False])
        self.assertEqual(self.protegida("f, None", "2.6.0"), True)  # dos posicionales: el segundo es `map_location`

    def test_T36_sin_torch_o_con_una_version_ilegible_no_se_sabe_y_se_trata_como_sin_proteccion(self):
        for version in (None, "", "no es una versión"):
            with self.subTest(version=version):
                self.assertIsNone(self.protegida("f", version))
                self.assertIsNone(self.protegida("f, weights_only=True", version))
        descargas_, _ = revisar(f'import urllib.request, torch\nurllib.request.urlretrieve("https://github.com/otro/modelo/raw/{COMMIT}/m.ckpt", "m")\ntorch.load("m", weights_only=True)\n', version=None)
        self.assertEqual(descargas_[0].gravedad, "grave")

    def test_T36_un_argumento_que_no_se_puede_leer_o_un_desempaquetado_no_se_da_por_seguro(self):
        for argumentos in ("f, weights_only=x", "f, **k", "*a"):
            with self.subTest(argumentos=argumentos):
                self.assertIsNone(self.protegida(argumentos, "2.6.0"))

    def test_T36_la_fila_dice_la_version_delante(self):
        baja = f'import urllib.request, torch\nurllib.request.urlretrieve("https://github.com/otro/modelo/raw/{COMMIT}/m.ckpt", "m")\ntorch.load("m", weights_only=True)\n'
        d, _ = revisar(baja, version="2.5.1")
        self.assertIn("`torch` 2.5.1 instalado: esa protección se podía saltar", d[0].regla)
        self.assertIn("con la 2.6.0 o posterior sería una nota", d[0].regla)
        d, _ = revisar(baja, version=None)
        self.assertIn("versión de `torch` desconocida (no se pudo leer en tu entorno): se trata como carga sin protección", d[0].regla)
        d, _ = revisar(baja, version="2.6.0")
        self.assertEqual(d[0].gravedad, "nota")
        self.assertNotIn("instalado", d[0].regla)

    def test_T36_solo_torch_load_depende_de_la_version(self):
        _, cargas = revisar("import pickle\npickle.load(f)\n", version="2.9.0")
        self.assertEqual((cargas[0].protegida, cargas[0].version_de_torch), (False, None))
        _, cargas = revisar("import torch\ntorch.load(f)\n", version="2.9.0")
        self.assertEqual(cargas[0].version_de_torch, "2.9.0")


class PruebasDeT37(unittest.TestCase):
    """Una carga se relaciona con una descarga por el mismo fichero (N29). Datos: código escrito en la prueba."""

    BAJA = f'import urllib.request\nurllib.request.urlretrieve("https://github.com/otro/modelo/raw/{COMMIT}/m.ckpt", "m")\n'
    CARGA = "import pickle\npickle.load(f)\n"

    def test_T37_la_carga_del_mismo_fichero_se_relaciona(self):
        descargas_, cargas = revisar(self.BAJA + self.CARGA)
        self.assertIs(cargas[0].relacionada_con, descargas_[0])
        self.assertEqual((descargas_[0].que_hace, descargas_[0].gravedad, descargas_[0].sin_relacionar), ("cargar", "grave", False))

    def test_T37_la_carga_de_otro_fichero_no_se_relaciona_y_se_toma_lo_mas_estricto_y_se_dice(self):
        descargas_, cargas = revisar(self.BAJA, extra={B: self.CARGA})
        self.assertIsNone(cargas[0].relacionada_con)
        self.assertEqual((descargas_[0].gravedad, descargas_[0].sin_relacionar), ("grave", True))
        self.assertIn("la carga no se ha podido relacionar", descargas_[0].regla)
        self.assertNotIn("la carga no se ha podido relacionar", revisar(self.BAJA + self.CARGA)[0][0].regla)

    def test_T37_entre_varias_cargas_sin_relacionar_gana_la_que_no_protege(self):
        extra = {B: "import torch\ntorch.load(f, weights_only=True)\n", "nodo/c.py": self.CARGA}
        descargas_, _ = revisar(self.BAJA, extra=extra)
        self.assertEqual(descargas_[0].gravedad, "grave")
        solo_protegida = revisar(self.BAJA, extra={B: "import torch\ntorch.load(f, weights_only=True)\n"})[0][0]
        self.assertEqual(solo_protegida.gravedad, "nota")

    def test_T37_una_carga_sin_ninguna_descarga_de_pickle_queda_fuera(self):
        descargas_, cargas = revisar('import urllib.request\nurllib.request.urlretrieve("https://sitio.invalid/d.json", "d")\n' + self.CARGA)
        self.assertIsNone(cargas[0].relacionada_con)
        self.assertEqual((descargas_[0].que_hace, descargas_[0].gravedad), ("guardar", "reparo"))  # un dato desconocido: reparo, y la carga no lo toca

    def test_T37_con_dos_descargas_en_el_mismo_fichero_la_carga_va_con_la_primera_de_pickle(self):
        codigo = ('import urllib.request\nurllib.request.urlretrieve("https://sitio.invalid/d.json", "d")\n'
                  'urllib.request.urlretrieve("https://sitio.invalid/m.ckpt", "m")\n' + self.CARGA)
        descargas_, cargas = revisar(codigo)
        self.assertIs(cargas[0].relacionada_con, descargas_[1])


class PruebasDeT38(unittest.TestCase):
    """Una dirección que no está escrita en el código (N30). Datos: código escrito en la prueba (casos de MZ31)."""

    def test_T38_calculada_leida_de_un_fichero_o_recibida_es_reparo_y_nunca_nota(self):
        for fuente in ('"https://sitio.invalid/" + nombre', "url", "f.read()", "os.environ['U']", 'f"https://sitio.invalid/{nombre}"'):
            with self.subTest(fuente=fuente):
                d = una(f"import urllib.request\nurllib.request.urlretrieve({fuente}, 'd')")
                self.assertIsNone(d.direccion)
                self.assertGreaterEqual(["nota", "reparo", "grave"].index(d.gravedad), 1)
                self.assertIn("dirección no escrita en el código", d.regla)
                self.assertIn("no se puede saber de dónde baja leyendo", d.regla)

    def test_T38_si_lo_que_se_ejecuta_es_grave(self):
        d = una("import urllib.request\nurllib.request.urlretrieve(f'https://github.com/o/r/raw/main/{n}.py', 'a')\nexec(open('a').read())")
        self.assertEqual((d.direccion, d.que_es, d.que_hace, d.gravedad), (None, "codigo", "ejecutar", "grave"))
        d = una("import torch\ntorch.hub.load(nombre, 'm')")
        self.assertEqual((d.direccion, d.que_hace, d.gravedad), (None, "ejecutar", "grave"))

    def test_T38_con_una_parte_literal_se_clasifica_por_ella_y_no_baja_de_reparo(self):
        d = una("import urllib.request\nurllib.request.urlretrieve(f'https://huggingface.co/autor/{n}.json', 'a')")
        self.assertEqual((d.que_es, d.de_quien, d.gravedad), ("dato", "sitio_de_pesos", "reparo"))  # un dato de un sitio de pesos sería nota
        d = una("import urllib.request\nurllib.request.urlretrieve(f'https://sitio.invalid/{n}.json', 'a')")
        self.assertEqual((d.que_es, d.de_quien, d.gravedad), ("dato", "desconocido", "reparo"))
        d = una("import urllib.request\nurllib.request.urlretrieve(f'https://github.com/otro/{n}', 'a')")
        self.assertEqual((d.que_es, d.de_quien), ("desconocido", "tercero"))
        d = una("import urllib.request\nurllib.request.urlretrieve(base + '/modelo.py', 'a')")
        self.assertEqual(d.que_es, "codigo")  # la extensión es literal
        d = una("import urllib.request\nurllib.request.urlretrieve('https://github.com/otro/repo/raw/main/%s.py' % n, 'a')")
        self.assertEqual((d.direccion, d.prefijo), (None, "https://github.com/otro/repo/raw/main/"))

    def test_T38_la_misma_expresion_en_tres_sitios_es_una_fila_con_las_tres_lineas(self):
        codigo = ("import urllib.request\nurllib.request.urlretrieve(base + nombre, 'a')\nx = 1\n"
                  "urllib.request.urlretrieve(base+nombre, 'b')\nurllib.request.urlretrieve( base + nombre , 'c')\n")
        descargas_, _ = revisar(codigo)
        self.assertEqual(len(descargas_), 1)
        self.assertEqual(descargas_[0].lineas, [2, 4, 5])
        hallazgos, _ = hallazgos_de_descargas(descargas_, [])
        self.assertEqual(len(hallazgos), 1)
        self.assertEqual(hallazgos[0].lineas, [2, 4, 5])
        self.assertIn("a.py:2, 4, 5", hallazgos[0].que_es)
        distintas = revisar("import urllib.request\nurllib.request.urlretrieve(a + n, 'a')\nurllib.request.urlretrieve(b + n, 'a')\n")[0]
        self.assertEqual(len(distintas), 2)

    def test_T38_una_direccion_escrita_si_se_ve(self):
        d = una("import urllib.request\nurllib.request.urlretrieve('https://sitio.invalid/a.json', 'a')")
        self.assertEqual(d.direccion, "https://sitio.invalid/a.json")
        self.assertNotIn("no escrita", d.regla)


class PruebasDeT39(unittest.TestCase):
    """`trust_remote_code=True` (N31). Datos: código escrito en la prueba (casos de MZ30)."""

    def fila(self, argumentos):
        return una(f'from transformers import AutoModel\nAutoModel.from_pretrained("autor/modelo"{argumentos})')

    def test_T39_con_trust_remote_code_y_sin_revision_fijada_es_grave(self):
        for argumentos in (", trust_remote_code=True", ', revision="main", trust_remote_code=True', ', revision="v1.0", trust_remote_code=True',
                           ", revision=version, trust_remote_code=True", f', revision="{COMMIT[:-1]}", trust_remote_code=True'):
            with self.subTest(argumentos=argumentos):
                d = self.fila(argumentos)
                self.assertEqual((d.que_es, d.que_hace, d.gravedad), ("codigo", "ejecutar", "grave"))
                self.assertIn("se ejecutaría lo que haya el día que se use", d.regla)

    def test_T39_con_la_revision_fijada_a_un_commit_completo_es_reparo(self):
        d = self.fila(f', revision="{COMMIT}", trust_remote_code=True')
        self.assertEqual((d.fijada, d.gravedad), (True, "reparo"))
        self.assertIn("fija la revisión a un commit completo", d.regla)

    def test_T39_sin_trust_remote_code_o_con_falso_es_un_modelo_corriente(self):
        for argumentos in ("", ", trust_remote_code=False", ", trust_remote_code=flag"):
            with self.subTest(argumentos=argumentos):
                d = self.fila(argumentos)
                self.assertEqual((d.con_codigo_remoto, d.que_hace, d.gravedad), (False, "guardar", "reparo"))
        self.assertEqual(self.fila(f', revision="{COMMIT}"').gravedad, "reparo")

    def test_T39_la_norma_de_la_fila_es_la_31(self):
        hallazgos, _ = hallazgos_de_descargas([self.fila(", trust_remote_code=True")], [])
        self.assertEqual((hallazgos[0].norma, hallazgos[0].gravedad), ("N31", "grave"))


class PruebasDeLosCasosLimite(unittest.TestCase):
    """Casos límite de `descargas.py`. Datos: código escrito en la prueba."""

    def test_T32_una_llamada_sin_argumentos_no_rompe_nada(self):
        """Normas: N24. Datos: llamadas vacías."""
        for codigo in ("import urllib.request\nurllib.request.urlretrieve()\n", "import torch\ntorch.hub.load()\n",
                       "from huggingface_hub import hf_hub_download\nhf_hub_download()\n"):
            with self.subTest(codigo=codigo):
                revisar(codigo)

    def test_T32_torch_hub_sin_referencia_toma_main_y_con_ella_la_suya(self):
        """Normas: N24, N25. Datos: llamadas a `torch.hub.load`."""
        for repo, termina in (("autor/repo", "/tree/main"), ("autor/repo:", "/tree/main"), ("autor/repo:v1", "/tree/v1"), (f"autor/repo:{COMMIT}", f"/tree/{COMMIT}")):
            with self.subTest(repo=repo):
                d = una(f"import torch\ntorch.hub.load({repo!r}, 'm')\n")
                self.assertTrue(d.direccion.endswith(termina), d.direccion)
                self.assertEqual((d.que_es, d.que_hace, d.fijada), ("codigo", "ejecutar", repo.endswith(COMMIT)))

    def test_T32_torch_hub_de_una_carpeta_local_no_baja_nada(self):
        """Normas: N24. Datos: llamadas a `torch.hub.load`."""
        for codigo in ("import torch\ntorch.hub.load('./carpeta', 'm', source='local')\n", "import torch\ntorch.hub.load('/casa/m', 'm')\n",
                       "import torch\ntorch.hub.load('~/m:v1', 'm')\n"):
            with self.subTest(codigo=codigo):
                self.assertEqual(revisar(codigo)[0], [])

    def test_T38_torch_hub_con_el_repositorio_calculado_dice_la_expresion(self):
        """Normas: N30. Datos: llamadas a `torch.hub.load`."""
        d = una("import torch\nrepo = f()\ntorch.hub.load(repo, 'm')\n")
        self.assertEqual((d.direccion, d.expresion, d.que_hace, d.gravedad), (None, "repo", "ejecutar", "grave"))

    def test_T32_la_extension_se_lee_sin_mirar_las_mayusculas(self):
        """Normas: N24. Datos: direcciones con la extensión en mayúsculas."""
        d = una('import urllib.request\nurllib.request.urlretrieve("https://sitio.invalid/M.CKPT", "m")\n')
        self.assertEqual(d.que_es, "pesos_con_pickle")
        d = una('import urllib.request\nurllib.request.urlretrieve("https://sitio.invalid/x" + n + ".PY", "m")\n')
        self.assertEqual(d.que_es, "codigo")
        d = una('import urllib.request\nurllib.request.urlretrieve("https://sitio.invalid/M.PY?x=.json", "m")\n')
        self.assertEqual(d.que_es, "codigo")

    def test_T32_la_misma_direccion_en_dos_lineas_es_una_fila_con_las_dos_y_el_codigo_remoto_se_conserva(self):
        """Normas: N24, N31. Datos: dos `from_pretrained` del mismo repositorio."""
        sin = "m = AutoModel.from_pretrained('autor/repo')\n"
        con = "m = AutoModel.from_pretrained('autor/repo', trust_remote_code=True)\n"
        for primero, segundo in ((sin, con), (con, sin)):
            d = una("from transformers import AutoModel\n" + primero + segundo)
            self.assertEqual((d.lineas, d.con_codigo_remoto, d.que_hace), ([2, 3], True, "ejecutar"))
        d = una("from transformers import AutoModel\n" + sin + sin)
        self.assertEqual((d.lineas, d.con_codigo_remoto), ([2, 3], False))

    def test_T34_la_cuenta_de_github_se_compara_sin_mirar_las_mayusculas(self):
        """Normas: N24, N26. Datos: una dirección de GitHub y el repositorio confirmado en mayúsculas."""
        d = descargas.Descarga(fichero=A, linea=1, direccion=f"https://github.com/autor/nodo/raw/{COMMIT}/a.py")
        self.assertEqual(clasificar_descarga(d, "2.6.0", "Autor/Nodo").de_quien, "propio")
        d = descargas.Descarga(fichero=A, linea=1, direccion=f"https://github.com/AUTOR/NODO/raw/{COMMIT}/a.py")
        self.assertEqual(clasificar_descarga(d, "2.6.0", "autor/nodo").de_quien, "propio")
        self.assertEqual(clasificar_descarga(d, "2.6.0", None).de_quien, "tercero")
        self.assertEqual(clasificar_descarga(d, "2.6.0", "otro/nodo").de_quien, "tercero")

    def test_T37_clasificar_otra_vez_borra_lo_dicho_de_la_carga_sin_relacionar(self):
        """Normas: N29. Datos: una descarga con `sin_relacionar` puesto de antes."""
        d = descargas.Descarga(fichero=A, linea=1, direccion="https://sitio.invalid/a.json", sin_relacionar=True)
        self.assertFalse(clasificar_descarga(d, "2.6.0", None).sin_relacionar)

    def test_T32_la_regla_dice_lo_que_ha_pasado_con_cada_modificador(self):
        """Normas: N24, N26, N31. Datos: descargas escritas en la prueba."""
        d = una('import urllib.request\nurllib.request.urlretrieve("https://sitio.invalid/a.py", "a")\n')
        self.assertIn("código que solo se baja, de un anfitrión desconocido", d.regla)
        d = una('import urllib.request\nurllib.request.urlretrieve("https://sitio.invalid/a.py", "a.py")\nexec(open("a.py").read())\n')
        self.assertNotIn("de un anfitrión desconocido", d.regla)
        propio = revisar('import urllib.request\nurllib.request.urlretrieve("https://github.com/autor/nodo/raw/main/a.py", "a")\n')
        d = descargas.Descarga(fichero=A, linea=1, direccion="https://github.com/autor/nodo/raw/main/a.py")
        self.assertIn("del propio nodo: baja un escalón (se actualiza solo)", clasificar_descarga(d, "2.6.0", "autor/nodo").regla)
        d = descargas.Descarga(fichero=A, linea=1, direccion=f"https://github.com/autor/nodo/raw/{COMMIT}/a.py")
        self.assertNotIn("se actualiza solo", clasificar_descarga(d, "2.6.0", "autor/nodo").regla)
        self.assertEqual(len(propio[0]), 1)
        fijada = una(f"from transformers import AutoModel\nAutoModel.from_pretrained('autor/repo', revision='{COMMIT}', trust_remote_code=True)\n")
        self.assertIn("`trust_remote_code=True`: reparo, fija la revisión a un commit completo", fijada.regla)
        movil = una("from transformers import AutoModel\nAutoModel.from_pretrained('autor/repo', trust_remote_code=True)\n")
        self.assertIn("grave, se ejecutaría lo que haya el día que se use", movil.regla)

    def test_T25_la_referencia_de_un_anfitrion_que_la_pone_tras_el_repositorio_se_lee_o_falta(self):
        """Normas: N25. Datos: direcciones de `raw.githubusercontent.com` con y sin referencia."""
        for ruta, fijada in ((f"autor/repo/{COMMIT}/a.py", True), ("autor/repo/main/a.py", False), ("autor/repo", False), ("autor", False), ("", False)):
            with self.subTest(ruta=ruta):
                d = descargas.Descarga(fichero=A, linea=1, direccion=f"https://raw.githubusercontent.com/{ruta}")
                self.assertEqual(clasificar_descarga(d, "2.6.0", None).fijada, fijada)

    def test_T36_sin_saber_la_version_la_fila_dice_que_con_weights_only_seria_una_nota(self):
        """Normas: N28. Datos: una carga de `torch` con la versión desconocida."""
        d, _ = revisar(f'import urllib.request, torch\nurllib.request.urlretrieve("https://github.com/otro/m/raw/{COMMIT}/m.pt", "m")\ntorch.load("m")\n', version=None)
        self.assertIn("y `weights_only=True` sería una nota", d[0].regla)

    def test_T24_el_hallazgo_dice_su_norma_y_que_el_propietario_no_se_ha_consultado(self):
        """Normas: N24, N30, N31. Datos: tres descargas y la de un propio nodo."""
        def hallazgo(codigo, propio=None):
            d, c = revisar(codigo)
            for fila in d:
                clasificar_descarga(fila, "2.6.0", propio, c)
            return hallazgos_de_descargas(d, c)[0][0]
        tercero = hallazgo(f'import urllib.request\nurllib.request.urlretrieve("https://github.com/otro/m/raw/{COMMIT}/a.json", "a")\n')
        self.assertEqual(tercero.norma, "N24")
        self.assertIn("Propietario no consultado", tercero.que_es)
        propio = hallazgo(f'import urllib.request\nurllib.request.urlretrieve("https://github.com/autor/nodo/raw/{COMMIT}/a.json", "a")\n', "autor/nodo")
        self.assertNotIn("Propietario no consultado", propio.que_es)
        self.assertEqual(hallazgo("import urllib.request\nurllib.request.urlretrieve(f(), 'a')\n").norma, "N30")
        self.assertEqual(hallazgo("from transformers import AutoModel\nAutoModel.from_pretrained('a/b', trust_remote_code=True)\n").norma, "N31")


class PruebasDeLosCasosLimiteDeUnaLlamada(unittest.TestCase):
    """Casos límite de cómo se lee la llamada que descarga. Datos: código escrito en la prueba."""

    def test_T32_un_argumento_con_asterisco_no_es_el_argumento_de_esa_posicion(self):
        """Normas: N24. Datos: llamadas con `*a` (`_argumento`)."""
        def argumento(codigo, lugar):
            return descargas._argumento(ast.parse(codigo).body[0].value, ("url",), lugar)
        self.assertIsNone(argumento("f(*a)", 0))
        self.assertIsNone(argumento("f(x, *a)", 1))
        self.assertIsNone(argumento("f(*a, x)", 1))
        self.assertEqual(ast.unparse(argumento("f(x)", 0)), "x")
        self.assertEqual(ast.unparse(argumento("f(x, *a)", 0)), "x")
        self.assertEqual(ast.unparse(argumento("f(x, y=1, url=z)", 0)), "z")

    def test_T32_una_llamada_con_asterisco_no_baja_una_direccion_que_no_se_ve(self):
        """Normas: N24. Datos: `urlretrieve(*a)`."""
        self.assertEqual(revisar("import urllib.request\nurllib.request.urlretrieve(*a)\n")[0], [])

    def test_T30_un_fichero_que_se_calcula_deja_la_direccion_sin_escribir_con_su_prefijo(self):
        """Normas: N30. Datos: `hf_hub_download` con el repositorio escrito y el fichero calculado."""
        d = una("from huggingface_hub import hf_hub_download\nhf_hub_download('autor/repo', nombre)\n")
        self.assertIsNone(d.direccion)
        self.assertEqual((d.prefijo, d.expresion), ("https://huggingface.co/", "'autor/repo' , nombre"))
        self.assertEqual(d.gravedad, "reparo")

    def test_T32_si_el_nombre_es_de_varios_modulos_basta_con_que_uno_ejecute(self):
        """Normas: N24. Datos: un alias que es `subprocess` o `os` según el caso."""
        codigo = ("import urllib.request\n"
                  "try:\n    import subprocess as sp\nexcept ImportError:\n    import os as sp\n"
                  "urllib.request.urlretrieve('https://sitio.invalid/a.py', 'a.py')\n"
                  "sp.run('python a.py')\n")
        d = una(codigo)
        self.assertEqual((d.que_es, d.que_hace, d.el_fichero_ejecuta), ("codigo", "ejecutar", True))

    def test_T32_exec_y_eval_de_lo_bajado_cuentan_como_ejecutarlo(self):
        """Normas: N24. Datos: una descarga de código y un `exec` o un `eval` en el mismo fichero."""
        for orden in ("exec(open('a.py').read())", "eval(open('a.py').read())"):
            with self.subTest(orden=orden):
                d = una("import urllib.request\nurllib.request.urlretrieve('https://sitio.invalid/a.py', 'a.py')\n" + orden + "\n")
                self.assertEqual((d.que_hace, d.el_fichero_ejecuta), ("ejecutar", True))
        d = una("import urllib.request\nurllib.request.urlretrieve('https://sitio.invalid/a.py', 'a.py')\nprint(1)\n")
        self.assertEqual((d.que_hace, d.el_fichero_ejecuta), ("guardar", False))

    def test_T32_una_llamada_cuya_funcion_no_tiene_nombre_no_es_una_descarga(self):
        """Normas: N24. Datos: `f()('...')` y `a[0]('...')`."""
        self.assertEqual(revisar("def f():\n    pass\nf()('https://sitio.invalid/a.py')\n")[0], [])
        self.assertEqual(revisar("a = [print]\na[0]('https://sitio.invalid/a.py')\n")[0], [])

    def test_T32_si_el_primer_nombre_no_es_una_descarga_se_prueba_con_el_siguiente(self):
        """Normas: N24. Datos: un alias que es `shutil` o `urllib.request` según el caso."""
        codigo = ("try:\n    import shutil as d\nexcept ImportError:\n    import urllib.request as d\n"
                  "d.urlretrieve('https://sitio.invalid/a.json', 'a')\n")
        self.assertEqual([x.direccion for x in revisar(codigo)[0]], ["https://sitio.invalid/a.json"])

    def test_T32_el_anfitrion_se_compara_sin_mirar_las_mayusculas_y_uno_vacio_es_desconocido(self):
        """Normas: N26. Datos: direcciones con el anfitrión en mayúsculas y direcciones sin anfitrión."""
        d = descargas.Descarga(fichero=A, linea=1, direccion=f"https://GitHub.COM/otro/m/raw/{COMMIT}/a.json")
        self.assertEqual(clasificar_descarga(d, "2.6.0", None).de_quien, "tercero")
        d = descargas.Descarga(fichero=A, linea=1, direccion="https://HUGGINGFACE.co/autor/m/resolve/main/a.json")
        self.assertEqual(clasificar_descarga(d, "2.6.0", None).de_quien, "sitio_de_pesos")
        for direccion, prefijo in (("file:///a.json", ""), ("a.json", ""), (None, ""), (None, "https://")):
            with self.subTest(direccion=direccion, prefijo=prefijo):
                d = descargas.Descarga(fichero=A, linea=1, direccion=direccion, prefijo=prefijo)
                self.assertEqual(clasificar_descarga(d, "2.6.0", None).de_quien, "desconocido")


class PruebasDeLaReferenciaDeUnaDescarga(unittest.TestCase):
    """Casos límite de `descargas.py` que las demás pruebas no vigilaban (N25)."""

    def test_N25_una_descarga_sin_direccion_o_sin_referencia_no_tiene_referencia(self):
        """Normas: N25. Datos: tres direcciones escritas en la prueba."""
        for direccion in (None, "https://github.com/autor/nodo", "https://sitio.invalid/datos.json"):
            with self.subTest(direccion=direccion):
                self.assertIsNone(descargas._referencia(descargas.Descarga(fichero=A, linea=1, direccion=direccion)))

    def test_N25_la_referencia_se_lee_tras_el_repositorio_y_sin_la_extension_del_archivo(self):
        """Normas: N25. Datos: dos direcciones escritas en la prueba."""
        self.assertEqual(descargas._referencia(descargas.Descarga(fichero=A, linea=1, direccion="https://github.com/autor/nodo/tree/rama-x")), "rama-x")
        self.assertEqual(descargas._referencia(descargas.Descarga(fichero=A, linea=1, direccion="https://github.com/autor/nodo/archive/abc123.zip")), "abc123")


if __name__ == "__main__":
    unittest.main()
