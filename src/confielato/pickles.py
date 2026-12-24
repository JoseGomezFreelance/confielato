# SPDX-License-Identifier: GPL-3.0-or-later
"""Examen de *pickle* sin cargar nada (N33, F9).

Se lee con `pickletools.genops`, que solo recorre las instrucciones: no importa, no llama y no construye nada.
Nunca se usa el módulo que carga pickles, y T76 lo vigila.

Lo que este examen NO prueba: que un fichero sea inofensivo. Busca importaciones prohibidas, y una lista de
prohibidos solo ve lo que ya conoce. El informe lo dice así."""
import io
import lzma
import os
import pickletools
import struct
import zipfile
import zlib
from dataclasses import dataclass, field

from .ajustes import (
    EXTENSIONES_DE_PESOS_CON_PICKLE,
    IMPORTACIONES_DE_PICKLE_PELIGROSAS,
    LARGO_MAXIMO_DEL_FIN_DEL_DIRECTORIO_DE_UN_ZIP,
    LLAMADA_QUE_ESCRIBE_BYTES,
    LLAMADAS_QUE_CARGAN_OTRO_PICKLE,
    MAXIMO_DE_ENTRADAS,
    MAXIMO_DE_EVIDENCIAS_POR_HALLAZGO,
    MAXIMO_DE_PICKLES_SEGUIDOS,
    MODULOS_DE_PICKLE_PELIGROSOS,
    NUMERO_MAGICO_DEL_FORMATO_ANTIGUO_DE_TORCH,
    OPERACION_DE_PICKLE_QUE_DUPLICA,
    OPERACION_DE_PICKLE_QUE_IMPORTA_DE_LA_PILA,
    OPERACION_DE_PICKLE_QUE_IMPORTA_Y_LLAMA,
    OPERACION_DE_PICKLE_QUE_LLAMA,
    OPERACIONES_DE_PICKLE_QUE_AGRUPAN,
    OPERACIONES_DE_PICKLE_QUE_EMPUJAN_BYTES,
    OPERACIONES_DE_PICKLE_QUE_EMPUJAN_TEXTO,
    OPERACIONES_DE_PICKLE_QUE_IMPORTAN,
    OPERACIONES_DE_PICKLE_QUE_RECUERDAN,
    OPERACIONES_DE_PICKLE_QUE_RECUPERAN,
    OPERACIONES_DE_UN_PICKLE_QUE_SOLO_GUARDA_UN_NUMERO,
    PICKLES_DEL_FORMATO_ANTIGUO_DE_TORCH,
    PROFUNDIDAD_MAXIMA_DE_PICKLE_ANIDADO,
    TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR,
)
from .registros import Hallazgo

# Lo que puede fallar al abrir o leer un zip, y por qué: el error concreto, con su razón.
_FALLOS_DE_UN_ZIP = (
    zipfile.BadZipFile,  # el zip está roto: directorio central ilegible, o CRC que no cuadra
    RuntimeError,  # el miembro está cifrado: `zipfile` pide una clave que no tenemos
    NotImplementedError,  # el miembro usa una compresión que `zipfile` no sabe
    zlib.error,  # el flujo deflate está corrupto
    lzma.LZMAError,  # el flujo lzma está corrupto
    EOFError,  # el miembro se acaba antes de lo que dice su cabecera
    OSError,  # el flujo bz2 está corrupto (`bz2` lanza esto)
)

_MARCA = object()  # lo que deja `MARK` en la pila
_OPACO = object()  # un objeto cualquiera: no sabemos qué es, y no nos hace falta


@dataclass(frozen=True)
class _Importada:
    """Lo que deja en la pila un `GLOBAL` o un `STACK_GLOBAL`: el nombre completo de lo importado, listo para llamarlo."""
    nombre: str


@dataclass
class ExamenDePickle:
    """Lo que se vio al examinar un fichero (los tipos de un solo fichero viven en ese fichero, 2.1)."""
    fichero: str
    importaciones: list = field(default_factory=list)  # nombres completos, como `posix.system`
    sin_resolver: int = 0  # importaciones o cargas de otro pickle cuyo nombre o cuyos bytes no se pudieron leer
    examinado: bool = True  # falso si pasa del tope: solo se vio el principio
    mal_formado: bool = False
    bytes_tras_el_final: int = 0  # lo que hay detrás del último pickle y no se lee como pickle; no se examina, se dice
    motivo: str = ""  # por qué está mal formado
    motivo_del_tope: str = ""  # hasta dónde se miró, si pasó del tope
    anidados_sin_examinar: list = field(default_factory=list)  # un pickle dentro de otro que no se miró, y por qué
    bytes_sin_examinar_por_el_maximo: int = 0  # lo que queda tras tantos pickles seguidos como se examinan: se pasó del máximo
    entradas_sin_mirar: int = 0  # entradas del zip que pasan de `MAXIMO_DE_ENTRADAS`: no se revisaron
    presupuesto_de_anidados: int = 0  # bytes que quedan para examinar pickles dentro de pickles


class _ZipAcotado(io.RawIOBase):
    """Un zip de solo lectura hecho de `datos[:hasta]` y una cola, sin copiar los datos: es el zip con las primeras
    entradas de su directorio y un fin de directorio nuevo que las cuenta."""

    def __init__(self, datos, hasta, cola):
        self._principio, self._cola, self._posicion = memoryview(datos)[:hasta], cola, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def close(self):
        self._principio.release()  # suelta la vista: un `mmap` no se puede cerrar mientras alguien la tenga
        super().close()

    def tell(self):
        return self._posicion

    def seek(self, desplazamiento, desde=io.SEEK_SET):
        base = {io.SEEK_SET: 0, io.SEEK_CUR: self._posicion, io.SEEK_END: len(self._principio) + len(self._cola)}[desde]
        self._posicion = max(0, base + desplazamiento)
        return self._posicion

    def readinto(self, destino):
        todo = len(self._principio) + len(self._cola)
        hasta = min(todo, self._posicion + len(destino))
        trozo = bytes(self._principio[self._posicion:hasta]) + self._cola[max(0, self._posicion - len(self._principio)):
                                                                         max(0, hasta - len(self._principio))]
        destino[:len(trozo)] = trozo
        self._posicion += len(trozo)
        return len(trozo)


def _donde_acaba_el_directorio(datos):
    """Dónde empieza el fin del directorio de un zip (la última firma), o -1. Solo mira el final del fichero, que es donde
    lo busca `zipfile`, para no copiar entero un fichero abierto con `mmap`."""
    desde = max(0, len(datos) - LARGO_MAXIMO_DEL_FIN_DEL_DIRECTORIO_DE_UN_ZIP)
    sitio = bytes(memoryview(datos)[desde:]).rfind(zipfile.stringEndArchive)
    return -1 if sitio < 0 else desde + sitio


def _abrir_el_zip(datos):
    """`datos` -> `(ZipFile, entradas sin mirar)`. Si el directorio tiene más entradas que `MAXIMO_DE_ENTRADAS`, se
    abre un zip con solo las primeras (el fin del directorio, que cuenta las entradas, se escribe de nuevo) y no se
    lista el resto. Lanza lo que `zipfile` lanza (`_FALLOS_DE_UN_ZIP`) si el directorio no se puede recorrer."""
    fin = _donde_acaba_el_directorio(datos)
    if fin < 0:
        raise zipfile.BadZipFile("no se encuentra el fin del directorio")
    try:
        _, _, _, _, entradas, tamano, posicion, _ = struct.unpack_from(zipfile.structEndArchive, datos, fin)
    except struct.error as error:
        # El fin del directorio está cortado: no hay tantos bytes como pide su formato, y no se sabe leer el zip.
        raise zipfile.BadZipFile(f"fin del directorio cortado: {error}") from error
    if entradas <= MAXIMO_DE_ENTRADAS:
        return zipfile.ZipFile(_ZipAcotado(datos, len(datos), b"")), 0
    principio = fin - tamano  # donde empieza el directorio de verdad, haya o no algo delante del zip
    if tamano > fin:
        raise zipfile.BadZipFile("el directorio no cabe en el fichero: no se puede acotar")
    sitio = principio
    for _ in range(MAXIMO_DE_ENTRADAS):
        cabecera = datos[sitio:sitio + zipfile.sizeCentralDir]
        if len(cabecera) < zipfile.sizeCentralDir or cabecera[:len(zipfile.stringCentralDir)] != zipfile.stringCentralDir:
            raise zipfile.BadZipFile("una entrada del directorio no es legible: no se puede acotar")
        *_, largo_nombre, largo_extra, largo_comentario, _, _, _, _ = struct.unpack(zipfile.structCentralDir, cabecera)
        sitio += zipfile.sizeCentralDir + largo_nombre + largo_extra + largo_comentario
    if sitio > fin:
        raise zipfile.BadZipFile("una entrada del directorio se sale del fichero: no se puede acotar")
    nuevo_fin = struct.pack(zipfile.structEndArchive, zipfile.stringEndArchive, 0, 0, MAXIMO_DE_ENTRADAS,
                            MAXIMO_DE_ENTRADAS, sitio - principio, posicion, 0)
    return zipfile.ZipFile(_ZipAcotado(datos, sitio, nuevo_fin)), entradas - MAXIMO_DE_ENTRADAS


def examinar_pickle(datos, nombre, tamano_declarado=None):
    """Bytes, nombre del fichero y, si se sabe, el tamaño que el zip declara para él -> `ExamenDePickle`. Un fichero mal formado se dice, no lanza.

    Por encima del tope se examina el principio hasta el tope, y se dice. Un zip de `torch` (los `.pt` y `.pth`
    modernos) guarda su pickle dentro: se examinan los suyos. Lo que haya delante del zip se examina como pickle
    **desde el byte 0** del fichero, hasta donde deje de leerse: la posición que dé el directorio del zip no
    es la frontera, porque el directorio lo escribe quien hace el fichero y puede mentir. Si el directorio tiene más
    entradas que `MAXIMO_DE_ENTRADAS`, se revisan las primeras y se dice cuántas quedan sin mirar. El tamaño del zip
    no decide nada."""
    with memoryview(datos) as vista:  # `bytes`, `bytearray` o un fichero abierto con `mmap`: se lee de la vista, sin copiarla
        return _examinar(vista, nombre, tamano_declarado)


def _examinar(datos, nombre, tamano_declarado=None):
    examen = ExamenDePickle(fichero=nombre, presupuesto_de_anidados=TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR)
    total = len(datos)
    declarado = max(total, tamano_declarado or 0)  # `disco` entrega como mucho el tope: lo que mide de verdad lo dice el zip
    cortado = declarado > TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR
    if not zipfile.is_zipfile(_ZipAcotado(datos, total, b"")):  # no lanza: devuelve falso si no puede leerlo
        _recorrer(datos[:TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR], examen, nombre, declarado, cortado)
        return examen
    try:
        archivo, examen.entradas_sin_mirar = _abrir_el_zip(datos)
        try:
            miembros = [m for m in archivo.infolist() if os.path.splitext(m.filename)[1] in EXTENSIONES_DE_PESOS_CON_PICKLE]
            # Dónde dice el directorio que empieza el zip: un dato más, no la frontera del examen.
            inicio = min([m.header_offset for m in archivo.infolist()] + [archivo.start_dir])
        except _FALLOS_DE_UN_ZIP:
            # El zip no se puede recorrer: se suelta lo que tenía abierto y se deja subir, que lo atrapa quien lo llamó.
            flujo = archivo.fp
            archivo.close()
            flujo.close()
            raise
    except _FALLOS_DE_UN_ZIP as error:
        # El zip no se abre: se examina todo como pickle por si lo de delante lo esconde, y se dice una sola vez, abajo.
        _recorrer(datos[:TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR], examen, nombre, declarado, cortado, frontera=0)
        examen.mal_formado = True
        examen.motivo = f"no se pudo leer como zip: {error}"
        return examen
    # Desde el byte 0, siempre: lo que vaya delante del zip se lee como pickle hasta donde deje de leerse.
    _recorrer(datos[:TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR], examen, nombre, declarado, cortado, frontera=inicio)
    try:
        _examinar_miembros(archivo, miembros, examen)
    finally:
        flujo = archivo.fp
        archivo.close()
        flujo.close()
    return examen


def _examinar_miembros(archivo, miembros, examen):
    """Examina los `.pkl` de un zip con un presupuesto de bytes común: el tope. Lo que lo pasa se examina hasta ahí."""
    restante = TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR
    for miembro in miembros:
        a_leer = min(miembro.file_size, restante)
        try:
            with archivo.open(miembro) as flujo:
                contenido = flujo.read(a_leer)
        except _FALLOS_DE_UN_ZIP as error:
            # El miembro no se lee: se dice y se sigue con los demás.
            examen.mal_formado = True
            examen.motivo = f"{miembro.filename}: {error}"
            continue
        restante -= len(contenido)
        _recorrer(contenido, examen, miembro.filename, miembro.file_size, miembro.file_size > len(contenido))


def _recorrer(datos, examen, nombre, total, cortado, nivel=0, uno_solo=False, frontera=None):
    """Recorre los pickles seguidos de `datos`, uno tras otro como los leería un cargador llamado varias veces
    sobre el mismo fichero, y anota cada importación.

    `total` es lo que mide de verdad lo que se examina y `cortado` dice que `datos` es solo su principio: entonces
    el final de la lectura no es un fallo del pickle, es el corte nuestro. `uno_solo` es el pickle de dentro de otro:
    el cargador de bytes lee uno y no mira lo que le sobre. Tras los cinco pickles del formato antiguo de `torch`, lo que
    sigue son los tensores en crudo, que `torch` lee sin `pickle`: no es un resto que haya que decir. `frontera`, si hay,
    dice que es el fichero entero de un zip, examinado desde el byte 0, y es dónde dice el directorio que empieza el zip:
    lo que no se lee como pickle más allá de ahí es el zip mismo y no se dice; lo de antes de esa posición sí. Es
    un dato más: el directorio puede mentir, y por eso el examen no se detiene en ella, sino donde deja de leerse."""
    flujo = io.BytesIO(datos)
    completos, fin, fallo, resto_esperado, es_de_torch = 0, 0, None, False, False
    while not (resto_esperado or (uno_solo and completos)) and completos < MAXIMO_DE_PICKLES_SEGUIDOS:
        try:
            es_el_numero_magico = _un_pickle(flujo, examen, nombre, nivel, primero=completos == 0)
        except ValueError as error:
            # `genops` lanza `ValueError` (y su hijo `UnicodeDecodeError`) ante cualquier pickle que no cuadra: sin
            # `STOP`, operación desconocida, datos que faltan. Es el único tipo que sale (comprobado con 60 000
            # pickles cortados y alterados).
            fallo = str(error)  # el texto y no la excepción: la excepción guarda este marco, y el marco la vista del fichero
            break
        es_de_torch = es_de_torch or es_el_numero_magico  # solo el primero puede serlo
        completos += 1
        fin = flujo.tell()
        resto_esperado = es_de_torch and completos == PICKLES_DEL_FORMATO_ANTIGUO_DE_TORCH
    if uno_solo and completos:
        return  # lo que sobre tras el pickle de dentro no lo lee nadie: `loads` para en el primer `STOP`
    se_agoto = fallo is not None and flujo.tell() >= len(datos)  # la lectura que falló se quedó sin datos: es el corte
    de_zip = frontera is not None
    if de_zip:
        cortado = cortado and se_agoto
        antes_del_zip = min(frontera, len(datos))
        if fallo is not None and fin < antes_del_zip and not cortado:  # lo de delante del zip, según su directorio, no se lee
            if completos == 0:
                examen.mal_formado = True
                examen.motivo = f"{nombre}: {fallo}"
            else:
                examen.bytes_tras_el_final += antes_del_zip - fin
    elif fallo is not None and completos == 0 and not cortado:  # si lo cortamos nosotros, no es un fallo del pickle
        examen.mal_formado = True
        examen.motivo = f"{nombre}: {fallo}"
    if cortado:
        examen.examinado = False
        aviso = f"{nombre} pasa del tamaño máximo: se examinaron los primeros {len(datos)} bytes de {total}"
        examen.motivo_del_tope = f"{examen.motivo_del_tope}; {aviso}" if examen.motivo_del_tope else aviso
    if not completos or resto_esperado or fin >= len(datos):
        return
    if fallo is None:  # se paró en el máximo de pickles seguidos, no porque lo de detrás no se lea
        examen.bytes_sin_examinar_por_el_maximo += total - fin
    elif not de_zip and not cortado:  # lo que queda no se lee como pickle (si es el corte, ya está dicho arriba)
        examen.bytes_tras_el_final += total - fin


def _un_pickle(flujo, examen, nombre, nivel, primero):
    """Lee del flujo un pickle, hasta su `STOP`, imitando su pila y su memoria (cada carga empieza con las dos
    vacías). Devuelve si es el primero y solo guarda el número mágico del formato antiguo de `torch`."""
    pila, memoria = [], {}
    solo_un_numero, hay_numero_magico = primero, False
    for operacion, argumento, _ in pickletools.genops(flujo):
        etiqueta = operacion.name
        if solo_un_numero:
            solo_un_numero = etiqueta in OPERACIONES_DE_UN_PICKLE_QUE_SOLO_GUARDA_UN_NUMERO
            hay_numero_magico = hay_numero_magico or argumento == NUMERO_MAGICO_DEL_FORMATO_ANTIGUO_DE_TORCH
        if etiqueta in OPERACIONES_DE_PICKLE_QUE_RECUERDAN:  # mira la cima sin tocar la pila
            memoria[len(memoria) if argumento is None else argumento] = pila[-1] if pila else _OPACO
            continue
        sacados = _aplicar(operacion, pila)
        if etiqueta in OPERACIONES_DE_PICKLE_QUE_EMPUJAN_TEXTO:
            pila[-1] = argumento  # `genops` ya lo entrega como texto
        elif etiqueta in OPERACIONES_DE_PICKLE_QUE_EMPUJAN_BYTES:
            pila[-1] = argumento
        elif etiqueta in OPERACIONES_DE_PICKLE_QUE_RECUPERAN:
            pila[-1] = memoria.get(argumento, _OPACO)
        elif etiqueta in OPERACIONES_DE_PICKLE_QUE_AGRUPAN:
            pila[-1] = tuple(sacados)
        elif etiqueta == OPERACION_DE_PICKLE_QUE_DUPLICA and sacados:
            pila.pop()
            pila.pop()
            pila.extend((sacados[-1], sacados[-1]))
        elif etiqueta in OPERACIONES_DE_PICKLE_QUE_IMPORTAN:
            importada = ".".join(str(argumento).split(None, 1))
            examen.importaciones.append(importada)
            if etiqueta == OPERACION_DE_PICKLE_QUE_IMPORTA_Y_LLAMA:
                pila[-1] = _llamar(importada, tuple(sacados), examen, nombre, nivel)
            else:
                pila[-1] = _Importada(importada)
        elif etiqueta == OPERACION_DE_PICKLE_QUE_IMPORTA_DE_LA_PILA:
            *_, modulo, nombre_importado = [_OPACO, _OPACO, *sacados]
            if isinstance(modulo, str) and isinstance(nombre_importado, str):
                examen.importaciones.append(f"{modulo}.{nombre_importado}")
                pila[-1] = _Importada(f"{modulo}.{nombre_importado}")
            else:
                examen.sin_resolver += 1
        elif etiqueta == OPERACION_DE_PICKLE_QUE_LLAMA:
            *_, llamable, argumentos = [_OPACO, _OPACO, *sacados]
            if isinstance(llamable, _Importada):
                pila[-1] = _llamar(llamable.nombre, argumentos, examen, nombre, nivel)
    return solo_un_numero and hay_numero_magico


def _llamar(llamable, argumentos, examen, nombre, nivel):
    """Lo que deja en la pila llamar a `llamable` (un nombre) con `argumentos` (una tupla, o `_OPACO` si no se sabe).

    Dos llamadas se siguen: la que carga otro pickle, que se examina, y la que escribe unos bytes (así guardan un
    `bytes` los protocolos 0 a 2), para poder leerlos. El resto es un resultado que no conocemos."""
    if llamable in LLAMADAS_QUE_CARGAN_OTRO_PICKLE:
        _examinar_anidado(argumentos, examen, nombre, nivel)
    elif llamable == LLAMADA_QUE_ESCRIBE_BYTES:
        return _bytes_de(argumentos)
    return _OPACO


def _bytes_de(argumentos):
    """`(texto, codificación)` -> los bytes que `_codecs.encode` daría; si no se puede, `_OPACO`."""
    try:
        texto, codificacion = argumentos
    except (TypeError, ValueError):
        # `_OPACO` no se puede desempaquetar y una tupla de otra longitud tampoco: no son los dos argumentos.
        return _OPACO
    if not (isinstance(texto, str) and isinstance(codificacion, str)):
        return _OPACO
    try:
        return texto.encode(codificacion)
    except (UnicodeEncodeError, LookupError):
        # Un carácter que esa codificación no tiene, o una codificación que no existe: no sabemos qué bytes salen.
        return _OPACO


def _examinar_anidado(argumentos, examen, nombre, nivel):
    """El pickle de dentro de un `loads`: se examina si se lee, si no pasa del límite de niveles y si cabe en el
    presupuesto de bytes (que comparte todo lo anidado de un fichero). Lo que no se examina se dice."""
    interior = argumentos[0] if isinstance(argumentos, tuple) and argumentos else _OPACO
    if not isinstance(interior, (bytes, bytearray)):
        examen.sin_resolver += 1
        return
    if nivel >= PROFUNDIDAD_MAXIMA_DE_PICKLE_ANIDADO:
        examen.anidados_sin_examinar.append(
            f"{nombre} lleva pickles dentro de pickles a más de {PROFUNDIDAD_MAXIMA_DE_PICKLE_ANIDADO} niveles")
        return
    if len(interior) > examen.presupuesto_de_anidados:
        examen.anidados_sin_examinar.append(
            f"{nombre} lleva un pickle dentro de otro de {len(interior)} bytes que no cabe en el presupuesto que queda")
        return
    examen.presupuesto_de_anidados -= len(interior)
    _recorrer(bytes(interior), examen, f"{nombre} (pickle anidado)", len(interior), False, nivel + 1, uno_solo=True)


def _aplicar(operacion, pila):
    """Aplica a `pila` lo que hace `operacion` y devuelve lo que sacó, del fondo a la cima.

    La cuenta sale de `operacion.stack_before` y `stack_after`, que `pickletools` publica para cada instrucción. Lo
    que deja en la pila es desconocido, salvo lo que el llamador sustituye (un texto, la memoria, un duplicado)."""
    antes, despues = operacion.stack_before, operacion.stack_after
    if pickletools.markobject in despues:
        pila.append(_MARCA)
        return []
    if pickletools.stackslice in antes:
        sacados = []
        while pila and pila[-1] is not _MARCA:
            sacados.append(pila.pop())
        if pila:
            pila.pop()  # la marca
        debajo = [pila.pop() for _ in range(min(antes.index(pickletools.markobject), len(pila)))]
        sacados = list(reversed(debajo)) + list(reversed(sacados))
    else:
        sacados = list(reversed([pila.pop() for _ in range(min(len(antes), len(pila)))]))  # un `POP` sobre la marca la quita
    pila.extend(_OPACO for _ in despues)
    return sacados


def _es_peligrosa(importacion):
    return importacion in IMPORTACIONES_DE_PICKLE_PELIGROSAS or importacion.split(".")[0] in MODULOS_DE_PICKLE_PELIGROSOS


def hallazgos_de_pickle(examen):
    """`ExamenDePickle` -> lista de `Hallazgo` F9 (N33). No falla.

    Grave si importa algo prohibido; reparo si está mal formado, si no se pudo leer una importación, si pasa del
    tope (solo se vio el principio), si lleva un pickle dentro de otro que no se examinó, si hay bytes tras el
    final, si pasa del máximo de pickles seguidos o si el zip tiene entradas sin mirar; nota si no se halló nada prohibido, y con la salvedad de que eso no prueba nada más de lo que se examinó."""
    ruta = examen.fichero
    hallazgos = []
    peligrosas = [i for i in examen.importaciones if _es_peligrosa(i)]
    if peligrosas:
        hallazgos.append(_hallazgo(
            ruta, "grave", f"{ruta} importa `{peligrosas[0]}`: al cargarlo se ejecutaría esa llamada.",
            "Un pickle que importa del sistema ejecuta lo que quiera en cuanto alguien lo carga.",
            "Pesos que solo importan tipos de datos (`collections`, `torch`, `numpy`).",
            f"{ruta}: qué importa y quién lo carga.", peligrosas, ["de_pickle", "peligroso"]))
    if examen.mal_formado or examen.sin_resolver:
        motivo = examen.motivo or f"{examen.sin_resolver} importación(es) o carga(s) de otro pickle que no se pudieron leer"
        hallazgos.append(_hallazgo(
            ruta, "reparo", f"{ruta} no se pudo examinar del todo: {motivo}.",
            "Lo que no se lee no se puede descartar: un pickle torcido puede esconder una importación.",
            "Un pickle bien formado, que se recorre hasta el final.",
            f"{ruta}: por qué no se lee entero.", [], ["de_pickle", "mal_formado"]))
    if not examen.examinado:
        hallazgos.append(_hallazgo(
            ruta, "reparo", f"{ruta} no examinado entero: {examen.motivo_del_tope}.",
            "Solo se ha mirado el principio: lo que viene después no se ha visto, y puede importar lo que sea.",
            "Un pickle dentro del tamaño que se examina.",
            f"{ruta}: qué carga y de dónde sale.", [], ["de_pickle", "no_examinado"]))
    if examen.anidados_sin_examinar:
        hallazgos.append(_hallazgo(
            ruta, "reparo", f"{ruta} lleva {len(examen.anidados_sin_examinar)} pickle(s) dentro de otro sin examinar: "
                            f"{examen.anidados_sin_examinar[0]}.",
            "Un pickle que carga otro pickle esconde ahí lo que no se ve desde fuera, y lo de dentro no se ha mirado.",
            "Un pickle que no carga otros.",
            f"{ruta}: qué carga con `loads` y de dónde salen esos bytes.", [], ["de_pickle", "anidamiento"]))
    if examen.bytes_tras_el_final:
        hallazgos.append(_hallazgo(
            ruta, "reparo", f"{ruta} lleva {examen.bytes_tras_el_final} bytes tras el final del pickle que no se leen como pickle.",
            "Un cargador que lea otra vez sobre el mismo fichero leería lo de detrás, y no suele estar ahí por casualidad. No se ha examinado.",
            "Un pickle que acaba donde acaba el fichero.",
            f"{ruta}: qué hay después del final.", [], ["de_pickle", "bytes_tras_el_final"]))
    if examen.bytes_sin_examinar_por_el_maximo:
        hallazgos.append(_hallazgo(
            ruta, "reparo", f"{ruta} lleva más pickles seguidos que el máximo que se examina ({MAXIMO_DE_PICKLES_SEGUIDOS}): "
                            f"{examen.bytes_sin_examinar_por_el_maximo} bytes sin examinar.",
            "Un cargador que lea otra vez sobre el mismo fichero leería los siguientes, y no se han mirado.",
            "Uno o pocos pickles seguidos, como los del formato antiguo de `torch`.",
            f"{ruta}: qué hay tras los primeros pickles.", [], ["de_pickle", "pickles_seguidos"]))
    if examen.entradas_sin_mirar:
        hallazgos.append(_hallazgo(
            ruta, "reparo", f"{ruta} tiene más entradas que el máximo que se revisa ({MAXIMO_DE_ENTRADAS}): se revisaron las "
                            f"primeras y quedan sin mirar al menos {examen.entradas_sin_mirar}.",
            "Lo que va en las entradas que no se miran puede ser un pickle que importa lo que sea.",
            "Un zip de pesos con unas pocas entradas.",
            f"{ruta}: qué hay en las entradas que pasan del máximo.", [], ["de_pickle", "entradas"]))
    if not hallazgos:
        hallazgos.append(_hallazgo(
            ruta, "nota", f"{ruta}: no se han hallado importaciones prohibidas en las instrucciones examinadas.",
            "Esto no prueba que el fichero esté libre de código: la lista de prohibidos solo ve lo que ya conoce, y cargarlo con `pickle` ejecuta lo que lleve.",
            "Pesos en `.safetensors`, que no pueden llevar código.",
            f"{ruta}: de qué sale y quién lo carga.", examen.importaciones, ["de_pickle", "sin_prohibidas"]))
    return hallazgos


def _hallazgo(ruta, gravedad, que_es, por_que, normal, abrir, importaciones, rasgos):
    return Hallazgo(familia="F9", gravedad=gravedad, que_es=que_es, por_que_importa=por_que, que_seria_normal=normal,
                    que_abrir=abrir, norma="N33", fichero=ruta,
                    evidencias=list(dict.fromkeys(importaciones))[:MAXIMO_DE_EVIDENCIAS_POR_HALLAZGO], rasgos=rasgos)
