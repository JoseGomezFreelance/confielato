# SPDX-License-Identifier: GPL-3.0-or-later
"""La frontera de la red (2.2, 0.9): la única función del programa que abre una conexión.

Solo este fichero usa `urllib`, `http`, `socket` y `ssl` (T76). Dos anfitriones y nada más, solo `GET`, sin credenciales, sin galletas
y sin leer el entorno (por eso no usa `urllib.request`, que lee los proxies de las variables de entorno). Nunca lanza por la red:
lo que sale mal queda en `causa_del_fallo` (N48). `KeyboardInterrupt` sube (N47).
"""
import http.client
import json
import re
import ssl
import urllib.parse
from http import HTTPMethod, HTTPStatus

from .ajustes import (
    ANFITRIONES_PERMITIDOS,
    CABECERA_DE_IDENTIDAD,
    MAXIMO_DE_CONSULTAS_DEL_LIMITE,
    RUTA_DE_LA_CONSULTA_DEL_LIMITE,
    TAMANO_MAXIMO_DE_RESPUESTA,
    TIEMPO_DE_ESPERA_POR_PETICION,
    TIPO_QUE_SE_ACEPTA,
    VERSION_DEL_PROGRAMA,
)
from .registros import (
    CAUSA_CERTIFICADO_NO_VALIDO,
    CAUSA_DESTINO_NO_PERMITIDO,
    CAUSA_REDIRECCION_QUE_NO_SE_SIGUE,
    CAUSA_RESPUESTA_DEMASIADO_GRANDE,
    CAUSA_RESPUESTA_ILEGIBLE,
    CAUSA_RUTA_NO_VALIDA,
    CAUSA_SIN_CONEXION,
    CAUSA_SIN_RESPUESTA,
    CAUSA_SIN_RESPUESTA_A_TIEMPO,
    CAUSA_TOPE_DE_CONSULTAS_DEL_LIMITE,
    CAUSA_TOPE_DE_PETICIONES,
    RespuestaDeRed,
)

# Una ruta es nombres públicos (letras, números, guion, guion bajo y punto) separados por barras (N42), y a lo sumo la página (0.9).
_RUTA = re.compile(r"(/[A-Za-z0-9_.-]+)+")
_PAGINA = re.compile(r"per_page=[0-9]+(&page=[0-9]+)?|page=[0-9]+")
REDIRECCIONES = (HTTPStatus.MOVED_PERMANENTLY, HTTPStatus.FOUND, HTTPStatus.SEE_OTHER, HTTPStatus.TEMPORARY_REDIRECT, HTTPStatus.PERMANENT_REDIRECT)


def _nueva_conexion(anfitrion, espera):
    """La única llamada que abre un socket. Las pruebas la cambian por una que va a un servidor local."""
    return http.client.HTTPSConnection(anfitrion, timeout=espera)


def _ruta_valida(ruta):
    if not isinstance(ruta, str):
        return False
    camino, _, consulta = ruta.partition("?")
    if _RUTA.fullmatch(camino) is None or any(set(trozo) == {"."} for trozo in camino.split("/")[1:]):
        return False
    return "?" not in ruta or _PAGINA.fullmatch(consulta) is not None


def _entero(texto):
    return int(texto) if isinstance(texto, str) and texto.isascii() and texto.isdigit() else None


def _donde_manda(anfitrion, destino):
    """El `Location` de una redirección -> la ruta a la que manda en el mismo anfitrión, o ninguno si no se sigue."""
    try:
        partes = urllib.parse.urlsplit(destino or "")
    except ValueError:
        # Una dirección que ni se puede partir: no se sigue.
        return None
    mismo_sitio = (partes.scheme, partes.netloc) in (("https", anfitrion), ("", ""))
    ruta = partes.path + (f"?{partes.query}" if partes.query else "")
    return ruta if mismo_sitio and _ruta_valida(ruta) else None


def pedir(anfitrion, ruta, presupuesto, para_que="", cuenta_como="primera"):
    """Anfitrión, ruta y `Presupuesto` -> `RespuestaDeRed`. Nunca lanza por la red.

    Un destino que no está en `ANFITRIONES_PERMITIDOS`, una ruta con nombres que no valen o una petición que no cabe en el presupuesto
    se rechazan antes de abrir nada y no gastan ninguna. Cada petición abierta gasta una (la consulta del límite, la suya). No sigue
    redirecciones: si una manda al mismo anfitrión devuelve la ruta en `seguir_en` y quien llama pide de nuevo como `salto`.
    """
    respuesta = RespuestaDeRed(destino=anfitrion if isinstance(anfitrion, str) else "", ruta=ruta if isinstance(ruta, str) else "",
                               para_que=para_que, cuenta_como=cuenta_como)
    if not isinstance(anfitrion, str) or anfitrion not in ANFITRIONES_PERMITIDOS:
        respuesta.causa_del_fallo = CAUSA_DESTINO_NO_PERMITIDO
        return respuesta
    if not _ruta_valida(ruta):
        respuesta.causa_del_fallo = CAUSA_RUTA_NO_VALIDA
        return respuesta
    if ruta == RUTA_DE_LA_CONSULTA_DEL_LIMITE:
        if presupuesto.consultas_del_limite >= MAXIMO_DE_CONSULTAS_DEL_LIMITE:
            respuesta.causa_del_fallo = CAUSA_TOPE_DE_CONSULTAS_DEL_LIMITE
            return respuesta
        presupuesto.consultas_del_limite += 1
    else:
        if presupuesto.usadas >= presupuesto.maximas:
            respuesta.causa_del_fallo = CAUSA_TOPE_DE_PETICIONES
            return respuesta
        presupuesto.usadas += 1
    conexion = _nueva_conexion(anfitrion, TIEMPO_DE_ESPERA_POR_PETICION)
    try:
        conexion.request(HTTPMethod.GET, ruta, headers={"User-Agent": CABECERA_DE_IDENTIDAD.format(version=VERSION_DEL_PROGRAMA), "Accept": TIPO_QUE_SE_ACEPTA})
        recibida = conexion.getresponse()
        respuesta.codigo = recibida.status
        respuesta.limite_restante = _entero(recibida.getheader("x-ratelimit-remaining"))
        renovacion = _entero(recibida.getheader("x-ratelimit-reset"))
        if respuesta.limite_restante is not None:
            presupuesto.quedan_en_github = respuesta.limite_restante
        if renovacion is not None:
            presupuesto.se_renueva_a = renovacion
        if recibida.status in REDIRECCIONES:
            respuesta.seguir_en = _donde_manda(anfitrion, recibida.getheader("Location"))
            if respuesta.seguir_en is None:
                respuesta.causa_del_fallo = CAUSA_REDIRECCION_QUE_NO_SE_SIGUE
            return respuesta
        datos = recibida.read(TAMANO_MAXIMO_DE_RESPUESTA + 1)
    except TimeoutError:
        # Más de `TIEMPO_DE_ESPERA_POR_PETICION` sin contestar.
        respuesta.codigo = None
        respuesta.causa_del_fallo = CAUSA_SIN_RESPUESTA_A_TIEMPO
        return respuesta
    except http.client.RemoteDisconnected:
        # El otro lado cortó sin decir nada.
        respuesta.codigo = None
        respuesta.causa_del_fallo = CAUSA_SIN_RESPUESTA
        return respuesta
    except http.client.HTTPException:
        # Una respuesta que no es HTTP o llega a medias.
        respuesta.codigo = None
        respuesta.causa_del_fallo = CAUSA_RESPUESTA_ILEGIBLE
        return respuesta
    except ssl.SSLCertVerificationError:
        # El certificado no es el del anfitrión: no es «sin conexión» y no se reintenta (0.9).
        respuesta.codigo = None
        respuesta.causa_del_fallo = CAUSA_CERTIFICADO_NO_VALIDO
        return respuesta
    except OSError:
        # No se resuelve el nombre o se rechaza la conexión: no hay conexión.
        respuesta.codigo = None
        respuesta.causa_del_fallo = CAUSA_SIN_CONEXION
        return respuesta
    finally:
        conexion.close()
    if len(datos) > TAMANO_MAXIMO_DE_RESPUESTA:
        respuesta.causa_del_fallo = CAUSA_RESPUESTA_DEMASIADO_GRANDE
        return respuesta
    respuesta.tamano = len(datos)
    try:
        cuerpo = json.loads(datos.decode("utf-8"))
    except (ValueError, RecursionError):
        # Un texto que no es JSON, o tan anidado que no cabe: se descarta entero.
        cuerpo = None
    if isinstance(cuerpo, (dict, list)):
        respuesta.cuerpo = cuerpo
    else:
        respuesta.causa_del_fallo = CAUSA_RESPUESTA_ILEGIBLE
    return respuesta
