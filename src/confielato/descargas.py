# SPDX-License-Identifier: GPL-3.0-or-later
"""Descargas de lo que no viene en el zip (0.12, F4) y cargas de *pickle* (N27, N28).

La escalera de 0.12: qué se baja, de quién, si está fijado y qué se hace con ello (N24). Todo se lee del árbol
del código, sin ejecutar nada y sin descargar nada (N32).

El camino de una descarga (D1 a D9):
  - `encontrar_descargas` hace D1 a D3: recoge la llamada, saca la dirección y ve si está escrita en el código.
  - `valorar_carga` hace D8: la versión de `torch` decide si una carga protege.
  - `relacionar_cargas_y_descargas` une cada carga con la descarga del mismo fichero (N29).
  - `clasificar_descarga` hace D4 a D7 y D9: qué es, de quién, si está fijada, qué hace el código y la gravedad.
  - `hallazgos_de_descargas` escribe una fila por dirección y el párrafo «Dónde he puesto la raya».
Se llaman en este orden: la gravedad (D9) necesita lo que valoró D8.

Tipos: `Descarga` y `Carga` viven en `registros.py` (2.1)."""
import ast
import ipaddress
import re
import string
from urllib.parse import urlsplit

from .ajustes import (
    ANFITRION_DE_LOS_FICHEROS_DE_UNA_PUBLICACION,
    ANFITRIONES_DE_GISTS,
    ANFITRIONES_LOCALES,
    ANFITRIONES_QUE_PONEN_LA_REFERENCIA_TRAS_EL_REPOSITORIO,
    ARGUMENTO_DE_CARGA_PROTEGIDA,
    ARGUMENTO_DE_REVISION,
    ARGUMENTO_DEL_MODULO_DE_PICKLE,
    ARGUMENTO_DEL_NOMBRE_DEL_FICHERO,
    ARGUMENTO_QUE_ABRE_LA_PUERTA_A_CODIGO_REMOTO,
    ARGUMENTOS_QUE_LLEVAN_LA_DIRECCION,
    ATRIBUTOS_QUE_ESCRIBEN_O_BORRAN,
    CARGA_QUE_DEPENDE_DE_LA_VERSION,
    EXTENSIONES_DE_CODIGO,
    EXTENSIONES_DE_DATOS,
    EXTENSIONES_DE_PESOS_CON_PICKLE,
    LARGO_DE_UN_COMMIT_COMPLETO,
    LARGO_MAXIMO_DE_UNA_EVIDENCIA,
    LLAMADAS_QUE_BAJAN_UN_FICHERO,
    LLAMADAS_QUE_BAJAN_UN_REPOSITORIO,
    LLAMADAS_QUE_BAJAN_Y_EJECUTAN_CODIGO,
    LLAMADAS_QUE_CARGAN_CODIGO,
    LLAMADAS_QUE_EJECUTAN_PROGRAMAS,
    LLAMADAS_QUE_LEEN_UNA_DIRECCION,
    LUGAR_DEL_MODULO_DE_PICKLE_EN_TORCH_LOAD,
    NOMBRE_DE_LLAMADA_QUE_BAJA_UN_MODELO,
    NOMBRES_QUE_EJECUTAN_TEXTO,
    ORDENES_QUE_BAJAN_E_INSTALAN,
    PALABRA_DE_RUTA_DE_UN_ARBOL,
    PALABRA_DE_RUTA_DE_UN_FICHERO_DEL_HUB,
    PALABRAS_DE_RUTA_QUE_ANUNCIAN_UNA_REFERENCIA,
    REFERENCIA_QUE_SE_TOMA_SI_NO_SE_DICE,
    SEGMENTOS_QUE_NOMBRAN_UN_REPOSITORIO,
    SITIOS_DE_GITHUB,
    SITIOS_DE_PESOS,
    VERSION_DE_TORCH_CON_CARGA_PROTEGIDA_POR_DEFECTO,
)
from .importaciones import nombre_escrito, traducir_llamada
from .registros import ILEGIBLE, Descarga, Hallazgo
from .versiones import leer_version

_MODULO_DEL_HUB = "huggingface_hub"  # el módulo de las descargas de Hugging Face: ahí, la dirección se arma con el repositorio
_ESQUEMAS = ("http", "https")  # lo que se toma por una dirección de internet
_GRAVEDADES = ("nota", "reparo", "grave")  # de menos a más
_QUE_ES = {"dato": "un dato", "pesos_con_pickle": "unos pesos con *pickle* (cargarlos ejecuta lo que lleven)",
           "codigo": "código o un programa", "desconocido": "algo de lo que no se sabe qué clase de fichero es"}
_DE_QUIEN = {"propio": "del propio nodo", "tercero": "de un tercero", "sitio_de_pesos": "de un sitio de pesos",
             "desconocido": "de un anfitrión desconocido o una dirección IP"}
_QUE_HACE = {"guardar": "lo guarda", "cargar": "lo carga", "ejecutar": "lo ejecuta o lo instala",
             "no_se_sabe": "no se sabe qué hace con ello"}
_PARRAFO_DE_LA_RAYA = (
    "Dónde he puesto la raya. Ningún anfitrión es «habitual» por sí solo: en GitHub y en los sitios de pesos cualquiera "
    "publica lo que quiera, también ficheros que ejecutan código. La gravedad de una descarga no sale del dominio sino de "
    "cuatro preguntas: qué se baja (un dato, unos pesos con *pickle*, código o un programa, o algo que no se sabe), de quién "
    "(del propio nodo, de un tercero, de un sitio de pesos o de un anfitrión desconocido o una IP), si está fijada (solo un "
    "commit completo no puede cambiar de contenido; una rama, una etiqueta o `latest` sí) y qué hace el código con ello "
    "(guardarlo, cargarlo o ejecutarlo). Código que se ejecuta: grave; código que solo se baja: reparo, y grave si el "
    "anfitrión es desconocido. Pesos con *pickle* cargados sin protección: grave; solo bajados: reparo; cargados con "
    "protección: nota. Un dato: nota, y grave si se ejecutara. Lo que no se sabe qué es: reparo, y grave si se ejecuta. Una "
    "referencia móvil sube un escalón cuando lo bajado es código o *pickle*; ser del propio nodo lo baja un escalón (en los "
    "pesos con *pickle*, solo si está fijada). Una dirección que no está escrita en el código es reparo como mínimo, nunca "
    "nota. Si la regla te parece mal, la fila lleva el caso delante para discrepar. ConFielato no ha descargado nada de "
    "esas direcciones: solo las ha leído en el código.")


def esta_fijada(referencia):
    """Referencia (texto o ninguno) -> verdadero solo si es un commit completo (N25).

    Un commit completo son `LARGO_DE_UN_COMMIT_COMPLETO` caracteres hexadecimales ASCII. Una rama, una etiqueta,
    `latest`, un commit abreviado o uno de más caracteres pueden cambiar de contenido o no se pueden dar por fijos:
    no cuentan. Lo que no es un texto tampoco."""
    return (isinstance(referencia, str) and len(referencia) == LARGO_DE_UN_COMMIT_COMPLETO
            and all(c in string.hexdigits for c in referencia))


# --- D1 a D3: encontrar las descargas -------------------------------------------------------------------------

def _coincide(nombre, patrones):
    """Un nombre completo frente a una lista de patrones: un `*` al final quiere decir «cualquier nombre que empiece así»."""
    return any(nombre.startswith(p[:-1]) if p.endswith("*") else nombre == p for p in patrones)


def _posicion(nodo):
    return nodo.lineno, nodo.col_offset


def _piezas(nodo):
    """Nodo de un texto -> lista de trozos: el texto literal, o ninguno donde va algo que no se sabe."""
    if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
        return [nodo.value]
    if isinstance(nodo, ast.JoinedStr):
        return [v.value if isinstance(v, ast.Constant) else None for v in nodo.values]
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Add):
        return _piezas(nodo.left) + _piezas(nodo.right)
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Mod):
        delante = _piezas(nodo.left)[0]
        return [delante.partition("%")[0], None] if isinstance(delante, str) else [None]
    return [None]


def _partes(nodo):
    """Nodo -> (el texto entero si es un literal, la parte literal de delante, la parte literal de detrás)."""
    if nodo is None:
        return None, "", ""
    piezas = _piezas(nodo)
    if None not in piezas:
        texto = "".join(piezas)
        return texto, texto, ""
    delante = "".join(piezas[:piezas.index(None)])
    detras = []
    for pieza in reversed(piezas):
        if pieza is None:
            break
        detras.append(pieza)
    return None, delante, "".join(reversed(detras))


def _resumen(nodo):
    return ast.unparse(nodo)[:LARGO_MAXIMO_DE_UNA_EVIDENCIA]


def _argumento(llamada, nombres, lugar):
    """El argumento que se llama de alguna de estas maneras, o el que está en el lugar `lugar` (desde 0) sin nombre."""
    for clave in llamada.keywords:
        if clave.arg in nombres:
            return clave.value
    antes = llamada.args[:lugar + 1]
    if len(antes) > lugar and not any(isinstance(a, ast.Starred) for a in antes):
        return antes[lugar]
    return None


def _literal(nodo):
    """El valor de un literal, o `ILEGIBLE` (también si el argumento falta: nadie lo distingue)."""
    return nodo.value if isinstance(nodo, ast.Constant) else ILEGIBLE


def _es_local(texto):
    """Una ruta (`./modelo`, `/casa/modelo`, `~/modelo`): no se baja de ninguna parte."""
    return texto.startswith((".", "/", "~", "\\"))


def _direccion_del_hub(sitio, repo, fichero, revision):
    """Repositorio, fichero y revisión (nodos o ninguno) -> (dirección, prefijo, sufijo, expresión).

    Una llamada de Hugging Face no lleva la dirección: la lleva el repositorio. Se arma la que sería, para clasificarla
    igual que cualquier otra. Un repositorio que es una ruta local no se baja de ninguna parte: dirección `ILEGIBLE`."""
    base = f"https://{sitio}/"
    nombre, _, _ = _partes(repo)
    archivo, _, sufijo_del_archivo = _partes(fichero)
    expresion = " , ".join(_resumen(n) for n in (repo, fichero, revision) if n is not None)
    if nombre is None:
        return None, base, sufijo_del_archivo, expresion
    if _es_local(nombre):
        return ILEGIBLE, "", "", ""
    if revision is None and fichero is None:
        return base + nombre, "", "", ""
    valor = _literal(revision)
    referencia = REFERENCIA_QUE_SE_TOMA_SI_NO_SE_DICE if revision is None else (valor if isinstance(valor, str) else "?")
    destino = base + nombre + "/" + PALABRA_DE_RUTA_DE_UN_FICHERO_DEL_HUB + "/" + referencia
    if archivo is not None:
        return destino + "/" + archivo, "", "", ""
    if fichero is not None:  # un nombre de fichero que se calcula
        return None, base, sufijo_del_archivo, expresion
    return destino, "", "", ""


def _direccion_de_un_texto(nodo):
    """Nodo con una dirección -> (dirección, prefijo, sufijo, expresión); una dirección escrita no lleva expresión."""
    texto, delante, detras = _partes(nodo)
    if texto is not None:
        return texto, "", "", ""
    return None, delante, detras, _resumen(nodo)


def _es_una_direccion(texto):
    return urlsplit(texto).scheme in _ESQUEMAS


def _orden_que_baja(llamada):
    """Llamada que lanza un programa -> (dirección escrita o ninguna, expresión) si su texto baja código y lo instala."""
    trozos = [c.value for a in llamada.args for c in ast.walk(a) if isinstance(c, ast.Constant) and isinstance(c.value, str)]
    junto = " ".join(trozos)
    if not any(orden in junto for orden in ORDENES_QUE_BAJAN_E_INSTALAN):
        return None
    encontrada = re.search(r"(?:git\+)?(https?://[^\s'\"]+)", junto)
    resumen = " , ".join(_resumen(a) for a in llamada.args)
    return (encontrada.group(1), "") if encontrada else (None, resumen)


def _fichero_hace(llamadas, tabla):
    """Llamadas de un fichero -> (si escribe lo que lee, si ejecuta algo). Es lo que se sabe de «qué hace el código»."""
    escribe = ejecuta = False
    for llamada in llamadas:
        escrito = nombre_escrito(llamada.func)
        if escrito is None:
            continue
        escribe = escribe or escrito.rsplit(".", 1)[-1] in ATRIBUTOS_QUE_ESCRIBEN_O_BORRAN
        nombres = traducir_llamada(escrito, tabla).nombres
        ejecuta = ejecuta or escrito in NOMBRES_QUE_EJECUTAN_TEXTO or any(
            _coincide(n, LLAMADAS_QUE_CARGAN_CODIGO) or _coincide(n, LLAMADAS_QUE_EJECUTAN_PROGRAMAS) for n in nombres)
    return escribe, ejecuta


def _fila_de_una_llamada(llamada, nombre, escrito, escribe):
    """Una llamada y uno de sus nombres completos -> (dirección, prefijo, sufijo, expresión, lo que ya dice la llamada) o ninguna."""
    direccion_nodo = _argumento(llamada, ARGUMENTOS_QUE_LLEVAN_LA_DIRECCION, 0)
    fichero_nodo = _argumento(llamada, (ARGUMENTO_DEL_NOMBRE_DEL_FICHERO,), 1)
    revision_nodo = _argumento(llamada, (ARGUMENTO_DE_REVISION,), len(llamada.args))
    sitio = SITIOS_DE_PESOS[0]
    if nombre in LLAMADAS_QUE_BAJAN_UN_FICHERO and nombre.partition(".")[0] == _MODULO_DEL_HUB:
        return (*_direccion_del_hub(sitio, direccion_nodo, fichero_nodo, revision_nodo), {})
    if nombre in LLAMADAS_QUE_BAJAN_UN_REPOSITORIO or escrito.rsplit(".", 1)[-1] == NOMBRE_DE_LLAMADA_QUE_BAJA_UN_MODELO:
        return (*_direccion_del_hub(sitio, direccion_nodo, None, revision_nodo), {})
    if nombre in LLAMADAS_QUE_BAJAN_UN_FICHERO or (nombre in LLAMADAS_QUE_LEEN_UNA_DIRECCION and escribe):
        direccion, prefijo, sufijo, expresion = _direccion_de_un_texto(direccion_nodo) if direccion_nodo is not None else (None, "", "", "")
        if direccion_nodo is None or (direccion is not None and not _es_una_direccion(direccion)):
            return None  # sin dirección o una ruta que no es de internet
        return direccion, prefijo, sufijo, expresion, {}
    if nombre in LLAMADAS_QUE_BAJAN_Y_EJECUTAN_CODIGO:
        if _literal(_argumento(llamada, ("source",), len(llamada.args))) == "local":
            return None
        texto, _delante, _ = _partes(direccion_nodo)
        github = f"https://{SITIOS_DE_GITHUB[0]}/"
        ya_dice = {"que_es": "codigo", "que_hace": "ejecutar"}
        if texto is None:
            return None, github, "", _resumen(direccion_nodo) if direccion_nodo is not None else "", ya_dice
        repo, _, referencia = texto.partition(":")
        if _es_local(repo):
            return None
        referencia = referencia or REFERENCIA_QUE_SE_TOMA_SI_NO_SE_DICE
        return github + repo + "/" + PALABRA_DE_RUTA_DE_UN_ARBOL + "/" + referencia, "", "", "", ya_dice
    if _coincide(nombre, LLAMADAS_QUE_EJECUTAN_PROGRAMAS):
        orden = _orden_que_baja(llamada)
        if orden is not None:
            return orden[0], "", "", orden[1], {"que_es": "codigo", "que_hace": "ejecutar"}
    return None


def _fila(llamada, tabla, ruta, escribe, ejecuta):
    """Una llamada -> la `Descarga` que es (con lo que se sabe sin clasificar), o ninguna."""
    escrito = nombre_escrito(llamada.func)
    if escrito is None:
        return None
    fila = None
    for nombre in traducir_llamada(escrito, tabla).nombres or ("",):
        fila = _fila_de_una_llamada(llamada, nombre, escrito, escribe)
        if fila is not None:
            break
    if fila is None:
        return None
    direccion, prefijo, sufijo, expresion, ya_dice = fila
    if direccion is ILEGIBLE:
        return None  # una ruta local: no se baja de ninguna parte
    remoto = _literal(_argumento(llamada, (ARGUMENTO_QUE_ABRE_LA_PUERTA_A_CODIGO_REMOTO,), len(llamada.args))) is True
    if remoto:
        ya_dice = {"que_es": "codigo", "que_hace": "ejecutar"}
    return Descarga(fichero=ruta, linea=llamada.lineno, lineas=[llamada.lineno], el_fichero_ejecuta=ejecuta,
                    direccion=direccion, prefijo=prefijo, sufijo=sufijo, expresion=expresion,
                    con_codigo_remoto=remoto, **ya_dice)


def _juntar(filas):
    """Una sola fila por dirección, o por expresión si no está escrita (N30), con todas sus líneas."""
    juntas = {}
    for fila in filas:
        clave = fila.direccion if fila.direccion is not None else (None, fila.expresion)
        if clave not in juntas:
            juntas[clave] = fila
            continue
        otra = juntas[clave]
        otra.lineas = sorted(set(otra.lineas) | set(fila.lineas))
        otra.con_codigo_remoto = otra.con_codigo_remoto or fila.con_codigo_remoto
        if fila.que_hace == "ejecutar":
            otra.que_hace = "ejecutar"
    return list(juntas.values())


def encontrar_descargas(arbol, tabla, ruta):
    """Árbol, tabla de importaciones y ruta de un fichero -> lista de `Descarga` (D1 a D3). No falla.

    Una descarga es una llamada a una de las listas de 0.13 (`LLAMADAS_QUE_BAJAN_*`, `from_pretrained`, una orden que
    clona o instala, y `urlopen` o `requests.get` si el fichero escribe lo que lee). La dirección sale del
    argumento; si no es un literal, la fila lleva `direccion` ninguno, la expresión resumida y la parte literal que
    tenga (N30). La misma dirección o expresión en varios sitios es una fila con todas sus líneas."""
    if arbol is None:
        return []
    llamadas = sorted((n for n in ast.walk(arbol) if isinstance(n, ast.Call)), key=_posicion)
    escribe, ejecuta = _fichero_hace(llamadas, tabla)
    filas = [f for f in (_fila(c, tabla, ruta, escribe, ejecuta) for c in llamadas) if f is not None]
    return _juntar(filas)


# --- D4 a D7: qué es, de quién, si está fijada y qué hace -------------------------------------------------------

def _ruta_de(descarga):
    """Dirección completa o su parte literal -> (anfitrión en minúsculas, segmentos de la ruta, sin consulta)."""
    texto = descarga.direccion if descarga.direccion is not None else descarga.prefijo
    partes = urlsplit(texto)
    return partes.hostname or "", [s for s in partes.path.split("/") if s]


def _clase_de(texto):
    ruta = urlsplit(texto).path.lower() if "://" in texto else texto.lower()
    if ruta.endswith(tuple(EXTENSIONES_DE_CODIGO)):
        return "codigo"
    if ruta.endswith(tuple(EXTENSIONES_DE_PESOS_CON_PICKLE)):
        return "pesos_con_pickle"
    if ruta.endswith(tuple(EXTENSIONES_DE_DATOS)):
        return "dato"
    return "desconocido"


def _que_es(descarga):
    """D4: por la extensión visible en el código. Lo que la llamada ya dice de sí misma (un programa) se respeta."""
    if descarga.que_es != "desconocido":
        return descarga.que_es
    return _clase_de(descarga.direccion if descarga.direccion is not None else descarga.sufijo)


def _de_quien(descarga, repositorio_confirmado):
    """D5: del anfitrión y, en GitHub, de la cuenta."""
    anfitrion, segmentos = _ruta_de(descarga)
    try:
        ipaddress.ip_address(anfitrion)
        return "desconocido"  # una dirección IP
    except ValueError:
        pass  # no es una IP: se sigue por el nombre del anfitrión
    if anfitrion in ANFITRIONES_LOCALES:
        return "desconocido"
    if anfitrion in SITIOS_DE_PESOS:
        return "sitio_de_pesos"
    if anfitrion == ANFITRION_DE_LOS_FICHEROS_DE_UNA_PUBLICACION:
        return "desconocido"
    if anfitrion in ANFITRIONES_DE_GISTS:
        return "tercero"
    if anfitrion in SITIOS_DE_GITHUB:
        cuenta = "/".join(segmentos[:SEGMENTOS_QUE_NOMBRAN_UN_REPOSITORIO]).lower()
        return "propio" if repositorio_confirmado and cuenta == str(repositorio_confirmado).lower() else "tercero"
    return "desconocido"


def _referencia(descarga):
    """La rama, etiqueta o commit de la dirección, o ninguna si no la dice."""
    if descarga.direccion is None:
        return None
    anfitrion, segmentos = _ruta_de(descarga)
    if anfitrion in ANFITRIONES_QUE_PONEN_LA_REFERENCIA_TRAS_EL_REPOSITORIO:
        return segmentos[len(segmentos[:SEGMENTOS_QUE_NOMBRAN_UN_REPOSITORIO])] if len(segmentos) > len(segmentos[:SEGMENTOS_QUE_NOMBRAN_UN_REPOSITORIO]) else None
    for i, segmento in enumerate(segmentos):
        if segmento in PALABRAS_DE_RUTA_QUE_ANUNCIAN_UNA_REFERENCIA and i + 1 < len(segmentos):
            siguiente = segmentos[i + 1]
            for extension in EXTENSIONES_DE_CODIGO:  # `archivo/<commit>.zip`: la referencia no lleva la extensión
                siguiente = siguiente.removesuffix(extension)
            return siguiente
    return None


def _subir(gravedad, escalones):
    """Mueve la gravedad `escalones` (con signo), sin salirse de nota ni de grave."""
    nuevo = min(max(_GRAVEDADES.index(gravedad) + escalones, 0), len(_GRAVEDADES) - 1)
    return _GRAVEDADES[nuevo]


def _cargas_de(descarga, cargas):
    """Las cargas que se relacionaron con esta descarga y, si no tiene ninguna, las que no se relacionaron con ninguna."""
    suyas = [c for c in cargas if c.relacionada_con is descarga]
    if suyas:
        return suyas, False
    sueltas = [c for c in cargas if c.relacionada_con is None]
    return sueltas, bool(sueltas)


def _la_mas_estricta(cargas):
    """Entre varias cargas, la que no protege (lo desconocido tampoco protege); si todas protegen, la primera."""
    return next((c for c in cargas if c.protegida is not True), cargas[0])


def clasificar_descarga(descarga, version_de_torch, repositorio_confirmado, cargas=()):
    """`Descarga`, versión de `torch` y repositorio U (`propietario/repo` o ninguno) -> la misma, con la gravedad y la regla.

    D4 a D7 y D9. `cargas` son las ya valoradas y relacionadas (`valorar_carga`, `relacionar_cargas_y_descargas`):
    unos pesos con *pickle* que se cargan sin protección son graves; con protección, un dato. No falla."""
    descarga.que_es = _que_es(descarga)
    descarga.de_quien = _de_quien(descarga, repositorio_confirmado)
    descarga.fijada = esta_fijada(_referencia(descarga))
    descarga.sin_relacionar = False
    carga = None
    if descarga.que_es == "pesos_con_pickle":
        candidatas, descarga.sin_relacionar = _cargas_de(descarga, cargas)
        if candidatas:
            carga = _la_mas_estricta(candidatas)
            descarga.que_hace = "cargar"
    elif descarga.que_es == "codigo" and descarga.el_fichero_ejecuta:
        descarga.que_hace = "ejecutar"
    descarga.carga_aplicada = carga
    descarga.gravedad, descarga.regla = _gravedad(descarga, carga, version_de_torch)
    return descarga


def _base(descarga, carga, version_de_torch):
    """La tabla de 0.12 (la raya): (gravedad de partida, lo que se dice de ella)."""
    ejecuta = descarga.que_hace == "ejecutar"
    desconocido = descarga.de_quien == "desconocido"
    if descarga.que_es == "codigo":
        dicho = "código que se ejecuta o se instala" if ejecuta else "código que solo se baja"
        return ("grave" if ejecuta or desconocido else "reparo"), dicho + (", de un anfitrión desconocido" if desconocido and not ejecuta else "")
    if descarga.que_es == "pesos_con_pickle":
        if carga is None:
            return "reparo", "pesos con *pickle* que solo se bajan: nada en este fichero los carga"
        if carga.protegida is True:
            return "nota", "pesos con *pickle* que se cargan con protección: se tratan como un dato"
        return "grave", "pesos con *pickle* que se cargan sin protección: " + _frase_de_la_carga(carga, version_de_torch)
    if descarga.que_es == "dato":
        if ejecuta:
            return "grave", "un dato que se ejecuta sería código disfrazado"
        return ("reparo" if desconocido else "nota"), "un dato" + (" de un anfitrión desconocido" if desconocido else "")
    return ("grave" if ejecuta else "reparo"), "no se sabe qué se baja" + (" y se ejecuta" if ejecuta else ": nunca una nota")


def _gravedad(descarga, carga, version_de_torch):
    """D9: la tabla de 0.12, los dos modificadores y los casos que mandan sobre ella. Devuelve (gravedad, regla)."""
    gravedad, dicho = _base(descarga, carga, version_de_torch)
    pasos = [dicho]
    if not descarga.fijada and descarga.que_es in ("codigo", "pesos_con_pickle"):
        gravedad = _subir(gravedad, 1)
        pasos.append("referencia móvil: puede cambiar sin que cambie el nodo, sube un escalón")
    if descarga.de_quien == "propio":
        if descarga.que_es != "pesos_con_pickle" or descarga.fijada:
            gravedad = _subir(gravedad, -1)
            pasos.append("del propio nodo: baja un escalón" + (" (se actualiza solo)" if not descarga.fijada and descarga.que_es == "codigo" else ""))
        else:
            pasos.append("del propio nodo, pero sin un commit completo: no baja")
    if descarga.con_codigo_remoto:
        gravedad = "reparo" if descarga.fijada else "grave"
        pasos.append("`trust_remote_code=True`: " + ("reparo, fija la revisión a un commit completo"
                                                      if descarga.fijada else "grave, se ejecutaría lo que haya el día que se use"))
    if descarga.direccion is None:
        gravedad = max(gravedad, "reparo", key=_GRAVEDADES.index)
        pasos.append("dirección no escrita en el código: se calcula en " + ", ".join(
            f"`{descarga.fichero}:{linea}`" for linea in descarga.lineas) + f" (`{descarga.expresion}`); "
                     "no se puede saber de dónde baja leyendo, y no baja de reparo")
    if descarga.sin_relacionar:
        pasos.append("la carga no se ha podido relacionar con esta descarga: se toma la más estricta")
    return gravedad, "; ".join(pasos) + f". Resultado: {gravedad}."


# --- D8: las cargas ---------------------------------------------------------------------------------------------

def _version_que_protege(version_de_torch):
    """Texto de la versión instalada de `torch` o ninguno -> verdadero, falso o ninguno (no se sabe) si ya protege."""
    instalada = leer_version(version_de_torch) if isinstance(version_de_torch, str) else None
    if instalada is None:
        return None
    return instalada >= leer_version(VERSION_DE_TORCH_CON_CARGA_PROTEGIDA_POR_DEFECTO)


def valorar_carga(carga, version_de_torch):
    """`Carga` y versión de `torch` (texto o ninguno) -> la misma con `protegida` y `version_de_torch` rellenados (D8).

    Solo `torch.load` depende de la versión: con `weights_only=True`, la protección vale desde la 2.6.0 (antes se podía
    saltar); sin el argumento, protege por defecto desde esa versión, salvo que pase `pickle_module`. Cualquier otra
    puerta no protege. Una versión desconocida deja `protegida` en ninguno y se trata como sin protección (N28). No falla."""
    if carga.nombre_completo != CARGA_QUE_DEPENDE_DE_LA_VERSION:
        carga.protegida = False
        return carga
    carga.version_de_torch = version_de_torch
    argumentos = carga.argumentos
    protege = _version_que_protege(version_de_torch)
    if ARGUMENTO_DE_CARGA_PROTEGIDA in argumentos:
        valor = argumentos[ARGUMENTO_DE_CARGA_PROTEGIDA]
        carga.protegida = None if valor is ILEGIBLE else (protege if valor is True else False)
    elif {"*", "**"} & set(argumentos):
        carga.protegida = None  # no se sabe si lo que se desempaqueta trae el argumento
    elif ARGUMENTO_DEL_MODULO_DE_PICKLE in argumentos or carga.posicionales >= LUGAR_DEL_MODULO_DE_PICKLE_EN_TORCH_LOAD:
        carga.protegida = False  # con `pickle_module` y sin `weights_only` no hay protección
    else:
        carga.protegida = protege
    return carga


def _frase_de_la_carga(carga, version_de_torch):
    """Lo que dice la fila de una carga que no protege, con la versión de `torch` delante (N28)."""
    donde = f"`{carga.nombre_completo}` en {carga.fichero}:{carga.linea}"
    if carga.nombre_completo != CARGA_QUE_DEPENDE_DE_LA_VERSION:
        return donde
    desde = VERSION_DE_TORCH_CON_CARGA_PROTEGIDA_POR_DEFECTO
    if _version_que_protege(version_de_torch) is None:
        return (f"{donde}; versión de `torch` desconocida (no se pudo leer en tu entorno): se trata como carga sin protección; "
                f"con la {desde} o posterior y `{ARGUMENTO_DE_CARGA_PROTEGIDA}=True` sería una nota")
    return (f"{donde}; `torch` {version_de_torch} instalado: esa protección se podía saltar o no existe; con la "
            f"{desde} o posterior sería una nota")


def relacionar_cargas_y_descargas(cargas, descargas):
    """Lista de `Carga` y de `Descarga` -> las mismas, con `relacionada_con` (N29). No falla.

    Una carga se relaciona con una descarga de pesos con *pickle* del **mismo fichero de código**. Si no hay ninguna
    en su fichero, queda sin relacionar (ninguno): `clasificar_descarga` la aplica a las descargas de pesos con
    *pickle* de otros ficheros, lo más estricto, y lo dice."""
    for carga in cargas:
        carga.relacionada_con = next(
            (d for d in descargas if d.fichero == carga.fichero and _que_es(d) == "pesos_con_pickle"), None)
    return cargas, descargas


# --- La fila y el párrafo ---------------------------------------------------------------------------------------

def _hallazgo_de(descarga):
    donde = ", ".join(str(linea) for linea in descarga.lineas)
    que = (f"Descarga de {_QUE_ES[descarga.que_es]} {_DE_QUIEN[descarga.de_quien]}, "
           f"{'fijada a un commit completo' if descarga.fijada else 'sin fijar'}; el código {_QUE_HACE[descarga.que_hace]} "
           f"({descarga.fichero}, líneas {donde}). {descarga.regla}")
    if descarga.direccion is None:
        que = (f"Dirección no escrita en el código: se calcula en {descarga.fichero}:{donde} (`{descarga.expresion}`); "
               f"no se puede saber de dónde baja leyendo. " + que)
    if descarga.de_quien == "tercero":
        que += " Propietario no consultado: la v1 no lo mira."
    norma = "N31" if descarga.con_codigo_remoto else ("N30" if descarga.direccion is None else "N24")
    return Hallazgo(
        familia="F4", gravedad=descarga.gravedad, que_es=que,
        por_que_importa="Lo que se baja al usar el nodo no está en el zip que se revisa: puede cambiar de contenido sin que cambie el nodo, "
                        "y si es código o *pickle* se ejecuta con los permisos de quien lo usa.",
        que_seria_normal="Pesos de un modelo, de un sitio de pesos, fijados a un commit completo y guardados como datos.",
        que_abrir=f"{descarga.fichero}, líneas {donde}: qué dirección se arma, de quién es y qué se hace con lo bajado.",
        norma=norma, fichero=descarga.fichero, lineas=list(descarga.lineas),
        evidencias=[(descarga.direccion or descarga.expresion)[:LARGO_MAXIMO_DE_UNA_EVIDENCIA]],
        rasgos=["descarga", descarga.de_quien, descarga.que_es])


def hallazgos_de_descargas(descargas, cargas=()):
    """Lista de `Descarga` ya clasificadas y de `Carga` -> (lista de `Hallazgo` F4, el párrafo «Dónde he puesto la raya»).

    Una fila por dirección, con su regla dicha con palabras; las cargas ya están dentro de la fila de los pesos que cargan.
    El párrafo va siempre, haya o no descargas, y dice que ConFielato no ha descargado nada (N32). No falla."""
    return [_hallazgo_de(d) for d in descargas], _PARRAFO_DE_LA_RAYA
