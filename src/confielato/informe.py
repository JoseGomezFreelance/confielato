# SPDX-License-Identifier: GPL-3.0-or-later
"""El informe de una revisión (0.10, 5.3): el texto `.md` y el `.json` con los mismos datos (N57).

Solo construye texto: no escribe nada (eso es de `disco.py`) ni pregunta la hora (la trae el `Informe`). No guarda lo que contestaron
las API (N59) y nunca dice «parece seguro» por no haber podido mirar: lo no mirado va en su propio apartado, siempre presente (N23).
"""
import json
from dataclasses import fields, is_dataclass, replace

from .ajustes import SANGRADO_DEL_JSON_DEL_INFORME, VERSION_DEL_FORMATO_DEL_INFORME
from .compatibilidad import lineas_del_apartado
from .descargas import _PARRAFO_DE_LA_RAYA
from .registros import Casa

CAMPOS_QUE_NO_SE_GUARDAN = ("cuerpo", "carga_aplicada")  # lo que contestó una API y la carga que decidió una fila (N59)
LAS_TRES_MIRADAS = (("tecnica", "mirada técnica"), ("reputacion", "reputación"), ("compatibilidad", "compatibilidad"))
COMO_SE_DICE_EL_ESTADO = {"no_mirada": "sin mirar", "parcial": "a medias"}
DE_MAS_A_MENOS_GRAVE = ("grave", "reparo", "nota")
ESTADOS_DE_UNA_DEPENDENCIA = (("choca", "choca con algo ya instalado"), ("hay_que_cambiar", "hay que cambiar un paquete instalado"),
                              ("de_otro_sitio", "viene de otro sitio"), ("no_se_compara", "se instala desde una ruta local"),
                              ("no_se_supo_leer", "no he sabido leerla"), ("se_instalaria", "no está instalada: se instalaría"),
                              ("no_aplica_aqui", "no aplica aquí (marca falsa)"), ("cumple", "cumple"))
NADA_QUE_DECLARAR = "Nada que declarar: todo lo que el programa sabe mirar se ha mirado. Eso no es una garantía: es lo que se miró."
SIN_CONEXIONES = "no se ha conectado a nada"
NO_CONSTA = "no consta"
TITULO_DE_LA_CANCELADA = "REVISIÓN CANCELADA"
LO_QUE_NO_SE_PUDO_MIRAR = "Lo que no he podido mirar"
NO_SE_CONSULTA_AL_PROPIETARIO = "propietario no consultado: la v1 no lo mira"


# --- El .json -----------------------------------------------------------------------------------------------------

def _resumen_de_la_casa(casa):
    return {"version_del_nucleo": casa.version_del_nucleo, "version_de_la_interfaz": casa.version_de_la_interfaz,
            "version_de_python": casa.version_de_python, "es_parcial": casa.es_parcial, "nodos": [n.carpeta for n in casa.nodos],
            "no_leido": [list(par) for par in casa.no_leido]}


def _dato(valor):
    """Un valor del informe -> lo que va al `.json`: los registros en el orden de sus campos, sin lo que no se guarda."""
    if isinstance(valor, Casa):
        return _resumen_de_la_casa(valor)
    if is_dataclass(valor) and not isinstance(valor, type):
        return {f.name: _dato(getattr(valor, f.name)) for f in fields(valor) if f.name not in CAMPOS_QUE_NO_SE_GUARDAN}
    if isinstance(valor, (list, tuple)):
        return [_dato(v) for v in valor]
    if isinstance(valor, dict):
        return {k: _dato(v) for k, v in valor.items()}
    return valor


def _json(informe):
    return json.dumps(_dato(informe), ensure_ascii=False, indent=SANGRADO_DEL_JSON_DEL_INFORME) + "\n"


# --- El .md -------------------------------------------------------------------------------------------------------

def _celda(texto):
    return str(texto).replace("|", "\\|").replace("\n", " ")


def _codigo(texto):
    return f"`` {texto} ``" if "`" in texto else f"`{texto}`"


def _como_se_dice(nombre):
    return dict(LAS_TRES_MIRADAS).get(nombre, nombre)


def _lo_que_falta(informe):
    """Las miradas que no se hicieron o no se hicieron enteras, con su motivo: «reputación sin mirar», «compatibilidad a medias»."""
    hechas = {m.nombre: m for m in informe.miradas}
    lineas = []
    for nombre, como in LAS_TRES_MIRADAS:
        mirada = hechas.get(nombre)
        if mirada is None:
            lineas.append(f"{como} sin mirar")
        elif mirada.estado != "hecha":
            lineas.append(f"{como} {COMO_SE_DICE_EL_ESTADO.get(mirada.estado, mirada.estado)}" + (f": {mirada.motivo}" if mirada.motivo else ""))
    return lineas


def _un_hallazgo(h):
    donde = h.fichero or ""
    if h.lineas:
        donde += (":" if donde else "") + ", ".join(str(n) for n in h.lineas)
    lineas = [f"#### [{h.gravedad}] {h.que_es}", f"- Por qué importa: {h.por_que_importa}", f"- Qué sería normal: {h.que_seria_normal}",
              f"- Qué abrir: {h.que_abrir}", f"- Norma: {h.norma}"]
    if donde:
        lineas.append(f"- Dónde: {donde}" + (f" ({h.cuantas_veces} veces)" if h.cuantas_veces > 1 else ""))
    if h.evidencias:
        lineas.append("- Evidencias:")
        lineas.extend(f"  - {_codigo(e)}" for e in h.evidencias)
    if h.rebajado_por:
        lineas.append(f"<details><summary>Rebajado</summary>{h.rebajado_por}</details>")
    return lineas


def _las_miradas(informe):
    lineas = ["## Las tres miradas", ""]
    for mirada in informe.miradas:
        lineas.append(f"- {mirada.nombre}: {mirada.estado}" + (f" ({mirada.motivo})" if mirada.motivo else ""))
    lineas.append("")
    return lineas


def _los_hallazgos(informe):
    lineas = ["## Hallazgos", ""]
    hay = False
    for mirada in informe.miradas:
        if not mirada.hallazgos:
            continue
        hay = True
        lineas.extend([f"### {_como_se_dice(mirada.nombre)}", ""])
        for h in sorted(mirada.hallazgos, key=lambda h: DE_MAS_A_MENOS_GRAVE.index(h.gravedad) if h.gravedad in DE_MAS_A_MENOS_GRAVE else len(DE_MAS_A_MENOS_GRAVE)):
            lineas.extend(_un_hallazgo(h) + [""])
    if not hay:
        lineas.extend(["Ninguna mirada ha puesto un hallazgo.", ""])
    return lineas


def _las_descargas(informe):
    lineas = ["## Descargas del nodo", "", _PARRAFO_DE_LA_RAYA, ""]
    if not informe.descargas:
        return lineas + ["El código del nodo no baja nada que se pueda ver leyéndolo.", ""]
    lineas.extend(["| Dónde | Dirección | Qué es | De quién | Fijada | Qué hace | Resultado | Regla |", "|---|---|---|---|---|---|---|---|"])
    for d in informe.descargas:
        donde = f"{d.fichero}:" + ", ".join(str(n) for n in (d.lineas or [d.linea]))
        if d.direccion is None:
            direccion = f"dirección no escrita en el código: se calcula en {donde} ({d.expresion}); no se puede saber de dónde baja leyendo"
        else:
            direccion = d.direccion
        de_quien = d.de_quien + (f" ({NO_SE_CONSULTA_AL_PROPIETARIO})" if d.de_quien == "tercero" else "")
        lineas.append("| " + " | ".join(_celda(c) for c in (donde, direccion, d.que_es, de_quien, "sí" if d.fijada else "no", d.que_hace, d.gravedad, d.regla)) + " |")
    return lineas + [""]


def _la_compatibilidad(informe):
    lineas = ["## Compatibilidad", ""]
    lineas.extend(f"- {linea}" for linea in lineas_del_apartado(informe.dependencias))
    lineas.append("")
    for estado, como in ESTADOS_DE_UNA_DEPENDENCIA:
        grupo = [d for d in informe.dependencias if d.estado == estado]
        if not grupo:
            continue
        lineas.extend([f"### {estado} ({como})", ""])
        for d in grupo:
            donde = f"{d.fichero or d.origen}" + (f":{d.linea}" if d.linea else "")
            extra = " · ".join(t for t in (f"de {d.cambiar_de} a {d.cambiar_a}" if d.cambiar_de else "", d.choca_con or "", d.nota or "") if t)
            lineas.append(f"- {d.nombre}{d.condicion} ({donde})" + (f": {extra}" if extra else ""))
        lineas.append("")
    return lineas


def _la_reputacion(informe):
    lineas = ["## Reputación", ""]
    r = informe.reputacion
    if r is None:
        return lineas + ["No se miró (ver «Lo que no he podido mirar»).", ""]
    lineas.append(f"- Estado: {r.estado}" + (f" ({r.motivo})" if r.motivo else ""))
    lineas.extend(f"- {nombre}: {valor}" for nombre, valor in r.senales.items())
    if informe.afirmaciones is not None:
        lineas.append(f"- Relación entre repositorios: {informe.afirmaciones.relacion}")
    if r.marcas:
        lineas.append("- Marcas del registro: " + ", ".join(str(m) for m in r.marcas))
    if r.estado_de_la_ultima_version:
        cual = f", la {r.ultima_version}" if r.ultima_version else ""
        lineas.append(f"- Estado de la última versión del registro{cual}: {r.estado_de_la_ultima_version}")
    if r.contados_solo_con_los_campos_disponibles:
        lineas.append("- Repositorios del autor: contados solo con los campos disponibles")
    return lineas + [""]


def _una_conexion(c):
    codigo = c.codigo if c.codigo is not None else "sin respuesta"
    tamano = c.tamano if c.tamano is not None else NO_CONSTA
    limite = c.limite_restante if c.limite_restante is not None else NO_CONSTA
    return f"- {c.destino}{c.ruta} · {c.para_que} · código {codigo} · tamaño {tamano} · límite restante {limite}"


def _las_conexiones(informe):
    lineas = ["## A qué me he conectado", ""]
    lineas.extend([_una_conexion(c) for c in informe.conexiones] or [SIN_CONEXIONES])
    return lineas + [""]


def _lo_no_mirado(informe):
    lineas = [f"## {LO_QUE_NO_SE_PUDO_MIRAR}", ""]
    cosas = [f"- {que}: {motivo}" for que, motivo in informe.no_mirado] + [f"- {t}" for t in _lo_que_falta(informe)]
    return lineas + (cosas or [NADA_QUE_DECLARAR]) + [""]


def _el_md(informe):
    titulo = TITULO_DE_LA_CANCELADA if informe.cancelada else f"{informe.nombre_del_nodo} · {informe.huella_del_zip}"
    lineas = [f"# {titulo}", "", f"Fecha: {informe.fecha}", f"Nodo: {informe.nombre_del_nodo}", f"Huella del zip: {informe.huella_del_zip}", ""]
    if not informe.cancelada and informe.veredicto is not None:
        v = informe.veredicto
        lineas.extend(["## Veredicto", "", f"**{v.texto}** · regla {v.regla} · {v.porque}", ""])
        lineas.extend(f"- {nombre}: {estado}" for nombre, estado in v.estados.items())
        lineas.append("")
    lineas.extend(_las_miradas(informe))
    if not informe.cancelada:
        lineas.extend(_los_hallazgos(informe) + _las_descargas(informe) + _la_compatibilidad(informe) + _la_reputacion(informe))
    lineas.extend(_las_conexiones(informe) + _lo_no_mirado(informe))
    return "\n".join(lineas)


# --- El informe de la casa (0.10, 5.3) ------------------------------------------------------------------------------

TITULO_DE_LA_CASA = "La casa de ComfyUI"
NO_SE_LEYO = "no se leyó"
SIN_CHOQUES = "ninguno"
SIN_VERSION_DECLARADA = "sin versión declarada"
NO_CUENTAN_PARA_LOS_CHOQUES = "Están en carpetas `.disabled`: ComfyUI no las carga y no cuentan para los choques."


NO_DECLARA_DEPENDENCIAS = "no declara dependencias"
NO_SE_PUDIERON_LEER = "no he podido leer sus dependencias: ver «Lo que no he podido mirar»"
SIN_LINEA = "sin línea"


def _las_dependencias_de(nodo):
    return [{"texto": texto, "fichero": fichero, "linea": linea}
            for texto, fichero, linea in zip(nodo.dependencias, nodo.ficheros_de_las_dependencias, nodo.lineas_de_las_dependencias)]


def _un_nodo_de_la_casa(nodo):
    return {"carpeta": nodo.carpeta, "version": nodo.version, "dependencias": _las_dependencias_de(nodo),
            "no_declara_dependencias": not nodo.dependencias and nodo.dependencias_sin_leer is None,
            "dependencias_sin_leer": nodo.dependencias_sin_leer}


def _json_de_la_casa(resumen, fecha, extra):
    datos = {"version_del_formato": VERSION_DEL_FORMATO_DEL_INFORME, "fecha": fecha, "es_parcial": resumen.es_parcial,
             "version_del_nucleo": resumen.version_del_nucleo, "version_de_la_interfaz": resumen.version_de_la_interfaz,
             "version_de_python": resumen.version_de_python, "por_que_no_se_leyo": dict(resumen.por_que_no_se_leyo),
             "de_donde_el_nucleo": resumen.de_donde_el_nucleo, "de_donde_el_entorno": resumen.de_donde_el_entorno,
             "nodos": [_un_nodo_de_la_casa(n) for n in resumen.nodos], "desactivados": [_un_nodo_de_la_casa(n) for n in resumen.desactivados],
             "total_de_paquetes": None if resumen.paquetes is None else len(resumen.paquetes),
             "paquetes": None if resumen.paquetes is None else [{"nombre": p.nombre, "version": p.version} for p in resumen.paquetes],
             "choques": list(resumen.choques), "no_leido": [list(par) for par in list(resumen.no_leido) + list(extra)]}
    return json.dumps(datos, ensure_ascii=False, indent=SANGRADO_DEL_JSON_DEL_INFORME) + "\n"


def _version_o_por_que(nombre, version, resumen, clave):
    return f"{nombre}: {version}" if version else f"{nombre}: {NO_SE_LEYO} ({resumen.por_que_no_se_leyo.get(clave, NO_SE_LEYO)})"


def _de_donde_sale(que, donde, resumen):
    if donde is not None:
        return f"El {que} salió de {donde}."
    motivo = dict(resumen.no_leido).get("núcleo de ComfyUI" if que == "núcleo" else "entorno de Python", NO_SE_LEYO)
    return f"El {que}: {motivo}."


def _los_nodos_de_la_casa(titulo, nodos, antes=()):
    lineas = [f"## {titulo}", "", *antes]
    for nodo in nodos:
        lineas.append(f"- {nodo.carpeta} {nodo.version}" if nodo.version else f"- {nodo.carpeta} ({SIN_VERSION_DECLARADA})")
        lineas.extend(f"  - {d['texto']} ({d['fichero']}:{d['linea']})" if d["linea"] is not None else f"  - {d['texto']} ({d['fichero']}, {SIN_LINEA})"
                      for d in _las_dependencias_de(nodo))
        if nodo.dependencias_sin_leer is not None:
            lineas.append(f"  - {NO_SE_PUDIERON_LEER}")
        elif not nodo.dependencias:
            lineas.append(f"  - {NO_DECLARA_DEPENDENCIAS}")
    return lineas + ([""] if nodos else ["ninguno", ""])


def _md_de_la_casa(resumen, fecha, extra):
    lineas = [f"# {TITULO_DE_LA_CASA}", "", f"Fecha: {fecha}", "",
              _version_o_por_que("ComfyUI", resumen.version_del_nucleo, resumen, "nucleo"),
              _version_o_por_que("Interfaz", resumen.version_de_la_interfaz, resumen, "interfaz"),
              _version_o_por_que("Python", resumen.version_de_python, resumen, "python"), "",
              "La casa es parcial." if resumen.es_parcial else "La casa es completa.",
              _de_donde_sale("núcleo", resumen.de_donde_el_nucleo, resumen), _de_donde_sale("entorno", resumen.de_donde_el_entorno, resumen), ""]
    lineas += _los_nodos_de_la_casa("Nodos instalados", resumen.nodos)
    lineas += _los_nodos_de_la_casa("Nodos desactivados", resumen.desactivados, [NO_CUENTAN_PARA_LOS_CHOQUES, ""])
    lineas += ["## Paquetes instalados", ""]
    if resumen.paquetes is None:
        lineas += [f"No se leyeron ({'; '.join(m for q, m in resumen.no_leido if q in ('los paquetes instalados', 'entorno de Python')) or NO_SE_LEYO}).", ""]
    else:
        lineas += [f"{len(resumen.paquetes)} paquetes:", ""] + [f"- {p.nombre} {p.version}" for p in resumen.paquetes] + [""]
    lineas += ["## Choques que ya hay", ""] + ([f"- {c}" for c in resumen.choques] or [SIN_CHOQUES]) + [""]
    cosas = [f"- {que}: {motivo}" for que, motivo in list(resumen.no_leido) + list(extra)]
    return "\n".join(lineas + [f"## {LO_QUE_NO_SE_PUDO_MIRAR}", ""] + (cosas or [NADA_QUE_DECLARAR]) + [""])


def armar_informe_de_la_casa(resumen, fecha, no_mirado=()):
    """`InformeDeLaCasa`, la fecha y lo no mirado de más (los temporales) -> (`.md`, `.json`) del informe de la casa. No falla."""
    return _md_de_la_casa(resumen, fecha, no_mirado), _json_de_la_casa(resumen, fecha, no_mirado)


# --- Lo que se entrega -------------------------------------------------------------------------------------------

def armar_informe(informe):
    """`Informe` -> (texto `.md`, texto `.json`) con los mismos datos. No falla."""
    informe = replace(informe, version_del_formato=VERSION_DEL_FORMATO_DEL_INFORME)
    return _el_md(informe), _json(informe)


def armar_informe_cancelado(informe):
    """`Informe` de una revisión cancelada (sin veredicto) -> (`.md`, `.json`) con «REVISIÓN CANCELADA». No falla."""
    return armar_informe(replace(informe, cancelada=True, veredicto=None))


def linea_interrumpido(conexiones):
    """Las conexiones hechas -> la línea «Interrumpido» (X17). No falla."""
    if not conexiones:
        return "Interrumpido. No me había conectado a nada."
    hechas = ", ".join(f"{c.destino}{c.ruta} ({c.codigo if c.codigo is not None else 'sin respuesta'})" for c in conexiones)
    return f"Interrumpido. Me había conectado a: {hechas}."
