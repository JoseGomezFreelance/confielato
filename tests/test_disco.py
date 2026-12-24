# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de `disco.py` que escriben: el informe, el índice y los temporales (T70, N58, N59, N62). Todo en una carpeta temporal."""
import json
import os
import stat
import tempfile
import unittest
from unittest import mock

import _ruta  # noqa: F401
from confielato import disco
from confielato.ajustes import PERMISOS_DE_LA_CARPETA_DE_DATOS, PERMISOS_DE_LOS_FICHEROS
from confielato.disco import anotar_en_el_indice, buscar_temporales, guardar_informe
from confielato.registros import LineaDelIndice

MD = "# informe\nel texto\n"
JS = '{\n  "version_del_formato": 1\n}\n'
SUBCARPETA = "2026-01-02_120000_nodo-x"

SOLO_CON_PERMISOS_DE_UNIX = unittest.skipIf(os.name == "nt", "Windows no guarda los permisos 0700 y 0600: usa otros")


class ConCarpetaDeDatos(unittest.TestCase):

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.datos = os.path.join(carpeta.name, "datos")

    def contenido(self):
        """Todo lo que hay bajo la carpeta de datos: {ruta relativa, con `/` en todos los sistemas: contenido}."""
        salida = {}
        for raiz, _, nombres in os.walk(self.datos):
            for n in nombres:
                ruta = os.path.join(raiz, n)
                with open(ruta, encoding="utf-8") as fichero:
                    salida[os.path.relpath(ruta, self.datos).replace(os.sep, "/")] = fichero.read()
        return salida

    def guardar(self, subcarpeta=SUBCARPETA):
        return guardar_informe(MD, JS, self.datos, subcarpeta)


class PruebasDeT70(ConCarpetaDeDatos):

    def test_T70_un_informe_completo_deja_el_md_y_el_json_y_ningun_temporal(self):
        """Normas: N58. Datos: un informe escrito en la prueba."""
        ruta, aviso = self.guardar()
        self.assertIsNone(aviso)
        self.assertEqual(ruta, os.path.join(self.datos, "informes", SUBCARPETA, "informe.md"))
        self.assertEqual(self.contenido(), {f"informes/{SUBCARPETA}/informe.md": MD, f"informes/{SUBCARPETA}/informe.json": JS})

    def test_T70_el_orden_es_los_dos_temporales_despues_el_json_y_el_md_el_ultimo(self):
        """Normas: N58. Datos: se apuntan las llamadas a `os.replace` y lo que hay en disco en cada una."""
        visto = []
        real = os.replace

        def apuntar(origen, destino):
            visto.append((os.path.basename(origen), os.path.basename(destino), sorted(os.listdir(os.path.dirname(origen)))))
            return real(origen, destino)

        with mock.patch.object(disco.os, "replace", apuntar):
            self.guardar()
        self.assertEqual([(o.endswith(".tmp"), d) for o, d, _ in visto], [(True, "informe.json"), (True, "informe.md")])
        self.assertEqual(len([n for n in visto[0][2] if n.endswith(".tmp")]), 2)  # al renombrar el primero, los dos temporales ya existen
        self.assertNotIn("informe.md", visto[0][2])
        self.assertIn("informe.json", visto[1][2])

    def test_T70_un_corte_en_cada_punto_nunca_deja_un_md_sin_su_json_ni_un_informe_a_medias(self):
        """Normas: N58. Datos: un fallo en cada paso: abrir el segundo temporal, renombrar el json, renombrar el md."""
        for punto, parche in (("segundo temporal", ("os.open", 2)), ("renombrar el json", ("os.replace", 1)), ("renombrar el md", ("os.replace", 2))):
            with self.subTest(punto):
                self.setUp()
                llamadas = {"n": 0}
                real = getattr(disco.os, parche[0].split(".")[1])

                def fallar(*args, _real=real, _hasta=parche[1], _llamadas=llamadas, **kw):
                    _llamadas["n"] += 1
                    if _llamadas["n"] == _hasta:
                        raise KeyboardInterrupt
                    return _real(*args, **kw)

                with mock.patch.object(disco.os, parche[0].split(".")[1], fallar), self.assertRaises(KeyboardInterrupt):
                    self.guardar()
                nombres = {os.path.basename(r) for r in self.contenido()}
                self.assertNotIn("informe.md", nombres)  # el md solo existe si está completo: aquí nunca llegó
                if "informe.json" in nombres:
                    self.assertEqual(self.contenido()[f"informes/{SUBCARPETA}/informe.json"], JS)  # entero, nunca a medias
                self.assertTrue(all(n in ("informe.json",) or n.endswith(".tmp") for n in nombres))

    def test_T70_un_fallo_del_disco_devuelve_ninguno_y_el_aviso_y_no_lanza(self):
        """Normas: N58. Datos: un `OSError` al renombrar."""
        with mock.patch.object(disco.os, "replace", side_effect=OSError("disco lleno")):
            ruta, aviso = self.guardar()
        self.assertIsNone(ruta)
        self.assertIn("disco lleno", aviso)

    def test_T70_una_carpeta_de_datos_que_no_se_puede_usar_devuelve_ninguno_y_el_aviso(self):
        """Normas: N58. Datos: la carpeta de datos es un fichero."""
        with tempfile.NamedTemporaryFile() as fichero:
            ruta, aviso = guardar_informe(MD, JS, fichero.name, SUBCARPETA)
        self.assertIsNone(ruta)
        self.assertTrue(aviso)

    @SOLO_CON_PERMISOS_DE_UNIX
    def test_T70_la_carpeta_de_datos_es_0700_y_los_ficheros_0600(self):
        """Normas: N58, 0.10. Datos: un informe escrito en la prueba."""
        self.guardar()
        for ruta in (self.datos, os.path.join(self.datos, "informes"), os.path.join(self.datos, "informes", SUBCARPETA)):
            self.assertEqual(stat.S_IMODE(os.stat(ruta).st_mode), PERMISOS_DE_LA_CARPETA_DE_DATOS, ruta)
        for ruta in self.contenido():
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.datos, ruta)).st_mode), PERMISOS_DE_LOS_FICHEROS, ruta)

    def test_T70_el_contador_de_los_temporales_no_choca_con_los_que_ya_hay_y_no_los_borra(self):
        """Normas: N58, N62. Datos: dos temporales viejos de una revisión interrumpida, en la misma carpeta."""
        os.makedirs(self.datos)
        for n, texto in ((1, "viejo uno"), (2, "viejo dos")):
            with open(os.path.join(self.datos, f".informe-{n}.tmp"), "w", encoding="utf-8") as fichero:
                fichero.write(texto)
        descriptor, ruta = disco._temporal_nuevo(self.datos)
        os.close(descriptor)
        self.assertEqual(os.path.basename(ruta), ".informe-3.tmp")
        contenido = self.contenido()
        self.assertEqual((contenido[".informe-1.tmp"], contenido[".informe-2.tmp"]), ("viejo uno", "viejo dos"))

    def test_T70_dos_informes_con_el_mismo_nombre_no_se_pisan_y_el_segundo_lleva_dos(self):
        """Normas: N58. Datos: dos revisiones en el mismo segundo."""
        primero, _ = self.guardar()
        segundo, _ = self.guardar()
        self.assertNotEqual(primero, segundo)
        self.assertTrue(segundo.endswith(os.path.join(f"{SUBCARPETA}-2", "informe.md")))
        tercero, _ = self.guardar()
        self.assertIn(f"{SUBCARPETA}-3", tercero)
        self.assertEqual(self.contenido()[f"informes/{SUBCARPETA}/informe.md"], MD)

    def test_T70_el_programa_no_borra_nada(self):
        """Normas: N58. Datos: ni `os.remove`, ni `unlink`, ni `rmtree`, ni `rmdir` en `disco.py`."""
        import ast
        with open(disco.__file__, encoding="utf-8") as fichero:
            arbol = ast.parse(fichero.read())
        nombres = {n.attr for n in ast.walk(arbol) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(arbol) if isinstance(n, ast.Name)}
        for prohibido in ("remove", "unlink", "rmtree", "rmdir", "removedirs"):
            self.assertNotIn(prohibido, nombres)

    def test_T70_el_nombre_de_la_subcarpeta_no_puede_salirse_de_informes(self):
        """Normas: N58. Datos: una subcarpeta con `..` y una con barra."""
        for malo in ("../fuera", "a/b", "/abs", ".."):
            with self.subTest(malo):
                ruta, aviso = self.guardar(malo)
                self.assertIsNone(ruta)
                self.assertTrue(aviso)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.datos), "fuera")))


class PruebasDeLosTemporales(ConCarpetaDeDatos):

    def test_N62_los_temporales_se_enumeran_a_cualquier_profundidad_con_ruta_tamano_y_fecha(self):
        """Normas: N62. Datos: tres temporales y un fichero que no lo es."""
        for relativa, texto in ((".informe-1.tmp", "uno"), ("a/.informe-2.tmp", "dos dos"), ("a/b/c/.informe-9.tmp", "x"), ("a/informe.md", "no es temporal")):
            ruta = os.path.join(self.datos, "informes", relativa)
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "w", encoding="utf-8") as fichero:
                fichero.write(texto)
        encontrados, no_vistos = buscar_temporales(self.datos)
        self.assertEqual(no_vistos, [])
        self.assertEqual([(os.path.relpath(r, os.path.join(self.datos, "informes")).replace(os.sep, "/"), t) for r, t, _ in encontrados],
                         [(".informe-1.tmp", 3), ("a/.informe-2.tmp", 7), ("a/b/c/.informe-9.tmp", 1)])
        self.assertTrue(all(isinstance(f, float) for _, _, f in encontrados))

    def test_N62_solo_son_temporales_los_que_empiezan_y_acaban_como_un_temporal(self):
        """Normas: N62. Datos: un nombre que solo empieza como uno y otro que solo acaba como uno."""
        for nombre in (".informe-1.txt", "otro-1.tmp", ".informe-1.tmp"):
            ruta = os.path.join(self.datos, "informes", nombre)
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "w", encoding="utf-8") as fichero:
                fichero.write("x")
        self.assertEqual([os.path.basename(r) for r, _, _ in buscar_temporales(self.datos)[0]], [".informe-1.tmp"])

    def test_N62_sin_carpeta_o_sin_temporales_la_lista_esta_vacia_y_no_lanza(self):
        """Normas: N62. Datos: una carpeta que no existe y una vacía."""
        self.assertEqual(buscar_temporales(self.datos), ([], []))
        os.makedirs(os.path.join(self.datos, "informes"))
        self.assertEqual(buscar_temporales(self.datos), ([], []))

    def test_N62_un_temporal_cuyo_stat_falla_se_dice_y_no_se_calla(self):
        """Normas: N62. Datos: un temporal cuyo `stat` falla (se falsea el fallo)."""
        ruta = os.path.join(self.datos, "informes", ".informe-1.tmp")
        os.makedirs(os.path.dirname(ruta))
        with open(ruta, "w", encoding="utf-8") as fichero:
            fichero.write("x")
        real = os.stat

        def stat(r, *a, **k):
            if str(r) == ruta:
                raise PermissionError("sin permiso")
            return real(r, *a, **k)
        with mock.patch.object(disco.os, "stat", stat):
            encontrados, no_vistos = buscar_temporales(self.datos)
        self.assertEqual(encontrados, [])
        self.assertEqual([(r, "sin permiso" in m) for r, m in no_vistos], [(ruta, True)])

    def test_N62_una_carpeta_que_no_se_puede_recorrer_se_dice_y_no_se_calla(self):
        """Normas: N62. Datos: una subcarpeta de `informes/` que `scandir` no deja abrir (se falsea el fallo)."""
        cerrada = os.path.join(self.datos, "informes", "cerrada")
        os.makedirs(cerrada)
        os.makedirs(os.path.join(self.datos, "informes", "abierta"))
        with open(os.path.join(self.datos, "informes", "abierta", ".informe-1.tmp"), "w", encoding="utf-8") as fichero:
            fichero.write("x")
        real = os.scandir

        def scandir(r=os.curdir):
            if str(r) == cerrada:
                raise PermissionError(13, "sin permiso", cerrada)  # como el de verdad: con el nombre de lo que no se abre
            return real(r)
        with mock.patch.object(disco.os, "scandir", scandir):
            encontrados, no_vistos = buscar_temporales(self.datos)
        self.assertEqual([os.path.basename(r) for r, _, _ in encontrados], [".informe-1.tmp"])
        self.assertEqual([(r, "sin permiso" in m) for r, m in no_vistos], [(cerrada, True)])

    def test_N62_buscar_temporales_no_abre_ni_renombra_ni_borra_nada(self):
        """Normas: N62. Datos: un temporal."""
        ruta = os.path.join(self.datos, "informes", ".informe-1.tmp")
        os.makedirs(os.path.dirname(ruta))
        with open(ruta, "w", encoding="utf-8") as fichero:
            fichero.write("intacto")
        antes = (os.stat(ruta).st_mtime_ns, os.stat(ruta).st_size)
        buscar_temporales(self.datos)
        self.assertEqual(self.contenido(), {"informes/.informe-1.tmp": "intacto"})
        self.assertEqual(antes, (os.stat(ruta).st_mtime_ns, os.stat(ruta).st_size))


class PruebasDelIndice(ConCarpetaDeDatos):

    LINEA = LineaDelIndice(fecha="2026-01-02 12:00:00", huella="a" * 64, nombre="nodo-x", veredicto="PUEDE PASAR", ruta_del_informe="/x/informe.md")

    def test_N58_cada_revision_anade_una_linea_json_al_indice(self):
        """Normas: N58. Datos: dos líneas."""
        self.assertTrue(anotar_en_el_indice(self.LINEA, self.datos))
        self.assertTrue(anotar_en_el_indice(LineaDelIndice(fecha="2026-01-02 13:00:00", huella="b" * 64, nombre="otro", veredicto="cancelada", ruta_del_informe="/y"), self.datos))
        lineas = self.contenido()["indice.jsonl"].splitlines()
        self.assertEqual(len(lineas), 2)
        self.assertEqual(json.loads(lineas[0]), {"fecha": "2026-01-02 12:00:00", "huella": "a" * 64, "nombre": "nodo-x", "veredicto": "PUEDE PASAR", "ruta_del_informe": "/x/informe.md"})
        self.assertEqual(json.loads(lineas[1])["veredicto"], "cancelada")

    def test_N58_el_indice_guarda_las_letras_con_tilde_tal_cual(self):
        """Normas: N58. Datos: un nodo con eñe."""
        anotar_en_el_indice(LineaDelIndice(fecha="f", huella="h", nombre="nodo-ñandú", veredicto="v", ruta_del_informe="r"), self.datos)
        self.assertIn("ñandú", self.contenido()["indice.jsonl"])

    @SOLO_CON_PERMISOS_DE_UNIX
    def test_N58_el_indice_es_0600(self):
        """Normas: N58. Datos: un índice nuevo."""
        anotar_en_el_indice(self.LINEA, self.datos)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.datos, "indice.jsonl")).st_mode), PERMISOS_DE_LOS_FICHEROS)

    def test_N58_una_carpeta_inutilizable_da_falso_sin_lanzar(self):
        """Normas: N58. Datos: una carpeta de datos que es un fichero."""
        with tempfile.NamedTemporaryFile() as fichero:
            self.assertFalse(anotar_en_el_indice(self.LINEA, fichero.name))


if __name__ == "__main__":
    unittest.main()


# --- T71, T72, T75: lo que `principal` deja en la carpeta de datos --------------------------------------------------------------

from _falsos import Escenario as _Escenario
from _falsos import informes_guardados as _informes_guardados
from _falsos import lanzar as _lanzar
from _falsos import leer_informes as _leer_informes
from _falsos import red_de_un_nodo_normal as _red_normal


class PruebasDeLoQueQuedaEnLaCarpetaDeDatos(unittest.TestCase):
    def test_T71_una_carpeta_de_datos_inutilizable_no_tumba_la_revision_y_el_informe_sale_por_pantalla(self):
        """Normas: N58. Datos: carpeta sin permiso."""
        e = _Escenario(self)
        e.datos = os.path.join(e.base, "ocupada", "datos")
        with open(os.path.join(e.base, "ocupada"), "w") as fichero:
            fichero.write("un fichero donde debería haber una carpeta")
        f = e.fronteras()
        self.assertEqual(_lanzar(e.peticion(sin_red=True), f), 0)
        pantalla = f.terminal.todo()
        self.assertIn("No se ha podido guardar el informe (", pantalla)
        self.assertIn("Va aquí entero:", pantalla)
        self.assertIn("# nodo-ejemplo · ", pantalla)

    def test_T72_la_carpeta_de_datos_solo_tiene_informes_e_indice(self):
        """Normas: N59. Datos: MZ01, MA10."""
        e = _Escenario(self)
        f = e.fronteras(red=_red_normal())
        self.assertEqual(_lanzar(e.peticion(repositorio="autor-ejemplo/nodo-ejemplo"), f), 0)
        nombres = set()
        for carpeta, _, ficheros in os.walk(e.datos):
            nombres.update(ficheros)
        self.assertEqual(nombres, {"informe.md", "informe.json", "indice.jsonl"})
        for informe in _leer_informes(e.datos).values():
            self.assertNotIn("Authorization", informe)
        for carpeta in _informes_guardados(e.datos):
            with open(os.path.join(e.datos, "informes", carpeta, "informe.json"), encoding="utf-8") as fichero:
                self.assertNotIn('"cuerpo"', fichero.read())

    def test_T75_los_temporales_se_enumeran_con_ruta_tamano_y_fecha_y_no_se_tocan(self):
        """Normas: N62. Datos: carpeta temporal con tres temporales."""
        e = _Escenario(self)
        puestos = []
        for sub, contador in (("2026-01-01_120000_a", 1), ("2026-01-01_120000_a/dentro", 2), ("otra/mas/hondo", 3)):
            carpeta = os.path.join(e.datos, "informes", *sub.split("/"))
            os.makedirs(carpeta)
            ruta = os.path.join(carpeta, f".informe-{contador}.tmp")
            with open(ruta, "w") as fichero:
                fichero.write("x" * contador)
            puestos.append(ruta)
        f = e.fronteras()
        self.assertEqual(_lanzar(e.peticion(sin_red=True), f), 0)
        for informe in _leer_informes(e.datos, "nodo-ejemplo").values():
            for ruta in puestos:
                self.assertIn(ruta, informe)
            self.assertIn("temporal sin renombrar de una revisión interrumpida; ConFielato no lo borra", informe)
        for ruta in puestos:
            self.assertTrue(os.path.exists(ruta))
        with open(os.path.join(e.datos, "indice.jsonl"), encoding="utf-8") as fichero:
            self.assertNotIn("2026-01-01_120000_a", fichero.read())  # no cuentan como informes

    def test_T75_sin_temporales_no_se_dice_nada(self):
        """Normas: N62. Datos: ninguno."""
        e = _Escenario(self)
        f = e.fronteras()
        self.assertEqual(_lanzar(e.peticion(sin_red=True), f), 0)
        for informe in _leer_informes(e.datos).values():
            self.assertNotIn("temporal sin renombrar", informe)
