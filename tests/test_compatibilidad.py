# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de `compatibilidad.py`: T44 a T48 y T87 (0.5, 0.6, 0.8)."""
import os
import tempfile
import unittest
from dataclasses import replace

import _ruta  # noqa: F401
from confielato.ajustes import PROFUNDIDAD_MAXIMA_DE_REQUISITOS_ANIDADOS
from confielato.compatibilidad import (
    _linea_de,
    comparar_con_la_casa,
    declara_que_no_pide_nada,
    dependencias_de_install,
    dependencias_del_nodo,
    informe_de_la_casa,
    lineas_del_apartado,
    mirada_de_compatibilidad,
    requires_comfyui_del_nodo,
)
from confielato.registros import Casa, Dependencia, FicheroDelZip, NodoInstalado, PaqueteInstalado, ZipLeido

ENTORNO = {"python_version": "3.12", "python_full_version": "3.12.0", "sys_platform": "linux", "platform_machine": "x86_64",
           "os_name": "posix", "extra": ""}
LINEA_DE_NUEVAS = "dependencias nuevas: sus propias dependencias no se han podido mirar"
LINEA_DE_OPCIONALES = "no he mirado las dependencias opcionales de los paquetes instalados: el METADATA no dice qué extras se pidieron"


def casa_base(**cambios):
    """La CASA-BASE de 0.16, escrita a mano: núcleo 0.9.9, numpy 1.26.4, pillow, torch 2.6.0, dos nodos y uno `.disabled`."""
    casa = Casa(version_del_nucleo="0.9.9", version_de_la_interfaz="9.9.9", version_de_python="3.12.0", entorno=dict(ENTORNO),
                paquetes=[PaqueteInstalado("numpy", "1.26.4"), PaqueteInstalado("pillow", "10.0.0"), PaqueteInstalado("torch", "2.6.0"),
                          PaqueteInstalado("comfyui-frontend-package", "9.9.9")],
                nodos=[NodoInstalado("nodo-instalado-a", "1.0.0", ["numpy<2"]), NodoInstalado("nodo-instalado-b", "2.0.0", []),
                       NodoInstalado("nodo-viejo.disabled", None, ["numpy<1.0"], desactivado=True)],
                requisitos_del_nucleo=["comfyui-frontend-package==9.9.9", "torch", "numpy"])
    return replace(casa, **cambios)


def zip_de(archivos):
    return ZipLeido(raiz="nodo/", ficheros=[FicheroDelZip(ruta="nodo/" + r, contenido=t.encode()) for r, t in archivos.items()])


def comparadas(archivos, casa=None):
    return comparar_con_la_casa(dependencias_del_nodo(zip_de(archivos)), casa or casa_base())


def por_nombre(dependencias):
    resultado = {}
    for d in dependencias:
        resultado.setdefault(d.nombre, []).append(d)
    return resultado


class PruebasDeT44(unittest.TestCase):

    def test_T44_las_directas_de_requirements_y_de_pyproject_se_miran_siempre(self):
        """Normas: N36. Datos: ficheros escritos en la prueba; CASA-BASE."""
        deps = por_nombre(comparadas({
            "requirements.txt": "numpy>=1.20  # comentario\n\nPillow==10.0.0\nnuevo_paquete>=1,<2\n",
            "pyproject.toml": '[project]\nname = "x"\ndependencies = ["torch>=2.0", "otro-nuevo"]\n'}))
        self.assertEqual({n: d[0].estado for n, d in deps.items()},
                         {"numpy": "cumple", "pillow": "cumple", "nuevo-paquete": "se_instalaria", "torch": "cumple", "otro-nuevo": "se_instalaria"})
        self.assertEqual((deps["numpy"][0].origen, deps["numpy"][0].fichero, deps["numpy"][0].linea), ("requirements", "requirements.txt", 1))
        self.assertEqual(deps["torch"][0].origen, "pyproject")

    def test_T44_un_paquete_instalado_que_no_cumple_hay_que_cambiarlo_y_dice_de_cual_a_cual(self):
        """Normas: N36. Datos: ficheros escritos en la prueba; CASA-BASE sin los nodos que lo exigen."""
        casa = casa_base(nodos=[])
        (d,) = comparadas({"requirements.txt": "pillow>=11\n"}, casa)
        self.assertEqual((d.estado, d.cambiar_de, d.cambiar_a), ("hay_que_cambiar", "10.0.0", ">=11"))

    def test_T44_las_transitivas_se_miran_solo_en_lo_instalado(self):
        """Normas: N36. Datos: CASA-BASE con un paquete instalado que pide `numpy<2`."""
        casa = casa_base(nodos=[], paquetes=casa_base().paquetes + [PaqueteInstalado("scipy", "1.11.0", ["numpy<1.28,>=1.21"])])
        (d,) = comparadas({"requirements.txt": "numpy>=2\n"}, casa)
        self.assertEqual(d.estado, "choca")
        self.assertIn("scipy", d.choca_con)
        self.assertIn("numpy<1.28,>=1.21", d.choca_con)

    def test_T44_las_dependencias_de_una_dependencia_nueva_no_se_ven_y_la_linea_fija_lo_dice(self):
        """Normas: N36. Datos: ficheros escritos en la prueba; CASA-BASE."""
        con_nueva = comparadas({"requirements.txt": "algo-nuevo>=1\n"})
        sin_nueva = comparadas({"requirements.txt": "numpy\n"})
        self.assertIn(LINEA_DE_NUEVAS, lineas_del_apartado(con_nueva))
        self.assertNotIn(LINEA_DE_NUEVAS, lineas_del_apartado(sin_nueva))

    def test_T44_la_linea_fija_de_las_opcionales_esta_siempre_en_el_apartado(self):
        """Normas: N35. Datos: ficheros escritos en la prueba; CASA-BASE."""
        for archivos in ({"requirements.txt": "numpy\n"}, {"requirements.txt": "algo-nuevo\n"}, {"x.py": "x = 1\n"}):
            with self.subTest(archivos=archivos):
                self.assertIn(LINEA_DE_OPCIONALES, lineas_del_apartado(comparadas(archivos)))
        self.assertIn(LINEA_DE_OPCIONALES, lineas_del_apartado([]))

    def test_T44_una_marca_falsa_o_un_extra_dejan_la_dependencia_en_no_aplica_aqui_y_sin_comparar(self):
        """Normas: N35. Datos: ficheros escritos en la prueba; CASA-BASE (Linux)."""
        deps = por_nombre(comparadas({"requirements.txt": (
            'rich; extra == "x"\n'
            'solo-windows>=99; sys_platform == "win32"\n'
            'numpy>=2; python_version < "3.12"\n'
            'pillow>=10; sys_platform == "linux" and python_version >= "3.10"\n'
            'nada; variable_rara == "1"\n')}))
        self.assertEqual(deps["rich"][0].estado, "no_aplica_aqui")
        self.assertEqual(deps["solo-windows"][0].estado, "no_aplica_aqui")
        self.assertEqual(deps["numpy"][0].estado, "no_aplica_aqui")  # falsa: no es un choque con `numpy<2` del otro nodo
        self.assertEqual(deps["pillow"][0].estado, "cumple")
        self.assertEqual(deps["nada"][0].estado, "no_se_supo_leer")  # una variable desconocida no se adivina (N34)

    def test_T44_un_nodo_sin_requirements_cruza_sus_import_con_lo_instalado(self):
        """Normas: N36. Datos: MZ29 escrito en la prueba; CASA-BASE."""
        deps = por_nombre(comparadas({"__init__.py": "import os, json\nimport numpy as np\nfrom PIL import Image\nfrom . import local\nimport desconocido\nfrom .local import algo\n",
                                      "local.py": "x = 1\n"}))
        self.assertEqual(set(deps), {"numpy", "pillow", "desconocido"})  # ni la biblioteca estándar ni lo propio del zip
        self.assertEqual({d[0].origen for d in deps.values()}, {"import"})
        self.assertEqual((deps["numpy"][0].estado, deps["pillow"][0].estado, deps["desconocido"][0].estado), ("cumple", "cumple", "se_instalaria"))
        mirada = mirada_de_compatibilidad([d[0] for d in deps.values()], casa_base(), None)
        notas = [h for h in mirada.hallazgos if "desconocido" in h.que_es]
        self.assertEqual([h.gravedad for h in notas], ["nota"])  # lo más probable es que ya venga con ComfyUI
        self.assertIn("no declara", " ".join(h.que_es for h in mirada.hallazgos).lower())

    def test_T44_declarar_que_no_se_pide_nada_no_es_no_declarar(self):
        """Normas: N36. Datos: un `requirements.txt` con solo un comentario, un `dependencies = []` y, de control, los que no declaran nada."""
        codigo = {"__init__.py": "import numpy\n"}
        vacio = "[project]\nname = 'x'\ndependencies = []\n"
        casos = (({"requirements.txt": "# lo pone ComfyUI\n"}, True), ({"pyproject.toml": vacio}, True), ({}, False), ({"pyproject.toml": "[project]\nname = 'x'\n"}, False),
                 ({"pyproject.toml": "esto no es toml ["}, False), ({"requirements.txt": "torch\n", "pyproject.toml": vacio}, False))
        for archivos, esperado in casos:
            with self.subTest(archivos=archivos):
                self.assertEqual(declara_que_no_pide_nada(zip_de({**codigo, **archivos})), esperado)
        deps = comparadas({**codigo, "pyproject.toml": vacio})
        self.assertEqual([(d.nombre, d.origen, d.estado) for d in deps], [("numpy", "import", "cumple")])  # los import se cruzan igual
        (h,) = mirada_de_compatibilidad(deps, casa_base(), None, True).hallazgos
        self.assertEqual((h.gravedad, "declara que no pide ninguna dependencia" in h.que_es), ("nota", True))

    def test_T44_si_el_nodo_declara_algo_no_se_cruzan_los_import(self):
        """Normas: N36. Datos: ficheros escritos en la prueba; CASA-BASE."""
        deps = comparadas({"requirements.txt": "numpy\n", "__init__.py": "import desconocido\n"})
        self.assertEqual([d.nombre for d in deps], ["numpy"])

    def test_T44_una_linea_rara_queda_no_he_sabido_leerla_con_su_linea_y_es_un_reparo(self):
        """Normas: N34. Datos: ficheros escritos en la prueba; CASA-BASE."""
        deps = comparadas({"requirements.txt": "numpy\nnumpy>>=2\n!!!\nfoo @ https://ejemplo.invalid/foo.zip\n-e ./local\n--extra-index-url https://ejemplo.invalid/simple\n"})
        malas = [d for d in deps if d.estado == "no_se_supo_leer"]
        self.assertEqual([d.linea for d in malas], [2, 3])  # lo que el programa leyó (dirección, `-e`, índice) tiene su propio estado
        self.assertEqual([(d.linea, d.estado) for d in deps if d.linea in (4, 5, 6)], [(4, "de_otro_sitio"), (5, "no_se_compara"), (6, "de_otro_sitio")])
        mirada = mirada_de_compatibilidad(deps, casa_base(), None)
        self.assertEqual(sum(h.gravedad == "reparo" for h in mirada.hallazgos), 4)
        self.assertEqual(sum(h.gravedad == "nota" and "ruta local" in h.que_es for h in mirada.hallazgos), 1)

    def test_T44_la_ruta_local_y_el_editable_son_una_nota_y_dicen_lo_que_son(self):
        """Normas: N34, N36. Datos: cinco líneas escritas en la prueba."""
        for linea in ("-e ./local", "--editable ./local", "./local", "/abs/local", "file:///abs/local"):
            with self.subTest(linea=linea):
                (d,) = comparadas({"requirements.txt": linea + "\n"})
                self.assertEqual(d.estado, "no_se_compara")
                (h,) = mirada_de_compatibilidad([d], casa_base(), None).hallazgos
                self.assertEqual(h.gravedad, "nota")
                self.assertIn("instala desde una ruta local o editable: no se compara con lo instalado", h.que_es)
                self.assertNotIn("No he sabido leerla", h.que_es)

    def test_T44_un_indice_o_una_direccion_dicen_que_vienen_de_otro_sitio_y_son_un_reparo_de_f7(self):
        """Normas: N34, N36. Datos: líneas escritas en la prueba."""
        for linea in ("--index-url https://x.invalid/s", "--extra-index-url=https://x.invalid/s", "--find-links https://x.invalid/s", "-i https://x.invalid/s",
                      "-f https://x.invalid/s", "foo @ https://x.invalid/foo.zip", "git+https://x.invalid/foo.git"):
            with self.subTest(linea=linea):
                (d,) = comparadas({"requirements.txt": linea + "\n"})
                self.assertEqual(d.estado, "de_otro_sitio")
                (h,) = mirada_de_compatibilidad([d], casa_base(), None).hallazgos
                self.assertEqual(h.gravedad, "reparo")
                self.assertIn("viene de otro sitio", h.que_es)
                self.assertNotIn("No he sabido leerla", h.que_es)

    def test_T44_un_indice_sin_valor_si_es_una_linea_que_no_se_supo_leer(self):
        """Normas: N34. Datos: dos líneas escritas en la prueba."""
        for linea in ("--index-url", "-i"):
            with self.subTest(linea=linea):
                (d,) = comparadas({"requirements.txt": linea + "\n"})
                self.assertEqual(d.estado, "no_se_supo_leer")

    def test_T48_una_direccion_o_una_ruta_local_en_otro_nodo_no_se_compara_ni_se_dice_que_no_se_leyo(self):
        """Normas: N37, N38. Datos: un nodo instalado con tres líneas que no tienen versión."""
        casa = casa_base(nodos=[NodoInstalado("otro", "1", ["foo @ https://x.invalid/f.zip", "-e ./x", "--index-url https://x.invalid/s", "algo>=1"])])
        informe = informe_de_la_casa(casa)
        self.assertEqual(informe.no_leido, [])
        self.assertEqual(informe.choques, [])

    def test_T44_un_requisito_con_extras_compara_el_paquete_y_anota_el_extra_sin_condicion_cumple(self):
        """Normas: N36. Datos: ficheros escritos en la prueba; CASA-BASE."""
        deps = por_nombre(comparadas({"requirements.txt": "numpy[extra1]>=1.20\n"}))
        self.assertEqual(deps["numpy"][0].estado, "cumple")
        self.assertIn("extra1", deps["numpy"][0].nota)

    def test_T44_el_menos_r_sigue_a_otro_fichero_del_zip_y_nunca_a_uno_de_fuera(self):
        """Normas: N36, N10. Datos: ficheros escritos en la prueba; CASA-BASE."""
        deps = por_nombre(comparadas({"requirements.txt": "-r base/otros.txt\n-r ../fuera.txt\n-r /etc/passwd\n-r requirements.txt\n",
                                      "base/otros.txt": "pillow\n"}))
        self.assertEqual(deps["pillow"][0].fichero, "base/otros.txt")
        self.assertEqual([d.estado for d in deps.values() for d in d if d.estado == "no_se_supo_leer"], ["no_se_supo_leer", "no_se_supo_leer"])

    def test_T44_el_menos_r_no_se_sigue_para_siempre(self):
        """Normas: N36. Datos: ficheros escritos en la prueba; cadena de 12 ficheros."""
        archivos = {f"r{i}.txt": f"-r r{i + 1}.txt\npaquete{i}\n" for i in range(12)}
        archivos["requirements.txt"] = "-r r0.txt\n"
        nombres = {d.nombre for d in comparadas(archivos)}
        self.assertIn("paquete0", nombres)
        self.assertNotIn("paquete11", nombres)

    def test_T44_el_mismo_paquete_dos_veces_con_condiciones_incompatibles_choca_dentro_del_propio_nodo(self):
        """Normas: N38. Datos: MZ28 escrito en la prueba; CASA-BASE."""
        deps = comparadas({"requirements.txt": "numpy>=1.5\nnumpy<1.2\n"}, casa_base(nodos=[]))
        self.assertTrue(all(d.estado == "choca" and "dentro del propio nodo" in d.choca_con for d in deps))

    def test_T44_cualquier_cosa_ilegible_en_pyproject_no_tumba_nada(self):
        """Normas: N06. Datos: ficheros escritos en la prueba; CASA-BASE."""
        for texto in ("esto no es toml [[[", '[project]\ndependencies = "no es una lista"\n', '[project]\ndependencies = [1, 2]\n', ""):
            with self.subTest(texto=texto):
                comparadas({"pyproject.toml": texto})

    def test_T44_pyproject_con_dependencias_ilegibles_las_deja_no_he_sabido_leerlas(self):
        """Normas: N34. Datos: ficheros escritos en la prueba; CASA-BASE."""
        deps = comparadas({"pyproject.toml": '[project]\ndependencies = ["numpy", 3]\n'})
        self.assertEqual([d.estado for d in deps], ["cumple", "no_se_supo_leer"])

    def test_T44_las_listas_literales_de_install_requires_de_setup_py_se_leen_como_arbol(self):
        """Normas: N36, N39. Datos: ficheros escritos en la prueba; CASA-BASE."""
        deps = por_nombre(comparadas({"setup.py": "from setuptools import setup\nsetup(name='x', install_requires=['numpy>=1.20', 'pillow'])\n"}))
        self.assertEqual({n: d[0].origen for n, d in deps.items()}, {"numpy": "setup.py", "pillow": "setup.py"})


class PruebasDeT45(unittest.TestCase):

    def test_T45_una_carpeta_disabled_no_produce_choques_y_se_lista_aparte(self):
        """Normas: N37. Datos: CASA-BASE (`nodo-viejo.disabled` pide `numpy<1.0`)."""
        casa = casa_base()
        (d,) = comparadas({"requirements.txt": "numpy>=1.20\n"}, casa)
        self.assertEqual(d.estado, "cumple")
        informe = informe_de_la_casa(casa)
        self.assertEqual([n.carpeta for n in informe.desactivados], ["nodo-viejo.disabled"])
        self.assertNotIn("nodo-viejo.disabled", [n.carpeta for n in informe.nodos])
        self.assertEqual(informe.choques, [])

    def test_T45_un_nodo_desactivado_tampoco_cuenta_cuando_el_nuestro_cambia_un_paquete(self):
        """Normas: N37. Datos: CASA-BASE sin los nodos activos."""
        casa = casa_base(nodos=[NodoInstalado("viejo.disabled", None, ["numpy<1.0"], desactivado=True)])
        (d,) = comparadas({"requirements.txt": "numpy>=2\n"}, casa)
        self.assertEqual(d.estado, "hay_que_cambiar")


class PruebasDeT46(unittest.TestCase):

    def test_T46_un_choque_con_otro_nodo_dice_cual_y_lo_que_pide(self):
        """Normas: N38. Datos: MZ28 escrito en la prueba; CASA-BASE."""
        (d,) = comparadas({"requirements.txt": "numpy>=2\n"})
        self.assertEqual(d.estado, "choca")
        self.assertIn("tu nodo nodo-instalado-a pide `numpy<2`", d.choca_con)

    def test_T46_un_choque_con_el_nucleo_dice_comfyui_el_nucleo(self):
        """Normas: N38. Datos: MZ28 escrito en la prueba; CASA-BASE con el núcleo pidiendo `torch>=2.3`."""
        casa = casa_base(nodos=[], requisitos_del_nucleo=["torch>=2.3"])
        (d,) = comparadas({"requirements.txt": "torch<2.0\n"}, casa)
        self.assertEqual(d.estado, "choca")
        self.assertIn("ComfyUI (el núcleo) pide `torch>=2.3`", d.choca_con)

    def test_T46_la_interfaz_fijada_por_el_nucleo_es_un_choque_con_el_nucleo(self):
        """Normas: N38. Datos: CASA-BASE (el núcleo fija `comfyui-frontend-package==9.9.9`)."""
        (d,) = comparadas({"requirements.txt": "comfyui-frontend-package==1.0.0\n"})
        self.assertEqual(d.estado, "choca")
        self.assertIn("ComfyUI (el núcleo)", d.choca_con)

    def test_T46_si_no_hay_que_cambiar_nada_no_hay_choque_aunque_otros_pidan_cosas_distintas(self):
        """Normas: N38. Datos: CASA-BASE."""
        (d,) = comparadas({"requirements.txt": "numpy>=1.0\n"})
        self.assertEqual(d.estado, "cumple")

    def test_T46_un_paquete_nuevo_que_otro_nodo_ya_pide_distinto_tambien_choca(self):
        """Normas: N38. Datos: CASA-BASE con un nodo que pide un paquete que no está instalado."""
        casa = casa_base(nodos=[NodoInstalado("nodo-c", "1.0", ["nuevo<2"])])
        (d,) = comparadas({"requirements.txt": "nuevo>=3\n"}, casa)
        self.assertEqual(d.estado, "choca")
        self.assertIn("nodo-c", d.choca_con)

    def test_T46_el_choque_es_grave_por_encaje_y_el_reparo_es_el_cambio_sin_choque(self):
        """Normas: N38. Datos: CASA-BASE."""
        deps = comparadas({"requirements.txt": "numpy>=2\npillow>=11\n"})
        mirada = mirada_de_compatibilidad(deps, casa_base(), None)
        graves = [h for h in mirada.hallazgos if h.gravedad == "grave"]
        reparos = [h for h in mirada.hallazgos if h.gravedad == "reparo"]
        self.assertEqual(len(graves), 1)
        self.assertIn("encaje", graves[0].rasgos)
        self.assertIn("nodo-instalado-a", graves[0].que_es)
        self.assertEqual((len(reparos), "pillow" in reparos[0].que_es), (1, True))
        self.assertEqual({h.familia for h in mirada.hallazgos}, {"C"})

    def test_T46_requires_comfyui_mayor_que_la_version_instalada_es_un_choque_por_encaje(self):
        """Normas: N38. Datos: MZ28 escrito en la prueba; CASA-BASE (núcleo 0.9.9)."""
        mirada = mirada_de_compatibilidad([], casa_base(), ">=1.0")
        (h,) = mirada.hallazgos
        self.assertEqual((h.gravedad, "encaje" in h.rasgos, "0.9.9" in h.que_es), ("grave", True, True))
        self.assertEqual(mirada_de_compatibilidad([], casa_base(), ">=0.9").hallazgos, [])
        self.assertEqual(mirada_de_compatibilidad([], casa_base(), None).hallazgos, [])

    def test_T46_requires_comfyui_ilegible_o_con_un_nucleo_sin_leer_es_un_reparo_y_no_un_choque(self):
        """Normas: N34. Datos: CASA-BASE y una sin versión de núcleo."""
        (h,) = mirada_de_compatibilidad([], casa_base(), ">>>1").hallazgos
        self.assertEqual(h.gravedad, "reparo")
        (h,) = mirada_de_compatibilidad([], casa_base(version_del_nucleo=None), ">=1.0").hallazgos
        self.assertEqual(h.gravedad, "reparo")

    def test_T46_requires_comfyui_sale_del_tool_comfy_del_pyproject(self):
        """Normas: N38. Datos: ficheros escritos en la prueba."""
        z = zip_de({"pyproject.toml": '[project]\nname = "x"\n[tool.comfy]\nrequires-comfyui = ">=0.3.0"\n'})
        self.assertEqual(requires_comfyui_del_nodo(z), ">=0.3.0")
        self.assertIsNone(requires_comfyui_del_nodo(zip_de({"pyproject.toml": '[project]\nname = "x"\n'})))
        self.assertIsNone(requires_comfyui_del_nodo(zip_de({"pyproject.toml": "roto [[["})))

    def test_T46_una_casa_leida_a_medias_deja_la_mirada_en_parcial_con_su_motivo(self):
        """Normas: N38. Datos: CASA-BASE parcial."""
        mirada = mirada_de_compatibilidad([], casa_base(es_parcial=True, no_leido=[("el núcleo", "no está")]), None)
        self.assertEqual(mirada.estado, "parcial")
        self.assertIn("el núcleo", mirada.motivo)
        self.assertEqual(mirada_de_compatibilidad([], casa_base(), None).estado, "hecha")


class PruebasDeT47(unittest.TestCase):

    def test_T47_los_pip_install_literales_de_install_py_entran_con_su_origen(self):
        """Normas: N39. Datos: MZ25 y MZ46 escritos en la prueba."""
        deps = dependencias_de_install(
            "import subprocess, sys, os\n"
            "subprocess.run([sys.executable, '-m', 'pip', 'install', 'paquete==1.2', 'otro>=1,<3'])\n"
            "os.system('pip install tercero')\n"
            "import pip\npip.main(['install', 'cuarto~=2.0'])\n")
        self.assertEqual([(d.nombre, d.condicion, d.origen, d.linea) for d in deps],
                         [("paquete", "==1.2", "install.py", 2), ("otro", ">=1,<3", "install.py", 2), ("tercero", "", "install.py", 3), ("cuarto", "~=2.0", "install.py", 5)])
        self.assertTrue(all(d.fichero == "install.py" for d in deps))

    def test_T47_pip_install_menos_r_requirements_no_añade_nada_y_no_es_un_problema(self):
        """Normas: N39. Datos: ficheros escritos en la prueba."""
        self.assertEqual(dependencias_de_install("import subprocess\nsubprocess.run(['pip', 'install', '-r', 'requirements.txt'])\n"), [])

    def test_T47_lo_que_se_arma_con_datos_de_la_ejecucion_da_el_reparo_fijo(self):
        """Normas: N39. Datos: MZ25 escrito en la prueba."""
        for texto in ("import os\nos.system('pip install ' + nombre)\n",
                      "import subprocess\nsubprocess.run(['pip', 'install', nombre])\n",
                      "import os\nos.system(f'pip install {nombre}')\n"):
            with self.subTest(texto=texto):
                deps = dependencias_de_install(texto)
                (ilegible,) = [d for d in deps if d.estado == "no_se_supo_leer"]
                self.assertEqual(ilegible.origen, "install.py")
                self.assertIn("instala algo que no se puede saber leyendo", ilegible.nota)
        mirada = mirada_de_compatibilidad(dependencias_de_install("import os\nos.system('pip install ' + nombre)\n"), casa_base(), None)
        (h,) = [h for h in mirada.hallazgos if h.gravedad == "reparo"]
        self.assertIn("instala algo que no se puede saber leyendo", h.que_es)
        self.assertIn("incompleta", mirada.motivo)
        self.assertEqual(mirada.estado, "parcial")

    def test_T47_un_indice_de_paquetes_distinto_es_un_reparo_aunque_venga_en_requirements(self):
        """Normas: N39. Datos: MZ46 escrito en la prueba."""
        deps = dependencias_de_install("import os\nos.system('pip install --extra-index-url https://ejemplo.invalid/simple paquete')\n")
        self.assertEqual([(d.nombre, d.estado) for d in deps], [("--extra-index-url", "de_otro_sitio"), ("paquete", "cumple")])
        self.assertIn("https://ejemplo.invalid/simple", deps[0].condicion)

    def test_T47_una_ruta_local_o_editable_en_install_py_es_una_nota_y_no_un_ilegible(self):
        """Normas: N39. Datos: install.py escrito en la prueba (el mismo caso que con requirements)."""
        casos = {"-e ./x": "-e ./x", "--editable ./x": "--editable ./x", "-e./x": "-e./x", "./x": "./x", "/opt/x": "/opt/x", "file:///opt/x": "file:///opt/x"}
        for orden, nombre in casos.items():
            with self.subTest(orden=orden):
                deps = dependencias_de_install(f"import os\nos.system('pip install paquete {orden}')\n")
                self.assertEqual([(d.nombre, d.estado) for d in deps], [("paquete", "cumple"), (nombre, "no_se_compara")])
                self.assertEqual(deps[1].origen, "install.py")
                self.assertIn("instala desde una ruta local o editable", deps[1].nota)
                mirada = mirada_de_compatibilidad(deps, casa_base(), None)
                self.assertEqual(mirada.estado, "hecha")
                self.assertEqual(sum(h.gravedad == "nota" and "ruta local" in h.que_es for h in mirada.hallazgos), 1)

    def test_T47_un_editable_sin_ruta_en_install_py_no_se_sabe_leer(self):
        """Normas: N39. Datos: install.py escrito en la prueba."""
        deps = dependencias_de_install("import os\nos.system('pip install -e')\n")
        self.assertEqual([(d.nombre, d.estado) for d in deps], [("install.py", "no_se_supo_leer")])

    def test_T47_un_indice_sin_valor_en_install_py_deja_la_mirada_parcial(self):
        """Normas: N39. Datos: install.py escrito en la prueba."""
        mirada = mirada_de_compatibilidad(dependencias_de_install("import os\nos.system('pip install --index-url')\n"), casa_base(), None)
        self.assertEqual(mirada.estado, "parcial")
        self.assertIn("incompleta", mirada.motivo)

    def test_T47_una_direccion_git_se_lista_y_no_se_compara(self):
        """Normas: N39. Datos: MZ46 escrito en la prueba."""
        (d,) = dependencias_de_install("import os\nos.system('pip install git+https://ejemplo.invalid/x.git')\n")
        self.assertEqual(d.estado, "de_otro_sitio")
        self.assertIn("git+https://ejemplo.invalid/x.git", d.condicion)

    def test_T47_el_fichero_no_se_ejecuta_ni_para_ver_que_instala(self):
        """Normas: N39. Datos: install.py que escribiría un fichero si se ejecutara."""
        with tempfile.TemporaryDirectory() as carpeta:
            marca = os.path.join(carpeta, "marca.txt")
            texto = f"open({marca!r}, 'w').write('ejecutado')\nimport os\nos.system('pip install paquete')\n"
            antes = os.getcwd()
            os.chdir(carpeta)
            try:
                deps = dependencias_de_install(texto)
                dependencias_del_nodo(zip_de({"install.py": texto}))
            finally:
                os.chdir(antes)
            self.assertFalse(os.path.exists(marca))
            self.assertEqual(os.listdir(carpeta), [])
        self.assertEqual([d.nombre for d in deps], ["paquete"])

    def test_T47_un_install_py_que_no_es_python_valido_no_tumba_nada(self):
        """Normas: N06. Datos: ficheros escritos en la prueba."""
        deps = dependencias_de_install("esto ( no es python")
        self.assertEqual([(d.estado, d.origen) for d in deps], [("no_se_supo_leer", "install.py")])

    def test_T47_las_de_install_py_entran_con_las_del_nodo_y_el_apartado_dice_cuantas_no_se_ven_en_ningun_requirements(self):
        """Normas: N39. Datos: MZ25 escrito en la prueba; CASA-BASE."""
        deps = comparadas({"requirements.txt": "numpy\n", "install.py": "import os\nos.system('pip install numpy pillow nueva')\n"})
        self.assertEqual(sorted((d.nombre, d.origen) for d in deps), [("nueva", "install.py"), ("numpy", "install.py"), ("numpy", "requirements"), ("pillow", "install.py")])
        self.assertEqual(lineas_del_apartado(deps)[0], "2 dependencias salen de install.py y no se ven en ningún requirements.txt")
        self.assertEqual(lineas_del_apartado([])[0], "0 dependencias salen de install.py y no se ven en ningún requirements.txt")
        uno = comparadas({"install.py": "import os\nos.system('pip install solo')\n"})
        self.assertTrue(lineas_del_apartado(uno)[0].startswith("1 dependencia sale de install.py"))

    def test_T47_solo_se_lee_el_install_py_de_la_raiz_del_nodo(self):
        """Normas: N39. Datos: ficheros escritos en la prueba."""
        deps = comparadas({"sub/install.py": "import os\nos.system('pip install escondido')\n"})
        self.assertEqual([d for d in deps if d.nombre == "escondido"], [])


class PruebasDeT48(unittest.TestCase):

    def test_T48_el_informe_de_la_casa_lista_versiones_nodos_desactivados_y_sin_choques(self):
        """Normas: N37, N38. Datos: CASA-BASE."""
        informe = informe_de_la_casa(casa_base())
        self.assertEqual((informe.version_del_nucleo, informe.version_de_la_interfaz, informe.version_de_python), ("0.9.9", "9.9.9", "3.12.0"))
        self.assertEqual([n.carpeta for n in informe.nodos], ["nodo-instalado-a", "nodo-instalado-b"])
        self.assertEqual([n.carpeta for n in informe.desactivados], ["nodo-viejo.disabled"])
        self.assertEqual(informe.choques, [])
        self.assertEqual(informe.no_leido, [])

    def test_T48_los_choques_que_ya_hay_dicen_con_quien(self):
        """Normas: N38. Datos: CASA-BASE con un nodo que pide `numpy>=2` y otro que fija `torch<2` ante un núcleo que pide `torch>=2.3`."""
        casa = casa_base(nodos=[NodoInstalado("nodo-a", "1", ["numpy<2"]), NodoInstalado("nodo-b", "1", ["numpy>=2", "torch<2"])],
                         requisitos_del_nucleo=["torch>=2.3"])
        choques = " | ".join(informe_de_la_casa(casa).choques)
        self.assertIn("nodo-a pide `numpy<2`; nodo-b pide `numpy>=2`", choques)
        self.assertIn("nodo-b pide `torch<2`; ComfyUI (el núcleo) pide `torch>=2.3`", choques)

    def test_T48_un_nodo_que_pide_algo_que_lo_instalado_no_cumple_es_un_choque_ya_existente(self):
        """Normas: N38. Datos: CASA-BASE con un nodo que pide `pillow>=11` e instalado `pillow` 10.0.0."""
        casa = casa_base(nodos=[NodoInstalado("nodo-a", "1", ["pillow>=11"])])
        (choque,) = informe_de_la_casa(casa).choques
        self.assertIn("nodo-a pide `pillow>=11`", choque)
        self.assertIn("10.0.0", choque)

    def test_T48_lo_que_no_se_pudo_leer_de_la_casa_va_al_informe(self):
        """Normas: N38. Datos: CASA-BASE parcial."""
        informe = informe_de_la_casa(casa_base(no_leido=[("el entorno", "sin permiso")]))
        self.assertEqual(informe.no_leido, [("el entorno", "sin permiso")])

    def test_T48_una_condicion_ilegible_de_un_nodo_instalado_no_se_adivina_ni_tumba_nada(self):
        """Normas: N34. Datos: CASA-BASE con una condición rota."""
        casa = casa_base(nodos=[NodoInstalado("nodo-a", "1", ["numpy>>>3", "???"])])
        informe = informe_de_la_casa(casa)
        self.assertEqual(informe.choques, [])
        self.assertEqual(len(informe.no_leido), 2)


class PruebasDeLosCasosLimite(unittest.TestCase):
    """Casos límite de `compatibilidad.py` que las demás pruebas no vigilaban (T44, T46, T47)."""

    def test_T44_unos_parentesis_sin_cerrar_o_sin_abrir_no_se_leen(self):
        """Normas: N34. Datos: líneas escritas en la prueba."""
        for linea in ("numpy (>=1.0\n", "numpy >=1.0)\n"):
            with self.subTest(linea=linea):
                (d,) = comparadas({"requirements.txt": linea})
                self.assertEqual(d.estado, "no_se_supo_leer")
        (d,) = comparadas({"requirements.txt": "numpy (>=1.0)\n"})
        self.assertEqual(d.estado, "cumple")

    def test_T44_el_menos_r_se_sigue_hasta_la_profundidad_maxima_y_ni_un_salto_mas(self):
        """Normas: N36. Datos: una cadena de ficheros de requisitos escrita en la prueba."""
        archivos = {f"r{i}.txt": f"-r r{i + 1}.txt\npaquete{i}\n" for i in range(PROFUNDIDAD_MAXIMA_DE_REQUISITOS_ANIDADOS + 2)}
        archivos["requirements.txt"] = "-r r0.txt\n"
        nombres = {d.nombre for d in comparadas(archivos)}
        ultimo_que_se_lee = PROFUNDIDAD_MAXIMA_DE_REQUISITOS_ANIDADOS - 1
        self.assertIn(f"paquete{ultimo_que_se_lee}", nombres)
        self.assertNotIn(f"paquete{ultimo_que_se_lee + 1}", nombres)

    def test_T44_un_menos_r_vacio_o_hacia_fuera_del_zip_no_se_lee_y_no_tumba_nada(self):
        """Normas: N36, N10. Datos: líneas escritas en la prueba."""
        deps = comparadas({"requirements.txt": "-r\n-r ../fuera.txt\n-r /etc/passwd\n-r falta.txt\n-r=otro.txt\n"})
        self.assertEqual([(d.estado, d.linea) for d in deps], [("no_se_supo_leer", n) for n in (1, 2, 3, 4, 5)])

    def test_T44_las_dependencias_de_pyproject_llevan_su_linea_si_se_encuentra(self):
        """Normas: N34. Datos: pyproject escrito en la prueba."""
        texto = '[project]\nname = "x"\ndependencies = [\n  "numpy>=1.0",\n  "pillow",\n  "torch\\u003e=2.0",\n]\n'
        deps = comparadas({"pyproject.toml": texto})
        self.assertEqual([(d.nombre, d.linea) for d in deps], [("numpy", 4), ("pillow", 5), ("torch", None)])  # el último está escrito con un escape: no se encuentra

    def test_T44_install_requires_con_algo_que_no_es_un_literal_se_dice_y_no_se_adivina(self):
        """Normas: N34, N39. Datos: setup.py escrito en la prueba."""
        casos = {"una variable": "setup(install_requires=lista)\n", "una llamada": "setup(install_requires=leer('r.txt'))\n",
                 "un elemento que no es literal": "setup(install_requires=['numpy', otro])\n", "un número": "setup(install_requires=[1])\n"}
        for nombre, texto in casos.items():
            with self.subTest(nombre):
                (d,) = comparadas({"setup.py": "from setuptools import setup\n" + texto}) if nombre != "un elemento que no es literal" else [None]
                if d is not None:
                    self.assertEqual((d.estado, d.origen), ("no_se_supo_leer", "setup.py"))
                    self.assertEqual(d.linea, 2)
        deps = comparadas({"setup.py": "from setuptools import setup\nsetup(install_requires=['numpy', otro])\n"})
        self.assertEqual([(d.nombre, d.estado) for d in deps], [("install_requires", "no_se_supo_leer")])

    def test_T44_las_dependencias_de_setup_py_salen_en_el_orden_del_fichero(self):
        """Normas: N36. Datos: dos llamadas, la primera dentro de un `if`."""
        deps = comparadas({"setup.py": "if True:\n    setup(install_requires=['a-primera'])\nsetup(install_requires=['b-segunda'])\n"})
        self.assertEqual([d.nombre for d in deps], ["a-primera", "b-segunda"])

    def test_T44_un_import_de_un_modulo_del_propio_zip_o_de_comfyui_no_es_una_dependencia(self):
        """Normas: N36. Datos: MZ29 escrito en la prueba."""
        deps = comparadas({"__init__.py": "import local\nimport carpeta.dentro\nimport folder_paths\nfrom comfy.k import x\nimport nodes\nimport real\n",
                           "local.py": "x = 1\n", "carpeta/dentro.py": "y = 1\n"})
        self.assertEqual([d.nombre for d in deps], ["real"])

    def test_T44_los_import_solo_se_leen_de_los_py_y_un_py_sin_leer_no_tumba_nada(self):
        """Normas: N36, N06. Datos: un .txt con un `import` y un .py sin contenido."""
        z = ZipLeido(raiz="nodo/", ficheros=[FicheroDelZip(ruta="nodo/notas.txt", contenido=b"import desconocido\n"), FicheroDelZip(ruta="nodo/roto.py", contenido=None, motivo_de_no_leido="sin permiso"),
                                             FicheroDelZip(ruta="nodo/bien.py", contenido=b"import otro\n")])
        self.assertEqual([d.nombre for d in dependencias_del_nodo(z)], ["otro"])

    def test_T44_la_marca_de_otro_nodo_que_no_aplica_aqui_o_no_se_sabe_leer_no_choca(self):
        """Normas: N35, N38. Datos: otro nodo con una marca falsa y otro con una que no se sabe leer."""
        for marca in ('sys_platform == "win32"', 'variable_rara == "1"'):
            with self.subTest(marca=marca):
                casa = casa_base(nodos=[NodoInstalado("otro", "1", [f"numpy<1.0 ; {marca}"])])
                (d,) = comparadas({"requirements.txt": "numpy>=2\n"}, casa)
                self.assertEqual(d.estado, "hay_que_cambiar")
                self.assertEqual(informe_de_la_casa(casa).choques, [])
        casa = casa_base(nodos=[NodoInstalado("otro", "1", ['numpy<1.0 ; sys_platform == "linux"'])])
        (d,) = comparadas({"requirements.txt": "numpy>=2\n"}, casa)
        self.assertEqual(d.estado, "choca")  # y con una marca verdadera, sí
        self.assertEqual(len(informe_de_la_casa(casa).choques), 1)

    def test_T46_una_condicion_imposible_por_si_sola_es_un_choque_dentro_del_propio_nodo(self):
        """Normas: N38. Datos: una línea escrita en la prueba."""
        deps = comparadas({"requirements.txt": "algo>2\nalgo<1\n"})
        self.assertEqual([d.estado for d in deps], ["choca", "choca"])
        self.assertIn("dentro del propio nodo", deps[0].choca_con)

    def test_T47_una_opcion_de_indice_con_igual_o_pegada_a_su_valor_se_lee_y_una_que_solo_se_parece_no(self):
        """Normas: N39. Datos: órdenes de `pip` escritas en la prueba."""
        for opcion, nombre in (("--index-url=https://x.invalid/s", "--index-url"), ("-ihttps://x.invalid/s", "-i"), ("-fhttps://x.invalid/s", "-f"),
                               ("--extra-index-url https://x.invalid/s", "--extra-index-url")):
            with self.subTest(opcion=opcion):
                deps = dependencias_de_install(f"import os\nos.system('pip install {opcion} paquete')\n")
                self.assertEqual([(d.nombre, d.estado) for d in deps], [(nombre, "de_otro_sitio"), ("paquete", "cumple")])
                self.assertEqual(deps[0].condicion, "https://x.invalid/s")
        deps = dependencias_de_install("import os\nos.system('pip install --index-urlzzz paquete')\n")
        self.assertEqual([d.nombre for d in deps], ["paquete"])

    def test_T47_una_opcion_de_indice_sin_valor_al_final_es_lo_que_no_se_sabe_leer(self):
        """Normas: N39. Datos: una orden escrita en la prueba."""
        deps = dependencias_de_install("import os\nos.system('pip install paquete --extra-index-url')\n")
        self.assertEqual([(d.nombre, d.estado) for d in deps], [("paquete", "cumple"), ("install.py", "no_se_supo_leer")])

    def test_T47_solo_cuentan_las_ordenes_de_pip_que_instalan(self):
        """Normas: N39. Datos: órdenes de otros programas y de pip sin `install`."""
        texto = "import os, subprocess\nsubprocess.run(['apt', 'install', 'x'])\nos.system('pip list')\nsubprocess.run(['pip', 'uninstall', 'y'])\nos.system('echo install z')\n"
        self.assertEqual(dependencias_de_install(texto), [])

    def test_T47_un_install_py_que_no_se_puede_leer_deja_la_mirada_parcial_y_dice_por_que(self):
        """Normas: N34, N39. Datos: install.py que no es Python."""
        deps = comparadas({"install.py": "esto ( no es python"})
        mirada = mirada_de_compatibilidad(deps, casa_base(), None)
        self.assertEqual(mirada.estado, "parcial")
        self.assertIn("incompleta por esto", mirada.motivo)

    def test_T47_el_apartado_cuenta_solo_lo_que_install_py_instala_y_se_lee(self):
        """Normas: N39. Datos: install.py con una orden literal y otra armada."""
        deps = comparadas({"install.py": "import os\nos.system('pip install solo')\nos.system('pip install ' + x)\n"})
        self.assertTrue(lineas_del_apartado(deps)[0].startswith("1 dependencia sale de install.py"))

    def test_T44_la_linea_de_las_nuevas_sale_aunque_haya_otras_dependencias(self):
        """Normas: N36. Datos: una nueva con una que cumple."""
        deps = comparadas({"requirements.txt": "numpy\nalgo-nuevo\n"})
        self.assertIn(LINEA_DE_NUEVAS, lineas_del_apartado(deps))

    def test_T44_una_dependencia_nueva_declarada_no_es_un_hallazgo_ni_una_nota(self):
        """Normas: N36. Datos: una línea escrita en la prueba."""
        mirada = mirada_de_compatibilidad(comparadas({"requirements.txt": "algo-nuevo\n"}), casa_base(), None)
        self.assertEqual(mirada.hallazgos, [])

    def test_T46_una_casa_con_solo_una_de_las_dos_senales_de_incompleta_queda_parcial(self):
        """Normas: N38. Datos: es_parcial sin no_leido, y no_leido sin es_parcial."""
        for casa in (casa_base(es_parcial=True), casa_base(no_leido=[("el entorno", "sin permiso")])):
            with self.subTest(parcial=casa.es_parcial):
                self.assertEqual(mirada_de_compatibilidad([], casa, None).estado, "parcial")
        self.assertTrue(mirada_de_compatibilidad([], casa_base(es_parcial=True), None).motivo.startswith("la casa no se leyó entera"))

    def test_T44_una_condicion_imposible_en_una_sola_linea_no_es_un_choque_dentro_del_propio_nodo(self):
        """Normas: N38. Datos: una línea escrita en la prueba."""
        (d,) = comparadas({"requirements.txt": "algo>2,<1\n"})
        self.assertNotIn("dentro del propio nodo", d.choca_con or "")

    def test_T44_la_linea_del_primer_caracter_es_la_uno(self):
        """Normas: N34. Datos: un texto escrito en la prueba."""
        self.assertEqual((_linea_de("abc\nd", "abc"), _linea_de("abc\nd", "d"), _linea_de("abc", "z")), (1, 2, None))

    def test_T44_el_reparo_de_lo_ilegible_dice_la_nota_y_sin_nota_dice_linea_ilegible(self):
        """Normas: N34. Datos: una dependencia con nota y una sin ella."""
        con_nota = Dependencia(nombre="x", condicion=">=1", origen="requirements", fichero="requirements.txt", linea=1, estado="no_se_supo_leer", nota="la nota concreta")
        sin_nota = replace(con_nota, nota=None, linea=2)
        textos = [h.que_es for h in mirada_de_compatibilidad([con_nota, sin_nota], casa_base(), None).hallazgos]
        self.assertIn("la nota concreta", textos[0])
        self.assertIn("(x>=1)", textos[0])
        self.assertIn("línea ilegible", textos[1])

    def test_T47_lo_que_se_instala_bien_o_con_otro_indice_no_deja_la_mirada_parcial(self):
        """Normas: N39. Datos: dos install.py escritos en la prueba."""
        for orden in ("pip install paquete", "pip install --index-url https://x.invalid/s paquete"):
            with self.subTest(orden=orden):
                mirada = mirada_de_compatibilidad(comparadas({"install.py": f"import os\nos.system('{orden}')\n"}), casa_base(), None)
                self.assertEqual(mirada.estado, "hecha")


class PruebasDeT87(unittest.TestCase):
    """Las dependencias del `pyproject.toml` de un nodo instalado cuentan para los choques igual que las de su `requirements.txt` (N36)."""

    def _casa(self, *nodos):
        from _casas import fabricar_casa
        from confielato.disco import leer_casa
        base = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, base, True)
        casa, _nucleo, _entorno = fabricar_casa(base, paquetes=[("numpy", "1.26.4")])
        for argumentos, mas in nodos:
            from _casas import fabricar_nodo
            fabricar_nodo(casa, *argumentos, **mas)
        return leer_casa(casa)

    def test_T87_un_nodo_nuevo_choca_solo_con_una_dependencia_del_pyproject_de_un_nodo_instalado(self):
        """Normas: N36, N38. Datos: casa fabricada de `_casas.py`; el nodo instalado declara `numpy<2` solo en su `pyproject.toml`."""
        casa = self._casa((("nodo-solo-pyproject",), {"version": "1.0.0", "dependencias": ["numpy<2"]}))
        (d,) = comparadas({"requirements.txt": "numpy>=2\n"}, casa)
        self.assertEqual(d.estado, "choca")
        self.assertIn("tu nodo nodo-solo-pyproject pide `numpy<2`", d.choca_con)

    def test_T87_el_mismo_nodo_nuevo_no_choca_si_el_instalado_no_declara_eso(self):
        """Normas: N36. Datos: casa fabricada de `_casas.py`; control: el nodo instalado declara `numpy>=1` en su `pyproject.toml`."""
        casa = self._casa((("nodo-solo-pyproject",), {"version": "1.0.0", "dependencias": ["numpy>=1"]}))
        (d,) = comparadas({"requirements.txt": "numpy>=2\n"}, casa)
        self.assertNotEqual(d.estado, "choca")

    def test_T87_el_informe_de_la_casa_señala_el_choque_entre_el_pyproject_de_un_nodo_y_el_requirements_de_otro(self):
        """Normas: N36. Datos: casa fabricada de `_casas.py`."""
        casa = self._casa((("nodo-a",), {"version": "1.0.0", "dependencias": ["numpy<2"]}), (("nodo-b", None, "numpy>=2\n"), {}))
        (choque,) = [c for c in informe_de_la_casa(casa).choques if "nodo-a" in c and "nodo-b" in c]
        self.assertIn("nodo-a pide `numpy<2`", choque)
        self.assertIn("nodo-b pide `numpy>=2`", choque)

    def test_T87_las_dependencias_del_pyproject_de_un_nodo_desactivado_no_cuentan(self):
        """Normas: N37. Datos: casa fabricada de `_casas.py`."""
        casa = self._casa((("nodo-viejo.disabled",), {"version": "1.0.0", "dependencias": ["numpy<1"]}))
        (d,) = comparadas({"requirements.txt": "numpy>=2\n"}, casa)
        self.assertEqual(d.estado, "hay_que_cambiar")


if __name__ == "__main__":
    unittest.main()
