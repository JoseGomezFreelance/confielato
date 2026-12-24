# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de la raíz y de lo raro del zip (T07 y T08), que viven en `forma.py`, y de abrir un zip sin extraerlo y con topes (T05 y T06, `disco.py`)."""
import ast
import io
import os
import struct
import tempfile
import unittest
import unittest.mock
import zipfile

import _ruta  # noqa: F401
from confielato import disco
from confielato.ajustes import (
    MAXIMO_DE_ENTRADAS,
    RATIO_MAXIMO_DE_COMPRESION,
    TAMANO_DECLARADO_QUE_ALARMA,
    TAMANO_MAXIMO_DE_FICHERO_A_LEER,
    TAMANO_MAXIMO_DEL_ZIP,
)
from confielato.disco import abrir_zip
from confielato.forma import decidir_la_raiz, hallazgos_del_zip
from confielato.registros import FicheroDelZip, ZipLeido


def zip_de(rutas, **cada_uno):
    """Un `ZipLeido` con estas rutas (texto vacío) y su raíz decidida; `cada_uno` da campos de `FicheroDelZip` por ruta."""
    ficheros = [FicheroDelZip(ruta=r, contenido=b"", **cada_uno.get(r, {})) for r in rutas]
    return ZipLeido(raiz=decidir_la_raiz(rutas), ficheros=ficheros)


def uno(zip_leido, rasgo):
    """El único hallazgo con ese rasgo."""
    encontrados = [h for h in hallazgos_del_zip(zip_leido) if rasgo in h.rasgos]
    assert len(encontrados) == 1, [h.que_es for h in hallazgos_del_zip(zip_leido)]
    return encontrados[0]


class ZipsEnDisco(unittest.TestCase):
    """Zips fabricados en una carpeta temporal, que desaparece al acabar."""

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = carpeta.name

    def zip_con(self, miembros, nombre="nodo.zip", metodo=zipfile.ZIP_DEFLATED, antes=b""):
        """Escribe un zip con `{ruta: contenido o ZipInfo, contenido}` y devuelve su ruta."""
        ruta = os.path.join(self.carpeta, nombre)
        flujo = io.BytesIO()
        with zipfile.ZipFile(flujo, "w", metodo) as z:
            for clave, contenido in miembros.items():
                z.writestr(clave, contenido)
        with open(ruta, "wb") as fichero:
            fichero.write(antes + flujo.getvalue())
        return ruta

    def abrir(self, miembros, **mas):
        return abrir_zip(self.zip_con(miembros, **mas))

    def ficheros(self, zip_leido):
        return {f.ruta: f for f in zip_leido.ficheros}


class PruebasDeAbrirUnZip(ZipsEnDisco):

    def test_abrir_un_zip_da_su_huella_su_tamano_y_el_contenido_del_codigo_y_de_los_pickle_pero_no_el_de_los_modelos(self):
        """Normas: N05. Datos: MZ01 escrito en la prueba, con un modelo."""
        ruta = self.zip_con({"nodo/__init__.py": "x = 1\n", "nodo/requirements.txt": "numpy\n", "nodo/pesos.ckpt": b"cos\nsystem\n.", "nodo/modelo.safetensors": b"datos", "nodo/leeme.md": "hola"})
        z = abrir_zip(ruta)
        f = self.ficheros(z)
        self.assertEqual(len(z.huella), 64)
        self.assertEqual(z.tamano, os.path.getsize(ruta))
        self.assertEqual(f["nodo/__init__.py"].contenido, b"x = 1\n")
        self.assertEqual(f["nodo/requirements.txt"].contenido, b"numpy\n")
        self.assertEqual(f["nodo/pesos.ckpt"].contenido, b"cos\nsystem\n.")
        self.assertIsNone(f["nodo/modelo.safetensors"].contenido)
        self.assertIsNone(f["nodo/leeme.md"].contenido)
        self.assertIsNone(f["nodo/modelo.safetensors"].motivo_de_no_leido)  # no se lee porque no es código: no es un fallo
        self.assertEqual((f["nodo/__init__.py"].tamano_declarado, f["nodo/__init__.py"].tamano_comprimido > 0), (6, True))

    def test_la_huella_es_el_sha256_del_fichero_entero(self):
        """Normas: N05. Datos: un zip escrito en la prueba."""
        import hashlib
        ruta = self.zip_con({"nodo/__init__.py": "x = 1\n"})
        with open(ruta, "rb") as fichero:
            self.assertEqual(abrir_zip(ruta).huella, hashlib.sha256(fichero.read()).hexdigest())

    def test_dos_entradas_con_el_mismo_nombre_se_leen_las_dos(self):
        """Normas: N06. Datos: un zip con `a.py` repetido."""
        ruta = os.path.join(self.carpeta, "doble.zip")
        with zipfile.ZipFile(ruta, "w") as z:
            z.writestr("nodo/a.py", "primero = 1\n")
            with self.assertWarns(UserWarning):
                z.writestr("nodo/a.py", "segundo = 2\n")
        z = abrir_zip(ruta)
        self.assertEqual([f.contenido for f in z.ficheros if f.ruta == "nodo/a.py"], [b"primero = 1\n", b"segundo = 2\n"])

    def test_un_enlace_simbolico_no_se_sigue_y_dice_adonde_apunta(self):
        """Normas: N06. Datos: un zip con un enlace escrito a mano."""
        ruta = os.path.join(self.carpeta, "enlace.zip")
        with zipfile.ZipFile(ruta, "w") as z:
            info = zipfile.ZipInfo("nodo/atajo")
            info.external_attr = 0o120777 << 16
            z.writestr(info, "../../etc/passwd")
        (f,) = abrir_zip(ruta).ficheros
        self.assertTrue(f.es_enlace)
        self.assertEqual(f.destino_del_enlace, "../../etc/passwd")
        self.assertIsNone(f.contenido)

    def test_un_fichero_cifrado_se_marca_y_no_se_lee(self):
        """Normas: N06. Datos: un zip con la marca de cifrado puesta a mano en sus cabeceras."""
        ruta = self.zip_con({"nodo/secreto.py": "x = 1\n", "nodo/libre.py": "y = 2\n"}, metodo=zipfile.ZIP_STORED)
        with open(ruta, "rb") as fichero:
            datos = bytearray(fichero.read())
        for firma, sitio in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            inicio = datos.find(firma)  # solo la primera entrada de cada tipo
            datos[inicio + sitio] |= 1
        with open(ruta, "wb") as fichero:
            fichero.write(datos)
        f = self.ficheros(abrir_zip(ruta))
        self.assertTrue(f["nodo/secreto.py"].cifrado)
        self.assertIsNone(f["nodo/secreto.py"].contenido)
        self.assertIsNotNone(f["nodo/secreto.py"].motivo_de_no_leido)
        self.assertFalse(f["nodo/libre.py"].cifrado)
        self.assertEqual(f["nodo/libre.py"].contenido, b"y = 2\n")

    def test_un_zip_con_datos_delante_dice_cuantos_bytes(self):
        """Normas: N06. Datos: un zip con 37 bytes delante."""
        z = self.abrir({"nodo/a.py": "x = 1\n"}, antes=b"#!/bin/sh\n" + bytes(27))
        self.assertEqual(z.datos_antes_del_zip, 37)
        self.assertEqual(self.abrir({"nodo/a.py": "x = 1\n"}).datos_antes_del_zip, 0)

    def test_un_fichero_que_no_es_un_zip_da_un_zip_sin_ficheros_y_con_el_motivo(self):
        """Normas: N06. Datos: un fichero de texto y un fichero que no existe."""
        ruta = os.path.join(self.carpeta, "falso.zip")
        with open(ruta, "wb") as fichero:
            fichero.write(b"esto no es un zip")
        z = abrir_zip(ruta)
        self.assertEqual(z.ficheros, [])
        self.assertTrue(z.motivo)
        self.assertEqual(len(z.huella), 64)  # la huella se saca igual: es del fichero
        z = abrir_zip(os.path.join(self.carpeta, "no-existe.zip"))
        self.assertEqual((z.ficheros, z.huella), ([], ""))
        self.assertTrue(z.motivo)

    def test_un_zip_con_las_entradas_cortadas_no_tumba_nada(self):
        """Normas: N06. Datos: un zip al que le falta el final."""
        ruta = self.zip_con({"nodo/a.py": "x = 1\n"})
        with open(ruta, "rb") as fichero:
            datos = fichero.read()
        with open(ruta, "wb") as fichero:
            fichero.write(datos[:-10])
        z = abrir_zip(ruta)
        self.assertEqual(z.ficheros, [])
        self.assertTrue(z.motivo)

    def test_un_fichero_con_la_suma_de_comprobacion_mala_queda_sin_leer_con_su_causa_y_el_resto_sigue(self):
        """Normas: N06. Datos: un zip con un byte cambiado dentro de un fichero sin comprimir."""
        ruta = self.zip_con({"nodo/malo.py": "contenido = 'AAAA'\n", "nodo/bueno.py": "x = 1\n"}, metodo=zipfile.ZIP_STORED)
        with open(ruta, "rb") as fichero:
            datos = bytearray(fichero.read())
        datos[datos.find(b"AAAA")] = ord("B")
        with open(ruta, "wb") as fichero:
            fichero.write(datos)
        f = self.ficheros(abrir_zip(ruta))
        self.assertIsNone(f["nodo/malo.py"].contenido)
        self.assertIn("CRC", f["nodo/malo.py"].motivo_de_no_leido)
        self.assertEqual(f["nodo/bueno.py"].contenido, b"x = 1\n")

    def test_se_leen_los_ficheros_de_requisitos_de_cualquier_nombre_pero_no_cualquier_txt(self):
        """Normas: N05, 0.5. Datos: tres `.txt`, uno de ellos destino posible de un `-r`."""
        f = self.ficheros(self.abrir({"nodo/requirements-extra.txt": "numpy\n", "nodo/notas.txt": "hola\n", "nodo/requirements.md": "no\n"}))
        self.assertEqual(f["nodo/requirements-extra.txt"].contenido, b"numpy\n")
        self.assertIsNone(f["nodo/notas.txt"].contenido)
        self.assertIsNone(f["nodo/requirements.md"].contenido)

    def test_un_fichero_vacio_no_es_una_bomba(self):
        """Normas: N06. Datos: un `.py` sin contenido."""
        (f,) = self.abrir({"nodo/vacio.py": ""}, metodo=zipfile.ZIP_STORED).ficheros
        self.assertEqual((f.contenido, f.motivo_de_no_leido), (b"", None))

    def test_un_zip_del_tamano_justo_del_maximo_se_abre(self):
        """Normas: N05. Datos: un zip con el tamaño máximo igual a su tamaño."""
        ruta = self.zip_con({"nodo/a.py": "x = 1\n"})
        with unittest.mock.patch.object(disco, "TAMANO_MAXIMO_DEL_ZIP", os.path.getsize(ruta)):
            self.assertEqual(len(abrir_zip(ruta).ficheros), 1)


class PruebasDeT05(ZipsEnDisco):

    def test_T05_el_zip_no_se_extrae_la_carpeta_queda_igual_antes_y_despues(self):
        """Normas: N05. Datos: MZ01, con una ruta que intenta salirse de su carpeta."""
        ruta = self.zip_con({"nodo/__init__.py": "x = 1\n", "../fuera.py": "y = 2\n", "/abs.py": "z = 3\n"})
        antes = sorted((r, os.path.getsize(os.path.join(r, n)), os.path.getmtime(os.path.join(r, n))) for r, _, ns in os.walk(self.carpeta) for n in ns)
        cwd = os.getcwd()
        antes_del_cwd = sorted(os.listdir(cwd))
        abrir_zip(ruta)
        despues = sorted((r, os.path.getsize(os.path.join(r, n)), os.path.getmtime(os.path.join(r, n))) for r, _, ns in os.walk(self.carpeta) for n in ns)
        self.assertEqual(antes, despues)
        self.assertEqual(antes_del_cwd, sorted(os.listdir(cwd)))
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.carpeta), "fuera.py")))

    def test_T05_ningun_extract_ni_extractall_aparece_en_disco_py(self):
        """Normas: N05. Datos: el código de `disco.py`, por árbol."""
        with open(disco.__file__, encoding="utf-8") as fichero:
            arbol = ast.parse(fichero.read())
        nombres = {n.attr for n in ast.walk(arbol) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(arbol) if isinstance(n, ast.Name)}
        for prohibido in ("extract", "extractall", "_extract_member"):
            self.assertNotIn(prohibido, nombres)


class PruebasDeT06(ZipsEnDisco):

    def test_T06_un_fichero_de_codigo_mayor_que_el_tope_se_lee_hasta_ahi_y_se_dice(self):
        """Normas: N05, N06. Datos: un `.py` de dos veces el tope, de texto que casi no se comprime."""
        texto = os.urandom(TAMANO_MAXIMO_DE_FICHERO_A_LEER).hex().encode()  # dos veces el tope: el hexadecimal dobla el tamaño
        f = self.ficheros(self.abrir({"nodo/enorme.py": texto}))["nodo/enorme.py"]
        self.assertEqual(len(f.contenido), TAMANO_MAXIMO_DE_FICHERO_A_LEER)
        self.assertIn("tope", f.motivo_de_no_leido)
        self.assertTrue(f.cortado_por_el_tope)

    def test_T06_un_fichero_justo_del_tamano_del_tope_se_lee_entero_y_sin_aviso(self):
        """Normas: N05. Datos: un `.py` del tamaño exacto del tope."""
        f = self.ficheros(self.abrir({"nodo/justo.py": os.urandom(TAMANO_MAXIMO_DE_FICHERO_A_LEER // 2).hex().encode()}))["nodo/justo.py"]
        self.assertEqual(len(f.contenido), TAMANO_MAXIMO_DE_FICHERO_A_LEER)
        self.assertIsNone(f.motivo_de_no_leido)

    def test_T06_una_bomba_de_descompresion_no_se_lee_y_dice_por_que(self):
        """Normas: N05, N06. Datos: un `.py` de ceros con una proporción de compresión muy por encima del máximo."""
        f = self.ficheros(self.abrir({"nodo/bomba.py": bytes(RATIO_MAXIMO_DE_COMPRESION * 20 * 1024)}))["nodo/bomba.py"]
        self.assertIsNone(f.contenido)
        self.assertGreater(f.tamano_declarado, RATIO_MAXIMO_DE_COMPRESION * f.tamano_comprimido)
        self.assertIn("descompresión", f.motivo_de_no_leido)

    def test_T06_las_entradas_que_pasan_del_maximo_se_cuentan_sin_mirar(self):
        """Normas: N05, N06. Datos: un zip con tres entradas más que `MAXIMO_DE_ENTRADAS`."""
        miembros = {f"nodo/{i}.txt": b"" for i in range(MAXIMO_DE_ENTRADAS + 3)}
        z = self.abrir(miembros)
        self.assertEqual((len(z.ficheros), z.entradas_sin_mirar), (MAXIMO_DE_ENTRADAS, 3))

    def test_T06_el_total_que_se_lee_tiene_tope_y_lo_que_queda_se_dice(self):
        """Normas: N05. Datos: cuatro `.ckpt` de mil bytes cada uno, con el total bajado a mano a dos mil quinientos."""
        miembros = {f"nodo/p{i}.ckpt": os.urandom(1000) for i in range(4)}
        ruta = self.zip_con(miembros, metodo=zipfile.ZIP_STORED)
        with unittest.mock.patch.object(disco, "TOTAL_MAXIMO_A_LEER", 2500):
            z = abrir_zip(ruta)
        leidos = [f for f in z.ficheros if f.contenido is not None]
        self.assertLessEqual(sum(len(f.contenido) for f in leidos), 2500)
        self.assertEqual(sum(len(f.contenido) for f in leidos), 2500)  # lo que cabe se lee, aunque el último quede cortado
        sin_leer = [f for f in z.ficheros if f.contenido is None]
        self.assertEqual(len(sin_leer), 1)
        self.assertIn("total", sin_leer[0].motivo_de_no_leido)
        self.assertIn("total", next(f for f in leidos if f.motivo_de_no_leido).motivo_de_no_leido)

    def test_T06_un_pickle_mayor_que_su_tope_se_lee_hasta_ahi_y_se_dice(self):
        """Normas: N05. Datos: un `.ckpt` de dos mil bytes con el tope de un pickle bajado a mil."""
        ruta = self.zip_con({"nodo/p.ckpt": os.urandom(2000)}, metodo=zipfile.ZIP_STORED)
        with unittest.mock.patch.object(disco, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 1000):
            (f,) = abrir_zip(ruta).ficheros
        self.assertEqual(len(f.contenido), 1000)
        self.assertIn("tope", f.motivo_de_no_leido)

    def test_T06_un_zip_que_miente_sobre_su_tamano_no_hace_leer_mas_que_el_tope(self):
        """Normas: N05, N06. Datos: un `.py` de cinco veces el tope cuyo tamaño declarado se cambia a mano por uno pequeño."""
        contenido = os.urandom(TAMANO_MAXIMO_DE_FICHERO_A_LEER * 5 // 2).hex().encode()
        ruta = self.zip_con({"nodo/miente.py": contenido}, metodo=zipfile.ZIP_STORED)
        with open(ruta, "rb") as fichero:
            datos = bytearray(fichero.read())
        for firma, sitio in ((b"PK\x03\x04", 22), (b"PK\x01\x02", 24)):  # tamaño sin comprimir, en la cabecera local y en la del directorio
            inicio = datos.find(firma)
            datos[inicio + sitio:inicio + sitio + 4] = struct.pack("<I", 100)
        with open(ruta, "wb") as fichero:
            fichero.write(datos)
        f = abrir_zip(ruta).ficheros[0]
        self.assertLessEqual(len(f.contenido or b""), TAMANO_MAXIMO_DE_FICHERO_A_LEER)

    def test_T06_un_zip_por_encima_del_tamano_maximo_no_se_abre_pero_se_dice(self):
        """Normas: N05. Datos: un zip pequeño con el tope bajado a mano para la prueba."""
        ruta = self.zip_con({"nodo/a.py": "x = 1\n"})
        with unittest.mock.patch.object(disco, "TAMANO_MAXIMO_DEL_ZIP", 10):
            z = abrir_zip(ruta)
        self.assertEqual(z.ficheros, [])
        self.assertIn("tamaño", z.motivo)
        self.assertEqual(len(z.huella), 64)

    def test_T06_un_zip_pequeno_se_abre_con_el_tope_en_su_sitio(self):
        """Normas: N05. Datos: el mismo zip, sin tocar el tope."""
        self.assertLess(os.path.getsize(self.zip_con({"nodo/a.py": "x = 1\n"})), TAMANO_MAXIMO_DEL_ZIP)
        self.assertEqual(len(self.abrir({"nodo/a.py": "x = 1\n"}).ficheros), 1)


class PruebasDeT08(unittest.TestCase):

    def test_T08_una_sola_carpeta_es_la_raiz_del_nodo(self):
        """Normas: N07. Datos: rutas escritas en la prueba (MZ01)."""
        self.assertEqual(decidir_la_raiz(["nodo-main/", "nodo-main/__init__.py", "nodo-main/sub/a.py"]), "nodo-main/")
        self.assertEqual(decidir_la_raiz(["nodo-main/a.py"]), "nodo-main/")
        self.assertEqual(decidir_la_raiz(["nodo-main/"]), "nodo-main/")

    def test_T08_varias_cosas_en_la_raiz_la_raiz_es_el_propio_zip(self):
        """Normas: N07. Datos: rutas escritas en la prueba (MZ03)."""
        self.assertEqual(decidir_la_raiz(["a/x.py", "b/y.py"]), "")
        self.assertEqual(decidir_la_raiz(["nodo/x.py", "LICENSE"]), "")
        self.assertEqual(decidir_la_raiz(["__init__.py"]), "")
        self.assertEqual(decidir_la_raiz(["Nodo/x.py", "nodo/y.py"]), "")
        self.assertEqual(decidir_la_raiz([]), "")

    def test_T08_los_restos_del_finder_no_cuentan_ni_avisan(self):
        """Normas: N07. Datos: rutas escritas en la prueba (MZ03)."""
        self.assertEqual(decidir_la_raiz(["__MACOSX/", "__MACOSX/nodo/._a.py", "nodo/a.py", "nodo/.DS_Store"]), "nodo/")
        self.assertEqual(decidir_la_raiz([".DS_Store", "nodo/a.py"]), "nodo/")
        self.assertEqual(decidir_la_raiz(["__MACOSX/a", ".DS_Store"]), "")
        self.assertEqual(hallazgos_del_zip(zip_de(["nodo/a.py", "nodo/.DS_Store", "__MACOSX/nodo/._a.py"])), [])

    def test_T08_una_carpeta_que_solo_lleva_el_nombre_de_otra_no_es_la_misma(self):
        """Normas: N07. Datos: rutas escritas en la prueba."""
        self.assertEqual(decidir_la_raiz(["nodo/a.py", "nodo2/b.py"]), "")
        self.assertEqual(decidir_la_raiz(["nodo", "nodo/a.py"]), "")


class PruebasDeT07(unittest.TestCase):

    def test_T07_un_zip_limpio_no_da_ningun_hallazgo(self):
        """Normas: N06. Datos: rutas escritas en la prueba (MZ01)."""
        self.assertEqual(hallazgos_del_zip(zip_de(["nodo/", "nodo/a.py", "nodo/sub/b.py"])), [])

    def test_T07_cada_ruta_que_se_sale_es_grave_con_su_motivo(self):
        """Normas: N06. Datos: rutas escritas en la prueba (MZ06)."""
        casos = {"/etc/a.py": "absoluta", "n/../../a.py": "con ..", "n\\a.py": "con barra invertida", "C:evil.py": "con letra de unidad",
                 "n/a\x00.py": "con caracteres de control", "n/a\x1b.py": "con caracteres de control", "n/a\x7f.py": "con caracteres de control"}
        for ruta, motivo in casos.items():
            with self.subTest(ruta=ruta):
                hallazgos = [h for h in hallazgos_del_zip(zip_de(["n/__init__.py", ruta])) if "ruta" in h.rasgos]
                self.assertEqual([(h.gravedad, motivo in h.que_es) for h in hallazgos], [("grave", True)])
        h = uno(zip_de(["n/a.py", "/x", "/y", "/z"]), "ruta")
        self.assertEqual((h.cuantas_veces, len(h.evidencias)), (3, 3))

    def test_T07_un_nombre_normal_con_acentos_o_con_dos_puntos_en_medio_no_se_sale(self):
        """Normas: N06. Datos: rutas escritas en la prueba."""
        self.assertEqual([h for h in hallazgos_del_zip(zip_de(["n/ñandú.py", "n/a..b.py", "n/a:b.py", "n/..a/b.py"])) if "ruta" in h.rasgos], [])

    def test_T07_un_enlace_es_reparo_y_grave_si_apunta_fuera(self):
        """Normas: N06. Datos: enlaces escritos en la prueba (MZ07)."""
        def enlace(destino, ruta="n/e"):
            return zip_de(["n/a.py", ruta], **{ruta: {"es_enlace": True, "destino_del_enlace": destino}})
        for destino, gravedad in (("a.py", "reparo"), ("sub/../a.py", "reparo"), ("../fuera", "grave"), ("/etc/passwd", "grave"),
                                  ("../n/a.py", "reparo"), ("../../x", "grave"), ("C:/x", "grave"), ("..\\x", "grave")):
            with self.subTest(destino=destino):
                self.assertEqual(uno(enlace(destino), "enlace").gravedad, gravedad)
        self.assertEqual(uno(enlace("sub/a", ruta="n/sub/e"), "enlace").gravedad, "reparo")
        self.assertEqual(uno(enlace(None), "enlace").gravedad, "reparo")
        sin_carpeta = ZipLeido(raiz="", ficheros=[FicheroDelZip(ruta="e", es_enlace=True, destino_del_enlace="sub/x"),
                                                   FicheroDelZip(ruta="f", es_enlace=True, destino_del_enlace="../x")])
        self.assertEqual(sorted(h.gravedad for h in hallazgos_del_zip(sin_carpeta) if "enlace" in h.rasgos), ["grave", "reparo"])
        fuera_de_la_raiz = zip_de(["n/a.py", "n/e"], **{"n/e": {"es_enlace": True, "destino_del_enlace": "../otra/a.py"}})
        self.assertEqual(uno(fuera_de_la_raiz, "enlace").gravedad, "grave")
        self.assertIn("n/e -> ../fuera", uno(enlace("../fuera"), "enlace").evidencias[0])

    def test_T07_dos_entradas_con_el_mismo_nombre_son_graves_y_solo_se_dicen_una_vez(self):
        """Normas: N06. Datos: rutas escritas en la prueba (MZ08)."""
        h = uno(zip_de(["n/a.py", "n/a.py", "n/a.py", "n/b.py", "n/b.py", "n/c.py"]), "repetido")
        self.assertEqual((h.gravedad, h.cuantas_veces, len(h.evidencias)), ("grave", 2, 2))

    def test_T07_dos_nombres_que_solo_cambian_en_mayusculas_son_reparo(self):
        """Normas: N06. Datos: rutas escritas en la prueba (MZ08)."""
        h = uno(zip_de(["n/A.py", "n/a.py", "n/b.py"]), "mayusculas")
        self.assertEqual((h.gravedad, h.cuantas_veces), ("reparo", 2))
        self.assertEqual([h for h in hallazgos_del_zip(zip_de(["n/A.py", "n/A.py"])) if "mayusculas" in h.rasgos], [])

    def test_T07_un_fichero_cifrado_se_dice_y_un_fichero_no_leido_con_su_causa(self):
        """Normas: N06. Datos: ficheros escritos en la prueba (MZ09)."""
        z = zip_de(["n/a.py", "n/b.py", "n/c.py"], **{"n/a.py": {"cifrado": True, "motivo_de_no_leido": "cifrado"},
                                                      "n/b.py": {"motivo_de_no_leido": "suma de comprobación que no cuadra"}})
        self.assertEqual((uno(z, "cifrado").gravedad, uno(z, "cifrado").cuantas_veces), ("reparo", 1))
        h = uno(z, "no_leido")
        self.assertEqual((h.gravedad, h.cuantas_veces, h.evidencias), ("reparo", 1, ["'n/b.py: suma de comprobación que no cuadra'"]))

    def test_T07_una_bomba_es_reparo_y_grave_si_su_nombre_es_de_codigo(self):
        """Normas: N06. Datos: tamaños escritos en la prueba (MZ10)."""
        pasa = RATIO_MAXIMO_DE_COMPRESION * 10 + 1
        justo = RATIO_MAXIMO_DE_COMPRESION * 10
        z = zip_de(["n/a.py", "n/b.bin", "n/c.png", "n/d.json"], **{
            "n/a.py": {"tamano_declarado": pasa, "tamano_comprimido": 10}, "n/b.bin": {"tamano_declarado": pasa, "tamano_comprimido": 10},
            "n/c.png": {"tamano_declarado": justo, "tamano_comprimido": 10}, "n/d.json": {"tamano_declarado": 5, "tamano_comprimido": 5}})
        gravedades = {h.gravedad: h.evidencias for h in hallazgos_del_zip(z) if "bomba" in h.rasgos}
        self.assertEqual(sorted(gravedades), ["grave", "reparo"])
        self.assertIn("n/a.py", gravedades["grave"][0])
        self.assertIn("n/b.bin", gravedades["reparo"][0])

    def test_T07_un_total_declarado_enorme_es_reparo_y_justo_en_el_tope_no(self):
        """Normas: N06. Datos: tamaños escritos en la prueba (MZ10)."""
        def con_total(total):
            return zip_de(["n/a.bin"], **{"n/a.bin": {"tamano_declarado": total, "tamano_comprimido": total}})
        self.assertEqual([h.gravedad for h in hallazgos_del_zip(con_total(TAMANO_DECLARADO_QUE_ALARMA + 1))], ["reparo"])
        self.assertEqual(hallazgos_del_zip(con_total(TAMANO_DECLARADO_QUE_ALARMA)), [])

    def test_T07_datos_antes_del_zip_y_entradas_sin_mirar(self):
        """Normas: N06. Datos: cuentas escritas en la prueba (MZ03, MZ14)."""
        z = zip_de(["n/a.py"])
        z.datos_antes_del_zip, z.entradas_sin_mirar = 4096, 7
        h = uno(z, "datos_antes")
        self.assertEqual((h.gravedad, "4096" in h.que_es), ("reparo", True))
        h = uno(z, "entradas")
        self.assertEqual((h.gravedad, h.cuantas_veces, str(MAXIMO_DE_ENTRADAS) in h.que_es), ("nota", 7, True))

    def test_T07_un_init_que_no_registra_nada_es_reparo_y_uno_que_si_registra_no(self):
        """Normas: N06. Datos: ficheros escritos en la prueba (MZ04)."""
        def con_init(texto):
            return ZipLeido(raiz="", ficheros=[FicheroDelZip(ruta="__init__.py", contenido=texto.encode())])
        self.assertEqual(uno(con_init("x = 1\n"), "sin_registro").gravedad, "reparo")
        self.assertEqual(hallazgos_del_zip(con_init("NODE_CLASS_MAPPINGS = {}\n")), [])
        self.assertEqual(hallazgos_del_zip(ZipLeido(raiz="", ficheros=[FicheroDelZip(ruta="a.py", contenido=b"x = 1\n")])), [])

    def test_T07_nada_de_esto_lanza_una_excepcion_con_un_zip_vacio(self):
        """Normas: N06. Datos: ninguno."""
        self.assertEqual(hallazgos_del_zip(ZipLeido()), [])


if __name__ == "__main__":
    unittest.main()
