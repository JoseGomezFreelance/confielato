# SPDX-License-Identifier: GPL-3.0-or-later
"""El análisis del código de un nodo (4.2, 1.7): qué hace cada fichero de Python o de JS.

Se mira el árbol de `ast`, no las palabras (N14): lo que está en un comentario, en una cadena de
documentación o en un texto suelto no es un hallazgo de código; solo las direcciones de internet se
anotan, para el inventario de destinos. Nada de lo que se lee se ejecuta.

Cuatro piezas:
  - `analizar_fichero` / `analizar_js`: de un fichero a sus hallazgos (F1, F2, F3, F5, F6, F7, F8, F10),
    con la gravedad de partida (N15, N16) y el ajuste de N17.
  - `ajustar_la_gravedad`: combinaciones del conjunto del fichero (N18) y contexto (N17).
  - `juntar_por_familia_y_fichero`: un hallazgo por familia y fichero (N19), sin repetir secretos (N21).
  - `clasificar_destino` y `destinos_de`: las cinco clases de destino (N16) y el inventario de direcciones.
"""
import ast
import re
import warnings
from dataclasses import dataclass

from .ajustes import (
    ANFITRIONES_LOCALES,
    ARGUMENTO_DE_LA_URL,
    ARGUMENTOS_DE_INDICE_DE_PIP,
    ARGUMENTOS_DE_PIP_QUE_LEEN_REQUISITOS,
    ATRIBUTOS_QUE_ESCRIBEN_O_BORRAN,
    BIBLIOTECA_DE_UNA_CONCHA_INVERSA,
    BIBLIOTECAS_DE_RED,
    CABECERAS_DE_UN_FICHERO_GENERADO,
    CARACTERES_QUE_SE_ENSENAN_DE_UN_SECRETO,
    CARGAS_DE_PICKLE,
    CARPETAS_DE_ARRANQUE_DEL_SISTEMA,
    CARPETAS_DE_CONTEXTO_QUE_BAJAN,
    CARPETAS_DE_DOCUMENTACION,
    CARPETAS_DEL_NUCLEO,
    CLAVE_DE_ARRANQUE_DEL_REGISTRO_DE_WINDOWS,
    CONCHAS_DE_ORDENES,
    EXTENSION_DE_PYTHON_COMPILADO,
    EXTENSIONES_DE_LA_FUENTE_DE_UN_BINARIO,
    EXTENSIONES_DE_UN_BINARIO,
    FICHERO_DE_INSTALACION,
    FICHERO_DE_REQUISITOS,
    IMPORTACION_POR_NOMBRE,
    LARGO_MAXIMO_DE_UNA_EVIDENCIA,
    LARGO_MAXIMO_DE_UNA_LINEA_DE_CODIGO,
    LARGO_MINIMO_DE_UN_BLOB_SOSPECHOSO,
    LARGO_MINIMO_DE_UN_SECRETO,
    LLAMADA_QUE_REDIRIGE_LA_ENTRADA,
    LLAMADAS_AL_PORTAPAPELES,
    LLAMADAS_DE_ESPIONAJE,
    LLAMADAS_QUE_ABREN_UN_FICHERO,
    LLAMADAS_QUE_ABREN_UN_SERVIDOR,
    LLAMADAS_QUE_BORRAN,
    LLAMADAS_QUE_DAN_LA_CASA,
    LLAMADAS_QUE_EJECUTAN_PROGRAMAS,
    LLAMADAS_QUE_ESCRIBEN_EN_EL_REGISTRO_DE_WINDOWS,
    LLAMADAS_QUE_UNEN_RUTAS,
    LUGAR_DEL_MODO_AL_ABRIR,
    MAXIMO_DE_ELEMENTOS_DE_UNA_CADENA_ARMADA,
    MAXIMO_DE_EVIDENCIAS_POR_HALLAZGO,
    METODO_QUE_PEGA_TEXTOS,
    METODOS_DE_UNA_RUTA_QUE_BORRAN,
    METODOS_DE_UNA_RUTA_QUE_ESCRIBEN,
    METODOS_QUE_UNEN_RUTAS,
    MODULO_DE_LAS_RUTAS_DE_COMFYUI,
    MODULO_QUE_LANZA_PROGRAMAS,
    NOMBRES_DE_LAS_RUTAS_POR_SU_LUGAR,
    NOMBRES_QUE_EJECUTAN_TEXTO,
    ORDENES_DE_PIP,
    ORIGENES_DE_TEXTO_OCULTO,
    PALABRAS_DE_ESPIONAJE_EN_UN_JS,
    PALABRAS_DE_RED_EN_UN_JS,
    PALABRAS_DE_UN_SECRETO_EN_UNA_VARIABLE,
    PARTE_DE_SERVIDOR_DE_UNA_BIBLIOTECA_DE_RED,
    PREFIJOS_DE_UN_SECRETO,
    RUTAS_DE_ARRANQUE_DEL_SISTEMA,
    RUTAS_DE_CREDENCIALES,
    RUTAS_QUE_TOCA_CADA_LLAMADA,
    SITIOS_DE_GITHUB,
    SITIOS_DE_PESOS,
    SITIOS_OFICIALES_DE_PAQUETES,
    SUBORDEN_DE_PIP_QUE_INSTALA,
    TEXTOS_DE_MINERIA,
    VARIABLES_DE_ENTORNO_DE_LA_CASA,
)
from .importaciones import armar_tabla, contexto_del_zip, nombre_escrito, traducir_llamada
from .registros import RASGO_DE_CODIGO_QUE_CORRE_SOLO, Hallazgo

GRAVEDADES = ("nota", "reparo", "grave")  # de menos a más (N13)
_MOTIVO_ILEGIBLE = "el fichero no se pudo leer como árbol: se buscó por texto, con la confianza rebajada (N09)"
_MATEMATICAS = frozenset("0123456789+-*/(). %")  # lo que deja pasar un filtro de expresiones matemáticas
_BASE64 = re.compile(r"[A-Za-z0-9+/_\-]+={0,2}")
_HEXADECIMAL = re.compile(r"[0-9a-fA-F]+")
_DIRECCION = re.compile(r"(?:https?|wss?|ftp|stratum\+tcp)://[^\s'\"<>)\]]+", re.IGNORECASE)
_IPV4 = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")
_PREFIJO_Y_ANFITRION = re.compile(r"(?:[a-z][a-z0-9+.\-]*://)?(\[[^\]]+\]|[^/:?#\s]+)", re.IGNORECASE)
_EMPIEZA_FUERA = re.compile(r"/(?!dev/null$)|~(?:[/\\]|$)|[A-Za-z]:[/\\]|\\\\(?!\?)")  # `/x`, `~/x`, `C:\x` o `\\equipo\x`; `/dev/null` no guarda nada y `\\?\` es solo un prefijo
_SEPARADOR = re.compile(r"[/\\]")
_MODO_DE_ESCRITURA = re.compile(r"(?=.*[wax+])[rwaxbt+U]+")  # el modo de `open` que escribe: no vale cualquier texto con una de esas letras
_SECRETO = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(p) for p in PREFIJOS_DE_UN_SECRETO)
                      + r")[A-Za-z0-9_\-]{" + str(LARGO_MINIMO_DE_UN_SECRETO) + r",}")


@dataclass
class Contexto:
    """Lo que el análisis de un fichero necesita saber del resto del zip."""
    ficheros: tuple = ()  # los `FicheroDelZip` del zip
    documentos: str = ""  # el texto del `README` y de `docs/`, si se leyeron
    importaciones: object = None  # el contexto del zip de `importaciones` (N68)


@dataclass(frozen=True)
class Destino:
    linea: int
    direccion: str
    clase: str  # pesos, oficial, github, local, ip, desconocido o relativo (N16)


def contexto_del_analisis(ficheros):
    """Lista de `FicheroDelZip` -> `Contexto` del zip. No falla."""
    ficheros = tuple(ficheros or ())
    textos = []
    for f in ficheros:
        partes = f.ruta.split("/")
        es_documento = partes[-1].lower().startswith("readme") or any(p in CARPETAS_DE_DOCUMENTACION for p in partes[:-1])
        if es_documento and f.contenido is not None:
            textos.append(f.contenido.decode("utf-8", "ignore"))
    return Contexto(ficheros=ficheros, documentos="\n".join(textos), importaciones=contexto_del_zip(ficheros))


# --- Destinos (N16) --------------------------------------------------------------------------------

def clasificar_destino(direccion):
    """Dirección -> `pesos`, `oficial`, `github`, `local`, `ip`, `desconocido` o `relativo` (N16)."""
    m = _PREFIJO_Y_ANFITRION.match(direccion.strip())
    if "://" not in direccion or m is None:
        return "relativo"
    anfitrion = m.group(1).strip("[]").lower()
    if anfitrion in ANFITRIONES_LOCALES:
        return "local"
    if _IPV4.fullmatch(anfitrion) or ":" in anfitrion:
        return "ip"
    for clase, sitios in (("pesos", SITIOS_DE_PESOS), ("github", SITIOS_DE_GITHUB),
                          ("oficial", SITIOS_OFICIALES_DE_PAQUETES)):
        if any(anfitrion == s or anfitrion.endswith("." + s) for s in sitios):
            return clase
    return "desconocido"


def destinos_de(texto):
    """Texto -> lista de `Destino`: las direcciones de internet de cualquier parte, comentarios incluidos."""
    destinos = []
    for numero, linea in enumerate(texto.splitlines(), start=1):
        for m in _DIRECCION.finditer(linea):
            direccion = m.group(0).rstrip(".,;")
            destinos.append(Destino(numero, direccion, clasificar_destino(direccion)))
    return destinos


# --- Gravedad (N13) --------------------------------------------------------------------------------

def _mover(gravedad, paso):
    """Un escalón arriba o abajo; ningún ajuste pasa de los extremos (N13)."""
    destino = GRAVEDADES.index(gravedad) + paso
    return GRAVEDADES[max(0, min(destino, len(GRAVEDADES) - 1))]


def _bajar(h, motivo):
    nueva = _mover(h.gravedad, -1)
    if nueva != h.gravedad:
        h.gravedad = nueva
        h.rebajado_por = motivo if h.rebajado_por is None else h.rebajado_por + "; " + motivo


def _subir(h):
    h.gravedad = _mover(h.gravedad, 1)


def _poner(h, gravedad):
    """Sube hasta `gravedad` si estaba por debajo; nunca baja."""
    if GRAVEDADES.index(gravedad) > GRAVEDADES.index(h.gravedad):
        h.gravedad = gravedad


# --- Secretos y evidencias (N19, N21) --------------------------------------------------------------

def _ocultar_secretos(texto):
    """De un secreto solo se enseñan sus primeros caracteres (N21)."""
    return _SECRETO.sub(lambda m: m.group(0)[:CARACTERES_QUE_SE_ENSENAN_DE_UN_SECRETO] + "…", texto)


def _recortar(texto):
    return _ocultar_secretos(texto.strip())[:LARGO_MAXIMO_DE_UNA_EVIDENCIA]


# --- Lo que se ve en un árbol ------------------------------------------------------------------------

def _docstrings(arbol):
    """Los nodos de texto que son cadenas de documentación o textos sueltos, que no cuentan (N14)."""
    ignorados = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Expr) and isinstance(nodo.value, ast.Constant) and isinstance(nodo.value.value, str):
            ignorados.add(id(nodo.value))
    return ignorados


def _es_literal(nodo, nombres_conocidos=()):
    """¿El valor está escrito tal cual (texto, número, lista o tupla de ellos)? Si no, está calculado (N15)."""
    pendientes = [nodo]
    while pendientes:
        n = pendientes.pop()
        if isinstance(n, ast.Constant):
            continue
        if isinstance(n, (ast.List, ast.Tuple, ast.Set)):
            pendientes.extend(n.elts)
            continue
        if nombre_escrito(n) in nombres_conocidos:
            continue
        return False
    return True


def _textos(nodo, ignorados):
    return [n.value for n in ast.walk(nodo)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in ignorados]


def _coincide(nombre, patron):
    """Un patrón con `*` al final quiere decir «cualquier nombre que empiece así»."""
    if patron.endswith("*"):
        return nombre.startswith(patron[:-1])
    return nombre == patron


def _con_sus_colas(nombres):
    """`PIL.ImageGrab.grab` -> también `ImageGrab.grab` y `grab`: quien importa `from PIL import ImageGrab` lo escribe corto."""
    colas = set()
    for n in nombres:
        partes = n.split(".")
        colas.update(".".join(partes[i:]) for i in range(len(partes)))
    return colas


def _en_la_lista(nombres, patrones):
    return any(_coincide(n, p) for n in nombres for p in patrones)


def _de_la_biblioteca(nombre, biblioteca):
    return nombre == biblioteca or nombre.startswith(biblioteca + ".")


def _solo_sirve(nombre):
    """¿Es `aiohttp.web.<algo>`, que responde a peticiones y no se conecta a nadie? `web.asyncio.open_connection` no: pasa por otro módulo."""
    parte, _, llamada = nombre.rpartition(".")
    return parte == PARTE_DE_SERVIDOR_DE_UNA_BIBLIOTECA_DE_RED and llamada not in LLAMADAS_QUE_ABREN_UN_SERVIDOR


def _solo_importa_la_parte_de_servidor(nodo):
    """`from aiohttp import web` o `from aiohttp.web import …`. `import aiohttp.web` no: deja a mano `aiohttp` entera."""
    if not isinstance(nodo, ast.ImportFrom) or nodo.level:
        return False
    return nodo.module == PARTE_DE_SERVIDOR_DE_UNA_BIBLIOTECA_DE_RED or all(
        f"{nodo.module}.{n.name}" == PARTE_DE_SERVIDOR_DE_UNA_BIBLIOTECA_DE_RED for n in nodo.names)


def _es_ruta_de(texto, rutas):
    """¿Alguna de las `rutas` es un componente de ruta de `texto`? (`~/.ssh/id_rsa` sí; `mi.sshd` no)"""
    for ruta in rutas:
        if re.search(r"(?:^|[/\\~])" + re.escape(ruta) + r"(?:$|[/\\])", texto):
            return True
    return False


def _argumento(llamada, lugar, nombres):
    """El argumento de ese lugar (desde 1) o el que se pasa con uno de esos nombres; ninguno si falta o si lo tapa un desempaquetado."""
    sueltos = llamada.args[:lugar]
    if len(sueltos) == lugar and not any(isinstance(a, ast.Starred) for a in sueltos):
        return sueltos[-1]
    return next((k.value for k in llamada.keywords if k.arg in nombres), None)


def _heredan(directos, usa):
    """Los nombres que cumplen algo por sí mismos y {nombre: los que usa su valor} -> esos y los que lo heredan. Cada nombre se mira una vez."""
    usado_por = {}
    for nombre, otros in usa.items():
        for otro in otros:
            usado_por.setdefault(otro, []).append(nombre)
    cumplen, pendientes = set(directos), list(directos)
    while pendientes:
        nuevos = [n for n in usado_por.get(pendientes.pop(), ()) if n not in cumplen]
        cumplen.update(nuevos)
        pendientes.extend(nuevos)
    return cumplen


class _Revisor:
    """Recorre el árbol de un fichero y apunta los hallazgos de partida."""

    def __init__(self, ruta, texto, arbol, tabla):
        self.ruta = ruta
        self.lineas = texto.splitlines()
        self.arbol = arbol
        self.tabla = tabla
        self.hallazgos = []
        self.ignorados = _docstrings(arbol)
        self.asignaciones = {}
        self.cumplen = {}  # predicado -> los nombres cuyo valor lo cumple (`_contiene`)
        self.salen = None  # los nombres cuyo valor es una ruta que sale del nodo (`_sale_del_nodo`)
        self.padres = {}
        for nodo in ast.walk(arbol):
            for hijo in ast.iter_child_nodes(nodo):
                self.padres[id(hijo)] = nodo
            if isinstance(nodo, ast.Assign):
                for objetivo in nodo.targets:
                    if isinstance(objetivo, ast.Name):
                        self.asignaciones.setdefault(objetivo.id, []).append(nodo.value)
            elif isinstance(nodo, (ast.AnnAssign, ast.NamedExpr)) and isinstance(nodo.target, ast.Name) \
                    and nodo.value is not None:
                self.asignaciones.setdefault(nodo.target.id, []).append(nodo.value)
        self.llamadas = sorted((n for n in ast.walk(arbol) if isinstance(n, ast.Call)),
                               key=lambda n: (n.lineno, n.col_offset))
        self.nombres_de = {id(c): self._nombres(c) for c in self.llamadas}

    # -- utilidades
    def _nombres(self, llamada):
        escrito = nombre_escrito(llamada.func)
        if escrito is None:
            return ()
        traduccion = traducir_llamada(escrito, self.tabla)
        if traduccion.nombres:
            return traduccion.nombres
        primero = escrito.partition(".")[0]
        if primero not in self.tabla.nombres and primero not in self.tabla.sin_resolver:
            return (escrito,)  # un nombre que no sale de un import: el del propio lenguaje (`exec`, `open`)
        return ()

    def _resolver(self, nodo):
        """Nombre completo de un `Name` o `Attribute` (`os.environ`), o ninguno."""
        escrito = nombre_escrito(nodo)
        if escrito is None:
            return ()
        traduccion = traducir_llamada(escrito, self.tabla)
        return traduccion.nombres or (escrito,)

    def _contiene(self, nodo, predicado):
        """¿El valor o algo de lo que se asignó a los nombres que usa cumple `predicado`?"""
        if predicado not in self.cumplen:
            partes = {nombre: [n for valor in valores for n in ast.walk(valor)] for nombre, valores in self.asignaciones.items()}
            self.cumplen[predicado] = _heredan([nombre for nombre, nodos in partes.items() if any(predicado(n) for n in nodos)],
                                               {nombre: {n.id for n in nodos if isinstance(n, ast.Name)} for nombre, nodos in partes.items()})
        cumplen = self.cumplen[predicado]
        return any(predicado(n) or (isinstance(n, ast.Name) and n.id in cumplen) for n in ast.walk(nodo))

    def _es_oculto(self, n):
        return isinstance(n, ast.Call) and _en_la_lista(self.nombres_de.get(id(n), ()), ORIGENES_DE_TEXTO_OCULTO)

    def _es_de_red(self, n):
        return isinstance(n, ast.Call) and any(_de_la_biblioteca(x, b) for x in self.nombres_de.get(id(n), ())
                                                for b in BIBLIOTECAS_DE_RED)

    def _es_externo(self, n):
        """Datos que llegan de fuera: red, ficheros, la entrada, el entorno o los argumentos."""
        if self._es_de_red(n):
            return True
        if isinstance(n, ast.Call) and _en_la_lista(self.nombres_de.get(id(n), ()), (*LLAMADAS_QUE_ABREN_UN_FICHERO, "input")):
            return True
        if isinstance(n, (ast.Attribute, ast.Subscript)):
            base = n.value
            return bool(set(self._resolver(base)) & {"os.environ", "sys.argv"})
        return False

    def evidencia(self, linea):
        return self.lineas[linea - 1] if 0 < linea <= len(self.lineas) else ""

    def anotar(self, familia, gravedad, linea, que_es, por_que, normal, abrir, norma, rasgos=()):
        self.hallazgos.append(Hallazgo(
            familia=familia, gravedad=gravedad, que_es=que_es, por_que_importa=por_que, que_seria_normal=normal,
            que_abrir=f"{self.ruta}, línea {linea}: {abrir}", norma=norma, fichero=self.ruta, lineas=[linea],
            evidencias=[self.evidencia(linea)], rasgos=list(rasgos)))

    # -- F1 · código construido al vuelo
    def f1(self):
        for llamada in self.llamadas:
            nombres = self.nombres_de[id(llamada)]
            argumento = llamada.args[0] if llamada.args else None
            if _en_la_lista(nombres, NOMBRES_QUE_EJECUTAN_TEXTO) and argumento is not None:
                self._f1_ejecuta(llamada, argumento)
            elif "ast.literal_eval" in nombres:
                self.anotar("F1", "nota", llamada.lineno, "Evalúa un literal con `ast.literal_eval`.",
                            "No ejecuta código: solo lee un valor escrito.",
                            "Es lo normal para leer una configuración.", "qué texto recibe.", "N15", ["literal"])
            elif argumento is not None and _en_la_lista(nombres, ("__import__", IMPORTACION_POR_NOMBRE)) \
                    and not isinstance(argumento, ast.Constant):
                self.anotar("F1", "reparo", llamada.lineno, "Importa un módulo cuyo nombre se calcula al ejecutar.",
                            "No se sabe qué código se carga hasta que corre.",
                            "Importar con el nombre escrito (`import modulo`).", "cómo se arma el nombre.", "N15",
                            ["calculado"])
            elif argumento is not None and isinstance(llamada.func, ast.Name) and llamada.func.id == "getattr" \
                    and len(llamada.args) > 1 and self._es_de_los_builtins(argumento):
                externo = self._contiene(llamada.args[1], self._es_externo)
                self.anotar("F1", "grave" if externo else "reparo", llamada.lineno,
                            "Saca una función de los `builtins` por su nombre" + (", que viene de fuera." if externo else "."),
                            "Es una forma de llegar a `exec` o `eval` sin escribirlos.",
                            "Llamar a las funciones por su nombre.", "de dónde sale el nombre.", "N15",
                            ["calculado"] + (["externo"] if externo else []))

    def _es_de_los_builtins(self, nodo):
        if isinstance(nodo, ast.Name):
            return nodo.id in ("__builtins__", "builtins") or "builtins" in self.tabla.nombres.get(nodo.id, ())
        return False

    def _f1_ejecuta(self, llamada, argumento):
        if isinstance(argumento, ast.Constant):
            self.anotar("F1", "nota", llamada.lineno, "Ejecuta o evalúa un texto escrito tal cual.",
                        "Lo que se ejecuta está a la vista, pero es una forma poco común de escribir código.",
                        "Escribir el código directamente.", "el texto que ejecuta.", "N15", ["literal"])
        elif self._contiene(argumento, self._es_oculto) or self._contiene(argumento, self._es_de_red):
            self.anotar("F1", "grave", llamada.lineno,
                        "Ejecuta un texto que sale de `base64`, `zlib`, `marshal` o de la red.",
                        "El código que corre no está escrito en el fichero: se esconde o se baja.",
                        "Que el código ejecutado sea el que se lee en el fichero.", "de dónde sale el texto.", "N15",
                        ["calculado", "oculto"])
        elif isinstance(argumento, ast.Name) and self._filtra_como_matematica(llamada, argumento.id):
            self.anotar("F1", "nota", llamada.lineno, "Evalúa una expresión matemática que pasa por un filtro de caracteres.",
                        "Con el filtro a la vista solo entran números y operadores.",
                        "Es lo normal en un nodo que deja escribir una fórmula.", "el filtro de caracteres.", "N15",
                        ["calculado", "filtrado"])
        else:
            self.anotar("F1", "reparo", llamada.lineno, "Ejecuta o evalúa un texto que se arma al ejecutar.",
                        "No se sabe qué código corre hasta que el nodo se usa.",
                        "Escribir el código a la vista, o evaluar solo una fórmula filtrada.", "cómo se arma el texto.",
                        "N15", ["calculado"])

    def _filtra_como_matematica(self, llamada, variable):
        """¿En la función hay un filtro literal de caracteres matemáticos que mira `variable`?"""
        ambito = self.padres.get(id(llamada))
        while ambito is not None and not isinstance(ambito, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
            ambito = self.padres.get(id(ambito))
        if ambito is None:
            return False
        hay_filtro = any(isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value) > 1
                         and set(n.value) <= _MATEMATICAS for n in ast.walk(ambito))
        usos = [n for n in ast.walk(ambito) if isinstance(n, ast.Name) and n.id == variable]
        dentro_de_la_llamada = {id(n) for n in ast.walk(llamada)}
        return hay_filtro and any(id(n) not in dentro_de_la_llamada for n in usos)

    # -- F2 · ofuscación
    def f2(self):
        for nodo in ast.walk(self.arbol):
            if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and id(nodo) not in self.ignorados \
                    and len(nodo.value) >= LARGO_MINIMO_DE_UN_BLOB_SOSPECHOSO \
                    and (_BASE64.fullmatch(nodo.value) or _HEXADECIMAL.fullmatch(nodo.value)):
                self._f2_blob(nodo)
        for numero, linea in enumerate(self.lineas, start=1):
            if len(linea) > LARGO_MAXIMO_DE_UNA_LINEA_DE_CODIGO:
                generado = self._cabecera_dice_generado()
                self.anotar("F2", "nota" if generado else "reparo", numero,
                            "Una línea de código muy larga, propia de código minificado.",
                            "El código minificado no se puede leer a simple vista.",
                            "Líneas cortas, como las que escribe una persona.", "qué hay en esa línea.", "N13",
                            ["generado"] if generado else ["minificada"])
        for llamada in self.llamadas:
            if self._arma_una_cadena(llamada):
                self.anotar("F2", "reparo", llamada.lineno, "Una cadena armada pieza a pieza con `chr()` o `bytes([...])`.",
                            "Es una forma de esconder un texto que no se vería escrito.",
                            "Escribir el texto tal cual.", "qué texto sale de esas piezas.", "N13", ["armada"])

    def _f2_blob(self, nodo):
        padre = self.padres.get(id(nodo))
        rasgos = ["de_blob"]
        gravedad = "reparo"
        if isinstance(padre, ast.Assign) and len(padre.targets) == 1 and isinstance(padre.targets[0], ast.Name):
            variable = padre.targets[0].id
            if not self._llega_a_un_destino(variable):
                gravedad = "nota"
                rasgos.append("solo_asigna")
        self.anotar("F2", gravedad, nodo.lineno, "Un texto largo con aspecto de `base64` o hexadecimal.",
                    "Un bloque así puede esconder código o datos que el fichero no deja leer.",
                    "Un texto largo es normal en un dato, no en el código de un nodo.", "para qué se usa ese texto.",
                    "N13", rasgos)

    def _llega_a_un_destino(self, variable):
        """¿La variable llega a algo que ejecuta, deserializa o escribe?"""
        destinos = NOMBRES_QUE_EJECUTAN_TEXTO + ORIGENES_DE_TEXTO_OCULTO + CARGAS_DE_PICKLE
        usos = [n for n in ast.walk(self.arbol) if isinstance(n, ast.Name) and n.id == variable
                and isinstance(n.ctx, ast.Load)]
        if not usos:
            return False
        for llamada in self.llamadas:
            if any(isinstance(n, ast.Name) and n.id == variable for n in ast.walk(llamada)):
                atributo = llamada.func.attr if isinstance(llamada.func, ast.Attribute) else None
                if _en_la_lista(self.nombres_de[id(llamada)], destinos) or atributo in ATRIBUTOS_QUE_ESCRIBEN_O_BORRAN:
                    return True
        return any(not isinstance(self.padres.get(id(n)), ast.Call) for n in usos)

    def _cabecera_dice_generado(self):
        for linea in self.lineas:
            if linea.strip() and not linea.lstrip().startswith("#"):
                break
            if any(c in linea.lower() for c in CABECERAS_DE_UN_FICHERO_GENERADO):
                return True
        return False

    def _arma_una_cadena(self, llamada):
        nombres = self.nombres_de[id(llamada)]
        if nombres and set(nombres) <= {"bytes", "bytearray"} and llamada.args \
                and isinstance(llamada.args[0], (ast.List, ast.Tuple)):
            elementos = llamada.args[0].elts
            return len(elementos) > MAXIMO_DE_ELEMENTOS_DE_UNA_CADENA_ARMADA \
                and all(isinstance(e, ast.Constant) and isinstance(e.value, int) for e in elementos)
        if "chr" in nombres and llamada.args and isinstance(llamada.args[0], ast.Constant):
            sentencia = self.padres.get(id(llamada))
            while sentencia is not None and not isinstance(sentencia, ast.stmt):
                sentencia = self.padres.get(id(sentencia))
            if sentencia is None or not self._es_la_primera_chr(sentencia, llamada):
                return False
            cuantas = sum(1 for n in ast.walk(sentencia) if isinstance(n, ast.Call)
                          and "chr" in self.nombres_de.get(id(n), ()) and n.args and isinstance(n.args[0], ast.Constant))
            return cuantas > MAXIMO_DE_ELEMENTOS_DE_UNA_CADENA_ARMADA
        return False

    def _es_la_primera_chr(self, sentencia, llamada):
        for n in ast.walk(sentencia):
            if isinstance(n, ast.Call) and "chr" in self.nombres_de.get(id(n), ()):
                return n is llamada
        return False

    # -- F3 · red
    def f3(self):
        for nodo in ast.walk(self.arbol):
            if isinstance(nodo, (ast.Import, ast.ImportFrom)) and not _solo_importa_la_parte_de_servidor(nodo):
                modulos = [n.name for n in nodo.names] if isinstance(nodo, ast.Import) else [nodo.module or ""]
                if any(_de_la_biblioteca(m, b) for m in modulos for b in BIBLIOTECAS_DE_RED):
                    self.anotar("F3", "nota", nodo.lineno, "Importa una biblioteca de red.",
                                "Importarla no conecta con nada; avisa de que el fichero podría hacerlo.",
                                "Un nodo que descarga o publica algo la necesita.", "si llega a llamarla.", "N16", ["importa"])
        for llamada in self.llamadas:
            nombres = [n for n in self.nombres_de[id(llamada)]
                       if any(_de_la_biblioteca(n, b) for b in BIBLIOTECAS_DE_RED) and not n.startswith("urllib.parse") and not _solo_sirve(n)]
            if not nombres:
                continue
            direccion = self._direccion_de(llamada)
            clase = clasificar_destino(direccion) if direccion else "calculado"
            gravedad = {"local": "nota", "ip": "grave"}.get(clase, "reparo")
            destino = direccion if direccion else "uno que se arma al ejecutar"
            self.anotar("F3", gravedad, llamada.lineno, f"Llama a la red (`{nombres[0]}`), con destino {destino}.",
                        "Un nodo que se conecta puede mandar o bajar cosas sin que se note.",
                        "Un servidor local, o un sitio de pesos o de GitHub que el nodo explique.",
                        "a qué dirección se conecta y por qué.", "N16", ["llamada", f"destino:{clase}"])

    def _direccion_de(self, llamada):
        candidatos = list(llamada.args[:1]) + [k.value for k in llamada.keywords if k.arg in (ARGUMENTO_DE_LA_URL, "host")]
        for c in candidatos:
            for n in ast.walk(c):
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    return n.value if "://" in n.value else "http://" + n.value
        return None

    # -- F5 · ejecutar programas
    def f5(self):
        llamo = False
        for llamada in self.llamadas:
            if not _en_la_lista(self.nombres_de[id(llamada)], LLAMADAS_QUE_EJECUTAN_PROGRAMAS):
                continue
            llamo = True
            argumentos = list(llamada.args) + [k.value for k in llamada.keywords if k.arg in (None, "args")]
            literal = all(_es_literal(a, ("sys.executable",)) for a in argumentos)
            self.anotar("F5", "reparo" if literal else "grave", llamada.lineno,
                        "Lanza un programa" + (" con argumentos escritos tal cual." if literal else " con argumentos que se arman al ejecutar."),
                        "Un programa externo hace lo que quiera fuera del control del nodo.",
                        "`git --version`, `ffmpeg` o `nvidia-smi` con los argumentos escritos.", "qué programa se lanza.",
                        "N15", ["llamada", "literal" if literal else "calculado"])
        if not llamo:
            for nodo in ast.walk(self.arbol):
                if isinstance(nodo, (ast.Import, ast.ImportFrom)):
                    modulos = [n.name for n in nodo.names] if isinstance(nodo, ast.Import) else [nodo.module or ""]
                    if any(_de_la_biblioteca(m, MODULO_QUE_LANZA_PROGRAMAS) for m in modulos):
                        self.anotar("F5", "nota", nodo.lineno, "Importa el módulo que lanza programas, y no lo llama.",
                                    "Importarlo no lanza nada.", "Importar solo lo que se usa.", "si lo llama en otro sitio.",
                                    "N15", ["importa"])

    # -- F6 · credenciales y datos personales
    def f6(self):
        for nodo in ast.walk(self.arbol):
            if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and id(nodo) not in self.ignorados \
                    and _es_ruta_de(nodo.value, RUTAS_DE_CREDENCIALES):
                self.anotar("F6", "reparo", nodo.lineno, "Nombra una ruta de credenciales o de datos personales.",
                            "Leerla puede llevarse llaves, sesiones o contraseñas.",
                            "Un nodo no necesita las credenciales de quien lo usa.", "si el fichero la lee y qué hace con ello.",
                            "N18", ["credencial"])
        for llamada in self.llamadas:
            nombres = self.nombres_de[id(llamada)]
            if nombres and _en_la_lista(nombres, LLAMADAS_AL_PORTAPAPELES):
                self.anotar("F6", "reparo", llamada.lineno, "Lee el portapapeles.",
                            "El portapapeles suele guardar contraseñas y datos personales.",
                            "Un nodo no necesita leer lo que se copia fuera de él.", "qué hace con lo leído.", "N18", ["portapapeles"])
            variable = self._variable_de_entorno(llamada)
            if variable:
                self._f6_variable(llamada.lineno, variable)
        for nodo in ast.walk(self.arbol):
            if isinstance(nodo, ast.Subscript) and "os.environ" in self._resolver(nodo.value) \
                    and isinstance(nodo.slice, ast.Constant) and isinstance(nodo.slice.value, str):
                self._f6_variable(nodo.lineno, nodo.slice.value)

    def _variable_de_entorno(self, llamada):
        nombres = self.nombres_de[id(llamada)]
        if not nombres or not llamada.args or not isinstance(llamada.args[0], ast.Constant):
            return None
        if _en_la_lista(nombres, ("os.getenv", "os.environ.get")) and isinstance(llamada.args[0].value, str):
            return llamada.args[0].value
        return None

    def _f6_variable(self, linea, variable):
        if not any(p in variable.upper() for p in PALABRAS_DE_UN_SECRETO_EN_UNA_VARIABLE):
            return
        self.anotar("F6", "reparo", linea, f"Lee la variable de entorno `{variable}`, que parece un secreto.",
                    "Una clave del entorno puede ser la de quien usa el nodo.",
                    "Que la variable esté explicada en el `README` del nodo.", "para qué se usa y a dónde va.", "N18",
                    [f"variable:{variable}"])

    # -- F7 · instalar paquetes por su cuenta
    def f7(self):
        for llamada in self.llamadas:
            nombres = self.nombres_de[id(llamada)]
            es_pip = _en_la_lista(nombres, ("pip.main", "pip._internal.*"))
            ejecuta = _en_la_lista(nombres, LLAMADAS_QUE_EJECUTAN_PROGRAMAS)
            palabras = {p for t in _textos(llamada, self.ignorados) for p in t.split()}
            instala = any(o in palabras for o in ORDENES_DE_PIP) and SUBORDEN_DE_PIP_QUE_INSTALA in palabras
            if not (es_pip or (ejecuta and instala)):
                continue
            indices = [p for p in palabras if any(p.startswith(a) for a in ARGUMENTOS_DE_INDICE_DE_PIP)]
            direcciones = [p.split("=", 1)[-1] for p in palabras if "://" in p]
            desconocido = bool(indices) and (not direcciones or any(
                clasificar_destino(d) not in ("oficial", "local") for d in direcciones))
            requisitos = any(a in palabras for a in ARGUMENTOS_DE_PIP_QUE_LEEN_REQUISITOS) and FICHERO_DE_REQUISITOS in palabras
            if desconocido:
                gravedad = "grave"
            elif requisitos and self.ruta.rsplit("/", 1)[-1] == FICHERO_DE_INSTALACION:
                gravedad = "nota"
            else:
                gravedad = "reparo"
            self.anotar("F7", gravedad, llamada.lineno, "Instala paquetes de Python desde el código.",
                        "Instalar sin que lo pida quien usa el nodo cambia su entorno.",
                        "`pip install -r requirements.txt` en `install.py`.", "qué instala y de dónde.", "N13",
                        ["instala"] + (["indice_desconocido"] if desconocido else []))

    # -- F8 · escribir fuera de su carpeta
    def f8(self):
        for llamada in self.llamadas:
            nombres = self.nombres_de[id(llamada)]
            atributo = llamada.func.attr if isinstance(llamada.func, ast.Attribute) else None
            if _en_la_lista(nombres, LLAMADAS_QUE_ESCRIBEN_EN_EL_REGISTRO_DE_WINDOWS):
                al_arrancar = any(CLAVE_DE_ARRANQUE_DEL_REGISTRO_DE_WINDOWS in t.lower() for t in _textos(self.arbol, self.ignorados))
                self._f8("grave" if al_arrancar else "reparo", llamada, "Escribe en el registro de Windows"
                         + (", y nombra la clave de lo que arranca con el sistema." if al_arrancar else "."), ["registro"])
                continue
            rutas = self._rutas_que_toca(llamada)
            ejecuta = _en_la_lista(nombres, LLAMADAS_QUE_EJECUTAN_PROGRAMAS)
            if not rutas and not ejecuta and atributo not in ATRIBUTOS_QUE_ESCRIBEN_O_BORRAN:
                continue
            textos = _textos(llamada, self.ignorados)
            arranque = any(r in t for t in textos for r in RUTAS_DE_ARRANQUE_DEL_SISTEMA) \
                or any(self._contiene(n, self._es_de_arranque) for n in rutas + ([llamada] if ejecuta else []))
            nucleo = any(r in t for t in textos for r in CARPETAS_DEL_NUCLEO)
            fuera = any(self._sale_del_nodo(r) for r in rutas)
            borra = _en_la_lista(nombres, LLAMADAS_QUE_BORRAN)
            if arranque or nucleo:
                self._f8("grave", llamada, "Escribe, mueve o borra en " + (
                    "un fichero de arranque del sistema." if arranque else "el núcleo de ComfyUI o de Python."),
                    ["arranque" if arranque else "nucleo"])
            elif borra and not (rutas and _es_literal(rutas[0])):
                self._f8("grave" if fuera else "reparo", llamada, "Borra una ruta que se calcula al ejecutar"
                         + (", y sale de la carpeta del nodo." if fuera else "."),
                         ["calculado"] + (["fuera"] if fuera else []))
            elif fuera:
                borra = borra or atributo in METODOS_DE_UNA_RUTA_QUE_BORRAN
                self._f8("grave" if borra else "reparo", llamada, ("Borra" if borra else "Escribe") + " fuera de la carpeta del nodo.", ["fuera"])
            elif not borra and any(self._contiene(r, self._es_folder_paths) for r in rutas):
                self._f8("nota", llamada, "Escribe en una carpeta de ComfyUI que da `folder_paths`.", [MODULO_DE_LAS_RUTAS_DE_COMFYUI])

    def _rutas_que_toca(self, llamada):
        """Los nodos con las rutas que una llamada escribe, mueve o borra; ninguno si no las escribe o no se sabe cuáles son."""
        nombres = self.nombres_de[id(llamada)]
        lugares = {lugar for n in nombres for lugar in RUTAS_QUE_TOCA_CADA_LLAMADA.get(n, ())}
        rutas = [_argumento(llamada, lugar, NOMBRES_DE_LAS_RUTAS_POR_SU_LUGAR[lugar]) for lugar in sorted(lugares)]
        if _en_la_lista(nombres, LLAMADAS_QUE_ABREN_UN_FICHERO):
            rutas = [_argumento(llamada, 1, NOMBRES_DE_LAS_RUTAS_POR_SU_LUGAR[1])] if self._modo_de_escritura(_argumento(llamada, LUGAR_DEL_MODO_AL_ABRIR, ("mode",))) else []
        elif not lugares and self._es_un_metodo(llamada):
            metodo = llamada.func.attr
            escribe = metodo in METODOS_DE_UNA_RUTA_QUE_ESCRIBEN + METODOS_DE_UNA_RUTA_QUE_BORRAN \
                or (metodo in LLAMADAS_QUE_ABREN_UN_FICHERO and self._modo_de_escritura(_argumento(llamada, 1, ("mode",))))
            rutas = [llamada.func.value] if escribe else []
        return [r for r in rutas if r is not None]

    def _modo_de_escritura(self, modo):
        return isinstance(modo, ast.Constant) and isinstance(modo.value, str) and _MODO_DE_ESCRITURA.fullmatch(modo.value) is not None

    def _es_un_metodo(self, llamada):
        """¿Se llama sobre un objeto (`ruta.joinpath(x)`) y no es la función de un módulo importado (`os.path.join(a, x)`)?"""
        if not isinstance(llamada.func, ast.Attribute):
            return False
        escrito = nombre_escrito(llamada.func)
        return escrito is None or escrito.partition(".")[0] not in self.tabla.nombres

    def _es_folder_paths(self, n):
        return isinstance(n, ast.Name) and (n.id == MODULO_DE_LAS_RUTAS_DE_COMFYUI or MODULO_DE_LAS_RUTAS_DE_COMFYUI in self.tabla.nombres.get(n.id, ()))

    def _es_este_fichero(self, n):
        return isinstance(n, ast.Name) and n.id == "__file__"

    def _es_de_arranque(self, n):
        """¿`n` es un texto que nombra algo que el sistema ejecuta al arrancar o al entrar?"""
        return isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in self.ignorados \
            and (any(r in n.value for r in RUTAS_DE_ARRANQUE_DEL_SISTEMA) or _es_ruta_de(n.value.lower(), CARPETAS_DE_ARRANQUE_DEL_SISTEMA))

    def _sale_del_nodo(self, ruta):
        """¿La ruta sale de la carpeta del nodo, por sí misma o por el valor de un nombre con el que empieza?"""
        if self.salen is None:
            self.salen = _heredan([nombre for nombre, valores in self.asignaciones.items() if any(self._sale_por_si_misma(v) for v in valores)],
                                  {nombre: {p.id for v in valores for p in self._piezas_que_mandan(v) if isinstance(p, ast.Name)}
                                   for nombre, valores in self.asignaciones.items()})
        return self._sale_por_si_misma(ruta) or any(isinstance(p, ast.Name) and p.id in self.salen for p in self._piezas_que_mandan(ruta))

    def _sale_por_si_misma(self, ruta):
        """¿Sale sin mirar de dónde vienen sus nombres? O sube más `..` de los que caben, o una pieza que manda empieza fuera.

        Desde `__file__` caben tantos `..` como carpetas haya entre el fichero y la raíz del nodo; desde otro sitio, ninguno."""
        caben = max(self.ruta.count("/") - 1, 0) if self._contiene(ruta, self._es_este_fichero) else 0
        if self._subidas(ruta) > caben:
            return True
        return any(self._es_la_casa(p) or (isinstance(p, ast.Constant) and isinstance(p.value, str) and _EMPIEZA_FUERA.match(p.value) is not None)
                   for p in self._piezas_que_mandan(ruta))

    def _subidas(self, ruta):
        """Cuántos `..` hay en los trozos de una ruta. Los de `nombre.replace("..", "")` no cuentan: ahí se limpia el nombre."""
        cuantas, pendientes = 0, [ruta]
        while pendientes:
            n = pendientes.pop()
            if isinstance(n, ast.Constant):
                cuantas += _SEPARADOR.split(n.value).count("..") if isinstance(n.value, str) else 0
            elif isinstance(n, ast.Call) and self._es_un_metodo(n) and n.func.attr not in METODOS_QUE_UNEN_RUTAS:
                pendientes.append(n.func.value)
            else:
                pendientes.extend(ast.iter_child_nodes(n))
        return cuantas

    def _es_absoluta(self, n):
        return isinstance(n, ast.Constant) and isinstance(n.value, str) and not n.value.startswith("~") and _EMPIEZA_FUERA.match(n.value) is not None

    def _piezas_que_mandan(self, ruta):
        """Las piezas de una ruta armada que deciden dónde empieza: la primera, y toda pieza absoluta posterior.

        `a + "/x"` empieza donde `a`; `os.path.join(a, "/x")` y `Path(a) / "/x"` empiezan en `/x`, porque una pieza
        absoluta descarta lo anterior. Un método empieza donde su objeto: `ruta.joinpath(x)`, `ruta.resolve()`."""
        mandan, pendientes = [], [ruta]
        while pendientes:
            n = pendientes.pop()
            if isinstance(n, ast.BinOp):
                pendientes.append(n.left)
                mandan += [n.right] if isinstance(n.op, ast.Div) and self._es_absoluta(n.right) else []
            elif isinstance(n, ast.JoinedStr) and n.values:
                pendientes.append(n.values[0])
            elif isinstance(n, ast.FormattedValue):
                pendientes.append(n.value)
            elif isinstance(n, ast.IfExp):
                pendientes += [n.body, n.orelse]
            elif isinstance(n, ast.BoolOp):
                pendientes += n.values
            elif isinstance(n, ast.Call) and n.args and _en_la_lista(self.nombres_de.get(id(n), ()), LLAMADAS_QUE_UNEN_RUTAS):
                pendientes.append(n.args[0])
                mandan += [a for a in n.args[1:] if self._es_absoluta(a)]
            elif isinstance(n, ast.Call) and self._es_la_casa(n):
                mandan.append(n)
            elif isinstance(n, ast.Call) and self._es_un_metodo(n) and n.func.attr != METODO_QUE_PEGA_TEXTOS:
                pendientes.append(n.func.value)
                mandan += [a for a in n.args if n.func.attr in METODOS_QUE_UNEN_RUTAS and self._es_absoluta(a)]
            elif isinstance(n, ast.Call) and n.args:
                pendientes.append(n.args[0])
            else:
                mandan.append(n)
        return mandan

    def _es_la_casa(self, n):
        """¿`n` da la carpeta del usuario? `Path.home()` o el entorno (`HOME`, `USERPROFILE`…)."""
        if isinstance(n, ast.Call):
            if _en_la_lista(self.nombres_de.get(id(n), ()), LLAMADAS_QUE_DAN_LA_CASA):
                return True
            return (self._variable_de_entorno(n) or "").upper() in VARIABLES_DE_ENTORNO_DE_LA_CASA  # Windows no distingue mayúsculas
        if isinstance(n, ast.Subscript) and "os.environ" in self._resolver(n.value):
            return isinstance(n.slice, ast.Constant) and str(n.slice.value).upper() in VARIABLES_DE_ENTORNO_DE_LA_CASA
        return False

    def _f8(self, gravedad, llamada, que_es, rasgos):
        self.anotar("F8", gravedad, llamada.lineno, que_es,
                    "Un nodo que toca fuera de su carpeta puede dañar o dejarse persistente en la máquina.",
                    "Escribir en `output/`, `temp/`, `input/` o `models/` por `folder_paths`.",
                    "qué ruta toca y por qué.", "N13", rasgos)

    # -- F10 · persistencia y espionaje
    def f10(self):
        for llamada in self.llamadas:
            if _en_la_lista(_con_sus_colas(self.nombres_de[id(llamada)]), LLAMADAS_DE_ESPIONAJE):
                self.anotar("F10", "grave", llamada.lineno, "Captura la pantalla, el teclado, la cámara o el micrófono.",
                            "Es lo que hace un programa espía; casi nunca es legítimo en un nodo.",
                            "Un nodo trabaja con imágenes y texto que le da quien lo usa, no con lo que captura.",
                            "qué captura y adónde lo manda.", "N13", ["espionaje"])
        for nodo in ast.walk(self.arbol):
            if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and id(nodo) not in self.ignorados \
                    and any(t in nodo.value for t in TEXTOS_DE_MINERIA):
                self.anotar("F10", "grave", nodo.lineno, "Nombra un servidor o un programa de minería de criptomonedas.",
                            "Minar gasta la máquina de quien usa el nodo en provecho de otro.",
                            "Un nodo no mina.", "qué hace con ese texto.", "N13", ["mineria"])
        usa_la_red = any(_de_la_biblioteca(n, BIBLIOTECA_DE_UNA_CONCHA_INVERSA) for c in self.llamadas
                         for n in self.nombres_de[id(c)])
        redirige = [c for c in self.llamadas if LLAMADA_QUE_REDIRIGE_LA_ENTRADA in self.nombres_de[id(c)]]
        concha = any(c in n.value for n in ast.walk(self.arbol) if isinstance(n, ast.Constant)
                     and isinstance(n.value, str) and id(n) not in self.ignorados for c in CONCHAS_DE_ORDENES)
        if usa_la_red and redirige and concha:
            self.anotar("F10", "grave", redirige[0].lineno, "Une una conexión de red con una concha de órdenes.",
                        "Es una concha inversa: da a quien está al otro lado el mando de la máquina.",
                        "Nada de esto es normal en un nodo.", "toda la secuencia de la conexión.", "N13", ["concha"])

    def revisar(self):
        for familia in (self.f1, self.f2, self.f3, self.f5, self.f6, self.f7, self.f8, self.f10):
            familia()
        return self.hallazgos


# --- Lo que se puede hacer sin árbol -----------------------------------------------------------------

def _buscar_en_el_texto(ruta, texto):
    """Un fichero que no se pudo leer como árbol: búsqueda de texto, con la confianza rebajada (N09)."""
    lineas = texto.splitlines()
    hallazgos = [Hallazgo(
        familia="Z", gravedad="nota", que_es=f"{ruta} no se pudo leer como código de Python.",
        por_que_importa="Lo que no se lee como árbol solo se puede buscar por palabras, y eso se equivoca más (N09).",
        que_seria_normal="Un fichero de Python con sintaxis que entienda Python 3.12.",
        que_abrir=f"{ruta}: por qué no se lee, y si lo que contiene corre.", norma="N09", fichero=ruta,
        evidencias=[], rasgos=["ilegible"])]
    familias = (
        ("F1", NOMBRES_QUE_EJECUTAN_TEXTO, "reparo"),
        ("F5", tuple(p.rstrip("*") for p in LLAMADAS_QUE_EJECUTAN_PROGRAMAS) + (MODULO_QUE_LANZA_PROGRAMAS,), "reparo"),
        ("F10", tuple(p.rstrip("*") for p in LLAMADAS_DE_ESPIONAJE) + TEXTOS_DE_MINERIA, "grave"),
    )
    for numero, linea in enumerate(lineas, start=1):
        for familia, palabras, partida in familias:
            if any(p in linea for p in palabras):
                h = Hallazgo(
                    familia=familia, gravedad=partida, que_es="Una palabra de esta familia aparece en un fichero que no se pudo leer.",
                    por_que_importa="Solo se ha buscado por texto: puede ser código que corre o un comentario.",
                    que_seria_normal="Un fichero que se lea como árbol, y entonces se sabe qué hace.",
                    que_abrir=f"{ruta}, línea {numero}: si la palabra es código o texto.", norma="N09", fichero=ruta,
                    lineas=[numero], evidencias=[linea], rasgos=["texto"])
                _bajar(h, _MOTIVO_ILEGIBLE)
                hallazgos.append(h)
    return hallazgos


# --- Las funciones públicas -----------------------------------------------------------------------------

def analizar_fichero(ruta, texto, corre_solo=False, contexto=None, tabla=None):
    """Ruta y texto de un `.py` -> lista de `Hallazgo` con la gravedad ya ajustada (N17). No falla.

    `corre_solo` es verdadero si el fichero corre al cargar el nodo (`install.py`, `__init__.py`…).
    `contexto` es el del zip (`contexto_del_analisis`); `tabla`, la de importaciones del fichero si ya
    se armó (así el reparo de tabla incompleta es de la misma tabla que usa quien llama).
    """
    contexto = contexto if contexto is not None else Contexto()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbol = ast.parse(texto)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return ajustar_la_gravedad(_buscar_en_el_texto(ruta, texto), contexto, corre_solo)
    if tabla is None:
        tabla = armar_tabla(arbol, ruta, contexto.ficheros, contexto.importaciones)
    return ajustar_la_gravedad(_Revisor(ruta, texto, arbol, tabla).revisar(), contexto, corre_solo)


def analizar_js(ruta, texto):
    """Ruta y texto de un `.js` -> lista de `Hallazgo` de F3 y F10, por búsqueda de texto. No falla."""
    hallazgos = []
    for numero, linea in enumerate(texto.splitlines(), start=1):
        if linea.lstrip().startswith("//"):
            continue
        for palabra in PALABRAS_DE_RED_EN_UN_JS:
            if re.search(r"\b" + re.escape(palabra) + r"\b", linea):
                m = re.search(r"[\"'`]([^\"'`]+)[\"'`]", linea[linea.index(palabra):])
                clase = clasificar_destino(m.group(1)) if m else "calculado"
                gravedad = {"local": "nota", "relativo": "nota", "ip": "grave"}.get(clase, "reparo")
                hallazgos.append(Hallazgo(
                    familia="F3", gravedad=gravedad, que_es=f"Usa `{palabra}` en un `.js` del nodo, con destino "
                    + (m.group(1) if m else "uno que se arma al ejecutar") + ".",
                    por_que_importa="El código del navegador que se conecta puede mandar o bajar cosas sin que se note.",
                    que_seria_normal="Una dirección relativa, que llama al propio servidor de ComfyUI.",
                    que_abrir=f"{ruta}, línea {numero}: a qué dirección llama y por qué.", norma="N16", fichero=ruta,
                    lineas=[numero], evidencias=[linea], rasgos=["llamada", f"destino:{clase}", "js"]))
        for palabra in PALABRAS_DE_ESPIONAJE_EN_UN_JS + TEXTOS_DE_MINERIA:
            if palabra in linea:
                hallazgos.append(Hallazgo(
                    familia="F10", gravedad="grave", que_es=f"Nombra `{palabra}` en un `.js` del nodo.",
                    por_que_importa="Pide la cámara, el micrófono o la pantalla, o nombra un minero.",
                    que_seria_normal="Un nodo no usa estas funciones.", que_abrir=f"{ruta}, línea {numero}: qué hace con ello.",
                    norma="N13", fichero=ruta, lineas=[numero], evidencias=[linea], rasgos=["espionaje", "js"]))
    return hallazgos


def _opcion_de_indice(primera):
    """La opción de índice con que empieza una línea de `requirements.txt` (`--index-url=…`, `-i …`, `-i…`), o ninguna."""
    for a in ARGUMENTOS_DE_INDICE_DE_PIP:
        if a.startswith("--"):
            if primera.startswith(a):
                return a
        elif primera == a or (primera.startswith(a) and "://" in primera):
            return a
    return None


def analizar_requisitos(ruta, texto):
    """Ruta y texto de un `requirements.txt` -> lista de `Hallazgo` de F7, línea a línea. No falla."""
    hallazgos = []
    for numero, linea in enumerate(texto.splitlines(), start=1):
        limpia = linea.split("#", 1)[0].strip()
        indice = _opcion_de_indice(limpia.split(None, 1)[0]) if limpia else None
        resto = limpia[len(indice):].lstrip("= ") if indice else limpia
        direcciones = re.findall(r"[A-Za-z][\w+.-]*://[^\s;,]+", resto)
        con_arroba = re.search(r"\S\s*@\s*[A-Za-z][\w+.-]*://", limpia) is not None
        if (indice is None and "git+" not in limpia and not con_arroba) or not (direcciones or indice):
            continue
        clase = clasificar_destino(direcciones[0]) if direcciones else "desconocido"
        if indice is not None:
            grave = clase in ("desconocido", "ip")
            que_es = f"Cambia de dónde se bajan los paquetes (`{indice}`), a un sitio {clase}."
            rasgos = ["indice", f"destino:{clase}"] + (["indice_desconocido"] if grave else [])
        else:
            grave = False
            que_es = f"Pide un paquete desde una dirección ({clase}), no desde el índice habitual."
            rasgos = ["direccion", f"destino:{clase}", "escalera_f4"]
        hallazgos.append(Hallazgo(
            familia="F7", gravedad="grave" if grave else "reparo", que_es=que_es,
            por_que_importa="Lo que se baja de otro sitio puede no ser el paquete que se espera.",
            que_seria_normal="Paquetes del índice habitual, con su versión.",
            que_abrir=f"{ruta}, línea {numero}: de qué sitio sale y qué trae.", norma="N13", fichero=ruta,
            lineas=[numero], evidencias=[linea], rasgos=rasgos))
    return hallazgos


def _esta_documentada(variable, documentos):
    """¿Aparece `variable` como palabra entera en el texto? `TOKEN` no está en un texto que solo dice `HF_TOKEN`."""
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(variable) + r"(?![A-Za-z0-9_])", documentos) is not None


def ajustar_la_gravedad(hallazgos, contexto=None, corre_solo=False):
    """Lista de `Hallazgo` de un fichero -> la misma lista ajustada, con `rebajado_por` rellenado (N17).

    Orden: gravedad de partida (ya puesta) → combinaciones del conjunto del fichero (N18) → contexto.
    Ningún ajuste pasa de los extremos (N13) y el contexto se aplica una sola vez por hallazgo.
    """
    documentos = getattr(contexto, "documentos", "") or ""
    por_fichero = {}
    for h in hallazgos:
        por_fichero.setdefault(h.fichero, []).append(h)
    for fichero, grupo in por_fichero.items():
        familias = {h.familia for h in grupo}
        llamadas_de_red = [h for h in grupo if h.familia == "F3" and "llamada" in h.rasgos]
        red_desconocida = any(r in h.rasgos for h in llamadas_de_red for r in ("destino:desconocido", "destino:ip", "destino:calculado"))
        # F6 que no se explica solo: lo que no es una variable documentada y sin red a un destino desconocido
        f6_documentadas = []  # sus identificadores: dos hallazgos iguales no son el mismo
        for h in grupo:
            if h.familia == "F6":
                variable = next((r.split(":", 1)[1] for r in h.rasgos if r.startswith("variable:")), None)
                if variable and _esta_documentada(variable, documentos) and not red_desconocida:
                    f6_documentadas.append(id(h))
                    _bajar(h, "la variable está en el `README` o en `docs/` y el fichero no tiene red a un destino desconocido")
        efectivas = {id(h) for h in grupo if h.familia == "F6" and id(h) not in f6_documentadas}
        for h in grupo:
            if h.familia == "F2" and "F1" in familias:
                _poner(h, "grave")
            if id(h) in efectivas and llamadas_de_red:
                _poner(h, "grave")
            if h.familia == "F3" and "llamada" in h.rasgos and efectivas:
                _poner(h, "grave")
        carpeta = fichero.split("/")[:-1] if fichero else []
        for h in grupo:
            if corre_solo:
                h.rasgos.append(RASGO_DE_CODIGO_QUE_CORRE_SOLO)  # lo lee el veredicto (regla 6 de 0.7), aunque la carpeta baje la gravedad
            if "contexto" in h.rasgos:
                continue
            if any(parte in CARPETAS_DE_CONTEXTO_QUE_BAJAN for parte in carpeta):
                _bajar(h, "está en una carpeta de pruebas, documentación, ejemplos o scripts")
                h.rasgos.append("contexto")
            elif corre_solo:
                _subir(h)
                h.rasgos.append("contexto")
    return hallazgos


def juntar_por_familia_y_fichero(hallazgos):
    """Lista de `Hallazgo` -> uno por familia y fichero, con cuántas veces y las evidencias recortadas (N19, N21)."""
    grupos = {}
    for h in hallazgos:
        grupos.setdefault((h.familia, h.fichero), []).append(h)
    juntos = []
    for grupo in grupos.values():
        grave = max(grupo, key=lambda h: GRAVEDADES.index(h.gravedad))
        lineas = sorted({n for h in grupo for n in h.lineas})
        evidencias = []
        for h in sorted(grupo, key=lambda h: min(h.lineas, default=0)):
            for e in h.evidencias:
                recortada = _recortar(e)
                if recortada and recortada not in evidencias:
                    evidencias.append(recortada)
        rasgos = list(dict.fromkeys(r for h in grupo for r in h.rasgos))
        juntos.append(Hallazgo(
            familia=grave.familia, gravedad=grave.gravedad, que_es=grave.que_es, por_que_importa=grave.por_que_importa,
            que_seria_normal=grave.que_seria_normal, que_abrir=grave.que_abrir, norma=grave.norma, fichero=grave.fichero,
            lineas=lineas[:MAXIMO_DE_EVIDENCIAS_POR_HALLAZGO], evidencias=evidencias[:MAXIMO_DE_EVIDENCIAS_POR_HALLAZGO],
            cuantas_veces=sum(h.cuantas_veces for h in grupo), rebajado_por=grave.rebajado_por, rasgos=rasgos))
    return juntos


# --- F9: binarios y `.pyc` (0.4, MZ20, MZ48) ---------------------------------------------------------------------

def _sin_extension(ruta):
    """`n/lib.cpython-312.so` -> `n/lib`: la carpeta y el nombre hasta el primer punto."""
    carpeta, _, nombre = ruta.rpartition("/")
    return (carpeta + "/" if carpeta else "") + nombre.split(".", 1)[0]


def hallazgos_de_ejecutables(zip_leido):
    """`ZipLeido` -> lista de `Hallazgo` F9 de los binarios (por su extensión: sus bytes no se abren) y de los `.pyc`. No falla.

    Un binario sin fuente con su mismo nombre es grave («ejecutable no explicado»); con ella a la vista, reparo. Un `.pyc` sin su
    `.py` es reparo: no se puede leer lo que hace. Un `.pyc` junto a su fuente no dice nada, porque la fuente se analiza."""
    rutas = [f.ruta for f in zip_leido.ficheros]
    fuentes = {_sin_extension(r) for r in rutas if any(r.endswith(e) for e in EXTENSIONES_DE_LA_FUENTE_DE_UN_BINARIO)}
    hallazgos = []
    for ruta in rutas:
        if any(ruta.endswith(e) for e in EXTENSIONES_DE_UN_BINARIO):
            explicado = _sin_extension(ruta) in fuentes
            hallazgos.append(Hallazgo(
                familia="F9", gravedad="reparo" if explicado else "grave",
                que_es=f"Trae un binario, `{ruta}`, " + ("con su fuente a la vista." if explicado else "sin su fuente: ejecutable no explicado."),
                por_que_importa="Un binario corre con los mismos permisos que ComfyUI y no se puede leer ni comparar con nada.",
                que_seria_normal="Una biblioteca compilada con su fuente a la vista, o ninguna.", que_abrir=f"{ruta}: de dónde sale y quién lo compiló.",
                norma="N13", fichero=ruta, rasgos=["binario"]))
        elif ruta.endswith(EXTENSION_DE_PYTHON_COMPILADO) and _sin_extension(ruta.replace("__pycache__/", "")) not in fuentes:
            hallazgos.append(Hallazgo(
                familia="F9", gravedad="reparo", que_es=f"Trae un `.pyc`, `{ruta}`, sin su fuente.",
                por_que_importa="Código ya compilado que nadie puede leer: no se sabe qué hace.",
                que_seria_normal="El `.py` del que sale, a la vista.", que_abrir=f"{ruta}: de qué fuente sale.", norma="N13", fichero=ruta, rasgos=["pyc"]))
    return hallazgos
