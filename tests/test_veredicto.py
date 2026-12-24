# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de `veredicto.py`: T63 (las ocho reglas de 0.7) y T64 (una mirada que falta no absuelve, N55).

Los datos se juntan como dice la tabla «Cómo se juntan» de 0.16: las miradas salen de las funciones reales de cada módulo.
"""
import unittest

import _ruta  # noqa: F401
from confielato.analisis_codigo import analizar_fichero
from confielato.compatibilidad import comparar_con_la_casa, dependencias_del_nodo, mirada_de_compatibilidad
from confielato.forma import hallazgos_del_zip
from confielato.registros import Afirmaciones, FicheroDelZip, Hallazgo, Mirada, ZipLeido
from confielato.reputacion import leer_estado_del_registro, mirada_de_reputacion, senales_de_reputacion
from confielato.veredicto import decidir
from test_compatibilidad import casa_base, zip_de
from test_reputacion import HOY, MISMO, OTRO_REPOSITORIO, autor_viejo, registro_de, repo_sano

PUEDE, REPAROS, NO_LO_DEJES, NO_SE_PUEDE = "PUEDE PASAR", "PASA CON REPAROS", "NO LO DEJES PASAR", "NO SE PUEDE DECIDIR"


def hallazgo(gravedad, familia="F3", fichero="nodo/x.py", rasgos=(), que_es="algo"):
    return Hallazgo(familia=familia, gravedad=gravedad, que_es=que_es, por_que_importa="", que_seria_normal="", que_abrir="", norma="N00",
                    fichero=fichero, rasgos=list(rasgos))


def tecnica(*hallazgos, estado="hecha"):
    return Mirada(nombre="tecnica", estado=estado, hallazgos=list(hallazgos))


def reputacion(afirmaciones=MISMO, registro=None, **datos):
    """La mirada de reputación real, con GitHub y registro sanos salvo lo que se cambie."""
    cuerpos = {"repositorio": repo_sano(), "autor": autor_viejo()}
    cuerpos.update(datos)
    estado = leer_estado_del_registro(registro or registro_de())
    return mirada_de_reputacion(senales_de_reputacion(cuerpos["repositorio"], cuerpos["autor"], estado, afirmaciones, HOY), afirmaciones)


def reputacion_debil():
    return reputacion(repositorio=repo_sano(stargazers_count=0), autor=autor_viejo(created_at="2025-12-08T00:00:00Z"))


def compatibilidad(archivos=None, casa=None, requires=None):
    casa = casa or casa_base()
    return mirada_de_compatibilidad(comparar_con_la_casa(dependencias_del_nodo(zip_de(archivos or {"requirements.txt": "numpy\n"})), casa), casa, requires)


def limpias():
    return [tecnica(), reputacion(), compatibilidad()]


def con(miradas, **cambios):
    """La lista de miradas con unas cambiadas por nombre."""
    return [cambios.get(m.nombre, m) for m in miradas]


class PruebasDeT63(unittest.TestCase):

    def test_T63_regla_8_nada_de_lo_anterior_puede_pasar(self):
        """Normas: N54. Datos: MZ01 con MA01 y MB01."""
        v = decidir(limpias())
        self.assertEqual((v.texto, v.regla), (PUEDE, 8))
        self.assertTrue(v.porque)
        self.assertEqual(v.miradas_sin_hacer, [])

    def test_T63_regla_7_un_reparo_de_cualquier_mirada_pasa_con_reparos(self):
        """Normas: N54. Datos: MZ15; MZ37 con MA01 y MB01; MZ01 con MA04 (técnica limpia, autor nuevo)."""
        casos = {
            "técnico": con(limpias(), tecnica=tecnica(hallazgo("reparo"))),
            "reputación débil sola": con(limpias(), reputacion=reputacion_debil()),
            "archivado": con(limpias(), reputacion=reputacion(repositorio=repo_sano(archived=True))),
            "condición sin leer": con(limpias(), compatibilidad=compatibilidad({"requirements.txt": "numpy>>=2\n"})),
            "cambia un paquete": con(limpias(), compatibilidad=compatibilidad({"requirements.txt": "pillow>=11\n"})),
            "un fork": con(limpias(), reputacion=reputacion(Afirmaciones(z="o/r", u="o/r", r="c/d", relacion="fork"))),
            "sin verificar": con(limpias(), reputacion=reputacion(Afirmaciones(z="o/r", u="o/r", r="c/d", relacion="no_consta"))),
            "no comparable": con(limpias(), reputacion=reputacion(Afirmaciones(z="https://gitlab.com/p/r", u="o/r", r=None, relacion="no_comparable"))),
            "install.py ilegible": con(limpias(), compatibilidad=compatibilidad({"install.py": "import os\nos.system('pip install ' + x)\n"})),
        }
        for nombre, miradas in casos.items():
            with self.subTest(nombre):
                v = decidir(miradas)
                self.assertEqual((v.texto, v.regla), (REPAROS, 7))

    def test_T63_regla_7_dice_cuantos_reparos_y_el_primero(self):
        """Normas: N54. Datos: dos reparos escritos en la prueba."""
        v = decidir(con(limpias(), tecnica=tecnica(hallazgo("reparo", que_es="uno"), hallazgo("reparo", que_es="otro"))))
        self.assertIn("2 reparos", v.porque)
        self.assertIn("uno", v.porque)

    def test_T63_las_notas_no_son_reparos(self):
        """Normas: N54. Datos: notas escritas en la prueba y la nota de `Pending`."""
        self.assertEqual(decidir(con(limpias(), tecnica=tecnica(hallazgo("nota"), hallazgo("nota")))).regla, 8)
        pendiente = reputacion(registro=registro_de(version="NodeVersionStatusPending"))
        self.assertEqual(decidir(con(limpias(), reputacion=pendiente)).regla, 8)

    def test_T63_regla_6_dos_reparos_de_familias_distintas_en_codigo_que_corre_solo_y_reputacion_debil(self):
        """Normas: N54. Datos: MZ37 con MA04."""
        dos = tecnica(hallazgo("reparo", "F3", "nodo/__init__.py", ["corre_solo"]), hallazgo("reparo", "F6", "nodo/install.py", ["corre_solo"]))
        v = decidir(con(limpias(), tecnica=dos, reputacion=reputacion_debil()))
        self.assertEqual((v.texto, v.regla), (NO_LO_DEJES, 6))
        self.assertIn("F3", v.porque)
        self.assertIn("F6", v.porque)

    def test_T63_regla_6_no_se_dispara_si_falta_algo(self):
        """Normas: N54. Datos: MZ37 con MA04 y variantes."""
        solo = lambda *hs: con(limpias(), tecnica=tecnica(*hs), reputacion=reputacion_debil())
        corre = lambda familia: hallazgo("reparo", familia, "nodo/__init__.py", ["corre_solo"])
        casos = {
            "la misma familia dos veces": solo(corre("F3"), corre("F3")),
            "un solo reparo": solo(corre("F3")),
            "dos familias pero no corre solo": solo(hallazgo("reparo", "F3"), hallazgo("reparo", "F6")),
            "una corre solo y la otra no": solo(corre("F3"), hallazgo("reparo", "F6")),
            "notas en código que corre solo": solo(hallazgo("nota", "F3", rasgos=["corre_solo"]), hallazgo("nota", "F6", rasgos=["corre_solo"])),
        }
        for nombre, miradas in casos.items():
            with self.subTest(nombre):
                self.assertEqual(decidir(miradas).regla, 7)
        dos = tecnica(corre("F3"), corre("F6"))
        self.assertEqual(decidir(con(limpias(), tecnica=dos)).regla, 7)  # sin reputación débil
        sin_mirar = Mirada("reputacion", "no_mirada", "sin red")
        v = decidir(con(limpias(), tecnica=dos, reputacion=sin_mirar))  # no se puede llamar débil lo que no se ha mirado
        self.assertEqual(v.regla, 7)

    def test_T63_regla_5_encaje_con_que_choca_y_con_quien(self):
        """Normas: N54, N38. Datos: MZ28 en CASA-BASE."""
        v = decidir(con(limpias(), compatibilidad=compatibilidad({"requirements.txt": "numpy>=2\n"})))
        self.assertEqual((v.texto, v.regla), (NO_LO_DEJES, 5))
        self.assertIn("por encaje", v.porque)
        self.assertIn("nodo-instalado-a", v.porque)
        v = decidir(con(limpias(), compatibilidad=compatibilidad(requires=">=1.0")))
        self.assertEqual((v.texto, v.regla), (NO_LO_DEJES, 5))
        self.assertIn("requires-comfyui", v.porque)

    def test_T63_regla_4_un_grave_tecnico_no_lo_compensa_la_buena_reputacion(self):
        """Normas: N54. Datos: MZ17 con MA01 y MB01."""
        v = decidir(con(limpias(), tecnica=tecnica(hallazgo("grave", que_es="ejecuta lo que baja"))))
        self.assertEqual((v.texto, v.regla), (NO_LO_DEJES, 4))
        self.assertIn("ejecuta lo que baja", v.porque)

    def test_T63_un_grave_de_compatibilidad_o_de_reputacion_sin_rasgo_no_es_de_la_regla_4(self):
        """Normas: N54. Datos: un grave escrito en la prueba en la mirada de compatibilidad."""
        v = decidir(con(limpias(), compatibilidad=Mirada("compatibilidad", "hecha", None, [hallazgo("grave", "C", rasgos=["encaje"])])))
        self.assertEqual(v.regla, 5)

    def test_T63_regla_3_posible_suplantacion(self):
        """Normas: N54. Datos: MZ34 con MA08."""
        v = decidir(con(limpias(), reputacion=reputacion(OTRO_REPOSITORIO)))
        self.assertEqual((v.texto, v.regla), (NO_LO_DEJES, 3))
        self.assertIn("sin parentesco", v.porque)

    def test_T63_regla_2_el_registro_lo_marca_aunque_el_repositorio_sea_otro(self):
        """Normas: N54, N50. Datos: MZ01 con MB02."""
        for cambios in (dict(estado_del_nodo="NodeStatusBanned"), dict(estado_del_nodo="NodeStatusDeleted"), dict(editor="PublisherStatusBanned"),
                        dict(version="NodeVersionStatusBanned"), dict(version="NodeVersionStatusFlagged")):
            for afirmaciones in (MISMO, OTRO_REPOSITORIO):
                with self.subTest(cambios=cambios, r=afirmaciones.r):
                    v = decidir(con(limpias(), reputacion=reputacion(afirmaciones, registro_de(**cambios))))
                    self.assertEqual((v.texto, v.regla), (NO_LO_DEJES, 2))
                    self.assertIn("marca", v.porque)

    def test_T63_regla_1_no_se_pudo_leer_lo_esencial(self):
        """Normas: N54. Datos: MZ09 (un fichero cifrado) y MZ10 (zip ilegible)."""
        cifrado = ZipLeido(raiz="n/", ficheros=[FicheroDelZip(ruta="n/x.py", cifrado=True)])
        con_cifrado = Mirada("tecnica", "hecha", None, hallazgos_del_zip(cifrado))
        ilegible = Mirada("tecnica", "no_mirada", "la lista de entradas del zip no se pudo leer")
        for nombre, miradas in {"cifrado": con(limpias(), tecnica=con_cifrado), "zip ilegible": con(limpias(), tecnica=ilegible)}.items():
            with self.subTest(nombre):
                v = decidir(miradas)
                self.assertEqual((v.texto, v.regla), (NO_SE_PUEDE, 1))
        self.assertIn("cifrad", decidir(con(limpias(), tecnica=con_cifrado)).porque)
        self.assertIn("lista", decidir(con(limpias(), tecnica=ilegible)).porque)

    def test_T63_un_zip_con_ficheros_cifrados_da_no_se_puede_decidir(self):
        """Normas: N54, N06. Datos: MZ09 con la mirada técnica hecha con el resto del zip."""
        zip_cifrado = ZipLeido(raiz="n/", ficheros=[FicheroDelZip(ruta="n/__init__.py", contenido=b"NODE_CLASS_MAPPINGS = {}\n"), FicheroDelZip(ruta="n/secreto.py", cifrado=True)])
        hallazgos = hallazgos_del_zip(zip_cifrado) + analizar_fichero("n/__init__.py", "NODE_CLASS_MAPPINGS = {}\n", corre_solo=True)
        v = decidir(con(limpias(), tecnica=Mirada("tecnica", "hecha", None, hallazgos)))
        self.assertEqual((v.texto, v.regla), (NO_SE_PUEDE, 1))

    def test_T63_sin_ninguna_mirada_no_se_puede_decidir_y_sin_la_tecnica_tampoco(self):
        """Normas: N54, N55. Datos: listas de miradas incompletas."""
        self.assertEqual((decidir([]).texto, decidir([]).regla), (NO_SE_PUEDE, 1))
        sin_tecnica = [m for m in limpias() if m.nombre != "tecnica"]
        self.assertEqual((decidir(sin_tecnica).texto, decidir(sin_tecnica).regla), (NO_SE_PUEDE, 1))

    def test_T63_gana_la_primera_regla_que_se_cumple(self):
        """Normas: N54. Datos: cada disparador junto con los de las reglas de más abajo."""
        cifrado = Mirada("tecnica", "hecha", None, hallazgos_del_zip(ZipLeido(raiz="n/", ficheros=[FicheroDelZip(ruta="n/x.py", cifrado=True)])))
        dos = [hallazgo("reparo", "F3", "nodo/__init__.py", ["corre_solo"]), hallazgo("reparo", "F6", "nodo/__init__.py", ["corre_solo"])]
        disparadores = [  # (regla, lo que cambia con respecto a una revisión limpia)
            (1, dict(tecnica=cifrado)),
            (2, dict(reputacion=reputacion(OTRO_REPOSITORIO, registro_de("NodeStatusBanned")))),
            (3, dict(reputacion=reputacion(OTRO_REPOSITORIO))),
            (4, dict(tecnica=tecnica(hallazgo("grave")))),
            (5, dict(compatibilidad=compatibilidad({"requirements.txt": "numpy>=2\n"}))),
            (6, dict(tecnica=tecnica(*dos), reputacion=reputacion_debil())),
            (7, dict(tecnica=tecnica(hallazgo("reparo")))),
        ]
        for i, (regla, cambios) in enumerate(disparadores):
            miradas = con(limpias(), **{k: v for _, c in reversed(disparadores[i:]) for k, v in c.items()})
            with self.subTest(regla=regla):
                self.assertEqual(decidir(miradas).regla, regla)

    def test_T63_el_orden_de_la_lista_de_miradas_no_cambia_el_veredicto(self):
        """Normas: N54. Datos: una revisión con un grave técnico."""
        miradas = con(limpias(), tecnica=tecnica(hallazgo("grave")))
        self.assertEqual(decidir(list(reversed(miradas))).regla, decidir(miradas).regla)

    def test_T63_una_mirada_con_un_nombre_que_no_se_conoce_no_tumba_nada(self):
        """Normas: N54. Datos: una cuarta mirada (0.7, borde)."""
        v = decidir(limpias() + [Mirada("ensayo", "hecha", None, [hallazgo("reparo")])])
        self.assertEqual(v.regla, 7)  # las miradas son una lista: lo que traiga se lee igual


class PruebasDeT64(unittest.TestCase):

    def test_T64_sin_red_la_reputacion_queda_sin_mirar_y_el_veredicto_lo_lleva_escrito(self):
        """Normas: N55, N53. Datos: MZ01 sin red."""
        sin_red = Mirada("reputacion", "no_mirada", "sin red: no me conecto a nada")
        v = decidir(con(limpias(), reputacion=sin_red))
        self.assertEqual((v.texto, v.regla), (PUEDE, 8))
        self.assertEqual(v.porque, "reputación sin mirar")
        self.assertEqual(v.miradas_sin_hacer, ["reputacion"])
        self.assertEqual(v.estados, {"tecnica": "hecha", "reputacion": "no_mirada", "compatibilidad": "hecha"})

    def test_T64_una_casa_leida_a_medias_deja_la_compatibilidad_a_medias_en_el_veredicto(self):
        """Normas: N55. Datos: CASA-BASE parcial."""
        parcial = compatibilidad(casa=casa_base(es_parcial=True, no_leido=[("el entorno", "sin permiso")]))
        v = decidir(con(limpias(), compatibilidad=parcial))
        self.assertEqual((v.texto, v.regla), (PUEDE, 8))
        self.assertIn("compatibilidad a medias", v.porque)
        self.assertEqual((v.miradas_sin_hacer, v.estados["compatibilidad"]), (["compatibilidad"], "parcial"))

    def test_T64_las_miradas_que_faltan_se_dicen_tambien_con_reparos_y_graves(self):
        """Normas: N55. Datos: reparos y graves con la reputación sin mirar."""
        sin_red = Mirada("reputacion", "no_mirada", "sin red")
        for tec, regla in ((tecnica(hallazgo("reparo")), 7), (tecnica(hallazgo("grave")), 4)):
            v = decidir(con(limpias(), tecnica=tec, reputacion=sin_red))
            self.assertEqual(v.regla, regla)
            self.assertTrue(v.porque.endswith("reputación sin mirar"))
            self.assertEqual(v.miradas_sin_hacer, ["reputacion"])

    def test_T64_con_todo_mirado_no_se_dice_que_falte_nada_y_los_tres_estados_salen(self):
        """Normas: N55. Datos: MZ01 con MA01 y MB01."""
        v = decidir(limpias())
        self.assertEqual(v.estados, {"tecnica": "hecha", "reputacion": "hecha", "compatibilidad": "hecha"})
        self.assertNotIn("sin mirar", v.porque)

    def test_T64_las_dos_que_faltan_se_dicen_las_dos(self):
        """Normas: N55. Datos: sin red y con la casa a medias."""
        sin_red = Mirada("reputacion", "no_mirada", "sin red")
        parcial = compatibilidad(casa=casa_base(es_parcial=True))
        v = decidir(con(limpias(), reputacion=sin_red, compatibilidad=parcial))
        self.assertEqual(sorted(v.miradas_sin_hacer), ["compatibilidad", "reputacion"])
        self.assertIn("reputación sin mirar", v.porque)
        self.assertIn("compatibilidad a medias", v.porque)

    def test_T64_una_mirada_tecnica_parcial_tambien_se_dice(self):
        """Normas: N55. Datos: una mirada técnica con un fichero sin leer."""
        v = decidir(con(limpias(), tecnica=tecnica(estado="parcial")))
        self.assertEqual((v.regla, v.miradas_sin_hacer), (8, ["tecnica"]))
        self.assertIn("mirada técnica a medias", v.porque)


class PruebasDeLoQueCorreSolo(unittest.TestCase):

    def test_T63_el_analisis_marca_lo_que_esta_en_un_fichero_que_corre_solo(self):
        """Normas: N54, 0.6. Datos: el mismo texto analizado con y sin `corre_solo`."""
        texto = "import socket\ns = socket.socket()\ns.connect(('example.com', 80))\n"
        corre = analizar_fichero("nodo/__init__.py", texto, corre_solo=True)
        no_corre = analizar_fichero("nodo/otro.py", texto, corre_solo=False)
        self.assertTrue(corre and all("corre_solo" in h.rasgos for h in corre))
        self.assertTrue(no_corre and not any("corre_solo" in h.rasgos for h in no_corre))

    def test_T63_un_fichero_de_una_carpeta_de_contexto_que_corre_solo_sigue_marcado(self):
        """Normas: N54, N17. Datos: un hallazgo rebajado por carpeta que corre solo."""
        h = analizar_fichero("nodo/tests/x.py", "import socket\n", corre_solo=True)
        self.assertTrue(all("corre_solo" in x.rasgos for x in h))

    def test_T63_el_porque_de_los_reparos_cuenta_uno_en_singular_y_varios_en_plural(self):
        """Normas: N53. Datos: una mirada técnica con un reparo y otra con dos."""
        uno = decidir(con(limpias(), tecnica=tecnica(hallazgo("reparo", que_es="el primero"))))
        dos = decidir(con(limpias(), tecnica=tecnica(hallazgo("reparo", que_es="el primero"), hallazgo("reparo", que_es="el segundo"))))
        self.assertEqual(uno.porque, "1 reparo: el primero")
        self.assertEqual(dos.porque, "2 reparos: el primero")


if __name__ == "__main__":
    unittest.main()
