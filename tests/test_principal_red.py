# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de `principal.py` sobre la red, el límite y los nombres: T55, T56, T73 y T74 por los bordes que las otras no tocaban."""
import datetime
import unittest

import _ruta  # noqa: F401
from _falsos import (
    AHORA,
    CUERPO_DEL_REGISTRO,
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
from confielato import principal, reputacion
from confielato.ajustes import (
    CODIGO_DE_HTTP_DESDE_EL_QUE_FALLA_EL_SERVIDOR,
    MAXIMO_DE_PAGINAS_DE_REPOSITORIOS,
    REPOSITORIOS_POR_PAGINA,
    RUTA_DE_LA_CONSULTA_DEL_LIMITE,
)


def _pedir(e):
    return e.peticion(repositorio="autor-ejemplo/nodo-ejemplo", con_preguntas=True)


def _maximo():
    """Lo que necesita como mucho la revisión de siempre de GitHub: el `maximo` del plan de principal."""
    afirmaciones = reputacion.leer_afirmaciones(None, "autor-ejemplo/nodo-ejemplo")
    plan = reputacion.calcular_peticiones(afirmaciones, "nodo-ejemplo", None)
    return len([p for p in plan.hechas if p.destino == GITHUB]) + (plan.maximo - plan.minimo)


def _repos(cuantos):
    return [{"id": 1000 + i, "fork": False} for i in range(cuantos)]


class PruebasDelReintento(unittest.TestCase):
    def test_T56_un_servidor_que_falla_con_el_codigo_exacto_se_reintenta_y_uno_justo_por_debajo_no(self):
        """Normas: N48. Datos: respuestas escritas en la prueba."""
        for codigo, pedidas in ((CODIGO_DE_HTTP_DESDE_EL_QUE_FALLA_EL_SERVIDOR, 2), (CODIGO_DE_HTTP_DESDE_EL_QUE_FALLA_EL_SERVIDOR - 1, 1)):
            e = Escenario(self)
            f = e.fronteras(red=red_de_un_nodo_normal(cambios={(REGISTRO, "/nodes/nodo-ejemplo"): respuesta(codigo=codigo)}))
            lanzar(_pedir(e), f)
            self.assertEqual(f.red.rutas(REGISTRO).count("/nodes/nodo-ejemplo"), pedidas, codigo)

    def test_T56_si_el_reintento_sale_bien_se_usa_su_respuesta(self):
        """Normas: N48. Datos: respuestas escritas en la prueba."""
        e = Escenario(self)
        red = red_de_un_nodo_normal(cambios={(REGISTRO, "/nodes/nodo-ejemplo"): [respuesta(causa="sin conexión", codigo=None), respuesta(CUERPO_DEL_REGISTRO)]})
        f = e.fronteras(red=red)
        lanzar(_pedir(e), f)
        self.assertEqual([c for a, r, c in f.red.llamadas if a == REGISTRO], ["primera", "reintento"])
        self.assertIn("autor-ejemplo/nodo-ejemplo", f.terminal.todo() + "".join(leer_informes(e.datos, "nodo-ejemplo").values()))
        self.assertNotIn("Reputación sin mirar", f.terminal.todo())

    def test_T56_tras_su_reintento_fallido_no_se_vuelve_a_pedir_a_nadie(self):
        """Normas: N48. Datos: red falsa sin guion."""
        e = Escenario(self)
        f = e.fronteras(red=RedFalsa({}))
        lanzar(_pedir(e), f)
        self.assertEqual(f.red.rutas(GITHUB), [])
        self.assertNotIn(RUTA_DE_LA_CONSULTA_DEL_LIMITE, f.red.rutas())


class PruebasDelLimite(unittest.TestCase):
    def test_T55_si_la_respuesta_del_limite_no_trae_lo_que_debe_se_dice_y_se_sigue(self):
        """Normas: N46. Datos: respuestas escritas en la prueba."""
        malas = (respuesta({}), respuesta({"resources": {"core": {"limit": 60, "remaining": "5", "reset": 1}}}),
                 respuesta({"resources": {"core": {"limit": 60, "remaining": 5, "reset": None}}}))
        for mala in malas:
            e = Escenario(self)
            f = e.fronteras(red=red_de_un_nodo_normal(cambios={(GITHUB, RUTA_DE_LA_CONSULTA_DEL_LIMITE): mala}))
            self.assertEqual(lanzar(_pedir(e), f), 0)
            self.assertIn("No se pudo saber el límite de antemano.", f.terminal.todo())
            self.assertEqual(f.terminal.preguntas, [])

    def test_T55_un_limite_que_justo_alcanza_no_pregunta(self):
        """Normas: N46. Datos: respuestas escritas en la prueba."""
        e = Escenario(self)
        f = e.fronteras(red=red_de_un_nodo_normal(quedan=_maximo()), terminal=TerminalFalsa([]))
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertEqual(f.terminal.preguntas, [])

    def test_T55_un_limite_que_falta_por_uno_pregunta(self):
        """Normas: N46. Datos: respuestas escritas en la prueba."""
        e = Escenario(self)
        f = e.fronteras(red=red_de_un_nodo_normal(quedan=_maximo() - 1), terminal=TerminalFalsa(["s"]))
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertEqual(len(f.terminal.preguntas), 1)

    def test_T55_tras_esperar_un_limite_que_justo_alcanza_no_pregunta_otra_vez(self):
        """Normas: N46. Datos: respuestas escritas en la prueba."""
        e = Escenario(self)
        renovacion = AHORA + datetime.timedelta(minutes=2)
        red = red_de_un_nodo_normal(cambios={(GITHUB, RUTA_DE_LA_CONSULTA_DEL_LIMITE): [limite(1, renovacion), limite(_maximo())]})
        f = e.fronteras(red=red, terminal=TerminalFalsa(["e"]))
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertEqual(len(f.terminal.preguntas), 1)

    def test_T55_si_al_despertar_no_se_puede_saber_el_limite_se_sigue_sin_preguntar(self):
        """Normas: N46. Datos: respuestas escritas en la prueba."""
        e = Escenario(self)
        renovacion = AHORA + datetime.timedelta(minutes=2)
        red = red_de_un_nodo_normal(cambios={(GITHUB, RUTA_DE_LA_CONSULTA_DEL_LIMITE): [limite(1, renovacion), respuesta({})]})
        f = e.fronteras(red=red, terminal=TerminalFalsa(["e"]))
        self.assertEqual(lanzar(_pedir(e), f), 0)
        self.assertEqual(len(f.terminal.preguntas), 1)
        self.assertIn("No se pudo saber el límite de antemano.", f.terminal.todo())

    def test_T55_una_renovacion_a_mas_de_quince_minutos_no_ofrece_esperar_y_a_menos_si(self):
        """Normas: N46. Datos: respuestas escritas en la prueba."""
        for minutos, ofrece in ((14, True), (16, False)):
            e = Escenario(self)
            red = red_de_un_nodo_normal(cambios={(GITHUB, RUTA_DE_LA_CONSULTA_DEL_LIMITE): limite(1, AHORA + datetime.timedelta(minutes=minutos))})
            f = e.fronteras(red=red, terminal=TerminalFalsa(["s"]))
            lanzar(_pedir(e), f)
            self.assertEqual("(e)sperar" in f.terminal.todo(), ofrece, minutos)


class PruebasDeLaPuertaCerrada(unittest.TestCase):
    def _lanzar(self, cuerpo_del_repo):
        e = Escenario(self)
        f = e.fronteras(red=red_de_un_nodo_normal(cambios={(GITHUB, "/repos/autor-ejemplo/nodo-ejemplo"): cuerpo_del_repo}))
        lanzar(_pedir(e), f)
        return e, f

    def test_T56_un_403_con_limite_que_quedan_no_cierra_la_puerta(self):
        """Normas: N48. Datos: respuestas escritas en la prueba."""
        _, f = self._lanzar(respuesta({"message": "forbidden"}, codigo=403, limite=5))
        self.assertIn("/users/autor-ejemplo", f.red.rutas(GITHUB))

    def test_T56_un_429_con_el_limite_agotado_cierra_la_puerta(self):
        """Normas: N48. Datos: respuestas escritas en la prueba."""
        _, f = self._lanzar(respuesta({"message": "slow down"}, codigo=429, limite=0))
        self.assertNotIn("/users/autor-ejemplo", f.red.rutas(GITHUB))

    def test_T56_un_200_con_limite_cero_no_cierra_la_puerta(self):
        """Normas: N48. Datos: respuestas escritas en la prueba."""
        _, f = self._lanzar(respuesta(CUERPO_DEL_REPOSITORIO, codigo=200, limite=0))
        self.assertIn("/users/autor-ejemplo", f.red.rutas(GITHUB))

    def test_T56_un_404_con_limite_cero_no_cierra_la_puerta(self):
        """Normas: N48. Datos: respuestas escritas en la prueba."""
        _, f = self._lanzar(respuesta({"message": "no existe"}, codigo=404, limite=0))
        self.assertIn("/users/autor-ejemplo", f.red.rutas(GITHUB))


class PruebasDeLasPaginas(unittest.TestCase):
    def _pagina(self, numero, cuantos):
        return (GITHUB, f"/users/autor-ejemplo/repos?per_page={REPOSITORIOS_POR_PAGINA}&page={numero}"), respuesta(_repos(cuantos))

    def _rutas_de_paginas(self, llenas):
        e = Escenario(self)
        cambios = dict(self._pagina(n, REPOSITORIOS_POR_PAGINA if n <= llenas else 3) for n in range(1, MAXIMO_DE_PAGINAS_DE_REPOSITORIOS + 2))
        f = e.fronteras(red=red_de_un_nodo_normal(cambios=cambios))
        lanzar(_pedir(e), f)
        return [r for r in f.red.rutas(GITHUB) if "/repos?" in r]

    def test_T54_una_pagina_corta_es_la_ultima(self):
        """Normas: N44. Datos: páginas escritas en la prueba."""
        self.assertEqual(len(self._rutas_de_paginas(0)), 1)

    def test_T54_una_pagina_llena_pide_la_siguiente(self):
        """Normas: N44. Datos: páginas escritas en la prueba."""
        self.assertEqual(len(self._rutas_de_paginas(1)), 2)

    def test_T54_nunca_se_piden_mas_paginas_que_el_maximo(self):
        """Normas: N44. Datos: páginas escritas en la prueba."""
        self.assertLessEqual(len(self._rutas_de_paginas(MAXIMO_DE_PAGINAS_DE_REPOSITORIOS + 1)), MAXIMO_DE_PAGINAS_DE_REPOSITORIOS)

    def test_T54_una_pagina_que_no_es_una_lista_o_no_es_200_corta_la_busqueda(self):
        """Normas: N44. Datos: respuestas escritas en la prueba."""
        for mala in (respuesta({"no": "lista"}), respuesta(_repos(REPOSITORIOS_POR_PAGINA), codigo=404)):
            e = Escenario(self)
            cambios = {self._pagina(1, 0)[0]: mala, self._pagina(2, 0)[0]: respuesta(_repos(3))}
            f = e.fronteras(red=red_de_un_nodo_normal(cambios=cambios))
            lanzar(_pedir(e), f)
            self.assertEqual(len([r for r in f.red.rutas(GITHUB) if "/repos?" in r]), 1)


class PruebasDeLosNombres(unittest.TestCase):
    def test_T73_el_nombre_de_la_carpeta_solo_deja_letras_ascii_cifras_y_guiones(self):
        """Normas: N60. Datos: nombres escritos en la prueba."""
        huella = "abcdef0123456789" * 4
        self.assertEqual(principal._nombre_para_una_carpeta("nodo-ejemplo_1.0", huella), "nodo-ejemplo_1.0")
        self.assertNotIn("ñ", principal._nombre_para_una_carpeta("niño", huella))
        self.assertNotIn(" ", principal._nombre_para_una_carpeta("a b", huella))
        self.assertEqual(principal._nombre_para_una_carpeta("???", huella), huella[:principal.LARGO_DE_LA_HUELLA_CORTA])
        self.assertEqual(principal._nombre_para_una_carpeta(None, huella), huella[:principal.LARGO_DE_LA_HUELLA_CORTA])

    def test_T73_el_nombre_y_la_version_del_nodo_salen_del_pyproject_o_no_hay(self):
        """Normas: N60. Datos: textos escritos en la prueba."""
        self.assertIsNone(principal._dato_del_proyecto(None, "name"))
        self.assertEqual(principal._dato_del_proyecto('[project]\nname = "nodo-ejemplo"\n', "name"), "nodo-ejemplo")
        self.assertIsNone(principal._dato_del_proyecto("esto no es toml [", "name"))
        self.assertIsNone(principal._dato_del_proyecto('[project]\nname = "   "\n', "name"))
        self.assertIsNone(principal._dato_del_proyecto("[project]\nname = 5\n", "name"))
        self.assertIsNone(principal._dato_del_proyecto("[tool]\nx = 1\n", "name"))
        self.assertEqual(principal._dato_del_proyecto('[project]\nversion = "1.5.6"\n', "version"), "1.5.6")

    def test_T52_la_identidad_se_compara_sin_mayusculas_ni_url(self):
        """Normas: N43. Datos: textos escritos en la prueba."""
        self.assertEqual(principal._normal("Autor-Ejemplo/Nodo-Ejemplo"), "autor-ejemplo/nodo-ejemplo")
        self.assertEqual(principal._identidad_de("/repos/a/b"), "a/b")
        self.assertIsNone(principal._identidad_de("/users/a"))


class PruebasDeLosAvisos(unittest.TestCase):
    def test_T73_un_zip_cifrado_sale_con_su_motivo_y_sin_veredicto_de_reputacion(self):
        """Normas: N60. Datos: zip escrito en la prueba."""
        from confielato.registros import FicheroDelZip
        e = Escenario(self)
        f = e.fronteras()
        real = f.disco.abrir_zip
        def cifrado(ruta):
            z = real(ruta)
            z.ficheros = [FicheroDelZip(**{**vars(fz), "cifrado": True}) for fz in z.ficheros]
            return z
        f.disco.abrir_zip = cifrado
        self.assertEqual(lanzar(e.peticion(sin_red=True), f), 0)
        self.assertIn("todo el zip está cifrado", "".join(leer_informes(e.datos).values()))

    def test_T73_con_algunos_ficheros_sin_cifrar_el_zip_se_revisa(self):
        """Normas: N60. Datos: zip escrito en la prueba."""
        from confielato.registros import FicheroDelZip
        e = Escenario(self)
        f = e.fronteras()
        real = f.disco.abrir_zip
        def uno_cifrado(ruta):
            z = real(ruta)
            primero = z.ficheros[0]
            z.ficheros = [FicheroDelZip(**{**vars(primero), "cifrado": True})] + list(z.ficheros[1:])
            return z
        f.disco.abrir_zip = uno_cifrado
        self.assertEqual(lanzar(e.peticion(sin_red=True), f), 0)
        self.assertNotIn("todo el zip está cifrado", "".join(leer_informes(e.datos).values()))

    def test_T73_un_zip_roto_no_deja_empezar_y_sale_con_dos(self):
        """Normas: N60. Datos: zip escrito en la prueba."""
        e = Escenario(self)
        with open(e.zip, "wb") as fichero:
            fichero.write(b"esto no es un zip")
        f = e.fronteras()
        self.assertEqual(lanzar(e.peticion(sin_red=True), f), 2)

    def test_T73_si_el_zip_dice_otro_repositorio_que_quien_revisa_se_avisa_y_si_es_el_mismo_no(self):
        """Normas: N43. Datos: zip escrito en la prueba."""
        from _casas import NODO_MINIMO
        pyproject = '[project]\nname = "nodo-ejemplo"\n[project.urls]\nRepository = "https://github.com/Autor-Ejemplo/Nodo-Ejemplo"\n'
        e = Escenario(self, ficheros=dict(NODO_MINIMO, **{"nodo-ejemplo/pyproject.toml": pyproject}))
        f = e.fronteras(red=red_de_un_nodo_normal())
        lanzar(e.peticion(repositorio="autor-ejemplo/nodo-ejemplo"), f)
        self.assertNotIn("Ojo: dices", f.terminal.todo())
        g = Escenario(self, ficheros=dict(NODO_MINIMO, **{"nodo-ejemplo/pyproject.toml": pyproject}))
        gf = g.fronteras(red=red_de_un_nodo_normal())
        lanzar(g.peticion(repositorio="otro-autor/otro-nodo"), gf)
        self.assertIn("Ojo: dices otro-autor/otro-nodo y el zip dice ", gf.terminal.todo())

    def test_T73_si_no_se_pudo_mirar_la_reputacion_la_ultima_linea_lo_dice(self):
        """Normas: N60. Datos: red falsa sin guion."""
        e = Escenario(self)
        f = e.fronteras(red=RedFalsa({}))
        lanzar(_pedir(e), f)
        self.assertIn("reputación sin mirar", f.terminal.todo())
        h = Escenario(self)
        hf = h.fronteras(red=red_de_un_nodo_normal())
        lanzar(_pedir(h), hf)
        self.assertNotIn("reputación sin mirar", hf.terminal.todo())

    def test_T73_el_informe_cancelado_y_el_del_final_llevan_el_nombre_en_la_carpeta(self):
        """Normas: N60. Datos: zip escrito en la prueba."""
        e = Escenario(self)
        f = e.fronteras(red=red_de_un_nodo_normal())
        lanzar(_pedir(e), f)
        self.assertTrue(any(n.endswith("_nodo-ejemplo") for n in leer_informes(e.datos)))


if __name__ == "__main__":
    unittest.main()
