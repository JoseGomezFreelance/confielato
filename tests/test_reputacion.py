# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de `reputacion.py`: T54, T57, T58, T59, T60 y T62 (0.9, 0.11, N45, N49 a N52).

Los cuerpos de GitHub y del registro son los de la muestra de 0.16 escritos a mano: solo llevan los campos que el programa guarda.
"""
import unittest
from datetime import date

import _ruta  # noqa: F401
from confielato.ajustes import (
    ANFITRION_DE_LA_API_DE_GITHUB,
    ANFITRION_DEL_REGISTRO,
    DIAS_DE_UN_AUTOR_NUEVO,
    DIAS_DE_UN_REPOSITORIO_NUEVO,
    DIAS_SIN_ACTUALIZAR_QUE_AVISAN,
    ESTRELLAS_MINIMAS,
    MAXIMO_DE_PAGINAS_DE_REPOSITORIOS,
    MAXIMO_DE_PETICIONES,
    PETICIONES_PARA_COMPARAR_REPOSITORIOS,
    REPOSITORIOS_POR_PAGINA,
)
from confielato.registros import Afirmaciones, RespuestaDeRed
from confielato.reputacion import (
    calcular_peticiones,
    contar_repositorios,
    leer_afirmaciones,
    leer_estado_del_registro,
    mirada_de_reputacion,
    normalizar_repositorio,
    parece_nodo,
    relacionar_repositorios,
    senales_de_reputacion,
)

HOY = date(2026, 1, 2)


def hace(dias):
    """Una fecha de GitHub, de hace tantos días."""
    return date.fromordinal(HOY.toordinal() - dias).isoformat() + "T12:00:00Z"


def repo(identificador, fork=False, parent=None, source=None, **mas):
    cuerpo = {"id": identificador, "fork": fork}
    if parent is not None:
        cuerpo["parent"] = {"id": parent}
    if source is not None:
        cuerpo["source"] = {"id": source}
    cuerpo.update(mas)
    return cuerpo


def repo_sano(**cambios):
    """Un repositorio de GitHub con las cinco señales apagadas."""
    cuerpo = {"id": 1, "fork": False, "stargazers_count": 500, "archived": False, "created_at": hace(900), "pushed_at": hace(10)}
    cuerpo.update(cambios)
    return cuerpo


def autor_viejo(**cambios):
    cuerpo = {"created_at": hace(2000), "type": "User"}
    cuerpo.update(cambios)
    return cuerpo


def registro_de(estado_del_nodo="NodeStatusActive", editor="PublisherStatusActive", version="NodeVersionStatusActive", repositorio="https://github.com/o/r"):
    cuerpo = {"id": "nodo-x", "status": estado_del_nodo, "publisher": {"status": editor}, "repository": repositorio, "downloads": 1000, "github_stars": 9000,
              "rating": 4.5, "latest_version": {"version": "1.2.0", "status": version, "createdAt": hace(5)}}
    return RespuestaDeRed(destino=ANFITRION_DEL_REGISTRO, ruta="/nodes/nodo-x", para_que="registro", codigo=200, cuerpo=cuerpo)


MISMO = Afirmaciones(z="o/r", u="o/r", r="o/r", relacion="mismo")
OTRO_REPOSITORIO = Afirmaciones(z="o/r", u="o/r", r="otro/distinto", relacion="sin_parentesco")


def reputacion_con(**cambios):
    """`senales_de_reputacion` con datos sanos, cambiando lo que se pida."""
    datos = {"repositorio": repo_sano(), "autor": autor_viejo(), "registro": leer_estado_del_registro(registro_de()), "afirmaciones": MISMO}
    datos.update(cambios)
    return senales_de_reputacion(datos["repositorio"], datos["autor"], datos["registro"], datos["afirmaciones"], HOY)


class PruebasDeLeerLasAfirmaciones(unittest.TestCase):

    def test_la_direccion_de_github_se_recorta_a_propietario_y_repositorio(self):
        """Normas: N43. Datos: direcciones escritas en la prueba (0.11)."""
        for direccion in ("https://github.com/Prop/Repo", "https://github.com/Prop/Repo/", "https://github.com/Prop/Repo.git",
                          "https://github.com/Prop/Repo/tree/main/nodos/mi-nodo", "git+https://github.com/Prop/Repo.git",
                          "http://GITHUB.com/Prop/Repo", "git@github.com:Prop/Repo.git", "github.com/Prop/Repo", "https://www.github.com/Prop/Repo"):
            with self.subTest(direccion=direccion):
                self.assertEqual(normalizar_repositorio(direccion), "Prop/Repo")

    def test_lo_que_no_es_de_github_o_no_es_una_direccion_no_se_normaliza(self):
        """Normas: N43. Datos: MZ36."""
        for direccion in ("https://gitlab.com/p/r", "https://codeberg.org/p/r", "https://github.com/solo-propietario", "", None, 5,
                          "https://github.com.evil.invalid/p/r", "https://evil.invalid/github.com/p/r"):
            with self.subTest(direccion=direccion):
                self.assertIsNone(normalizar_repositorio(direccion))

    def test_z_es_la_primera_de_repository_source_y_source_code_y_u_es_lo_que_confirma_quien_revisa(self):
        """Normas: N43. Datos: pyproject escritos en la prueba."""
        casos = [('[project.urls]\nRepository = "https://github.com/a/uno"\nSource = "https://github.com/b/dos"\n', "a/uno"),
                 ('[project.urls]\nSource = "https://github.com/b/dos"\n"Source Code" = "https://github.com/c/tres"\n', "b/dos"),
                 ('[project.urls]\n"Source Code" = "https://github.com/c/tres"\nHomepage = "https://github.com/h/h"\n', "c/tres")]
        for texto, esperado in casos:
            with self.subTest(esperado=esperado):
                a = leer_afirmaciones(texto, "https://github.com/yo/mio")
                self.assertEqual((a.z, a.u, a.r), (esperado, "yo/mio", None))

    def test_un_zip_sin_repository_no_tiene_z_y_uno_que_no_es_de_github_guarda_lo_escrito(self):
        """Normas: N43. Datos: MZ36."""
        self.assertIsNone(leer_afirmaciones('[project]\nname = "x"\n', "yo/mio").z)
        self.assertIsNone(leer_afirmaciones("roto [[[", "yo/mio").z)
        self.assertIsNone(leer_afirmaciones(None, "yo/mio").z)
        self.assertEqual(leer_afirmaciones('[project.urls]\nRepository = "https://gitlab.com/p/r"\n', "yo/mio").z, "https://gitlab.com/p/r")


class PruebasDeT54(unittest.TestCase):

    def _afirmaciones(self, z="a/uno", u="a/uno", r="a/uno"):
        return Afirmaciones(z=z, u=u, r=r)

    def test_T54_con_todo_distinto_el_orden_es_el_de_0_11_y_cabe_en_el_tope(self):
        """Normas: N45. Datos: tres repositorios de tres autores, escritos en la prueba."""
        plan = calcular_peticiones(self._afirmaciones("b/dos", "a/uno", "c/tres"), "nodo-x", 60)
        self.assertEqual([(p.destino, p.ruta) for p in plan.hechas], [
            (ANFITRION_DEL_REGISTRO, "/nodes/nodo-x"), (ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/uno"), (ANFITRION_DE_LA_API_DE_GITHUB, "/repos/b/dos"),
            (ANFITRION_DE_LA_API_DE_GITHUB, "/repos/c/tres"), (ANFITRION_DE_LA_API_DE_GITHUB, "/users/a"), (ANFITRION_DE_LA_API_DE_GITHUB, "/users/b"),
            (ANFITRION_DE_LA_API_DE_GITHUB, "/users/c"), (ANFITRION_DE_LA_API_DE_GITHUB, "/users/a/repos")])
        self.assertEqual(plan.sacrificadas, [])
        self.assertEqual((plan.minimo, plan.maximo), (8, MAXIMO_DE_PETICIONES))
        comparar = [p for p in plan.hechas if p.ruta in ("/repos/b/dos", "/repos/c/tres", "/users/b", "/users/c")]
        self.assertEqual(len(comparar), PETICIONES_PARA_COMPARAR_REPOSITORIOS)

    def test_T54_lo_normal_son_cuatro_peticiones_y_hasta_diez_con_las_paginas(self):
        """Normas: N45. Datos: un repositorio que coincide con el del zip y el del registro."""
        plan = calcular_peticiones(self._afirmaciones(), "nodo-x", 60)
        self.assertEqual([p.ruta for p in plan.hechas], ["/nodes/nodo-x", "/repos/a/uno", "/users/a", "/users/a/repos"])
        self.assertEqual((plan.minimo, plan.maximo), (4, 4 + MAXIMO_DE_PAGINAS_DE_REPOSITORIOS - 1))
        self.assertTrue(all(p.para_que for p in plan.hechas))

    def test_T54_si_el_limite_no_alcanza_se_sacrifica_de_abajo_arriba(self):
        """Normas: N45. Datos: tres repositorios de tres autores, escritos en la prueba."""
        a = self._afirmaciones("b/dos", "a/uno", "c/tres")
        lista, c, b, a_, rc, rb = "/users/a/repos", "/users/c", "/users/b", "/users/a", "/repos/c/tres", "/repos/b/dos"
        esperado = {6: [lista], 5: [lista, c], 4: [lista, c, b], 3: [lista, c, b, a_], 2: [lista, c, b, a_, rc], 1: [lista, c, b, a_, rc, rb]}
        for tope, sacrificadas in esperado.items():
            with self.subTest(tope=tope):
                plan = calcular_peticiones(a, "nodo-x", tope)
                self.assertEqual([p.ruta for p in plan.sacrificadas][: len(sacrificadas)], sacrificadas)
                self.assertLessEqual(sum(p.destino == ANFITRION_DE_LA_API_DE_GITHUB for p in plan.hechas), tope)
                self.assertEqual(plan.hechas[0].destino, ANFITRION_DEL_REGISTRO)  # el registro no gasta límite de GitHub y es lo primero

    def test_T54_si_el_limite_alcanza_no_se_sacrifica_nada(self):
        """Normas: N45. Datos: tres repositorios de tres autores, con el límite justo."""
        plan = calcular_peticiones(self._afirmaciones("b/dos", "a/uno", "c/tres"), "nodo-x", 7)
        self.assertEqual((plan.sacrificadas, len(plan.hechas)), ([], 8))

    def test_T54_sin_limite_en_github_solo_queda_el_registro_y_todo_lo_demas_queda_sin_verificar(self):
        """Normas: N45. Datos: tres repositorios de tres autores."""
        plan = calcular_peticiones(self._afirmaciones("b/dos", "a/uno", "c/tres"), "nodo-x", 0)
        self.assertEqual([p.ruta for p in plan.hechas], ["/nodes/nodo-x"])
        self.assertEqual(len(plan.sacrificadas), 7)
        self.assertEqual(plan.sacrificadas[0].ruta, "/users/a/repos")
        self.assertEqual(plan.sacrificadas[-1].ruta, "/repos/a/uno")

    def test_T54_dos_afirmaciones_iguales_se_preguntan_una_vez_y_un_mismo_autor_tambien(self):
        """Normas: N45. Datos: Z y R iguales entre sí y distintas de U; otro repositorio del mismo autor."""
        plan = calcular_peticiones(self._afirmaciones("B/Dos", "a/uno", "b/dos"), "nodo-x", 60)
        self.assertEqual([p.ruta for p in plan.hechas if p.ruta.startswith("/repos/")], ["/repos/a/uno", "/repos/B/Dos"])
        plan = calcular_peticiones(self._afirmaciones("a/otro", "a/uno", "a/uno"), "nodo-x", 60)
        self.assertEqual([p.ruta for p in plan.hechas if p.ruta.startswith("/users/")], ["/users/a", "/users/a/repos"])

    def test_T54_lo_que_no_es_de_github_o_no_se_sabe_no_se_pregunta(self):
        """Normas: N45. Datos: MZ36 y un registro sin repositorio."""
        plan = calcular_peticiones(self._afirmaciones("https://gitlab.com/p/r", "a/uno", None), "nodo-x", 60)
        self.assertEqual([p.ruta for p in plan.hechas], ["/nodes/nodo-x", "/repos/a/uno", "/users/a", "/users/a/repos"])
        sin_u = calcular_peticiones(self._afirmaciones("a/uno", None, None), "nodo-x", 60)
        self.assertEqual([p.ruta for p in sin_u.hechas], ["/nodes/nodo-x"])

    def test_T54_un_nombre_que_no_es_valido_no_sale_de_la_maquina(self):
        """Normas: N45, 0.9. Datos: nombres con barras, espacios, puntos seguidos y signos de consulta."""
        for nombre in ("../x", "a b", "a/b", "x?y=1", "", None):
            with self.subTest(nombre=nombre):
                self.assertEqual(calcular_peticiones(self._afirmaciones(), nombre, 60).hechas[0].ruta, "/repos/a/uno")
        for u in ("a/uno x", "a b/uno", "a/../b", "a/uno?x"):
            with self.subTest(u=u):
                self.assertEqual([p.ruta for p in calcular_peticiones(self._afirmaciones(u, u, u), "nodo-x", 60).hechas], ["/nodes/nodo-x"])


class PruebasDeT57(unittest.TestCase):

    def test_T57_lo_bueno_del_registro_vale_si_el_repositorio_es_el_mismo(self):
        """Normas: N49. Datos: MB01 y MB06 escritos en la prueba."""
        mismo = reputacion_con()
        self.assertEqual(mismo.senales["no_verificada_por_el_registro"], "no")
        otro = reputacion_con(afirmaciones=OTRO_REPOSITORIO)
        self.assertEqual(otro.senales["no_verificada_por_el_registro"], "no_mirada")  # ni a favor ni en contra
        self.assertFalse(otro.el_registro_es_del_mismo_repositorio)
        renombrado = reputacion_con(afirmaciones=Afirmaciones(z="o/r", u="o/r", r="nuevo/nombre", relacion="mismo_con_otro_nombre"))
        self.assertEqual(renombrado.senales["no_verificada_por_el_registro"], "no")
        sin_repo = reputacion_con(afirmaciones=Afirmaciones(z="o/r", u="o/r", r=None, relacion="mismo"))
        self.assertEqual(sin_repo.senales["no_verificada_por_el_registro"], "no_mirada")

    def test_T57_las_estrellas_y_las_descargas_del_registro_nunca_cuentan_a_favor(self):
        """Normas: N49. Datos: un repositorio con una estrella y un registro con nueve mil."""
        for afirmaciones in (MISMO, OTRO_REPOSITORIO):
            with self.subTest(r=afirmaciones.r):
                r = reputacion_con(repositorio=repo_sano(stargazers_count=1), afirmaciones=afirmaciones)
                self.assertEqual(r.senales["pocas_estrellas"], "si")

    def test_T57_lo_malo_del_registro_vale_aunque_el_repositorio_sea_otro(self):
        """Normas: N49. Datos: MB02 y MB06."""
        registro = leer_estado_del_registro(registro_de(estado_del_nodo="NodeStatusBanned"))
        for afirmaciones in (MISMO, OTRO_REPOSITORIO):
            with self.subTest(r=afirmaciones.r):
                r = reputacion_con(registro=registro, afirmaciones=afirmaciones)
                self.assertEqual(len(r.marcas), 1)
                self.assertTrue(any("grave" == h.gravedad and "marca" in h.rasgos for h in mirada_de_reputacion(r, afirmaciones).hallazgos))

    def test_T57_un_registro_que_no_conoce_el_nodo_es_una_senal_aunque_el_repositorio_sea_otro(self):
        """Normas: N49. Datos: MB05 (404)."""
        registro = leer_estado_del_registro(RespuestaDeRed(destino=ANFITRION_DEL_REGISTRO, ruta="/nodes/x", codigo=404))
        self.assertIs(registro.conocido, False)
        for afirmaciones in (MISMO, Afirmaciones(z="o/r", u="o/r", r=None, relacion="mismo")):
            self.assertEqual(reputacion_con(registro=registro, afirmaciones=afirmaciones).senales["no_verificada_por_el_registro"], "si")

    def test_T57_un_registro_que_no_se_pudo_leer_deja_la_senal_sin_mirar(self):
        """Normas: N48, N49. Datos: MB07 (5xx e ilegible)."""
        for recibida in (RespuestaDeRed(codigo=503, causa_del_fallo="el servidor respondió 503"), RespuestaDeRed(codigo=200, cuerpo=None, causa_del_fallo="respuesta ilegible"),
                          None, RespuestaDeRed(codigo=200, cuerpo={"status": 3}), RespuestaDeRed(codigo=200, cuerpo=["no", "es", "un", "diccionario"])):
            with self.subTest(recibida=recibida):
                registro = leer_estado_del_registro(recibida)
                self.assertEqual(registro.estado, "no_mirada")
                self.assertTrue(registro.motivo)
                self.assertEqual(reputacion_con(registro=registro).senales["no_verificada_por_el_registro"], "no_mirada")


class PruebasDeT58(unittest.TestCase):

    def test_T58_banned_deleted_y_flagged_son_marcas_del_nodo_del_editor_o_de_la_version(self):
        """Normas: N50. Datos: MB02 (cinco respuestas con nombres inventados)."""
        casos = [(dict(estado_del_nodo="NodeStatusBanned"), "el nodo", "banned"), (dict(estado_del_nodo="NodeStatusDeleted"), "el nodo", "deleted"),
                 (dict(editor="PublisherStatusBanned"), "el editor", "banned"), (dict(version="NodeVersionStatusBanned"), "la última versión", "banned"),
                 (dict(version="NodeVersionStatusFlagged"), "la última versión", "flagged"), (dict(editor="publisherstatusdeleted"), "el editor", "deleted")]
        for cambios, quien, marca in casos:
            with self.subTest(cambios=cambios):
                registro = leer_estado_del_registro(registro_de(**cambios))
                self.assertEqual(len(registro.marcas), 1)
                self.assertIn(quien, registro.marcas[0])
                self.assertIn(marca, registro.marcas[0].lower())

    def test_T58_el_registro_limpio_no_deja_marcas(self):
        """Normas: N50. Datos: MB01."""
        registro = leer_estado_del_registro(registro_de())
        self.assertEqual((registro.estado, registro.marcas, registro.conocido), ("hecha", [], True))
        self.assertEqual((registro.ultima_version, registro.repositorio, registro.descargas, registro.estrellas, registro.valoracion),
                         ("1.2.0", "https://github.com/o/r", 1000, 9000, 4.5))

    def test_T58_varias_marcas_se_dicen_todas(self):
        """Normas: N50. Datos: un nodo Banned con editor Deleted y versión Flagged."""
        registro = leer_estado_del_registro(registro_de("NodeStatusBanned", "PublisherStatusDeleted", "NodeVersionStatusFlagged"))
        self.assertEqual(len(registro.marcas), 3)

    def test_T58_la_marca_de_una_version_dice_cual_es_y_si_es_la_del_zip(self):
        """Normas: N50. Datos: la última versión del registro, la 1.2.0, Flagged; zips que declaran esa, otra o ninguna."""
        r = reputacion_con(registro=leer_estado_del_registro(registro_de(version="NodeVersionStatusFlagged")))
        for del_zip, dice in (("1.2.0", "Es la misma que declara el zip."), ("1.1.0", "El zip declara otra, la 1.1.0."), (None, "No se sabe si es la del zip.")):
            with self.subTest(del_zip=del_zip):
                (h,) = [h for h in mirada_de_reputacion(r, MISMO, del_zip).hallazgos if "marca" in h.rasgos]
                self.assertEqual(h.que_es, f"El registro de Comfy lo marca: la última versión del registro, la 1.2.0, está Flagged. {dice}")
                self.assertEqual(h.gravedad, "grave")  # la regla 2 no cambia
        del_nodo = reputacion_con(registro=leer_estado_del_registro(registro_de("NodeStatusBanned")))
        (h,) = [h for h in mirada_de_reputacion(del_nodo, MISMO, "1.1.0").hallazgos if "marca" in h.rasgos]
        self.assertEqual(h.que_es, "El registro de Comfy lo marca: el nodo está Banned.")

    def test_T58_pending_no_es_una_marca_es_una_senal_y_el_informe_dice_su_estado(self):
        """Normas: N50. Datos: MB03."""
        registro = leer_estado_del_registro(registro_de(version="NodeVersionStatusPending"))
        self.assertEqual(registro.marcas, [])
        self.assertIn("Pending", registro.estado_de_la_ultima_version)
        for afirmaciones in (MISMO, OTRO_REPOSITORIO):  # lo malo vale siempre
            r = reputacion_con(registro=registro, afirmaciones=afirmaciones)
            self.assertEqual(r.senales["no_verificada_por_el_registro"], "si")
            self.assertIn("Pending", r.estado_de_la_ultima_version)
            mirada = mirada_de_reputacion(r, afirmaciones)
            self.assertFalse(any("marca" in h.rasgos for h in mirada.hallazgos))
            self.assertTrue(any("Pending" in h.que_es and h.gravedad == "nota" for h in mirada.hallazgos))

    def test_T58_pending_sola_no_hace_reputacion_debil_y_con_otra_senal_si(self):
        """Normas: N50, N51. Datos: MB03."""
        pendiente = leer_estado_del_registro(registro_de(version="NodeVersionStatusPending"))
        self.assertFalse(reputacion_con(registro=pendiente).es_debil)
        self.assertTrue(reputacion_con(registro=pendiente, repositorio=repo_sano(stargazers_count=0)).es_debil)

    def test_T58_el_estado_se_lee_sin_distinguir_mayusculas_ni_prefijo(self):
        """Normas: N50. Datos: estados escritos de varias maneras."""
        for estado in ("Banned", "BANNED", "banned", "NodeStatusBanned"):
            with self.subTest(estado=estado):
                self.assertEqual(len(leer_estado_del_registro(registro_de(estado_del_nodo=estado)).marcas), 1)

    def test_T58_un_estado_que_no_es_texto_no_tumba_nada_y_no_es_una_marca(self):
        """Normas: N48, N50. Datos: campos con tipos raros."""
        cuerpo = registro_de().cuerpo
        cuerpo.update({"status": None, "publisher": "no es un diccionario", "latest_version": [1, 2], "downloads": "muchas", "github_stars": None, "rating": "alta"})
        registro = leer_estado_del_registro(RespuestaDeRed(codigo=200, cuerpo=cuerpo))
        self.assertEqual((registro.marcas, registro.descargas, registro.estrellas, registro.valoracion), ([], None, None, None))


class PruebasDeT59(unittest.TestCase):

    def test_T59_con_una_senal_no_es_debil_con_dos_o_mas_si(self):
        """Normas: N51. Datos: GitHub y registro escritos en la prueba."""
        una = {"autor": autor_viejo(created_at=hace(5))}
        dos = {"autor": autor_viejo(created_at=hace(5)), "repositorio": repo_sano(stargazers_count=0)}
        cinco = {"autor": autor_viejo(created_at=hace(5)), "repositorio": repo_sano(stargazers_count=0, created_at=hace(2), pushed_at=hace(1000)),
                 "registro": leer_estado_del_registro(RespuestaDeRed(codigo=404))}
        ninguna = {}
        for datos, debil, cuantas in ((ninguna, False, 0), (una, False, 1), (dos, True, 2), (cinco, True, 5)):
            with self.subTest(cuantas=cuantas):
                r = reputacion_con(**datos)
                self.assertEqual((sum(v == "si" for v in r.senales.values()), r.es_debil), (cuantas, debil))
                self.assertEqual(len(r.senales), 5)

    def test_T59_los_cinco_umbrales_son_los_de_0_13_y_no_cuentan_justo_en_el_borde(self):
        """Normas: N51. Datos: fechas y estrellas en el borde de cada umbral."""
        casos = [("autor_nuevo", dict(autor=autor_viejo(created_at=hace(DIAS_DE_UN_AUTOR_NUEVO - 1))), dict(autor=autor_viejo(created_at=hace(DIAS_DE_UN_AUTOR_NUEVO)))),
                 ("repositorio_nuevo", dict(repositorio=repo_sano(created_at=hace(DIAS_DE_UN_REPOSITORIO_NUEVO - 1))), dict(repositorio=repo_sano(created_at=hace(DIAS_DE_UN_REPOSITORIO_NUEVO)))),
                 ("pocas_estrellas", dict(repositorio=repo_sano(stargazers_count=ESTRELLAS_MINIMAS - 1)), dict(repositorio=repo_sano(stargazers_count=ESTRELLAS_MINIMAS))),
                 ("sin_actualizar", dict(repositorio=repo_sano(pushed_at=hace(DIAS_SIN_ACTUALIZAR_QUE_AVISAN + 1))), dict(repositorio=repo_sano(pushed_at=hace(DIAS_SIN_ACTUALIZAR_QUE_AVISAN))))]
        for senal, dentro, fuera in casos:
            with self.subTest(senal=senal):
                self.assertEqual(reputacion_con(**dentro).senales[senal], "si")
                self.assertEqual(reputacion_con(**fuera).senales[senal], "no")

    def test_T59_un_repositorio_archivado_es_un_reparo_por_si_solo(self):
        """Normas: N51. Datos: MA04."""
        r = reputacion_con(repositorio=repo_sano(archived=True))
        self.assertFalse(r.es_debil)
        self.assertTrue(r.archivado)
        mirada = mirada_de_reputacion(r, MISMO)
        self.assertEqual([(h.gravedad, "archivado" in h.rasgos) for h in mirada.hallazgos], [("reparo", True)])
        self.assertEqual(mirada_de_reputacion(reputacion_con(), MISMO).hallazgos, [])

    def test_T59_la_reputacion_debil_es_un_reparo_y_nunca_un_hallazgo_grave(self):
        """Normas: N51. Datos: GitHub escrito en la prueba."""
        r = reputacion_con(autor=autor_viejo(created_at=hace(5)), repositorio=repo_sano(stargazers_count=0))
        hallazgos = mirada_de_reputacion(r, MISMO).hallazgos
        self.assertEqual([(h.gravedad, "reputacion_debil" in h.rasgos, h.familia) for h in hallazgos], [("reparo", True, "R")])

    def test_T59_un_campo_que_falta_deja_su_senal_sin_mirar_y_se_dice_no_disponible(self):
        """Normas: N48, N51. Datos: un repositorio sin `pushed_at` ni estrellas."""
        cuerpo = repo_sano()
        del cuerpo["pushed_at"]
        del cuerpo["stargazers_count"]
        r = reputacion_con(repositorio=cuerpo)
        self.assertEqual((r.senales["sin_actualizar"], r.senales["pocas_estrellas"]), ("no_mirada", "no_mirada"))
        self.assertEqual(sorted(r.campos_no_disponibles), ["pushed_at", "stargazers_count"])
        self.assertEqual(r.estado, "parcial")
        self.assertIsNone(r.es_debil)  # con las dos sin mirar aún podría llegar a dos
        self.assertEqual(reputacion_con(repositorio={**repo_sano(), "pushed_at": "no es una fecha"}).senales["sin_actualizar"], "no_mirada")

    def test_T59_con_las_fuentes_que_faltan_la_reputacion_sale_sin_mirar_con_su_motivo(self):
        """Normas: N48, N53. Datos: ninguna respuesta de GitHub."""
        r = senales_de_reputacion(None, None, None, MISMO, HOY)
        self.assertEqual((r.estado, r.es_debil), ("no_mirada", None))
        self.assertTrue(r.motivo)
        self.assertEqual(set(r.senales.values()), {"no_mirada"})
        mirada = mirada_de_reputacion(r, MISMO)
        self.assertEqual((mirada.nombre, mirada.estado, mirada.hallazgos), ("reputacion", "no_mirada", []))
        self.assertEqual(mirada.motivo, r.motivo)

    def test_T59_solo_el_repositorio_o_solo_el_autor_dejan_la_mirada_parcial(self):
        """Normas: N48. Datos: ninguna respuesta del autor / del repositorio."""
        sin_autor = reputacion_con(autor=None)
        self.assertEqual((sin_autor.estado, sin_autor.senales["autor_nuevo"]), ("parcial", "no_mirada"))
        sin_repo = reputacion_con(repositorio=None)
        self.assertEqual((sin_repo.estado, sin_repo.senales["pocas_estrellas"], sin_repo.senales["autor_nuevo"]), ("parcial", "no_mirada", "no"))

    def test_T59_el_conteo_del_autor_se_guarda_en_la_reputacion(self):
        """Normas: N52. Datos: lista de repositorios escrita en la prueba."""
        conteo = contar_repositorios([[repo(1, stargazers_count=3, name="comfy-a", topics=[]), repo(2, stargazers_count=4, name="otro", topics=[])]])
        r = senales_de_reputacion(repo_sano(), autor_viejo(), leer_estado_del_registro(registro_de()), MISMO, HOY, conteo)
        self.assertEqual((r.repositorios_del_autor, r.estrellas_del_autor, r.parecen_nodo, r.al_menos), (2, 7, 1, False))


class PruebasDeT60(unittest.TestCase):

    def test_T60_parece_nodo_por_tema_nombre_o_descripcion_sin_distinguir_mayusculas(self):
        """Normas: N52. Datos: MA03 escrito en la prueba."""
        base = dict(fork=False, topics=[], name="otra-cosa", description="nada")
        for cambio in (dict(topics=["python", "ComfyUI-nodes"]), dict(topics=["comfyui"]), dict(name="Mi-Comfy-Pack"), dict(description="Un nodo de ComfyUI para X"),
                       dict(description="COMFYUI")):
            with self.subTest(cambio=cambio):
                self.assertEqual(parece_nodo({**base, **cambio}), (True, False))
        self.assertEqual(parece_nodo(base), (False, False))
        self.assertEqual(parece_nodo({**base, "topics": ["no-comfyui"], "description": "comfy"}), (False, False))  # el tema ha de empezar así; «comfy» solo vale en el nombre

    def test_T60_un_fork_no_cuenta_aunque_lo_parezca(self):
        """Normas: N52. Datos: un fork de un nodo."""
        self.assertEqual(parece_nodo(dict(fork=True, topics=["comfyui"], name="comfy-x", description="comfyui")), (False, False))

    def test_T60_sin_campos_se_decide_con_los_que_haya_y_se_dice(self):
        """Normas: N52. Datos: MA15 (repositorios con campos que faltan)."""
        self.assertEqual(parece_nodo(dict(name="mi-comfy")), (True, True))
        self.assertEqual(parece_nodo(dict(fork=False, name="nada", description="nada")), (False, True))  # sin `topics`
        self.assertEqual(parece_nodo({}), (False, True))
        self.assertEqual(parece_nodo(dict(fork=False, topics=None, name="nada", description=None)), (False, True))
        self.assertEqual(parece_nodo("no es un diccionario"), (False, True))

    def test_T60_contar_repositorios_suma_repositorios_estrellas_y_nodos(self):
        """Normas: N52. Datos: dos páginas de repositorios escritas en la prueba."""
        pagina_1 = [repo(i, stargazers_count=2, name="comfy-" + str(i), topics=[], description="x") for i in range(3)] + [repo(9, fork=True, stargazers_count=1, name="comfy-fork", topics=[], description="")]
        pagina_2 = [repo(10, stargazers_count=5, name="x", topics=["comfyui"], description="")]
        conteo = contar_repositorios([pagina_1, pagina_2])
        self.assertEqual((conteo.repositorios, conteo.estrellas, conteo.parecen_nodo, conteo.al_menos, conteo.solo_con_los_campos_disponibles), (5, 12, 4, False, False))

    def test_T60_si_se_pasa_de_las_paginas_las_cifras_son_minimas(self):
        """Normas: N52. Datos: tres páginas llenas."""
        llena = [repo(i, stargazers_count=1, name="x", topics=[], description="") for i in range(REPOSITORIOS_POR_PAGINA)]
        tres = contar_repositorios([llena] * MAXIMO_DE_PAGINAS_DE_REPOSITORIOS)
        self.assertEqual((tres.repositorios, tres.al_menos), (REPOSITORIOS_POR_PAGINA * MAXIMO_DE_PAGINAS_DE_REPOSITORIOS, True))
        self.assertFalse(contar_repositorios([llena] * (MAXIMO_DE_PAGINAS_DE_REPOSITORIOS - 1) + [llena[:-1]]).al_menos)
        self.assertFalse(contar_repositorios([llena]).al_menos)

    def test_T60_los_campos_que_faltan_se_cuentan_con_los_que_hay_y_se_dice(self):
        """Normas: N52. Datos: repositorios sin estrellas ni tema."""
        conteo = contar_repositorios([[dict(id=1, name="comfy-a"), dict(id=2, stargazers_count=4, fork=False, name="x", topics=[], description="")]])
        self.assertEqual((conteo.repositorios, conteo.estrellas, conteo.parecen_nodo, conteo.solo_con_los_campos_disponibles), (2, 4, 1, True))
        vacio = contar_repositorios([])
        self.assertEqual((vacio.repositorios, vacio.estrellas, vacio.parecen_nodo, vacio.al_menos), (0, 0, 0, False))
        raro = contar_repositorios([["no", "son", "diccionarios"], "tampoco"])
        self.assertTrue(raro.solo_con_los_campos_disponibles)

    def test_T60_un_repositorio_sin_descripcion_no_es_un_campo_que_falta(self):
        """Normas: N52. Datos: `description` a `null`, como lo da GitHub, y sin la clave."""
        sin_descripcion = dict(id=1, stargazers_count=4, fork=False, name="x", topics=[], description=None)
        self.assertFalse(contar_repositorios([[sin_descripcion]]).solo_con_los_campos_disponibles)
        del sin_descripcion["description"]
        self.assertTrue(contar_repositorios([[sin_descripcion]]).solo_con_los_campos_disponibles)

    def test_T60_la_mirada_dice_contados_solo_con_los_campos_disponibles(self):
        """Normas: N52. Datos: un conteo con campos que faltaban."""
        conteo = contar_repositorios([[dict(id=1, name="comfy-a")]])
        r = senales_de_reputacion(repo_sano(), autor_viejo(), leer_estado_del_registro(registro_de()), MISMO, HOY, conteo)
        self.assertTrue(r.contados_solo_con_los_campos_disponibles)
        textos = " ".join(h.que_es for h in mirada_de_reputacion(r, MISMO).hallazgos)
        self.assertIn("contados solo con los campos disponibles", textos)


class PruebasDeT62(unittest.TestCase):

    def _relacion(self, u, otro, z="a/uno", r="b/dos"):
        """La relación de R con U cuando Z coincide con U, y la de Z con U cuando R coincide."""
        return relacionar_repositorios(Afirmaciones(z=z, u="a/uno", r=r), {"u": u, "z": u if z == "a/uno" else otro, "r": otro}).relacion

    def test_T62_el_mismo_texto_es_el_mismo_repositorio_sin_preguntar_nada(self):
        """Normas: N49. Datos: MA05 (textos iguales con otras mayúsculas)."""
        a = relacionar_repositorios(Afirmaciones(z="A/Uno", u="a/uno", r="a/UNO"), {})
        self.assertEqual(a.relacion, "mismo")
        self.assertEqual(relacionar_repositorios(Afirmaciones(z=None, u="a/uno", r=None), {}).relacion, "mismo")

    def test_T62_el_mismo_id_con_otro_nombre_es_un_renombrado(self):
        """Normas: N49. Datos: MA05."""
        self.assertEqual(self._relacion(repo(7), repo(7)), "mismo_con_otro_nombre")

    def test_T62_un_fork_del_otro_en_cualquiera_de_los_dos_sentidos_es_un_fork(self):
        """Normas: N49. Datos: MA07."""
        self.assertEqual(self._relacion(repo(7), repo(8, fork=True, parent=7, source=7)), "fork")
        self.assertEqual(self._relacion(repo(7), repo(8, fork=True, source=7)), "fork")
        self.assertEqual(self._relacion(repo(7), repo(8, fork=True, parent=7)), "fork")
        self.assertEqual(self._relacion(repo(7, fork=True, parent=8, source=8), repo(8)), "fork")
        self.assertEqual(self._relacion(repo(7, fork=True, parent=6, source=8), repo(8)), "fork")

    def test_T62_dos_forks_del_mismo_origen(self):
        """Normas: N49. Datos: MA07."""
        self.assertEqual(self._relacion(repo(7, fork=True, parent=1, source=1), repo(8, fork=True, parent=1, source=1)), "dos_forks")
        self.assertEqual(self._relacion(repo(7, fork=True, parent=2, source=1), repo(8, fork=True, parent=3, source=1)), "dos_forks")

    def test_T62_ids_distintos_sin_fork_ni_origen_comun_es_sin_parentesco(self):
        """Normas: N49. Datos: MA08."""
        self.assertEqual(self._relacion(repo(7), repo(8)), "sin_parentesco")
        self.assertEqual(self._relacion(repo(7, fork=True, parent=1, source=1), repo(8, fork=True, parent=2, source=2)), "sin_parentesco")
        self.assertEqual(self._relacion(repo(7), repo(8, fork=True, parent=2, source=2)), "sin_parentesco")

    def test_T62_un_fork_sin_parent_ni_source_no_consta(self):
        """Normas: N49. Datos: MA08."""
        self.assertEqual(self._relacion(repo(7), repo(8, fork=True)), "no_consta")
        self.assertEqual(self._relacion(repo(7, fork=True), repo(8)), "no_consta")

    def test_T62_si_falta_un_cuerpo_o_un_id_no_consta(self):
        """Normas: N45, N49. Datos: peticiones sacrificadas o ilegibles."""
        self.assertEqual(self._relacion(repo(7), None), "no_consta")
        self.assertEqual(self._relacion(None, repo(7)), "no_consta")
        self.assertEqual(self._relacion(repo(7), {"fork": False}), "no_consta")
        self.assertEqual(self._relacion(repo(7), {"id": "siete"}), "no_consta")
        self.assertEqual(self._relacion(repo(7), "no es un diccionario"), "no_consta")

    def test_T62_lo_que_no_es_de_github_no_es_comparable(self):
        """Normas: N49. Datos: MZ36."""
        a = relacionar_repositorios(Afirmaciones(z="https://gitlab.com/p/r", u="a/uno", r=None), {"u": repo(7)})
        self.assertEqual(a.relacion, "no_comparable")

    def test_T62_sin_u_no_se_puede_comparar_nada(self):
        """Normas: N49. Datos: --sin-red con Z distinta de U (0.11)."""
        a = relacionar_repositorios(Afirmaciones(z="b/dos", u="a/uno", r=None), {})
        self.assertEqual(a.relacion, "no_consta")

    def test_T62_con_dos_afirmaciones_distintas_gana_la_peor(self):
        """Normas: N49. Datos: Z un fork (reparo) y R sin parentesco (grave), y al revés."""
        u = repo(7)
        z_fork, r_ajeno = repo(8, fork=True, parent=7, source=7), repo(9)
        for z, r in ((z_fork, r_ajeno), (r_ajeno, z_fork)):
            a = relacionar_repositorios(Afirmaciones(z="b/dos", u="a/uno", r="c/tres"), {"u": u, "z": z, "r": r})
            self.assertEqual(a.relacion, "sin_parentesco")
        a = relacionar_repositorios(Afirmaciones(z="b/dos", u="a/uno", r="c/tres"), {"u": u, "z": repo(7), "r": z_fork})
        self.assertEqual(a.relacion, "fork")
        a = relacionar_repositorios(Afirmaciones(z="b/dos", u="a/uno", r="c/tres"), {"u": u, "z": repo(7), "r": None})
        self.assertEqual(a.relacion, "no_consta")

    def test_T62_las_afirmaciones_que_vuelven_conservan_z_u_y_r(self):
        """Normas: N49. Datos: MA05."""
        a = relacionar_repositorios(Afirmaciones(z="b/dos", u="a/uno", r="c/tres"), {"u": repo(1), "z": repo(1), "r": repo(1)})
        self.assertEqual((a.z, a.u, a.r, a.relacion), ("b/dos", "a/uno", "c/tres", "mismo_con_otro_nombre"))

    def test_T62_cada_relacion_tiene_su_gravedad_en_la_mirada(self):
        """Normas: N49. Datos: la tabla de 0.11."""
        esperado = {"mismo": [], "mismo_con_otro_nombre": [("nota", "renombrado")], "fork": [("reparo", "discrepancia")],
                    "dos_forks": [("reparo", "discrepancia")], "no_consta": [("reparo", "discrepancia")], "no_comparable": [("reparo", "discrepancia")],
                    "sin_parentesco": [("grave", "suplantacion")]}
        for relacion, gravedades in esperado.items():
            with self.subTest(relacion=relacion):
                a = Afirmaciones(z="b/dos", u="a/uno", r="c/tres", relacion=relacion)
                hallazgos = mirada_de_reputacion(reputacion_con(afirmaciones=a), a).hallazgos
                self.assertEqual([(h.gravedad, next((x for x in h.rasgos if x in ("renombrado", "discrepancia", "suplantacion")), None)) for h in hallazgos], gravedades)
                self.assertTrue(all(h.familia == "R" for h in hallazgos))

    def test_T62_la_suplantacion_dice_que_afirma_cada_fuente(self):
        """Normas: N49. Datos: MA08."""
        a = Afirmaciones(z="b/dos", u="a/uno", r="c/tres", relacion="sin_parentesco")
        (h,) = mirada_de_reputacion(reputacion_con(afirmaciones=a), a).hallazgos
        for texto in ("a/uno", "b/dos", "c/tres"):
            self.assertIn(texto, h.que_es)
        self.assertIn("sin parentesco", h.que_es)

    def test_T62_una_discrepancia_sin_comparar_es_un_reparo_sin_verificar(self):
        """Normas: N45, N49. Datos: peticiones sacrificadas."""
        a = Afirmaciones(z="b/dos", u="a/uno", r=None, relacion="no_consta")
        (h,) = mirada_de_reputacion(reputacion_con(afirmaciones=a), a).hallazgos
        self.assertEqual(h.gravedad, "reparo")
        self.assertIn("sin verificar", h.que_es)


class PruebasDeLosCasosLimite(unittest.TestCase):
    """Casos límite de `reputacion.py` que las demás pruebas no vigilaban (T57, T58, T59, T60)."""

    def test_T57_una_direccion_con_un_solo_segmento_valido_no_se_lee(self):
        """Normas: N45. Datos: direcciones escritas en la prueba."""
        for texto in ("https://github.com/..%/repo", "https://github.com/dueno/..", "https://github.com/dueno/%%"):
            with self.subTest(texto=texto):
                self.assertIsNone(normalizar_repositorio(texto))
        self.assertEqual(normalizar_repositorio("https://github.com/dueno/repo"), "dueno/repo")

    def test_T57_el_autor_confirmado_en_blanco_o_que_no_es_texto_no_cuenta(self):
        """Normas: N45. Datos: confirmaciones escritas en la prueba."""
        for confirmado in ("   ", "", 5, None):
            with self.subTest(confirmado=confirmado):
                self.assertIsNone(leer_afirmaciones({}, confirmado).u)
        self.assertEqual(leer_afirmaciones({}, " o/r ").u, "o/r")

    def test_T58_lo_que_no_es_una_pagina_ni_un_repositorio_se_cuenta_con_los_campos_disponibles(self):
        """Normas: N50. Datos: una página que no es lista y un elemento que no es un diccionario."""
        for paginas in (["no es una lista"], [["no es un repositorio"]]):
            with self.subTest(paginas=paginas):
                self.assertTrue(contar_repositorios(paginas).solo_con_los_campos_disponibles)

    def test_T58_un_repositorio_al_que_le_falta_un_campo_marca_el_conteo_aunque_tenga_estrellas(self):
        """Normas: N50. Datos: un repositorio con estrellas y sin los campos de `parece_nodo`."""
        completo = {"fork": False, "stargazers_count": 3, "topics": ["comfyui"], "description": "x", "name": "n"}
        sin_campos = {"stargazers_count": 3}
        self.assertTrue(contar_repositorios([[sin_campos]]).solo_con_los_campos_disponibles)
        self.assertFalse(contar_repositorios([[completo]]).solo_con_los_campos_disponibles)

    def test_T59_el_registro_que_falla_dice_por_que_y_el_que_responde_bien_no(self):
        """Normas: N49. Datos: respuestas del registro escritas en la prueba."""
        bueno = registro_de().cuerpo
        def con(**c):
            return leer_estado_del_registro(RespuestaDeRed(destino=ANFITRION_DEL_REGISTRO, ruta="/nodes/x", para_que="registro", **c))
        self.assertEqual(con(codigo=200, cuerpo=bueno, causa_del_fallo="se cortó").motivo, "se cortó")
        self.assertEqual(con(codigo=500, cuerpo=bueno).motivo, "el registro respondió 500")
        self.assertEqual(con(codigo=200, cuerpo="no es un diccionario").motivo, "respuesta ilegible")
        self.assertEqual(con(codigo=None, cuerpo="no es un diccionario").motivo, "respuesta ilegible")
        self.assertEqual(con(codigo=None, cuerpo=bueno).estado, "hecha")
        self.assertEqual(con(codigo=200, cuerpo={"otra": 1}).motivo, "respuesta ilegible")

    def test_T60_sin_afirmacion_de_r_lo_bueno_del_registro_no_se_da_por_visto(self):
        """Normas: N50. Datos: afirmaciones sin R, con un registro sano."""
        sin_r = Afirmaciones(z="o/r", u="o/r", r=None, relacion=None)
        self.assertEqual(reputacion_con(afirmaciones=sin_r).senales["no_verificada_por_el_registro"], "no_mirada")

    def test_T60_un_repositorio_ausente_no_inventa_el_campo_de_estrellas_y_dice_lo_suyo(self):
        """Normas: N50. Datos: sin repositorio, y con un repositorio sin estrellas."""
        r = reputacion_con(repositorio=None)
        self.assertEqual((r.estado, r.motivo, r.campos_no_disponibles), ("parcial", "GitHub no contestó por el repositorio", []))
        sin_estrellas = repo_sano()
        del sin_estrellas["stargazers_count"]
        self.assertIn("stargazers_count", reputacion_con(repositorio=sin_estrellas).campos_no_disponibles)

    def test_T60_cada_cosa_que_no_contesta_se_dice_por_separado(self):
        """Normas: N50. Datos: sin autor, y con el registro sin mirar."""
        self.assertEqual(reputacion_con(autor=None).motivo, "GitHub no contestó por el autor")
        sin_registro = leer_estado_del_registro(None)
        self.assertEqual(reputacion_con(registro=sin_registro).motivo, "registro sin mirar: sin respuesta del registro")
        self.assertIsNone(reputacion_con().motivo)

    def test_T60_solo_es_no_mirada_la_reputacion_a_la_que_nada_contesta_y_parcial_la_que_falla_en_algo(self):
        """Normas: N50. Datos: las siete combinaciones de lo que no contesta."""
        sin_registro = leer_estado_del_registro(None)
        nada = reputacion_con(repositorio=None, autor=None, registro=sin_registro)
        self.assertEqual(nada.estado, "no_mirada")
        self.assertTrue(nada.motivo.startswith("no se pudo mirar la reputación: "))
        for cambios in ({"repositorio": None, "autor": None}, {"repositorio": None, "registro": sin_registro}, {"autor": None, "registro": sin_registro},
                        {"repositorio": None}, {"autor": None}, {"registro": sin_registro}):
            with self.subTest(cambios=sorted(cambios)):
                self.assertEqual(reputacion_con(**cambios).estado, "parcial")

    def test_T60_con_todo_contestado_pero_una_senal_sin_mirar_la_reputacion_es_parcial_aunque_no_tenga_motivos(self):
        """Normas: N50. Datos: afirmaciones sin R, que dejan sin mirar la señal del registro."""
        sin_r = Afirmaciones(z="o/r", u="o/r", r=None, relacion=None)
        r = reputacion_con(afirmaciones=sin_r)
        self.assertEqual((r.estado, r.motivo), ("parcial", None))

    def test_T60_la_reputacion_debil_nombra_solo_las_senales_que_estan_encendidas(self):
        """Normas: N51. Datos: dos señales encendidas y tres apagadas."""
        r = reputacion_con(repositorio=repo_sano(created_at=hace(1), stargazers_count=0))
        hallazgos = mirada_de_reputacion(r, MISMO).hallazgos
        (debil,) = [h for h in hallazgos if h.que_es.startswith("Reputación débil")]
        self.assertEqual(debil.que_es.count(","), 1)


if __name__ == "__main__":
    unittest.main()


class PruebasDeAnunciar(unittest.TestCase):
    """T52 (parte pura): el texto de 0.11, punto 1, con el tope real y solo lo que se sabe antes de salir."""

    def test_T52_el_anuncio_nombra_los_dos_destinos_y_los_topes_reales(self):
        """Normas: N43. Datos: ninguno."""
        from confielato.ajustes import MAXIMO_DE_CONSULTAS_DEL_LIMITE
        from confielato.reputacion import anunciar
        texto = anunciar(Afirmaciones(z="autor/nodo", u="autor/nodo"), "nodo-ejemplo")
        self.assertIn(ANFITRION_DEL_REGISTRO, texto)
        self.assertIn("nodo-ejemplo", texto)
        self.assertIn(ANFITRION_DE_LA_API_DE_GITHUB, texto)
        self.assertIn("autor/nodo", texto)
        self.assertIn(f"Hasta {MAXIMO_DE_PETICIONES} peticiones", texto)
        self.assertIn(f"hasta {MAXIMO_DE_CONSULTAS_DEL_LIMITE} consultas del límite", texto)
        self.assertIn("Solo salen nombres públicos.", texto)

    def test_T52_si_el_zip_dice_otro_repositorio_se_nombra(self):
        """Normas: N43. Datos: ninguno."""
        from confielato.reputacion import anunciar
        texto = anunciar(Afirmaciones(z="otro/nodo", u="autor/nodo"), "nodo-ejemplo")
        self.assertIn("otro/nodo", texto)

    def test_T52_sin_repositorio_confirmado_no_se_nombra_a_github(self):
        """Normas: N43. Datos: ninguno."""
        from confielato.reputacion import anunciar
        texto = anunciar(Afirmaciones(z="https://gitlab.com/a/b", u=None), "nodo-ejemplo")
        self.assertNotIn(ANFITRION_DE_LA_API_DE_GITHUB, texto)
        self.assertIn(ANFITRION_DEL_REGISTRO, texto)


# --- T52, T53, T55, T56 y T61: lo que hace `principal` con la red falsa ------------------------------------------------------

import datetime as _datetime

from _falsos import (
    AHORA,
    CUERPO_DEL_REPOSITORIO,
    GITHUB,
    REGISTRO,
    Escenario,
    RedFalsa,
    TerminalFalsa,
    lanzar,
    leer_informes,
    limite,
    red_de_un_nodo_normal,
    respuesta,
)


def _pedir(e):
    return e.peticion(repositorio="autor-ejemplo/nodo-ejemplo", con_preguntas=True)


class PruebasDeLaReputacionEnLaRevision(unittest.TestCase):
    def test_T52_se_anuncia_antes_de_la_primera_peticion_y_el_registro_es_la_primera(self):
        """Normas: N43. Datos: terminal y red falsas."""
        e = Escenario(self)
        f = e.fronteras(red=red_de_un_nodo_normal())
        dicho_antes = []
        original = f.red.pedir

        def pedir(*argumentos, **claves):
            if not dicho_antes:
                dicho_antes.append("\n".join(f.terminal.dicho))
            return original(*argumentos, **claves)
        f.red.pedir = pedir
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertIn(f"Voy a preguntar a {REGISTRO} por el nodo nodo-ejemplo y a {GITHUB} por autor-ejemplo/nodo-ejemplo", dicho_antes[0])
        self.assertIn(f"Hasta {MAXIMO_DE_PETICIONES} peticiones en total", dicho_antes[0])
        self.assertEqual(f.red.llamadas[0][:2], (REGISTRO, "/nodes/nodo-ejemplo"))

    def test_T52_el_zip_que_dice_otro_repositorio_hace_que_se_diga_antes_de_salir(self):
        """Normas: N43. Datos: terminal falsa."""
        e = Escenario(self)
        f = e.fronteras(red=red_de_un_nodo_normal(), terminal=TerminalFalsa(["otro/repositorio"]))
        lanzar(e.peticion(con_preguntas=True), f)
        self.assertIn("El zip dice que viene de autor-ejemplo/nodo-ejemplo. ¿De qué dirección de GitHub lo has bajado? (Intro si es esa): ", f.terminal.preguntas)
        self.assertIn("Ojo: dices otro/repositorio y el zip dice autor-ejemplo/nodo-ejemplo.", f.terminal.todo())

    def test_T53_el_tope_cuenta_reintentos_y_saltos_y_rate_limit_no_cuenta(self):
        """Normas: N44. Datos: MA05, MA14, MB04."""
        e = Escenario(self)
        caido = respuesta(codigo=503)
        guion = dict(red_de_un_nodo_normal().guion)
        for clave in list(guion):
            if clave[1] != "/rate_limit":
                guion[clave] = caido
        f = e.fronteras(red=RedFalsa({k: (v[0] if isinstance(v, list) else v) for k, v in guion.items()}))
        self.assertEqual(lanzar(_pedir(e), f), 0)
        gastadas = [r for r in f.red.rutas() if r != "/rate_limit"]
        self.assertLessEqual(len(gastadas), MAXIMO_DE_PETICIONES)
        self.assertLessEqual(f.red.rutas().count("/rate_limit"), 2)
        self.assertTrue(any(c == "reintento" for _, _, c in f.red.llamadas))

    def test_T53_una_redireccion_al_mismo_anfitrion_se_sigue_y_gasta_una(self):
        """Normas: N44. Datos: MA14."""
        e = Escenario(self)
        red = red_de_un_nodo_normal()
        red.guion[(GITHUB, "/repos/autor-ejemplo/nodo-ejemplo")] = [respuesta(codigo=301, seguir_en="/repositories/11"), respuesta(CUERPO_DEL_REPOSITORIO)]
        red.guion[(GITHUB, "/repositories/11")] = [respuesta(CUERPO_DEL_REPOSITORIO)]
        f = e.fronteras(red=red)
        lanzar(_pedir(e), f)
        self.assertIn("salto", [c for _, _, c in f.red.llamadas])

    def test_T55_si_alcanza_no_pregunta_nada_y_pide_una_sola_vez_el_limite(self):
        """Normas: N46. Datos: MA10."""
        e = Escenario(self)
        f = e.fronteras(red=red_de_un_nodo_normal(quedan=60))
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertEqual(f.red.rutas().count("/rate_limit"), 1)
        self.assertNotIn("(e)sperar", f.terminal.todo())

    def test_T55_si_no_alcanza_y_la_renovacion_esta_cerca_ofrece_esperar_y_espera_con_cuenta_atras(self):
        """Normas: N46. Datos: MA11."""
        e = Escenario(self)
        renovacion = AHORA + _datetime.timedelta(minutes=2)
        red = red_de_un_nodo_normal(cambios={(GITHUB, "/rate_limit"): [limite(1, renovacion), limite(60)]})
        f = e.fronteras(red=red, terminal=TerminalFalsa(["e"]))
        self.assertEqual(lanzar(_pedir(e), f), 0)
        pantalla = f.terminal.todo()
        self.assertIn("Quedan 1 de 60; esta revisión necesita de ", pantalla)
        self.assertIn("(e)sperar · (s)eguir con lo que quepa · (c)ancelar", pantalla)
        self.assertIn("Esperando a que GitHub renueve el límite: faltan ", pantalla)
        self.assertIn("Ctrl-C cancela la revisión.", pantalla)
        self.assertGreater(len(f.reloj.dormido), 1)
        self.assertEqual(f.red.rutas().count("/rate_limit"), 2)  # una antes y una sola al despertar

    def test_T55_si_la_renovacion_esta_lejos_no_se_ofrece_esperar(self):
        """Normas: N46. Datos: MA11."""
        e = Escenario(self)
        lejos = AHORA + _datetime.timedelta(minutes=40)
        f = e.fronteras(red=red_de_un_nodo_normal(cambios={(GITHUB, "/rate_limit"): limite(1, lejos)}), terminal=TerminalFalsa(["s"]))
        self.assertEqual(lanzar(_pedir(e), f), 0)
        pantalla = f.terminal.todo()
        self.assertNotIn("(e)sperar", pantalla)
        self.assertIn("(s)eguir con lo que quepa · (c)ancelar", pantalla)
        self.assertIn("Puede volver a lanzarlo a las ", pantalla)
        self.assertEqual(f.reloj.dormido, [])

    def test_T55_tras_esperar_y_seguir_sin_alcanzar_no_hay_segunda_espera(self):
        """Normas: N46. Datos: MA11."""
        e = Escenario(self)
        renovacion = AHORA + _datetime.timedelta(minutes=2)
        red = red_de_un_nodo_normal(cambios={(GITHUB, "/rate_limit"): [limite(1, renovacion), limite(1, renovacion + _datetime.timedelta(minutes=60))]})
        f = e.fronteras(red=red, terminal=TerminalFalsa(["e", "s"]))
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertIn("Has elegido esperar; tras la renovación quedan 1 de 60 y hacen falta de ", f.terminal.todo())
        self.assertEqual(f.red.rutas().count("/rate_limit"), 2)

    def test_T55_sin_preguntas_sigue_con_lo_que_quepa_y_lo_anota(self):
        """Normas: N46. Datos: MA11."""
        e = Escenario(self)
        f = e.fronteras(red=red_de_un_nodo_normal(cambios={(GITHUB, "/rate_limit"): limite(1)}))
        self.assertEqual(lanzar(e.peticion(repositorio="autor-ejemplo/nodo-ejemplo", con_preguntas=False), f), 0)
        self.assertEqual(f.terminal.preguntas, [])
        self.assertLessEqual(len([r for r in f.red.rutas(GITHUB) if r != "/rate_limit"]), 1)
        self.assertIn("sin verificar", "".join(leer_informes(e.datos, "nodo-ejemplo").values()))

    def test_T56_sin_conexion_deja_la_reputacion_sin_mirar_con_un_solo_reintento(self):
        """Normas: N48. Datos: MA09."""
        e = Escenario(self)
        f = e.fronteras(red=RedFalsa({}))
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertEqual(f.red.rutas(REGISTRO).count("/nodes/nodo-ejemplo"), 2)  # la petición y un solo reintento
        md = next(iter(leer_informes(e.datos, "nodo-ejemplo").values()))
        self.assertIn("sin conexión", md)

    def test_T56_un_certificado_que_no_vale_no_se_reintenta_ni_se_vuelve_a_pedir_a_ese_anfitrion_y_deja_un_reparo(self):
        """Normas: N48. Datos: MA09."""
        e = Escenario(self)
        red = red_de_un_nodo_normal(cambios={(REGISTRO, "/nodes/nodo-ejemplo"): respuesta(causa="certificado no válido", codigo=None)})
        f = e.fronteras(red=red)
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertEqual(f.red.rutas(REGISTRO), ["/nodes/nodo-ejemplo"])  # ni reintento ni otra petición al registro
        self.assertEqual(f.reloj.dormido, [])
        md = next(iter(leer_informes(e.datos, "nodo-ejemplo").values()))
        self.assertIn(f"el certificado de {REGISTRO} no es el que debe ser", md)
        self.assertNotIn("sin conexión", md)
        self.assertIn("PASA CON REPAROS", f.terminal.todo() + md)

    def test_T56_si_github_cierra_la_puerta_no_se_vuelve_a_pedir_y_sigue_el_registro(self):
        """Normas: N48. Datos: MA12."""
        e = Escenario(self)
        cerrada = respuesta({"message": "rate limit"}, codigo=403, limite=0)
        red = red_de_un_nodo_normal(cambios={(GITHUB, "/repos/autor-ejemplo/nodo-ejemplo"): cerrada})
        f = e.fronteras(red=red)
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertEqual(f.red.rutas(GITHUB).count("/repos/autor-ejemplo/nodo-ejemplo"), 1)
        self.assertNotIn("/users/autor-ejemplo", f.red.rutas(GITHUB))
        md = next(iter(leer_informes(e.datos, "nodo-ejemplo").values()))
        self.assertIn("GitHub ha cerrado la puerta", md)

    def test_T56_un_404_no_es_un_fallo_y_un_campo_ausente_es_no_disponible(self):
        """Normas: N48. Datos: MA13, MB07."""
        e = Escenario(self)
        sin_estrellas = {k: v for k, v in CUERPO_DEL_REPOSITORIO.items() if k != "stargazers_count"}
        red = red_de_un_nodo_normal(cambios={(GITHUB, "/repos/autor-ejemplo/nodo-ejemplo"): respuesta(sin_estrellas)})
        f = e.fronteras(red=red)
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertIn("no disponible", next(iter(leer_informes(e.datos, "nodo-ejemplo").values())))
        g = Escenario(self)
        gf = g.fronteras(red=red_de_un_nodo_normal(cambios={(GITHUB, "/repos/autor-ejemplo/nodo-ejemplo"): respuesta(codigo=404)}))
        self.assertEqual(lanzar(_pedir(g), gf), 0)

    def test_T56_una_respuesta_ilegible_se_descarta_y_no_se_cae(self):
        """Normas: N48. Datos: MA12."""
        e = Escenario(self)
        red = red_de_un_nodo_normal(cambios={(REGISTRO, "/nodes/nodo-ejemplo"): respuesta(causa="respuesta ilegible", codigo=200)})
        f = e.fronteras(red=red)
        self.assertEqual(lanzar(_pedir(e), f), 0)

    def test_T61_con_sin_red_no_se_abre_ningun_socket_y_la_reputacion_sale_sin_mirar(self):
        """Normas: N53. Datos: MZ37."""
        e = Escenario(self)
        f = e.fronteras(red=RedFalsa(falla_si_se_llama=True))
        self.assertEqual(lanzar(e.peticion(sin_red=True), f), 0)
        self.assertIn("Sin red: no me conecto a nada.", f.terminal.todo())
        md = next(iter(leer_informes(e.datos, "nodo-ejemplo").values()))
        self.assertIn("reputación sin mirar", md)
        self.assertNotIn("· regla 6 ·", md)
