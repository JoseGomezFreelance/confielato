# SPDX-License-Identifier: GPL-3.0-or-later
"""Los registros de la sección 3: clases de datos, sin comportamiento (2.1, 3).

Aquí solo viven las clases; quién rellena cada campo lo dice la sección 3. Este fichero no
importa nada del programa, para que cualquier otro pueda importarlo sin ciclos.
"""
from dataclasses import dataclass, field


class _Ilegible:
    """Lo que vale un argumento de una llamada que no es un literal (3.2, `Carga.argumentos`)."""

    def __repr__(self):
        return "ILEGIBLE"


ILEGIBLE = _Ilegible()


# Marcas con que las miradas avisan a quien decide el veredicto (`Hallazgo.rasgos`): un vocabulario compartido, que se escribe aquí una vez.
RASGO_DE_CIFRADO = "cifrado"  # ficheros cifrados en el zip: no se pudo leer lo esencial (regla 1)
RASGO_DE_MARCA = "marca"  # el registro de Comfy marca el nodo, el editor o la versión (regla 2)
RASGO_DE_SUPLANTACION = "suplantacion"  # repositorios sin parentesco: posible suplantación (regla 3)
RASGO_DE_ENCAJE = "encaje"  # no cabe en la casa tal cual (regla 5)
RASGO_DE_CODIGO_QUE_CORRE_SOLO = "corre_solo"  # el hallazgo está en un fichero que corre sin que nadie lo llame (regla 6)
RASGO_DE_REPUTACION_DEBIL = "reputacion_debil"  # al menos dos de las cinco señales (reglas 6 y 7)


# --- 3.1 Lo que entra ---------------------------------------------------------------------

@dataclass
class FicheroDelZip:
    ruta: str  # tal como está en la lista del zip
    tamano_declarado: int = 0
    tamano_comprimido: int = 0
    es_enlace: bool = False
    destino_del_enlace: str | None = None
    cifrado: bool = False
    contenido: bytes | None = None
    motivo_de_no_leido: str | None = None
    cortado_por_el_tope: bool = False  # se leyó su principio y el tope cortó el resto: el `contenido` es solo la primera parte


@dataclass
class ZipLeido:
    huella: str = ""  # sha256 en hexadecimal
    tamano: int = 0
    raiz: str = ""  # prefijo de la carpeta única, o vacío (lo rellena `forma`)
    ficheros: list = field(default_factory=list)  # `FicheroDelZip`
    entradas_sin_mirar: int = 0  # las que pasan de `MAXIMO_DE_ENTRADAS`
    datos_antes_del_zip: int = 0  # bytes
    motivo: str | None = None  # por qué no se pudo abrir (lista ilegible, zip demasiado grande…): sin ficheros y «no se puede decidir»


@dataclass
class FormaDeNodo:
    resultado: str  # nodo, parece_nodo_incompleto o sin_forma_de_nodo
    motivo: str | None = None
    subcarpeta: str | None = None  # la carpeta desde la que ComfyUI sí cargaría lo que parece un nodo
    parece_ser: str | None = None  # lo que parece, si no tiene forma de nodo


# --- 3.2 Lo que sale de mirar -------------------------------------------------------------

@dataclass
class Hallazgo:
    familia: str  # F1 a F10, Z, C o R
    gravedad: str  # grave, reparo o nota
    que_es: str
    por_que_importa: str
    que_seria_normal: str
    que_abrir: str
    norma: str  # por ejemplo N63
    fichero: str | None = None
    lineas: list = field(default_factory=list)
    evidencias: list = field(default_factory=list)
    cuantas_veces: int = 1
    rebajado_por: str | None = None
    rasgos: list = field(default_factory=list)  # marcas para quien ajusta la gravedad (N17, N18): «llamada», «ip»…


@dataclass
class Descarga:
    """Una fila de «Descargas del nodo» (0.12): lo que el código del nodo baja, de quién, si está fijado y qué hace con ello."""
    fichero: str
    linea: int
    direccion: str | None = None  # ninguno si no está escrita en el código (N30)
    que_es: str = "desconocido"  # dato, pesos_con_pickle, codigo o desconocido
    de_quien: str = "desconocido"  # propio, tercero, sitio_de_pesos o desconocido
    fijada: bool = False  # solo un commit completo cuenta (N25)
    que_hace: str = "guardar"  # guardar, cargar, ejecutar o no_se_sabe
    gravedad: str = "nota"
    regla: str = ""  # la regla que decidió la gravedad, dicha con palabras
    lineas: list = field(default_factory=list)  # todas las líneas de la misma dirección o expresión (N30)
    expresion: str = ""  # la expresión que da la dirección, resumida, si no está escrita
    prefijo: str = ""  # la parte literal de una dirección calculada, por delante de lo que no se sabe
    sufijo: str = ""  # la parte literal de una dirección calculada, por detrás de lo que no se sabe
    el_fichero_ejecuta: bool = False  # el fichero de la descarga ejecuta algo (`exec`, un programa, `import_module`…): lo bajado como código se ejecuta
    con_codigo_remoto: bool = False  # `trust_remote_code=True` (N31)
    sin_relacionar: bool = False  # una carga de otro fichero que no se pudo relacionar con esta descarga (N29)
    carga_aplicada: object = None  # la `Carga` que decidió la fila, si la hay


@dataclass
class Carga:
    """Una llamada que carga un *pickle* (una puerta de `CARGAS_DE_PICKLE`)."""
    nombre_completo: str  # ya traducido con la regla de importaciones (1.8)
    fichero: str
    linea: int
    posicionales: int = 0  # cuántos argumentos sin nombre lleva la llamada
    argumentos: dict = field(default_factory=dict)  # nombre -> literal, o ILEGIBLE; `*` y `**` si desempaqueta
    protegida: bool | None = None  # lo rellena `descargas`
    version_de_torch: str | None = None  # lo rellena `descargas`
    relacionada_con: "Descarga | None" = None  # lo rellena `descargas`


@dataclass
class Dependencia:
    """Lo que un nodo pide (0.5, 0.8): una línea de sus condiciones y lo que dice de ella la casa."""
    nombre: str  # normalizado
    condicion: str = ""
    origen: str = "requirements"  # requirements, pyproject, install.py, setup.py o import
    fichero: str | None = None
    linea: int | None = None
    estado: str = "cumple"  # cumple, se_instalaria, hay_que_cambiar, choca, no_aplica_aqui o no_se_supo_leer
    choca_con: str | None = None
    cambiar_de: str | None = None
    cambiar_a: str | None = None
    nota: str | None = None  # por qué no se supo leer, o lo que hay que saber de ella (extras, dirección, índice…)
    marca: str | None = None  # la marca de entorno escrita tras `;`, si la hay


@dataclass
class Mirada:
    nombre: str  # tecnica, reputacion o compatibilidad
    estado: str = "hecha"  # hecha, parcial o no_mirada
    motivo: str | None = None
    hallazgos: list = field(default_factory=list)  # `Hallazgo`


@dataclass
class Veredicto:
    texto: str  # PUEDE PASAR, PASA CON REPAROS, NO LO DEJES PASAR o NO SE PUEDE DECIDIR
    regla: int  # de 1 a 8
    porque: str  # una línea
    miradas_sin_hacer: list = field(default_factory=list)  # nombres de las miradas que no están `hecha` (N55)
    estados: dict = field(default_factory=dict)  # nombre de cada mirada -> su estado: el veredicto lo lleva escrito (N55)


# --- La casa (3.1) ------------------------------------------------------------------------

@dataclass
class PaqueteInstalado:
    nombre: str  # normalizado
    version: str
    requiere: list = field(default_factory=list)  # `Requires-Dist` tal como están escritas


@dataclass
class NodoInstalado:
    carpeta: str
    version: str | None = None
    dependencias: list = field(default_factory=list)  # líneas de condiciones tal como están escritas
    desactivado: bool = False  # carpeta `.disabled`: ComfyUI no la carga
    ficheros_de_las_dependencias: list = field(default_factory=list)  # el fichero donde está cada elemento de `dependencias` (`requirements.txt` o `pyproject.toml`), en el mismo orden
    lineas_de_las_dependencias: list = field(default_factory=list)  # su línea en ese fichero (ninguna si no se puede dar), en el mismo orden
    dependencias_sin_leer: str | None = None  # por qué no se pudo leer un fichero de dependencias del nodo: así no pasa por uno que no declara nada


@dataclass
class Casa:
    version_del_nucleo: str | None = None
    version_de_la_interfaz: str | None = None
    version_de_python: str | None = None
    es_parcial: bool = False
    paquetes: list = field(default_factory=list)  # `PaqueteInstalado`
    nodos: list = field(default_factory=list)  # `NodoInstalado`
    entorno: dict = field(default_factory=dict)  # variables de PEP 508 (`armar_entorno`)
    no_leido: list = field(default_factory=list)  # (qué, motivo)
    requisitos_del_nucleo: list = field(default_factory=list)  # líneas del `requirements.txt` del núcleo
    de_donde_el_nucleo: str | None = None  # para el informe de la casa (0.10); ninguno si no se dijo
    de_donde_el_entorno: str | None = None


# --- 3.3 La red y la reputación -----------------------------------------------------------

@dataclass
class Afirmaciones:
    z: str | None = None  # `propietario/repositorio` que dice el zip
    u: str | None = None  # el que confirma quien revisa
    r: str | None = None  # el que dice el registro
    relacion: str = "no_comparable"  # mismo, mismo_con_otro_nombre, fork, dos_forks, sin_parentesco, no_consta o no_comparable


@dataclass
class InformeDeLaCasa:
    """Lo que el informe de la casa dice (0.10): versiones, nodos activos, desactivados y los choques que ya hay."""
    version_del_nucleo: str | None = None
    version_de_la_interfaz: str | None = None
    version_de_python: str | None = None
    nodos: list = field(default_factory=list)  # `NodoInstalado` activos
    desactivados: list = field(default_factory=list)  # `NodoInstalado` en carpetas `.disabled`
    choques: list = field(default_factory=list)  # textos: quién pide qué
    no_leido: list = field(default_factory=list)  # (qué, motivo)
    es_parcial: bool = False
    de_donde_el_nucleo: str | None = None
    de_donde_el_entorno: str | None = None
    paquetes: list | None = field(default_factory=list)  # `PaqueteInstalado`; ninguno si no se pudieron leer
    por_que_no_se_leyo: dict = field(default_factory=dict)  # `nucleo`, `interfaz` o `python` -> motivo, solo de las versiones que faltan


@dataclass
class RespuestaDeRed:
    """Lo que contestó (o dejó de contestar) una petición (3.3). El cuerpo es un diccionario o ninguno."""
    destino: str = ""
    ruta: str = ""
    para_que: str = ""
    codigo: int | None = None
    tamano: int | None = None
    limite_restante: int | None = None
    cuerpo: dict | list | None = None  # un diccionario o, en la lista de repositorios, una lista; ninguno si fue ilegible o demasiado grande
    causa_del_fallo: str | None = None
    cuenta_como: str = "primera"  # primera, reintento, salto o limite
    seguir_en: str | None = None  # si fue una redirección al mismo anfitrión, la ruta a la que manda; ninguno si no hay o no se sigue


@dataclass
class PeticionDeRed:
    destino: str
    ruta: str
    para_que: str


@dataclass
class PlanDePeticiones:
    """Lo que se va a preguntar, en el orden de 0.11, y lo que se sacrifica si el límite de GitHub no alcanza (N45)."""
    hechas: list = field(default_factory=list)  # `PeticionDeRed`, en orden
    sacrificadas: list = field(default_factory=list)  # `PeticionDeRed`, de la más importante a la que se sacrifica primero
    minimo: int = 0  # peticiones sin la lista de repositorios del autor
    maximo: int = 0  # con todo


@dataclass
class EstadoDelRegistro:
    """Lo que se guarda de la respuesta del registro de Comfy (0.9, 0.11): solo campos, nada de personas."""
    estado: str = "no_mirada"  # hecha o no_mirada
    motivo: str | None = None
    conocido: bool | None = None  # falso si el registro no conoce el nodo (404)
    marcas: list = field(default_factory=list)  # textos: «el nodo está Banned»…
    estado_de_la_ultima_version: str | None = None
    ultima_version: str | None = None
    repositorio: str | None = None
    descargas: int | None = None
    estrellas: int | None = None
    valoracion: float | None = None
    version_admitida_de_comfyui: str | None = None


@dataclass
class ConteoDeRepositorios:
    repositorios: int = 0
    estrellas: int = 0
    parecen_nodo: int = 0
    al_menos: bool = False  # se pasó de las páginas: son cifras mínimas
    solo_con_los_campos_disponibles: bool = False


@dataclass
class Reputacion:
    estado: str = "no_mirada"  # como `Mirada`
    motivo: str | None = None
    senales: dict = field(default_factory=dict)  # las cinco: si, no o no_mirada
    es_debil: bool | None = None
    archivado: bool | None = None
    repositorios_del_autor: int | None = None
    estrellas_del_autor: int | None = None
    parecen_nodo: int | None = None
    al_menos: bool = False
    contados_solo_con_los_campos_disponibles: bool = False
    estado_de_la_ultima_version: str | None = None
    ultima_version: str | None = None  # la última que tiene el registro: su estado es el de arriba
    marcas: list = field(default_factory=list)
    campos_no_disponibles: list = field(default_factory=list)
    el_registro_es_del_mismo_repositorio: bool | None = None


# --- 3.4 Lo que se entrega ----------------------------------------------------------------

@dataclass
class Informe:
    """Lo que `informe.py` convierte en el `.md` y el `.json` de una revisión (3.4). El orden de los campos es el de las claves del `.json`."""
    version_del_formato: int = 0  # lo pone `informe.py` (VERSION_DEL_FORMATO_DEL_INFORME)
    fecha: str = ""
    nombre_del_nodo: str = ""
    huella_del_zip: str = ""
    cancelada: bool = False
    veredicto: "Veredicto | None" = None
    miradas: list = field(default_factory=list)  # `Mirada`
    descargas: list = field(default_factory=list)  # `Descarga`
    no_mirado: list = field(default_factory=list)  # (qué, motivo)
    conexiones: list = field(default_factory=list)  # `RespuestaDeRed`
    forma: "FormaDeNodo | None" = None
    casa: "Casa | None" = None
    dependencias: list = field(default_factory=list)  # `Dependencia`
    reputacion: "Reputacion | None" = None
    afirmaciones: "Afirmaciones | None" = None


@dataclass
class LineaDelIndice:
    """Una línea de `indice.jsonl` (3.4): una revisión, para poder decir «este zip ya lo revisaste el día X»."""
    fecha: str
    huella: str
    nombre: str
    veredicto: str  # el texto del veredicto, o «cancelada»
    ruta_del_informe: str


# --- Lo que pide quien revisa (3.1) y los sucesos previstos (2.2) -------------------------------

@dataclass
class Peticion:
    """Lo que pide quien revisa, tal como lo deja `terminal.leer_orden`; lo que falta se pregunta (5.1)."""
    casa: str | None = None
    ruta_del_nucleo: str | None = None
    ruta_del_entorno: str | None = None
    zip: str | None = None
    repositorio: str | None = None  # `PROPIETARIO/REPO`, tal como lo escribió quien revisa
    sin_red: bool = False
    con_preguntas: bool = True  # falso si se dan `--casa` y `--zip`


class CanceladoPorQuienRevisa(Exception):
    """La «c» ante el límite, o Ctrl-C mientras duerme la espera (N47): `principal.revisar` escribe el informe cancelado y sale con el 3."""


class ErrorDeEntrada(Exception):
    """Una respuesta o una opción que no vale: `principal` escribe `mensaje` y sale con `codigo` (N60, N67)."""

    def __init__(self, mensaje, codigo):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.codigo = codigo


@dataclass
class Presupuesto:
    """Lo que se lleva gastado de la red en una revisión (3.3, N44). Lo cuenta `red.pedir`, que no sale si no cabe."""
    usadas: int = 0  # peticiones salidas: primeras, reintentos y saltos; `/rate_limit` no cuenta
    maximas: int = 0  # el tope de peticiones (`MAXIMO_DE_PETICIONES`); lo pone quien crea el presupuesto
    consultas_del_limite: int = 0  # veces que se ha preguntado por `/rate_limit`
    quedan_en_github: int | None = None  # lo que dijo la última respuesta de GitHub
    se_renueva_a: int | None = None  # cuándo se renueva el límite, tal como lo da GitHub (segundos desde 1970)


# --- Por qué falla una petición (3.3): las causas fijas que `red.pedir` escribe y `principal` lee ---------------------------------
CAUSA_DESTINO_NO_PERMITIDO = "destino no permitido"
CAUSA_RUTA_NO_VALIDA = "ruta no válida"
CAUSA_TOPE_DE_PETICIONES = "tope de peticiones alcanzado"
CAUSA_TOPE_DE_CONSULTAS_DEL_LIMITE = "tope de consultas del límite alcanzado"
CAUSA_SIN_CONEXION = "sin conexión"
CAUSA_SIN_RESPUESTA_A_TIEMPO = "sin respuesta a tiempo"
CAUSA_SIN_RESPUESTA = "sin respuesta"
CAUSA_CERTIFICADO_NO_VALIDO = "certificado no válido"  # el certificado del anfitrión no es el que debe ser: no se reintenta ni se vuelve a pedirle nada
CAUSA_RESPUESTA_ILEGIBLE = "respuesta ilegible"
CAUSA_RESPUESTA_DEMASIADO_GRANDE = "respuesta demasiado grande"
CAUSA_REDIRECCION_QUE_NO_SE_SIGUE = "redirección que no se sigue"
CAUSAS_DE_UNA_PETICION_QUE_NO_SALIO = (CAUSA_DESTINO_NO_PERMITIDO, CAUSA_RUTA_NO_VALIDA, CAUSA_TOPE_DE_PETICIONES, CAUSA_TOPE_DE_CONSULTAS_DEL_LIMITE)
CAUSAS_QUE_SE_REINTENTAN = (CAUSA_SIN_CONEXION, CAUSA_SIN_RESPUESTA_A_TIEMPO, CAUSA_SIN_RESPUESTA)


# --- Qué se espera de una ruta que se da (`disco.comprobar_entrada`, 4.1) ------------------------
ESPERADO_LA_CASA = "carpeta de ComfyUI"
ESPERADO_EL_NUCLEO = "núcleo de ComfyUI"
ESPERADO_EL_ENTORNO = "entorno de Python"
ESPERADO_EL_ZIP = "zip del nodo"
