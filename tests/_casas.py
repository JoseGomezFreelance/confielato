# SPDX-License-Identifier: GPL-3.0-or-later
"""Casas y zips fabricados dentro de la prueba, sin leer nada de ninguna máquina (N65).

Todo lo que se escribe va a la carpeta temporal que se da; los nombres son inventados y las versiones, de muestra.
"""
import os
import zipfile

NUCLEO = "0.3.50"
INTERFAZ = "1.20.5"
PYTHON = "3.12.4"


def _escribir(ruta, texto=""):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as fichero:
        fichero.write(texto)


def _paquete(site, nombre, version, requiere=()):
    cabecera = f"Metadata-Version: 2.1\nName: {nombre}\nVersion: {version}\n" + "".join(f"Requires-Dist: {r}\n" for r in requiere)
    _escribir(os.path.join(site, f"{nombre.replace('-', '_')}-{version}.dist-info", "METADATA"), cabecera + "\nCuerpo que no se lee.\n")


def fabricar_entorno(carpeta, python=PYTHON, paquetes=()):
    """Un entorno de Python: `pyvenv.cfg` y su `site-packages`, con la interfaz y los `paquetes` [(nombre, versión, requiere)]."""
    _escribir(os.path.join(carpeta, "pyvenv.cfg"), f"home = /usr/bin\nversion = {python}\n")
    site = os.path.join(carpeta, "lib", "python" + ".".join(python.split(".")[:2]), "site-packages")
    os.makedirs(site, exist_ok=True)
    _paquete(site, "comfyui-frontend-package", INTERFAZ)
    for nombre, version, *requiere in paquetes:
        _paquete(site, nombre, version, requiere[0] if requiere else ())
    return carpeta


def fabricar_nucleo(carpeta, version=NUCLEO, requisitos="torch>=2.1\nnumpy\n"):
    _escribir(os.path.join(carpeta, "main.py"), "# núcleo de muestra\n")
    _escribir(os.path.join(carpeta, "comfy", "__init__.py"))
    _escribir(os.path.join(carpeta, "comfyui_version.py"), f'# Version de muestra\n__version__ = "{version}"\n')
    _escribir(os.path.join(carpeta, "requirements.txt"), requisitos)
    return carpeta


def fabricar_nodo(casa, nombre, version=None, requisitos=None, dependencias=None, pyproject=None):
    """Un nodo en `custom_nodes/`. `dependencias` son las de `[project] dependencies` del `pyproject.toml` (una por línea, entre comillas);
    `pyproject` es el texto entero de ese fichero, para uno a medida (o uno roto)."""
    carpeta = os.path.join(casa, "custom_nodes", nombre)
    os.makedirs(carpeta, exist_ok=True)
    _escribir(os.path.join(carpeta, "__init__.py"), "NODE_CLASS_MAPPINGS = {}\n")
    if pyproject is not None:
        _escribir(os.path.join(carpeta, "pyproject.toml"), pyproject)
    elif version is not None or dependencias is not None:
        texto = f'[project]\nname = "{nombre}"\n' + (f'version = "{version}"\n' if version is not None else "")
        if dependencias is not None:
            texto += "dependencies = [\n" + "".join(f'  "{d}",\n' for d in dependencias) + "]\n"
        _escribir(os.path.join(carpeta, "pyproject.toml"), texto)
    if requisitos is not None:
        _escribir(os.path.join(carpeta, "requirements.txt"), requisitos)
    return carpeta


def fabricar_casa(base, nodos=(), paquetes=(), parcial=False):
    """Una casa de muestra bajo `base`. Devuelve (casa, núcleo, entorno): en una completa, las tres son la misma carpeta de ComfyUI
    (con el entorno en `venv/`); en una parcial, tres carpetas aparte. `nodos` es [(carpeta, versión, requisitos)]."""
    if parcial:
        casa, nucleo, entorno = (os.path.join(base, n) for n in ("datos", "nucleo", "entorno"))
        os.makedirs(os.path.join(casa, "custom_nodes"))
        os.makedirs(os.path.join(casa, "models"))
        fabricar_nucleo(nucleo)
        fabricar_entorno(entorno, paquetes=paquetes)
    else:
        casa = nucleo = os.path.join(base, "ComfyUI")
        fabricar_nucleo(casa)
        os.makedirs(os.path.join(casa, "custom_nodes"))
        entorno = fabricar_entorno(os.path.join(casa, "venv"), paquetes=paquetes)
    for carpeta, version, requisitos in nodos:
        fabricar_nodo(casa, carpeta, version, requisitos)
    return casa, nucleo, entorno


def fabricar_zip(ruta, ficheros):
    """Un zip con fecha y permisos fijos. `ficheros` es {nombre: texto o bytes}."""
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as archivo:
        for nombre, contenido in ficheros.items():
            info = zipfile.ZipInfo(nombre, (2000, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            archivo.writestr(info, contenido)
    return ruta


NODO_MINIMO = {
    "nodo-ejemplo/__init__.py": "NODE_CLASS_MAPPINGS = {}\n",
    "nodo-ejemplo/requirements.txt": "numpy\n",
    "nodo-ejemplo/pyproject.toml": '[project]\nname = "nodo-ejemplo"\nversion = "1.0.0"\n[project.urls]\nRepository = "https://github.com/autor-ejemplo/nodo-ejemplo"\n',
}
