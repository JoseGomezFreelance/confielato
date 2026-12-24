# SPDX-License-Identifier: GPL-3.0-or-later
"""La regla de importaciones (1.8, N63): de dónde viene cada nombre de un fichero.

Las listas de patrones hablan de nombres completos (`numpy.load`); el código escribe `np.load`.
Aquí se arma, por cada fichero de Python del zip y solo con lo que ese fichero importa, una
tabla de alias a nombre completo, y con ella se traducen las llamadas. Nunca se supone que `np`
es `numpy`. Nada de lo que se lee se ejecuta: todo es el árbol de `ast`.

Lo que no se puede traducir no se da por seguro (N63): queda fuera de la tabla, o dentro de
`sin_resolver` con su motivo si se sabe de dónde venía y no se pudo seguir.

Tipos propios de este fichero (4.2):
  - Tabla: alias -> nombres completos, alias -> motivo de lo que no se pudo seguir, módulos
    importados con `*` que no están en el zip, y si quedó incompleta por el tope de pasos (N68).
  - Traduccion: los nombres completos de una llamada y, si algo quedó sin resolver, el motivo.
"""
import ast
import warnings
from dataclasses import dataclass, field

from .ajustes import (
    CARGAS_DE_PICKLE,
    CARGAS_DE_PICKLE_CONDICIONADAS,
    EXTENSIONES_DE_CODIGO,
    IMPORTACION_POR_NOMBRE,
    LARGO_MAXIMO_DE_UNA_EVIDENCIA,
    MAXIMO_DE_PASOS_DE_RESOLUCION_POR_FICHERO,
    NOMBRES_DE_ALERTA_DE_CARGA,
    POSICION_DE_ALLOW_PICKLE,
    PROFUNDIDAD_MAXIMA_DE_RESOLUCION,
)
from .registros import ILEGIBLE, Carga, Hallazgo

# La extensión de un módulo de Python, tomada de la lista de ajustes.py (no se escribe aquí).
_SUFIJO = next(e for e in EXTENSIONES_DE_CODIGO if e.lstrip(".") == "py")
_INICIO_DE_PAQUETE = "__init__"
_ES_UNA_EXPRESION = "(expresión)"
_MOTIVO_INCOMPLETA = (f"la tabla de importaciones de este fichero quedó incompleta: se agotaron los "
                      f"{MAXIMO_DE_PASOS_DE_RESOLUCION_POR_FICHERO} pasos de resolución (N68)")


@dataclass
class Tabla:
    ruta: str  # el fichero al que pertenece
    nombres: dict = field(default_factory=dict)  # alias -> tupla de nombres completos
    sin_resolver: dict = field(default_factory=dict)  # alias -> por qué no se pudo seguir
    estrellas: tuple = ()  # módulos importados con `*` que no están en el zip
    incompleta: bool = False  # se agotó el tope de pasos: faltan alias en `nombres` (N68)
    pasos: int = 0  # pasos gastados con esta tabla (N68); se cuentan pasos, nunca segundos
    _contexto: object = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class Traduccion:
    nombres: tuple  # nombres completos; vacía si no se pudo traducir nada
    motivo: str | None = None  # por qué algo quedó sin resolver; ninguno si se resolvió todo


# --- Lectura de los ficheros del zip ---------------------------------------------------------

@dataclass
class _Crudo:
    """Lo que un fichero dice de sus alias, sin resolver todavía."""
    ruta: str
    origenes: dict = field(default_factory=dict)  # alias -> lista de orígenes
    estrellas_zip: list = field(default_factory=list)  # rutas de ficheros del zip importados con `*`
    estrellas_externas: list = field(default_factory=list)  # módulos importados con `*` fuera del zip


class _SinPasos(Exception):
    """Se agotó el tope de pasos de un fichero (N68). No sale de este módulo."""


class _Contexto:
    """Lo que comparten las tablas de un mismo zip: los ficheros leídos y lo ya resuelto (N68).

    Solo se guarda lo que se terminó de calcular; un cálculo cortado por el tope no deja nada a medias.
    """

    def __init__(self, indice):
        self.indice = indice  # ruta -> FicheroDelZip
        self.cache = {}  # ruta -> _Crudo, o ninguno si no se pudo leer
        self.origenes = {}  # (ruta, alias, nivel) -> tupla de orígenes
        self.nacen = {}  # (ruta, alias, saltos) -> ¿nace de un import?
        self.nombres = {}  # (ruta, alias, asignaciones, saltos) -> (nombres, motivos)
        self.cuenta = None  # la Tabla a la que se cargan los pasos

    def gastar(self):
        """Un paso más para la tabla en curso; si pasa del tope, corta (N68)."""
        self.cuenta.pasos += 1
        if self.cuenta.pasos > MAXIMO_DE_PASOS_DE_RESOLUCION_POR_FICHERO:
            raise _SinPasos

    def olvidar(self):
        """Tras un corte se suelta lo memorizado, para que un zip hostil no gaste memoria sin tope."""
        self.origenes.clear()
        self.nacen.clear()
        self.nombres.clear()

    def crudo(self, ruta):
        if ruta not in self.cache:
            self.gastar()
            self.cache[ruta] = self._leer(ruta)
        return self.cache[ruta]

    def _leer(self, ruta):
        contenido = getattr(self.indice.get(ruta), "contenido", None)
        if contenido is None:
            return None
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                arbol = ast.parse(contenido)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return None
        return _recoger(arbol, ruta, self.indice)


def _posicion(nodo):
    return (nodo.lineno, nodo.col_offset)


def _con_nombre(nodo):
    """Nombre con puntos de un `Name` o de una cadena de `Attribute` (sin recursión), o ninguno."""
    partes = []
    while isinstance(nodo, ast.Attribute):
        partes.append(nodo.attr)
        nodo = nodo.value
    if not isinstance(nodo, ast.Name):
        return None
    partes.append(nodo.id)
    return ".".join(reversed(partes))


def _carpeta(ruta):
    carpeta = ruta.rpartition("/")[0]
    return carpeta.split("/") if carpeta else []


def _buscar_modulo(carpeta, modulo, indice):
    """Ruta dentro del zip del módulo `modulo` (con puntos, o vacío) bajo `carpeta`, o ninguno."""
    trozos = carpeta + (modulo.split(".") if modulo else [])
    candidatos = ["/".join(trozos + [_INICIO_DE_PAQUETE]) + _SUFIJO]
    if modulo:
        candidatos.insert(0, "/".join(trozos) + _SUFIJO)
    for candidato in candidatos:
        if candidato in indice:
            return candidato
    return None


def _base_relativa(nodo, ruta):
    """Carpetas (dentro del zip) de las que parte un `import` relativo, o ninguno si sale de la raíz."""
    partes = _carpeta(ruta)
    subir = nodo.level - 1
    if subir > len(partes):
        return None
    return partes[:len(partes) - subir]


def _origen_relativo(nodo, alias_nombre, ruta, indice):
    """Origen de `from .m import nombre` (o `from . import nombre`), o ninguno si no está en el zip."""
    base = _base_relativa(nodo, ruta)
    if base is None:
        return None
    modulo = nodo.module or ""
    fichero = _buscar_modulo(base, modulo, indice)
    if modulo and fichero is not None:
        return ("del_zip", fichero, alias_nombre)
    submodulo = _buscar_modulo(base, (modulo + "." if modulo else "") + alias_nombre, indice)
    if submodulo is not None:
        return ("modulo_zip", submodulo)
    if fichero is not None:  # `from . import nombre`, y el nombre está en el `__init__` del paquete
        return ("del_zip", fichero, alias_nombre)
    return None


def _submodulo(ruta_modulo, nombre, indice):
    """Si `ruta_modulo` es el `__init__` de un paquete, el fichero del submódulo `nombre`, o ninguno."""
    if ruta_modulo.rsplit("/", 1)[-1] != _INICIO_DE_PAQUETE + _SUFIJO:
        return None
    return _buscar_modulo(_carpeta(ruta_modulo), nombre, indice)


def _es_import_dinamico(funcion, crudo):
    """¿`funcion` es `importlib.import_module` o `__import__`, tal como se importaron en el fichero?"""
    escrito = _con_nombre(funcion)
    if escrito is None:
        return False
    primero, _, resto = escrito.partition(".")
    if escrito == "__import__":
        return primero not in crudo.origenes
    for origen in crudo.origenes.get(primero, ()):
        if origen[0] == "nombre" and origen[1] + ("." + resto if resto else "") == IMPORTACION_POR_NOMBRE:
            return True
    return False


def _modulo_literal(llamada):
    """El texto del módulo de un `import_module("lit")` / `__import__("lit")`, o ninguno."""
    if llamada.args and isinstance(llamada.args[0], ast.Constant) and isinstance(llamada.args[0].value, str):
        return llamada.args[0].value
    return None


def _recoger(arbol, ruta, indice):
    """Recorre el árbol entero (funciones incluidas: la tabla es de fichero, no de ámbito)."""
    crudo = _Crudo(ruta)

    def anotar(alias, origen):
        lista = crudo.origenes.setdefault(alias, [])
        if origen not in lista:
            lista.append(origen)

    nodos = sorted((n for n in ast.walk(arbol) if isinstance(n, (ast.Import, ast.ImportFrom))), key=_posicion)
    for nodo in nodos:
        if isinstance(nodo, ast.Import):
            for nombre in nodo.names:
                if nombre.asname:
                    anotar(nombre.asname, ("nombre", nombre.name))
                else:
                    primero = nombre.name.split(".")[0]
                    anotar(primero, ("nombre", primero))
            continue
        for nombre in nodo.names:
            if nombre.name == "*":
                if nodo.level:
                    base = _base_relativa(nodo, ruta)
                    fichero = None if base is None else _buscar_modulo(base, nodo.module or "", indice)
                    if fichero is not None and fichero not in crudo.estrellas_zip:
                        crudo.estrellas_zip.append(fichero)
                    elif fichero is None:
                        crudo.estrellas_externas.append("." * nodo.level + (nodo.module or ""))
                else:
                    crudo.estrellas_externas.append(nodo.module or "")
                continue
            alias = nombre.asname or nombre.name
            if nodo.level:
                origen = _origen_relativo(nodo, nombre.name, ruta, indice)
                if origen is not None:
                    anotar(alias, origen)
            else:
                anotar(alias, ("nombre", (nodo.module or "") + "." + nombre.name))

    otros = sorted((n for n in ast.walk(arbol) if isinstance(n, (ast.Assign, ast.AnnAssign, ast.Call))),
                   key=_posicion)
    for nodo in otros:
        if isinstance(nodo, ast.Call):
            literal = _modulo_literal(nodo)
            if literal and _es_import_dinamico(nodo.func, crudo):
                primero = literal.split(".")[0]
                if primero:
                    anotar(primero, ("nombre", primero))
            continue
        if isinstance(nodo, ast.Assign):
            objetivos = nodo.targets
        else:
            objetivos = [nodo.target]
        valor = nodo.value
        if len(objetivos) != 1 or not isinstance(objetivos[0], ast.Name) or valor is None:
            continue
        alias = objetivos[0].id
        if isinstance(valor, ast.Call):
            literal = _modulo_literal(valor)
            if literal and _es_import_dinamico(valor.func, crudo):
                anotar(alias, ("nombre", literal))
            continue
        escrito = _con_nombre(valor)
        if escrito is not None:
            anotar(alias, ("alias", escrito))
    return crudo


# --- Resolución --------------------------------------------------------------------------------

def _publico(alias):
    return not alias.startswith("_")


def _origenes_de(crudo, alias, ctx, nivel):
    """Los orígenes propios de un alias y, si hace falta, los que le llegan por un `import *` del zip.

    Cada `(fichero, alias, nivel)` se calcula una sola vez por zip (N68).
    """
    clave = (crudo.ruta, alias, nivel)
    if clave in ctx.origenes:
        return ctx.origenes[clave]
    ctx.gastar()
    origenes = list(crudo.origenes.get(alias, ()))
    if nivel < PROFUNDIDAD_MAXIMA_DE_RESOLUCION and _publico(alias):
        for ruta_modulo in crudo.estrellas_zip:
            ctx.gastar()
            otro = ctx.crudo(ruta_modulo)
            if otro is not None and _origenes_de(otro, alias, ctx, nivel + 1):
                origenes.append(("del_zip", ruta_modulo, alias))
    ctx.origenes[clave] = tuple(origenes)
    return ctx.origenes[clave]


def _alias_de(crudo, ctx):
    """Genera los alias de un fichero: primero los propios y luego los que llegan por `import *`.

    Los `import *` se recorren a lo ancho, hasta `PROFUNDIDAD_MAXIMA_DE_RESOLUCION` saltos, y cada
    fichero se visita una sola vez, por el camino más corto (conjunto de visitados, N68).
    """
    dados = set()
    for alias in crudo.origenes:
        dados.add(alias)
        yield alias
    visitados = {crudo.ruta}
    frontera = [crudo]
    for _ in range(PROFUNDIDAD_MAXIMA_DE_RESOLUCION):
        siguiente = []
        for actual in frontera:
            for ruta_modulo in actual.estrellas_zip:
                ctx.gastar()
                if ruta_modulo in visitados:
                    continue
                visitados.add(ruta_modulo)
                otro = ctx.crudo(ruta_modulo)
                if otro is None:
                    continue
                siguiente.append(otro)
                for alias in otro.origenes:
                    if _publico(alias) and alias not in dados:
                        dados.add(alias)
                        yield alias
        frontera = siguiente


def _nace_de_un_import(crudo, alias, ctx, ficheros):
    """¿Alguna cadena de asignaciones de `alias` llega a un import? (Sin contar saltos; a prueba de ciclos.)"""
    clave = (crudo.ruta, alias, ficheros)
    if clave in ctx.nacen:
        return ctx.nacen[clave]
    ctx.gastar()
    nace = False
    pendientes = [alias]
    vistos = set()
    while pendientes and not nace:
        actual = pendientes.pop()
        if actual in vistos:
            continue
        vistos.add(actual)
        for origen in _origenes_de(crudo, actual, ctx, ficheros):
            if origen[0] != "alias":
                nace = True
                break
            pendientes.append(origen[1].partition(".")[0])
    ctx.nacen[clave] = nace
    return nace


def _nombres_de(crudo, alias, asignaciones, ficheros, ctx):
    """Nombres completos de un alias y motivos de lo que no se pudo seguir.

    Los saltos se cuentan por separado: las asignaciones encadenadas dentro de un fichero y los
    pasos de un fichero a otro; cada cuenta llega hasta `PROFUNDIDAD_MAXIMA_DE_RESOLUCION`.
    Cada `(fichero, alias, asignaciones, saltos)` se resuelve una sola vez por zip (N68).
    """
    clave = (crudo.ruta, alias, asignaciones, ficheros)
    if clave in ctx.nombres:
        return ctx.nombres[clave]
    ctx.gastar()
    nombres = []
    motivos = []
    for origen in _origenes_de(crudo, alias, ctx, ficheros):
        tipo = origen[0]
        if tipo in ("nombre", "modulo_zip"):
            nombres.append(origen[1])
        elif tipo == "alias":
            primero, _, resto = origen[1].partition(".")
            if not _nace_de_un_import(crudo, primero, ctx, ficheros):
                continue  # se asigna algo que no viene de ningún import: no es traducible, ni dudoso
            if asignaciones + 1 > PROFUNDIDAD_MAXIMA_DE_RESOLUCION:
                motivos.append(f"`{alias}` pasa por más de {PROFUNDIDAD_MAXIMA_DE_RESOLUCION} asignaciones seguidas")
                continue
            hallados, dudas = _nombres_de(crudo, primero, asignaciones + 1, ficheros, ctx)
            nombres += [n + ("." + resto if resto else "") for n in hallados]
            motivos += dudas
        else:  # "del_zip": el nombre viene de otro fichero del zip
            _, ruta_modulo, original = origen
            if ficheros + 1 > PROFUNDIDAD_MAXIMA_DE_RESOLUCION:
                motivos.append(f"`{alias}` pasa por más de {PROFUNDIDAD_MAXIMA_DE_RESOLUCION} ficheros seguidos")
                continue
            otro = ctx.crudo(ruta_modulo)
            if otro is None:
                motivos.append(f"no se pudo leer {ruta_modulo}")
            elif _origenes_de(otro, original, ctx, ficheros + 1):
                hallados, dudas = _nombres_de(otro, original, 0, ficheros + 1, ctx)
                nombres += hallados
                motivos += dudas
            else:  # un submódulo del paquete, o algo definido en ese fichero (una función, una clase...)
                submodulo = _submodulo(ruta_modulo, original, ctx.indice)
                nombres.append(submodulo or f"{ruta_modulo}.{original}")
    resultado = (list(dict.fromkeys(nombres)), list(dict.fromkeys(motivos)))
    ctx.nombres[clave] = resultado
    return resultado


def contexto_del_zip(ficheros):
    """Lista de `FicheroDelZip` -> el contexto que comparten las tablas de ese zip (N68). No falla."""
    return _Contexto({f.ruta: f for f in (ficheros or ())})


def armar_tabla(arbol, ruta, ficheros, contexto=None):
    """Árbol de un fichero, su ruta y los ficheros del zip -> Tabla (1.8). No falla.

    Con el `contexto` del zip (`contexto_del_zip`) las tablas de un mismo zip se reparten lo ya
    resuelto. Si el fichero gasta más de `MAXIMO_DE_PASOS_DE_RESOLUCION_POR_FICHERO` pasos, la tabla
    sale con lo resuelto hasta ahí y `incompleta` (N68).
    """
    ctx = contexto if contexto is not None else contexto_del_zip(ficheros)
    tabla = Tabla(ruta=ruta, _contexto=ctx)
    if arbol is None:
        return tabla
    crudo = ctx.cache.get(ruta) or _recoger(arbol, ruta, ctx.indice)
    ctx.cache[ruta] = crudo
    tabla.estrellas = tuple(dict.fromkeys(crudo.estrellas_externas))
    ctx.cuenta = tabla
    try:
        for alias in _alias_de(crudo, ctx):
            nombres, motivos = _nombres_de(crudo, alias, 0, 0, ctx)
            if nombres:
                tabla.nombres[alias] = tuple(nombres)
            if motivos:
                tabla.sin_resolver[alias] = "; ".join(motivos)
    except _SinPasos:
        tabla.incompleta = True
        ctx.olvidar()
    return tabla


def _seguir_en_el_modulo(nombre, tabla):
    """`<ruta de un módulo del zip>.atributo`: sigue el atributo dentro de ese módulo, si es un alias."""
    ctx = tabla._contexto
    if ctx is None:
        return [nombre], []
    for i in range(len(nombre) - 1, -1, -1):
        if nombre[i] == "." and nombre[:i] in ctx.indice:
            ruta_modulo, atributo = nombre[:i], nombre[i + 1:]
            primero, _, resto = atributo.partition(".")
            otro = ctx.crudo(ruta_modulo)
            if otro is None or not _origenes_de(otro, primero, ctx, 1):
                break
            hallados, dudas = _nombres_de(otro, primero, 0, 1, ctx)
            return [n + ("." + resto if resto else "") for n in hallados], dudas
    return [nombre], []


def traducir_llamada(escrito, tabla):
    """Nombre escrito (`np.load`) y tabla -> Traduccion. Se traduce el primer segmento. No falla."""
    if not isinstance(escrito, str) or not escrito:
        return Traduccion((), "no hay un nombre que traducir")
    primero, _, resto = escrito.partition(".")
    nombres = []
    motivos = []
    ctx = tabla._contexto
    if ctx is not None:
        ctx.cuenta = tabla
    try:
        for base in tabla.nombres.get(primero, ()):
            hallados, dudas = _seguir_en_el_modulo(base + ("." + resto if resto else ""), tabla)
            nombres += hallados
            motivos += dudas
    except _SinPasos:
        tabla.incompleta = True
        ctx.olvidar()
        motivos.append(_MOTIVO_INCOMPLETA)
    if primero in tabla.sin_resolver:
        motivos.append(tabla.sin_resolver[primero])
    if not nombres and not motivos:
        if tabla.incompleta and primero not in tabla.nombres:
            motivos.append(_MOTIVO_INCOMPLETA)  # el alias puede estar en la parte que no se llegó a resolver
        if tabla.estrellas:
            motivos.append("el nombre puede llegar por `from " + "`, `from ".join(tabla.estrellas)
                           + " import *`, y no se puede saber cuál trae `" + primero + "`")
        elif not tabla.incompleta:
            motivos.append(f"`{primero}` no sale de ningún `import` de este fichero")
    nombres = tuple(dict.fromkeys(nombres))
    return Traduccion(nombres, "; ".join(dict.fromkeys(motivos)) or None)


# --- Las cargas de pickle -----------------------------------------------------------------------

def nombre_escrito(funcion):
    """El nombre tal como está escrito en la llamada, o ninguno si la llamada no tiene nombre."""
    if isinstance(funcion, ast.Call) and _con_nombre(funcion.func) == "getattr" and len(funcion.args) > 1:
        atributo = funcion.args[1]
        if isinstance(atributo, ast.Constant) and isinstance(atributo.value, str):
            base = _con_nombre(funcion.args[0]) or _ES_UNA_EXPRESION
            return base + "." + atributo.value
        return None
    partes = []
    nodo = funcion
    while isinstance(nodo, ast.Attribute):
        partes.append(nodo.attr)
        nodo = nodo.value
    if isinstance(nodo, ast.Name):
        partes.append(nodo.id)
    elif partes:
        partes.append(_ES_UNA_EXPRESION)
    else:
        return None
    return ".".join(reversed(partes))


def _argumentos(llamada):
    """Llamada -> (cuántos argumentos sin nombre, los que tienen nombre, el valor de cada sin nombre).

    Los valores de los argumentos sin nombre llegan hasta el primer desempaquetado (`*x`): lo que
    viene detrás ya no se sabe en qué lugar queda.
    """
    posicionales = 0
    argumentos = {}
    valores = []
    desempaquetado = False
    for argumento in llamada.args:
        if isinstance(argumento, ast.Starred):
            argumentos["*"] = ILEGIBLE
            desempaquetado = True
        else:
            posicionales += 1
            if not desempaquetado:
                valores.append(argumento.value if isinstance(argumento, ast.Constant) else ILEGIBLE)
    for clave in llamada.keywords:
        if clave.arg is None:
            argumentos["**"] = ILEGIBLE
        elif isinstance(clave.value, ast.Constant):
            argumentos[clave.arg] = clave.value.value
        else:
            argumentos[clave.arg] = ILEGIBLE
    return posicionales, argumentos, valores


def _permite_pickle(nombre, argumentos, valores):
    """`numpy.load` y `read_array` solo cargan un *pickle* con `allow_pickle` verdadero o ilegible (N27).

    El argumento se mira donde esté: con su nombre, o en el lugar que le da `POSICION_DE_ALLOW_PICKLE`.
    Si la llamada no llega a ese lugar y no desempaqueta nada, no se le pasó y vale lo de siempre: falso.
    """
    if "allow_pickle" in argumentos:
        valor = argumentos["allow_pickle"]
    else:
        lugar = POSICION_DE_ALLOW_PICKLE[nombre] - 1
        if lugar >= len(valores):
            return "*" in argumentos or "**" in argumentos
        valor = valores[lugar]
    return True if valor is ILEGIBLE else bool(valor)


def _hallazgo_sin_resolver(escrito, traduccion, ruta, linea):
    return Hallazgo(
        familia="F4",
        gravedad="reparo",
        que_es=f"Carga posible sin resolver: `{escrito}(…)` podría cargar un *pickle*, pero no se ha podido "
               f"saber de dónde viene el nombre ({traduccion.motivo}).",
        por_que_importa="Cargar un *pickle* ejecuta lo que lleve dentro. Una carga que no se ha podido "
                        "traducir no se da por segura (N63).",
        que_seria_normal="Que el nombre saliera de un `import` del propio fichero, o de un fichero del zip "
                         "que se pudiera seguir hasta el módulo que carga.",
        que_abrir=f"{ruta}, línea {linea}: de dónde sale `{escrito}` y qué hace con lo que recibe.",
        norma="N63",
        fichero=ruta,
        lineas=[linea],
        evidencias=[escrito[:LARGO_MAXIMO_DE_UNA_EVIDENCIA]],
    )


def hallazgo_de_tabla_incompleta(tabla):
    """Tabla -> el reparo de familia Z si quedó incompleta (N68), o ninguno. No falla.

    Se pregunta cuando se acabó con el fichero, porque traducir llamadas también gasta pasos.
    """
    if not tabla.incompleta:
        return None
    return Hallazgo(
        familia="Z",
        gravedad="reparo",
        que_es=f"No se pudo terminar de resolver de dónde viene cada nombre de {tabla.ruta}: se agotaron los "
               f"{MAXIMO_DE_PASOS_DE_RESOLUCION_POR_FICHERO} pasos que se le dan a un fichero.",
        por_que_importa="Una carga de *pickle* que llegue por un nombre que no se resolvió podría no haberse visto. "
                        "Un zip armado para cansar al revisor se parece a esto (N68).",
        que_seria_normal="Un fichero que importa lo suyo, sin cadenas de `from … import *` entre muchos ficheros "
                         "del propio zip.",
        que_abrir=f"{tabla.ruta}: sus `from … import *` y a qué ficheros del zip llevan; las llamadas a `load` "
                  "que haya en él.",
        norma="N68",
        fichero=tabla.ruta,
    )


def no_mirado_de_la_tabla(tabla):
    """Tabla -> (qué, motivo) para «Lo que no he podido mirar» si quedó incompleta (N68), o ninguno."""
    if not tabla.incompleta:
        return None
    return (f"importaciones de {tabla.ruta}", _MOTIVO_INCOMPLETA)


def cargas_de_pickle(arbol, tabla):
    """Árbol y tabla de un fichero -> (lista de Carga, lista de Hallazgo «carga posible sin resolver»).

    Una carga es una llamada cuyo nombre completo está en `CARGAS_DE_PICKLE` (con la condición de
    `allow_pickle` para las de `CARGAS_DE_PICKLE_CONDICIONADAS`). Si el nombre no se pudo traducir y
    su último segmento está en `NOMBRES_DE_ALERTA_DE_CARGA`, o si es un alias cuya cadena se sabía y no
    se pudo seguir, es un reparo (nunca se da por segura). No falla.
    """
    cargas = []
    dudosas = []
    if arbol is None:
        return cargas, dudosas
    llamadas = sorted((n for n in ast.walk(arbol) if isinstance(n, ast.Call)), key=_posicion)
    for llamada in llamadas:
        escrito = nombre_escrito(llamada.func)
        if escrito is None:
            continue
        traduccion = traducir_llamada(escrito, tabla)
        for nombre in traduccion.nombres:
            if nombre not in CARGAS_DE_PICKLE:
                continue
            posicionales, argumentos, valores = _argumentos(llamada)
            if nombre in CARGAS_DE_PICKLE_CONDICIONADAS and not _permite_pickle(nombre, argumentos, valores):
                continue
            cargas.append(Carga(nombre_completo=nombre, fichero=tabla.ruta, linea=llamada.lineno,
                                posicionales=posicionales, argumentos=argumentos))
        if traduccion.motivo is not None:
            primero = escrito.partition(".")[0]
            if escrito.rsplit(".", 1)[-1] in NOMBRES_DE_ALERTA_DE_CARGA or primero in tabla.sin_resolver:
                dudosas.append(_hallazgo_sin_resolver(escrito, traduccion, tabla.ruta, llamada.lineno))
    return cargas, dudosas
