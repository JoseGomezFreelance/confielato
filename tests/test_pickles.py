# SPDX-License-Identifier: GPL-3.0-or-later
"""T41 · `pickles.py` (N33): se examina con `pickletools.genops`, sin cargar nada.

Los ficheros de prueba los fabrican estas pruebas: a mano, byte a byte, y con el
módulo `pickle` solo para escribirlos (el programa nunca lo usa, T76)."""
import io
import lzma
import mmap
import os
import pickle
import struct
import tempfile
import tracemalloc
import unittest
import zipfile
import zlib
from typing import ClassVar
from unittest import mock

import _ruta  # noqa: F401
from confielato import pickles
from confielato.ajustes import MAXIMO_DE_ENTRADAS, MAXIMO_DE_PICKLES_SEGUIDOS, PROFUNDIDAD_MAXIMA_DE_PICKLE_ANIDADO, TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR
from confielato.pickles import examinar_pickle, hallazgos_de_pickle

NOMBRE = "pesos/modelo.ckpt"
SYSTEM = f"{os.name}.system"  # como escribe `pickle` el nombre de `os.system`: `posix.system` en Unix y `nt.system` en Windows
GLOBAL_A_OS_SYSTEM = b"cos\nsystem\n(S'echo hola'\ntR."  # protocolo 0: GLOBAL os system, la orden y REDUCE
GLOBAL_INOFENSIVO = b"ccollections\nOrderedDict\n)R."


def codigo_de_pickles():
    """El texto de `pickles.py`, para las pruebas que lo leen."""
    with open(pickles.__file__, encoding="utf-8") as fichero:
        return fichero.read()


def stack_global(modulo, nombre):
    """Protocolo 4: dos textos y STACK_GLOBAL (la forma que escribe `pickle` hoy)."""
    m, n = modulo.encode(), nombre.encode()
    return b"\x80\x04\x8c" + bytes([len(m)]) + m + b"\x94\x8c" + bytes([len(n)]) + n + b"\x94\x93)R."


def zip_de_torch(contenido, nombre="archive/data.pkl"):
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as z:
        z.writestr("archive/version", "3\n")
        z.writestr(nombre, contenido)
    return memoria.getvalue()


def gravedades(datos, nombre=NOMBRE):
    return [h.gravedad for h in hallazgos_de_pickle(examinar_pickle(datos, nombre))]


class PruebasDeT41(unittest.TestCase):

    def test_T41_un_global_a_os_system_es_grave(self):
        """Normas: N33. Datos: bytes escritos en la prueba (caso de MZ33)."""
        examen = examinar_pickle(GLOBAL_A_OS_SYSTEM, NOMBRE)
        self.assertEqual(examen.importaciones, ["os.system"])
        hallazgos = hallazgos_de_pickle(examen)
        self.assertEqual([(h.familia, h.gravedad, h.norma, h.fichero) for h in hallazgos], [("F9", "grave", "N33", NOMBRE)])
        for h in hallazgos:
            for texto in (h.que_es, h.por_que_importa, h.que_seria_normal, h.que_abrir):
                self.assertTrue(texto)
        self.assertIn("os.system", hallazgos[0].evidencias)

    def test_T41_un_pickle_sin_importaciones_prohibidas_es_nota(self):
        """Normas: N33. Datos: bytes escritos en la prueba (caso de MZ33)."""
        self.assertEqual(gravedades(GLOBAL_INOFENSIVO), ["nota"])
        self.assertEqual(gravedades(pickle.dumps({"a": 1}, protocol=4)), ["nota"])  # sin importaciones
        self.assertEqual(examinar_pickle(GLOBAL_INOFENSIVO, NOMBRE).importaciones, ["collections.OrderedDict"])

    def test_T41_un_fichero_mayor_que_el_tope_sale_como_no_examinado(self):
        """Normas: N33. Datos: la prueba baja el tope (como dice MZ33)."""
        datos = pickle.dumps("x" * 200, protocol=4)
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", len(datos) - 1):
            examen = examinar_pickle(datos, NOMBRE)
            hallazgos = hallazgos_de_pickle(examen)
        self.assertFalse(examen.examinado)
        self.assertEqual([h.gravedad for h in hallazgos], ["reparo"])
        self.assertIn("no examinado", hallazgos[0].que_es)
        self.assertIn("no_examinado", hallazgos[0].rasgos)

    def test_T41_justo_en_el_tope_se_examina_y_un_byte_mas_no(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", len(GLOBAL_A_OS_SYSTEM)):
            self.assertTrue(examinar_pickle(GLOBAL_A_OS_SYSTEM, NOMBRE).examinado)
            self.assertFalse(examinar_pickle(GLOBAL_A_OS_SYSTEM + b" ", NOMBRE).examinado)

    def test_T41_un_fichero_mal_formado_es_reparo_y_no_lanza(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        casos = {"cortado": b"cos\nsystem\n(S'echo", "sin sentido": b"\xff\xfe\x00 esto no es un pickle", "vacío": b"",
                 "sin su final": b"\x80\x04\x8c\x02os\x94"}
        for descripcion, datos in casos.items():
            with self.subTest(caso=descripcion):
                examen = examinar_pickle(datos, NOMBRE)
                self.assertTrue(examen.mal_formado)
                self.assertIn("reparo", [h.gravedad for h in hallazgos_de_pickle(examen)])

    def test_T41_mal_formado_despues_de_una_importacion_peligrosa_es_grave_y_ademas_reparo(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        self.assertEqual(sorted(gravedades(b"cos\nsystem\n(S'echo")), ["grave", "reparo"])

    def test_T41_no_carga_nada_ni_ejecuta_la_orden(self):
        """Normas: N33. Datos: un pickle que, cargado, crearía un fichero; se fabrica en la prueba."""
        with tempfile.TemporaryDirectory() as carpeta:
            marca = os.path.join(carpeta, "ejecutado")
            datos = b"cos\nsystem\n(S'touch " + marca.encode() + b"'\ntR."
            self.assertEqual(gravedades(datos), ["grave"])
            self.assertFalse(os.path.exists(marca))

    def test_T41_todas_las_formas_de_escribir_un_import_se_ven(self):
        """Normas: N33. Datos: pickles que escribe `pickle` en cada protocolo."""
        for protocolo in range(pickle.HIGHEST_PROTOCOL + 1):
            with self.subTest(protocolo=protocolo):
                datos = pickle.dumps(os.system, protocol=protocolo)
                examen = examinar_pickle(datos, NOMBRE)
                self.assertEqual(len(examen.importaciones), 1, examen)
                self.assertTrue(examen.importaciones[0].endswith(".system"), examen)
                self.assertEqual(gravedades(datos), ["grave"])

    def test_T41_un_nombre_repetido_se_lee_de_la_memoria_del_pickle(self):
        """Normas: N33. Datos: pickle con el módulo de `os.system` dos veces, la segunda sacada de la memoria."""
        datos = pickle.dumps([os.system, os.getcwd], protocol=4)
        self.assertIn(b"h", datos)  # BINGET: la segunda vez no repite el texto
        self.assertEqual(examinar_pickle(datos, NOMBRE).importaciones, [SYSTEM, f"{os.name}.getcwd"])

    def test_T41_cada_modulo_peligroso_y_cada_importacion_suelta_son_graves(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        peligrosos = [("subprocess", "Popen"), ("socket", "socket"), ("shutil", "rmtree"), ("ctypes", "CDLL"),
                      ("sys", "exit"), ("posix", "system"), ("nt", "system"), ("builtins", "eval"),
                      ("builtins", "exec"), ("builtins", "__import__")]
        for modulo, nombre in peligrosos:
            with self.subTest(importacion=f"{modulo}.{nombre}"):
                self.assertEqual(gravedades(stack_global(modulo, nombre)), ["grave"])
        for modulo, nombre in (("builtins", "len"), ("numpy", "ndarray"), ("torch._utils", "_rebuild_tensor_v2"),
                               ("osmosis", "x"), ("subprocesses", "x")):
            with self.subTest(importacion=f"{modulo}.{nombre}"):
                self.assertEqual(gravedades(stack_global(modulo, nombre)), ["nota"])

    def test_T41_un_stack_global_sin_dos_textos_antes_es_reparo(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        examen = examinar_pickle(b"\x80\x04\x93.", NOMBRE)
        self.assertEqual(examen.sin_resolver, 1)
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["reparo"])

    def test_T41_un_pt_de_torch_es_un_zip_y_se_examina_su_pickle(self):
        """Normas: N33. Datos: zips fabricados en la prueba, como los de `torch.save`."""
        self.assertEqual(gravedades(zip_de_torch(GLOBAL_A_OS_SYSTEM), "pesos/m.pt"), ["grave"])
        self.assertEqual(gravedades(zip_de_torch(GLOBAL_INOFENSIVO), "pesos/m.pt"), ["nota"])
        otro = zip_de_torch(GLOBAL_A_OS_SYSTEM, "archive/version.txt")  # lo que no es un pickle no se mira
        self.assertEqual(examinar_pickle(otro, "pesos/m.pt").importaciones, [])

    def test_T41_un_miembro_de_un_zip_mayor_que_el_tope_sale_como_no_examinado_entero(self):
        """Normas: N33. Datos: zip fabricado en la prueba; la prueba baja el tope."""
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", len(GLOBAL_A_OS_SYSTEM) - 1):
            examen = examinar_pickle(zip_de_torch(GLOBAL_A_OS_SYSTEM * 2), "pesos/m.pt")
        self.assertFalse(examen.examinado)
        self.assertEqual(examen.importaciones, ["os.system"])  # su principio sí se miró

    def test_T41_un_miembro_de_un_zip_grande_por_dentro_y_pequeno_por_fuera_no_se_examina_y_justo_en_el_tope_si(self):
        """Normas: N33. Datos: zips que comprimen mucho, fabricados en la prueba; la prueba baja el tope."""
        def zip_comprimido(contenido):
            memoria = io.BytesIO()
            with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("archive/data.pkl", contenido)
            return memoria.getvalue()
        cabeza = b"cos\nsystem\n)R"
        tope = 2000
        justo = cabeza + b"N" * (tope - len(cabeza) - 1) + b"."
        grande = cabeza + b"N" * tope + b"."
        self.assertEqual(len(justo), tope)
        self.assertLess(len(zip_comprimido(grande)), tope)  # el zip entero cabe, su miembro no
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", tope):
            en_el_tope = examinar_pickle(zip_comprimido(justo), "pesos/m.pt")
            pasado = examinar_pickle(zip_comprimido(grande), "pesos/m.pt")
        self.assertEqual((en_el_tope.examinado, en_el_tope.importaciones), (True, ["os.system"]))
        self.assertEqual((pasado.examinado, pasado.importaciones), (False, ["os.system"]))  # su principio sí se miró

    def test_T41_lo_que_pasa_del_tope_se_examina_hasta_el_tope_y_se_dice(self):
        """Normas: N33. Datos: bytes escritos en la prueba; la prueba baja el tope."""
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", len(GLOBAL_A_OS_SYSTEM) - 1):
            examen = examinar_pickle(GLOBAL_A_OS_SYSTEM, NOMBRE)
            self.assertEqual((examen.examinado, examen.importaciones, examen.mal_formado), (False, ["os.system"], False))
            self.assertEqual(sorted(h.gravedad for h in hallazgos_de_pickle(examen)), ["grave", "reparo"])

    def test_T41_un_pickle_leido_solo_hasta_el_tope_se_marca_cortado_con_el_tamano_declarado(self):
        """Normas: N33. Datos: bytes escritos en la prueba. Lo que `disco` entrega de un pickle mayor que el tope es solo su principio,
        así que el tamaño real lo trae el zip (`tamano_declarado`): sin él, el corte pasaría por un pickle entero."""
        principio = GLOBAL_A_OS_SYSTEM
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", len(principio)):
            sin_decir = examinar_pickle(principio, NOMBRE)
            self.assertTrue(sin_decir.examinado)
            diciendolo = examinar_pickle(principio, NOMBRE, tamano_declarado=len(principio) * 3)
            self.assertFalse(diciendolo.examinado)
            self.assertIn(str(len(principio) * 3), diciendolo.motivo_del_tope)
            self.assertIn("reparo", [h.gravedad for h in hallazgos_de_pickle(diciendolo)])

    def test_T41_lo_que_hay_despues_del_tope_no_se_mira_pero_se_dice(self):
        """Normas: N33. Datos: bytes escritos en la prueba; la prueba baja el tope."""
        datos = b"N" * 100 + GLOBAL_A_OS_SYSTEM  # cien `None` y, al fondo, la orden
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 50):
            examen = examinar_pickle(datos, NOMBRE)
            hallazgos = hallazgos_de_pickle(examen)
        self.assertEqual((examen.examinado, examen.importaciones, examen.mal_formado), (False, [], False))
        self.assertEqual([h.gravedad for h in hallazgos], ["reparo"])
        self.assertIn("50", hallazgos[0].que_es)  # hasta dónde se miró

    def test_T41_el_relleno_detras_del_ataque_no_lo_esconde(self):
        """Normas: N33. Datos: la orden y relleno, fabricados en la prueba; la prueba baja el tope."""
        datos = GLOBAL_A_OS_SYSTEM + b"\x00" * 5000
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 1000):
            self.assertEqual(sorted(gravedades(datos)), ["grave", "reparo"])  # la orden y un solo reparo, el del tope

    def test_T41_la_memoria_se_lee_por_su_indice_aunque_no_sea_el_siguiente(self):
        """Normas: N33. Datos: bytes escritos en la prueba: `BINPUT 5`, y más tarde `BINGET 5`."""
        datos = (b"\x80\x04\x8c\x02os" + b"q\x05" + b"\x8c\x06system" + b"q\x06" + b"\x93"
                 + b"h\x05" + b"\x8c\x04path" + b"\x93.")
        examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual((examen.importaciones, examen.sin_resolver), (["os.system", "os.path"], 0))

    def test_T41_un_zip_roto_es_reparo(self):
        """Normas: N33. Datos: zip fabricado y roto en la prueba."""
        roto = zip_de_torch(GLOBAL_INOFENSIVO)[:-30]
        self.assertEqual(gravedades(roto, "pesos/m.pt"), ["reparo"])

    def test_T41_las_evidencias_no_pasan_del_maximo_ni_repiten(self):
        """Normas: N33. Datos: un pickle con muchas importaciones, fabricado en la prueba."""
        cuerpo = b"".join(b"cos\nsystem\n)R" if i % 2 else b"csubprocess\nrun\n)R" for i in range(40)) + b"."
        examen = examinar_pickle(cuerpo, NOMBRE)
        evidencias = hallazgos_de_pickle(examen)[0].evidencias
        self.assertEqual(sorted(evidencias), ["os.system", "subprocess.run"])

    def test_T41_el_programa_no_usa_el_modulo_que_carga_pickles(self):
        """Normas: N33. Datos: el código de `pickles.py`."""
        texto = codigo_de_pickles()
        for peligro in ("import pickle\n", "from pickle", "pickle.load", "marshal"):
            self.assertNotIn(peligro, texto.replace("pickletools", ""))


def sin_cierre_de_zip():
    memoria = io.BytesIO()
    zipfile.ZipFile(memoria, "w").close()
    return memoria.getvalue()  # un zip vacío y válido


def texto_de(hallazgos):
    return " ".join(f"{h.que_es} {h.por_que_importa} {h.que_seria_normal} {h.que_abrir}" for h in hallazgos)


class PruebasDeLoQueEscondeUnPickle(unittest.TestCase):
    """La pila de verdad, los módulos que cargan código, un pickle delante de un zip y lo que hay tras el final."""

    # --- 1. la pila de verdad
    def test_T41_un_texto_senuelo_sacado_con_POP_no_engana_al_stack_global(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        datos = b"\x80\x04\x8c\x02os\x8c\x06system\x8c\x01x" + b"0" + b"\x93" + b"\x8c\x04echo\x85R."
        examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual((examen.importaciones, examen.sin_resolver), (["os.system"], 0))
        self.assertEqual(gravedades(datos), ["grave"])

    def test_T41_un_grupo_sacado_con_POP_MARK_tampoco(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        datos = b"\x80\x04\x8c\x02os\x8c\x06system" + b"(" + b"\x8c\x01x\x8c\x01y" + b"1" + b"\x93."
        self.assertEqual(examinar_pickle(datos, NOMBRE).importaciones, ["os.system"])

    def test_T41_un_pop_sobre_una_marca_la_quita_y_una_tupla_ocupa_un_solo_sitio(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        con_marca = b"\x80\x04\x8c\x02os\x8c\x06system" + b"(" + b"0" + b"\x93."
        con_tupla = b"\x80\x04\x8c\x02os\x8c\x06system\x8c\x01x\x85" + b"0" + b"\x93."
        for descripcion, datos in (("marca", con_marca), ("tupla", con_tupla)):
            with self.subTest(caso=descripcion):
                self.assertEqual(examinar_pickle(datos, NOMBRE).importaciones, ["os.system"])

    def test_T41_sin_pop_el_stack_global_lee_lo_que_de_verdad_hay_arriba(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        self.assertEqual(examinar_pickle(b"\x80\x04\x8c\x02os\x8c\x06system\x8c\x01x\x93.", NOMBRE).importaciones, ["system.x"])

    def test_T41_el_resultado_de_un_reduce_no_es_un_texto(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        datos = b"\x80\x04\x8c\x01a\x8c\x01b" + b"cbuiltins\nlen\n" + b")R" + b"\x93."  # a, b, len(), y STACK_GLOBAL
        examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual((examen.importaciones, examen.sin_resolver), (["builtins.len"], 1))
        self.assertEqual(sorted(h.gravedad for h in hallazgos_de_pickle(examen)), ["reparo"])

    def test_T41_un_dup_repite_lo_de_arriba_y_el_texto_repetido_se_lee(self):
        """Normas: N33. Datos: bytes escritos en la prueba: `os`, `system`, `DUP`, `POP`, `STACK_GLOBAL`."""
        datos = b"\x80\x04\x8c\x02os\x8c\x06system" + b"2" + b"0" + b"\x93."
        self.assertEqual(examinar_pickle(datos, NOMBRE).importaciones, ["os.system"])
        # y sin el POP, lo de arriba son dos `system`: el módulo es `system`
        self.assertEqual(examinar_pickle(b"\x80\x04\x8c\x02os\x8c\x06system" + b"2" + b"\x93.", NOMBRE).importaciones, ["system.system"])

    def test_T41_los_pickles_de_verdad_no_dan_falsos_avisos(self):
        """Normas: N33. Datos: objetos de la biblioteca estándar, pickleados en la prueba en cada protocolo."""
        import collections
        import datetime
        import decimal
        objetos = [{"a": [1, 2, (3, "x")], "b": {1, 2}}, list(range(3000)), {i: str(i) for i in range(3000)},
                   frozenset({1, 2}), bytearray(b"ab"), collections.OrderedDict(a=1), datetime.datetime(2026, 1, 2),
                   decimal.Decimal("1.5"), [[[]]] * 3, ("x", None, True, 2 ** 70, 1.5)]
        for protocolo in range(pickle.HIGHEST_PROTOCOL + 1):
            for objeto in objetos:
                with self.subTest(protocolo=protocolo, objeto=repr(objeto)[:40]):
                    examen = examinar_pickle(pickle.dumps(objeto, protocol=protocolo), NOMBRE)
                    self.assertEqual((examen.mal_formado, examen.sin_resolver, examen.bytes_tras_el_final), (False, 0, 0))
                    self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["nota"])

    # --- 2. más puertas
    def test_T41_importlib_entero_y_builtins_getattr_son_graves(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        for modulo, nombre in (("importlib", "import_module"), ("importlib.util", "spec_from_file_location"),
                               ("importlib.machinery", "SourceFileLoader"), ("importlib", "reload"),
                               ("builtins", "getattr")):
            with self.subTest(importacion=f"{modulo}.{nombre}"):
                self.assertEqual(gravedades(stack_global(modulo, nombre)), ["grave"])
        for modulo, nombre in (("importlib_resources", "files"), ("builtins", "getattribute"), ("builtins", "set")):
            with self.subTest(importacion=f"{modulo}.{nombre}"):
                self.assertEqual(gravedades(stack_global(modulo, nombre)), ["nota"])

    # --- 3. el zip con un pickle delante
    def test_T41_un_zip_pegado_detras_de_un_pickle_peligroso_no_lo_esconde(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        datos = GLOBAL_A_OS_SYSTEM + sin_cierre_de_zip()
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(datos)))  # el engaño: `is_zipfile` dice que sí
        examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual(examen.importaciones, ["os.system"])
        self.assertEqual(examen.bytes_tras_el_final, 0)  # el zip pegado no es «lo de detrás»: es un zip, y se abre
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["grave"])

    def test_T41_un_pickle_limpio_delante_de_un_zip_con_un_pickle_peligroso_dentro_es_grave(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        datos = GLOBAL_INOFENSIVO + zip_de_torch(GLOBAL_A_OS_SYSTEM)
        examen = examinar_pickle(datos, NOMBRE)
        self.assertIn("os.system", examen.importaciones)
        self.assertIn("grave", [h.gravedad for h in hallazgos_de_pickle(examen)])

    def test_T41_delante_de_un_zip_no_hace_falta_que_haya_un_pickle_para_que_se_diga(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        examen = examinar_pickle(b"MZ esto no es un pickle" + sin_cierre_de_zip(), NOMBRE)
        self.assertTrue(examen.mal_formado)
        self.assertIn("reparo", [h.gravedad for h in hallazgos_de_pickle(examen)])

    def test_T41_un_zip_que_empieza_por_su_firma_sigue_siendo_un_zip_y_no_da_aviso_de_prefijo(self):
        """Normas: N33. Datos: zip fabricado en la prueba."""
        examen = examinar_pickle(zip_de_torch(GLOBAL_INOFENSIVO), "pesos/m.pt")
        self.assertEqual((examen.mal_formado, examen.bytes_tras_el_final), (False, 0))
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["nota"])

    # --- 5. bytes tras el final
    def test_T41_lo_que_hay_despues_del_stop_es_un_reparo_bytes_tras_el_final(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        examen = examinar_pickle(GLOBAL_INOFENSIVO + b"extra", NOMBRE)
        self.assertEqual(examen.bytes_tras_el_final, 5)
        hallazgos = hallazgos_de_pickle(examen)
        self.assertEqual([h.gravedad for h in hallazgos], ["reparo"])
        self.assertIn("bytes tras el final", hallazgos[0].que_es)
        self.assertIn("bytes_tras_el_final", hallazgos[0].rasgos)

    def test_T41_justo_en_el_stop_no_hay_aviso_y_con_algo_peligroso_delante_es_grave_y_reparo(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        self.assertEqual(examinar_pickle(GLOBAL_INOFENSIVO, NOMBRE).bytes_tras_el_final, 0)
        self.assertEqual(sorted(gravedades(GLOBAL_A_OS_SYSTEM + b"\n")), ["grave", "reparo"])

    def test_T41_lo_de_detras_del_stop_se_examina_si_es_otro_pickle(self):
        """Normas: N33. Datos: bytes escritos en la prueba: dos pickles seguidos."""
        examen = examinar_pickle(GLOBAL_INOFENSIVO + GLOBAL_A_OS_SYSTEM, NOMBRE)
        self.assertEqual(examen.importaciones, ["collections.OrderedDict", "os.system"])  # el segundo también se lee
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["grave"])

    # --- 6. la redacción
    def test_T41_el_informe_no_afirma_mas_de_lo_que_se_ha_examinado(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        casos = [GLOBAL_INOFENSIVO, pickle.dumps({"a": 1}), GLOBAL_A_OS_SYSTEM, b"cos\nsystem\n(S'echo", GLOBAL_INOFENSIVO + b"x",
                 b"\x80\x04\x93.", zip_de_torch(GLOBAL_INOFENSIVO)]
        for datos in casos:
            with self.subTest(datos=datos[:20]):
                texto = texto_de(hallazgos_de_pickle(examinar_pickle(datos, NOMBRE))).lower()
                for palabra in ("inofensiv", "seguro", "limpio", "sin riesgo"):
                    self.assertNotIn(palabra, texto)
        limpio = hallazgos_de_pickle(examinar_pickle(GLOBAL_INOFENSIVO, NOMBRE))[0]
        self.assertIn("no se han hallado", limpio.que_es)
        self.assertIn("no prueba", limpio.por_que_importa)
        self.assertIn("lista", limpio.por_que_importa)  # dice por qué: solo ve lo que la lista conoce

    # --- 7. las excepciones concretas
    def test_T41_ningun_except_es_generico_y_cada_uno_lleva_su_razon_escrita(self):
        """Normas: N33. Datos: el código de `pickles.py`."""
        lineas = codigo_de_pickles().splitlines()
        excepciones = [i for i, linea in enumerate(lineas) if linea.strip().startswith("except")]
        self.assertGreater(len(excepciones), 0)
        for i in excepciones:
            with self.subTest(linea=i + 1):
                self.assertNotRegex(lineas[i], r"except\s*(Exception|BaseException)?\s*(as \w+)?:")
                self.assertTrue(lineas[i + 1].strip().startswith("#"), f"falta la razón bajo la línea {i + 1}")

    def test_T41_cada_fallo_conocido_de_un_zip_se_dice_y_uno_desconocido_no_se_traga(self):
        """Normas: N33. Datos: zip fabricado en la prueba; los fallos los simula la prueba."""
        datos = zip_de_torch(GLOBAL_INOFENSIVO)
        for fallo in (zipfile.BadZipFile("roto"), RuntimeError("cifrado"), NotImplementedError("compresión rara"),
                      zlib.error("datos"), EOFError("corto"), OSError("bz2"), lzma.LZMAError("xz")):
            with self.subTest(fallo=type(fallo).__name__), mock.patch.object(zipfile.ZipFile, "open", side_effect=fallo):
                examen = examinar_pickle(datos, "pesos/m.pt")
                self.assertTrue(examen.mal_formado)
                self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["reparo"])
        with mock.patch.object(zipfile.ZipFile, "open", side_effect=KeyError("inesperado")), self.assertRaises(KeyError):
            examinar_pickle(datos, "pesos/m.pt")

    def test_T41_el_tope_se_reparte_entre_los_miembros_de_un_zip_y_cada_corte_se_dice(self):
        """Normas: N33. Datos: zips fabricados en la prueba; la prueba baja el tope."""
        largo = len(GLOBAL_A_OS_SYSTEM)
        memoria = io.BytesIO()
        with zipfile.ZipFile(memoria, "w") as z:
            z.writestr("a/data.pkl", GLOBAL_A_OS_SYSTEM)
            z.writestr("b/data.pkl", GLOBAL_A_OS_SYSTEM)
        datos = memoria.getvalue()
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", largo + largo // 2):
            examen = examinar_pickle(datos, "pesos/m.pt")  # cada uno cabe solo, los dos juntos no
        self.assertFalse(examen.examinado)
        self.assertIn("b/data.pkl", examen.motivo_del_tope)
        self.assertNotIn("a/data.pkl", examen.motivo_del_tope)
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", largo // 2):
            examen = examinar_pickle(datos, "pesos/m.pt")  # no cabe ni el primero: se dicen los dos
        self.assertIn("a/data.pkl", examen.motivo_del_tope)
        self.assertIn("b/data.pkl", examen.motivo_del_tope)

    def test_T41_los_bytes_tras_el_final_de_cada_miembro_se_suman(self):
        """Normas: N33. Datos: zip fabricado en la prueba con dos pickles y tres bytes de sobra en cada uno."""
        memoria = io.BytesIO()
        with zipfile.ZipFile(memoria, "w") as z:
            z.writestr("a/data.pkl", GLOBAL_A_OS_SYSTEM + b"xyz")
            z.writestr("b/data.pkl", GLOBAL_A_OS_SYSTEM + b"xyz")
        self.assertEqual(examinar_pickle(memoria.getvalue(), "pesos/m.pt").bytes_tras_el_final, 6)

    def test_T41_un_zip_que_no_se_abre_es_reparo_aunque_falle_al_listar(self):
        """Normas: N33. Datos: zip fabricado en la prueba; el fallo lo simula la prueba."""
        with mock.patch.object(zipfile.ZipFile, "infolist", side_effect=zipfile.BadZipFile("directorio")):
            examen = examinar_pickle(zip_de_torch(GLOBAL_INOFENSIVO), "pesos/m.pt")
        self.assertTrue(examen.mal_formado)
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["reparo"])

    def test_T41_un_pop_tras_un_appends_deja_la_pila_como_estaba(self):
        """Normas: N33. Datos: bytes escritos en la prueba: `os`, lista vacía, `MARK`, `APPENDS`, `POP`, `system`."""
        datos = b"\x8c\x02os" + b"]" + b"(" + b"e" + b"0" + b"\x8c\x06system" + b"\x93."
        self.assertEqual(examinar_pickle(datos, NOMBRE).importaciones, ["os.system"])

    def test_T41_cada_aviso_lleva_su_rasgo(self):
        """Normas: N33. Datos: bytes y zips fabricados en la prueba."""
        def rasgos(datos):
            return sorted({r for h in hallazgos_de_pickle(examinar_pickle(datos, NOMBRE)) for r in h.rasgos})
        self.assertEqual(rasgos(GLOBAL_INOFENSIVO), ["de_pickle", "sin_prohibidas"])
        self.assertEqual(rasgos(b"ccollections\nOrdered"), ["de_pickle", "mal_formado"])
        self.assertEqual(rasgos(GLOBAL_INOFENSIVO + b"x"), ["bytes_tras_el_final", "de_pickle"])
        self.assertEqual(rasgos(GLOBAL_A_OS_SYSTEM), ["de_pickle", "peligroso"])
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 8):
            self.assertEqual(rasgos(GLOBAL_INOFENSIVO), ["de_pickle", "no_examinado"])


class Peligro:
    """Lo que `pickle` guarda como una llamada a `os.system` (protocolo 2: un `GLOBAL` a SYSTEM)."""
    def __reduce__(self):
        return os.system, ("echo hola",)


class PeligroLargo:
    """Como `Peligro`, con una orden larga: así el pickle de dentro pesa más que lo que lo rodea."""
    def __reduce__(self):
        return os.system, ("echo " + "x" * 200,)


class Cargador:
    """Lo que `pickle` guarda como una llamada a `pickle.loads(interior)`."""
    def __init__(self, interior):
        self.interior = interior

    def __reduce__(self):
        return pickle.loads, (self.interior,)


def envuelto(veces, interior, protocolo=4):
    """`interior` metido `veces` veces dentro de una llamada a `pickle.loads` (cada vuelta, un nivel más hondo)."""
    for _ in range(veces):
        interior = pickle.dumps(Cargador(interior), protocol=protocolo)
    return interior


NUMERO_MAGICO_DE_TORCH = 0x1950a86a20f9469cfc6c
TENSORES_EN_CRUDO = bytes(range(256)) * 8  # lo que `torch` escribe detrás de sus pickles: no es un pickle


def torch_antiguo(objeto, detras=TENSORES_EN_CRUDO):
    """El formato de `torch.save` anterior al zip: cinco pickles seguidos y detrás los tensores en crudo."""
    salida = io.BytesIO()
    for pieza in (NUMERO_MAGICO_DE_TORCH, 1001, {"protocol_version": 1001, "little_endian": True}, objeto, ["0"]):
        pickle.dump(pieza, salida, protocol=2)
    return salida.getvalue() + detras


class PruebasDeVariosPickles(unittest.TestCase):
    """Dónde empieza el zip, un pickle dentro de otro y varios pickles seguidos."""

    # --- 1. dónde empieza el zip
    def test_T41_un_prefijo_que_empieza_por_PK_se_examina(self):
        """Normas: N33. Datos: bytes escritos en la prueba: `PK\\n` es `PERSID`, un pickle válido."""
        datos = b"PK\n" + GLOBAL_A_OS_SYSTEM + zip_de_torch(GLOBAL_INOFENSIVO)
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(datos)))
        examen = examinar_pickle(datos, NOMBRE)
        self.assertIn("os.system", examen.importaciones)
        self.assertIn("grave", [h.gravedad for h in hallazgos_de_pickle(examen)])

    def test_T41_un_prefijo_con_la_firma_entera_de_un_zip_tampoco_engana(self):
        """Normas: N33. Datos: bytes escritos en la prueba: `PK\\x03\\x04` delante de algo que no es un zip."""
        datos = b"PK\x03\x04\n" + GLOBAL_A_OS_SYSTEM + zip_de_torch(GLOBAL_INOFENSIVO)
        self.assertIn("os.system", examinar_pickle(datos, NOMBRE).importaciones)

    def test_T41_un_PK_suelto_en_un_prefijo_que_no_es_un_zip_no_cambia_nada(self):
        """Normas: N33. Datos: bytes escritos en la prueba: `PK` dentro de un texto y de un `bytes`."""
        delante = pickle.dumps({"firma": "PK", "cabecera": b"PK\x03\x04 y mas"}, protocol=4)
        for datos in (delante, delante + zip_de_torch(GLOBAL_INOFENSIVO), b"PK\n" + GLOBAL_INOFENSIVO):
            with self.subTest(datos=datos[:12]):
                examen = examinar_pickle(datos, NOMBRE)
                self.assertEqual((examen.mal_formado, examen.bytes_tras_el_final, examen.sin_resolver), (False, 0, 0))
                self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["nota"])

    def test_T41_el_zip_empieza_donde_lo_dice_su_directorio_y_no_donde_pone_PK(self):
        """Normas: N33. Datos: zips fabricados en la prueba, con la falsa firma dentro del prefijo."""
        falso = b"\x80\x04\x95" + b"PK\x03\x04" * 3  # un prefijo que parece lleno de cabeceras de zip
        for zip_ in (zip_de_torch(GLOBAL_INOFENSIVO), sin_cierre_de_zip()):
            with self.subTest(vacio=zip_ == sin_cierre_de_zip()):
                examen = examinar_pickle(GLOBAL_A_OS_SYSTEM + b"PK\x03\x04" + zip_, NOMBRE)
                self.assertTrue(examen.mal_formado or examen.bytes_tras_el_final)  # los cuatro bytes sueltos se dicen
                self.assertIn("os.system", examen.importaciones)
        examen = examinar_pickle(falso + zip_de_torch(GLOBAL_INOFENSIVO), NOMBRE)
        self.assertTrue(examen.mal_formado or examen.bytes_tras_el_final)

    def test_T41_un_zip_vacio_con_un_pickle_peligroso_delante_es_grave(self):
        """Normas: N33. Datos: bytes escritos en la prueba: un zip sin miembros."""
        datos = b"PK\n" + GLOBAL_A_OS_SYSTEM + sin_cierre_de_zip()
        self.assertIn("grave", [h.gravedad for h in hallazgos_de_pickle(examinar_pickle(datos, NOMBRE))])

    # --- 2. el pickle dentro del pickle
    def test_T41_el_pickle_de_dentro_de_un_pickle_loads_se_examina(self):
        """Normas: N33. Datos: `pickle.dumps` de una llamada a `pickle.loads` sobre un pickle peligroso."""
        dentro = pickle.dumps(Peligro(), protocol=2)
        for protocolo in (2, 3, 4, 5):
            with self.subTest(protocolo=protocolo):
                examen = examinar_pickle(envuelto(1, dentro, protocolo), NOMBRE)
                self.assertIn(SYSTEM, examen.importaciones)
                self.assertIn("grave", [h.gravedad for h in hallazgos_de_pickle(examen)])

    def test_T41_el_pickle_de_dentro_se_ve_tambien_si_los_bytes_vienen_de_la_memoria(self):
        """Normas: N33. Datos: `pickle.dumps` de dos llamadas a `loads` con el mismo `bytes` (el segundo sale de la memoria)."""
        dentro = pickle.dumps(Peligro(), protocol=2)
        datos = pickle.dumps([Cargador(dentro), Cargador(dentro)], protocol=4)
        self.assertEqual(examinar_pickle(datos, NOMBRE).importaciones.count(SYSTEM), 2)

    def test_T41_un_pickle_que_no_se_lee_como_pickle_dentro_de_loads_es_reparo(self):
        """Normas: N33. Datos: `pickle.dumps` con un interior que no es un pickle."""
        examen = examinar_pickle(envuelto(1, b"esto no es un pickle"), NOMBRE)
        self.assertTrue(examen.mal_formado)
        # `pickle.loads` está prohibido entero: grave, y además el reparo de lo que no se leyó.
        self.assertEqual(sorted(h.gravedad for h in hallazgos_de_pickle(examen)), ["grave", "reparo"])

    def test_T41_un_loads_cuyo_argumento_no_se_puede_leer_es_reparo(self):
        """Normas: N33. Datos: bytes escritos en la prueba: `loads` llamado con el resultado de otra llamada."""
        datos = (b"\x80\x04\x8c\x07_pickle\x8c\x05loads\x93"  # _pickle.loads
                 + b"\x8c\x02os\x8c\x06getcwd\x93)R"  # su argumento es el resultado de os.getcwd()
                 + b"\x85R.")
        examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual(examen.sin_resolver, 1)
        self.assertIn("reparo", [h.gravedad for h in hallazgos_de_pickle(examen)])

    def test_T41_unos_bytes_guardados_que_nadie_carga_no_se_examinan(self):
        """Normas: N33. Datos: un pickle con un `bytes` que parece un ataque, pero que solo es un dato."""
        datos = pickle.dumps({"dato": pickle.dumps(Peligro(), protocol=2)}, protocol=4)
        examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual(examen.importaciones, [])
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["nota"])

    def test_T41_el_limite_de_anidamiento_justo_se_examina_y_uno_mas_se_avisa(self):
        """Normas: N33. Datos: pickles envueltos `PROFUNDIDAD_MAXIMA_DE_PICKLE_ANIDADO` veces y una vez más."""
        dentro = pickle.dumps(Peligro(), protocol=2)
        justo = examinar_pickle(envuelto(PROFUNDIDAD_MAXIMA_DE_PICKLE_ANIDADO, dentro), NOMBRE)
        self.assertIn(SYSTEM, justo.importaciones)
        self.assertEqual(justo.anidados_sin_examinar, [])
        self.assertNotIn("anidamiento", " ".join(r for h in hallazgos_de_pickle(justo) for r in h.rasgos))
        pasado = examinar_pickle(envuelto(PROFUNDIDAD_MAXIMA_DE_PICKLE_ANIDADO + 1, dentro), NOMBRE)
        self.assertNotIn(SYSTEM, pasado.importaciones)  # no se mira, y se dice
        self.assertEqual(len(pasado.anidados_sin_examinar), 1)
        reparos = [h for h in hallazgos_de_pickle(pasado) if "anidamiento" in h.rasgos]
        self.assertEqual([h.gravedad for h in reparos], ["reparo"])
        self.assertIn(str(PROFUNDIDAD_MAXIMA_DE_PICKLE_ANIDADO), reparos[0].que_es)

    def test_T41_lo_anidado_comparte_un_presupuesto_de_bytes_y_lo_que_no_cabe_se_avisa(self):
        """Normas: N33. Datos: dos llamadas a `loads` con el mismo `bytes`; la prueba baja el tope."""
        dentro = pickle.dumps(PeligroLargo(), protocol=2)
        datos = pickle.dumps([Cargador(dentro), Cargador(dentro)], protocol=4)
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", len(datos)):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual(examen.importaciones.count(SYSTEM), 1)
        self.assertEqual(len(examen.anidados_sin_examinar), 1)
        self.assertIn("anidamiento", [r for h in hallazgos_de_pickle(examen) for r in h.rasgos])

    def test_T41_pickle_loads_con_el_nombre_largo_o_con_el_corto_y_dentro_de_un_zip(self):
        """Normas: N33. Datos: bytes escritos en la prueba: `GLOBAL pickle loads` (protocolo 0) y un zip de `torch`."""
        dentro = pickle.dumps(Peligro(), protocol=2)
        largo = b"cpickle\nloads\n(" + b"B" + len(dentro).to_bytes(4, "little") + dentro + b"tR."  # BINBYTES
        self.assertIn(SYSTEM, examinar_pickle(largo, NOMBRE).importaciones)
        self.assertIn(SYSTEM, examinar_pickle(zip_de_torch(envuelto(1, dentro)), "pesos/m.pt").importaciones)

    # --- 3. varios pickles seguidos
    def test_T41_un_pickle_peligroso_en_segundo_o_tercer_lugar_se_ve(self):
        """Normas: N33. Datos: bytes escritos en la prueba: pickles seguidos, como los lee `pickle.load` dos veces."""
        peligroso = pickle.dumps(Peligro(), protocol=2)
        limpio = GLOBAL_INOFENSIVO
        for datos in (limpio + peligroso, limpio + limpio + peligroso, peligroso + limpio):
            with self.subTest(largo=len(datos)):
                examen = examinar_pickle(datos, NOMBRE)
                self.assertIn(SYSTEM, examen.importaciones)
                self.assertEqual(examen.bytes_tras_el_final, 0)
                self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["grave"])

    def test_T41_varios_pickles_limpios_seguidos_no_dan_aviso(self):
        """Normas: N33. Datos: bytes escritos en la prueba."""
        examen = examinar_pickle(GLOBAL_INOFENSIVO * 3, NOMBRE)
        self.assertEqual((examen.bytes_tras_el_final, examen.mal_formado), (0, False))
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["nota"])

    def test_T41_un_segundo_pickle_cortado_dice_lo_que_ya_importo_y_sus_bytes(self):
        """Normas: N33. Datos: bytes escritos en la prueba: un pickle limpio y otro que se corta tras importar `os.system`."""
        examen = examinar_pickle(GLOBAL_INOFENSIVO + b"cos\nsystem\n(S'echo", NOMBRE)
        self.assertEqual(examen.importaciones, ["collections.OrderedDict", "os.system"])
        self.assertEqual(sorted(h.gravedad for h in hallazgos_de_pickle(examen)), ["grave", "reparo"])
        self.assertEqual(examen.bytes_tras_el_final, len(b"cos\nsystem\n(S'echo"))

    def test_T41_el_formato_antiguo_de_torch_es_legitimo_y_no_da_falsa_alarma(self):
        """Normas: N33. Datos: los cinco pickles de `torch.save` antiguo, escritos con `pickle.dump`, y tensores en crudo."""
        datos = torch_antiguo({"capa": [1.5, 2.5]})
        examen = examinar_pickle(datos, "pesos/m.pt")
        self.assertEqual((examen.mal_formado, examen.bytes_tras_el_final, examen.examinado), (False, 0, True))
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["nota"])

    def test_T41_un_peligro_en_el_pickle_del_objeto_del_formato_antiguo_de_torch_es_grave(self):
        """Normas: N33. Datos: los cinco pickles de `torch.save` antiguo con `os.system` en el cuarto."""
        examen = examinar_pickle(torch_antiguo(Peligro()), "pesos/m.pt")
        self.assertIn(SYSTEM, examen.importaciones)
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["grave"])

    def test_T41_sin_el_numero_magico_los_bytes_de_detras_siguen_siendo_un_reparo(self):
        """Normas: N33. Datos: cinco pickles seguidos que no empiezan por el número mágico, y bytes en crudo detrás."""
        salida = io.BytesIO()
        for pieza in (7, 1001, {"a": 1}, [1], ["0"]):
            pickle.dump(pieza, salida, protocol=2)
        crudo = b"\xfe" * 100
        examen = examinar_pickle(salida.getvalue() + crudo, NOMBRE)
        self.assertEqual(examen.bytes_tras_el_final, len(crudo))
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["reparo"])

    def test_T41_los_pickles_seguidos_tienen_un_tope_y_el_resto_se_dice(self):
        """Normas: N33. Datos: `N.` repetido: cada uno es un pickle de dos bytes."""
        sobran = 5
        examen = examinar_pickle(b"N." * (MAXIMO_DE_PICKLES_SEGUIDOS + sobran), NOMBRE)
        self.assertEqual((examen.bytes_sin_examinar_por_el_maximo, examen.bytes_tras_el_final), (2 * sobran, 0))
        justo = examinar_pickle(b"N." * MAXIMO_DE_PICKLES_SEGUIDOS, NOMBRE)
        self.assertEqual((justo.bytes_sin_examinar_por_el_maximo, justo.bytes_tras_el_final), (0, 0))

    def test_T41_los_pickles_seguidos_no_se_mezclan_la_pila_ni_la_memoria(self):
        """Normas: N33. Datos: bytes escritos en la prueba: cada `pickle.load` empieza con la pila y la memoria vacías."""
        primero = b"\x80\x04\x8c\x02os\x94."  # deja `os` en la pila y en la memoria
        segundo = b"\x80\x04\x8c\x06system\x93."  # `STACK_GLOBAL` con un solo texto: no cuadra
        examen = examinar_pickle(primero + segundo, NOMBRE)
        self.assertNotIn("os.system", examen.importaciones)
        self.assertEqual(examen.sin_resolver, 1)

    # --- 4. la rama redundante de POP sobre la marca
    def test_T41_sin_rama_propia_un_pop_sobre_una_marca_deja_la_pila_igual(self):
        """Normas: N33. Datos: bytes escritos en la prueba: `MARK`, `POP` y luego los dos textos."""
        datos = b"(0" + b"\x8c\x02os\x8c\x06system\x93."  # la marca se quita con POP
        self.assertEqual(examinar_pickle(datos, NOMBRE).importaciones, ["os.system"])
        con_dos_marcas = b"((00" + b"\x8c\x02os\x8c\x06system\x93."
        self.assertEqual(examinar_pickle(con_dos_marcas, NOMBRE).importaciones, ["os.system"])
        self.assertNotIn("OPERACION_DE_PICKLE_QUE_SACA", codigo_de_pickles())

    # --- las formas de llamar y de guardar bytes que quedaban sin probar
    def test_T41_lo_que_sobra_tras_el_pickle_de_dentro_no_se_dice_porque_loads_no_lo_lee(self):
        """Normas: N33. Datos: `pickle.dumps` de un `loads` sobre un pickle con basura detrás."""
        dentro = pickle.dumps(Peligro(), protocol=2) + b"basura que nadie lee"
        examen = examinar_pickle(envuelto(1, dentro), NOMBRE)
        self.assertEqual((examen.importaciones.count(SYSTEM), examen.mal_formado, examen.bytes_tras_el_final),
                         (1, False, 0))

    def test_T41_un_inst_que_llama_a_loads_tambien_se_examina(self):
        """Normas: N33. Datos: bytes escritos en la prueba (protocolo 0): `MARK`, los bytes, `INST pickle loads`."""
        dentro = pickle.dumps(Peligro(), protocol=2)
        datos = b"(B" + len(dentro).to_bytes(4, "little") + dentro + b"ipickle\nloads\n."
        self.assertIn(SYSTEM, examinar_pickle(datos, NOMBRE).importaciones)

    def test_T41_los_bytes_largos_los_bytearray_y_las_tuplas_de_dos_y_tres_tambien_se_leen(self):
        """Normas: N33. Datos: bytes escritos en la prueba: `BINBYTES8`, `BYTEARRAY8`, `TUPLE2` y `TUPLE3` hacia `loads`."""
        dentro = pickle.dumps(Peligro(), protocol=2)
        largo = len(dentro).to_bytes(8, "little")
        carga = b"cpickle\nloads\n"
        casos = {"BINBYTES8": carga + b"\x8e" + largo + dentro + b"\x85R.",
                 "BYTEARRAY8": carga + b"\x96" + largo + dentro + b"\x85R.",
                 "TUPLE2": carga + b"B" + len(dentro).to_bytes(4, "little") + dentro + b"N\x86R.",
                 "TUPLE3": carga + b"B" + len(dentro).to_bytes(4, "little") + dentro + b"NN\x87R."}
        for nombre, datos in casos.items():
            with self.subTest(forma=nombre):
                self.assertIn(SYSTEM, examinar_pickle(datos, NOMBRE).importaciones)

    def test_T41_unos_bytes_que_no_salen_de_codificar_un_texto_dejan_el_loads_sin_resolver(self):
        """Normas: N33. Datos: bytes escritos en la prueba (protocolo 0): `loads(_codecs.encode(...))` con argumentos que no valen."""
        casos = {"no son textos": b"cpickle\nloads\n(c_codecs\nencode\n(NNtRtR.",
                 "codificación desconocida": b"cpickle\nloads\n(c_codecs\nencode\n(Vabc\nVnope\ntRtR.",
                 "carácter que no cabe": b"cpickle\nloads\n(c_codecs\nencode\n(V\\u0100\nVlatin1\ntRtR.",
                 "un solo argumento": b"cpickle\nloads\n(c_codecs\nencode\n(Vabc\ntRtR."}
        for nombre, datos in casos.items():
            with self.subTest(caso=nombre):
                examen = examinar_pickle(datos, NOMBRE)
                self.assertEqual(examen.sin_resolver, 1)
                self.assertFalse(examen.mal_formado)

    def test_T41_un_primer_pickle_con_el_numero_magico_y_algo_mas_no_es_el_del_formato_antiguo(self):
        """Normas: N33. Datos: los cinco pickles del formato antiguo, con una instrucción de más en el primero."""
        salida = io.BytesIO()
        pickle.dump(NUMERO_MAGICO_DE_TORCH, salida, protocol=2)
        primero = salida.getvalue()[:-1] + b"N."  # número mágico, un `None` de más y `STOP`
        salida = io.BytesIO(primero)
        salida.seek(0, io.SEEK_END)
        for pieza in (1001, {"a": 1}, [1], ["0"]):
            pickle.dump(pieza, salida, protocol=2)
        examen = examinar_pickle(salida.getvalue() + b"\xfe" * 100, NOMBRE)
        self.assertEqual(examen.bytes_tras_el_final, 100)

    def test_T41_con_el_tope_lo_que_queda_se_dice_una_vez_y_con_el_tamano_del_fichero_entero(self):
        """Normas: N33. Datos: la orden y 5000 ceros; la prueba baja el tope a 1000."""
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 1000):
            examen = examinar_pickle(GLOBAL_A_OS_SYSTEM + b"\x00" * 5000, NOMBRE)
        self.assertEqual((examen.bytes_tras_el_final, examen.examinado), (0, False))
        self.assertIn(str(len(GLOBAL_A_OS_SYSTEM) + 5000), examen.motivo_del_tope)

    # --- los bordes del tope y del formato antiguo de `torch`
    def test_T41_un_prefijo_mayor_que_el_tope_se_dice_y_no_se_lee_mas_alla(self):
        """Normas: N33. Datos: cien `None`, la orden y un zip; la prueba baja el tope a 50."""
        datos = b"N" * 100 + GLOBAL_A_OS_SYSTEM + zip_de_torch(GLOBAL_INOFENSIVO)
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 50):
            examen = examinar_pickle(datos, "pesos/m.pt")
        self.assertFalse(examen.examinado)
        self.assertNotIn("os.system", examen.importaciones)  # la orden está más allá del tope: no se mira, y se dice

    def test_T41_un_zip_que_no_se_abre_es_mal_formado_y_se_examina_lo_de_delante(self):
        """Normas: N33. Datos: la orden y un zip; el fallo al abrirlo lo simula la prueba."""
        datos = GLOBAL_A_OS_SYSTEM + zip_de_torch(GLOBAL_INOFENSIVO)
        with mock.patch.object(zipfile, "ZipFile", side_effect=zipfile.BadZipFile("roto")):
            examen = examinar_pickle(datos, "pesos/m.pt")
        self.assertTrue(examen.mal_formado)
        self.assertIn("os.system", examen.importaciones)
        self.assertIn("grave", [h.gravedad for h in hallazgos_de_pickle(examen)])

    def test_T41_un_corte_justo_en_el_final_de_un_pickle_no_inventa_bytes_tras_el_final(self):
        """Normas: N33. Datos: tres pickles seguidos; la prueba baja el tope a dos de ellos."""
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 2 * len(GLOBAL_INOFENSIVO)):
            examen = examinar_pickle(GLOBAL_INOFENSIVO * 3, NOMBRE)
        self.assertEqual((examen.examinado, examen.bytes_tras_el_final), (False, 0))

    def test_T41_loads_lee_un_solo_pickle_y_un_segundo_dentro_de_los_mismos_bytes_no_cuenta(self):
        """Normas: N33. Datos: `loads` sobre un pickle limpio seguido de otro peligroso: `loads` no lee el segundo."""
        dentro = GLOBAL_INOFENSIVO + pickle.dumps(Peligro(), protocol=2)
        examen = examinar_pickle(envuelto(1, dentro), NOMBRE)
        self.assertNotIn(SYSTEM, examen.importaciones)

    def test_T41_tras_los_pickles_del_formato_antiguo_de_torch_lo_que_parezca_un_pickle_son_tensores(self):
        """Normas: N33. Datos: los cinco pickles del formato antiguo y, de «tensores», un pickle peligroso."""
        examen = examinar_pickle(torch_antiguo({"capa": 1}, detras=pickle.dumps(Peligro(), protocol=2)), "pesos/m.pt")
        self.assertEqual(examen.importaciones.count(SYSTEM), 0)
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["nota"])

    def test_T41_el_numero_magico_solo_vale_en_el_primer_pickle_y_solo_el_magico(self):
        """Normas: N33. Datos: cinco pickles seguidos con el número mágico en segundo lugar, o con otro número largo primero."""
        crudo = b"\xfe" * 100
        for piezas in ((7, NUMERO_MAGICO_DE_TORCH, {"a": 1}, [1], ["0"]), (2 ** 70, 1001, {"a": 1}, [1], ["0"])):
            salida = io.BytesIO()
            for pieza in piezas:
                pickle.dump(pieza, salida, protocol=2)
            with self.subTest(primero=piezas[0]):
                examen = examinar_pickle(salida.getvalue() + crudo, NOMBRE)
                self.assertEqual(examen.bytes_tras_el_final, len(crudo))

    def test_T41_un_encode_cuyos_argumentos_no_se_conocen_o_un_loads_sin_argumentos_no_rompe_el_examen(self):
        """Normas: N33. Datos: bytes escritos en la prueba (protocolo 0)."""
        casos = {"argumentos que no son una tupla": b"cpickle\nloads\n(c_codecs\nencode\ncos\ngetcwd\n)RRtR.",
                 "loads sin argumentos": b"cpickle\nloads\n(tR.",  # `MARK` y `TUPLE`: una tupla vacía
                 "loads con una tupla vacía de otra forma": b"cpickle\nloads\n)R."}
        for nombre, datos in casos.items():
            with self.subTest(caso=nombre):
                self.assertEqual(examinar_pickle(datos, NOMBRE).sin_resolver, 1)

    def test_T41_lo_anidado_cabe_si_justo_llena_el_presupuesto(self):
        """Normas: N33. Datos: dos llamadas a `loads` con los mismos bytes; el tope es el doble de lo de dentro."""
        dentro = pickle.dumps(PeligroLargo(), protocol=2)
        datos = pickle.dumps([Cargador(dentro), Cargador(dentro)], protocol=4)
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 2 * len(dentro)):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual((examen.importaciones.count(SYSTEM), examen.anidados_sin_examinar), (2, []))


def zip_que_miente(delante, contenido=GLOBAL_INOFENSIVO):
    """`delante` seguido de un zip cuyo directorio central miente: las posiciones van en absoluto (el zip dice que no
    lleva nada delante) y el miembro `a.txt`, que no es un pickle y nadie lee, dice empezar en el byte 0."""
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as z:
        z.writestr("a.txt", "hola")
        z.writestr("archive/data.pkl", contenido)
    datos = bytearray(delante + memoria.getvalue())
    fin_del_directorio = bytes(datos).rindex(b"PK\x05\x06")
    struct.pack_into("<I", datos, fin_del_directorio + 16, struct.unpack_from("<I", datos, fin_del_directorio + 16)[0] + len(delante))
    entrada = bytes(datos).index(b"PK\x01\x02")
    while entrada != -1:
        struct.pack_into("<I", datos, entrada + 42, struct.unpack_from("<I", datos, entrada + 42)[0] + len(delante))
        entrada = bytes(datos).find(b"PK\x01\x02", entrada + 4)
    struct.pack_into("<I", datos, bytes(datos).index(b"PK\x01\x02") + 42, 0)
    return bytes(datos)


def zip_de_entradas(entradas):
    """Un zip con estas entradas, en este orden: `{nombre: contenido}`."""
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as z:
        for nombre, contenido in entradas.items():
            z.writestr(nombre, contenido)
    return memoria.getvalue()


class PruebasDeLosZipsQueMienten(unittest.TestCase):
    """El directorio que miente, las entradas, los dos reparos y los módulos que cargan."""

    # --- 1. el prefijo, desde el byte 0
    def test_T41_un_miembro_que_miente_sobre_su_posicion_no_esconde_lo_que_va_delante_del_zip(self):
        """Normas: N33. Datos: `zip_que_miente`, con la orden de `os.system` delante."""
        datos = zip_que_miente(GLOBAL_A_OS_SYSTEM)
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            self.assertEqual({m.filename: m.header_offset for m in z.infolist()}["a.txt"], 0)  # la mentira está hecha
        examen = examinar_pickle(datos, NOMBRE)
        self.assertIn("os.system", examen.importaciones)
        self.assertIn("grave", [h.gravedad for h in hallazgos_de_pickle(examen)])

    def test_T41_lo_de_delante_se_examina_aunque_el_directorio_mienta_y_el_pickle_no_se_cierre_o_vaya_en_varios(self):
        """Normas: N33. Datos: `zip_que_miente` con delante un pickle sin `STOP`, y otro con dos pickles limpios antes."""
        casos = {"sin STOP": b"cos\nsystem\n(S'echo'\ntR",
                 "tras dos pickles limpios": GLOBAL_INOFENSIVO * 2 + GLOBAL_A_OS_SYSTEM,
                 "con la firma entera de un zip delante": b"PK\x03\x04\n" + GLOBAL_A_OS_SYSTEM}
        for nombre, delante in casos.items():
            with self.subTest(caso=nombre):
                self.assertIn("os.system", examinar_pickle(zip_que_miente(delante), NOMBRE).importaciones)

    def test_T41_un_zip_que_miente_pero_sin_nada_delante_no_da_aviso(self):
        """Normas: N33. Datos: `zip_que_miente` sin prefijo y un zip corriente: el examen desde el byte 0 no inventa avisos."""
        for datos in (zip_que_miente(b""), zip_de_torch(GLOBAL_INOFENSIVO), zip_de_entradas({"a.txt": "hola"})):
            with self.subTest(largo=len(datos)):
                examen = examinar_pickle(datos, NOMBRE)
                self.assertEqual((examen.mal_formado, examen.bytes_tras_el_final, examen.sin_resolver, examen.examinado),
                                 (False, 0, 0, True))
                self.assertNotIn("grave", [h.gravedad for h in hallazgos_de_pickle(examen)])

    def test_T41_el_examen_desde_el_byte_cero_no_confunde_con_un_pickle_los_zips_de_relleno_aleatorio(self):
        """Normas: N33. Datos: mil zips fabricados con miembros `.dat` de bytes pseudoaleatorios (semilla fija; un `.bin` sí debe leerse como pickle)."""
        import random
        azar = random.Random(1234)
        for _ in range(1000):
            miembros = {f"m{i}.dat": bytes(azar.randrange(256) for _ in range(azar.randrange(1, 300))) for i in range(3)}
            examen = examinar_pickle(zip_de_entradas(miembros), NOMBRE)
            self.assertEqual((examen.mal_formado, examen.sin_resolver, examen.bytes_tras_el_final, examen.examinado),
                             (False, 0, 0, True))

    # --- 2. el máximo de entradas, no el tamaño
    def test_T41_el_tamano_del_zip_ya_no_decide_si_se_examina(self):
        """Normas: N33. Datos: el módulo `pickles`: no debe haber un tope por tamaño de zip."""
        self.assertFalse(hasattr(pickles, "TAMANO_MAXIMO_DEL_ZIP"))

    def test_T41_un_zip_con_mas_entradas_que_el_maximo_se_revisa_hasta_el_maximo_y_se_dice(self):
        """Normas: N33. Datos: zip de seis entradas con un pickle peligroso en la primera y otro en la quinta; la prueba baja el máximo a 3."""
        datos = zip_de_entradas({"a/data.pkl": GLOBAL_A_OS_SYSTEM, "b.txt": "b", "c.txt": "c", "d.txt": "d",
                                 "e/data.pkl": stack_global("subprocess", "run"), "f.txt": "f"})
        abiertos = []
        real = zipfile.ZipFile

        def espia(*argumentos, **claves):
            abierto = real(*argumentos, **claves)
            abiertos.append(abierto)
            return abierto
        with mock.patch.object(pickles, "MAXIMO_DE_ENTRADAS", 3), mock.patch.object(zipfile, "ZipFile", side_effect=espia):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual(examen.importaciones, ["os.system"])  # la de la quinta entrada no se mira
        self.assertEqual(examen.entradas_sin_mirar, 3)
        self.assertLessEqual(max(len(a.infolist()) for a in abiertos), 3)  # ni siquiera se lista el resto
        avisos = [h for h in hallazgos_de_pickle(examen) if "entradas" in h.rasgos]
        self.assertEqual([h.gravedad for h in avisos], ["reparo"])
        self.assertIn("3", avisos[0].que_es)

    def test_T41_justo_en_el_maximo_de_entradas_no_hay_aviso_y_uno_mas_si(self):
        """Normas: N33. Datos: zips fabricados en la prueba; la prueba baja el máximo a 3."""
        with mock.patch.object(pickles, "MAXIMO_DE_ENTRADAS", 3):
            justo = examinar_pickle(zip_de_entradas({"a/data.pkl": GLOBAL_INOFENSIVO, "b.txt": "b", "c.txt": "c"}), NOMBRE)
            uno_mas = examinar_pickle(zip_de_entradas({"a/data.pkl": GLOBAL_INOFENSIVO, "b.txt": "b", "c.txt": "c", "d.txt": "d"}), NOMBRE)
        self.assertEqual(justo.entradas_sin_mirar, 0)
        self.assertEqual(uno_mas.entradas_sin_mirar, 1)
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(justo)], ["nota"])

    def test_T41_con_demasiadas_entradas_lo_de_delante_y_las_primeras_se_examinan_igual(self):
        """Normas: N33. Datos: la orden delante de un zip de cinco entradas; la prueba baja el máximo a 2."""
        datos = GLOBAL_A_OS_SYSTEM + zip_de_entradas({"a/data.pkl": GLOBAL_INOFENSIVO, "b.txt": "b", "c.txt": "c", "d.txt": "d", "e.txt": "e"})
        with mock.patch.object(pickles, "MAXIMO_DE_ENTRADAS", 2):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual((examen.importaciones, examen.entradas_sin_mirar), (["os.system", "collections.OrderedDict"], 3))

    def test_T41_un_directorio_que_no_se_puede_acotar_es_reparo_y_lo_de_delante_se_examina(self):
        """Normas: N33. Datos: zip de cinco entradas con una entrada del directorio estropeada; la prueba baja el máximo a 2."""
        datos = bytearray(GLOBAL_A_OS_SYSTEM + zip_de_entradas({"a/data.pkl": GLOBAL_INOFENSIVO, "b.txt": "b", "c.txt": "c", "d.txt": "d", "e.txt": "e"}))
        segunda = bytes(datos).index(b"PK\x01\x02", bytes(datos).index(b"PK\x01\x02") + 4)
        datos[segunda:segunda + 4] = b"XXXX"
        with mock.patch.object(pickles, "MAXIMO_DE_ENTRADAS", 2):
            examen = examinar_pickle(bytes(datos), NOMBRE)
        self.assertTrue(examen.mal_formado)
        self.assertIn("os.system", examen.importaciones)

    def test_T41_un_zip64_con_mas_entradas_que_el_maximo_es_reparo_y_lo_de_delante_se_examina(self):
        """Normas: N33. Datos: la orden delante de un zip de 70 000 entradas vacías, que `zipfile` escribe como zip64."""
        memoria = io.BytesIO()
        with zipfile.ZipFile(memoria, "w") as z:
            for i in range(70000):
                z.writestr(f"e{i}.t", "")
        examen = examinar_pickle(GLOBAL_A_OS_SYSTEM + memoria.getvalue(), NOMBRE)
        self.assertTrue(examen.mal_formado)
        self.assertIn("no se puede acotar", examen.motivo)
        self.assertEqual(sorted(h.gravedad for h in hallazgos_de_pickle(examen)), ["grave", "reparo"])

    # --- 3. los dos reparos de los pickles seguidos
    def test_T41_pasar_del_maximo_de_pickles_seguidos_no_es_no_leerse_como_pickle(self):
        """Normas: N33. Datos: `N.` (un pickle de dos bytes) repetido tres veces más que el máximo."""
        examen = examinar_pickle(b"N." * (MAXIMO_DE_PICKLES_SEGUIDOS + 3), NOMBRE)
        self.assertEqual((examen.bytes_sin_examinar_por_el_maximo, examen.bytes_tras_el_final), (6, 0))
        reparos = hallazgos_de_pickle(examen)
        self.assertEqual([h.gravedad for h in reparos], ["reparo"])
        self.assertIn("máximo", reparos[0].que_es)
        self.assertNotIn("no se leen como pickle", reparos[0].que_es)
        self.assertIn("pickles_seguidos", reparos[0].rasgos)

    def test_T41_lo_que_no_se_lee_como_pickle_dice_que_no_se_lee_y_no_habla_del_maximo(self):
        """Normas: N33. Datos: un pickle limpio y cinco bytes de relleno."""
        examen = examinar_pickle(GLOBAL_INOFENSIVO + b"\xfe" * 5, NOMBRE)
        self.assertEqual((examen.bytes_tras_el_final, examen.bytes_sin_examinar_por_el_maximo), (5, 0))
        reparos = hallazgos_de_pickle(examen)
        self.assertEqual([h.gravedad for h in reparos], ["reparo"])
        self.assertIn("no se leen como pickle", reparos[0].que_es)
        self.assertNotIn("máximo", reparos[0].que_es)

    def test_T41_delante_de_un_zip_tambien_se_dice_si_se_pasa_del_maximo_de_pickles_seguidos(self):
        """Normas: N33. Datos: más pickles seguidos que el máximo y un zip detrás."""
        datos = b"N." * (MAXIMO_DE_PICKLES_SEGUIDOS + 2) + zip_de_torch(GLOBAL_INOFENSIVO)
        examen = examinar_pickle(datos, NOMBRE)
        self.assertGreater(examen.bytes_sin_examinar_por_el_maximo, 0)
        self.assertIn("reparo", [h.gravedad for h in hallazgos_de_pickle(examen)])

    # --- 4. un solo reparo cuando el segundo pickle se corta
    def test_T41_si_el_segundo_pickle_se_corta_por_el_tope_sale_un_solo_reparo(self):
        """Normas: N33. Datos: un pickle limpio y otro largo; la prueba baja el tope para cortar el segundo."""
        datos = GLOBAL_INOFENSIVO + pickle.dumps("x" * 200, protocol=4)
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", len(GLOBAL_INOFENSIVO) + 50):
            examen = examinar_pickle(datos, NOMBRE)
        reparos = hallazgos_de_pickle(examen)
        self.assertEqual([h.gravedad for h in reparos], ["reparo"])
        self.assertIn("pasa del tamaño máximo", reparos[0].que_es)
        self.assertEqual(examen.bytes_tras_el_final, 0)

    # --- 5. módulos que cargan, prohibidos enteros
    def _grave_por(self, modulo, nombre):
        sin_llamar = stack_global(modulo, nombre)[:-3] + b"."  # solo la importación: la llamada vacía de `R` es otro reparo
        examen = examinar_pickle(sin_llamar, NOMBRE)
        self.assertEqual(examen.importaciones, [f"{modulo}.{nombre}"])
        self.assertEqual([h.gravedad for h in hallazgos_de_pickle(examen)], ["grave"])

    def test_T41_pickle_entero_esta_prohibido(self):
        """Normas: N33. Datos: bytes escritos en la prueba (protocolo 4)."""
        self._grave_por("pickle", "loads")
        self._grave_por("pickle", "Unpickler")

    def test_T41__pickle_entero_esta_prohibido(self):
        """Normas: N33. Datos: bytes escritos en la prueba (protocolo 4)."""
        self._grave_por("_pickle", "loads")
        self._grave_por("_pickle", "load")

    def test_T41_marshal_entero_esta_prohibido(self):
        """Normas: N33. Datos: bytes escritos en la prueba (protocolo 4)."""
        self._grave_por("marshal", "loads")

    def test_T41_dill_entero_esta_prohibido(self):
        """Normas: N33. Datos: bytes escritos en la prueba (protocolo 4)."""
        self._grave_por("dill", "loads")
        self._grave_por("dill", "load")

    def test_T41_cloudpickle_entero_esta_prohibido(self):
        """Normas: N33. Datos: bytes escritos en la prueba (protocolo 4)."""
        self._grave_por("cloudpickle", "loads")

    def test_T41_joblib_entero_esta_prohibido(self):
        """Normas: N33. Datos: bytes escritos en la prueba (protocolo 4)."""
        self._grave_por("joblib", "load")
        self._grave_por("joblib.numpy_pickle", "load")

    def test_T41_lo_que_se_parece_a_un_modulo_prohibido_no_lo_es_y_builtins_sigue_como_estaba(self):
        """Normas: N33. Datos: nombres que empiezan igual que uno prohibido, y `builtins`."""
        for modulo, nombre in (("pickletools", "genops"), ("picklefoo", "x"), ("marshmallow", "Schema"), ("joblibx", "y"),
                               ("builtins", "set"), ("builtins", "slice")):
            with self.subTest(importa=f"{modulo}.{nombre}"):
                self.assertEqual(gravedades(stack_global(modulo, nombre)), ["nota"])

class PruebasDelZipAcotado(unittest.TestCase):
    """El zip con solo las primeras entradas: lo que `_abrir_el_zip` abre y lo que se niega a abrir."""

    CINCO: ClassVar[dict] = {"a.t": "aa", "b.t": "bbb", "c.t": "c", "d.t": "dddd", "e.t": "e"}

    def abrir(self, datos, maximo):
        with mock.patch.object(pickles, "MAXIMO_DE_ENTRADAS", maximo):
            return pickles._abrir_el_zip(datos)

    def test_T41_justo_en_el_maximo_se_abre_entero_y_con_una_mas_se_acota(self):
        """Normas: N33. Datos: zip de cinco entradas con el máximo en 5 y en 4."""
        datos = zip_de_entradas(self.CINCO)
        zip_, sin_mirar = self.abrir(datos, 5)
        self.assertEqual((zip_.namelist(), sin_mirar), (list(self.CINCO), 0))
        zip_, sin_mirar = self.abrir(datos, 4)
        self.assertEqual((zip_.namelist(), sin_mirar), (list(self.CINCO)[:4], 1))

    def test_T41_el_fin_del_directorio_es_el_ultimo_y_no_uno_que_lleve_un_miembro_dentro(self):
        """Normas: N33. Datos: un miembro cuyo contenido imita un fin de directorio con cero entradas; máximo 2."""
        falso = b"PK\x05\x06" + bytes(18)
        datos = zip_de_entradas({"a.t": falso, "b.t": "b", "c.t": "c", "d.t": "d", "e.t": "e"})
        zip_, sin_mirar = self.abrir(datos, 2)
        self.assertEqual((zip_.namelist(), sin_mirar), (["a.t", "b.t"], 3))

    def test_T41_una_cabecera_cortada_al_final_del_fichero_no_es_un_error_de_formato(self):
        """Normas: N33. Datos: la marca de una entrada seguida de diez bytes y un fin de directorio que cuenta tres entradas."""
        cuerpo = b"PK\x01\x02" + bytes(10)
        fin = struct.pack("<4s4H2LH", b"PK\x05\x06", 0, 0, 3, 3, len(cuerpo), 0, 0)
        with self.assertRaises(zipfile.BadZipFile):
            self.abrir(cuerpo + fin, 2)

    def test_T41_un_directorio_que_empieza_en_el_byte_cero_se_acota(self):
        """Normas: N33. Datos: solo el directorio y su fin (con el comienzo del directorio declarado en 0); máximo 2."""
        buenos = zip_de_entradas(self.CINCO)
        inicio = buenos.index(b"PK\x01\x02")
        solo_directorio = bytearray(buenos[inicio:])
        fin = bytes(solo_directorio).rfind(b"PK\x05\x06")
        solo_directorio[fin + 16:fin + 20] = struct.pack("<I", 0)
        zip_, sin_mirar = self.abrir(bytes(solo_directorio), 2)
        self.assertEqual((zip_.namelist(), sin_mirar), (["a.t", "b.t"], 3))

    def test_T41_las_entradas_que_se_ven_se_leen_enteras_con_algo_delante_y_con_comentarios(self):
        """Normas: N33. Datos: zip con algo delante, comentario en cada entrada y en el zip; máximo 3."""
        memoria = io.BytesIO()
        with zipfile.ZipFile(memoria, "w") as z:
            for nombre, contenido in self.CINCO.items():
                info = zipfile.ZipInfo(nombre)
                info.comment = b"un comentario largo " + nombre.encode()
                info.extra = b"\x99\x99\x02\x00ab"
                z.writestr(info, contenido)
            z.comment = b"comentario del zip"
        datos = b"delante" * 9 + memoria.getvalue()
        zip_, sin_mirar = self.abrir(datos, 3)
        self.assertEqual((zip_.namelist(), sin_mirar), (["a.t", "b.t", "c.t"], 2))
        self.assertEqual([zip_.read(n) for n in zip_.namelist()], [b"aa", b"bbb", b"c"])
        self.assertIsNone(zip_.testzip())

    def test_T41_un_zip_acotado_tiene_el_tamano_y_las_posiciones_de_un_fichero(self):
        """Normas: N33. Datos: `_ZipAcotado` de seis bytes de datos y cuatro de cola."""
        flujo = pickles._ZipAcotado(b"0123456789", 6, b"WXYZ")
        self.assertTrue(flujo.readable() and flujo.seekable())
        self.assertEqual(flujo.tell(), 0)
        self.assertEqual(flujo.seek(-3, io.SEEK_END), 7)
        self.assertEqual(flujo.read(), b"XYZ")
        self.assertEqual(flujo.seek(2), 2)
        self.assertEqual(flujo.seek(2, io.SEEK_CUR), 4)
        self.assertEqual(flujo.tell(), 4)
        self.assertEqual(flujo.read(4), b"45WX")
        self.assertEqual(flujo.seek(-100, io.SEEK_CUR), 0)
        self.assertEqual(flujo.read(), b"012345WXYZ")
        self.assertEqual(flujo.read(), b"")
        flujo.seek(5)
        self.assertEqual(flujo.read(1), b"5")
        self.assertEqual(flujo.read(1), b"W")

    def test_T41_un_directorio_que_no_se_puede_acotar_no_se_abre(self):
        """Normas: N33. Datos: seis zips estropeados de seis maneras; máximo 2."""
        buenos = zip_de_entradas(self.CINCO)
        fin = buenos.rfind(b"PK\x05\x06")
        primera = buenos.index(b"PK\x01\x02")
        segunda = buenos.index(b"PK\x01\x02", primera + 4)
        casos = {
            "sin fin de directorio": b"PK\x03\x04" + b"x" * 40,
            "fin cortado": buenos[:fin + 10],
            "primera entrada rota": buenos[:primera] + b"XXXX" + buenos[primera + 4:],
            "segunda entrada rota": buenos[:segunda] + b"XXXX" + buenos[segunda + 4:],
            "directorio mayor que el fichero": buenos[:fin + 12] + struct.pack("<I", len(buenos) + 100) + buenos[fin + 16:],
            "entrada que se sale": buenos[:segunda + 28] + struct.pack("<H", 60000) + buenos[segunda + 30:],
        }
        dicen = {"sin fin de directorio": "no se encuentra el fin", "fin cortado": "fin del directorio cortado",
                 "primera entrada rota": "no es legible", "segunda entrada rota": "no es legible",
                 "directorio mayor que el fichero": "no cabe en el fichero", "entrada que se sale": "se sale del fichero"}
        for nombre, datos in casos.items():
            with self.subTest(nombre), self.assertRaisesRegex(pickles._FALLOS_DE_UN_ZIP, dicen[nombre]):
                self.abrir(datos, 2)

    def test_T41_la_ultima_entrada_vista_que_llega_justo_al_fin_del_directorio_se_acepta(self):
        """Normas: N33. Datos: zip de dos entradas con el máximo en 1 y en 2 (la última del directorio acaba donde empieza el fin)."""
        datos = zip_de_entradas({"a.t": "a", "b.t": "b"})
        self.assertEqual(self.abrir(datos, 1)[0].namelist(), ["a.t"])
        self.assertEqual(self.abrir(datos, 2)[1], 0)
        fin = datos.rfind(b"PK\x05\x06")
        cuenta_de_mas = datos[:fin + 10] + struct.pack("<H", 3) + datos[fin + 12:]  # dice tres entradas y hay dos
        zip_, sin_mirar = self.abrir(cuenta_de_mas, 2)
        self.assertEqual((zip_.namelist(), sin_mirar), (["a.t", "b.t"], 1))

class PruebasDelFinalDeLaLectura(unittest.TestCase):
    """Cómo acaba la lectura de lo de delante del zip, de un pickle de dentro y de lo que pasa del tope."""

    UNO = b"N."  # un pickle de dos bytes

    def tras_el_final_de(self, delante):
        return examinar_pickle(delante + zip_de_entradas({"a.t": "a"}), NOMBRE)

    def test_T41_lo_que_hay_delante_del_zip_y_no_se_lee_se_dice_con_su_tamano(self):
        """Normas: N33. Datos: un pickle y siete bytes de basura delante del zip."""
        examen = self.tras_el_final_de(self.UNO + b"\xff" * 7)
        self.assertEqual((examen.mal_formado, examen.bytes_tras_el_final, examen.motivo), (False, 7, ""))

    def test_T41_si_delante_del_zip_no_hay_ni_un_pickle_es_mal_formado_con_su_motivo(self):
        """Normas: N33. Datos: basura delante del zip."""
        examen = self.tras_el_final_de(b"\xff" * 7)
        self.assertTrue(examen.mal_formado)
        self.assertTrue(examen.motivo.startswith(f"{NOMBRE}: "))
        self.assertEqual(examen.bytes_tras_el_final, 0)

    def test_T41_un_zip_sin_nada_delante_no_dice_nada_de_lo_de_delante(self):
        """Normas: N33. Datos: el zip solo."""
        examen = self.tras_el_final_de(b"")
        self.assertEqual((examen.mal_formado, examen.bytes_tras_el_final, examen.bytes_sin_examinar_por_el_maximo), (False, 0, 0))

    def test_T41_lo_que_sobra_tras_un_pickle_de_dentro_no_se_dice(self):
        """Normas: N33. Datos: un `loads` de unos bytes que son un pickle y basura."""
        externo = envuelto(1, b"N.\xff\xff\xff")
        examen = examinar_pickle(externo, NOMBRE)
        self.assertEqual((examen.bytes_tras_el_final, examen.mal_formado), (0, False))
        self.assertEqual((examen.anidados_sin_examinar, examen.bytes_sin_examinar_por_el_maximo), ([], 0))
        self.assertIn("_pickle.loads", examen.importaciones)

    def test_T41_un_pickle_que_se_corta_por_el_tope_no_es_un_fallo_del_pickle_y_lo_dice(self):
        """Normas: N33. Datos: cien pickles de dos bytes con el tope en 21 bytes."""
        datos = self.UNO * 100
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 21):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual((examen.mal_formado, examen.examinado, examen.bytes_tras_el_final), (False, False, 0))
        self.assertIn("se examinaron los primeros 21 bytes de 200", examen.motivo_del_tope)

    def test_T41_los_pickles_seguidos_que_se_cortan_por_el_tope_cuentan_el_total_y_no_lo_leido(self):
        """Normas: N33. Datos: pickles de dos bytes, el doble del máximo, con el tope en 40 bytes más que ellos."""
        pasan = MAXIMO_DE_PICKLES_SEGUIDOS * 2
        datos = self.UNO * pasan
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", len(self.UNO) * (MAXIMO_DE_PICKLES_SEGUIDOS + 3)):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual(examen.bytes_sin_examinar_por_el_maximo, len(datos) - len(self.UNO) * MAXIMO_DE_PICKLES_SEGUIDOS)

    def test_T41_los_pickles_seguidos_de_delante_del_zip_que_pasan_del_maximo_no_son_basura(self):
        """Normas: N33. Datos: un máximo de pickles seguidos más tres delante de un zip."""
        examen = self.tras_el_final_de(self.UNO * (MAXIMO_DE_PICKLES_SEGUIDOS + 3))
        self.assertEqual((examen.mal_formado, examen.bytes_tras_el_final), (False, 0))
        self.assertGreater(examen.bytes_sin_examinar_por_el_maximo, 0)

    def test_T41_el_corte_del_tope_dentro_de_lo_de_delante_dice_los_bytes_que_se_vieron(self):
        """Normas: N33. Datos: un pickle, basura de treinta bytes y un zip, con el tope en 20 bytes."""
        datos = self.UNO + b"\xff" * 30 + zip_de_entradas({"a.t": "a"})
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 20):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual(examen.bytes_tras_el_final, 18)

    def test_T41_los_dos_reparos_dicen_el_maximo_y_los_bytes_o_entradas(self):
        """Normas: N33. Datos: los dos exámenes que pasan de un máximo, con el máximo de entradas en 2."""
        seguidos = examinar_pickle(self.UNO * (MAXIMO_DE_PICKLES_SEGUIDOS + 3), NOMBRE)
        dice = " ".join(h.que_pasa if hasattr(h, "que_pasa") else str(h) for h in hallazgos_de_pickle(seguidos))
        self.assertIn(f"({MAXIMO_DE_PICKLES_SEGUIDOS})", dice)
        self.assertIn(f"{seguidos.bytes_sin_examinar_por_el_maximo} bytes sin examinar", dice)
        with mock.patch.object(pickles, "MAXIMO_DE_ENTRADAS", 2):
            entradas = examinar_pickle(zip_de_entradas({"a.t": "a", "b.t": "b", "c.t": "c"}), NOMBRE)
            dice = " ".join(str(h) for h in hallazgos_de_pickle(entradas))
        self.assertIn("(2)", dice)
        self.assertIn("quedan sin mirar al menos 1", dice)

    def test_T41_un_zip_cortado_por_el_tope_a_mitad_de_un_pickle_no_se_dice_mal_formado(self):
        """Normas: N33. Datos: un pickle largo delante de un zip, con el tope en la mitad del pickle."""
        largo = b"\x80\x04" + b"X" + struct.pack("<I", 300) + b"a" * 300 + b"."
        datos = largo + zip_de_entradas({"a.t": "a"})
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 100):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual((examen.mal_formado, examen.examinado, examen.bytes_tras_el_final), (False, False, 0))

    def test_T41_un_zip_cortado_por_el_tope_cuyo_delante_falla_antes_del_corte_no_se_da_por_cortado(self):
        """Normas: N33. Datos: un pickle, basura de treinta bytes y un zip, con el tope en 60 bytes."""
        datos = self.UNO + b"\xff" * 30 + zip_de_entradas({"a.t": "a"})
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", 60):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertEqual(examen.bytes_tras_el_final, 30)


class PruebasDeLeerDeUnaVista(unittest.TestCase):
    """Un fichero abierto con `mmap` se examina igual que sus bytes, y sin copiarlo entero (4.2)."""

    def _con_mmap(self, datos):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        ruta = os.path.join(carpeta.name, "pesos.bin")
        with open(ruta, "wb") as fichero:
            fichero.write(datos)
        abierto = open(ruta, "rb")  # noqa: SIM115 · lo cierra `addCleanup`, después de cerrar la vista
        self.addCleanup(abierto.close)
        vista = mmap.mmap(abierto.fileno(), 0, access=mmap.ACCESS_READ)
        self.addCleanup(vista.close)
        return vista

    def _zip_de(self, miembros, **mas):
        flujo = io.BytesIO()
        with zipfile.ZipFile(flujo, "w", zipfile.ZIP_STORED) as z:
            for nombre, contenido in miembros.items():
                z.writestr(nombre, contenido)
        return flujo.getvalue() + mas.get("cola", b"")

    def test_el_examen_de_un_fichero_abierto_con_mmap_da_lo_mismo_que_con_bytes(self):
        """Normas: N33. Datos: ocho ficheros escritos en la prueba (pickle suelto, zips de `torch`, cortados y con restos)."""
        zip_bueno = self._zip_de({"arc/data.pkl": GLOBAL_A_OS_SYSTEM, "arc/data/0": b"tensores"})
        casos = {"pickle peligroso": GLOBAL_A_OS_SYSTEM, "pickle inocente": GLOBAL_INOFENSIVO, "dos seguidos": GLOBAL_INOFENSIVO + GLOBAL_A_OS_SYSTEM,
                 "zip de torch": zip_bueno, "zip inocente": self._zip_de({"arc/data.pkl": GLOBAL_INOFENSIVO}),
                 "zip cortado": zip_bueno[:-10], "zip con datos delante": GLOBAL_INOFENSIVO + zip_bueno, "basura": b"esto no es un pickle ni un zip"}
        for nombre, datos in casos.items():
            with self.subTest(nombre):
                self.assertEqual(examinar_pickle(self._con_mmap(datos), NOMBRE), examinar_pickle(datos, NOMBRE))

    def test_el_examen_de_un_fichero_con_mas_entradas_que_el_maximo_da_lo_mismo_con_mmap(self):
        """Normas: N33. Datos: un zip con una entrada más que `MAXIMO_DE_ENTRADAS`, escrito en la prueba."""
        miembros = {f"arc/{i}.txt": b"" for i in range(MAXIMO_DE_ENTRADAS + 1)}
        miembros["arc/data.pkl"] = GLOBAL_A_OS_SYSTEM
        datos = self._zip_de(miembros)
        con_mmap, con_bytes = examinar_pickle(self._con_mmap(datos), NOMBRE), examinar_pickle(datos, NOMBRE)
        self.assertEqual(con_mmap, con_bytes)
        self.assertGreater(con_bytes.entradas_sin_mirar, 0)

    def test_un_fichero_enorme_no_se_copia_entero_para_examinarlo(self):
        """Normas: N33. Datos: un zip de `torch` con un tensor de cuatro veces el tope, abierto con `mmap`."""
        relleno = bytes(4 * TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR)
        vista = self._con_mmap(self._zip_de({"arc/data.pkl": GLOBAL_A_OS_SYSTEM, "arc/data/0": relleno}))
        del relleno
        tracemalloc.start()
        try:
            examen = examinar_pickle(vista, NOMBRE)
            _, pico = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(examen.importaciones, ["os.system"])
        self.assertLess(pico, 2 * TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR)  # entero serían cuatro veces el tope

    def test_un_zip_con_el_comentario_mas_largo_que_cabe_y_otro_vacio_se_examinan_sin_decir_que_no_son_zip(self):
        """Normas: N33. Datos: un zip con el comentario más largo posible y un zip sin una sola entrada."""
        flujo = io.BytesIO()
        with zipfile.ZipFile(flujo, "w") as z:
            z.writestr("arc/data.pkl", GLOBAL_A_OS_SYSTEM)
            z.comment = b"c" * 65535
        con_comentario = examinar_pickle(flujo.getvalue(), NOMBRE)
        self.assertEqual(con_comentario.importaciones, ["os.system"])
        self.assertNotIn("no se pudo leer como zip", con_comentario.motivo)
        vacio = io.BytesIO()
        zipfile.ZipFile(vacio, "w").close()
        self.assertNotIn("no se pudo leer como zip", examinar_pickle(vacio.getvalue(), NOMBRE).motivo)


class PruebasDeLosCasosLimite(unittest.TestCase):

    def test_T41_los_bytes_de_un_encode_con_argumentos_que_no_son_texto_no_se_saben(self):
        """Normas: N33. Datos: argumentos escritos en la prueba."""
        opaco = pickles._OPACO
        self.assertEqual(pickles._bytes_de(("abc", "latin1")), b"abc")
        for argumentos in (("abc", 5), (5, "latin1"), (b"abc", "latin1"), ("abc", None)):
            with self.subTest(argumentos=argumentos):
                self.assertIs(pickles._bytes_de(argumentos), opaco)

    def test_T41_un_pickle_sin_motivo_pero_con_importaciones_sin_resolver_dice_cuantas(self):
        """Normas: N33. Datos: un examen escrito en la prueba."""
        examen = pickles.ExamenDePickle(fichero=NOMBRE, sin_resolver=3)
        (reparo,) = [h for h in hallazgos_de_pickle(examen) if h.gravedad == "reparo"]
        self.assertIn("3 importación(es) o carga(s) de otro pickle que no se pudieron leer", reparo.que_es)
        examen = pickles.ExamenDePickle(fichero=NOMBRE, sin_resolver=3, motivo="motivo propio")
        (reparo,) = [h for h in hallazgos_de_pickle(examen) if h.gravedad == "reparo"]
        self.assertIn("motivo propio", reparo.que_es)
        self.assertNotIn("3 importación", reparo.que_es)

    def test_T41_un_pickle_entero_que_acaba_justo_en_el_corte_no_deja_bytes_sin_examinar(self):
        """Normas: N33. Datos: bytes escritos en la prueba; la prueba baja el tope."""
        datos = GLOBAL_INOFENSIVO + b"x" * 20
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", len(GLOBAL_INOFENSIVO)):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertFalse(examen.examinado)
        self.assertEqual((examen.bytes_sin_examinar_por_el_maximo, examen.bytes_tras_el_final), (0, 0))

    def test_T41_el_maximo_de_pickles_seguidos_justo_en_el_corte_no_cuenta_lo_cortado_como_lo_dejado_por_el_maximo(self):
        """Normas: N33. Datos: bytes escritos en la prueba; la prueba baja los dos topes."""
        datos = GLOBAL_INOFENSIVO * 2 + b"x" * 20
        with mock.patch.object(pickles, "TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR", len(GLOBAL_INOFENSIVO) * 2), mock.patch.object(pickles, "MAXIMO_DE_PICKLES_SEGUIDOS", 2):
            examen = examinar_pickle(datos, NOMBRE)
        self.assertFalse(examen.examinado)
        self.assertEqual((examen.bytes_sin_examinar_por_el_maximo, examen.bytes_tras_el_final), (0, 0))


if __name__ == "__main__":
    unittest.main()
