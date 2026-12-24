# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de `red.py`: la única función que abre conexiones (T49, T50, T51; N41, N42, N11, N44).

Nunca se sale a Internet: las conexiones van a un servidor local (`http.server` en un hilo) que se pone en lugar de
`HTTPSConnection`, de modo que la petición sale con el anfitrión de verdad pero llega a la máquina de la prueba.
"""
import ast
import http.client
import http.server
import json
import os
import threading
import unittest
from unittest import mock

import _ruta
from confielato import red
from confielato.ajustes import (
    ANFITRION_DE_LA_API_DE_GITHUB,
    ANFITRION_DEL_REGISTRO,
    ANFITRIONES_PERMITIDOS,
    MAXIMO_DE_CONSULTAS_DEL_LIMITE,
    MAXIMO_DE_PETICIONES,
    TAMANO_MAXIMO_DE_RESPUESTA,
)
from confielato.registros import Afirmaciones, Presupuesto
from confielato.reputacion import calcular_peticiones

PAQUETE = _ruta.RAIZ / "src" / "confielato"
MODULO = PAQUETE / "red.py"


class ServidorLocal:
    """Un servidor de prueba: contesta lo que `rutas` dice y apunta todo lo que le llega."""

    def __init__(self, rutas):
        self.rutas = rutas  # ruta -> (código, cabeceras, cuerpo en bytes)
        self.recibido = []  # (método, ruta, cabeceras)
        servidor = self

        class Manejador(http.server.BaseHTTPRequestHandler):
            def _atender(self):
                servidor.recibido.append((self.command, self.path, {k.lower(): v for k, v in self.headers.items()}))
                codigo, cabeceras, cuerpo = servidor.rutas.get(self.path, (404, {}, b"{}"))
                self.send_response(codigo)
                for clave, valor in cabeceras.items():
                    self.send_header(clave, valor)
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = _atender

            def log_message(self, *argumentos):
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.puerto = self.http.server_address[1]
        self.hilo = threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)

    def __enter__(self):
        self.hilo.start()
        return self

    def __exit__(self, *_):
        self.http.shutdown()
        self.http.server_close()


def _json(cuerpo):
    return json.dumps(cuerpo).encode()


class ConServidor(unittest.TestCase):

    def servir(self, rutas):
        servidor = ServidorLocal(rutas)
        servidor.__enter__()
        self.addCleanup(servidor.__exit__)
        self.conexiones_abiertas = []

        def fabrica(anfitrion, espera):
            self.conexiones_abiertas.append(anfitrion)
            return http.client.HTTPConnection("127.0.0.1", servidor.puerto, timeout=espera)

        parche = mock.patch.object(red, "_nueva_conexion", fabrica)
        parche.start()
        self.addCleanup(parche.stop)
        return servidor

    def presupuesto(self, **cambios):
        return Presupuesto(maximas=MAXIMO_DE_PETICIONES, **cambios)

    def sin_conexiones(self):
        """Si algo abre una conexión, la prueba falla."""
        self.conexiones_abiertas = []
        parche = mock.patch.object(red, "_nueva_conexion", side_effect=AssertionError("no debía abrir ninguna conexión"))
        parche.start()
        self.addCleanup(parche.stop)


class PruebasDeLosDestinos(ConServidor):

    def test_T49_los_unicos_destinos_son_estos_dos(self):
        """Normas: N41. Datos: ninguno."""
        self.assertEqual(set(ANFITRIONES_PERMITIDOS), {"api.github.com", "api.comfy.org"})
        self.assertEqual(len(ANFITRIONES_PERMITIDOS), 2)

    def test_T49_un_anfitrion_que_no_esta_en_la_lista_se_rechaza_antes_de_abrir(self):
        """Normas: N41. Datos: MA06, MB04."""
        self.sin_conexiones()
        malos = ["example.com", "http://api.github.com", "https://api.github.com", "api.github.com:8080", "api.github.com.evil.com",
                 "evil.com/api.github.com", "140.82.112.5", "127.0.0.1", "[::1]", "localhost", "API.GITHUB.COM", " api.github.com", "", None]
        for anfitrion in malos:
            with self.subTest(anfitrion=anfitrion):
                presupuesto = self.presupuesto()
                respuesta = red.pedir(anfitrion, "/repos/a/b", presupuesto)
                self.assertIsNone(respuesta.codigo)
                self.assertIn("destino no permitido", respuesta.causa_del_fallo)
                self.assertEqual(presupuesto.usadas, 0)  # lo rechazado no gasta nada

    def test_T49_los_dos_destinos_permitidos_si_se_abren_y_con_su_nombre(self):
        """Normas: N41. Datos: servidor local."""
        servidor = self.servir({"/repos/a/b": (200, {}, _json({"id": 1})), "/nodes/n": (200, {}, _json({"id": "n"}))})
        for anfitrion, ruta in ((ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b"), (ANFITRION_DEL_REGISTRO, "/nodes/n")):
            with self.subTest(anfitrion=anfitrion):
                respuesta = red.pedir(anfitrion, ruta, self.presupuesto())
                self.assertEqual((respuesta.codigo, respuesta.destino, respuesta.ruta), (200, anfitrion, ruta))
                self.assertIsNone(respuesta.causa_del_fallo)
        self.assertEqual(self.conexiones_abiertas, [ANFITRION_DE_LA_API_DE_GITHUB, ANFITRION_DEL_REGISTRO])
        self.assertEqual([r[2]["host"] for r in servidor.recibido], [f"127.0.0.1:{servidor.puerto}"] * 2)

    def test_T49_una_redireccion_a_otro_anfitrion_no_se_sigue_ni_se_abre(self):
        """Normas: N41. Datos: MA06, MB04."""
        destinos = ["https://evil.example/repos/a/b", "http://api.github.com/repos/a/b", "https://api.comfy.org/repos/a/b",
                    "//evil.example/x", "https://[::1/x", "https://api.github.com:444/repos/a/b", "https://140.82.112.5/repos/a/b", "ftp://api.github.com/x"]
        for destino in destinos:
            with self.subTest(destino=destino):
                servidor = self.servir({"/repos/viejo/x": (302, {"Location": destino}, b"")})
                respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/viejo/x", self.presupuesto())
                self.assertEqual(respuesta.codigo, 302)
                self.assertIsNone(respuesta.seguir_en)
                self.assertIn("redirección", respuesta.causa_del_fallo)
                self.assertEqual(len(servidor.recibido), 1)  # solo la primera: a la otra no se fue

    def test_T49_una_redireccion_al_mismo_anfitrion_se_ofrece_y_cuenta_como_salto(self):
        """Normas: N41, N44. Datos: MA05, MB04."""
        for destino in ("https://api.github.com/repos/nuevo/x", "/repos/nuevo/x"):
            with self.subTest(destino=destino):
                self.servir({"/repos/viejo/x": (301, {"Location": destino}, b""), "/repos/nuevo/x": (200, {}, _json({"id": 5}))})
                presupuesto = self.presupuesto()
                primera = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/viejo/x", presupuesto)
                self.assertEqual((primera.codigo, primera.seguir_en, primera.causa_del_fallo), (301, "/repos/nuevo/x", None))
                salto = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, primera.seguir_en, presupuesto, cuenta_como="salto")
                self.assertEqual((salto.codigo, salto.cuenta_como, salto.cuerpo), (200, "salto", {"id": 5}))
                self.assertEqual(presupuesto.usadas, 2)  # cada salto gasta una petición (N44)

    def test_T49_una_redireccion_a_una_ruta_que_no_vale_no_se_sigue(self):
        """Normas: N41, N42. Datos: servidor local."""
        self.servir({"/repos/viejo/x": (302, {"Location": "https://api.github.com/repos/a b/x"}, b"")})
        respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/viejo/x", self.presupuesto())
        self.assertIsNone(respuesta.seguir_en)
        self.assertIn("redirección", respuesta.causa_del_fallo)

    def test_T49_una_redireccion_sin_destino_no_se_sigue(self):
        """Normas: N41. Datos: servidor local."""
        self.servir({"/repos/viejo/x": (302, {}, b"")})
        respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/viejo/x", self.presupuesto())
        self.assertEqual(respuesta.codigo, 302)
        self.assertIsNone(respuesta.seguir_en)
        self.assertIn("redirección", respuesta.causa_del_fallo)


class PruebasDeLoQueSeEnvia(ConServidor):

    def test_T50_solo_get_y_solo_las_cabeceras_minimas_sin_credenciales_ni_galletas(self):
        """Normas: N41. Datos: servidor local."""
        servidor = self.servir({"/repos/a/b": (200, {"Set-Cookie": "sesion=1"}, _json({"id": 1}))})
        for _ in range(2):  # con la galleta ya puesta por el servidor, la segunda petición tampoco la devuelve
            red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", self.presupuesto())
        self.assertEqual(len(servidor.recibido), 2)
        for metodo, ruta, cabeceras in servidor.recibido:
            self.assertEqual((metodo, ruta), ("GET", "/repos/a/b"))
            self.assertRegex(cabeceras["user-agent"], r"^ConFielato/\S+ \(revisor de solo lectura\)$")
            self.assertEqual(cabeceras["accept"], "application/json")
            self.assertLessEqual(set(cabeceras), {"host", "user-agent", "accept", "accept-encoding", "connection"})

    def test_T50_con_credenciales_en_el_entorno_no_salen(self):
        """Normas: N41. Datos: variables de entorno puestas por la prueba."""
        entorno = {"GITHUB_TOKEN": "ghp_secreto", "GH_TOKEN": "ghp_otro", "HTTPS_PROXY": "http://proxy.local:1", "HTTP_PROXY": "http://proxy.local:1",
                   "NETRC": "/nada", "COMFY_API_KEY": "clave"}
        servidor = self.servir({"/repos/a/b": (200, {}, _json({"id": 1}))})
        with mock.patch.dict(os.environ, entorno):
            respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", self.presupuesto())
        self.assertEqual(respuesta.codigo, 200)  # el proxy del entorno no se usa: llegó al servidor de la prueba
        texto = repr(servidor.recibido)
        for secreto in ("ghp_secreto", "ghp_otro", "clave", "proxy.local"):
            self.assertNotIn(secreto, texto)
        self.assertNotIn("authorization", servidor.recibido[0][2])

    def test_T50_red_py_no_lee_el_entorno_ni_manda_otra_cosa_que_get(self):
        """Normas: N41. Datos: el árbol de `red.py`."""
        arbol = ast.parse(MODULO.read_text(encoding="utf-8"))
        importados = {a.name.split(".")[0] for n in ast.walk(arbol) if isinstance(n, ast.Import) for a in n.names}
        importados |= {n.module.split(".")[0] for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom) and n.module and not n.level}
        self.assertEqual(importados & {"os", "getpass", "netrc", "subprocess", "requests", "urllib3"}, set())
        nombres = {n.attr for n in ast.walk(arbol) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(arbol) if isinstance(n, ast.Name)}
        self.assertEqual(nombres & {"environ", "getenv", "environb", "getuser", "CookieJar", "HTTPCookieProcessor", "ProxyHandler", "getproxies"}, set())
        peticiones = [n for n in ast.walk(arbol) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "request"]
        self.assertEqual(len(peticiones), 1)
        self.assertEqual(ast.unparse(peticiones[0].args[0]), "HTTPMethod.GET")
        textos = {n.value.lower() for n in ast.walk(arbol) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        self.assertEqual({t for t in textos if t in ("authorization", "cookie", "proxy-authorization", "post", "put", "delete", "patch")}, set())


class PruebasDeLosNombres(ConServidor):

    MALAS = ("repos/a/b", "/repos/../etc/passwd", "/repos/a/..", "/repos/./b", "/repos/a b/c", "/repos/a%2Fb/c", "/repos/a/b/", "//repos/a/b",
             "/repos/a/b?token=secreto", "/repos/a/b#x", "/repos/a\\b/c", "/repos/ñ/c", "/repos/a/b\n", "/repos/a/b\r\nHost: otro", "/repos/a;b/c",
             "/users/a/repos?page=x", "/users/a/repos?per_page=100&token=1", "/", "", "/repos//b", None, 5)

    def test_T51_una_ruta_con_nombres_que_no_valen_no_sale(self):
        """Normas: N42. Datos: rutas escritas en la prueba."""
        self.sin_conexiones()
        for ruta in self.MALAS:
            with self.subTest(ruta=ruta):
                presupuesto = self.presupuesto()
                respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, ruta, presupuesto)
                self.assertIsNone(respuesta.codigo)
                self.assertIn("ruta no válida", respuesta.causa_del_fallo)
                self.assertEqual(presupuesto.usadas, 0)

    def test_T51_las_rutas_con_letras_numeros_guion_guion_bajo_y_punto_salen(self):
        """Normas: N42. Datos: rutas escritas en la prueba."""
        buenas = ["/repos/Ab-c_1/x.y-Z_9", "/users/a.b", "/nodes/comfyui-mi_nodo.v2", "/rate_limit", "/users/a/repos?per_page=100&page=2",
                  "/orgs/a/repos?page=3", "/users/a/repos?per_page=100"]
        servidor = self.servir({ruta: (200, {}, _json({})) for ruta in buenas})
        for ruta in buenas:
            with self.subTest(ruta=ruta):
                self.assertEqual(red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, ruta, self.presupuesto()).codigo, 200)
        self.assertEqual([r[1] for r in servidor.recibido], buenas)

    def test_T51_nada_de_la_casa_aparece_en_ninguna_peticion(self):
        """Normas: N42, N11. Datos: CASA-BASE; servidor local."""
        casa = ["/home/quien/ComfyUI", "nodo-instalado-secreto", "ComfyUI-Instalado", "C:\\Users\\quien"]
        afirmaciones = Afirmaciones(z="dueno/repo", u="dueno/repo", r="otro/repo-del-registro")
        plan = calcular_peticiones(afirmaciones, "mi-nodo", None)
        servidor = self.servir({p.ruta: (200, {}, _json({})) for p in plan.hechas})
        presupuesto = self.presupuesto()
        for peticion in plan.hechas:
            red.pedir(peticion.destino, peticion.ruta, presupuesto, peticion.para_que)
        self.assertEqual(len(servidor.recibido), len(plan.hechas))
        for _, ruta, cabeceras in servidor.recibido:
            for dato in casa:
                self.assertNotIn(dato, ruta)
                self.assertNotIn(dato, repr(cabeceras))
            self.assertRegex(ruta, r"^/(nodes|repos|users)/[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)?$")


class PruebasDeLaRespuesta(ConServidor):

    def test_un_cuerpo_json_se_lee_y_se_cuenta_su_tamano(self):
        """Normas: 3.3. Datos: servidor local."""
        cuerpo = _json({"id": 7, "lista": [1, 2]})
        self.servir({"/repos/a/b": (200, {}, cuerpo)})
        respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", self.presupuesto(), "para mirar")
        self.assertEqual((respuesta.cuerpo, respuesta.tamano, respuesta.para_que, respuesta.cuenta_como), ({"id": 7, "lista": [1, 2]}, len(cuerpo), "para mirar", "primera"))

    def test_una_lista_de_repositorios_tambien_se_lee(self):
        """Normas: 3.3. Datos: servidor local."""
        self.servir({"/users/a/repos": (200, {}, _json([{"id": 1}]))})
        self.assertEqual(red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/users/a/repos", self.presupuesto()).cuerpo, [{"id": 1}])

    def test_un_error_http_se_devuelve_con_su_codigo_y_sin_causa(self):
        """Normas: 0.9. Datos: servidor local."""
        for codigo in (403, 404, 429, 500, 503):
            with self.subTest(codigo=codigo):
                self.servir({"/repos/a/b": (codigo, {}, _json({"message": "x"}))})
                respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", self.presupuesto())
                self.assertEqual((respuesta.codigo, respuesta.causa_del_fallo, respuesta.cuerpo), (codigo, None, {"message": "x"}))

    def test_el_limite_restante_y_la_renovacion_salen_de_las_cabeceras(self):
        """Normas: 0.9, C1. Datos: servidor local."""
        cabeceras = {"x-ratelimit-remaining": "41", "x-ratelimit-reset": "1767355200"}
        self.servir({"/repos/a/b": (200, cabeceras, _json({}))})
        presupuesto = self.presupuesto()
        respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", presupuesto)
        self.assertEqual(respuesta.limite_restante, 41)
        self.assertEqual((presupuesto.quedan_en_github, presupuesto.se_renueva_a), (41, 1767355200))

    def test_unas_cabeceras_de_limite_que_no_son_numeros_se_ignoran(self):
        """Normas: 0.9. Datos: servidor local."""
        self.servir({"/repos/a/b": (200, {"x-ratelimit-remaining": "mucho", "x-ratelimit-reset": "pronto"}, _json({}))})
        presupuesto = self.presupuesto()
        respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", presupuesto)
        self.assertEqual((respuesta.limite_restante, presupuesto.quedan_en_github, presupuesto.se_renueva_a), (None, None, None))

    def test_un_cuerpo_que_no_es_json_se_descarta_con_su_causa(self):
        """Normas: 0.9. Datos: servidor local."""
        for cuerpo in (b"<html>", b'{"id": 1', b"", b"3", b'"texto"', b"\xff\xfe"):
            with self.subTest(cuerpo=cuerpo):
                self.servir({"/repos/a/b": (200, {}, cuerpo)})
                respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", self.presupuesto())
                self.assertEqual(respuesta.codigo, 200)
                self.assertIsNone(respuesta.cuerpo)
                self.assertEqual(respuesta.causa_del_fallo, "respuesta ilegible")

    def test_una_respuesta_mayor_que_el_tope_se_descarta_entera(self):
        """Normas: 0.9. Datos: generado al correr la prueba."""
        justo = b'{"x": "' + b"a" * (TAMANO_MAXIMO_DE_RESPUESTA - 10) + b'"}'
        self.assertEqual(len(justo), TAMANO_MAXIMO_DE_RESPUESTA - 1)
        grande = justo + b" " * 2
        self.assertEqual(len(grande), TAMANO_MAXIMO_DE_RESPUESTA + 1)
        igual = justo + b" "
        self.assertEqual(len(igual), TAMANO_MAXIMO_DE_RESPUESTA)
        self.servir({"/repos/a/g": (200, {}, grande), "/repos/a/i": (200, {}, igual)})
        respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/g", self.presupuesto())
        self.assertIsNone(respuesta.cuerpo)
        self.assertEqual(respuesta.causa_del_fallo, "respuesta demasiado grande")
        self.assertIsNone(respuesta.tamano)
        exacta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/i", self.presupuesto())
        self.assertEqual((exacta.causa_del_fallo, exacta.tamano), (None, TAMANO_MAXIMO_DE_RESPUESTA))
        self.assertIsNotNone(exacta.cuerpo)

    def test_sin_conexion_o_sin_respuesta_a_tiempo_no_lanza_y_dice_por_que(self):
        """Normas: 0.9, N48. Datos: fallos de red falseados."""
        casos = [(ConnectionRefusedError("no"), "sin conexión"), (OSError("no se resuelve"), "sin conexión"), (TimeoutError("lento"), "sin respuesta a tiempo"),
                 (http.client.RemoteDisconnected("cortada"), "sin respuesta"), (http.client.BadStatusLine("x"), "respuesta ilegible")]
        for error, causa in casos:
            with self.subTest(error=error):
                conexion = mock.Mock()
                conexion.request.side_effect = error
                with mock.patch.object(red, "_nueva_conexion", return_value=conexion):
                    respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", self.presupuesto())
                self.assertIsNone(respuesta.codigo)
                self.assertEqual(respuesta.causa_del_fallo, causa)
                conexion.close.assert_called_once()

    def test_un_certificado_que_no_vale_tiene_su_propia_causa_y_no_es_sin_conexion(self):
        """Normas: N48. Datos: ninguno."""
        import ssl
        conexion = mock.MagicMock()
        conexion.request.side_effect = ssl.SSLCertVerificationError("el certificado no es el del anfitrión")
        with mock.patch.object(red, "_nueva_conexion", return_value=conexion):
            respuesta = red.pedir(ANFITRION_DEL_REGISTRO, "/nodes/nodo-ejemplo", Presupuesto(maximas=MAXIMO_DE_PETICIONES))
        self.assertEqual(respuesta.causa_del_fallo, "certificado no válido")
        self.assertIsNone(respuesta.codigo)

    def test_la_conexion_se_cierra_tambien_si_se_lee_mal(self):
        """Normas: 0.9. Datos: fallos de red falseados."""
        conexion = mock.Mock()
        conexion.getresponse.side_effect = TimeoutError("lento")
        with mock.patch.object(red, "_nueva_conexion", return_value=conexion):
            respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", self.presupuesto())
        self.assertEqual(respuesta.causa_del_fallo, "sin respuesta a tiempo")
        conexion.close.assert_called_once()

    def test_ctrl_c_durante_la_peticion_sube(self):
        """Normas: N47. Datos: fallo falseado."""
        conexion = mock.Mock()
        conexion.request.side_effect = KeyboardInterrupt
        with mock.patch.object(red, "_nueva_conexion", return_value=conexion), self.assertRaises(KeyboardInterrupt):
            red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", self.presupuesto())
        conexion.close.assert_called_once()

    def test_la_conexion_se_abre_con_el_tiempo_de_espera_por_peticion(self):
        """Normas: 0.9. Datos: ninguno."""
        from confielato.ajustes import TIEMPO_DE_ESPERA_POR_PETICION
        with mock.patch.object(http.client, "HTTPSConnection") as https:
            red._nueva_conexion(ANFITRION_DEL_REGISTRO, TIEMPO_DE_ESPERA_POR_PETICION)
        https.assert_called_once_with(ANFITRION_DEL_REGISTRO, timeout=TIEMPO_DE_ESPERA_POR_PETICION)


class PruebasDelPresupuesto(ConServidor):

    def test_n44_cada_peticion_gasta_una_y_al_llegar_al_tope_no_sale_la_siguiente(self):
        """Normas: N44. Datos: servidor local."""
        servidor = self.servir({"/repos/a/b": (200, {}, _json({}))})
        presupuesto = self.presupuesto()
        for _ in range(MAXIMO_DE_PETICIONES):
            self.assertEqual(red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", presupuesto).codigo, 200)
        self.assertEqual(presupuesto.usadas, MAXIMO_DE_PETICIONES)
        de_mas = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", presupuesto)
        self.assertIsNone(de_mas.codigo)
        self.assertEqual(de_mas.causa_del_fallo, "tope de peticiones alcanzado")
        self.assertEqual((len(servidor.recibido), presupuesto.usadas), (MAXIMO_DE_PETICIONES, MAXIMO_DE_PETICIONES))

    def test_n44_la_consulta_del_limite_no_gasta_peticiones_y_tiene_su_propio_tope(self):
        """Normas: N44, C10. Datos: servidor local."""
        servidor = self.servir({"/rate_limit": (200, {}, _json({"resources": {}}))})
        presupuesto = self.presupuesto()
        for _ in range(MAXIMO_DE_CONSULTAS_DEL_LIMITE):
            respuesta = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/rate_limit", presupuesto, cuenta_como="limite")
            self.assertEqual((respuesta.codigo, respuesta.cuenta_como), (200, "limite"))
        self.assertEqual((presupuesto.usadas, presupuesto.consultas_del_limite), (0, MAXIMO_DE_CONSULTAS_DEL_LIMITE))
        de_mas = red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/rate_limit", presupuesto, cuenta_como="limite")
        self.assertEqual(de_mas.causa_del_fallo, "tope de consultas del límite alcanzado")
        self.assertEqual(len(servidor.recibido), MAXIMO_DE_CONSULTAS_DEL_LIMITE)

    def test_n44_lo_que_falla_en_la_red_tambien_gasta_una(self):
        """Normas: N44. Datos: fallo falseado."""
        conexion = mock.Mock()
        conexion.request.side_effect = OSError("no")
        presupuesto = self.presupuesto()
        with mock.patch.object(red, "_nueva_conexion", return_value=conexion):
            red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", presupuesto, cuenta_como="reintento")
        self.assertEqual(presupuesto.usadas, 1)

    def test_el_reintento_y_el_salto_se_anotan_tal_cual(self):
        """Normas: N44. Datos: servidor local."""
        self.servir({"/repos/a/b": (200, {}, _json({}))})
        for cuenta in ("reintento", "salto"):
            self.assertEqual(red.pedir(ANFITRION_DE_LA_API_DE_GITHUB, "/repos/a/b", self.presupuesto(), cuenta_como=cuenta).cuenta_como, cuenta)


if __name__ == "__main__":
    unittest.main()
