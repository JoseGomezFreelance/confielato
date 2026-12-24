# SPDX-License-Identifier: GPL-3.0-or-later
"""La frontera con el disco (2.2, 4.1): abrir un zip sin extraerlo y escribir el informe, el índice y lo que queda a medias.

Es el único fichero del programa que toca el disco. No extrae nada (N05), no borra nada (N58) y no ejecuta nada.
Aquí están `comprobar_entrada`, `armar_entorno`, `leer_casa`, `abrir_zip`, `guardar_informe`, `buscar_temporales` y
`anotar_en_el_indice`.
"""
import hashlib
import json
import lzma
import os
import platform
import re
import stat
import sys
import tomllib
import zipfile
import zlib
from dataclasses import asdict

from .ajustes import (
    CARPETA_DE_LOS_INFORMES,
    CARPETA_DE_LOS_PAQUETES,
    CARPETA_DEL_NUCLEO,
    DESPLAZAMIENTO_DEL_MODO_DE_UNIX_EN_UN_ZIP,
    EXTENSIONES_DE_CODIGO_QUE_SE_LEEN,
    EXTENSIONES_DE_PESOS_CON_PICKLE,
    FICHERO_DE_PROYECTO,
    FICHERO_DE_REQUISITOS,
    FICHERO_DEL_INDICE,
    FICHERO_DEL_INFORME_PARA_LEER,
    FICHERO_DEL_INFORME_PARA_MAQUINAS,
    FICHERO_PRINCIPAL_DEL_NUCLEO,
    MARCA_DE_CIFRADO_DE_UNA_ENTRADA,
    MAXIMO_DE_ENTRADAS,
    PERMISOS_DE_LA_CARPETA_DE_DATOS,
    PERMISOS_DE_LOS_FICHEROS,
    PREFIJO_DE_UN_TEMPORAL,
    RATIO_MAXIMO_DE_COMPRESION,
    SUFIJO_DE_UN_TEMPORAL,
    TAMANO_DEL_TROZO_AL_LEER,
    TAMANO_MAXIMO_DE_FICHERO_A_LEER,
    TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR,
    TAMANO_MAXIMO_DEL_ZIP,
    TOTAL_MAXIMO_A_LEER,
)
from .registros import ESPERADO_EL_ENTORNO, ESPERADO_EL_NUCLEO, ESPERADO_EL_ZIP, Casa, FicheroDelZip, NodoInstalado, PaqueteInstalado, ZipLeido

_FALLOS_AL_LEER_UNA_ENTRADA = (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, zlib.error, lzma.LZMAError, OSError, ValueError)
_PRIMERA_VEZ = 1  # el contador de un temporal, de un nombre repetido y de una subcarpeta repetida empiezan en uno


# --- Cómo es una casa por dentro (0.1, 0.8): lo que hay, nunca una ruta de ninguna máquina ----------------------------
CARPETA_DE_LOS_NODOS = "custom_nodes"
CARPETA_DE_LOS_MODELOS = "models"
FICHERO_DE_LA_VERSION = "comfyui_version.py"
FICHERO_DEL_ENTORNO = "pyvenv.cfg"
SUFIJO_DE_UN_NODO_DESACTIVADO = ".disabled"
SUFIJO_DE_UN_PAQUETE_INSTALADO = ".dist-info"
FICHERO_DE_UN_PAQUETE_INSTALADO = "METADATA"
PAQUETE_DE_LA_INTERFAZ = "comfyui-frontend-package"
DE_LA_PROPIA_CARPETA_DE_COMFYUI = "la propia carpeta de ComfyUI"
DE_LA_CARPETA_QUE_SE_DIO_APARTE = "la carpeta que se dio aparte"
DE_UNA_CARPETA_DENTRO_DE_LA_CASA = "una carpeta dentro de la casa"
CARPETA_DEL_PROGRAMA = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # la raíz del repositorio, encima de src/
CARPETA_DE_LOS_DATOS_POR_DEFECTO = os.path.join(CARPETA_DEL_PROGRAMA, "data")  # git no la sube: los informes son datos personales
VARIABLE_DE_LA_CARPETA_DE_DATOS = "CONFIELATO_DATOS"
_VERSION_ESCRITA = re.compile(r"""^__version__\s*=\s*["']([^"']+)["']""", re.MULTILINE)
_VERSION_DE_PYTHON = re.compile(r"(?P<mayor>\d+)\.(?P<menor>\d+)(\.\d+)?")
_NOMBRE_NORMAL = re.compile(r"[-_.]+")


def carpeta_de_datos():
    """Nada -> la carpeta de datos: la de `CONFIELATO_DATOS` o, si no, `data/`, dentro del programa. Solo calcula la ruta: no la crea."""
    elegida = os.environ.get(VARIABLE_DE_LA_CARPETA_DE_DATOS)
    return os.path.expanduser(elegida) if elegida else CARPETA_DE_LOS_DATOS_POR_DEFECTO


def _texto(ruta):
    with open(ruta, "rb") as fichero:
        return fichero.read(TAMANO_MAXIMO_DE_FICHERO_A_LEER).decode("utf-8", "ignore")


def _lineas(ruta):
    """Las líneas de un fichero de requisitos: sin comentarios ni líneas vacías."""
    return [linea.strip() for linea in _texto(ruta).splitlines() if linea.strip() and not linea.strip().startswith("#")]


def _lineas_con_su_numero(ruta):
    """Las líneas de un fichero de requisitos como (número de línea desde 1, texto): sin comentarios ni líneas vacías."""
    return [(numero, linea.strip()) for numero, linea in enumerate(_texto(ruta).splitlines(), start=1)
            if linea.strip() and not linea.strip().startswith("#")]


_CABECERA_DE_TABLA = re.compile(r"^\s*\[")
_CLAVE_DEPENDENCIES = re.compile(r"^\s*dependencies\s*=")
_TABLA_DEL_PROYECTO = "[project]"


def _lineas_de_las_dependencias_del_proyecto(texto, dependencias):
    """El texto de un `pyproject.toml` y sus `[project] dependencies` -> la línea de cada una (ninguna si la cadena no está escrita tal cual). No lanza."""
    lineas = texto.splitlines()
    en_el_proyecto, inicio = False, None
    for numero, linea in enumerate(lineas):
        if _CABECERA_DE_TABLA.match(linea):
            en_el_proyecto = linea.split("#")[0].strip() == _TABLA_DEL_PROYECTO
        elif en_el_proyecto and _CLAVE_DEPENDENCIES.match(linea):
            inicio = numero
            break
    resultado = []
    for dependencia in dependencias:
        encontrada = None
        for numero in range(inicio if inicio is not None else len(lineas), len(lineas)):
            if f'"{dependencia}"' in lineas[numero] or f"'{dependencia}'" in lineas[numero]:
                encontrada = numero + 1
                inicio = numero
                break
        resultado.append(encontrada)
    return resultado


def _dependencias_del_pyproject(texto, nombre, no_leido):
    """El texto de un `pyproject.toml` -> (versión o ninguna, [(dependencia, línea)], motivo de lo que no se pudo leer o ninguno). Lo no leído, a `no_leido`."""
    try:
        proyecto = tomllib.loads(texto).get("project", {})
    except (ValueError, RecursionError, AttributeError) as error:
        # Un pyproject que no es TOML: ni versión ni dependencias, y se dice (el nodo no pasa por uno que no declara nada).
        no_leido.append((f"la versión de {nombre}", str(error)))
        no_leido.append((f"las dependencias de {nombre} en {FICHERO_DE_PROYECTO}", str(error)))
        return None, [], str(error)
    version = proyecto.get("version") if isinstance(proyecto, dict) else None
    declaradas = proyecto.get("dependencies") if isinstance(proyecto, dict) else None
    if declaradas is None:
        return (version if isinstance(version, str) else None), [], None
    if not isinstance(declaradas, list) or not all(isinstance(d, str) for d in declaradas):
        motivo = "`dependencies` no es una lista de textos"
        no_leido.append((f"las dependencias de {nombre} en {FICHERO_DE_PROYECTO}", motivo))
        return (version if isinstance(version, str) else None), [], motivo
    lineas = _lineas_de_las_dependencias_del_proyecto(texto, declaradas)
    return (version if isinstance(version, str) else None), list(zip(declaradas, lineas)), None


def _nombres_de(carpeta):
    return set(os.listdir(carpeta))


def _sitio_de_los_paquetes(entorno):
    """Un entorno -> su carpeta de paquetes (`lib/python*/site-packages` o `Lib/site-packages`), o ninguno. Solo mira dentro de él."""
    for biblioteca in sorted(n for n in os.listdir(entorno) if n.lower() == "lib"):
        for hija in [os.curdir] + sorted(n for n in os.listdir(os.path.join(entorno, biblioteca)) if n.startswith("python")):
            candidata = os.path.join(entorno, biblioteca, hija, CARPETA_DE_LOS_PAQUETES)
            if os.path.isdir(candidata):
                return candidata
    return None


def comprobar_entrada(ruta, que):
    """Una ruta y lo que se espera de ella (`ESPERADO_*`) -> ninguno si vale, o el motivo en una frase. No lanza."""
    if not isinstance(ruta, str) or not ruta.strip():
        return "no has escrito nada"
    ruta = os.path.expanduser(ruta.strip())
    if not os.path.exists(ruta):
        return f"no existe {ruta}"
    if que == ESPERADO_EL_ZIP:
        if not os.path.isfile(ruta):
            return "la v1 solo lee zip, y esto no es un fichero"
        return None if zipfile.is_zipfile(ruta) else "la v1 solo lee zip, y este fichero no lo es"
    if not os.path.isdir(ruta):
        return "no es una carpeta"
    try:
        nombres = _nombres_de(ruta)
        if que == ESPERADO_EL_NUCLEO:
            return None if FICHERO_PRINCIPAL_DEL_NUCLEO in nombres else f"no encuentro `{FICHERO_PRINCIPAL_DEL_NUCLEO}` en esa carpeta"
        if que == ESPERADO_EL_ENTORNO:
            if FICHERO_DEL_ENTORNO not in nombres:
                return f"no encuentro `{FICHERO_DEL_ENTORNO}` en esa carpeta"
            return None if _sitio_de_los_paquetes(ruta) else f"no encuentro `{CARPETA_DE_LOS_PAQUETES}` dentro del entorno"
    except OSError as error:
        # Una carpeta que no se deja leer: se dice cuál y se vuelve a preguntar.
        return f"no se puede leer la carpeta: {error}"
    if {FICHERO_PRINCIPAL_DEL_NUCLEO, CARPETA_DEL_NUCLEO, CARPETA_DE_LOS_NODOS} <= nombres or {CARPETA_DE_LOS_NODOS, CARPETA_DE_LOS_MODELOS} <= nombres:
        return None
    return f"no encuentro `{FICHERO_PRINCIPAL_DEL_NUCLEO}` ni `{CARPETA_DE_LOS_NODOS}/`"


def armar_entorno(version_de_python):
    """La versión de Python de la casa (texto o ninguno) -> las variables de PEP 508. No lanza; lo que no se sabe queda fuera."""
    entorno = {"sys_platform": sys.platform, "os_name": os.name, "platform_system": platform.system(), "platform_machine": platform.machine(), "extra": ""}
    m = _VERSION_DE_PYTHON.match(version_de_python) if isinstance(version_de_python, str) else None
    if m is not None:
        entorno["python_full_version"] = version_de_python
        entorno["python_version"] = f'{m["mayor"]}.{m["menor"]}'
    return entorno


def _version_de_python(entorno):
    for linea in _texto(os.path.join(entorno, FICHERO_DEL_ENTORNO)).splitlines():
        clave, _, valor = linea.partition("=")
        if clave.strip() in ("version", "version_info") and _VERSION_DE_PYTHON.match(valor.strip()):
            return valor.strip()
    return None


def _paquetes(sitio, no_leido):
    paquetes = []
    for nombre in sorted(os.listdir(sitio)):
        if not nombre.endswith(SUFIJO_DE_UN_PAQUETE_INSTALADO):
            continue
        try:
            cabecera = _texto(os.path.join(sitio, nombre, FICHERO_DE_UN_PAQUETE_INSTALADO)).split("\n\n", 1)[0]
        except OSError as error:
            # Un paquete cuyo METADATA no se lee: se dice y se sigue con los demás.
            no_leido.append((f"el paquete {nombre}", str(error)))
            continue
        campos = {}
        requiere = []
        for linea in cabecera.splitlines():
            clave, _, valor = linea.partition(":")
            if clave == "Requires-Dist":
                requiere.append(valor.strip())
            else:
                campos.setdefault(clave, valor.strip())
        if campos.get("Name") and campos.get("Version"):
            paquetes.append(PaqueteInstalado(nombre=_NOMBRE_NORMAL.sub("-", campos["Name"]).lower(), version=campos["Version"], requiere=requiere))
    return paquetes


def _nodos(casa, no_leido):
    nodos = []
    carpeta_de_nodos = os.path.join(casa, CARPETA_DE_LOS_NODOS)
    if not os.path.isdir(carpeta_de_nodos):
        return nodos
    for nombre in sorted(os.listdir(carpeta_de_nodos)):
        carpeta = os.path.join(carpeta_de_nodos, nombre)
        if not os.path.isdir(carpeta) or nombre == "__pycache__":
            continue
        nodo = NodoInstalado(carpeta=nombre, desactivado=nombre.endswith(SUFIJO_DE_UN_NODO_DESACTIVADO))
        sin_leer = []
        proyecto = os.path.join(carpeta, FICHERO_DE_PROYECTO)
        if os.path.exists(proyecto):
            try:
                nodo.version, del_proyecto, motivo = _dependencias_del_pyproject(_texto(proyecto), nombre, no_leido)
                if motivo is not None:
                    sin_leer.append(motivo)
                nodo.dependencias += [texto for texto, _ in del_proyecto]
                nodo.ficheros_de_las_dependencias += [f"{CARPETA_DE_LOS_NODOS}/{nombre}/{FICHERO_DE_PROYECTO}"] * len(del_proyecto)
                nodo.lineas_de_las_dependencias += [linea for _, linea in del_proyecto]
            except OSError as error:
                # Un pyproject que no se abre: el nodo se lista sin versión y sin sus dependencias, y se dice.
                no_leido.append((f"la versión de {nombre}", str(error)))
                no_leido.append((f"las dependencias de {nombre} en {FICHERO_DE_PROYECTO}", str(error)))
                sin_leer.append(str(error))
        requisitos = os.path.join(carpeta, FICHERO_DE_REQUISITOS)
        if os.path.exists(requisitos):
            try:
                con_numero = _lineas_con_su_numero(requisitos)
                nodo.dependencias = [texto for _, texto in con_numero] + nodo.dependencias
                nodo.lineas_de_las_dependencias = [numero for numero, _ in con_numero] + nodo.lineas_de_las_dependencias
                nodo.ficheros_de_las_dependencias = [f"{CARPETA_DE_LOS_NODOS}/{nombre}/{FICHERO_DE_REQUISITOS}"] * len(con_numero) + nodo.ficheros_de_las_dependencias
            except OSError as error:
                # Sus requisitos no se leen: se dice, y la compatibilidad queda parcial.
                no_leido.append((f"los requisitos de {nombre}", str(error)))
                sin_leer.append(str(error))
        nodo.dependencias_sin_leer = "; ".join(sin_leer) or None
        nodos.append(nodo)
    return nodos


def _entorno_de(raiz, nombres, entorno):
    """El entorno que se dio, o el que hay **dentro** de la casa (ella o una carpeta suya); nunca otro sitio (N03)."""
    if entorno:
        return os.path.expanduser(entorno)
    for hija in [os.curdir] + sorted(n for n in nombres if os.path.isdir(os.path.join(raiz, n))):
        candidata = os.path.join(raiz, hija)
        if FICHERO_DEL_ENTORNO in _nombres_de(candidata):
            return candidata
    return None


def leer_casa(ruta, ruta_del_nucleo=None, ruta_del_entorno=None):
    """Carpeta de ComfyUI y, si hacen falta, el núcleo y el entorno -> `Casa`. Solo lee, y solo en esas tres carpetas. No lanza.

    Lo que no se puede leer va a `no_leido` con su motivo, y no se adivina."""
    raiz = os.path.expanduser(ruta)
    casa = Casa()
    try:
        nombres = _nombres_de(raiz)
    except OSError as error:
        # La casa no se puede ni listar: queda vacía y se dice.
        casa.no_leido.append(("la carpeta de ComfyUI", str(error)))
        return casa
    casa.es_parcial = not {FICHERO_PRINCIPAL_DEL_NUCLEO, CARPETA_DEL_NUCLEO, CARPETA_DE_LOS_NODOS} <= nombres
    nucleo = os.path.expanduser(ruta_del_nucleo) if ruta_del_nucleo else (None if casa.es_parcial else raiz)
    if nucleo is not None:
        casa.de_donde_el_nucleo = DE_LA_CARPETA_QUE_SE_DIO_APARTE if ruta_del_nucleo else DE_LA_PROPIA_CARPETA_DE_COMFYUI
    if nucleo is None:
        casa.no_leido.append(("núcleo de ComfyUI", "no se dijo dónde está"))
    else:
        try:
            casa.version_del_nucleo = _VERSION_ESCRITA.search(_texto(os.path.join(nucleo, FICHERO_DE_LA_VERSION))).group(1)
        except (OSError, AttributeError):
            # No hay `comfyui_version.py` o no trae el literal: se prueba con el `pyproject.toml` del núcleo.
            try:
                casa.version_del_nucleo = tomllib.loads(_texto(os.path.join(nucleo, FICHERO_DE_PROYECTO)))["project"]["version"]
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                # Ni de un sitio ni de otro: no se adivina.
                casa.no_leido.append(("la versión del núcleo", f"ni `{FICHERO_DE_LA_VERSION}` ni `{FICHERO_DE_PROYECTO}` la dicen"))
        try:
            casa.requisitos_del_nucleo = _lineas(os.path.join(nucleo, FICHERO_DE_REQUISITOS))
        except OSError as error:
            # Lo que el núcleo pide no se lee: la compatibilidad contra el núcleo queda parcial.
            casa.no_leido.append(("los requisitos del núcleo", str(error)))
    try:
        entorno = _entorno_de(raiz, nombres, ruta_del_entorno)
    except OSError as error:
        # Una carpeta de la casa que no se deja mirar: no se busca más.
        entorno = None
        casa.no_leido.append(("entorno de Python", str(error)))
    if entorno is None:
        if not any(q == "entorno de Python" for q, _ in casa.no_leido):
            casa.no_leido.append(("entorno de Python", "no se dijo dónde está y no hay ninguno dentro de la casa"))
    else:
        casa.de_donde_el_entorno = DE_LA_CARPETA_QUE_SE_DIO_APARTE if ruta_del_entorno else DE_UNA_CARPETA_DENTRO_DE_LA_CASA
        try:
            casa.version_de_python = _version_de_python(entorno)
            sitio = _sitio_de_los_paquetes(entorno)
            casa.paquetes = _paquetes(sitio, casa.no_leido) if sitio else []
            if sitio is None:
                casa.no_leido.append(("los paquetes instalados", f"no hay `{CARPETA_DE_LOS_PAQUETES}` en el entorno"))
        except OSError as error:
            # El entorno no se lee entero: lo que se leyó queda, y esto se dice.
            casa.no_leido.append(("entorno de Python", str(error)))
    casa.version_de_la_interfaz = next((p.version for p in casa.paquetes if p.nombre == PAQUETE_DE_LA_INTERFAZ), None)
    try:
        casa.nodos = _nodos(raiz, casa.no_leido)
    except OSError as error:
        # `custom_nodes/` no se deja listar: sin nodos y se dice.
        casa.no_leido.append(("los nodos instalados", str(error)))
    casa.entorno = armar_entorno(casa.version_de_python)
    return casa


# --- Abrir un zip -------------------------------------------------------------------------------------------------

def _huella(ruta):
    """El sha256 del fichero, leído por trozos, y su tamaño."""
    resumen = hashlib.sha256()
    tamano = 0
    with open(ruta, "rb") as fichero:
        while trozo := fichero.read(TAMANO_DEL_TROZO_AL_LEER):
            resumen.update(trozo)
            tamano += len(trozo)
    return resumen.hexdigest(), tamano


def _se_lee(ruta):
    """Se abre en memoria el código, los *pickle* y los ficheros donde un nodo dice lo que pide; el resto se lista y no se lee (0.2)."""
    nombre = ruta.rsplit("/", 1)[-1]
    extension = os.path.splitext(nombre)[1]
    return (extension in EXTENSIONES_DE_CODIGO_QUE_SE_LEEN or extension in EXTENSIONES_DE_PESOS_CON_PICKLE
            or nombre in (FICHERO_DE_REQUISITOS, FICHERO_DE_PROYECTO)
            or (extension == os.path.splitext(FICHERO_DE_REQUISITOS)[1] and os.path.splitext(FICHERO_DE_REQUISITOS)[0] in nombre))


def _leer_una_entrada(archivo, info, fichero, presupuesto):
    """Rellena `contenido` (o el motivo de que no esté) de una entrada y devuelve lo que queda del total que se lee."""
    if fichero.cifrado:
        fichero.motivo_de_no_leido = "está cifrado: no se puede leer"
    elif info.file_size > RATIO_MAXIMO_DE_COMPRESION * info.compress_size:
        fichero.motivo_de_no_leido = (f"posible bomba de descompresión: declara {info.file_size} bytes y ocupa {info.compress_size} comprimido; "
                                      "no se lee")
    elif fichero.es_enlace:
        try:
            with archivo.open(info) as flujo:
                fichero.destino_del_enlace = flujo.read(TAMANO_MAXIMO_DE_FICHERO_A_LEER).decode("utf-8", "ignore")
        except _FALLOS_AL_LEER_UNA_ENTRADA as error:
            # El destino no se lee: el enlace queda listado sin él, y se dice por qué.
            fichero.motivo_de_no_leido = f"no se pudo leer adónde apunta: {error}"
    elif not info.filename.endswith("/") and _se_lee(info.filename):
        tope = TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR if os.path.splitext(info.filename)[1] in EXTENSIONES_DE_PESOS_CON_PICKLE else TAMANO_MAXIMO_DE_FICHERO_A_LEER
        a_leer = min(tope, presupuesto)
        if a_leer <= 0:
            fichero.motivo_de_no_leido = "se acabó el total que se lee de un zip: no se lee"
            return presupuesto
        try:
            with archivo.open(info) as flujo:
                fichero.contenido = flujo.read(a_leer)
        except _FALLOS_AL_LEER_UNA_ENTRADA as error:
            # La entrada no se abre o no cuadra (suma de comprobación, método de compresión, final inesperado): se dice y sigue el resto.
            fichero.motivo_de_no_leido = str(error)
            return presupuesto
        presupuesto -= len(fichero.contenido)
        if info.file_size > len(fichero.contenido):
            fichero.cortado_por_el_tope = True
            fichero.motivo_de_no_leido = (f"pasa del tope de lectura: se leyó hasta {len(fichero.contenido)} de {info.file_size} bytes" if a_leer == tope
                                          else f"pasa del total que se lee de un zip: se leyó hasta {len(fichero.contenido)} de {info.file_size} bytes")
    return presupuesto


def abrir_zip(ruta):
    """Ruta de un zip -> `ZipLeido` con la lista de entradas y el contenido de los ficheros de código y de los *pickle*, con topes.

    No extrae nada: abre cada entrada en memoria. Lo que no se puede abrir (la lista de entradas ilegible, un zip demasiado
    grande, un fichero que no existe) da un `ZipLeido` sin ficheros y con su `motivo`. Un fichero con un fallo queda con su
    `motivo_de_no_leido`. No lanza."""
    try:
        huella, tamano = _huella(ruta)
    except OSError as error:
        # El fichero no se puede leer: no hay huella ni nada que revisar.
        return ZipLeido(motivo=f"no se pudo leer el fichero: {error}")
    if tamano > TAMANO_MAXIMO_DEL_ZIP:
        return ZipLeido(huella=huella, tamano=tamano, motivo=f"el zip pesa {tamano} bytes, por encima del tamaño máximo ({TAMANO_MAXIMO_DEL_ZIP}): no se abre")
    try:
        archivo = zipfile.ZipFile(ruta)
        infos = archivo.infolist()
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, EOFError, OSError, ValueError) as error:
        # La lista de entradas no se lee (no es un zip, está cortado o cifrado entero): no hay nada que revisar.
        return ZipLeido(huella=huella, tamano=tamano, motivo=f"la lista de entradas del zip no se pudo leer: {error}")
    with archivo:
        presupuesto = TOTAL_MAXIMO_A_LEER
        ficheros = []
        for info in infos[:MAXIMO_DE_ENTRADAS]:
            fichero = FicheroDelZip(ruta=info.filename, tamano_declarado=info.file_size, tamano_comprimido=info.compress_size,
                                    es_enlace=stat.S_ISLNK(info.external_attr >> DESPLAZAMIENTO_DEL_MODO_DE_UNIX_EN_UN_ZIP),
                                    cifrado=bool(info.flag_bits & MARCA_DE_CIFRADO_DE_UNA_ENTRADA))
            presupuesto = _leer_una_entrada(archivo, info, fichero, presupuesto)
            ficheros.append(fichero)
        antes_del_zip = min([i.header_offset for i in infos] + [archivo.start_dir]) if infos else archivo.start_dir
    return ZipLeido(huella=huella, tamano=tamano, ficheros=ficheros, entradas_sin_mirar=len(infos) - len(ficheros), datos_antes_del_zip=antes_del_zip)


# --- Guardar el informe (0.10, N58) ---------------------------------------------------------------------------------

def _crear_la_carpeta(ruta):
    """Una carpeta de datos, con permisos de quien revisa y nada más. Si ya existe, la deja como está."""
    if os.path.isdir(ruta):
        return
    os.mkdir(ruta, PERMISOS_DE_LA_CARPETA_DE_DATOS)
    os.chmod(ruta, PERMISOS_DE_LA_CARPETA_DE_DATOS)  # la máscara de quien lanza el programa no puede abrir más de lo que se pide


def _temporal_nuevo(carpeta):
    """Un temporal `.informe-<contador>.tmp` nuevo en esa carpeta (descriptor y ruta); si el nombre existe, se prueba el siguiente."""
    contador = _PRIMERA_VEZ
    while True:
        ruta = os.path.join(carpeta, f"{PREFIJO_DE_UN_TEMPORAL}{contador}{SUFIJO_DE_UN_TEMPORAL}")
        try:
            return os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PERMISOS_DE_LOS_FICHEROS), ruta
        except FileExistsError:
            # Ese nombre ya lo tiene un temporal (quizá de una revisión interrumpida): no se toca y se prueba el siguiente.
            contador += 1


def _escribir_un_temporal(carpeta, texto):
    descriptor, ruta = _temporal_nuevo(carpeta)
    with os.fdopen(descriptor, "w", encoding="utf-8") as fichero:
        fichero.write(texto)
    return ruta


def _subcarpeta_nueva(informes, nombre):
    """Crea `informes/<nombre>` o, si ya existe, `informes/<nombre>-2`, `-3`…; devuelve su ruta."""
    contador = _PRIMERA_VEZ
    while True:
        ruta = os.path.join(informes, nombre if contador == _PRIMERA_VEZ else f"{nombre}-{contador}")
        try:
            os.mkdir(ruta, PERMISOS_DE_LA_CARPETA_DE_DATOS)
        except FileExistsError:
            # Otra revisión del mismo segundo ya la tiene: esta se queda con el siguiente nombre.
            contador += 1
            continue
        os.chmod(ruta, PERMISOS_DE_LA_CARPETA_DE_DATOS)
        return ruta


def guardar_informe(texto_md, texto_json, carpeta_de_datos, nombre_de_la_carpeta):
    """Los dos textos del informe, la carpeta de datos y el nombre de la subcarpeta -> (ruta de `informe.md`, aviso).

    Escribe los dos temporales, renombra `informe.json` y, el último, `informe.md` (N58): `informe.md` existe solo si el
    informe está completo. Si algo falla, devuelve (ninguno, el aviso) y la revisión sigue; los temporales que queden se
    quedan donde están (no se borra nada). Una interrupción (Ctrl-C) no se atrapa."""
    if not nombre_de_la_carpeta or nombre_de_la_carpeta != os.path.basename(nombre_de_la_carpeta) or nombre_de_la_carpeta in (os.curdir, os.pardir):
        return None, f"el nombre de la carpeta del informe no vale: {nombre_de_la_carpeta!r}"
    try:
        os.makedirs(os.path.dirname(os.path.abspath(carpeta_de_datos)), exist_ok=True)
        _crear_la_carpeta(carpeta_de_datos)
        informes = os.path.join(carpeta_de_datos, CARPETA_DE_LOS_INFORMES)
        _crear_la_carpeta(informes)
        carpeta = _subcarpeta_nueva(informes, nombre_de_la_carpeta)
        temporal_del_json = _escribir_un_temporal(carpeta, texto_json)
        temporal_del_md = _escribir_un_temporal(carpeta, texto_md)
        os.replace(temporal_del_json, os.path.join(carpeta, FICHERO_DEL_INFORME_PARA_MAQUINAS))
        destino = os.path.join(carpeta, FICHERO_DEL_INFORME_PARA_LEER)
        os.replace(temporal_del_md, destino)
    except OSError as error:
        # El disco no deja (carpeta sin permiso, sin sitio, de solo lectura…): la revisión sigue y el informe sale por pantalla.
        return None, str(error)
    return destino, None


def buscar_temporales(carpeta_de_datos):
    """La carpeta de datos -> ([(ruta, tamaño, fecha)], [(ruta, motivo)]): los `.informe-*.tmp` bajo `informes/`, a cualquier
    profundidad, y lo que no se pudo ver (un temporal cuyo `stat` falla, una carpeta que no se deja recorrer).

    No los abre, no los renombra y no los borra (N62). Lo que no se ve se dice: callarlo sería dar por limpio lo que no se miró."""
    informes = os.path.join(carpeta_de_datos, CARPETA_DE_LOS_INFORMES)
    encontrados, no_vistos = [], []
    if not os.path.isdir(informes):
        return encontrados, no_vistos

    def no_se_pudo_recorrer(error):
        no_vistos.append((error.filename or informes, str(error)))

    for raiz, _, nombres in os.walk(informes, onerror=no_se_pudo_recorrer):
        for nombre in nombres:
            if nombre.startswith(PREFIJO_DE_UN_TEMPORAL) and nombre.endswith(SUFIJO_DE_UN_TEMPORAL):
                ruta = os.path.join(raiz, nombre)
                try:
                    datos = os.stat(ruta)
                except OSError as error:
                    # El temporal existe pero no se puede ver: se dice, no se calla.
                    no_vistos.append((ruta, str(error)))
                    continue
                encontrados.append((ruta, datos.st_size, datos.st_mtime))
    return sorted(encontrados), sorted(no_vistos)


def anotar_en_el_indice(linea, carpeta_de_datos):
    """`LineaDelIndice` y la carpeta de datos -> verdadero si se anotó; falso si no se pudo. No lanza.

    Se llama solo cuando `guardar_informe` ha devuelto la ruta, con `informe.md` ya renombrado (N58)."""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(carpeta_de_datos)), exist_ok=True)
        _crear_la_carpeta(carpeta_de_datos)
        descriptor = os.open(os.path.join(carpeta_de_datos, FICHERO_DEL_INDICE), os.O_WRONLY | os.O_APPEND | os.O_CREAT, PERMISOS_DE_LOS_FICHEROS)
        with os.fdopen(descriptor, "a", encoding="utf-8") as fichero:
            fichero.write(json.dumps(asdict(linea), ensure_ascii=False) + "\n")
    except OSError:
        # No se pudo anotar: la revisión ya está guardada, y el índice es solo una ayuda para encontrarla.
        return False
    return True
