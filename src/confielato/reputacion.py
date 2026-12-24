# SPDX-License-Identifier: GPL-3.0-or-later
"""La mirada de reputación (0.9, 0.11): de dónde viene el zip, qué dicen de él y cuánto se le puede creer.

Aquí solo hay funciones puras: reciben lo que ya contestaron GitHub y el registro de Comfy (diccionarios) y devuelven
registros. Quien sale a la red, cuenta las peticiones y duerme es `principal` (N44, N46, N47). Lo que falta no se
estima: la señal queda «no mirada» y el campo, «no disponible» (N48). Lo bueno del registro solo vale si su
repositorio es el confirmado; lo malo vale siempre (N49).
"""
import re
import tomllib
from datetime import datetime
from http import HTTPStatus

from .ajustes import (
    ANFITRION_DE_LA_API_DE_GITHUB,
    ANFITRION_DEL_REGISTRO,
    CLAVES_DE_LA_DIRECCION_DEL_REPOSITORIO,
    DIAS_DE_UN_AUTOR_NUEVO,
    DIAS_DE_UN_REPOSITORIO_NUEVO,
    DIAS_SIN_ACTUALIZAR_QUE_AVISAN,
    ESTADO_DE_UNA_VERSION_SIN_DAR_POR_BUENA,
    ESTRELLAS_MINIMAS,
    MARCAS_DEL_REGISTRO,
    MAXIMO_DE_CONSULTAS_DEL_LIMITE,
    MAXIMO_DE_PAGINAS_DE_REPOSITORIOS,
    MAXIMO_DE_PETICIONES,
    PAGINAS_DE_GITHUB,
    PALABRA_DE_LA_DESCRIPCION_DE_UN_NODO,
    PALABRA_DEL_NOMBRE_DE_UN_NODO,
    PREFIJO_DEL_TEMA_DE_UN_NODO,
    REPOSITORIOS_POR_PAGINA,
    SEGMENTOS_QUE_NOMBRAN_UN_REPOSITORIO,
    SENALES_QUE_HACEN_UNA_REPUTACION_DEBIL,
)
from .registros import (
    RASGO_DE_MARCA,
    RASGO_DE_REPUTACION_DEBIL,
    RASGO_DE_SUPLANTACION,
    Afirmaciones,
    ConteoDeRepositorios,
    EstadoDelRegistro,
    Hallazgo,
    Mirada,
    PeticionDeRed,
    PlanDePeticiones,
    Reputacion,
)

_DIRECCION_DE_GITHUB = re.compile(
    r"^(?:git\+)?(?:(?:https?|ssh)://)?(?:git@)?(?:www\.)?" + re.escape(PAGINAS_DE_GITHUB)
    + r"[/:](?P<dueno>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?(?:[/?#].*)?$", re.IGNORECASE)
_SEGMENTO = re.compile(r"^[A-Za-z0-9_.-]+$")
_SENALES = ("autor_nuevo", "repositorio_nuevo", "pocas_estrellas", "no_verificada_por_el_registro", "sin_actualizar")
_QUE_SENAL_ES_CADA_UNA = {"autor_nuevo": "el autor lleva poco tiempo en GitHub", "repositorio_nuevo": "el repositorio es nuevo",
                          "pocas_estrellas": "tiene pocas estrellas", "no_verificada_por_el_registro": "el registro de Comfy no lo da por verificado",
                          "sin_actualizar": "lleva mucho sin actualizarse"}
# De la más grave a la menos: la relación que se dice cuando hay dos afirmaciones distintas (0.11).
_PRECEDENCIA = ("sin_parentesco", "no_consta", "no_comparable", "fork", "dos_forks", "mismo_con_otro_nombre", "mismo")
_MISMO_REPOSITORIO = ("mismo", "mismo_con_otro_nombre")


# --- Las direcciones (0.11) -----------------------------------------------------------------------------------------

def _segmento_valido(texto):
    return bool(_SEGMENTO.match(texto)) and set(texto) != {"."}


def normalizar_repositorio(texto):
    """Una dirección de GitHub (con `.git`, barra final, subcarpetas, `git+`, `git@`…) -> `propietario/repositorio`, o ninguno."""
    if not isinstance(texto, str):
        return None
    m = _DIRECCION_DE_GITHUB.match(texto.strip())
    if m is None or not (_segmento_valido(m["dueno"]) and _segmento_valido(m["repo"])):
        return None
    return f"{m['dueno']}/{m['repo']}"


def _identidad(texto):
    """Lo que ya es `propietario/repositorio` o una dirección de GitHub -> `propietario/repositorio`; si no, ninguno."""
    if not isinstance(texto, str):
        return None
    partes = texto.strip().split("/")
    if len(partes) == SEGMENTOS_QUE_NOMBRAN_UN_REPOSITORIO and all(_segmento_valido(p) for p in partes):
        return texto.strip()
    return normalizar_repositorio(texto)


def _mismo_texto(a, b):
    return a is not None and b is not None and a.lower() == b.lower()


def leer_afirmaciones(pyproject, confirmado):
    """Texto del `pyproject.toml` y repositorio que confirma quien revisa -> `Afirmaciones` con Z y U (R sale del registro).

    Z es la primera de `Repository`, `Source` y `Source Code` de `[project.urls]`. Una dirección que no es de GitHub se
    guarda tal como está escrita (será «no comparable»). El README solo sirve para proponer U (lo hace `terminal`). No falla.
    """
    z = None
    datos = None
    if isinstance(pyproject, str):
        try:
            datos = tomllib.loads(pyproject)
        except (ValueError, RecursionError):
            # TOML mal formado, o tan anidado que no cabe: no hay Z, y no se adivina (N34).
            datos = None
    proyecto = datos.get("project") if isinstance(datos, dict) else None
    direcciones = proyecto.get("urls") if isinstance(proyecto, dict) else None
    if isinstance(direcciones, dict):
        en_minusculas = {str(k).lower(): v for k, v in direcciones.items()}
        for clave in CLAVES_DE_LA_DIRECCION_DEL_REPOSITORIO:
            valor = en_minusculas.get(clave.lower())
            if isinstance(valor, str) and valor.strip():
                z = normalizar_repositorio(valor) or valor.strip()
                break
    u = _identidad(confirmado) or (confirmado.strip() if isinstance(confirmado, str) and confirmado.strip() else None)
    return Afirmaciones(z=z, u=u, r=None)


# --- Qué se pregunta, y qué se sacrifica (0.11, N45) --------------------------------------------------------------------

def _nombre_valido(nombre):
    return isinstance(nombre, str) and _segmento_valido(nombre)


def calcular_peticiones(afirmaciones, nombre_del_nodo, limite):
    """`Afirmaciones`, nombre del nodo y lo que queda del límite de GitHub -> `PlanDePeticiones`. No falla.

    El orden es el de 0.11: (1) el registro; (2) el repositorio confirmado; (3) el de cada afirmación distinta; (4) el autor
    del confirmado; (5) el de cada afirmación distinta; (6) la primera página de los repositorios del autor. Lo que no cabe
    en el límite se sacrifica de abajo arriba y queda «sin verificar». El registro no gasta límite de GitHub.
    """
    hechas = []
    if _nombre_valido(nombre_del_nodo):
        hechas.append(PeticionDeRed(ANFITRION_DEL_REGISTRO, f"/nodes/{nombre_del_nodo}", "lo que dice el registro de Comfy de este nodo"))
    u = _identidad(afirmaciones.u)
    en_github = []
    if u is not None:
        distintos = []
        for texto in (afirmaciones.z, afirmaciones.r):
            otro = _identidad(texto)
            if otro is not None and not _mismo_texto(otro, u) and not any(_mismo_texto(otro, d) for d in distintos):
                distintos.append(otro)
        en_github += [PeticionDeRed(ANFITRION_DE_LA_API_DE_GITHUB, f"/repos/{u}", "el repositorio de donde viene el zip")]
        en_github += [PeticionDeRed(ANFITRION_DE_LA_API_DE_GITHUB, f"/repos/{d}", "un repositorio que dice otra fuente, para compararlo") for d in distintos]
        autores = []
        for repositorio in [u] + distintos:
            autor = repositorio.split("/")[0]
            if not any(_mismo_texto(autor, a) for a in autores):
                autores.append(autor)
        en_github += [PeticionDeRed(ANFITRION_DE_LA_API_DE_GITHUB, f"/users/{a}", "desde cuándo está el autor en GitHub") for a in autores]
        en_github += [PeticionDeRed(ANFITRION_DE_LA_API_DE_GITHUB, f"/users/{autores[0]}/repos", "los repositorios del autor, para contar nodos y estrellas")]
    cabe = en_github if limite is None else en_github[:max(limite, 0)]
    sacrificadas = list(reversed(en_github[len(cabe):]))
    hechas += cabe
    paginas_de_mas = MAXIMO_DE_PAGINAS_DE_REPOSITORIOS - 1 if en_github and en_github[-1] in cabe else 0
    return PlanDePeticiones(hechas=hechas, sacrificadas=sacrificadas, minimo=len(hechas), maximo=min(len(hechas) + paginas_de_mas, MAXIMO_DE_PETICIONES))


def anunciar(afirmaciones, nombre_del_nodo):
    """`Afirmaciones` y el nombre del nodo -> el texto de 0.11, punto 1: qué se va a preguntar y a quién, antes de salir (X11).

    Dice solo lo que se sabe antes de salir: el repositorio del registro no se conoce hasta que contesta, y por eso se nombra por lo
    que es. Si U no es de GitHub, no nombra a GitHub. No falla."""
    frase = f"Voy a preguntar a {ANFITRION_DEL_REGISTRO} por el nodo {nombre_del_nodo}"
    u = _identidad(afirmaciones.u)
    if u is not None:
        z = _identidad(afirmaciones.z)
        frase += f" y a {ANFITRION_DE_LA_API_DE_GITHUB} por {u}"
        if z is not None and not _mismo_texto(z, u):
            frase += f", por el del zip ({z}), que es otro"
        frase += ", por el que el registro tenga apuntado si es otro"
    return (f"{frase}. Hasta {MAXIMO_DE_PETICIONES} peticiones en total, contados los reintentos y las redirecciones, "
            f"más hasta {MAXIMO_DE_CONSULTAS_DEL_LIMITE} consultas del límite que no gastan ninguna. Solo salen nombres públicos.")


# --- La relación entre repositorios (0.11, N49) ---------------------------------------------------------------------------

def _entero(cuerpo, clave):
    valor = cuerpo.get(clave) if isinstance(cuerpo, dict) else None
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None


def _origenes(cuerpo):
    """Los `id` de `parent` y `source` de un fork que GitHub da; vacío si no los da."""
    ids = set()
    for clave in ("parent", "source"):
        sub = cuerpo.get(clave)
        valor = _entero(sub, "id") if isinstance(sub, dict) else None
        if valor is not None:
            ids.add(valor)
    return ids


def _origen_comun(cuerpo):
    """El `source` de un fork (o su `parent` si no trae `source`)."""
    sub = cuerpo.get("source") if isinstance(cuerpo.get("source"), dict) else cuerpo.get("parent")
    return _entero(sub, "id") if isinstance(sub, dict) else None


def _relacion_entre(u, otro, cuerpo_de_u, cuerpo_del_otro):
    iu, io = _identidad(u), _identidad(otro)
    if iu is None or io is None:
        return "no_comparable"
    if _mismo_texto(iu, io):
        return "mismo"
    id_u, id_o = _entero(cuerpo_de_u, "id"), _entero(cuerpo_del_otro, "id")
    if id_u is None or id_o is None:
        return "no_consta"
    if id_u == id_o:
        return "mismo_con_otro_nombre"
    fork_u, fork_o = bool(cuerpo_de_u.get("fork")), bool(cuerpo_del_otro.get("fork"))
    origenes_u, origenes_o = (_origenes(cuerpo_de_u) if fork_u else set()), (_origenes(cuerpo_del_otro) if fork_o else set())
    if (fork_o and id_u in origenes_o) or (fork_u and id_o in origenes_u):
        return "fork"
    if (fork_u and not origenes_u) or (fork_o and not origenes_o):
        return "no_consta"  # GitHub no dice de quién es fork: no se puede afirmar nada (C7)
    if fork_u and fork_o and _origen_comun(cuerpo_de_u) == _origen_comun(cuerpo_del_otro):
        return "dos_forks"
    return "sin_parentesco"


def relacionar_repositorios(afirmaciones, cuerpos):
    """`Afirmaciones` y los cuerpos de `GET /repos/…` (`{"u": …, "z": …, "r": …}`, ninguno si no se tienen) -> las mismas
    `Afirmaciones` con su `relacion`: la peor de las de Z y R con U. Falta un `id` o un `parent`: `no_consta`. No falla."""
    if afirmaciones.u is None:
        return Afirmaciones(afirmaciones.z, afirmaciones.u, afirmaciones.r, "no_comparable")
    relaciones = ["mismo"]
    for clave, texto in (("z", afirmaciones.z), ("r", afirmaciones.r)):
        if texto is not None:
            relaciones.append(_relacion_entre(afirmaciones.u, texto, cuerpos.get("u"), cuerpos.get(clave)))
    peor = min(relaciones, key=_PRECEDENCIA.index)
    return Afirmaciones(afirmaciones.z, afirmaciones.u, afirmaciones.r, peor)


# --- Qué parece un nodo (N52) ---------------------------------------------------------------------------------------------

def parece_nodo(repositorio):
    """Un repositorio (diccionario de GitHub) -> (parece un nodo, se contó con campos que faltaban). No falla.

    Parece un nodo si no es un fork y su `topics` tiene alguno que empieza por `comfyui`, o su `name` contiene «comfy»,
    o su `description` contiene «comfyui», sin distinguir mayúsculas. Con campos que faltan se decide con los que haya.
    """
    if not isinstance(repositorio, dict):
        return False, True
    faltan = any(repositorio.get(c) is None for c in ("fork", "topics", "name")) or "description" not in repositorio  # GitHub da `null` si no tiene descripción
    if repositorio.get("fork"):
        return False, faltan
    temas = repositorio.get("topics")
    nombre, descripcion = repositorio.get("name"), repositorio.get("description")
    es = ((isinstance(temas, list) and any(isinstance(t, str) and t.lower().startswith(PREFIJO_DEL_TEMA_DE_UN_NODO) for t in temas))
          or (isinstance(nombre, str) and PALABRA_DEL_NOMBRE_DE_UN_NODO in nombre.lower())
          or (isinstance(descripcion, str) and PALABRA_DE_LA_DESCRIPCION_DE_UN_NODO in descripcion.lower()))
    return es, faltan


def contar_repositorios(paginas):
    """Páginas de repositorios de un autor (listas de diccionarios) -> `ConteoDeRepositorios`. No falla.

    Si se llegó al máximo de páginas y la última venía llena, las cifras son mínimas (`al_menos`).
    """
    conteo = ConteoDeRepositorios()
    for pagina in paginas:
        if not isinstance(pagina, list):
            conteo.solo_con_los_campos_disponibles = True
            continue
        for repositorio in pagina:
            if not isinstance(repositorio, dict):
                conteo.solo_con_los_campos_disponibles = True
                continue
            conteo.repositorios += 1
            estrellas = _entero(repositorio, "stargazers_count")
            conteo.estrellas += estrellas or 0
            es, faltan = parece_nodo(repositorio)
            conteo.parecen_nodo += es
            conteo.solo_con_los_campos_disponibles |= faltan or estrellas is None
    ultima = paginas[-1] if paginas else []
    conteo.al_menos = len(paginas) >= MAXIMO_DE_PAGINAS_DE_REPOSITORIOS and isinstance(ultima, list) and len(ultima) >= REPOSITORIOS_POR_PAGINA
    return conteo


# --- El registro de Comfy (0.7, 0.11, N50) ----------------------------------------------------------------------------------

def _texto_o_ninguno(valor):
    return valor if isinstance(valor, str) else None


def _numero_o_ninguno(valor):
    return valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) else None


LA_ULTIMA_VERSION = "la última versión del registro"  # así empieza la marca que es de una versión y no del nodo ni de su editor


def _marca_de(quien, estado):
    """`NodeStatusBanned`, `Deleted`, `flagged`… -> «el nodo está Banned», o ninguno si no es una marca (`Pending` no lo es)."""
    if not isinstance(estado, str):
        return None
    for marca in MARCAS_DEL_REGISTRO:
        if marca in estado.lower():
            return f"{quien} está {marca.capitalize()}"
    return None


def leer_estado_del_registro(respuesta):
    """`RespuestaDeRed` del registro (o ninguna) -> `EstadoDelRegistro`. Respuesta ilegible o caída: «no mirada». No falla."""
    if respuesta is None:
        return EstadoDelRegistro(motivo="sin respuesta del registro")
    if respuesta.codigo == HTTPStatus.NOT_FOUND:
        return EstadoDelRegistro(estado="hecha", conocido=False)
    cuerpo = respuesta.cuerpo
    if respuesta.causa_del_fallo or (respuesta.codigo is not None and respuesta.codigo != HTTPStatus.OK) or not isinstance(cuerpo, dict) \
            or not any(isinstance(cuerpo.get(c), str) for c in ("id", "name", "status", "repository")):
        motivo = respuesta.causa_del_fallo or (f"el registro respondió {respuesta.codigo}" if respuesta.codigo not in (None, HTTPStatus.OK) else "respuesta ilegible")
        return EstadoDelRegistro(motivo=motivo)
    editor = cuerpo.get("publisher") if isinstance(cuerpo.get("publisher"), dict) else {}
    version = cuerpo.get("latest_version") if isinstance(cuerpo.get("latest_version"), dict) else {}
    ultima = _texto_o_ninguno(version.get("version"))
    marcas = [m for m in (_marca_de("el nodo", cuerpo.get("status")), _marca_de("el editor", editor.get("status")),
                          _marca_de(f"{LA_ULTIMA_VERSION}, la {ultima}," if ultima else LA_ULTIMA_VERSION, version.get("status"))) if m is not None]
    return EstadoDelRegistro(estado="hecha", conocido=True, marcas=marcas, estado_de_la_ultima_version=_texto_o_ninguno(version.get("status")),
                             ultima_version=ultima, repositorio=_texto_o_ninguno(cuerpo.get("repository")),
                             descargas=_numero_o_ninguno(cuerpo.get("downloads")), estrellas=_numero_o_ninguno(cuerpo.get("github_stars")),
                             valoracion=_numero_o_ninguno(cuerpo.get("rating")), version_admitida_de_comfyui=_texto_o_ninguno(cuerpo.get("supported_comfyui_version")))


# --- Las cinco señales (0.7, N51) ----------------------------------------------------------------------------------------------

def _dias_desde(texto, hoy):
    if not isinstance(texto, str):
        return None
    try:
        fecha = datetime.fromisoformat(texto).date()
    except ValueError:
        # Una fecha que GitHub no escribe como debe: no se adivina.
        return None
    return (hoy - fecha).days


def _senal(si, dato):
    return "no_mirada" if dato is None else ("si" if si else "no")


def _del_mismo_repositorio(afirmaciones):
    if afirmaciones.r is None:
        return None
    return afirmaciones.relacion in _MISMO_REPOSITORIO


def senales_de_reputacion(repositorio, autor, registro, afirmaciones, hoy, conteo=None):
    """Cuerpos de GitHub (repositorio y autor de U), `EstadoDelRegistro`, `Afirmaciones`, la fecha de hoy y el conteo de
    repositorios del autor -> `Reputacion` con las cinco señales. Un campo que falta: la señal es `no_mirada` y el campo,
    «no disponible». Reputación débil: al menos dos señales (N51). No falla.
    """
    faltan = []
    repositorio = repositorio if isinstance(repositorio, dict) else None
    autor = autor if isinstance(autor, dict) else None
    if registro is None:
        registro = EstadoDelRegistro(motivo="sin respuesta del registro")

    def campo(cuerpo, nombre, como=None):
        valor = cuerpo.get(nombre) if cuerpo is not None else None
        if cuerpo is not None and valor is None:
            faltan.append(como or nombre)
        return valor

    dias_del_autor = _dias_desde(campo(autor, "created_at", "created_at del autor"), hoy)
    dias_del_repositorio = _dias_desde(campo(repositorio, "created_at"), hoy)
    dias_sin_empujar = _dias_desde(campo(repositorio, "pushed_at"), hoy)
    estrellas = _entero(repositorio, "stargazers_count") if repositorio is not None else None
    if repositorio is not None and estrellas is None:
        faltan.append("stargazers_count")
    archivado = campo(repositorio, "archived")
    del_mismo = _del_mismo_repositorio(afirmaciones)
    pendiente = isinstance(registro.estado_de_la_ultima_version, str) and ESTADO_DE_UNA_VERSION_SIN_DAR_POR_BUENA in registro.estado_de_la_ultima_version.lower()
    if registro.estado != "hecha":
        verificada = "no_mirada"
    elif registro.conocido is False or pendiente:  # lo malo del registro vale siempre
        verificada = "si"
    elif del_mismo:  # lo bueno solo vale si el repositorio es el mismo
        verificada = "no"
    else:
        verificada = "no_mirada"
    senales = {"autor_nuevo": _senal(dias_del_autor is not None and dias_del_autor < DIAS_DE_UN_AUTOR_NUEVO, dias_del_autor),
               "repositorio_nuevo": _senal(dias_del_repositorio is not None and dias_del_repositorio < DIAS_DE_UN_REPOSITORIO_NUEVO, dias_del_repositorio),
               "pocas_estrellas": _senal(estrellas is not None and estrellas < ESTRELLAS_MINIMAS, estrellas),
               "no_verificada_por_el_registro": verificada,
               "sin_actualizar": _senal(dias_sin_empujar is not None and dias_sin_empujar > DIAS_SIN_ACTUALIZAR_QUE_AVISAN, dias_sin_empujar)}
    con_si = sum(v == "si" for v in senales.values())
    sin_mirar = sum(v == "no_mirada" for v in senales.values())
    es_debil = True if con_si >= SENALES_QUE_HACEN_UNA_REPUTACION_DEBIL else (None if con_si + sin_mirar >= SENALES_QUE_HACEN_UNA_REPUTACION_DEBIL else False)
    motivos = []
    if repositorio is None:
        motivos.append("GitHub no contestó por el repositorio")
    if autor is None:
        motivos.append("GitHub no contestó por el autor")
    if registro.estado != "hecha":
        motivos.append(f"registro sin mirar: {registro.motivo}")
    if faltan:
        motivos.append("no disponible: " + ", ".join(faltan))
    del_todo_sin_mirar = repositorio is None and autor is None and registro.estado != "hecha"
    return Reputacion(
        estado="no_mirada" if del_todo_sin_mirar else ("parcial" if motivos or sin_mirar else "hecha"),
        motivo=("no se pudo mirar la reputación: " + "; ".join(motivos)) if del_todo_sin_mirar else ("; ".join(motivos) or None),
        senales=senales, es_debil=es_debil, archivado=archivado if isinstance(archivado, bool) else None,
        repositorios_del_autor=conteo.repositorios if conteo else None, estrellas_del_autor=conteo.estrellas if conteo else None,
        parecen_nodo=conteo.parecen_nodo if conteo else None, al_menos=bool(conteo and conteo.al_menos),
        contados_solo_con_los_campos_disponibles=bool(conteo and conteo.solo_con_los_campos_disponibles),
        estado_de_la_ultima_version=registro.estado_de_la_ultima_version, ultima_version=registro.ultima_version, marcas=list(registro.marcas), campos_no_disponibles=faltan,
        el_registro_es_del_mismo_repositorio=del_mismo)


# --- La mirada (0.7, 0.11) -------------------------------------------------------------------------------------------------------

def _hallazgo(gravedad, que_es, por_que, normal, abrir, norma, rasgos=()):
    return Hallazgo(familia="R", gravedad=gravedad, que_es=que_es, por_que_importa=por_que, que_seria_normal=normal, que_abrir=abrir,
                    norma=norma, rasgos=list(rasgos))


def _hallazgo_de_la_relacion(afirmaciones):
    dicen = f"el repositorio de donde viene el zip ({afirmaciones.u}); el zip dice {afirmaciones.z or 'nada'}; el registro dice {afirmaciones.r or 'nada'}"
    abrir = "La página del nodo en el registro de Comfy y la del repositorio."
    relacion = afirmaciones.relacion
    if relacion == "sin_parentesco":
        return _hallazgo("grave", f"Posible suplantación: sin parentesco entre {dicen}.", "Un zip impostor copia el nombre y el pyproject del original.",
                         "Que el zip venga del repositorio que declara.", abrir, "N49", (RASGO_DE_SUPLANTACION,))
    if relacion == "mismo_con_otro_nombre":
        return _hallazgo("nota", f"Es el mismo repositorio con otro nombre (renombrado o transferido): {dicen}.", "GitHub conserva el identificador al renombrar.",
                         "Que el nombre coincida.", abrir, "N49", ("renombrado",))
    if relacion in ("fork", "dos_forks"):
        return _hallazgo("reparo", f"Discrepancia de repositorio: uno es un fork del otro ({relacion}): {dicen}.", "El registro y sus descargas son del original; el código es el del fork.",
                         "Que el zip venga del repositorio del registro.", abrir, "N49", ("discrepancia",))
    if relacion in ("no_consta", "no_comparable"):
        return _hallazgo("reparo", f"Discrepancia sin verificar ({relacion}): {dicen}.", "No se pudo comprobar si los repositorios guardan parentesco.",
                         "Que las tres fuentes digan lo mismo.", abrir, "N49", ("discrepancia",))
    return None


def _hallazgo_de_la_marca(marca, ultima_version, version_del_zip):
    """Una marca del registro -> su hallazgo. Si es de una versión, dice si es la del zip; el veredicto es el mismo (regla 2)."""
    if not marca.startswith(LA_ULTIMA_VERSION):
        que_es, por_que = f"El registro de Comfy lo marca: {marca}.", "El equipo de Comfy marcó este nombre: basta para pararse, aunque el repositorio sea otro."
    else:
        if not ultima_version or not version_del_zip:
            comparada = "No se sabe si es la del zip"
        elif ultima_version == version_del_zip:
            comparada = "Es la misma que declara el zip"
        else:
            comparada = f"El zip declara otra, la {version_del_zip}"
        que_es, por_que = f"El registro de Comfy lo marca: {marca}. {comparada}.", "El equipo de Comfy marcó esa versión y ConFielato no sabe por qué: basta para pararse hasta saberlo."
    return _hallazgo("grave", que_es, por_que, "Que el registro no lo marque.", "La página del nodo en el registro de Comfy.", "N50", (RASGO_DE_MARCA,))


def mirada_de_reputacion(reputacion, afirmaciones, version_del_zip=None):
    """`Reputacion`, `Afirmaciones` y la versión que declara el zip -> `Mirada` de reputación. Sin red, o sin respuestas, queda «no mirada» (N53). No falla.

    Lleva rasgos para quien decide el veredicto: «marca» (regla 2), «suplantacion» (regla 3), «reputacion_debil» (reglas 6 y 7),
    «archivado» y «discrepancia» (regla 7).
    """
    if reputacion.estado == "no_mirada":
        return Mirada(nombre="reputacion", estado="no_mirada", motivo=reputacion.motivo, hallazgos=[])
    hallazgos = [_hallazgo_de_la_marca(marca, reputacion.ultima_version, version_del_zip) for marca in reputacion.marcas]
    de_la_relacion = _hallazgo_de_la_relacion(afirmaciones)
    if de_la_relacion is not None:
        hallazgos.append(de_la_relacion)
    if reputacion.archivado:
        hallazgos.append(_hallazgo("reparo", "El repositorio está archivado.", "Nadie lo mantiene: no recibirá arreglos.", "Un repositorio vivo.", "La página del repositorio.", "N51", ("archivado",)))
    if reputacion.es_debil:
        dicen = ", ".join(_QUE_SENAL_ES_CADA_UNA[n] for n, v in reputacion.senales.items() if v == "si")
        hallazgos.append(_hallazgo("reparo", f"Reputación débil: {dicen}.", "Hay autores nuevos y legítimos; solo sube la cautela.", "Un autor y un repositorio con historia.",
                                   "La página del repositorio y del autor.", "N51", (RASGO_DE_REPUTACION_DEBIL,)))
    if isinstance(reputacion.estado_de_la_ultima_version, str) and ESTADO_DE_UNA_VERSION_SIN_DAR_POR_BUENA in reputacion.estado_de_la_ultima_version.lower():
        hallazgos.append(_hallazgo("nota", f"La última versión del nodo en el registro está en {reputacion.estado_de_la_ultima_version}.", "El registro aún no la da por buena.",
                                   "Una versión verificada.", "La página del nodo en el registro de Comfy.", "N50"))
    if reputacion.contados_solo_con_los_campos_disponibles:
        hallazgos.append(_hallazgo("nota", "Repositorios del autor contados solo con los campos disponibles.", "Alguna respuesta de GitHub venía incompleta.", "Respuestas completas.",
                                   "La lista de repositorios del autor.", "N52"))
    return Mirada(nombre="reputacion", estado=reputacion.estado, motivo=reputacion.motivo, hallazgos=hallazgos)
