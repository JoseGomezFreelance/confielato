# SPDX-License-Identifier: GPL-3.0-or-later
"""El recorrido de una revisión (2.2, 4.5, 5.5): el único sitio donde se unen las cuatro fronteras con las funciones puras.

`revisar` recibe la petición y las cuatro fronteras (`disco`, `red`, `reloj`, `terminal`) como argumentos; `__main__.py` crea las
reales. Aquí se atrapan los tres sucesos previstos: `ErrorDeEntrada` (2), `CanceladoPorQuienRevisa` (3) y `KeyboardInterrupt` (130).
Cualquier otra excepción sube sin capturar (N61): es un error del programa y no debe taparse.
"""
import ast
import tomllib
from collections import namedtuple
from http import HTTPStatus

from . import analisis_codigo, compatibilidad, descargas, forma, importaciones, pickles, reputacion, veredicto
from . import informe as informes
from .ajustes import (
    ANFITRION_DE_LA_API_DE_GITHUB,
    ANFITRION_DEL_REGISTRO,
    CODIGO_DE_HTTP_DESDE_EL_QUE_FALLA_EL_SERVIDOR,
    CODIGO_DE_SALIDA_CANCELADA,
    CODIGO_DE_SALIDA_HECHA,
    CODIGO_DE_SALIDA_INTERRUMPIDA,
    CODIGO_DE_SALIDA_SIN_EMPEZAR,
    ESPERA_ENTRE_REINTENTOS,
    ESPERA_MAXIMA_PARA_EL_LIMITE,
    EXTENSION_DE_JAVASCRIPT,
    EXTENSION_DE_PYTHON,
    EXTENSIONES_DE_PESOS_CON_PICKLE,
    FICHERO_DE_PROYECTO,
    FICHERO_DE_REQUISITOS,
    INTENTOS_DE_UNA_ENTRADA,
    LARGO_DE_LA_HUELLA_CORTA,
    LARGO_MAXIMO_DEL_NOMBRE_DE_UN_NODO_EN_UNA_CARPETA,
    MARGEN_TRAS_LA_RENOVACION,
    MAXIMO_DE_PAGINAS_DE_REPOSITORIOS,
    MAXIMO_DE_PETICIONES,
    PASO_DE_LA_CUENTA_ATRAS,
    PRIMERA_PAGINA_DE_REPOSITORIOS,
    REPOSITORIOS_POR_PAGINA,
    RUTA_DE_LA_CONSULTA_DEL_LIMITE,
    SEGUNDOS_POR_MINUTO,
    TIEMPO_MAXIMO_DE_LA_RED,
)
from .registros import (
    CAUSA_CERTIFICADO_NO_VALIDO,
    CAUSAS_DE_UNA_PETICION_QUE_NO_SALIO,
    CAUSAS_QUE_SE_REINTENTAN,
    ESPERADO_EL_ENTORNO,
    ESPERADO_EL_NUCLEO,
    ESPERADO_EL_ZIP,
    ESPERADO_LA_CASA,
    Afirmaciones,
    CanceladoPorQuienRevisa,
    ErrorDeEntrada,
    Hallazgo,
    Informe,
    LineaDelIndice,
    Mirada,
    Presupuesto,
    Reputacion,
    RespuestaDeRed,
)

# --- Textos fijos de pantalla (5.2): las pruebas los esperan palabra por palabra --------------------------------------------
X01 = "Carpeta de ComfyUI: "
X02 = "Dónde está el núcleo de ComfyUI (la carpeta con main.py): "
X03 = "Dónde está el entorno de Python de ComfyUI (la carpeta con pyvenv.cfg): "
X04 = "Zip del nodo: "
X05 = "No vale: {motivo}. Intento {n} de {total}."
X06 = "No se puede empezar: {motivo}."
X08 = "El zip dice que viene de {z}. ¿De qué dirección de GitHub lo has bajado? (Intro si es esa): "
X09 = "El zip no declara su repositorio. ¿De qué dirección de GitHub lo has bajado? (Intro para no consultar la red): "
X10 = "Ojo: dices {u} y el zip dice {z}."
X12 = "Sin red: no me conecto a nada."
X13 = "Quedan {quedan} de {de}; esta revisión necesita de {a} a {b}; se renueva a las {hora}."
X13_ESPERAR = "(e)sperar · (s)eguir con lo que quepa · (c)ancelar"
X13_SIN_ESPERAR = "(s)eguir con lo que quepa · (c)ancelar"
X13_VOLVER = "Puede volver a lanzarlo a las {hora}."
X14 = "Has elegido esperar; tras la renovación quedan {quedan} de {de} y hacen falta de {a} a {b}. (s)eguir con lo que quepa · (c)ancelar"
X15 = "Esperando a que GitHub renueve el límite: faltan {faltan} (hasta las {hora}). Ctrl-C cancela la revisión."
X16 = "No se pudo saber el límite de antemano."
X18 = "{veredicto} · {porque}"
X18_SIN_REPUTACION = "{veredicto} · reputación sin mirar"
X18_RUTA = "Informe: {ruta}"
X18_SIN_GUARDAR = "Informe: no se guardó"
X19 = "REVISIÓN CANCELADA. Informe: {ruta}"
X20 = "No se ha podido guardar el informe ({motivo}). Va aquí entero:"
LA_ELECCION = "Elige: "
SIN_QUIEN_CONTESTE = "no hay quien conteste (se ha cerrado la entrada)"
FORMATO_DE_LA_FECHA = "%Y-%m-%d %H:%M:%S"
FORMATO_DEL_NOMBRE_DE_LA_CARPETA = "%Y-%m-%d_%H%M%S"
FORMATO_DE_LA_HORA = "%H:%M"
FORMATO_DE_LOS_SEGUNDOS = "{:02d}:{:02d}"
NOMBRE_DE_LA_CARPETA_DE_LA_CASA = "casa"
RESPUESTAS_ESPERAR = "e"
RESPUESTAS_SEGUIR = "s"
RESPUESTAS_CANCELAR = "c"
CARACTER_QUE_SUSTITUYE = "_"
PAQUETE_DE_TORCH = "torch"
CAUSA_RED_AGOTADA = "la red tarda más de lo permitido en total"
CAUSA_GITHUB_CERRADO = "GitHub ha cerrado la puerta (límite de peticiones) hasta las {hora}; reputación parcial"
CAUSA_GITHUB_CERRADO_SIN_HORA = "GitHub ha cerrado la puerta (límite de peticiones); reputación parcial"
MOTIVO_SIN_RED = "sin red (--sin-red)"
MOTIVO_DEL_CERTIFICADO = "el certificado de {anfitrion} no es el que debe ser"
MOTIVO_SIN_CONFIRMAR = "repositorio sin confirmar"
MOTIVO_DE_UN_TEMPORAL = "temporal sin renombrar de una revisión interrumpida; ConFielato no lo borra ({tamano} bytes, {fecha})"
MOTIVO_DE_UN_TEMPORAL_NO_VISTO = "no se pudo ver si hay temporales sin renombrar aquí: {motivo}"
MOTIVO_DE_LO_SACRIFICADO = "sin verificar: el límite de GitHub no alcanzaba"
ORGANIZACION = "Organization"
LOS_QUE_DICEN_LIMITE_AGOTADO = (HTTPStatus.FORBIDDEN, HTTPStatus.TOO_MANY_REQUESTS)

ResultadoTecnico = namedtuple("ResultadoTecnico", "mirada forma descargas no_mirado")
Consulta = namedtuple("Consulta", "registro repositorios autor paginas no_mirado")


class _EntradaCerrada(Exception):
    """Se cerró la entrada con la revisión ya empezada: se trata como un Ctrl-C con informe cancelado (4.1)."""


class _Revision:
    """Lo que `revisar` lleva de una revisión: las fronteras, las conexiones hechas y lo que se llegó a mirar."""

    def __init__(self, peticion, disco, red, reloj, terminal):
        self.peticion, self.disco, self.red, self.reloj, self.terminal = peticion, disco, red, reloj, terminal
        self.conexiones = []
        self.presupuesto = Presupuesto(maximas=MAXIMO_DE_PETICIONES)
        self.empezada = False
        self.tiempo_de_red = 0
        self.sin_conexion = False
        self.github_cerrado = None
        self.certificados_malos = []
        self.datos = None
        self.ahora = None
        self.casa = None
        self.zip_leido = None
        self.nombre = None
        self.version_del_zip = None
        self.afirmaciones = Afirmaciones()
        self.miradas = []
        self.no_mirado = []
        self.temporales = []


# --- Preguntar --------------------------------------------------------------------------------------------------------------

def _preguntar(rev, texto):
    """Pregunta; si se cierra la entrada, antes de empezar es un error de entrada y después, una cancelación (4.1).

    Si la respuesta no llega, acaba la línea: sin el Intro de quien contesta, lo siguiente saldría pegado a la pregunta."""
    try:
        return rev.terminal.preguntar(texto)
    except KeyboardInterrupt:
        # Ctrl-C ante la pregunta: lo trata `revisar` (N47).
        rev.terminal.decir("")
        raise
    except EOFError:
        # La entrada se cerró: no hay quien conteste.
        rev.terminal.decir("")
        if rev.empezada:
            raise _EntradaCerrada from None
        raise ErrorDeEntrada(X06.format(motivo=SIN_QUIEN_CONTESTE), CODIGO_DE_SALIDA_SIN_EMPEZAR) from None


def _una_ruta(rev, valor, pregunta, que):
    """Una ruta dada o preguntada, hasta `INTENTOS_DE_UNA_ENTRADA` veces (N01, N02). Sin preguntas, a la primera que no vale, se sale."""
    intentos = 0
    while True:
        if valor is None:
            if not rev.peticion.con_preguntas:
                raise ErrorDeEntrada(X06.format(motivo=f"falta {que}"), CODIGO_DE_SALIDA_SIN_EMPEZAR)
            valor = _preguntar(rev, pregunta)
        motivo = rev.disco.comprobar_entrada(valor, que)
        if motivo is None:
            return valor.strip()
        intentos += 1
        if intentos >= INTENTOS_DE_UNA_ENTRADA or not rev.peticion.con_preguntas:
            raise ErrorDeEntrada(X06.format(motivo=motivo), CODIGO_DE_SALIDA_SIN_EMPEZAR)
        rev.terminal.decir(X05.format(motivo=motivo, n=intentos, total=INTENTOS_DE_UNA_ENTRADA))
        valor = None


# --- La mirada técnica (R8) ------------------------------------------------------------------------------------------------

def _arbol(texto):
    try:
        return ast.parse(texto)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        # No se puede leer como Python: `analizar_fichero` busca por texto y lo dice (N09).
        return None


def mirada_tecnica(zip_leido, casa, repositorio_confirmado=None):
    """`ZipLeido`, `Casa` y el repositorio U -> `ResultadoTecnico`: la `Mirada`, la `FormaDeNodo`, las `Descarga` y lo no mirado (R8).

    Fichero sin leer o tabla de importaciones incompleta (N68): va a `no_mirado` y la mirada queda parcial. No falla."""
    zip_leido.raiz = forma.decidir_la_raiz([f.ruta for f in zip_leido.ficheros])
    forma_del_nodo = forma.decidir_la_forma(zip_leido)
    hallazgos = list(forma.hallazgos_del_zip(zip_leido))
    corren_solos = set(forma.ficheros_que_corren_solos(zip_leido))
    contexto = analisis_codigo.contexto_del_analisis(zip_leido.ficheros)
    version_de_torch = next((p.version for p in casa.paquetes if p.nombre == PAQUETE_DE_TORCH), None)
    no_mirado, filas, cargas = [], [], []
    for fichero in zip_leido.ficheros:
        if fichero.contenido is None:
            if fichero.motivo_de_no_leido:
                no_mirado.append((fichero.ruta, fichero.motivo_de_no_leido))
            continue
        texto = fichero.contenido.decode("utf-8", "ignore")
        nombre = fichero.ruta.rsplit("/", 1)[-1]
        if fichero.ruta.endswith(EXTENSION_DE_PYTHON):
            arbol = _arbol(texto)
            tabla = importaciones.armar_tabla(arbol, fichero.ruta, zip_leido.ficheros, contexto.importaciones) if arbol is not None else None
            hallazgos += analisis_codigo.analizar_fichero(fichero.ruta, texto, fichero.ruta in corren_solos, contexto, tabla)
            if tabla is not None:
                incompleta = importaciones.hallazgo_de_tabla_incompleta(tabla)
                if incompleta is not None:
                    hallazgos.append(incompleta)
                sin_mirar = importaciones.no_mirado_de_la_tabla(tabla)
                if sin_mirar is not None:
                    no_mirado.append(sin_mirar)
                filas += descargas.encontrar_descargas(arbol, tabla, fichero.ruta)
                halladas, dudosas = importaciones.cargas_de_pickle(arbol, tabla)
                cargas += halladas
                hallazgos += dudosas
        elif fichero.ruta.endswith(EXTENSION_DE_JAVASCRIPT):
            hallazgos += analisis_codigo.analizar_js(fichero.ruta, texto)
        elif nombre == FICHERO_DE_REQUISITOS:
            hallazgos += analisis_codigo.analizar_requisitos(fichero.ruta, texto)
        if fichero.ruta.endswith(EXTENSIONES_DE_PESOS_CON_PICKLE):
            hallazgos += pickles.hallazgos_de_pickle(pickles.examinar_pickle(fichero.contenido, fichero.ruta, fichero.tamano_declarado))
    cargas = [descargas.valorar_carga(c, version_de_torch) for c in cargas]
    descargas.relacionar_cargas_y_descargas(cargas, filas)
    filas = [descargas.clasificar_descarga(d, version_de_torch, repositorio_confirmado, cargas) for d in filas]
    de_las_descargas, _ = descargas.hallazgos_de_descargas(filas, cargas)
    hallazgos += de_las_descargas + analisis_codigo.hallazgos_de_ejecutables(zip_leido)
    mirada = Mirada(nombre="tecnica", estado="parcial" if no_mirado else "hecha", hallazgos=analisis_codigo.juntar_por_familia_y_fichero(hallazgos))
    return ResultadoTecnico(mirada, forma_del_nodo, filas, no_mirado)


# --- La red: una petición con su reintento, y la espera del límite (R10 a R19) ----------------------------------------------

def _hora(rev, segundos):
    return rev.ahora.fromtimestamp(segundos, rev.ahora.tzinfo).strftime(FORMATO_DE_LA_HORA)


def _pedir(rev, anfitrion, ruta, para_que, cuenta_como="primera"):
    """Una petición a través de `red.pedir`, contada, con el tiempo gastado. Una que no salió no es una conexión y no se apunta."""
    antes = rev.reloj.ahora()
    respuesta = rev.red.pedir(anfitrion, ruta, rev.presupuesto, para_que, cuenta_como)
    rev.tiempo_de_red += (rev.reloj.ahora() - antes).total_seconds()
    if respuesta.causa_del_fallo not in CAUSAS_DE_UNA_PETICION_QUE_NO_SALIO:
        rev.conexiones.append(respuesta)
    return respuesta


def _pedir_con_reintento(rev, anfitrion, ruta, para_que):
    """Una petición, sus saltos de redirección y, si cae la red o el servidor, un solo reintento si cabe en el tope (0.9, N44, N48)."""
    if anfitrion in rev.certificados_malos:
        return RespuestaDeRed(destino=anfitrion, ruta=ruta, para_que=para_que, causa_del_fallo=CAUSA_CERTIFICADO_NO_VALIDO)
    if rev.sin_conexion:
        return RespuestaDeRed(destino=anfitrion, ruta=ruta, para_que=para_que, causa_del_fallo=CAUSAS_QUE_SE_REINTENTAN[0])
    if rev.tiempo_de_red > TIEMPO_MAXIMO_DE_LA_RED:
        return RespuestaDeRed(destino=anfitrion, ruta=ruta, para_que=para_que, causa_del_fallo=CAUSA_RED_AGOTADA)
    respuesta = _pedir(rev, anfitrion, ruta, para_que)
    saltos = 0
    while respuesta.seguir_en and saltos < MAXIMO_DE_PETICIONES:
        saltos += 1
        respuesta = _pedir(rev, anfitrion, respuesta.seguir_en, para_que, "salto")
    if respuesta.causa_del_fallo == CAUSA_CERTIFICADO_NO_VALIDO:
        rev.certificados_malos.append(anfitrion)  # sin reintento, y a ese anfitrión no se le vuelve a pedir nada
        return respuesta
    cae = respuesta.causa_del_fallo in CAUSAS_QUE_SE_REINTENTAN or (respuesta.codigo or 0) >= CODIGO_DE_HTTP_DESDE_EL_QUE_FALLA_EL_SERVIDOR
    if cae and rev.presupuesto.usadas < rev.presupuesto.maximas:
        rev.reloj.dormir(ESPERA_ENTRE_REINTENTOS)
        segunda = _pedir(rev, anfitrion, ruta, para_que, "reintento")
        if segunda.causa_del_fallo not in CAUSAS_DE_UNA_PETICION_QUE_NO_SALIO:
            respuesta = segunda
    if respuesta.causa_del_fallo in CAUSAS_QUE_SE_REINTENTAN:
        rev.sin_conexion = True  # tras su reintento, no se sigue pidiendo (0.9)
    return respuesta


def _leer_limite(respuesta):
    """La respuesta de `/rate_limit` -> (quedan, de cuántas, se renueva a las…) o ninguno si no se pudo saber."""
    try:
        nucleo = respuesta.cuerpo["resources"]["core"]
        quedan, de_cuantas, renovacion = nucleo["remaining"], nucleo["limit"], nucleo["reset"]
    except (KeyError, TypeError):
        # La respuesta no trae lo que debería: no se estima.
        return None
    if not all(isinstance(v, int) for v in (quedan, de_cuantas, renovacion)):
        return None
    return quedan, de_cuantas, renovacion


def _consultar_el_limite(rev):
    respuesta = _pedir(rev, ANFITRION_DE_LA_API_DE_GITHUB, RUTA_DE_LA_CONSULTA_DEL_LIMITE, "cuántas peticiones quedan en GitHub", "limite")
    limite = _leer_limite(respuesta)
    if limite is None:
        rev.terminal.decir(X16)
    return limite


def _elegir(rev, validas):
    while True:
        respuesta = _preguntar(rev, LA_ELECCION).strip().lower()
        if respuesta in validas:
            return respuesta


def _esperar(rev, hasta):
    """Duerme hasta la renovación más el margen, con una cuenta atrás. Ctrl-C aquí cuenta como cancelar (N47)."""
    try:
        while True:
            faltan = hasta + MARGEN_TRAS_LA_RENOVACION - rev.reloj.ahora().timestamp()
            if faltan <= 0:
                return
            minutos, segundos = divmod(int(faltan), SEGUNDOS_POR_MINUTO)
            rev.terminal.decir(X15.format(faltan=FORMATO_DE_LOS_SEGUNDOS.format(minutos, segundos), hora=_hora(rev, hasta)))
            rev.reloj.dormir(min(PASO_DE_LA_CUENTA_ATRAS, faltan))
    except KeyboardInterrupt:
        # Ctrl-C mientras duerme la espera: lo mismo que la «c» (N47).
        raise CanceladoPorQuienRevisa from None


def _cuanto_queda(rev, plan_completo, nombre):
    """Lo que se puede gastar en GitHub: `None` si no se pregunta o no se pudo saber; si no, lo que quedó tras decidir con quien revisa (R13 a R17b)."""
    de_github = [p for p in plan_completo.hechas if p.destino == ANFITRION_DE_LA_API_DE_GITHUB]
    if not de_github or rev.sin_conexion:
        return None
    minimo = len(de_github)
    maximo = minimo + (plan_completo.maximo - plan_completo.minimo)
    limite = _consultar_el_limite(rev)
    if limite is None or limite[0] >= maximo:
        return None if limite is None else limite[0]
    quedan, de_cuantas, renovacion = limite
    if not rev.peticion.con_preguntas:
        return quedan
    cerca = renovacion - rev.reloj.ahora().timestamp() < ESPERA_MAXIMA_PARA_EL_LIMITE
    rev.terminal.decir(X13.format(quedan=quedan, de=de_cuantas, a=minimo, b=maximo, hora=_hora(rev, renovacion)))
    rev.terminal.decir(X13_ESPERAR if cerca else X13_SIN_ESPERAR)
    if not cerca:
        rev.terminal.decir(X13_VOLVER.format(hora=_hora(rev, renovacion)))
    eleccion = _elegir(rev, (RESPUESTAS_ESPERAR, RESPUESTAS_SEGUIR, RESPUESTAS_CANCELAR) if cerca else (RESPUESTAS_SEGUIR, RESPUESTAS_CANCELAR))
    if eleccion == RESPUESTAS_CANCELAR:
        raise CanceladoPorQuienRevisa
    if eleccion == RESPUESTAS_SEGUIR:
        return quedan
    _esperar(rev, renovacion)
    despues = _consultar_el_limite(rev)
    if despues is None or despues[0] >= maximo:
        return None if despues is None else despues[0]
    rev.terminal.decir(X14.format(quedan=despues[0], de=despues[1], a=minimo, b=maximo))
    if _elegir(rev, (RESPUESTAS_SEGUIR, RESPUESTAS_CANCELAR)) == RESPUESTAS_CANCELAR:
        raise CanceladoPorQuienRevisa
    return despues[0]


def _la_puerta_se_cerro(rev, respuesta):
    """403 o 429 con el límite agotado: GitHub cerró la puerta; no se le vuelve a pedir nada (0.9, N48)."""
    if respuesta.codigo in LOS_QUE_DICEN_LIMITE_AGOTADO and (respuesta.limite_restante == 0 or rev.presupuesto.quedan_en_github == 0):
        renovacion = rev.presupuesto.se_renueva_a
        rev.github_cerrado = CAUSA_GITHUB_CERRADO.format(hora=_hora(rev, renovacion)) if renovacion else CAUSA_GITHUB_CERRADO_SIN_HORA


def _identidad_de(ruta):
    return ruta.split("/repos/", 1)[1] if "/repos/" in ruta else None


def consultar(rev, afirmaciones, nombre):
    """R10 a R19: el registro, el límite, y lo que quepa de GitHub. Devuelve `Consulta` con los cuerpos y la `Afirmaciones` con R.

    `CanceladoPorQuienRevisa` si se elige «c» o salta Ctrl-C mientras duerme la espera; cualquier otro `KeyboardInterrupt` pasa."""
    no_mirado = []
    registro = None
    if nombre is not None:
        registro = reputacion.leer_estado_del_registro(
            _pedir_con_reintento(rev, ANFITRION_DEL_REGISTRO, f"/nodes/{nombre}", "lo que dice el registro de Comfy de este nodo"))
    repositorio_del_registro = reputacion.normalizar_repositorio(registro.repositorio) if registro is not None and registro.repositorio else None
    afirmaciones = Afirmaciones(afirmaciones.z, afirmaciones.u, repositorio_del_registro, afirmaciones.relacion)
    plan_completo = reputacion.calcular_peticiones(afirmaciones, nombre, None)
    quedan = _cuanto_queda(rev, plan_completo, nombre)
    plan = reputacion.calcular_peticiones(afirmaciones, nombre, quedan)
    no_mirado += [(f"{p.destino}{p.ruta}", MOTIVO_DE_LO_SACRIFICADO) for p in plan.sacrificadas]
    cuerpos, autor, paginas = {}, None, []
    for peticion in plan.hechas:
        if peticion.destino != ANFITRION_DE_LA_API_DE_GITHUB:
            continue
        if rev.github_cerrado:
            break
        if peticion.ruta.endswith("/repos"):
            paginas = _paginas_de_repositorios(rev, peticion, autor)
            continue
        respuesta = _pedir_con_reintento(rev, peticion.destino, peticion.ruta, peticion.para_que)
        _la_puerta_se_cerro(rev, respuesta)
        cuerpo = respuesta.cuerpo if isinstance(respuesta.cuerpo, dict) and respuesta.codigo == HTTPStatus.OK else None
        if peticion.ruta.startswith("/users/"):
            autor = autor or cuerpo
        else:
            identidad = _identidad_de(peticion.ruta)
            for clave, texto in (("u", afirmaciones.u), ("z", afirmaciones.z), ("r", afirmaciones.r)):
                if texto is not None and identidad is not None and identidad.lower() == _normal(texto):
                    cuerpos.setdefault(clave, cuerpo)
    if rev.github_cerrado:
        no_mirado.append((ANFITRION_DE_LA_API_DE_GITHUB, rev.github_cerrado))
    return Consulta(registro, cuerpos, autor, paginas, no_mirado), afirmaciones


def _normal(texto):
    return (reputacion.normalizar_repositorio(f"https://github.com/{texto}") or texto).lower()


def _paginas_de_repositorios(rev, peticion, autor):
    propietario = peticion.ruta.removesuffix("/repos").rsplit("/", 1)[-1]
    base = f"/orgs/{propietario}/repos" if isinstance(autor, dict) and autor.get("type") == ORGANIZACION else peticion.ruta
    paginas, numero = [], PRIMERA_PAGINA_DE_REPOSITORIOS
    while numero <= MAXIMO_DE_PAGINAS_DE_REPOSITORIOS and not rev.github_cerrado:
        respuesta = _pedir_con_reintento(rev, peticion.destino, f"{base}?per_page={REPOSITORIOS_POR_PAGINA}&page={numero}", peticion.para_que)
        _la_puerta_se_cerro(rev, respuesta)
        if not isinstance(respuesta.cuerpo, list) or respuesta.codigo != HTTPStatus.OK:
            break
        paginas.append(respuesta.cuerpo)
        if len(respuesta.cuerpo) < REPOSITORIOS_POR_PAGINA:
            break
        numero += 1
    return paginas


def _sin_mirar_la_reputacion(motivo, afirmaciones):
    rep = Reputacion(estado="no_mirada", motivo=motivo)
    return reputacion.mirada_de_reputacion(rep, afirmaciones), rep


def _reparo_del_certificado(anfitrion):
    return Hallazgo(familia="R", gravedad="reparo", que_es=MOTIVO_DEL_CERTIFICADO.format(anfitrion=anfitrion),
                    por_que_importa="Alguien puede estar contestando en nombre de ese anfitrión, o la conexión está mal configurada: lo que dijo no se ha usado.",
                    que_seria_normal="Un certificado válido para ese anfitrión.", que_abrir=f"La conexión a {anfitrion} desde esta máquina (hora, intermediarios, red).", norma="N48")


def _mirar_la_reputacion(rev, afirmaciones, nombre):
    """R10 a R20: la mirada de reputación, la `Reputacion` y las `Afirmaciones` con su relación. Un certificado que no vale deja un reparo."""
    mirada, rep, afirmaciones = _la_reputacion(rev, afirmaciones, nombre)
    for anfitrion in rev.certificados_malos:
        mirada.hallazgos.append(_reparo_del_certificado(anfitrion))
        rev.no_mirado.append((anfitrion, MOTIVO_DEL_CERTIFICADO.format(anfitrion=anfitrion)))
    return mirada, rep, afirmaciones


def _la_reputacion(rev, afirmaciones, nombre):
    if rev.peticion.sin_red:
        mirada, rep = _sin_mirar_la_reputacion(MOTIVO_SIN_RED, afirmaciones)
        return mirada, rep, afirmaciones
    if afirmaciones.u is None:
        mirada, rep = _sin_mirar_la_reputacion(MOTIVO_SIN_CONFIRMAR, afirmaciones)
        return mirada, rep, afirmaciones
    consulta, afirmaciones = consultar(rev, afirmaciones, nombre)
    rev.no_mirado += consulta.no_mirado
    afirmaciones = reputacion.relacionar_repositorios(afirmaciones, consulta.repositorios)
    registro = consulta.registro
    if consulta.repositorios.get("u") is None and (registro is None or registro.estado != "hecha"):
        motivo = next((c.causa_del_fallo for c in rev.conexiones if c.causa_del_fallo), None) or (registro.motivo if registro else None) or CAUSAS_QUE_SE_REINTENTAN[0]
        mirada, rep = _sin_mirar_la_reputacion(motivo, afirmaciones)
        return mirada, rep, afirmaciones
    conteo = reputacion.contar_repositorios(consulta.paginas) if consulta.paginas else None
    rep = reputacion.senales_de_reputacion(consulta.repositorios.get("u"), consulta.autor, registro, afirmaciones, rev.ahora.date(), conteo)
    return reputacion.mirada_de_reputacion(rep, afirmaciones, rev.version_del_zip), rep, afirmaciones


# --- Los informes ------------------------------------------------------------------------------------------------------------

def _sellos(rev):
    return rev.ahora.strftime(FORMATO_DE_LA_FECHA), rev.ahora.strftime(FORMATO_DEL_NOMBRE_DE_LA_CARPETA)


def _nombre_para_una_carpeta(nombre, huella):
    limpio = "".join(c if (c.isalnum() and c.isascii()) or c in "-_." else CARACTER_QUE_SUSTITUYE for c in (nombre or ""))
    return limpio[:LARGO_MAXIMO_DEL_NOMBRE_DE_UN_NODO_EN_UNA_CARPETA] if limpio.strip(CARACTER_QUE_SUSTITUYE) else huella[:LARGO_DE_LA_HUELLA_CORTA]


def _guardar(rev, md, js, carpeta):
    """Guarda un informe. Si no se puede, dice por qué y lo enseña entero por pantalla (X20). Devuelve la ruta o ninguna."""
    ruta, aviso = rev.disco.guardar_informe(md, js, rev.datos, carpeta)
    if ruta is None:
        rev.terminal.decir(X20.format(motivo=aviso))
        rev.terminal.decir(md)
    return ruta


def _informe_de_la_casa(rev, fecha, carpeta):
    """R4: el informe de la casa, con los temporales que haya."""
    resumen = compatibilidad.informe_de_la_casa(rev.casa)
    md, js = informes.armar_informe_de_la_casa(resumen, fecha, rev.temporales)
    _guardar(rev, md, js, carpeta)


def _temporales(rev):
    """Los temporales sin renombrar (N62), y lo que no se pudo ver al buscarlos, a «Lo que no he podido mirar»."""
    encontrados, no_vistos = rev.disco.buscar_temporales(rev.datos)
    return ([(ruta, MOTIVO_DE_UN_TEMPORAL.format(tamano=tamano, fecha=rev.ahora.fromtimestamp(marca, rev.ahora.tzinfo).strftime(FORMATO_DE_LA_FECHA)))
             for ruta, tamano, marca in encontrados]
            + [(ruta, MOTIVO_DE_UN_TEMPORAL_NO_VISTO.format(motivo=motivo)) for ruta, motivo in no_vistos])


def _dato_del_proyecto(pyproject, clave):
    """El texto del `pyproject.toml` y una clave de `[project]` -> su valor, o ninguno si no es un texto o no se lee."""
    if pyproject is None:
        return None
    try:
        valor = tomllib.loads(pyproject).get("project", {}).get(clave)
    except (ValueError, RecursionError, AttributeError):
        # Un `pyproject.toml` que no se lee: el nodo no tiene nombre ni versión legibles.
        return None
    return valor if isinstance(valor, str) and valor.strip() else None


def _pyproject(zip_leido):
    fichero = next((f for f in zip_leido.ficheros if f.ruta == zip_leido.raiz + FICHERO_DE_PROYECTO and f.contenido is not None), None)
    return fichero.contenido.decode("utf-8", "ignore") if fichero is not None else None


def _cancelar(rev, interrumpida=False):
    """La «c» o Ctrl-C mientras duerme: el informe cancelado, el índice y la salida 3 (o, con la entrada cerrada, la 130)."""
    fecha, sello = _sellos(rev)
    miradas = [m for m in rev.miradas] + [Mirada(nombre="reputacion", estado="no_mirada", motivo="la revisión se canceló")]
    informe = Informe(fecha=fecha, nombre_del_nodo=rev.nombre or "", huella_del_zip=rev.zip_leido.huella, miradas=miradas, no_mirado=list(rev.no_mirado) + list(rev.temporales),
                      conexiones=list(rev.conexiones), casa=rev.casa)
    md, js = informes.armar_informe_cancelado(informe)
    ruta = _guardar(rev, md, js, f"{sello}_{_nombre_para_una_carpeta(rev.nombre, rev.zip_leido.huella)}")
    if ruta is not None:
        rev.disco.anotar_en_el_indice(LineaDelIndice(fecha=fecha, huella=rev.zip_leido.huella, nombre=rev.nombre or "", veredicto="cancelada", ruta_del_informe=ruta), rev.datos)
    if interrumpida:
        rev.terminal.decir(informes.linea_interrumpido(rev.conexiones))
        rev.terminal.decir(X18_RUTA.format(ruta=ruta) if ruta is not None else X18_SIN_GUARDAR)
        return CODIGO_DE_SALIDA_INTERRUMPIDA
    rev.terminal.decir(X19.format(ruta=ruta) if ruta is not None else X18_SIN_GUARDAR)
    return CODIGO_DE_SALIDA_CANCELADA


# --- El recorrido (5.5) --------------------------------------------------------------------------------------------------------

def _repositorio_confirmado(rev, z):
    """R7: el repositorio que confirma quien revisa (U), preguntándolo si hay preguntas y no lo dio (0.11)."""
    dado = rev.peticion.repositorio
    if dado is not None or not rev.peticion.con_preguntas or rev.peticion.sin_red:
        return dado
    respuesta = _preguntar(rev, X08.format(z=z) if z else X09).strip()
    return respuesta or z


def _recorrido(rev):
    peticion, terminal = rev.peticion, rev.terminal
    rev.datos = rev.disco.carpeta_de_datos()
    rev.ahora = rev.reloj.ahora()
    fecha, sello = _sellos(rev)
    ruta_de_la_casa = _una_ruta(rev, peticion.casa, X01, ESPERADO_LA_CASA)
    nucleo = _una_ruta(rev, peticion.ruta_del_nucleo, X02, ESPERADO_EL_NUCLEO) if peticion.ruta_del_nucleo else None
    entorno = _una_ruta(rev, peticion.ruta_del_entorno, X03, ESPERADO_EL_ENTORNO) if peticion.ruta_del_entorno else None
    rev.casa = rev.disco.leer_casa(ruta_de_la_casa, nucleo, entorno)
    if rev.casa.es_parcial:
        nucleo = nucleo or _una_ruta(rev, None, X02, ESPERADO_EL_NUCLEO)
        entorno = entorno or _una_ruta(rev, None, X03, ESPERADO_EL_ENTORNO)
        rev.casa = rev.disco.leer_casa(ruta_de_la_casa, nucleo, entorno)
    rev.temporales = _temporales(rev)
    _informe_de_la_casa(rev, fecha, f"{sello}_{NOMBRE_DE_LA_CARPETA_DE_LA_CASA}")
    ruta_del_zip = _una_ruta(rev, peticion.zip, X04, ESPERADO_EL_ZIP)
    rev.zip_leido = rev.disco.abrir_zip(ruta_del_zip)
    rev.empezada = True
    if rev.zip_leido.motivo is not None or (rev.zip_leido.ficheros and all(f.cifrado for f in rev.zip_leido.ficheros)):
        motivo = rev.zip_leido.motivo or "todo el zip está cifrado"
        rev.miradas = [Mirada(nombre=n, estado="no_mirada", motivo=motivo) for n in ("tecnica", "reputacion", "compatibilidad")]
        rev.no_mirado.append((ruta_del_zip, motivo))
        return _terminar(rev, None, None, [], None, Afirmaciones(), [])
    rev.zip_leido.raiz = forma.decidir_la_raiz([f.ruta for f in rev.zip_leido.ficheros])
    pyproject = _pyproject(rev.zip_leido)
    rev.nombre = _dato_del_proyecto(pyproject, "name")
    rev.version_del_zip = _dato_del_proyecto(pyproject, "version")
    z = reputacion.leer_afirmaciones(pyproject, None).z
    confirmado = _repositorio_confirmado(rev, z)
    rev.afirmaciones = reputacion.leer_afirmaciones(pyproject, confirmado)
    if peticion.sin_red:
        terminal.decir(X12)
    elif rev.afirmaciones.u is not None:
        if rev.afirmaciones.z is not None and rev.afirmaciones.z.lower() != rev.afirmaciones.u.lower():
            terminal.decir(X10.format(u=rev.afirmaciones.u, z=rev.afirmaciones.z))
        terminal.decir(reputacion.anunciar(rev.afirmaciones, rev.nombre))
    tecnico = mirada_tecnica(rev.zip_leido, rev.casa, reputacion.normalizar_repositorio(rev.afirmaciones.u) if rev.afirmaciones.u else None)
    rev.miradas = [tecnico.mirada]
    rev.no_mirado += tecnico.no_mirado
    dependencias = compatibilidad.comparar_con_la_casa(compatibilidad.dependencias_del_nodo(rev.zip_leido), rev.casa)
    de_compatibilidad = compatibilidad.mirada_de_compatibilidad(dependencias, rev.casa, compatibilidad.requires_comfyui_del_nodo(rev.zip_leido),
                                                               compatibilidad.declara_que_no_pide_nada(rev.zip_leido))
    rev.miradas.append(de_compatibilidad)
    de_reputacion, rep, afirmaciones = _mirar_la_reputacion(rev, rev.afirmaciones, rev.nombre)
    rev.miradas.append(de_reputacion)
    return _terminar(rev, tecnico, dependencias, tecnico.descargas, rep, afirmaciones, dependencias)


def _terminar(rev, tecnico, dependencias, filas, rep, afirmaciones, _dependencias):
    """R21 a R24: el veredicto, el informe, el índice y lo que se dice."""
    fecha, sello = _sellos(rev)
    orden = {nombre: i for i, (nombre, _) in enumerate(informes.LAS_TRES_MIRADAS)}
    miradas = sorted(rev.miradas, key=lambda m: orden[m.nombre])
    decision = veredicto.decidir(miradas)
    informe = Informe(fecha=fecha, nombre_del_nodo=rev.nombre or "", huella_del_zip=rev.zip_leido.huella, veredicto=decision, miradas=miradas,
                      descargas=list(filas), no_mirado=list(rev.no_mirado) + list(rev.temporales), conexiones=list(rev.conexiones),
                      forma=tecnico.forma if tecnico is not None else None, casa=rev.casa, dependencias=list(dependencias or []),
                      reputacion=rep, afirmaciones=afirmaciones)
    md, js = informes.armar_informe(informe)
    ruta = _guardar(rev, md, js, f"{sello}_{_nombre_para_una_carpeta(rev.nombre, rev.zip_leido.huella)}")
    if ruta is not None:
        rev.disco.anotar_en_el_indice(LineaDelIndice(fecha=fecha, huella=rev.zip_leido.huella, nombre=rev.nombre or "", veredicto=decision.texto, ruta_del_informe=ruta), rev.datos)
    sin_reputacion = next((m for m in miradas if m.nombre == "reputacion"), None)
    linea = X18_SIN_REPUTACION if sin_reputacion is not None and sin_reputacion.estado == "no_mirada" else X18
    rev.terminal.decir(linea.format(veredicto=decision.texto, porque=decision.porque))
    rev.terminal.decir(X18_RUTA.format(ruta=ruta) if ruta is not None else X18_SIN_GUARDAR)
    return CODIGO_DE_SALIDA_HECHA


def revisar(peticion, disco, red, reloj, terminal):
    """`Peticion` y las cuatro fronteras -> el código de salida (0, 2, 3 o 130). Cualquier otra excepción sube (N61)."""
    rev = _Revision(peticion, disco, red, reloj, terminal)
    try:
        try:
            return _recorrido(rev)
        except ErrorDeEntrada as error:
            terminal.decir(error.mensaje)
            return error.codigo
        except CanceladoPorQuienRevisa:
            return _cancelar(rev)
        except _EntradaCerrada:
            return _cancelar(rev, interrumpida=True)
    except KeyboardInterrupt:
        # Ctrl-C en cualquier otro punto, también mientras se trata una cancelación: la línea «Interrumpido» y el 130 (N47).
        terminal.decir(informes.linea_interrumpido(rev.conexiones))
        return CODIGO_DE_SALIDA_INTERRUMPIDA


def arrancar(argumentos, disco, red, reloj, terminal):
    """R1: la línea de órdenes y la revisión. Una opción mala es X07 y la salida 2, sin preguntar nada."""
    try:
        peticion = terminal.leer_orden(argumentos)
    except ErrorDeEntrada as error:
        terminal.decir(error.mensaje)
        return error.codigo
    return revisar(peticion, disco, red, reloj, terminal)
