# SPDX-License-Identifier: GPL-3.0-or-later
"""Las cuatro fronteras falsas (2.3): una terminal que responde lo que se le diga, un reloj que no espera, una red de guion y un disco
que es el de verdad pero con la carpeta de datos que se le dé. Ninguna abre un socket."""
import copy
import datetime
import json
import os
import types

import _ruta  # noqa: F401
from confielato import disco as disco_real
from confielato.ajustes import ANFITRION_DE_LA_API_DE_GITHUB, ANFITRION_DEL_REGISTRO, RUTA_DE_LA_CONSULTA_DEL_LIMITE
from confielato.registros import RespuestaDeRed

AHORA = datetime.datetime(2026, 1, 2, 12, 0, 0, tzinfo=datetime.UTC)
GITHUB = ANFITRION_DE_LA_API_DE_GITHUB
REGISTRO = ANFITRION_DEL_REGISTRO


class TerminalFalsa:
    """`respuestas` se dan en orden; una excepción (clase o instancia) se lanza en lugar de responder."""

    def __init__(self, respuestas=()):
        self.respuestas = list(respuestas)
        self.preguntas = []
        self.dicho = []

    def preguntar(self, texto):
        self.preguntas.append(texto)
        respuesta = self.respuestas.pop(0)
        if isinstance(respuesta, BaseException) or (isinstance(respuesta, type) and issubclass(respuesta, BaseException)):
            raise respuesta
        return respuesta

    def decir(self, texto):
        self.dicho.append(texto)

    def todo(self):
        return "\n".join(self.dicho)


class RelojFalso:
    """No espera: suma los segundos al reloj. `interrumpir_al_dormir` lanza Ctrl-C en la primera espera."""

    def __init__(self, ahora=AHORA, interrumpir_al_dormir=False):
        self.actual = ahora
        self.dormido = []
        self.interrumpir_al_dormir = interrumpir_al_dormir

    def ahora(self):
        return self.actual

    def dormir(self, segundos):
        self.dormido.append(segundos)
        if self.interrumpir_al_dormir:
            raise KeyboardInterrupt
        self.actual += datetime.timedelta(seconds=segundos)


def respuesta(cuerpo=None, codigo=200, causa=None, limite=None, seguir_en=None):
    return RespuestaDeRed(codigo=None if (causa and codigo == 200) else codigo, cuerpo=cuerpo, causa_del_fallo=causa, limite_restante=limite,
                          tamano=len(json.dumps(cuerpo)) if cuerpo is not None else None, seguir_en=seguir_en)


def limite(quedan, se_renueva_a=None):
    """El cuerpo de `/rate_limit`."""
    reset = int((se_renueva_a or AHORA + datetime.timedelta(minutes=5)).timestamp())
    return respuesta({"resources": {"core": {"limit": 60, "remaining": quedan, "reset": reset}}})


class RedFalsa:
    """Contesta lo que diga el guion `{(anfitrión, ruta): respuesta o lista de respuestas}`; lo que no está, «sin conexión».
    Cuenta como la de verdad: cada petición gasta una del presupuesto y `/rate_limit`, una consulta (N44)."""

    def __init__(self, guion=None, falla_si_se_llama=False):
        self.guion = {k: (list(v) if isinstance(v, list) else [v]) for k, v in (guion or {}).items()}
        self.llamadas = []
        self.falla_si_se_llama = falla_si_se_llama

    def pedir(self, anfitrion, ruta, presupuesto, para_que="", cuenta_como="primera"):
        if self.falla_si_se_llama:
            raise AssertionError(f"la red no debía llamarse: {anfitrion}{ruta}")
        self.llamadas.append((anfitrion, ruta, cuenta_como))
        if ruta == RUTA_DE_LA_CONSULTA_DEL_LIMITE:
            if presupuesto.consultas_del_limite >= 2:
                return RespuestaDeRed(destino=anfitrion, ruta=ruta, para_que=para_que, causa_del_fallo="tope de consultas del límite alcanzado", cuenta_como=cuenta_como)
            presupuesto.consultas_del_limite += 1
        else:
            if presupuesto.usadas >= presupuesto.maximas:
                return RespuestaDeRed(destino=anfitrion, ruta=ruta, para_que=para_que, causa_del_fallo="tope de peticiones alcanzado", cuenta_como=cuenta_como)
            presupuesto.usadas += 1
        cola = self.guion.get((anfitrion, ruta))
        if not cola:
            dada = respuesta(causa="sin conexión", codigo=None)
        else:
            dada = copy.deepcopy(cola[0] if len(cola) == 1 else cola.pop(0))
        dada.destino, dada.ruta, dada.para_que, dada.cuenta_como = anfitrion, ruta, para_que, cuenta_como
        return dada

    def rutas(self, anfitrion=None):
        return [r for a, r, _ in self.llamadas if anfitrion is None or a == anfitrion]


class DiscoDePrueba:
    """El `disco` de verdad con la carpeta de datos que se le dé. Registra lo que se guardó."""

    def __init__(self, datos):
        self.datos = datos
        self.guardados = []

    def carpeta_de_datos(self):
        return self.datos

    def guardar_informe(self, md, js, datos, nombre):
        resultado = disco_real.guardar_informe(md, js, datos, nombre)
        self.guardados.append((nombre, resultado))
        return resultado

    def __getattr__(self, nombre):
        return getattr(disco_real, nombre)


def fronteras(datos, terminal=None, red=None, reloj=None):
    return types.SimpleNamespace(disco=DiscoDePrueba(datos), terminal=terminal or TerminalFalsa(), red=red or RedFalsa(), reloj=reloj or RelojFalso())


def lanzar(peticion, f):
    from confielato import principal
    return principal.revisar(peticion, f.disco, f.red, f.reloj, f.terminal)


def informes_guardados(datos):
    """Las carpetas de informe de la carpeta de datos, por nombre."""
    carpeta = os.path.join(datos, "informes")
    return sorted(os.listdir(carpeta)) if os.path.isdir(carpeta) else []


# --- Un escenario completo: casa, zip y carpeta de datos temporales ------------------------------------------------------------

def hace(dias):
    return (AHORA - datetime.timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")


CUERPO_DEL_REGISTRO = {"id": "nodo-ejemplo", "name": "nodo-ejemplo", "repository": "https://github.com/autor-ejemplo/nodo-ejemplo",
                       "status": "NodeStatusActive", "latest_version": {"version": "1.0.0", "status": "NodeVersionStatusActive"}}
CUERPO_DEL_REPOSITORIO = {"id": 11, "fork": False, "stargazers_count": 120, "archived": False, "created_at": hace(900), "pushed_at": hace(10)}
CUERPO_DEL_AUTOR = {"id": 7, "type": "User", "created_at": hace(2000)}


def red_de_un_nodo_normal(quedan=60, cambios=None):
    """La red de un nodo con buena reputación; `cambios` sustituye entradas del guion por (anfitrión, ruta)."""
    guion = {(GITHUB, RUTA_DE_LA_CONSULTA_DEL_LIMITE): limite(quedan),
             (REGISTRO, "/nodes/nodo-ejemplo"): respuesta(CUERPO_DEL_REGISTRO),
             (GITHUB, "/repos/autor-ejemplo/nodo-ejemplo"): respuesta(CUERPO_DEL_REPOSITORIO),
             (GITHUB, "/users/autor-ejemplo"): respuesta(CUERPO_DEL_AUTOR),
             (GITHUB, "/users/autor-ejemplo/repos?per_page=100&page=1"): respuesta([])}
    guion.update(cambios or {})
    return RedFalsa(guion)


class Escenario:
    """Una casa completa, un zip y una carpeta de datos, todo temporal. `self.peticion(**cambios)` da la `Peticion` de la línea de órdenes."""

    def __init__(self, prueba, ficheros=None, casa_parcial=False):
        import tempfile

        from _casas import NODO_MINIMO, fabricar_casa, fabricar_zip
        self.base = tempfile.mkdtemp()
        prueba.addCleanup(__import__("shutil").rmtree, self.base, True)
        self.casa, self.nucleo, self.entorno = fabricar_casa(os.path.join(self.base, "casa"), parcial=casa_parcial)
        self.zip = fabricar_zip(os.path.join(self.base, "nodo.zip"), ficheros if ficheros is not None else NODO_MINIMO)
        self.datos = os.path.join(self.base, "datos")

    def peticion(self, **cambios):
        from confielato.registros import Peticion
        valores = dict(casa=self.casa, zip=self.zip, con_preguntas=False)
        valores.update(cambios)
        return Peticion(**valores)

    def fronteras(self, **como):
        return fronteras(self.datos, **como)


def leer_informes(datos, contiene=""):
    """Los `informe.md` de la carpeta de datos cuyo nombre de carpeta contiene `contiene`: {carpeta: texto}."""
    informes = {}
    for nombre in informes_guardados(datos):
        if contiene in nombre:
            ruta = os.path.join(datos, "informes", nombre, "informe.md")
            if os.path.exists(ruta):
                with open(ruta, encoding="utf-8") as fichero:
                    informes[nombre] = fichero.read()
    return informes
