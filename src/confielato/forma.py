# SPDX-License-Identifier: GPL-3.0-or-later
"""La forma del nodo (0.3), la raíz del zip (0.2) y los ficheros que corren solos (0.6).

Nada de aquí ejecuta ni abre nada: se decide con lo que ya leyó `disco` (un `ZipLeido`) y con `ast`.
Lo raro del zip (rutas que se salen, enlaces, repetidos, cifrados, bombas, datos delante) es un hallazgo de
la familia Z y nunca un error del programa (N06).
"""
import ast
import posixpath
import re
import warnings
from collections import Counter

from .ajustes import (
    ATRIBUTOS_DE_UN_NODO_CLASICO,
    CARPETA_DE_RESTOS_DEL_FINDER,
    CLASES_DE_NODOS_NUEVOS,
    EXTENSION_DE_PYTHON,
    EXTENSION_DE_UN_FLUJO_DE_TRABAJO,
    EXTENSIONES_DE_CODIGO,
    EXTENSIONES_DE_UN_MODELO,
    FICHERO_DE_INICIO_DE_UN_NODO,
    FICHERO_DE_PROYECTO,
    FICHERO_DE_RESTOS_DEL_FINDER,
    FICHEROS_DE_UNA_APLICACION,
    FICHEROS_QUE_CORREN_SOLOS,
    LARGO_MAXIMO_DE_UNA_EVIDENCIA,
    MAXIMO_DE_ENTRADAS,
    MAXIMO_DE_EVIDENCIAS_POR_HALLAZGO,
    PUNTO_DE_ENTRADA_DE_NODOS_NUEVO,
    RATIO_MAXIMO_DE_COMPRESION,
    REGISTRO_DE_NODOS_CLASICO,
    SECCION_DE_PYPROJECT_DE_COMFY,
    TAMANO_DECLARADO_QUE_ALARMA,
)
from .registros import RASGO_DE_CIFRADO, FormaDeNodo, Hallazgo

_AVISO_DE_TEXTO = ("El fichero de inicio no se pudo leer como árbol: se buscó por texto, así que la confianza es menor "
                   "(puede haber un nombre dentro de un comentario o de una cadena).")


# --- La raíz (N07) ---------------------------------------------------------------------------------------

def _es_resto_del_finder(ruta):
    partes = ruta.split("/")
    return partes[0] == CARPETA_DE_RESTOS_DEL_FINDER or partes[-1] == FICHERO_DE_RESTOS_DEL_FINDER


def decidir_la_raiz(rutas):
    """Lista de rutas del zip -> el prefijo (con su `/`) de la carpeta única, o `""` si hay varias cosas. No falla.

    `__MACOSX/` y `.DS_Store` no cuentan."""
    utiles = [r for r in rutas if r and not _es_resto_del_finder(r)]
    primeras = {r.split("/", 1)[0] for r in utiles}
    if len(primeras) != 1 or not all("/" in r for r in utiles):
        return ""
    return primeras.pop() + "/"


def _relativas(zip_leido):
    """`{ruta desde la raíz: FicheroDelZip}` de lo que cuenta: sin restos del Finder, sin carpetas, el primero si se repite."""
    relativas = {}
    for f in zip_leido.ficheros:
        if f.ruta.startswith(zip_leido.raiz) and not f.ruta.endswith("/") and not _es_resto_del_finder(f.ruta):
            relativas.setdefault(f.ruta[len(zip_leido.raiz):], f)
    return relativas


def ficheros_que_corren_solos(zip_leido):
    """`ZipLeido` -> las rutas (completas) de lo que corre sin que nadie lo llame, en la raíz del nodo (0.6). No falla."""
    return [f.ruta for ruta, f in _relativas(zip_leido).items() if ruta in FICHEROS_QUE_CORREN_SOLOS]


# --- El árbol de un fichero ------------------------------------------------------------------------------

def _texto(fichero):
    return None if fichero.contenido is None else fichero.contenido.decode("utf-8", "ignore")


def _arbol(texto):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(texto)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        # Sintaxis más nueva que la de Python 3.12, un error, o un fichero que no cabe: no hay árbol (N09).
        return None


def _sentencias(cuerpo):
    """Las sentencias de un módulo, también las de dentro de un `if`, un `try` o un `with`; no las de una función ni una clase."""
    for nodo in cuerpo:
        yield nodo
        if isinstance(nodo, (ast.If, ast.With, ast.Try, ast.For, ast.While)):
            hijos = list(nodo.body) + list(nodo.orelse if hasattr(nodo, "orelse") else []) + list(getattr(nodo, "finalbody", []))
            for manejador in getattr(nodo, "handlers", []):
                hijos += manejador.body
            yield from _sentencias(hijos)


def _nombres_de_destino(destino):
    if isinstance(destino, ast.Name):
        return {destino.id}
    if isinstance(destino, ast.Subscript):
        return _nombres_de_destino(destino.value)
    if isinstance(destino, (ast.Tuple, ast.List)):
        return set().union(*[_nombres_de_destino(e) for e in destino.elts]) if destino.elts else set()
    return set()


def _es_del_zip(importacion, rutas):
    """¿`from x import y` trae algo de otro fichero del propio zip?"""
    if importacion.level:
        return True
    base = (importacion.module or "").replace(".", "/")
    return base + EXTENSION_DE_PYTHON in rutas or f"{base}/{FICHERO_DE_INICIO_DE_UN_NODO}" in rutas


def _definidos(arbol, rutas):
    """Los nombres que el módulo define, actualiza o importa de otro fichero del zip."""
    nombres = set()
    for nodo in _sentencias(arbol.body):
        if isinstance(nodo, ast.Assign):
            for destino in nodo.targets:
                nombres |= _nombres_de_destino(destino)
        elif isinstance(nodo, (ast.AnnAssign, ast.AugAssign)):
            nombres |= _nombres_de_destino(nodo.target)
        elif isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nombres.add(nodo.name)
        elif isinstance(nodo, ast.ImportFrom) and _es_del_zip(nodo, rutas):
            nombres |= {a.asname or a.name for a in nodo.names}
        elif isinstance(nodo, ast.Expr) and isinstance(nodo.value, ast.Call) and isinstance(nodo.value.func, ast.Attribute) \
                and nodo.value.func.attr == "update" and isinstance(nodo.value.func.value, ast.Name):
            nombres.add(nodo.value.func.value.id)
    return nombres


def _registros_de(texto, rutas):
    """Texto de un `.py` -> (los nombres de registro que tiene, si hubo que buscarlos por texto)."""
    buscados = (REGISTRO_DE_NODOS_CLASICO, PUNTO_DE_ENTRADA_DE_NODOS_NUEVO)
    arbol = _arbol(texto)
    if arbol is None:
        return {n for n in buscados if n in texto}, True
    return {n for n in buscados if n in _definidos(arbol, rutas)}, False


def _tiene_forma_de_nodo(texto):
    """¿Hay una clase con los tres atributos de un nodo clásico o que hereda de `ComfyNode`/`ComfyExtension`?"""
    arbol = _arbol(texto)
    if arbol is None:
        return False
    for clase in ast.walk(arbol):
        if not isinstance(clase, ast.ClassDef):
            continue
        propios = set()
        for sentencia in clase.body:
            if isinstance(sentencia, ast.Assign):
                for destino in sentencia.targets:
                    propios |= _nombres_de_destino(destino)
            elif isinstance(sentencia, ast.AnnAssign):
                propios |= _nombres_de_destino(sentencia.target)
            elif isinstance(sentencia, (ast.FunctionDef, ast.AsyncFunctionDef)):
                propios.add(sentencia.name)
        bases = {b.id if isinstance(b, ast.Name) else getattr(b, "attr", None) for b in clase.bases}
        if set(ATRIBUTOS_DE_UN_NODO_CLASICO) <= propios or bases & set(CLASES_DE_NODOS_NUEVOS):
            return True
    return False


# --- La forma (N08, N09) -----------------------------------------------------------------------------------

def _parece_ser(relativas):
    rutas = list(relativas)
    if any(r.endswith(EXTENSION_DE_PYTHON) for r in rutas):
        if any(r.rsplit("/", 1)[-1] in FICHEROS_DE_UNA_APLICACION for r in rutas):
            return "una aplicación"
        return "una biblioteca"
    if any(r.endswith(EXTENSIONES_DE_UN_MODELO) for r in rutas):
        return "un modelo"
    if any(r.endswith(EXTENSION_DE_UN_FLUJO_DE_TRABAJO) for r in rutas):
        return "unos flujos de trabajo"
    return None


def decidir_la_forma(zip_leido):
    """`ZipLeido` (con su `raiz`) -> `FormaDeNodo`. No falla.

    Un `__init__.py` ilegible se busca por texto y el motivo lo dice (N09)."""
    relativas = _relativas(zip_leido)
    rutas = set(relativas)
    aviso = ""
    inicio = relativas.get(FICHERO_DE_INICIO_DE_UN_NODO)
    sitios = [FICHERO_DE_INICIO_DE_UN_NODO] if inicio is not None else sorted(r for r in rutas if "/" not in r and r.endswith(EXTENSION_DE_PYTHON))
    for ruta in sitios:
        texto = _texto(relativas[ruta])
        if texto is None:
            continue
        nombres, por_texto = _registros_de(texto, rutas)
        aviso = _AVISO_DE_TEXTO if por_texto and ruta == FICHERO_DE_INICIO_DE_UN_NODO else aviso
        if nombres:
            forma = " y ".join(n for n, hay in (("clásica", REGISTRO_DE_NODOS_CLASICO in nombres), ("nueva", PUNTO_DE_ENTRADA_DE_NODOS_NUEVO in nombres)) if hay)
            motivo = f"`{ruta}` registra nodos con la forma {forma}." + (f" {aviso}" if aviso else "")
            return FormaDeNodo("nodo", motivo=motivo)
    parecidos = sorted(r for r, f in relativas.items() if r.endswith(EXTENSION_DE_PYTHON) and _tiene_forma_de_nodo(_texto(f) or ""))
    proyecto = _texto(relativas[FICHERO_DE_PROYECTO]) if FICHERO_DE_PROYECTO in relativas else None
    if proyecto is not None and SECCION_DE_PYPROJECT_DE_COMFY in proyecto:
        parecidos.append(FICHERO_DE_PROYECTO)
    if parecidos:
        return _forma_incompleta(relativas, parecidos, aviso)
    return FormaDeNodo("sin_forma_de_nodo", motivo="Nada de lo que hay la registra como nodo." + (f" {aviso}" if aviso else ""),
                       parece_ser=_parece_ser(relativas))


def _forma_incompleta(relativas, parecidos, aviso):
    rutas = set(relativas)
    carpetas = []
    for ruta in parecidos:
        carpeta = posixpath.dirname(ruta)
        while carpeta:
            carpetas.append(carpeta)
            carpeta = posixpath.dirname(carpeta)
    registran = []
    for carpeta in dict.fromkeys(carpetas):
        inicio = relativas.get(f"{carpeta}/{FICHERO_DE_INICIO_DE_UN_NODO}")
        texto = _texto(inicio) if inicio is not None else None
        if texto is not None and _registros_de(texto, rutas)[0]:
            registran.append(carpeta)
    donde = ", ".join(f"`{p}`" for p in parecidos[:MAXIMO_DE_EVIDENCIAS_POR_HALLAZGO])
    base = f"Hay lo que parece un nodo en {donde}, pero nada lo registra desde la raíz: ComfyUI no lo cargaría tal cual."
    if registran:
        subcarpeta = min(registran, key=lambda c: (c.count("/"), c))
        motivo = f"{base} La subcarpeta `{subcarpeta}` sí lo haría: tiene su propio `{FICHERO_DE_INICIO_DE_UN_NODO}` con el registro."
    else:
        subcarpeta = None
        motivo = f"{base} Ninguna subcarpeta tiene un `{FICHERO_DE_INICIO_DE_UN_NODO}` que lo registre."
    return FormaDeNodo("parece_nodo_incompleto", motivo=motivo + (f" {aviso}" if aviso else ""), subcarpeta=subcarpeta)


# --- Lo raro del zip (N06) -----------------------------------------------------------------------------------

def _hallazgo(gravedad, que_es, por_que, normal, abrir, evidencias=(), cuantas=1, rasgos=()):
    return Hallazgo(familia="Z", gravedad=gravedad, que_es=que_es, por_que_importa=por_que, que_seria_normal=normal,
                    que_abrir=abrir, norma="N06", evidencias=[repr(e)[:LARGO_MAXIMO_DE_UNA_EVIDENCIA] for e in list(evidencias)[:MAXIMO_DE_EVIDENCIAS_POR_HALLAZGO]],
                    cuantas_veces=cuantas, rasgos=list(rasgos))


def _motivos_de_una_ruta(ruta):
    motivos = []
    if ruta.startswith("/"):
        motivos.append("absoluta")
    if ".." in ruta.replace("\\", "/").split("/"):
        motivos.append("con ..")
    if "\\" in ruta:
        motivos.append("con barra invertida")
    if re.match(r"[A-Za-z]:", ruta):
        motivos.append("con letra de unidad")
    if not ruta.isprintable():
        motivos.append("con caracteres de control")
    return motivos


def _enlace_sale(fichero, raiz):
    destino = fichero.destino_del_enlace
    if destino is None:
        return False
    if destino.startswith("/") or re.match(r"[A-Za-z]:", destino) or "\\" in destino:
        return True
    resuelto = posixpath.normpath(posixpath.join(posixpath.dirname(fichero.ruta), destino))
    return resuelto == ".." or resuelto.startswith("../") or (bool(raiz) and not (resuelto + "/").startswith(raiz))


def hallazgos_del_zip(zip_leido):
    """`ZipLeido` -> lista de `Hallazgo` de la familia Z (rutas, enlaces, repetidos, cifrados, bombas, no leídos,
    datos antes del zip, entradas sin mirar, `__init__.py` que corre sin registrar). No falla."""
    ficheros = list(zip_leido.ficheros)
    hallazgos = []
    # rutas que se salen
    por_motivo = {}
    for f in ficheros:
        for motivo in _motivos_de_una_ruta(f.ruta):
            por_motivo.setdefault(motivo, []).append(f.ruta)
    for motivo, rutas in por_motivo.items():
        hallazgos.append(_hallazgo(
            "grave", f"El zip tiene rutas {motivo}.",
            "Con algunas herramientas, una ruta así escribe fuera de la carpeta del nodo al abrir el zip.",
            "Rutas relativas, con `/`, dentro de una sola carpeta.", "El nombre de cada entrada, con el listado del zip.",
            rutas, len(rutas), ("ruta",)))
    # enlaces
    for fuera in (True, False):
        enlaces = [f for f in ficheros if f.es_enlace and _enlace_sale(f, zip_leido.raiz) == fuera]
        if enlaces:
            hallazgos.append(_hallazgo(
                "grave" if fuera else "reparo",
                "El zip tiene enlaces simbólicos que apuntan fuera de su carpeta." if fuera else "El zip tiene enlaces simbólicos.",
                "Un enlace deja que un nombre del zip sea en realidad otro sitio del disco; no se siguen.",
                "Un nodo no lleva enlaces simbólicos.", "A dónde apunta cada enlace: " + ", ".join(f"{f.ruta} -> {f.destino_del_enlace}" for f in enlaces[:MAXIMO_DE_EVIDENCIAS_POR_HALLAZGO]),
                [f"{f.ruta} -> {f.destino_del_enlace}" for f in enlaces], len(enlaces), ("enlace",)))
    # repetidos y mayúsculas
    cuenta = Counter(f.ruta for f in ficheros)
    repetidos = [r for r, n in cuenta.items() if n > 1]
    if repetidos:
        hallazgos.append(_hallazgo(
            "grave", "El zip tiene entradas con el mismo nombre.",
            "Quien revisa el último y quien extrae el primero no ven el mismo fichero; se han leído los dos.",
            "Cada nombre, una sola vez.", "Qué contiene cada copia de " + repetidos[0] + ".", repetidos, len(repetidos), ("repetido",)))
    por_minusculas = {}
    for nombre in cuenta:
        por_minusculas.setdefault(nombre.casefold(), []).append(nombre)
    parecidos = [n for grupo in por_minusculas.values() if len(grupo) > 1 for n in grupo]
    if parecidos:
        hallazgos.append(_hallazgo(
            "reparo", "El zip tiene nombres que solo se diferencian en mayúsculas.",
            "En un disco que no distingue mayúsculas, el segundo pisa al primero.",
            "Nombres que no se confundan por las mayúsculas.", "Qué contiene cada uno de los dos.", parecidos, len(parecidos), ("mayusculas",)))
    # cifrados
    cifrados = [f.ruta for f in ficheros if f.cifrado]
    if cifrados:
        hallazgos.append(_hallazgo(
            "reparo", "El zip tiene ficheros cifrados.",
            "No se pueden revisar: hay contenido que no se ha visto, y por eso el veredicto no puede decidir.",
            "Un nodo no va cifrado.", "Quién tiene la clave y por qué se cifró.", cifrados, len(cifrados), (RASGO_DE_CIFRADO,)))
    # bombas
    bombas = [f for f in ficheros if f.tamano_declarado > RATIO_MAXIMO_DE_COMPRESION * f.tamano_comprimido]
    for es_codigo in (True, False):
        grupo = [f for f in bombas if f.ruta.endswith(tuple(EXTENSIONES_DE_CODIGO)) == es_codigo]
        if grupo:
            hallazgos.append(_hallazgo(
                "grave" if es_codigo else "reparo", "Un fichero declara mucho más tamaño del que ocupa comprimido.",
                "Es la forma de una bomba de descompresión; no se ha leído.",
                "Una proporción de compresión corriente.", "El tamaño declarado y el comprimido de cada uno.",
                [f"{f.ruta}: {f.tamano_declarado} declarado, {f.tamano_comprimido} comprimido" for f in grupo], len(grupo), ("bomba",)))
    total = sum(f.tamano_declarado for f in ficheros)
    if total > TAMANO_DECLARADO_QUE_ALARMA:
        hallazgos.append(_hallazgo(
            "reparo", "El zip declara en total más tamaño del que se acepta sin comprimir.",
            "Puede ser una bomba de descompresión; no se ha leído entero.", "Un tamaño total corriente.",
            "El listado del zip con los tamaños declarados.", [f"{total} bytes declarados"], 1, ("bomba",)))
    # no leídos
    ya = {f.ruta for f in bombas} | set(cifrados)
    con_motivo = [f for f in ficheros if f.motivo_de_no_leido and f.ruta not in ya]
    cortados = [f for f in con_motivo if f.cortado_por_el_tope]  # se leyó su principio y el tope cortó el resto
    sin_leer = [f for f in con_motivo if not f.cortado_por_el_tope]
    if sin_leer:
        hallazgos.append(_hallazgo(
            "reparo", "Hay ficheros del zip que no se pudieron leer.",
            "Lo que no se lee no se ha revisado.", "Un zip cuyos ficheros se abren.",
            "La causa de cada uno, debajo.", [f"{f.ruta}: {f.motivo_de_no_leido}" for f in sin_leer], len(sin_leer), ("no_leido",)))
    if cortados:
        hallazgos.append(_hallazgo(
            "reparo", "Hay ficheros del zip de los que solo se leyó el principio: pasan del tope.",
            "Lo que viene después del corte no se ha revisado.", "Ficheros que caben enteros en lo que se lee.",
            "Hasta dónde se leyó cada uno, debajo.", [f"{f.ruta}: {f.motivo_de_no_leido}" for f in cortados], len(cortados), ("cortado_por_el_tope",)))
    # datos delante y entradas sin mirar
    if zip_leido.datos_antes_del_zip:
        hallazgos.append(_hallazgo(
            "reparo", f"Hay {zip_leido.datos_antes_del_zip} bytes delante del zip.",
            "Un ejecutable con un zip pegado detrás es un fichero que hace dos cosas.", "Un zip que empieza en el primer byte.",
            "Qué hay en esos bytes.", [f"{zip_leido.datos_antes_del_zip} bytes"], 1, ("datos_antes",)))
    if zip_leido.entradas_sin_mirar:
        hallazgos.append(_hallazgo(
            "nota", f"El zip tiene más entradas que el máximo que se revisa ({MAXIMO_DE_ENTRADAS}): quedan {zip_leido.entradas_sin_mirar} sin mirar.",
            "Lo que va en las entradas que no se miran no se ha revisado.", "Un nodo tiene pocas entradas.",
            "El listado del zip a partir de la entrada " + str(MAXIMO_DE_ENTRADAS) + ".", [], zip_leido.entradas_sin_mirar, ("entradas",)))
    # un __init__.py que corre sin registrar nada
    relativas = _relativas(zip_leido)
    inicio = relativas.get(FICHERO_DE_INICIO_DE_UN_NODO)
    if inicio is not None and _texto(inicio) is not None and decidir_la_forma(zip_leido).resultado != "nodo":
        hallazgos.append(_hallazgo(
            "reparo", f"`{FICHERO_DE_INICIO_DE_UN_NODO}` no registra ningún nodo.",
            "ComfyUI lo importa igualmente, así que su código corre aunque no registre nada.",
            "Un inicio que registre los nodos, o que no esté.", f"`{FICHERO_DE_INICIO_DE_UN_NODO}`: qué hace al importarse.", [], 1, ("sin_registro",)))
    return hallazgos
