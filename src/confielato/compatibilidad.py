# SPDX-License-Identifier: GPL-3.0-or-later
"""La mirada de compatibilidad (0.5, 0.6, 0.8): qué pide el nodo y si cabe en la casa.

Nada de aquí ejecuta ni abre nada: se decide con lo que ya leyeron `disco` (un `ZipLeido` y una `Casa`) y con
`ast` y `tomllib`. `install.py` se lee como árbol y no se ejecuta nunca (0.6). Lo que no se sabe leer no se
adivina: queda como «no he sabido leerla», con su línea, y cuenta como reparo (N34). Una marca de entorno que da
falso no es un choque: la dependencia «no aplica aquí» (N35). Un choque dice con quién (N38).
"""
import ast
import posixpath
import re
import sys
import tomllib
from dataclasses import replace

from .ajustes import (
    ARGUMENTOS_DE_INDICE_DE_PIP,
    ARGUMENTOS_DE_PIP_QUE_LEEN_REQUISITOS,
    CLAVE_DE_REQUIRES_COMFYUI,
    EXTENSION_DE_PYTHON,
    FICHERO_DE_CONSTRUCCION,
    FICHERO_DE_INSTALACION,
    FICHERO_DE_PROYECTO,
    FICHERO_DE_REQUISITOS,
    MODULOS_QUE_PONE_COMFYUI,
    NOMBRES_DE_PAQUETE_POR_IMPORTACION,
    ORDENES_DE_PIP,
    PROFUNDIDAD_MAXIMA_DE_REQUISITOS_ANIDADOS,
    QUIEN_ES_EL_NUCLEO,
    SECCION_DE_PYPROJECT_DE_COMFY,
    SUBORDEN_DE_PIP_QUE_INSTALA,
)
from .forma import _arbol, _relativas, _texto
from .registros import RASGO_DE_ENCAJE, Dependencia, Hallazgo, InformeDeLaCasa, Mirada
from .versiones import cumple, evaluar_marca, leer_condicion, leer_version, se_pueden_cumplir_a_la_vez

NOTA_DE_LO_QUE_NO_SE_SABE_LEER_DE_INSTALL = "instala algo que no se puede saber leyendo"
LINEA_DE_LAS_NUEVAS = "dependencias nuevas: sus propias dependencias no se han podido mirar"
LINEA_DE_LAS_OPCIONALES = ("no he mirado las dependencias opcionales de los paquetes instalados: "
                           "el METADATA no dice qué extras se pidieron")

_REQUISITO = re.compile(r"^(?P<nombre>[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(?:\[(?P<extras>[^\]]*)\])?\s*(?P<resto>.*)$")
_COMENTARIO = re.compile(r"\s+#.*$")
_PAQUETE_POR_IMPORTACION = dict(par.split(":") for par in NOMBRES_DE_PAQUETE_POR_IMPORTACION)


def _normal(nombre):
    return re.sub(r"[-_.]+", "-", nombre).lower()


def _dependencia(nombre, condicion="", origen="requirements", fichero=None, linea=None, estado="cumple", nota=None, marca=None):
    return Dependencia(nombre=nombre, condicion=condicion, origen=origen, fichero=fichero, linea=linea, estado=estado, nota=nota, marca=marca)


def _ilegible(texto, nota, origen, fichero, linea):
    return _dependencia(texto, "", origen, fichero, linea, "no_se_supo_leer", nota)


ESTADOS_QUE_NO_SE_COMPARAN = ("no_se_supo_leer", "de_otro_sitio", "no_se_compara")  # lo que se lista y no entra en ninguna comparación
OPCIONES_DE_UNA_RUTA_EDITABLE = ("-e", "--editable")
COMIENZOS_DE_UNA_RUTA_LOCAL = OPCIONES_DE_UNA_RUTA_EDITABLE + (".", "/", "file:")
NOTA_DE_UNA_DIRECCION = "viene de otro sitio: una dirección no tiene versión que comparar (F7)"
NOTA_DE_UN_INDICE_DISTINTO = "viene de otro sitio: un índice de paquetes distinto permite que un paquete salga de otro sitio (F7)"
NOTA_DE_UNA_RUTA_LOCAL = "instala desde una ruta local o editable: no se compara con lo instalado"


def _de_otro_sitio(texto, nota, origen, fichero, linea, condicion=""):
    return _dependencia(texto, condicion, origen, fichero, linea, "de_otro_sitio", nota)


# --- Leer una línea de requisitos (0.5) ---------------------------------------------------------------------

def _leer_requisito(texto, origen, fichero, linea):
    """Una línea como `Pillow[x]>=1,<2 ; sys_platform == "linux"` -> `Dependencia`; lo que no se sabe leer queda así."""
    cuerpo, _, marca = texto.partition(";")
    cuerpo = cuerpo.strip()
    if "://" in cuerpo:
        return _de_otro_sitio(texto, NOTA_DE_UNA_DIRECCION, origen, fichero, linea, cuerpo)
    m = _REQUISITO.match(cuerpo)
    if m is None:
        return _ilegible(texto, "línea que no sé leer", origen, fichero, linea)
    resto = m["resto"].strip()
    if resto.startswith("(") and resto.endswith(")"):
        resto = resto.removeprefix("(").removesuffix(")").strip()
    if leer_condicion(resto) is None:
        return _ilegible(texto, "condición que no sé leer", origen, fichero, linea)
    nota = f"extras: {m['extras'].strip()}" if m["extras"] and m["extras"].strip() else None
    return _dependencia(_normal(m["nombre"]), resto.replace(" ", ""), origen, fichero, linea, nota=nota, marca=marca.strip() or None)


def _dependencias_de_requisitos(ruta, relativas, profundidad, vistas):
    """Las líneas de un fichero de requisitos del zip, siguiendo sus `-r` solo dentro del zip."""
    fichero = relativas.get(ruta)
    texto = _texto(fichero) if fichero is not None else None
    if texto is None:
        return [_ilegible(ruta, "fichero de requisitos que no se pudo leer", "requirements", ruta, None)]
    vistas.add(ruta)
    resultado = []
    for numero, cruda in enumerate(texto.splitlines(), 1):
        linea = cruda.strip()
        if linea.startswith("#"):
            continue
        linea = _COMENTARIO.sub("", linea).strip()
        if not linea:
            continue
        resultado.extend(_una_linea_de_requisitos(linea, ruta, numero, relativas, profundidad, vistas))
    return resultado


def _una_linea_de_requisitos(linea, ruta, numero, relativas, profundidad, vistas):
    for opcion in ARGUMENTOS_DE_PIP_QUE_LEEN_REQUISITOS:
        if linea.startswith(opcion):
            valor = linea[len(opcion):].lstrip("= ").strip()
            destino = posixpath.normpath(posixpath.join(posixpath.dirname(ruta), valor)) if valor else ""
            if not valor or destino not in relativas:  # `relativas` solo tiene lo de dentro del zip: lo absoluto o lo que sale de él no está
                return [_ilegible(linea, "`-r` hacia un fichero que no está en el zip: no se lee", "requirements", ruta, numero)]
            if destino in vistas:
                return []
            if profundidad >= PROFUNDIDAD_MAXIMA_DE_REQUISITOS_ANIDADOS:
                return [_ilegible(linea, "demasiados `-r` anidados: no se sigue", "requirements", ruta, numero)]
            return _dependencias_de_requisitos(destino, relativas, profundidad + 1, vistas)
    for opcion in ARGUMENTOS_DE_INDICE_DE_PIP:
        if linea.startswith(opcion):
            valor = linea[len(opcion):].lstrip("= ").strip()  # `--opcion valor`, `--opcion=valor` o la forma corta pegada
            if not valor:
                return [_ilegible(linea, "opción de índice sin valor", "requirements", ruta, numero)]
            return [_de_otro_sitio(opcion, NOTA_DE_UN_INDICE_DISTINTO, "requirements", ruta, numero, valor)]
    if linea.startswith(COMIENZOS_DE_UNA_RUTA_LOCAL):
        return [_dependencia(linea, "", "requirements", ruta, numero, "no_se_compara", NOTA_DE_UNA_RUTA_LOCAL)]
    if linea.startswith("-"):
        return [_ilegible(linea, "opción de pip que no sé leer", "requirements", ruta, numero)]
    return [_leer_requisito(linea, "requirements", ruta, numero)]


# --- pyproject.toml y setup.py -------------------------------------------------------------------------------

def _toml(texto):
    try:
        datos = tomllib.loads(texto)
    except (ValueError, RecursionError):
        # TOML mal formado, o tan anidado que no cabe: no se adivina nada (N34).
        return None
    return datos if isinstance(datos, dict) else None


def _linea_de(texto, trozo):
    posicion = texto.find(trozo)
    return None if posicion < 0 else texto.count("\n", 0, posicion) + 1


def _dependencias_de_pyproject(texto):
    datos = _toml(texto)
    if datos is None:
        return [_ilegible(FICHERO_DE_PROYECTO, f"{FICHERO_DE_PROYECTO} que no sé leer", "pyproject", FICHERO_DE_PROYECTO, None)]
    proyecto = datos.get("project")
    declaradas = proyecto.get("dependencies") if isinstance(proyecto, dict) else None
    if declaradas is None:
        return []
    if not isinstance(declaradas, list):
        return [_ilegible("dependencies", "`dependencies` no es una lista", "pyproject", FICHERO_DE_PROYECTO, _linea_de(texto, "dependencies"))]
    resultado = []
    for elemento in declaradas:
        if not isinstance(elemento, str):
            resultado.append(_ilegible(str(elemento), "una dependencia que no es texto", "pyproject", FICHERO_DE_PROYECTO, None))
            continue
        resultado.append(_leer_requisito(elemento, "pyproject", FICHERO_DE_PROYECTO, _linea_de(texto, elemento)))
    return resultado


def requires_comfyui_del_nodo(zip_leido):
    """`ZipLeido` -> el `requires-comfyui` de `[tool.comfy]` del `pyproject.toml` de la raíz, o ninguno. No falla."""
    fichero = _relativas(zip_leido).get(FICHERO_DE_PROYECTO)
    texto = _texto(fichero) if fichero is not None else None
    datos = _toml(texto) if texto is not None else None
    tabla = datos
    for clave in SECCION_DE_PYPROJECT_DE_COMFY.strip("[]").split("."):  # `[tool.comfy]` -> tool, comfy
        tabla = tabla.get(clave) if isinstance(tabla, dict) else None
    valor = tabla.get(CLAVE_DE_REQUIRES_COMFYUI) if isinstance(tabla, dict) else None
    return valor if isinstance(valor, str) else None


def _dependencias_de_setup(texto):
    arbol = _arbol(texto)
    if arbol is None:
        return []
    resultado = []
    for nodo in ast.walk(arbol):
        if not isinstance(nodo, ast.Call):
            continue
        for palabra in nodo.keywords:
            if palabra.arg != "install_requires":
                continue
            valor = palabra.value
            if isinstance(valor, (ast.List, ast.Tuple)) and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in valor.elts):
                resultado.extend(_leer_requisito(e.value, FICHERO_DE_CONSTRUCCION, FICHERO_DE_CONSTRUCCION, e.lineno) for e in valor.elts)
            else:
                resultado.append(_ilegible("install_requires", "`install_requires` no es una lista escrita con literales",
                                           FICHERO_DE_CONSTRUCCION, FICHERO_DE_CONSTRUCCION, palabra.value.lineno))
    return sorted(resultado, key=lambda d: d.linea or 0)


# --- install.py: lo que instalaría, sin ejecutarlo (0.6, N39) ----------------------------------------------------

def _nombre_punteado(nodo):
    partes = []
    while isinstance(nodo, ast.Attribute):
        partes.append(nodo.attr)
        nodo = nodo.value
    if not isinstance(nodo, ast.Name):
        return None
    partes.append(nodo.id)
    return ".".join(reversed(partes))


def _piezas_de_texto(nodo):
    """Un texto escrito como literal, suma o f-string -> trozos sueltos; ninguno donde hay algo que solo existe al ejecutar."""
    if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
        return nodo.value.split()
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Add):
        return _piezas_de_texto(nodo.left) + _piezas_de_texto(nodo.right)
    if isinstance(nodo, ast.JoinedStr):
        piezas = []
        for parte in nodo.values:
            piezas.extend(_piezas_de_texto(parte) if isinstance(parte, ast.Constant) else [None])
        return piezas
    return [None]


def _piezas_de_la_orden(nodo):
    if isinstance(nodo, (ast.List, ast.Tuple)):
        piezas = []
        for elemento in nodo.elts:
            if isinstance(elemento, ast.Constant) and isinstance(elemento.value, str):
                piezas.append(elemento.value)
            elif _nombre_punteado(elemento) == "sys.executable":
                piezas.append(sys.executable)
            else:
                piezas.append(None)
        return piezas
    return _piezas_de_texto(nodo)


def _el_ilegible_de_install(linea, nota=NOTA_DE_LO_QUE_NO_SE_SABE_LEER_DE_INSTALL):
    return _ilegible(FICHERO_DE_INSTALACION, nota, FICHERO_DE_INSTALACION, FICHERO_DE_INSTALACION, linea)


def _opcion_de_indice(trozo):
    """El trozo es una opción de índice de `pip` (sola, con `=` o la corta pegada a su valor) -> cuál; si no, ninguno."""
    for opcion in ARGUMENTOS_DE_INDICE_DE_PIP:
        if trozo == opcion or trozo.startswith(opcion + "=") or (not opcion.startswith("--") and trozo.startswith(opcion)):
            return opcion
    return None


def _lo_que_instala(piezas, linea):
    """Los trozos de una orden `pip install …` -> las dependencias que añade (y el ilegible fijo si algo no se puede saber)."""
    resultado = []
    k = 0
    while k < len(piezas):
        p = piezas[k]
        if p is None:
            resultado.append(_el_ilegible_de_install(linea))
            k += 1
        elif p in ARGUMENTOS_DE_PIP_QUE_LEEN_REQUISITOS:
            k += 1 + 1  # la opción y su valor
        elif _opcion_de_indice(p) is not None:
            opcion = _opcion_de_indice(p)
            valor = p[len(opcion):].lstrip("=")
            gastados = 1
            if not valor:
                valor = piezas[k + 1] if k + 1 < len(piezas) else None
                gastados = 1 + 1
            if valor is None:
                resultado.append(_el_ilegible_de_install(linea))
            else:
                resultado.append(_de_otro_sitio(opcion, NOTA_DE_UN_INDICE_DISTINTO, FICHERO_DE_INSTALACION, FICHERO_DE_INSTALACION, linea, valor))
            k += gastados
        elif p.startswith(COMIENZOS_DE_UNA_RUTA_LOCAL):
            valor = piezas[k + 1] if k + 1 < len(piezas) else None
            if p in OPCIONES_DE_UNA_RUTA_EDITABLE:  # la ruta es el trozo que sigue
                resultado.append(_el_ilegible_de_install(linea) if valor is None else
                                 _dependencia(f"{p} {valor}", "", FICHERO_DE_INSTALACION, FICHERO_DE_INSTALACION, linea, "no_se_compara", NOTA_DE_UNA_RUTA_LOCAL))
                k += 1 + 1
            else:
                resultado.append(_dependencia(p, "", FICHERO_DE_INSTALACION, FICHERO_DE_INSTALACION, linea, "no_se_compara", NOTA_DE_UNA_RUTA_LOCAL))
                k += 1
        elif p.startswith("-"):
            k += 1
        else:
            resultado.append(_leer_requisito(p, FICHERO_DE_INSTALACION, FICHERO_DE_INSTALACION, linea))
            k += 1
    return resultado


def dependencias_de_install(texto):
    """Texto de `install.py` -> `Dependencia` de los `pip install` escritos como literales, con origen «install.py».

    Lo que se arma con datos de la ejecución deja una dependencia `no_se_supo_leer` con el reparo fijo. No ejecuta
    nada y no falla.
    """
    arbol = _arbol(texto)
    if arbol is None:
        return [_el_ilegible_de_install(None, f"{FICHERO_DE_INSTALACION} no se pudo leer como árbol: no sé qué instala")]
    llamadas = sorted((n for n in ast.walk(arbol) if isinstance(n, ast.Call) and n.args), key=lambda n: (n.lineno, n.col_offset))
    resultado = []
    for llamada in llamadas:
        piezas = _piezas_de_la_orden(llamada.args[0])
        nombre = _nombre_punteado(llamada.func) or ""
        es_de_pip = any(p in ORDENES_DE_PIP for p in piezas) or nombre.split(".")[0] in ORDENES_DE_PIP
        if es_de_pip and SUBORDEN_DE_PIP_QUE_INSTALA in piezas:
            resultado.extend(_lo_que_instala(piezas[piezas.index(SUBORDEN_DE_PIP_QUE_INSTALA) + 1:], llamada.lineno))
    return resultado


# --- Las dependencias del nodo (0.5, 0.8) ---------------------------------------------------------------------

def _importaciones(relativas):
    """Los `import` de todos los `.py` del zip que no son de la biblioteca estándar ni del propio zip -> `Dependencia`."""
    propios = {ruta.split("/")[0].removesuffix(EXTENSION_DE_PYTHON) for ruta in relativas}
    vistas = {}
    for ruta, fichero in relativas.items():
        texto = _texto(fichero)
        arbol = _arbol(texto) if ruta.endswith(EXTENSION_DE_PYTHON) and texto is not None else None
        if arbol is None:
            continue
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                nombres = [a.name for a in nodo.names]
            elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0 and nodo.module:
                nombres = [nodo.module]
            else:
                continue
            for nombre in nombres:
                raiz = nombre.split(".")[0]
                if raiz in sys.stdlib_module_names or raiz in propios or raiz in MODULOS_QUE_PONE_COMFYUI:
                    continue
                paquete = _normal(_PAQUETE_POR_IMPORTACION.get(raiz, raiz))
                vistas.setdefault(paquete, _dependencia(paquete, "", "import", ruta, nodo.lineno))
    return list(vistas.values())


def dependencias_declaradas(relativas):
    """Los ficheros del zip por su ruta -> las `Dependencia` de `requirements.txt`, `pyproject.toml` y `setup.py` de la raíz. No falla."""
    declaradas = []
    if FICHERO_DE_REQUISITOS in relativas:
        declaradas += _dependencias_de_requisitos(FICHERO_DE_REQUISITOS, relativas, 0, set())
    if FICHERO_DE_PROYECTO in relativas and _texto(relativas[FICHERO_DE_PROYECTO]) is not None:
        declaradas += _dependencias_de_pyproject(_texto(relativas[FICHERO_DE_PROYECTO]))
    if FICHERO_DE_CONSTRUCCION in relativas and _texto(relativas[FICHERO_DE_CONSTRUCCION]) is not None:
        declaradas += _dependencias_de_setup(_texto(relativas[FICHERO_DE_CONSTRUCCION]))
    return declaradas


def dependencias_del_nodo(zip_leido):
    """`ZipLeido` -> lista de `Dependencia` directas: `requirements.txt` (con sus `-r` del zip), `pyproject.toml`,
    las listas literales de `setup.py` y los `pip install` literales de `install.py` (solo los de la raíz).

    Si el nodo no declara nada en ninguno de los tres primeros, cruza sus `import` (origen «import»). No falla.
    """
    relativas = _relativas(zip_leido)
    declaradas = dependencias_declaradas(relativas)
    de_install = []
    if FICHERO_DE_INSTALACION in relativas and _texto(relativas[FICHERO_DE_INSTALACION]) is not None:
        de_install = dependencias_de_install(_texto(relativas[FICHERO_DE_INSTALACION]))
    sin_declarar = [] if declaradas else _importaciones(relativas)
    return declaradas + de_install + sin_declarar


def declara_que_no_pide_nada(zip_leido):
    """`ZipLeido` -> ¿trae un `requirements.txt` sin ninguna línea, o un `dependencies = []`? Quien no trae ninguno de los dos no declara nada. No falla."""
    relativas = _relativas(zip_leido)
    if dependencias_declaradas(relativas):
        return False
    if FICHERO_DE_REQUISITOS in relativas and _texto(relativas[FICHERO_DE_REQUISITOS]) is not None:
        return True
    texto = _texto(relativas[FICHERO_DE_PROYECTO]) if FICHERO_DE_PROYECTO in relativas else None
    proyecto = (_toml(texto) or {}).get("project") if texto is not None else None
    return isinstance(proyecto, dict) and proyecto.get("dependencies") == []


# --- Comparar con la casa (0.8) ---------------------------------------------------------------------------------

def _pide(nombre, texto_de_la_condicion):
    return f"`{nombre}{texto_de_la_condicion}`"


def _leidas(lineas, entorno):
    """Líneas de condiciones de un nodo, del núcleo o de un paquete -> [(nombre, texto de la condición, condición)]; las
    que no aplican aquí (marca falsa) o no se saben leer se saltan."""
    resultado = []
    for linea in lineas:
        d = _leer_requisito(linea, "requirements", None, None)
        if d.estado in ESTADOS_QUE_NO_SE_COMPARAN:
            continue
        if d.marca is not None and evaluar_marca(d.marca, entorno) is not True:
            continue
        resultado.append((d.nombre, d.condicion, leer_condicion(d.condicion)))
    return resultado


def _quien_pide(casa, para_el_informe):
    """Quién exige qué sobre cada paquete: nodos activos, núcleo y paquetes instalados -> {nombre: [(quién, texto, condición)]}."""
    exigencias = {}
    fuentes = [((n.carpeta if para_el_informe else f"tu nodo {n.carpeta}"), n.dependencias) for n in casa.nodos if not n.desactivado]
    fuentes.append((QUIEN_ES_EL_NUCLEO, casa.requisitos_del_nucleo))
    fuentes += [(f"el paquete {p.nombre} instalado", p.requiere) for p in casa.paquetes]
    for quien, lineas in fuentes:
        for nombre, texto, condicion in _leidas(lineas, casa.entorno):
            exigencias.setdefault(nombre, []).append((quien, texto, condicion))
    return exigencias


def comparar_con_la_casa(dependencias, casa):
    """Lista de `Dependencia` y `Casa` -> las mismas con su `estado`, `choca_con`, `cambiar_de` y `cambiar_a`. No falla."""
    instalados = {p.nombre: p for p in casa.paquetes}
    exigencias = _quien_pide(casa, False)
    comparadas = []
    for d in dependencias:
        if d.estado in ESTADOS_QUE_NO_SE_COMPARAN:
            comparadas.append(d)
        elif d.marca is not None and evaluar_marca(d.marca, casa.entorno) is None:
            comparadas.append(replace(d, estado="no_se_supo_leer", nota="marca de entorno que no sé leer"))
        elif d.marca is not None and not evaluar_marca(d.marca, casa.entorno):
            comparadas.append(replace(d, estado="no_aplica_aqui"))
        else:
            comparadas.append(d)
    aplican = [d for d in comparadas if d.estado not in ESTADOS_QUE_NO_SE_COMPARAN + ("no_aplica_aqui",)]
    por_nombre = {}
    for d in aplican:
        por_nombre.setdefault(d.nombre, []).append(d)
    for i, d in enumerate(comparadas):
        if d.estado in ESTADOS_QUE_NO_SE_COMPARAN + ("no_aplica_aqui",):
            continue
        if d.origen == "import" and d.nombre not in instalados:  # un `import` sin declarar no trae condición que comparar
            comparadas[i] = replace(d, estado="se_instalaria")
            continue
        condicion = leer_condicion(d.condicion)
        iguales = [leer_condicion(o.condicion) for o in por_nombre[d.nombre]]
        if len(iguales) > 1 and not se_pueden_cumplir_a_la_vez(iguales):
            pedidas = " y ".join(_pide(o.nombre, o.condicion) for o in por_nombre[d.nombre])
            comparadas[i] = replace(d, estado="choca", choca_con=f"dentro del propio nodo: pide {pedidas}")
            continue
        paquete = instalados.get(d.nombre)
        version = leer_version(paquete.version) if paquete is not None else None
        if paquete is not None and version is None:
            comparadas[i] = replace(d, estado="no_se_supo_leer", nota=f"la versión instalada ({paquete.version}) no sé leerla")
            continue
        if paquete is None:
            estado, cambios = "se_instalaria", {}
        elif cumple(version, condicion):
            comparadas[i] = replace(d, estado="cumple")
            continue
        else:
            estado, cambios = "hay_que_cambiar", {"cambiar_de": paquete.version, "cambiar_a": d.condicion}
        choques = [f"{quien} pide {_pide(d.nombre, texto)}" for quien, texto, otra in exigencias.get(d.nombre, [])
                   if not se_pueden_cumplir_a_la_vez([condicion, otra])]
        if choques:
            comparadas[i] = replace(d, estado="choca", choca_con="; ".join(choques), **cambios)
        else:
            comparadas[i] = replace(d, estado=estado, **cambios)
    return comparadas


def lineas_del_apartado(dependencias):
    """Las líneas con que abre el apartado de compatibilidad del informe: cuántas salen de `install.py` y no se ven en
    ningún `requirements`, y las dos líneas fijas (N35, N36)."""
    declaradas = {d.nombre for d in dependencias if d.origen in ("requirements", "pyproject", FICHERO_DE_CONSTRUCCION)}
    solo_de_install = {d.nombre for d in dependencias if d.origen == FICHERO_DE_INSTALACION and d.estado not in ESTADOS_QUE_NO_SE_COMPARAN} - declaradas
    cuantas = len(solo_de_install)
    primera = (f"{cuantas} dependencia sale de {FICHERO_DE_INSTALACION} y no se ve en ningún {FICHERO_DE_REQUISITOS}" if cuantas == 1
               else f"{cuantas} dependencias salen de {FICHERO_DE_INSTALACION} y no se ven en ningún {FICHERO_DE_REQUISITOS}")
    lineas = [primera]
    if any(d.estado == "se_instalaria" and d.origen != "import" for d in dependencias):
        lineas.append(LINEA_DE_LAS_NUEVAS)
    lineas.append(LINEA_DE_LAS_OPCIONALES)
    return lineas


# --- La mirada (0.7, 0.8) -----------------------------------------------------------------------------------------

def _hallazgo(gravedad, que_es, por_que, normal, abrir, norma, dependencia=None, rasgos=()):
    return Hallazgo(familia="C", gravedad=gravedad, que_es=que_es, por_que_importa=por_que, que_seria_normal=normal, que_abrir=abrir,
                    norma=norma, fichero=dependencia.fichero if dependencia else None,
                    lineas=[dependencia.linea] if dependencia is not None and dependencia.linea else [], rasgos=list(rasgos))


def _hallazgos_de_las_dependencias(dependencias, no_pide_nada):
    hallazgos = []
    dichos = set()
    for d in dependencias:
        escrita = f"{d.nombre}{d.condicion}"
        if d.estado == "choca" and (d.nombre, d.choca_con) not in dichos:
            dichos.add((d.nombre, d.choca_con))
            hallazgos.append(_hallazgo("grave", f"Pide {_pide(d.nombre, d.condicion)} y choca: {d.choca_con}.",
                                       "Instalarlo rompería lo que ya funciona en la casa.", "Que lo que pide quepa con lo instalado.",
                                       "Qué versión de este paquete necesita de verdad.", "N38", d, (RASGO_DE_ENCAJE,)))
        elif d.estado == "hay_que_cambiar":
            hallazgos.append(_hallazgo("reparo", f"Pide cambiar `{d.nombre}` de {d.cambiar_de} a {d.cambiar_a}.",
                                       "Cambiar un paquete instalado puede afectar a todo lo que lo usa.", "Que se conforme con la versión instalada.",
                                       "Por qué necesita otra versión.", "N38", d))
        elif d.estado == "no_se_supo_leer":
            hallazgos.append(_hallazgo("reparo", f"No he sabido leerla: {d.nota or 'línea ilegible'} ({escrita or d.nombre}).",
                                       "Lo que no se sabe leer no se puede dar por compatible.", "Líneas de requisitos normales.",
                                       "La línea indicada.", "N34", d))
        elif d.estado == "de_otro_sitio":
            hallazgos.append(_hallazgo("reparo", f"La dependencia {d.nota} ({d.nombre if d.condicion in d.nombre else f'{d.nombre} {d.condicion}'}).",
                                       "Un paquete que sale de otro sitio puede no ser el que se cree.", "Paquetes del índice oficial.",
                                       "La línea indicada.", "N34", d))
        elif d.estado == "no_se_compara":
            hallazgos.append(_hallazgo("nota", f"Esta línea {d.nota} ({d.nombre}).",
                                       "Lo que se instala desde una ruta local no se puede comparar con lo ya instalado.", "Dependencias con nombre y versión.",
                                       "La línea indicada.", "N34", d))
        elif d.estado == "se_instalaria" and d.origen == "import":
            hallazgos.append(_hallazgo("nota", f"Importa `{d.nombre}` sin declararlo y no está instalado: lo más probable es que ya venga con ComfyUI.",
                                       "Si no viniera, el nodo fallaría al cargar.", "Declarar lo que importa.", "El `import` indicado.", "N36", d))
    importa = any(d.origen == "import" for d in dependencias)
    if importa and no_pide_nada:
        hallazgos.append(_hallazgo("nota", "El nodo declara que no pide ninguna dependencia, pero importa paquetes que no trae.",
                                   "Cuenta con que ya estén instalados.", "Que todos los que importa estén en la casa.", "El apartado «Compatibilidad»: dice si están.", "N36"))
    elif importa:
        hallazgos.append(_hallazgo("nota", "El nodo no declara dependencias (ni requirements ni pyproject): puede importar paquetes que no declare.",
                                   "No se sabe qué instalará ni qué pide.", "Un requirements.txt o un pyproject.toml.", "El zip.", "N36"))
    return hallazgos


def _hallazgo_de_requires_comfyui(requires_comfyui, casa):
    if requires_comfyui is None:
        return []
    condicion = leer_condicion(requires_comfyui)
    version = leer_version(casa.version_del_nucleo) if casa.version_del_nucleo else None
    if condicion is None:
        return [_hallazgo("reparo", f"`{CLAVE_DE_REQUIRES_COMFYUI}` ({requires_comfyui}) no he sabido leerlo.", "No se sabe si el nodo admite esta versión de ComfyUI.",
                          "Una condición como `>=0.3`.", "`[tool.comfy]` del pyproject.toml.", "N34")]
    if version is None:
        return [_hallazgo("reparo", f"`{CLAVE_DE_REQUIRES_COMFYUI}` pide `{requires_comfyui}` y no he podido leer la versión del núcleo.",
                          "No se sabe si el nodo admite esta versión de ComfyUI.", "Una casa leída entera.", "El núcleo de ComfyUI.", "N38")]
    if cumple(version, condicion):
        return []
    return [_hallazgo("grave", f"`{CLAVE_DE_REQUIRES_COMFYUI}` pide `{requires_comfyui}` y el núcleo es la {casa.version_del_nucleo}: no la admite.",
                      "El nodo declara que no funciona con esta versión de ComfyUI.", "Que admita la versión instalada.",
                      "`[tool.comfy]` del pyproject.toml.", "N38", None, (RASGO_DE_ENCAJE,))]


def mirada_de_compatibilidad(dependencias, casa, requires_comfyui, no_pide_nada=False):
    """Lista de `Dependencia` (ya comparadas), `Casa`, `requires-comfyui` y si el nodo declara que no pide nada -> `Mirada` de compatibilidad. No falla.

    Un choque es grave y lleva el rasgo «encaje» (regla 5 de 0.7); cambiar un paquete instalado o una línea que no se sabe
    leer, un reparo. La mirada queda parcial si la casa no se leyó entera o si `install.py` instala algo que no se sabe.
    """
    hallazgos = _hallazgos_de_las_dependencias(dependencias, no_pide_nada) + _hallazgo_de_requires_comfyui(requires_comfyui, casa)
    motivos = []
    if casa.es_parcial or casa.no_leido:
        motivos.append("la casa no se leyó entera: " + "; ".join(f"{que} ({motivo})" for que, motivo in casa.no_leido))
    if any(d.origen == FICHERO_DE_INSTALACION and d.estado == "no_se_supo_leer" and d.nota and "instala" in d.nota for d in dependencias):
        motivos.append("la compatibilidad de este nodo está incompleta por esto: " + NOTA_DE_LO_QUE_NO_SE_SABE_LEER_DE_INSTALL)
    return Mirada(nombre="compatibilidad", estado="parcial" if motivos else "hecha", motivo=" · ".join(motivos) or None, hallazgos=hallazgos)


# --- El informe de la casa (0.10) -------------------------------------------------------------------------------------

def informe_de_la_casa(casa):
    """`Casa` -> `InformeDeLaCasa`: versiones, nodos activos y desactivados, y los choques que ya hay. No falla."""
    activos = [n for n in casa.nodos if not n.desactivado]
    instalados = {p.nombre: p for p in casa.paquetes}
    exigencias = _quien_pide(casa, True)
    no_leido = list(casa.no_leido)
    choques = []
    for i, nodo in enumerate(activos):
        for linea in nodo.dependencias:
            if linea.strip().startswith(COMIENZOS_DE_UNA_RUTA_LOCAL):
                continue  # leída, pero sin versión que comparar: no es una línea que no se supiera leer
            d = _leer_requisito(linea, "requirements", None, None)
            if d.estado == "no_se_supo_leer":
                no_leido.append((f"una condición de {nodo.carpeta}", f"{linea}: {d.nota}"))
                continue
            if d.estado in ESTADOS_QUE_NO_SE_COMPARAN:
                continue  # leída, pero sin versión que comparar: no es una línea que no se supiera leer
            if d.marca is not None and evaluar_marca(d.marca, casa.entorno) is not True:
                continue
            condicion = leer_condicion(d.condicion)
            paquete = instalados.get(d.nombre)
            version = leer_version(paquete.version) if paquete is not None else None
            if version is not None and not cumple(version, condicion):
                choques.append(f"{nodo.carpeta} pide {_pide(d.nombre, d.condicion)}; instalado: {d.nombre} {paquete.version}")
            for quien, texto, otra in exigencias.get(d.nombre, []):
                otro_nodo = next((m for m in activos if m.carpeta == quien), None)
                if otro_nodo is not None and activos.index(otro_nodo) <= i:
                    continue  # cada pareja de nodos se dice una sola vez
                if quien != nodo.carpeta and not se_pueden_cumplir_a_la_vez([condicion, otra]):
                    choques.append(f"{nodo.carpeta} pide {_pide(d.nombre, d.condicion)}; {quien} pide {_pide(d.nombre, texto)}")
    paquetes_no_leidos = casa.de_donde_el_entorno is None or any(que in ("los paquetes instalados", "entorno de Python") for que, _ in casa.no_leido)
    return InformeDeLaCasa(version_del_nucleo=casa.version_del_nucleo, version_de_la_interfaz=casa.version_de_la_interfaz,
                           version_de_python=casa.version_de_python, nodos=activos,
                           desactivados=[n for n in casa.nodos if n.desactivado], choques=choques, no_leido=no_leido,
                           es_parcial=casa.es_parcial, de_donde_el_nucleo=casa.de_donde_el_nucleo, de_donde_el_entorno=casa.de_donde_el_entorno,
                           paquetes=None if paquetes_no_leidos else list(casa.paquetes), por_que_no_se_leyo=_por_que_no_se_leyo(casa, paquetes_no_leidos))


def _por_que_no_se_leyo(casa, paquetes_no_leidos):
    """Las versiones que faltan (`nucleo`, `interfaz`, `python`) -> el motivo de cada una, sacado de lo que la lectura de la casa dejó dicho."""
    motivos = dict(casa.no_leido)
    faltan = {}
    if casa.version_del_nucleo is None:
        faltan["nucleo"] = motivos.get("la versión del núcleo") or motivos.get("núcleo de ComfyUI") or "no se pudo leer"
    if casa.version_de_la_interfaz is None:
        faltan["interfaz"] = "los paquetes del entorno no se leyeron" if paquetes_no_leidos else "el paquete de la interfaz no está en el entorno"
    if casa.version_de_python is None:
        faltan["python"] = motivos.get("entorno de Python") or "el entorno no la dice"
    return faltan
