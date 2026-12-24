# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de la cancelación (0.9, N47, N56, N60): T65, T66 y T67."""
import datetime
import json
import os
import unittest

import _ruta  # noqa: F401
from _falsos import (
    AHORA,
    GITHUB,
    REGISTRO,
    Escenario,
    RelojFalso,
    TerminalFalsa,
    informes_guardados,
    lanzar,
    leer_informes,
    limite,
    red_de_un_nodo_normal,
)


def red_que_no_alcanza(en_minutos=5):
    """Quedan 2: la revisión necesita más."""
    return red_de_un_nodo_normal(cambios={(GITHUB, "/rate_limit"): limite(2, AHORA + datetime.timedelta(minutes=en_minutos))})


def peticion(e):
    return e.peticion(repositorio="autor-ejemplo/nodo-ejemplo", con_preguntas=True)


class PruebasDeCancelar(unittest.TestCase):
    def _comprobar_cancelada(self, e, f, codigo):
        self.assertEqual(codigo, 3)
        cancelados = leer_informes(e.datos, "nodo-ejemplo")
        self.assertEqual(len(cancelados), 1)
        md = next(iter(cancelados.values()))
        self.assertIn("REVISIÓN CANCELADA", md)
        self.assertNotIn("PUEDE PASAR", md)
        self.assertNotIn("## Veredicto", md)
        with open(os.path.join(e.datos, "indice.jsonl"), encoding="utf-8") as fichero:
            ultima = json.loads(fichero.read().splitlines()[-1])
        self.assertEqual(ultima["veredicto"], "cancelada")
        self.assertIn("REVISIÓN CANCELADA. Informe: ", f.terminal.todo())
        self.assertIn(e.datos, f.terminal.todo())

    def test_T65_responder_c_deja_el_informe_cancelado_y_sale_con_tres(self):
        """Normas: N56, N47, N60. Datos: MA11."""
        e = Escenario(self)
        f = e.fronteras(terminal=TerminalFalsa(["c"]), red=red_que_no_alcanza())
        self._comprobar_cancelada(e, f, lanzar(peticion(e), f))
        self.assertNotIn("/repos/autor-ejemplo/nodo-ejemplo", f.red.rutas(GITHUB))  # no pide nada más a GitHub

    def test_T65_el_informe_cancelado_dice_a_que_se_habia_conectado(self):
        """Normas: N56. Datos: MA11."""
        e = Escenario(self)
        f = e.fronteras(terminal=TerminalFalsa(["c"]), red=red_que_no_alcanza())
        lanzar(peticion(e), f)
        md = next(iter(leer_informes(e.datos, "nodo-ejemplo").values()))
        self.assertIn(f"{REGISTRO}/nodes/nodo-ejemplo", md)
        self.assertIn("/rate_limit", md)

    def test_T66_ctrl_c_mientras_duerme_hace_lo_mismo_que_la_c(self):
        """Normas: N47, N56, N60. Datos: MA11."""
        e = Escenario(self)
        f = e.fronteras(terminal=TerminalFalsa(["e"]), red=red_que_no_alcanza(), reloj=RelojFalso(interrumpir_al_dormir=True))
        self._comprobar_cancelada(e, f, lanzar(peticion(e), f))

    def test_T67_ctrl_c_ante_la_pregunta_de_la_casa_no_deja_informe_y_sale_con_130(self):
        """Normas: N47, N60. Datos: terminal falsa."""
        e = Escenario(self)
        f = e.fronteras(terminal=TerminalFalsa([KeyboardInterrupt]))
        from confielato.registros import Peticion
        self.assertEqual(lanzar(Peticion(zip=e.zip), f), 130)
        self.assertEqual(f.terminal.dicho, ["", "Interrumpido. No me había conectado a nada."])  # la línea vacía acaba la de la pregunta
        self.assertEqual(informes_guardados(e.datos), [])

    def test_T67_ctrl_c_ante_la_eleccion_del_limite_da_x17_con_lo_conectado_y_ningun_informe_de_la_revision(self):
        """Normas: N47, N60. Datos: terminal y red falsas."""
        e = Escenario(self)
        f = e.fronteras(terminal=TerminalFalsa([KeyboardInterrupt]), red=red_que_no_alcanza())
        self.assertEqual(lanzar(peticion(e), f), 130)
        self.assertIn("Interrumpido. Me había conectado a: ", f.terminal.todo())
        self.assertEqual(leer_informes(e.datos, "nodo-ejemplo"), {})

    def test_T67_ctrl_c_en_la_consulta_al_despertar_da_130(self):
        """Normas: N47, N60. Datos: red y reloj falsos."""
        e = Escenario(self)
        red = red_que_no_alcanza()
        original = red.pedir
        cuenta = []

        def pedir(anfitrion, ruta, presupuesto, para_que="", cuenta_como="primera"):
            if ruta == "/rate_limit" and cuenta:
                raise KeyboardInterrupt
            if ruta == "/rate_limit":
                cuenta.append(1)
            return original(anfitrion, ruta, presupuesto, para_que, cuenta_como)
        red.pedir = pedir
        f = e.fronteras(terminal=TerminalFalsa(["e"]), red=red)
        self.assertEqual(lanzar(peticion(e), f), 130)
        self.assertEqual(leer_informes(e.datos, "nodo-ejemplo"), {})

    def test_T67_ctrl_c_mientras_se_escribe_la_cancelacion_da_130_y_ningun_informe_cancelado(self):
        """Normas: N47, N60. Datos: terminal falsa."""
        e = Escenario(self)
        f = e.fronteras(terminal=TerminalFalsa(["c"]), red=red_que_no_alcanza())
        guardar = f.disco.guardar_informe

        def guardar_o_interrumpir(md, js, datos, nombre):
            if "REVISIÓN CANCELADA" in md:
                raise KeyboardInterrupt
            return guardar(md, js, datos, nombre)
        f.disco.guardar_informe = guardar_o_interrumpir
        self.assertEqual(lanzar(peticion(e), f), 130)
        self.assertEqual(leer_informes(e.datos, "nodo-ejemplo"), {})

    def test_T67_si_se_cierra_la_entrada_con_la_revision_empezada_es_como_un_ctrl_c_con_informe_cancelado(self):
        """Normas: N47, N60. Datos: terminal falsa."""
        e = Escenario(self)
        f = e.fronteras(terminal=TerminalFalsa([EOFError]), red=red_que_no_alcanza())
        self.assertEqual(lanzar(peticion(e), f), 130)
        self.assertIn("Interrumpido. Me había conectado a: ", f.terminal.todo())
        self.assertIn("REVISIÓN CANCELADA", "".join(leer_informes(e.datos, "nodo-ejemplo").values()))

    def test_T67_tras_el_interrumpido_enseña_la_ruta_del_informe_cancelado(self):
        """Normas: N47, N60. Datos: terminal falsa."""
        e = Escenario(self)
        f = e.fronteras(terminal=TerminalFalsa([EOFError]), red=red_que_no_alcanza())
        lanzar(peticion(e), f)
        lineas = f.terminal.todo().splitlines()
        posicion = next(i for i, linea in enumerate(lineas) if linea.startswith("Interrumpido."))
        self.assertTrue(lineas[posicion + 1].startswith("Informe: "))
        self.assertIn(os.path.join(e.datos, "informes"), lineas[posicion + 1])


if __name__ == "__main__":
    unittest.main()
