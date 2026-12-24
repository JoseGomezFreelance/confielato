# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de `informe.py`: T25, T26, T27, T69 y T84 a T86 (0.4, 0.10, 5.3, N21, N22, N23, N36, N57)."""
import json
import os
import unittest
from dataclasses import fields

import _ruta  # noqa: F401
from _casas import fabricar_entorno, fabricar_nodo
from _falsos import Escenario, lanzar, leer_informes, red_de_un_nodo_normal
from confielato.ajustes import VERSION_DEL_FORMATO_DEL_INFORME
from confielato.analisis_codigo import analizar_fichero, juntar_por_familia_y_fichero
from confielato.informe import armar_informe, armar_informe_cancelado, linea_interrumpido
from confielato.registros import Afirmaciones, Casa, Dependencia, Descarga, FormaDeNodo, Hallazgo, Informe, Mirada, Reputacion, RespuestaDeRed, Veredicto

FRASES_DE_PARECE_SEGURO = ("parece seguro", "es seguro", "es de fiar", "no hay ningún problema", "sin ningún riesgo", "todo en orden", "no se ha encontrado nada")
CLAVE = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2"


def hallazgo(gravedad="reparo", que_es="Abre un socket.", **mas):
    datos = dict(familia="F3", gravedad=gravedad, que_es=que_es, por_que_importa="Puede hablar con fuera.", que_seria_normal="Un nodo no abre sockets.",
                 que_abrir="La línea indicada.", norma="N13", fichero="nodo/__init__.py", lineas=[3], evidencias=["s.connect(('x', 80))"])
    datos.update(mas)
    return Hallazgo(**datos)


def informe_limpio(**cambios):
    """Un informe de un zip limpio: las tres miradas hechas y sin un solo hallazgo (MZ01)."""
    datos = dict(fecha="2026-01-02 12:00:00", nombre_del_nodo="nodo-limpio", huella_del_zip="a" * 64,
                 veredicto=Veredicto(texto="PUEDE PASAR", regla=8, porque="nada de lo anterior", miradas_sin_hacer=[], estados={"tecnica": "hecha", "reputacion": "hecha", "compatibilidad": "hecha"}),
                 miradas=[Mirada(nombre="tecnica"), Mirada(nombre="reputacion"), Mirada(nombre="compatibilidad")],
                 forma=FormaDeNodo(resultado="nodo"), casa=Casa(version_del_nucleo="0.9.9", version_de_python="3.12.1"))
    datos.update(cambios)
    return Informe(**datos)


def informe_completo():
    """Un informe con de todo: hallazgos de las tres familias, descargas, conexiones, dependencias y reputación."""
    tecnica = Mirada(nombre="tecnica", hallazgos=[hallazgo("grave", "Abre un socket a una IP."), hallazgo("nota", "Importa `socket`.", rebajado_por="está en una carpeta de pruebas")])
    compat = Mirada(nombre="compatibilidad", estado="parcial", motivo="la casa no se leyó entera: ", hallazgos=[hallazgo("reparo", "Pide cambiar `numpy` de 1.26 a 2.0.", familia="C", norma="N38")])
    reputacion = Mirada(nombre="reputacion", hallazgos=[hallazgo("nota", "El repositorio está archivado.", familia="R", norma="N51")])
    descargas = [Descarga(fichero="nodo/__init__.py", linea=7, direccion="https://huggingface.co/x/y/resolve/main/m.ckpt", que_es="pesos_con_pickle", de_quien="sitio_de_pesos",
                          fijada=False, que_hace="cargar", gravedad="nota", regla="pesos con *pickle* que se cargan con protección: se tratan como un dato", lineas=[7])]
    conexiones = [RespuestaDeRed(destino="api.github.com", ruta="/repos/o/r", para_que="repositorio", codigo=200, tamano=1234, limite_restante=58, cuerpo={"secreto_del_cuerpo": "NO SE GUARDA"}),
                  RespuestaDeRed(destino="registry.comfy.org", ruta="/nodes/x", para_que="registro", codigo=404, tamano=0, limite_restante=None)]
    dependencias = [Dependencia(nombre="numpy", condicion=">=2", origen="requirements", fichero="requirements.txt", linea=1, estado="hay_que_cambiar", cambiar_de="1.26", cambiar_a="2.0"),
                    Dependencia(nombre="algo-nuevo", condicion="", origen="requirements", fichero="requirements.txt", linea=2, estado="se_instalaria")]
    return informe_limpio(veredicto=Veredicto(texto="NO LO DEJES PASAR", regla=4, porque="1 grave: Abre un socket a una IP. · compatibilidad a medias", miradas_sin_hacer=["compatibilidad"],
                                              estados={"tecnica": "hecha", "reputacion": "hecha", "compatibilidad": "parcial"}),
                          miradas=[tecnica, reputacion, compat], descargas=descargas, no_mirado=[("el fichero nodo/x.bin", "es demasiado grande")], conexiones=conexiones,
                          dependencias=dependencias, reputacion=Reputacion(estado="hecha", senales={"autor_nuevo": "no", "repositorio_nuevo": "si"}, estado_de_la_ultima_version="NodeVersionStatusActive"),
                          afirmaciones=Afirmaciones(z="o/r", u="o/r", r="o/r", relacion="mismo"))


class PruebasDeT27(unittest.TestCase):

    def test_T27_el_informe_de_un_zip_limpio_no_dice_que_parece_seguro(self):
        """Normas: N23. Datos: MZ01, el nodo limpio, con las tres miradas hechas."""
        md, js = armar_informe(informe_limpio())
        for frase in FRASES_DE_PARECE_SEGURO:
            with self.subTest(frase=frase):
                self.assertNotIn(frase, md.lower())
                self.assertNotIn(frase, js.lower())

    def test_T27_lo_que_no_he_podido_mirar_va_siempre_aunque_este_vacio(self):
        """Normas: N23. Datos: MZ01."""
        md, _ = armar_informe(informe_limpio())
        self.assertIn("## Lo que no he podido mirar", md)
        trozo = md.split("## Lo que no he podido mirar")[1]
        self.assertTrue(trozo.strip())  # dice algo, aunque no haya nada que declarar

    def test_T27_las_miradas_que_no_estan_hechas_y_lo_no_mirado_salen_en_ese_apartado(self):
        """Normas: N23, N55. Datos: informe completo (compatibilidad a medias, un fichero sin leer)."""
        md, _ = armar_informe(informe_completo())
        trozo = md.split("## Lo que no he podido mirar")[1]
        self.assertIn("nodo/x.bin", trozo)
        self.assertIn("es demasiado grande", trozo)
        self.assertIn("compatibilidad", trozo)
        self.assertIn("la casa no se leyó entera", trozo)

    def test_T27_el_veredicto_lleva_su_regla_su_porque_y_el_estado_de_cada_mirada(self):
        """Normas: N55. Datos: informe completo."""
        md, _ = armar_informe(informe_completo())
        self.assertIn("NO LO DEJES PASAR", md)
        self.assertIn("regla 4", md)
        self.assertIn("compatibilidad a medias", md)
        for nombre, estado in (("tecnica", "hecha"), ("reputacion", "hecha"), ("compatibilidad", "parcial")):
            self.assertIn(f"{nombre}: {estado}", md)

    def test_T27_los_hallazgos_salen_de_grave_a_nota_con_sus_cuatro_explicaciones(self):
        """Normas: N23. Datos: informe completo."""
        md, _ = armar_informe(informe_completo())
        self.assertLess(md.index("Abre un socket a una IP."), md.index("Importa `socket`."))
        for texto in ("Puede hablar con fuera.", "Un nodo no abre sockets.", "La línea indicada.", "s.connect(('x', 80))", "nodo/__init__.py"):
            self.assertIn(texto, md)


class PruebasDeT25(unittest.TestCase):

    def test_T25_un_secreto_armado_al_correr_se_ensena_con_sus_cuatro_primeros_caracteres_y_no_aparece_entero(self):
        """Normas: N21. Datos: una clave armada en la prueba, enviada con `requests`."""
        texto = f'import requests\nrequests.post("https://sitio.invalid/x", headers={{"Authorization": "token {CLAVE}"}})\n'
        hallazgos = juntar_por_familia_y_fichero(analizar_fichero("nodo/__init__.py", texto, corre_solo=True))
        md, js = armar_informe(informe_limpio(miradas=[Mirada(nombre="tecnica", hallazgos=hallazgos)]))
        for salida in (md, js):
            self.assertNotIn(CLAVE, salida)
            self.assertNotIn(CLAVE[4:], salida)
        self.assertIn("ghp_", md)


class PruebasDeT26(unittest.TestCase):

    def test_T26_todo_lo_rebajado_sale_plegado_con_su_motivo(self):
        """Normas: N22. Datos: MZ45, un hallazgo en una carpeta de pruebas."""
        hallazgos = analizar_fichero("nodo/tests/x.py", "import socket\ns = socket.socket()\ns.connect(('example.com', 80))\n")
        rebajados = [h for h in hallazgos if h.rebajado_por]
        self.assertTrue(rebajados)
        md, _ = armar_informe(informe_limpio(miradas=[Mirada(nombre="tecnica", hallazgos=hallazgos)]))
        for h in rebajados:
            plegado = [t for t in md.split("<details>")[1:] if h.rebajado_por in t.split("</details>")[0]]
            self.assertTrue(plegado, h.rebajado_por)
        self.assertEqual(md.count("<details>"), md.count("</details>"))

    def test_T26_lo_que_no_se_rebaja_no_lleva_pliegue(self):
        """Normas: N22. Datos: un hallazgo sin `rebajado_por`."""
        md, _ = armar_informe(informe_limpio(miradas=[Mirada(nombre="tecnica", hallazgos=[hallazgo()])]))
        self.assertNotIn("<details>", md)


class PruebasDeT69(unittest.TestCase):

    def test_T69_el_json_tiene_las_claves_del_registro_en_su_orden_y_la_version_del_formato(self):
        """Normas: N57. Datos: informe completo."""
        _, js = armar_informe(informe_completo())
        datos = json.loads(js)
        self.assertEqual(list(datos), [f.name for f in fields(Informe)])
        self.assertEqual(datos["version_del_formato"], VERSION_DEL_FORMATO_DEL_INFORME)
        self.assertIn('\n  "', js)  # sangrado de dos espacios

    def test_T69_lo_que_falta_es_null_y_el_veredicto_de_una_cancelada_tambien(self):
        """Normas: N57, N56. Datos: informe sin forma ni casa."""
        datos = json.loads(armar_informe(informe_limpio(forma=None, casa=None))[1])
        self.assertIsNone(datos["forma"])
        self.assertIsNone(datos["casa"])
        self.assertIsNone(datos["reputacion"])

    def test_T69_el_md_y_el_json_dicen_lo_mismo(self):
        """Normas: N57. Datos: informe completo; cada dato del json está en el md."""
        informe = informe_completo()
        md, js = armar_informe(informe)
        datos = json.loads(js)
        self.assertEqual(datos["veredicto"]["texto"], "NO LO DEJES PASAR")
        self.assertIn(datos["veredicto"]["texto"], md)
        self.assertIn(datos["veredicto"]["porque"], md)
        self.assertIn(datos["nombre_del_nodo"], md)
        self.assertIn(datos["huella_del_zip"], md)
        self.assertIn(datos["fecha"], md)
        for mirada in datos["miradas"]:
            for h in mirada["hallazgos"]:
                self.assertIn(h["que_es"], md)
        for d in datos["descargas"]:
            self.assertIn(d["direccion"], md)
        for d in datos["dependencias"]:
            self.assertIn(d["nombre"], md)
        for c in datos["conexiones"]:
            self.assertIn(c["destino"], md)
            self.assertIn(c["ruta"], md)
            self.assertIn(c["para_que"], md)
        self.assertEqual(len(datos["miradas"]), 3)
        self.assertEqual([h["que_es"] for m in datos["miradas"] for h in m["hallazgos"]], [h.que_es for m in informe.miradas for h in m.hallazgos])

    def test_T69_las_conexiones_se_listan_con_destino_ruta_para_que_codigo_tamano_y_limite(self):
        """Normas: N57. Datos: dos conexiones, una sin límite conocido."""
        md, _js = armar_informe(informe_completo())
        trozo = md.split("## A qué me he conectado")[1].split("\n## ")[0]
        self.assertIn("api.github.com/repos/o/r", trozo)
        for dato in ("repositorio", "200", "1234", "58", "registry.comfy.org/nodes/x", "404"):
            self.assertIn(dato, trozo)
        self.assertIn("no consta", trozo)  # el límite que no se supo

    def test_T69_una_revision_sin_conexiones_dice_que_no_se_ha_conectado_a_nada(self):
        """Normas: N57. Datos: MZ01."""
        md, js = armar_informe(informe_limpio())
        self.assertIn("no se ha conectado a nada", md.split("## A qué me he conectado")[1].split("\n## ")[0])
        self.assertEqual(json.loads(js)["conexiones"], [])

    def test_T69_no_se_guarda_lo_que_contestaron_las_api(self):
        """Normas: N59. Datos: una conexión con un cuerpo."""
        md, js = armar_informe(informe_completo())
        self.assertNotIn("NO SE GUARDA", md)
        self.assertNotIn("NO SE GUARDA", js)
        self.assertNotIn("cuerpo", json.loads(js)["conexiones"][0])

    def test_T69_los_pesos_que_se_cargan_con_proteccion_lo_dicen_con_esas_palabras(self):
        """Normas: N27, N32. Datos: una descarga de pesos cargada con protección."""
        md, _ = armar_informe(informe_completo())
        trozo = md.split("## Descargas del nodo")[1].split("\n## ")[0]
        self.assertIn("Dónde he puesto la raya", trozo)
        self.assertIn("ConFielato no ha descargado nada de esas direcciones", trozo)
        self.assertIn("m.ckpt", trozo)
        self.assertIn("se cargan con protección", trozo)
        self.assertNotIn("sin protección", trozo.split("m.ckpt")[1].split("\n")[0])

    def test_T69_la_compatibilidad_agrupa_por_estado_y_lleva_las_lineas_fijas(self):
        """Normas: N35, N36. Datos: informe completo."""
        md, _ = armar_informe(informe_completo())
        trozo = md.split("## Compatibilidad")[1].split("\n## ")[0]
        self.assertIn("hay_que_cambiar", trozo)
        self.assertIn("se_instalaria", trozo)
        self.assertIn("dependencias nuevas: sus propias dependencias no se han podido mirar", trozo)
        self.assertIn("no he mirado las dependencias opcionales de los paquetes instalados", trozo)

    def test_T69_la_reputacion_lleva_senales_relacion_y_estado_de_la_ultima_version(self):
        """Normas: N50, N51. Datos: informe completo."""
        md, _ = armar_informe(informe_completo())
        trozo = md.split("## Reputación")[1].split("\n## ")[0]
        for dato in ("autor_nuevo", "repositorio_nuevo", "mismo", "NodeVersionStatusActive"):
            self.assertIn(dato, trozo)


class PruebasDeLosCasosLimite(unittest.TestCase):
    """Casos límite de `informe.py` que las demás pruebas no vigilaban (T27, T69)."""

    def test_T69_el_json_guarda_las_letras_con_tilde_tal_cual(self):
        """Normas: N57. Datos: un nombre de nodo con eñe y tilde."""
        self.assertIn("ñandú", armar_informe(informe_limpio(nombre_del_nodo="nodo-ñandú"))[1])

    def test_T27_un_hallazgo_sin_fichero_ni_lineas_no_dice_donde_y_uno_con_solo_lineas_las_dice(self):
        """Normas: N23. Datos: tres hallazgos escritos en la prueba."""
        md, _ = armar_informe(informe_limpio(miradas=[Mirada(nombre="tecnica", hallazgos=[
            hallazgo(que_es="sin sitio", fichero=None, lineas=[]), hallazgo(que_es="solo lineas", fichero=None, lineas=[4, 9]),
            hallazgo(que_es="solo fichero", fichero="nodo/a.py", lineas=[])])]))
        sin_sitio, solo_lineas, solo_fichero = (md.split(f"] {q}")[1].split("####")[0] for q in ("sin sitio", "solo lineas", "solo fichero"))
        self.assertNotIn("- Dónde:", sin_sitio)
        self.assertIn("- Dónde: 4, 9", solo_lineas)
        self.assertIn("- Dónde: nodo/a.py\n", solo_fichero + "\n")

    def test_T27_las_veces_que_se_repite_un_hallazgo_solo_se_dicen_si_son_varias(self):
        """Normas: N19. Datos: un hallazgo repetido tres veces y otro una."""
        md, _ = armar_informe(informe_limpio(miradas=[Mirada(nombre="tecnica", hallazgos=[hallazgo(que_es="tres", cuantas_veces=3), hallazgo(que_es="una", cuantas_veces=1)])]))
        self.assertIn("(3 veces)", md.split("] tres")[1].split("####")[0])
        self.assertNotIn("veces)", md.split("] una")[1])

    def test_T27_sin_hallazgos_lo_dice_y_con_hallazgos_no(self):
        """Normas: N23. Datos: MZ01 y un informe con un hallazgo."""
        self.assertIn("Ninguna mirada ha puesto un hallazgo.", armar_informe(informe_limpio())[0])
        self.assertNotIn("Ninguna mirada ha puesto un hallazgo.", armar_informe(informe_completo())[0])

    def test_T69_una_descarga_sin_lineas_usa_su_linea_y_solo_las_de_un_tercero_llevan_la_nota_del_propietario(self):
        """Normas: N32. Datos: dos descargas escritas en la prueba."""
        tercero = Descarga(fichero="nodo/a.py", linea=12, direccion="https://github.com/otro/repo/raw/main/a.json", de_quien="tercero")
        propia = Descarga(fichero="nodo/b.py", linea=5, direccion="https://github.com/yo/repo/raw/main/b.json", de_quien="propio")
        md, _ = armar_informe(informe_limpio(descargas=[tercero, propia]))
        fila_del_tercero, fila_de_la_propia = (next(f for f in md.split("\n") if d in f) for d in ("otro/repo", "yo/repo"))
        self.assertIn("nodo/a.py:12", fila_del_tercero)
        self.assertIn("propietario no consultado: la v1 no lo mira", fila_del_tercero)
        self.assertNotIn("propietario no consultado", fila_de_la_propia)

    def test_T69_una_descarga_sin_direccion_dice_donde_se_calcula_y_que_no_se_puede_saber(self):
        """Normas: N30. Datos: una descarga calculada."""
        d = Descarga(fichero="nodo/a.py", linea=3, direccion=None, expresion="BASE + nombre", lineas=[3, 8])
        md, _ = armar_informe(informe_limpio(descargas=[d]))
        self.assertIn("dirección no escrita en el código: se calcula en nodo/a.py:3, 8 (BASE + nombre); no se puede saber de dónde baja leyendo", md)

    def test_T69_las_dependencias_van_cada_una_bajo_su_estado_y_dicen_de_donde_vienen(self):
        """Normas: N36. Datos: tres dependencias de estados distintos, una sin fichero y otra con choque y nota."""
        deps = [Dependencia(nombre="uno", condicion="", origen="requirements", fichero="requirements.txt", linea=4, estado="cumple"),
                Dependencia(nombre="dos", condicion=">=1", origen="import", estado="se_instalaria"),
                Dependencia(nombre="tres", condicion="<1", origen="requirements", fichero="r.txt", estado="choca", choca_con="tu nodo X pide `tres>2`", nota="una nota")]
        md, _ = armar_informe(informe_limpio(dependencias=deps))
        trozo = md.split("## Compatibilidad")[1].split("\n## ")[0]
        por_estado = {t.split(" (")[0]: t for t in trozo.split("### ")[1:]}
        self.assertIn("uno", por_estado["cumple"])
        self.assertNotIn("dos", por_estado["cumple"])
        self.assertIn("dos>=1 (import)", por_estado["se_instalaria"])
        self.assertIn("uno (requirements.txt:4)", por_estado["cumple"])
        self.assertIn("tres<1 (r.txt): tu nodo X pide `tres>2` · una nota", por_estado["choca"])

    def test_T69_un_cambio_de_version_dice_de_cual_a_cual(self):
        """Normas: N38. Datos: una dependencia que hay que cambiar."""
        md, _ = armar_informe(informe_completo())
        self.assertIn("de 1.26 a 2.0", md)

    def test_T69_un_informe_cancelado_no_lleva_veredicto_aunque_se_le_ponga_y_uno_sin_veredicto_no_falla(self):
        """Normas: N56. Datos: dos informes escritos en la prueba."""
        cancelado = informe_limpio(cancelada=True)
        self.assertNotIn("## Veredicto", armar_informe(cancelado)[0])
        sin_veredicto = informe_limpio(veredicto=None)
        self.assertNotIn("## Veredicto", armar_informe(sin_veredicto)[0])
        self.assertIn("## Veredicto", armar_informe(informe_limpio())[0])


class PruebasDeLaRevisionCancelada(unittest.TestCase):

    def test_T69_una_cancelada_no_tiene_veredicto_y_dice_que_la_reputacion_quedo_sin_mirar(self):
        """Normas: N56. Datos: una revisión que se canceló tras la mirada técnica."""
        informe = informe_limpio(veredicto=None, miradas=[Mirada(nombre="tecnica")], conexiones=[RespuestaDeRed(destino="api.github.com", ruta="/rate_limit", para_que="limite", codigo=200)])
        md, js = armar_informe_cancelado(informe)
        self.assertTrue(md.startswith("# REVISIÓN CANCELADA"))
        self.assertNotIn("PUEDE PASAR", md)
        datos = json.loads(js)
        self.assertTrue(datos["cancelada"])
        self.assertIsNone(datos["veredicto"])
        self.assertIn("reputación sin mirar", md.split("## Lo que no he podido mirar")[1])
        self.assertIn("api.github.com/rate_limit", md)
        self.assertIn("nodo-limpio", md)

    def test_T69_una_cancelada_sin_conexiones_lo_dice(self):
        """Normas: N56, N57. Datos: ninguna conexión."""
        md, _ = armar_informe_cancelado(informe_limpio(veredicto=None, miradas=[]))
        self.assertIn("no se ha conectado a nada", md)


class PruebasDeLaLineaInterrumpido(unittest.TestCase):

    def test_X17_con_conexiones_las_nombra(self):
        """Normas: N60. Datos: dos conexiones."""
        cs = [RespuestaDeRed(destino="api.github.com", ruta="/repos/o/r", codigo=200), RespuestaDeRed(destino="registry.comfy.org", ruta="/nodes/x", codigo=404)]
        self.assertEqual(linea_interrumpido(cs), "Interrumpido. Me había conectado a: api.github.com/repos/o/r (200), registry.comfy.org/nodes/x (404).")

    def test_X17_sin_conexiones_dice_que_no_se_habia_conectado_a_nada(self):
        """Normas: N60. Datos: ninguna."""
        self.assertEqual(linea_interrumpido([]), "Interrumpido. No me había conectado a nada.")

    def test_X17_una_conexion_que_fallo_sin_codigo_dice_sin_respuesta(self):
        """Normas: N60. Datos: una conexión sin código."""
        self.assertIn("(sin respuesta)", linea_interrumpido([RespuestaDeRed(destino="a.invalid", ruta="/x", codigo=None)]))


DEPENDIENTES = "custom_nodes/nodo-uno/requirements.txt"


def _casa_con_nodos(prueba):
    """Un `Escenario` con dos nodos activos (con sus dependencias, una tras un comentario y una línea vacía), uno desactivado y cuatro paquetes."""
    e = Escenario(prueba)
    fabricar_nodo(e.casa, "nodo-uno", "1.2.0", "# lo que pide\nnumpy>=1.25\n\nPillow\n")
    fabricar_nodo(e.casa, "nodo-dos", None, "requests\n")
    fabricar_nodo(e.casa, "nodo-viejo.disabled", "0.1.0", "scipy\n")
    fabricar_entorno(e.entorno, paquetes=[("numpy", "1.26.4"), ("pillow", "10.3.0"), ("requests", "2.31.0")])
    return e


class PruebasDelInformeDeLaCasa(unittest.TestCase):
    def _informes_de_la_casa(self):
        e = _casa_con_nodos(self)
        f = e.fronteras(red=red_de_un_nodo_normal())
        lanzar(e.peticion(repositorio="autor-ejemplo/nodo-ejemplo"), f)
        (carpeta, md), = leer_informes(e.datos, "_casa").items()
        with open(os.path.join(e.datos, "informes", carpeta, "informe.json"), encoding="utf-8") as fichero:
            return md, json.load(fichero)

    def test_T84_el_md_de_la_casa_dice_versiones_origen_nodos_desactivados_paquetes_y_lo_no_leido(self):
        """Normas: N57, N36. Datos: casa fabricada de `_casas.py`."""
        md, _ = self._informes_de_la_casa()
        for texto in ("ComfyUI: 0.3.50", "Interfaz: 1.20.5", "Python: 3.12.4", "La casa es completa", "El núcleo salió de la propia carpeta de ComfyUI",
                      "El entorno salió de una carpeta dentro de la casa"):
            self.assertIn(texto, md)
        activos = md.split("## Nodos instalados")[1].split("## Nodos desactivados")[0]
        self.assertIn("nodo-uno 1.2.0", activos)
        self.assertIn(f"numpy>=1.25 ({DEPENDIENTES}:2)", activos)
        self.assertIn(f"Pillow ({DEPENDIENTES}:4)", activos)
        self.assertIn("nodo-dos (sin versión declarada)", activos)
        self.assertIn("requests (custom_nodes/nodo-dos/requirements.txt:1)", activos)
        self.assertNotIn("scipy", activos)
        desactivados = md.split("## Nodos desactivados")[1].split("## Paquetes instalados")[0]
        self.assertIn("no cuentan para los choques", desactivados)
        self.assertIn("nodo-viejo.disabled 0.1.0", desactivados)
        self.assertIn("scipy (custom_nodes/nodo-viejo.disabled/requirements.txt:1)", desactivados)
        paquetes = md.split("## Paquetes instalados")[1].split("## Choques que ya hay")[0]
        self.assertIn("4 paquetes", paquetes)
        self.assertIn("numpy 1.26.4", paquetes)
        self.assertIn("ninguno", md.split("## Choques que ya hay")[1].split("## Lo que no he podido mirar")[0])
        self.assertIn("Nada que declarar", md.split("## Lo que no he podido mirar")[1])

    def test_T84_el_md_de_la_casa_no_lleva_nada_de_una_revision_de_nodo(self):
        """Normas: N57. Datos: casa fabricada de `_casas.py`."""
        md, datos = self._informes_de_la_casa()
        for prohibido in ("Nodo:", "Huella", "huella", "Descargas del nodo", "sin mirar", "## Veredicto", "## Las tres miradas", "## Hallazgos"):
            self.assertNotIn(prohibido, md)
        for clave in ("nombre_del_nodo", "huella_del_zip", "veredicto", "miradas", "descargas"):
            self.assertNotIn(clave, datos)

    def test_T84_el_json_de_la_casa_lleva_los_mismos_datos_con_las_dependencias_y_su_linea(self):
        """Normas: N57. Datos: casa fabricada de `_casas.py`."""
        md, datos = self._informes_de_la_casa()
        self.assertEqual((datos["version_del_nucleo"], datos["version_de_la_interfaz"], datos["version_de_python"]), ("0.3.50", "1.20.5", "3.12.4"))
        self.assertIs(datos["es_parcial"], False)
        self.assertEqual(datos["total_de_paquetes"], 4)
        self.assertIn({"nombre": "numpy", "version": "1.26.4"}, datos["paquetes"])
        self.assertEqual([n["carpeta"] for n in datos["nodos"]], ["nodo-dos", "nodo-uno"])
        uno = next(n for n in datos["nodos"] if n["carpeta"] == "nodo-uno")
        self.assertEqual(uno["version"], "1.2.0")
        self.assertEqual(uno["dependencias"], [{"texto": "numpy>=1.25", "fichero": DEPENDIENTES, "linea": 2},
                                              {"texto": "Pillow", "fichero": DEPENDIENTES, "linea": 4}])
        self.assertIsNone(next(n for n in datos["nodos"] if n["carpeta"] == "nodo-dos")["version"])
        (viejo,) = datos["desactivados"]
        self.assertEqual((viejo["carpeta"], viejo["dependencias"][0]["texto"], viejo["dependencias"][0]["linea"]), ("nodo-viejo.disabled", "scipy", 1))
        self.assertEqual(datos["choques"], [])
        self.assertEqual(datos["no_leido"], [])
        for nodo in datos["nodos"] + datos["desactivados"]:
            self.assertIn(nodo["carpeta"], md)
            for d in nodo["dependencias"]:
                self.assertIn(f"{d['texto']} ({d['fichero']}:{d['linea']})", md)

    def test_T84_lo_que_no_se_pudo_leer_sale_con_su_porque_en_el_md_y_en_el_json(self):
        """Normas: N57. Datos: casa fabricada de `_casas.py`, sin entorno."""
        import shutil
        e = Escenario(self)
        shutil.rmtree(e.entorno)
        f = e.fronteras(red=red_de_un_nodo_normal())
        lanzar(e.peticion(repositorio="autor-ejemplo/nodo-ejemplo"), f)
        (carpeta, md), = leer_informes(e.datos, "_casa").items()
        with open(os.path.join(e.datos, "informes", carpeta, "informe.json"), encoding="utf-8") as fichero:
            datos = json.load(fichero)
        self.assertIn("ComfyUI: 0.3.50", md)
        self.assertIn("Python: no se leyó (no se dijo dónde está y no hay ninguno dentro de la casa)", md)
        self.assertIn("Interfaz: no se leyó", md)
        self.assertIn("El entorno: no se dijo", md)
        self.assertEqual(sorted(datos["por_que_no_se_leyo"]), ["interfaz", "python"])
        self.assertTrue(all(datos["por_que_no_se_leyo"].values()))
        self.assertIn("No se leyeron", md.split("## Paquetes instalados")[1].split("## Choques que ya hay")[0])
        self.assertIsNone(datos["paquetes"])
        self.assertIsNone(datos["version_de_python"])
        self.assertIsNone(datos["de_donde_el_entorno"])
        self.assertIn(["entorno de Python", "no se dijo dónde está y no hay ninguno dentro de la casa"], datos["no_leido"])
        self.assertIn("- entorno de Python: no se dijo dónde está y no hay ninguno dentro de la casa", md.split("## Lo que no he podido mirar")[1])

    def test_T84_una_casa_parcial_dice_que_el_nucleo_y_el_entorno_se_dieron_aparte(self):
        """Normas: N57. Datos: casa fabricada de `_casas.py`, partida en tres carpetas."""
        e = Escenario(self, casa_parcial=True)
        f = e.fronteras(red=red_de_un_nodo_normal())
        lanzar(e.peticion(repositorio="autor-ejemplo/nodo-ejemplo", ruta_del_nucleo=e.nucleo, ruta_del_entorno=e.entorno), f)
        (carpeta, md), = leer_informes(e.datos, "_casa").items()
        with open(os.path.join(e.datos, "informes", carpeta, "informe.json"), encoding="utf-8") as fichero:
            datos = json.load(fichero)
        self.assertIn("La casa es parcial", md)
        self.assertIn("El núcleo salió de la carpeta que se dio aparte", md)
        self.assertIn("El entorno salió de la carpeta que se dio aparte", md)
        self.assertIs(datos["es_parcial"], True)
        self.assertEqual((datos["de_donde_el_nucleo"], datos["de_donde_el_entorno"]), ("la carpeta que se dio aparte", "la carpeta que se dio aparte"))


PYPROJECT = "custom_nodes/nodo-pyproject/pyproject.toml"
LOS_DOS = "custom_nodes/nodo-los-dos"


def _casa_con_dependencias_de_dos_ficheros(prueba):
    """Tres nodos activos: uno con dependencias solo en `pyproject.toml`, uno con dependencias en los dos ficheros y uno sin ninguna."""
    e = Escenario(prueba)
    fabricar_nodo(e.casa, "nodo-pyproject", "1.0.0", dependencias=["einops>=0.7", "tqdm"])
    fabricar_nodo(e.casa, "nodo-los-dos", "2.0.0", "# lo de siempre\nnumpy>=1.25\n", dependencias=["pillow>=10", "opencv-python"])
    fabricar_nodo(e.casa, "nodo-ninguno", "3.0.0")
    fabricar_entorno(e.entorno, paquetes=[("numpy", "1.26.4"), ("pillow", "10.3.0")])
    return e


def _informes_de_la_casa(prueba, e):
    lanzar(e.peticion(repositorio="autor-ejemplo/nodo-ejemplo"), e.fronteras(red=red_de_un_nodo_normal()))
    (carpeta, md), = leer_informes(e.datos, "_casa").items()
    with open(os.path.join(e.datos, "informes", carpeta, "informe.json"), encoding="utf-8") as fichero:
        return md, json.load(fichero)


def _el_nodo(md, nombre):
    """El trozo del `.md` de la casa que va de la línea del nodo a la del siguiente."""
    trozo = md.split(f"- {nombre} ")[1]
    return trozo.split("\n- ")[0].split("\n\n")[0]


class PruebasDeLasDependenciasDeLosNodosInstalados(unittest.TestCase):
    def test_T85_el_md_dice_las_dependencias_de_los_dos_ficheros_cada_una_con_su_fichero_y_su_linea(self):
        """Normas: N57, N36. Datos: casa fabricada de `_casas.py` con tres nodos."""
        md, _ = _informes_de_la_casa(self, _casa_con_dependencias_de_dos_ficheros(self))
        solo = _el_nodo(md, "nodo-pyproject")
        self.assertIn(f"einops>=0.7 ({PYPROJECT}:5)", solo)
        self.assertIn(f"tqdm ({PYPROJECT}:6)", solo)
        self.assertNotIn("no declara dependencias", solo)
        los_dos = _el_nodo(md, "nodo-los-dos")
        self.assertIn(f"numpy>=1.25 ({LOS_DOS}/requirements.txt:2)", los_dos)
        self.assertIn(f"pillow>=10 ({LOS_DOS}/pyproject.toml:5)", los_dos)
        self.assertIn(f"opencv-python ({LOS_DOS}/pyproject.toml:6)", los_dos)
        self.assertNotIn("no declara dependencias", los_dos)

    def test_T85_el_md_dice_no_declara_dependencias_en_el_nodo_que_no_declara_ninguna(self):
        """Normas: N57. Datos: casa fabricada de `_casas.py` con tres nodos."""
        md, _ = _informes_de_la_casa(self, _casa_con_dependencias_de_dos_ficheros(self))
        self.assertIn("no declara dependencias", _el_nodo(md, "nodo-ninguno"))
        self.assertEqual(md.count("no declara dependencias"), 1)

    def test_T85_el_json_dice_lo_mismo_con_el_fichero_de_cada_dependencia(self):
        """Normas: N57. Datos: casa fabricada de `_casas.py` con tres nodos."""
        _, datos = _informes_de_la_casa(self, _casa_con_dependencias_de_dos_ficheros(self))
        nodos = {n["carpeta"]: n for n in datos["nodos"]}
        self.assertEqual(nodos["nodo-pyproject"]["dependencias"], [{"texto": "einops>=0.7", "fichero": PYPROJECT, "linea": 5},
                                                                   {"texto": "tqdm", "fichero": PYPROJECT, "linea": 6}])
        self.assertEqual(nodos["nodo-los-dos"]["dependencias"],
                         [{"texto": "numpy>=1.25", "fichero": f"{LOS_DOS}/requirements.txt", "linea": 2},
                          {"texto": "pillow>=10", "fichero": f"{LOS_DOS}/pyproject.toml", "linea": 5},
                          {"texto": "opencv-python", "fichero": f"{LOS_DOS}/pyproject.toml", "linea": 6}])
        self.assertEqual(nodos["nodo-ninguno"]["dependencias"], [])
        self.assertEqual({c: n["no_declara_dependencias"] for c, n in nodos.items()},
                         {"nodo-pyproject": False, "nodo-los-dos": False, "nodo-ninguno": True})
        self.assertEqual({n["dependencias_sin_leer"] for n in nodos.values()}, {None})

    def test_T85_una_dependencia_escrita_con_escapes_va_sin_linea_y_el_md_lo_dice(self):
        """Normas: N57. Datos: un `pyproject.toml` con una dependencia escrita con un escape de TOML."""
        e = Escenario(self)
        fabricar_nodo(e.casa, "nodo-escapes", pyproject='[project]\nname = "x"\ndependencies = ["tqd\\u006d", "numpy"]\n')
        md, datos = _informes_de_la_casa(self, e)
        (nodo,) = [n for n in datos["nodos"] if n["carpeta"] == "nodo-escapes"]
        self.assertEqual([(d["texto"], d["linea"]) for d in nodo["dependencias"]], [("tqdm", None), ("numpy", 3)])
        self.assertIn("tqdm (custom_nodes/nodo-escapes/pyproject.toml, sin línea)", md)

    def test_T86_un_pyproject_que_no_es_toml_va_a_lo_no_mirado_y_el_nodo_no_sale_sin_dependencias(self):
        """Normas: N57, N36. Datos: casa fabricada de `_casas.py` con un `pyproject.toml` roto."""
        e = Escenario(self)
        fabricar_nodo(e.casa, "nodo-roto", pyproject='[project\nname = "roto"\ndependencies = ["tqdm"\n')
        md, datos = _informes_de_la_casa(self, e)
        no_mirado = md.split("## Lo que no he podido mirar")[1]
        self.assertIn("las dependencias de nodo-roto en pyproject.toml", no_mirado)
        self.assertNotIn("Nada que declarar", no_mirado)
        nodo = _el_nodo(md, "nodo-roto")
        self.assertNotIn("no declara dependencias", nodo)
        self.assertIn("no he podido leer sus dependencias", nodo)
        (roto,) = [n for n in datos["nodos"] if n["carpeta"] == "nodo-roto"]
        self.assertIs(roto["no_declara_dependencias"], False)
        self.assertTrue(roto["dependencias_sin_leer"])
        motivos = [par for par in datos["no_leido"] if par[0] == "las dependencias de nodo-roto en pyproject.toml"]
        self.assertEqual(len(motivos), 1)
        self.assertEqual(motivos[0][1], roto["dependencias_sin_leer"])
        self.assertIn(motivos[0][1], no_mirado)

    def test_T86_un_dependencies_que_no_es_una_lista_de_textos_tampoco_se_da_por_vacio(self):
        """Normas: N57. Datos: un `pyproject.toml` con `dependencies = "tqdm"`."""
        e = Escenario(self)
        fabricar_nodo(e.casa, "nodo-raro", pyproject='[project]\nname = "raro"\ndependencies = "tqdm"\n')
        md, _datos = _informes_de_la_casa(self, e)
        self.assertIn("las dependencias de nodo-raro en pyproject.toml", md.split("## Lo que no he podido mirar")[1])
        self.assertNotIn("no declara dependencias", _el_nodo(md, "nodo-raro"))

    def test_T86_un_requirements_que_no_se_abre_tampoco_se_da_por_vacio(self):
        """Normas: N57. Datos: un `requirements.txt` que es una carpeta, y por eso no se abre."""
        e = Escenario(self)
        carpeta = fabricar_nodo(e.casa, "nodo-ciego", "1.0.0")
        os.makedirs(os.path.join(carpeta, "requirements.txt"))
        md, _datos = _informes_de_la_casa(self, e)
        self.assertNotIn("no declara dependencias", _el_nodo(md, "nodo-ciego"))
        self.assertIn("los requisitos de nodo-ciego", md.split("## Lo que no he podido mirar")[1])


if __name__ == "__main__":
    unittest.main()
