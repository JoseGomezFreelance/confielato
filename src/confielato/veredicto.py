# SPDX-License-Identifier: GPL-3.0-or-later
"""El veredicto (0.7, N54, N55): ocho reglas ordenadas, de arriba abajo; gana la primera que se cumple.

Sin puntuación ni media. El veredicto solo lee lo que dejan las miradas: su estado y sus hallazgos, con los rasgos que
ellas les ponen (`registros.RASGO_DE_…`). Las miradas son una lista, así que se puede añadir otra sin tocar las demás.
Una mirada que falta no absuelve: el veredicto lleva escrito el estado de cada una (N55).
"""
from .ajustes import FAMILIAS_DE_REPARO_QUE_PARAN_EL_CODIGO_QUE_CORRE_SOLO, REGLAS_DEL_VEREDICTO
from .registros import (
    RASGO_DE_CIFRADO,
    RASGO_DE_CODIGO_QUE_CORRE_SOLO,
    RASGO_DE_MARCA,
    RASGO_DE_REPUTACION_DEBIL,
    RASGO_DE_SUPLANTACION,
    Veredicto,
)

PUEDE_PASAR = "PUEDE PASAR"
PASA_CON_REPAROS = "PASA CON REPAROS"
NO_LO_DEJES_PASAR = "NO LO DEJES PASAR"
NO_SE_PUEDE_DECIDIR = "NO SE PUEDE DECIDIR"

(LO_ESENCIAL, EL_REGISTRO_LO_MARCA, SUPLANTACION, GRAVE_TECNICO, ENCAJE, CODIGO_QUE_CORRE_SOLO, ALGUN_REPARO, NADA_DE_LO_ANTERIOR) = REGLAS_DEL_VEREDICTO

_MIRADA_TECNICA, _MIRADA_DE_REPUTACION, _MIRADA_DE_COMPATIBILIDAD = "tecnica", "reputacion", "compatibilidad"
_COMO_SE_DICE = {_MIRADA_TECNICA: "mirada técnica", _MIRADA_DE_REPUTACION: "reputación", _MIRADA_DE_COMPATIBILIDAD: "compatibilidad"}
_COMO_SE_DICE_EL_ESTADO = {"no_mirada": "sin mirar", "parcial": "a medias"}
_NADA_QUE_OBLIGUE_A_PARARSE = "ninguna mirada ha encontrado nada que obligue a pararse"


def _hallazgos(miradas, nombre):
    return [h for m in miradas if m.nombre == nombre for h in m.hallazgos]


def _con_rasgo(hallazgos, rasgo):
    return [h for h in hallazgos if rasgo in h.rasgos]


def _lo_que_falta(miradas):
    """Las miradas que no están hechas, tal como se dicen al lado del veredicto: «reputación sin mirar»."""
    return [f"{_COMO_SE_DICE.get(m.nombre, m.nombre)} {_COMO_SE_DICE_EL_ESTADO.get(m.estado, m.estado)}" for m in miradas if m.estado != "hecha"]


def _porque(causa, miradas):
    """La causa, y al final lo que falta por mirar; sin causa (regla 8), solo lo que falta."""
    falta = _lo_que_falta(miradas)
    return " · ".join(([causa] if causa else []) + falta) or _NADA_QUE_OBLIGUE_A_PARARSE


def _reparos_en_codigo_que_corre_solo(tecnica):
    return [h for h in tecnica if h.gravedad == "reparo" and RASGO_DE_CODIGO_QUE_CORRE_SOLO in h.rasgos]


def decidir(miradas):
    """Lista de `Mirada` -> `Veredicto`. No falla; sin ninguna mirada, «no se puede decidir».

    1. No se pudo leer lo esencial (la lista del zip, ficheros cifrados, o falta la mirada técnica).
    2. El registro marca el nodo, el editor o la versión (aunque el repositorio sea otro).
    3. Posible suplantación (repositorios sin parentesco).
    4. La mirada técnica tiene un hallazgo grave.
    5. Encaje: choca con el núcleo, un paquete o un nodo instalado, o `requires-comfyui` no admite la versión.
    6. Dos o más reparos de familias distintas en código que corre solo, y reputación débil.
    7. Cualquier reparo (también reputación débil, archivado, discrepancias de repositorio, condiciones sin leer).
    8. Nada de lo anterior.
    """
    miradas = list(miradas)
    estados = {m.nombre: m.estado for m in miradas}
    sin_hacer = [m.nombre for m in miradas if m.estado != "hecha"]

    def veredicto(texto, regla, causa):
        return Veredicto(texto=texto, regla=REGLAS_DEL_VEREDICTO.index(regla) + 1, porque=_porque(causa, miradas), miradas_sin_hacer=sin_hacer, estados=estados)

    tecnica = _hallazgos(miradas, _MIRADA_TECNICA)
    reputacion = _hallazgos(miradas, _MIRADA_DE_REPUTACION)
    compatibilidad = _hallazgos(miradas, _MIRADA_DE_COMPATIBILIDAD)
    todos = [h for m in miradas for h in m.hallazgos]

    sin_tecnica = not any(m.nombre == _MIRADA_TECNICA for m in miradas)
    lista_ilegible = any(m.nombre == _MIRADA_TECNICA and m.estado == "no_mirada" for m in miradas)
    cifrados = _con_rasgo(todos, RASGO_DE_CIFRADO)
    if sin_tecnica or lista_ilegible or cifrados:
        causa = ("hay ficheros cifrados: no he podido leer todo el código" if cifrados else
                 "no he podido leer la lista del zip" if lista_ilegible else "falta la mirada técnica")
        return veredicto(NO_SE_PUEDE_DECIDIR, LO_ESENCIAL, causa)
    marcas = _con_rasgo(reputacion, RASGO_DE_MARCA)
    if marcas:
        return veredicto(NO_LO_DEJES_PASAR, EL_REGISTRO_LO_MARCA, "; ".join(h.que_es for h in marcas))
    if _con_rasgo(reputacion, RASGO_DE_SUPLANTACION):
        return veredicto(NO_LO_DEJES_PASAR, SUPLANTACION, "el zip viene de un repositorio sin parentesco con el que declaran el zip o el registro: " + _con_rasgo(reputacion, RASGO_DE_SUPLANTACION)[0].que_es)
    graves = [h for h in tecnica if h.gravedad == "grave"]
    if graves:
        return veredicto(NO_LO_DEJES_PASAR, GRAVE_TECNICO, "; ".join(h.que_es for h in graves))
    choques = [h for h in compatibilidad if h.gravedad == "grave"]
    if choques:
        return veredicto(NO_LO_DEJES_PASAR, ENCAJE, "por encaje: " + "; ".join(h.que_es for h in choques))
    reparos_solos = _reparos_en_codigo_que_corre_solo(tecnica)
    familias = sorted({h.familia for h in reparos_solos})
    debil = bool(_con_rasgo(reputacion, RASGO_DE_REPUTACION_DEBIL))
    if len(familias) >= FAMILIAS_DE_REPARO_QUE_PARAN_EL_CODIGO_QUE_CORRE_SOLO and debil:
        return veredicto(NO_LO_DEJES_PASAR, CODIGO_QUE_CORRE_SOLO, "reparos de familias distintas (" + ", ".join(familias) + ") en código que corre solo, y reputación débil")
    reparos = [h for h in todos if h.gravedad in ("reparo", "grave")]
    if reparos:
        return veredicto(PASA_CON_REPAROS, ALGUN_REPARO, f"{len(reparos)} reparos: {reparos[0].que_es}" if len(reparos) > 1 else f"1 reparo: {reparos[0].que_es}")
    return veredicto(PUEDE_PASAR, NADA_DE_LO_ANTERIOR, None)
