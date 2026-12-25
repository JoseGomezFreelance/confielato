# ConFielato

Programa de terminal que revisa el zip de un nodo de ComfyUI **antes de instalarlo y sin ejecutar
nada de él**. Lo mira por tres lados (qué hace su código, si encaja en tu instalación y qué
reputación tiene) y deja un informe con uno de cuatro veredictos: PUEDE PASAR, PASA CON REPAROS,
NO LO DEJES PASAR o NO SE PUEDE DECIDIR.

**PUEDE PASAR no significa «seguro»**: significa que no ha encontrado nada que obligue a pararse.
La decisión es tuya, con el informe delante.

**Estado:** la versión 1 funciona. Lo que todavía no hace consta abajo, en «Límites conocidos».

## Cómo empezar

```
git clone https://github.com/JoseGomezFreelance/confielato.git
cd confielato
PYTHONPATH=src python3 -m confielato
```

En Windows, desde PowerShell, la última línea son dos. La primera vale mientras no se cierre la ventana:

```
$env:PYTHONPATH = "src"
py -m confielato
```

Pregunta la carpeta de ComfyUI, el zip y de qué dirección de GitHub lo has bajado, una cosa cada
vez. Se lanza siempre desde la carpeta del programa, porque `PYTHONPATH=src` es relativo.

## Cómo se usa

Los mismos datos se pueden dar en la orden (en Windows, `py` en lugar de `PYTHONPATH=src python3`):

```
PYTHONPATH=src python3 -m confielato [--casa RUTA] [--nucleo RUTA] [--entorno RUTA] [--zip RUTA] [--repositorio PROPIETARIO/REPO] [--sin-red]
```

- `--casa` es la carpeta de ComfyUI y `--zip`, el nodo que se revisa. Con las dos no pregunta nada;
  si falta alguna, la pregunta.
- `--nucleo` y `--entorno` solo hacen falta si el núcleo de ComfyUI o su entorno de Python están
  fuera de esa carpeta.
- `--repositorio` es la dirección de GitHub de la que has bajado el zip. Sin ella, y sin preguntas,
  la reputación sale «no mirada».
- `--sin-red` no abre ninguna conexión: las miradas técnica y de compatibilidad se hacen enteras;
  la reputación sale «no mirada».

| Código de salida | Significa |
|---|---|
| 0 | Revisión hecha, con informe y veredicto. El veredicto no va en el código: lo dice el informe. |
| 2 | No se pudo empezar: un Python anterior al 3.12, una opción mala, o una ruta que no vale tras tres intentos. |
| 3 | Revisión cancelada ante el límite de GitHub, o con Ctrl-C mientras espera a que se renueve. Deja un informe «REVISIÓN CANCELADA», sin veredicto. |
| 130 | Ctrl-C en cualquier otro momento. No deja informe: dice a qué se había conectado. |

## Qué necesita

Python 3.12 o posterior, **solo la biblioteca estándar**. En Windows, mejor 3.12.4 o posterior: desde esa
versión, los informes quedan cerrados a los demás usuarios del equipo. La red solo hace falta para la mirada de
reputación.

## Dónde guarda las cosas

En `data/`, **dentro de la carpeta del programa**, o en la que diga la variable `CONFIELATO_DATOS`. Es
lo único que escribe. La carpeta se crea la primera vez que se guarda un informe, y git la ignora.

- `informes/`: una carpeta por informe, con `informe.md` para leer e `informe.json` con los mismos
  datos. Cada revisión deja dos: el de tu instalación y el del nodo.
- `indice.jsonl`: una línea por revisión, con la fecha, la huella del zip y el veredicto.

**Los informes son datos personales**: dicen qué nodos tienes instalados y dónde. ConFielato no los
sube a ningún sitio.

## Qué no hace

- No ejecuta, extrae ni instala nada del zip, y no escribe en la carpeta de ComfyUI.
- No borra nada, tampoco sus propios informes.
- No se conecta a ningún sitio que no sea `api.github.com` o `api.comfy.org`, solo para leer y sin
  credenciales. Solo salen nombres públicos: el del nodo, el del repositorio y el de su autor.
- No lleva telemetría ni busca actualizaciones.

## Pruebas

```
python3 -m unittest discover -s tests
```

Se lanzan desde la carpeta del programa y solo escriben en carpetas temporales. En Windows, con `py` en
lugar de `python3`.

## Piezas

- `src/confielato/principal.py`: el recorrido de una revisión, de principio a fin.
- `src/confielato/disco.py`, `red.py`, `reloj.py` y `terminal.py`: lo único que toca el exterior.
- `src/confielato/forma.py`, `importaciones.py`, `analisis_codigo.py`, `descargas.py` y
  `pickles.py`: la mirada técnica.
- `src/confielato/compatibilidad.py` y `versiones.py`: la mirada de compatibilidad.
- `src/confielato/reputacion.py`: la mirada de reputación.
- `src/confielato/veredicto.py` e `informe.py`: las ocho reglas y lo que se entrega.
- `src/confielato/registros.py` y `ajustes.py`: los datos que viajan entre piezas y todos los
  números que deciden algo.
- `docs/esquema.md`: el esquema del programa en cuatro vistas.
- `tests/`: las pruebas.

## Límites conocidos

- Lee el código sin ejecutarlo: lo que un nodo arma al funcionar no se puede ver, y el informe lo
  dice.
- Avisa si un nodo escribe o borra fuera de su carpeta cuando la ruta se ve en el código. Si se calcula de una
  forma que no se puede seguir leyendo, no avisa.
- Solo revisa ficheros zip.
- Las dependencias de un paquete que aún no está instalado no se miran: harían falta consultas a
  otros sitios.
- No compara el código del zip con el del repositorio del que dice venir.
- No mira la reputación de las cuentas de las que el nodo descarga cosas.
- El código minificado solo se busca en los `.py`: en un `.js` no se avisa.
- No dice si el nodo ya está instalado, ni en qué versión.
- Si el registro de Comfy marca una versión, dice cuál, pero no por qué.
- Avisa de que un nodo captura la pantalla, la cámara o el micrófono, pero no de si lo capturado sale fuera.
- GitHub permite 60 consultas por hora sin credenciales. Si se agotan, avisa y deja elegir.

## Licencia

Copyright (C) 2026 José Gómez Freelance (JGF).

Software libre bajo la GPL-3.0-or-later: se puede usar, estudiar, modificar y repartir, y quien
reparta una versión, modificada o no, tiene que hacerlo con la misma licencia y con su código
fuente. El texto completo está en `LICENSE`.
