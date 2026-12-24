# SPDX-License-Identifier: GPL-3.0-or-later
"""Lector propio de versiones, condiciones y marcas de entorno (0.5, N34, N35).

PEP 440 (versiones y condiciones) y PEP 508 (marcas), solo con la biblioteca estándar.
Lo que no sabe leer no lo adivina: devuelve ninguno (N34). Ninguna función falla por un
dato raro: texto enorme, números gigantes o paréntesis anidados a miles dan ninguno o un
resultado, nunca una excepción.

Las dos comparaciones estrictas siguen las exclusiones de PEP 440: `<V` no deja pasar un
prelanzamiento de `V` (`<2` no deja pasar `2.0rc1`; `<1.0.post1` no deja pasar `1.0.post1.dev1`)
salvo que `V` sea un prelanzamiento, y `>V` no deja pasar un posterior a `V` (`>1.7` no deja pasar
`1.7.post1`; `>1.0rc1` no deja pasar `1.0rc1.post1`) ni su versión local.

Un número con más cifras que `LARGO_MAXIMO_DE_UN_NUMERO_DE_VERSION` no se sabe leer: se mide el
texto antes de convertirlo, así que el resultado no depende del límite que tenga el intérprete.

Tipos:
  - Version: ordenable (`<`, `==`...), con `escrito` (el texto tal como llegó, en minúsculas).
  - Condición: tupla de Clausula; la tupla vacía es «sin condición».
  - Entorno de la casa: diccionario de variables de PEP 508 que se conocen. Lo arma `disco.py`;
    aquí solo se recibe. `extra` vale el texto vacío: `extra == "x"` es falso, no desconocido.
"""
import re
from dataclasses import dataclass
from functools import total_ordering

from .ajustes import LARGO_MAXIMO_DE_UN_NUMERO_DE_VERSION

_VERSION = (
    r"v?(?:(?P<epoca>[0-9]+)!)?(?P<release>[0-9]+(?:\.[0-9]+)*)"
    r"(?P<pre>[-_.]?(?P<pre_l>alpha|a|beta|b|preview|pre|c|rc)[-_.]?(?P<pre_n>[0-9]+)?)?"
    r"(?P<post>(?:-(?P<post_n1>[0-9]+))|(?:[-_.]?(?P<post_l>post|rev|r)[-_.]?(?P<post_n2>[0-9]+)?))?"
    r"(?P<dev>[-_.]?(?P<dev_l>dev)[-_.]?(?P<dev_n>[0-9]+)?)?"
    r"(?:\+(?P<local>[a-z0-9]+(?:[-_.][a-z0-9]+)*))?"
)
_CLAUSULA = r"\s*(===|==|!=|<=|>=|~=|<|>)\s*(\S+)\s*"
_PRE = {"alpha": "a", "a": "a", "beta": "b", "b": "b", "c": "rc", "pre": "rc", "preview": "rc", "rc": "rc"}

_MENOS = (-1,)  # por debajo de cualquier valor real de un tramo de la clave
_MAS = (1,)  # por encima de cualquier valor real de un tramo de la clave
_MENOS_INF = (-1, ())  # extremo izquierdo de la recta de versiones
_MAS_INF = (1, ())  # extremo derecho


# --- Versiones -------------------------------------------------------------------------

@total_ordering
@dataclass(frozen=True, eq=False)
class Version:
    epoca: int
    release: tuple  # tal como se escribió, sin quitar ceros
    pre: tuple | None  # (letra, número) con la letra ya normalizada: a, b o rc
    post: int | None
    dev: int | None
    local: tuple | None  # segmentos: enteros o textos en minúsculas
    escrito: str

    @property
    def texto(self):
        """La forma normalizada de PEP 440."""
        t = (f"{self.epoca}!" if self.epoca else "") + ".".join(str(n) for n in self.release)
        if self.pre is not None:
            t += f"{self.pre[0]}{self.pre[1]}"
        if self.post is not None:
            t += f".post{self.post}"
        if self.dev is not None:
            t += f".dev{self.dev}"
        if self.local is not None:
            t += "+" + ".".join(str(s) for s in self.local)
        return t

    @property
    def es_prelanzamiento(self):
        return self.pre is not None or self.dev is not None

    def __eq__(self, otro):
        if not isinstance(otro, Version):
            return NotImplemented
        return _clave(self) == _clave(otro)

    def __lt__(self, otro):
        if not isinstance(otro, Version):
            return NotImplemented
        return _clave(self) < _clave(otro)

    def __hash__(self):
        return hash(_clave(self))


def _quitar_ceros(release):
    r = list(release)
    while len(r) > 1 and r[-1] == 0:
        r.pop()
    return tuple(r)


def _clave(v):
    """Clave de orden de PEP 440: (época, release sin ceros, pre, post, dev, local)."""
    if v.pre is None and v.post is None and v.dev is not None:
        pre = _MENOS  # una versión solo de desarrollo va antes que sus prelanzamientos
    elif v.pre is None:
        pre = _MAS
    else:
        pre = (0, v.pre[0], v.pre[1])
    post = _MENOS if v.post is None else (0, v.post)
    dev = _MAS if v.dev is None else (0, v.dev)
    if v.local is None:
        local = _MENOS
    else:  # un segmento numérico va después de uno de letras
        local = (0, tuple((1, s, "") if isinstance(s, int) else (0, 0, s) for s in v.local))
    return (v.epoca, _quitar_ceros(v.release), pre, post, dev, local)


def _numero(texto):
    """Un número escrito en una versión; ValueError si tiene demasiadas cifras (se mide antes de convertir)."""
    if len(texto) > LARGO_MAXIMO_DE_UN_NUMERO_DE_VERSION:
        raise ValueError("demasiadas cifras")
    return int(texto)


def leer_version(texto):
    """Texto -> Version, o ninguno si no cumple PEP 440."""
    if not isinstance(texto, str):
        return None
    limpio = texto.strip()
    m = re.fullmatch(_VERSION, limpio, re.IGNORECASE)
    if m is None:
        return None
    try:
        epoca = _numero(m["epoca"] or "0")
        release = tuple(_numero(n) for n in m["release"].split("."))
        pre = (_PRE[m["pre_l"].lower()], _numero(m["pre_n"] or "0")) if m["pre"] else None
        post = _numero(m["post_n1"] or m["post_n2"] or "0") if m["post"] else None
        dev = _numero(m["dev_n"] or "0") if m["dev"] else None
        local = None
        if m["local"]:
            local = tuple(_numero(s) if s.isdigit() else s.lower() for s in re.split(r"[-_.]", m["local"]))
    except ValueError:  # un número con demasiadas cifras
        return None
    return Version(epoca, release, pre, post, dev, local, limpio.lower())


# --- Condiciones ------------------------------------------------------------------------

@dataclass(frozen=True)
class Clausula:
    operador: str
    version: Version | None  # None solo en `===`
    prefijo: tuple | None  # (época, release) de un comodín `==1.*` o de la parte fija de `~=`
    texto: str  # lo escrito tras el operador, en minúsculas


def leer_condicion(texto):
    """Texto -> tupla de Clausula, o ninguno. El texto vacío es «sin condición»."""
    if not isinstance(texto, str):
        return None
    t = texto.strip()
    if t.startswith("(") and t.endswith(")"):
        t = t[1:-1].strip()
    if t == "":
        return ()
    clausulas = []
    for trozo in t.split(","):
        c = _leer_clausula(trozo)
        if c is None:
            return None
        clausulas.append(c)
    return tuple(clausulas)


def _leer_clausula(trozo):
    m = re.fullmatch(_CLAUSULA, trozo)
    if m is None:
        return None
    operador, valor = m.groups()
    if operador == "===":
        return Clausula(operador, None, None, valor.lower())
    if valor.endswith(".*"):  # prefijo: solo con == y !=, y sin nada más que época y release
        if operador not in ("==", "!="):
            return None
        base = leer_version(valor.removesuffix(".*"))
        if base is None or base.pre or base.post is not None or base.dev is not None or base.local:
            return None
        return Clausula(operador, base, (base.epoca, base.release), valor.lower())
    version = leer_version(valor)
    if version is None:
        return None
    prefijo = None
    if operador in ("<", "<=", ">", ">=", "~=") and version.local is not None:
        return None  # PEP 440: sin versión local en las comparaciones de orden
    if operador == "~=":
        if len(version.release) == 1:
            return None  # `~=1` no tiene sentido
        prefijo = (version.epoca, version.release[:-1])
    return Clausula(operador, version, prefijo, valor.lower())


# --- Regiones de la recta de versiones ----------------------------------------------------
# Cada cláusula se traduce a una lista de intervalos (inferior, cerrado, superior, cerrado)
# sobre las claves de orden. Con ellos `cumple` pregunta si una versión cae dentro, y
# `se_pueden_cumplir_a_la_vez` si los intervalos de todas las cláusulas se cortan en algo.
# Se supone que entre dos versiones distintas siempre cabe otra (basta añadir un segmento).

def _borde(clave):
    return (0, clave)


def _clave_con(v, post=None, dev=None, local=None):
    e, r, p, q, d, l = _clave(v)
    return (e, r, p, q if post is None else post, d if dev is None else dev, l if local is None else local)


def _inicio(epoca, release):
    """Por debajo de cualquier versión de ese release, incluidos sus desarrollos."""
    return (epoca, _quitar_ceros(release), _MENOS, _MENOS, _MENOS, _MENOS)


def _region_de_prefijo(epoca, prefijo):
    siguiente = prefijo[:-1] + (prefijo[-1] + 1,)
    return (_borde(_inicio(epoca, prefijo)), True, _borde(_inicio(epoca, siguiente)), False)


def _complemento(intervalo):
    inf, c_inf, sup, c_sup = intervalo
    partes = []
    if inf != _MENOS_INF:
        partes.append((_MENOS_INF, False, inf, not c_inf))
    if sup != _MAS_INF:
        partes.append((sup, not c_sup, _MAS_INF, False))
    return partes


def _cortar(a, b):
    inf_a, ci_a, sup_a, cs_a = a
    inf_b, ci_b, sup_b, cs_b = b
    if inf_a > inf_b:
        inf, ci = inf_a, ci_a
    elif inf_b > inf_a:
        inf, ci = inf_b, ci_b
    else:
        inf, ci = inf_a, ci_a and ci_b
    if sup_a < sup_b:
        sup, cs = sup_a, cs_a
    elif sup_b < sup_a:
        sup, cs = sup_b, cs_b
    else:
        sup, cs = sup_a, cs_a and cs_b
    if inf < sup or (inf == sup and ci and cs):
        return (inf, ci, sup, cs)
    return None


def _cortar_listas(a, b):
    cortes = (_cortar(x, y) for x in a for y in b)
    return [c for c in cortes if c is not None]


def _regiones(c):
    v = c.version
    if c.operador in ("==", "!="):
        if c.prefijo is not None:
            region = _region_de_prefijo(*c.prefijo)
        elif v.local is None:
            region = (_borde(_clave_con(v, local=_MENOS)), True, _borde(_clave_con(v, local=_MAS)), True)
        else:  # con versión local, solo esa
            region = (_borde(_clave(v)), True, _borde(_clave(v)), True)
        return [region] if c.operador == "==" else _complemento(region)
    if c.operador == "<":
        if v.es_prelanzamiento:
            tope = _clave(v)  # `<2.0rc2` sí deja pasar 2.0rc1
        elif v.post is None:
            tope = _inicio(v.epoca, v.release)  # `<2` no deja pasar 2.0rc1
        else:
            tope = _clave_con(v, dev=_MENOS, local=_MENOS)  # `<1.0.post1` no deja pasar 1.0.post1.dev1
        return [(_MENOS_INF, False, _borde(tope), False)]
    if c.operador == "<=":
        return [(_MENOS_INF, False, _borde(_clave_con(v, local=_MAS)), True)]
    if c.operador == ">":
        if v.post is None and v.dev is None:  # `>1.7` no deja pasar 1.7.post1; `>1.0rc1`, 1.0rc1.post1
            cota = _clave_con(v, post=_MAS, dev=_MAS, local=_MAS)
        else:
            cota = _clave_con(v, local=_MAS)
        return [(_borde(cota), False, _MAS_INF, False)]
    desde = (_borde(_clave_con(v, local=_MENOS)), True, _MAS_INF, False)
    if c.operador == ">=":
        return [desde]
    return _cortar_listas([desde], [_region_de_prefijo(*c.prefijo)])  # `~=`


def _dentro(clave, region):
    inf, c_inf, sup, c_sup = region
    k = _borde(clave)
    return (inf < k or (c_inf and inf == k)) and (k < sup or (c_sup and k == sup))


def cumple(version, condicion):
    """¿La versión cumple todas las cláusulas de la condición?"""
    for c in condicion:
        if c.operador == "===":  # igualdad de texto, sin mirar versiones
            ok = version.escrito == c.texto
        else:
            ok = any(_dentro(_clave(version), r) for r in _regiones(c))
        if not ok:
            return False
    return True


def se_pueden_cumplir_a_la_vez(condiciones):
    """¿Puede alguna versión cumplir todas las condiciones, sobre el papel?

    No se sabe qué versiones existen publicadas (0.5): se mira solo si las condiciones
    dejan algún hueco en común.
    """
    clausulas = [c for condicion in condiciones for c in condicion]
    textos = {c.texto for c in clausulas if c.operador == "==="}
    if len(textos) > 1:
        return False
    resto = [c for c in clausulas if c.operador != "==="]
    if textos:
        (texto,) = textos
        candidata = leer_version(texto)
        if candidata is None:  # un texto que no es versión solo escapa a los `!=`
            return all(c.operador == "!=" for c in resto)
        return cumple(candidata, tuple(clausulas))
    huecos = [(_MENOS_INF, False, _MAS_INF, False)]
    for c in resto:
        huecos = _cortar_listas(huecos, _regiones(c))
        if not huecos:
            return False
    return True


# --- Marcas de entorno ---------------------------------------------------------------------

_FICHAS = (r"\s*(?:(?P<abre>\()|(?P<cierra>\))|(?P<cmp>===|==|!=|<=|>=|~=|<|>)"
           r"|(?P<txt>\"[^\"]*\"|'[^']*')|(?P<pal>[A-Za-z_][A-Za-z0-9_.]*)|(?P<mal>\S))")
_ALIAS = {
    "os.name": "os_name",
    "sys.platform": "sys_platform",
    "platform.version": "platform_version",
    "platform.machine": "platform_machine",
    "platform.python_implementation": "platform_python_implementation",
    "python_implementation": "platform_python_implementation",
}
_PRIORIDAD = {"and": 1, "or": 0}


def _fichas(marca):
    """Marca -> lista de fichas (tipo, texto), o ninguno si hay algo que no se reconoce."""
    fichas = []
    fin = 0
    for m in re.finditer(_FICHAS, marca):
        tipo = m.lastgroup
        if tipo == "mal":
            return None
        fichas.append((tipo, m.group(tipo)))
        fin = m.end()
    return fichas if marca[fin:].strip() == "" else None


def _operando(ficha):
    tipo, texto = ficha
    if tipo == "txt":
        return ("txt", texto[1:-1])
    if tipo == "pal" and texto not in ("and", "or", "in", "not"):
        return ("var", texto)
    return None


def _elementos(fichas):
    """Fichas -> elementos (átomos, paréntesis, and, or), validando la gramática; si no, ninguno."""
    elementos = []
    i = 0
    n = len(fichas)
    profundidad = 0
    espera_atomo = True
    while i < n:
        tipo, texto = fichas[i]
        if espera_atomo:
            if tipo == "abre":
                elementos.append(("(",))
                profundidad += 1
                i += 1
                continue
            izq = _operando(fichas[i])
            if izq is None or i + 1 >= n:
                return None
            j = i + 1  # la ficha del operador
            if j >= n:
                return None
            if fichas[j][0] == "cmp":
                operador = fichas[j][1]
            elif fichas[j] == ("pal", "in"):
                operador = "in"
            elif fichas[j] == ("pal", "not") and j + 1 < n and fichas[j + 1] == ("pal", "in"):
                operador = "not in"
                j += 1
            else:
                return None
            j += 1  # la ficha del segundo operando
            if j >= n:
                return None
            der = _operando(fichas[j])
            if der is None:
                return None
            elementos.append(("atomo", izq, operador, der))
            i = j + 1
            espera_atomo = False
        else:
            if tipo == "cierra":
                profundidad -= 1
                if profundidad < 0:
                    return None
                elementos.append((")",))
            elif (tipo, texto) in (("pal", "and"), ("pal", "or")):
                elementos.append((texto,))
                espera_atomo = True
            else:
                return None
            i += 1
    if espera_atomo or profundidad != 0:
        return None
    return elementos


def _y(a, b):
    if a is False or b is False:
        return False
    if a is None or b is None:
        return None
    return True


def _o(a, b):
    if a is True or b is True:
        return True
    if a is None or b is None:
        return None
    return False


def _valor(operando, entorno):
    clase, dato = operando
    if clase == "txt":
        return dato
    valor = entorno.get(_ALIAS.get(dato, dato))
    return valor if isinstance(valor, str) else None


def _comparar(izq, operador, der):
    if operador == "in":
        return izq in der
    if operador == "not in":
        return izq not in der
    if operador == "===":
        return izq == der
    if "," not in der:  # si los dos son versiones, se comparan como versiones (3.12 > 3.9)
        v = leer_version(izq)
        c = leer_condicion(operador + der)
        if v is not None and c:
            return cumple(v, c)
    if operador == "~=":
        return None
    return {"==": izq == der, "!=": izq != der, "<": izq < der, "<=": izq <= der,
            ">": izq > der, ">=": izq >= der}[operador]


def _atomo(elemento, entorno):
    _, izq, operador, der = elemento
    a = _valor(izq, entorno)
    b = _valor(der, entorno)
    if a is None or b is None:  # una variable que no se conoce
        return None
    return _comparar(a, operador, b)


def evaluar_marca(marca, entorno):
    """Marca de entorno de PEP 508 contra el entorno de la casa -> verdadero, falso o ninguno.

    Ninguno si la marca no se sabe leer o si el resultado depende de una variable que el
    entorno no trae; con `and` y `or`, lo que falta solo se traga si no cambia el resultado.
    Se evalúa sin recursión, con dos pilas, para que miles de paréntesis no tumben nada.
    """
    if not isinstance(marca, str):
        return None
    fichas = _fichas(marca)
    elementos = _elementos(fichas) if fichas is not None else None
    if not elementos:
        return None
    valores = []
    operadores = []

    def aplicar():
        operador = operadores.pop()
        b = valores.pop()
        a = valores.pop()
        valores.append(_y(a, b) if operador == "and" else _o(a, b))

    for elemento in elementos:
        tipo = elemento[0]
        if tipo == "atomo":
            valores.append(_atomo(elemento, entorno))
        elif tipo == "(":
            operadores.append("(")
        elif tipo == ")":
            while operadores[-1] != "(":
                aplicar()
            operadores.pop()
        else:
            while operadores and operadores[-1] != "(" and _PRIORIDAD[operadores[-1]] >= _PRIORIDAD[tipo]:
                aplicar()
            operadores.append(tipo)
    while operadores:
        aplicar()
    return valores[0]
