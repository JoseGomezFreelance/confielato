# ConFielato

Programa de terminal que revisa el zip de un nodo de ComfyUI **antes de instalarlo y sin ejecutar nada
de él**. Mira qué hace su código, si encaja en tu instalación y qué reputación tiene, y deja un informe
con un veredicto: PUEDE PASAR, PASA CON REPAROS, NO LO DEJES PASAR o NO SE PUEDE DECIDIR.

**PUEDE PASAR no significa «seguro»**, sino que no ha encontrado nada que obligue a pararse. La decisión
es tuya, con el informe delante.

## Cómo se usa

Solo necesita Python 3.12 o posterior, y se lanza siempre desde su carpeta:

```
git clone https://github.com/JoseGomezFreelance/confielato.git
cd confielato
PYTHONPATH=src python3 -m confielato
```

En Windows, desde PowerShell, la última línea se cambia por estas dos:

```
$env:PYTHONPATH = "src"
py -m confielato
```

Pregunta la carpeta de ComfyUI, el zip y la dirección de GitHub de la que lo has bajado. También puedes
darle los datos en la orden:

| Opción | Qué es |
|---|---|
| `--casa RUTA` | la carpeta de ComfyUI |
| `--zip RUTA` | el nodo que se revisa |
| `--repositorio PROPIETARIO/REPO` | de dónde lo has bajado |
| `--nucleo RUTA` y `--entorno RUTA` | el núcleo de ComfyUI y su entorno de Python, si están fuera de esa carpeta |
| `--sin-red` | no se conecta a nada, y la reputación queda sin mirar |

Con `--casa` y `--zip` no pregunta nada; si entonces falta `--repositorio`, tampoco mira la reputación.

Termina con el código 0 si hubo revisión, sea cual sea el veredicto; con el 2, si no pudo empezar; con el
3, si se canceló ante el límite de GitHub, y con el 130, si se interrumpió con Ctrl-C.

## Qué guarda y qué envía

Solo escribe en `data/`, dentro de su carpeta, o en la que diga la variable `CONFIELATO_DATOS`, y no borra
nada. Cada revisión deja dos informes: el de tu instalación y el del nodo. **Son datos personales**, porque
dicen qué nodos tienes y dónde. Git los ignora, y los demás usuarios del equipo no pueden leerlos (en
Windows, desde Python 3.12.4).

Solo se conecta a `api.github.com` y a `api.comfy.org`, para leer y sin credenciales. Les da nombres
públicos y nada más: el del nodo, el del repositorio y el de su autor.

## Límites conocidos

- Lee el código sin ejecutarlo: no ve lo que un nodo arma al funcionar, ni puede seguir siempre una ruta o
  una dirección que se calculan.
- Solo revisa ficheros zip, y no compara su código con el del repositorio del que dicen venir.
- No mira las dependencias de los paquetes que aún no tienes, ni la reputación de las cuentas de las que
  el nodo descarga cosas.
- No busca código minificado en los `.js`.
- Avisa de que un nodo captura la pantalla, la cámara o el micrófono, pero no de si lo capturado sale fuera.
- No dice si el nodo ya está instalado. Si el registro de Comfy marca una versión, dice cuál, pero no por qué.
- GitHub permite 60 consultas por hora sin credenciales. Si se agotan, avisa y deja elegir.

## Desarrollo

El programa se explica en [docs/esquema.md](docs/esquema.md). Las pruebas se lanzan con
`python3 -m unittest discover -s tests`.

## Licencia

Copyright (C) 2026 José Gómez Freelance (JGF). GPL-3.0-or-later: el texto completo está en
[LICENSE](LICENSE).
