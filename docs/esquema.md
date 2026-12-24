# ConFielato · esquema

Cuatro vistas del programa:

1. el recorrido de una revisión;
2. lo que entra y lo que sale: la casa, el zip, las dos API y los informes;
3. el camino de una descarga;
4. las salidas fuera de lo normal.

**Colores:** azul, disparador · morado, proceso · amarillo (rombo), decisión · turquesa,
resultado · naranja, salida por fallo o resultado grave · verde, final · rojo con borde grueso,
punto sin vuelta atrás · gris (cilindro), fichero o carpeta · elipse, actor que no controlamos.

**Palabras:** «la casa» es la instalación de ComfyUI de quien revisa: el núcleo, su entorno de
Python y los nodos instalados · «el estado» es lo que el programa lleva de caja en caja (la casa,
el zip leído, los hallazgos, las conexiones hechas) · un hallazgo es algo que conviene mirar, con
su gravedad: nota, reparo o grave · una mirada es cada una de las tres partes de la revisión:
técnica, compatibilidad y reputación · «el registro» es el registro de nodos de Comfy.

## Vista 1 · El recorrido de una revisión

De que se lanza a que quien revisa decide.

```mermaid
flowchart TD
    R1["R1 · Disparador<br/>quien revisa lanza ConFielato"]:::disparador
    R2["R2 · Pedir la casa"]:::proceso
    R3["R3 · Leer la casa"]:::proceso
    R4["R4 · Guardar el informe de la casa"]:::proceso
    R5["R5 · Pedir el zip"]:::proceso
    R6["R6 · Leer el zip en memoria"]:::proceso
    R7["R7 · Confirmar el repositorio"]:::proceso
    R8["R8 · Mirar la técnica"]:::proceso
    R9["R9 · Mirar la compatibilidad"]:::proceso
    R10{"R10 · ¿Con red?"}:::decision
    R11["R11 · Preguntar al registro de Comfy"]:::sinvuelta
    R12["R12 · Calcular las peticiones de GitHub"]:::proceso
    R13["R13 · Preguntar el límite a GitHub"]:::proceso
    R14{"R14 · ¿Alcanzan las peticiones?"}:::decision
    R15{"R15 · Elegir qué hacer"}:::decision
    R16["R16 · Dormir hasta la renovación"]:::proceso
    R17{"R17 · Consultar el límite<br/>al despertar"}:::decision
    R17b{"R17b · Elegir tras esperar"}:::decision
    R18["R18 · Preguntar a GitHub<br/>por los repositorios"]:::proceso
    R19["R19 · Preguntar a GitHub<br/>por el autor"]:::proceso
    R20["R20 · Mirar la reputación"]:::proceso
    R21["R21 · Decidir el veredicto"]:::proceso
    R22["R22 · Escribir el informe"]:::proceso
    R23["R23 · Enseñar el veredicto"]:::proceso
    R24["R24 · Final<br/>quien revisa decide con el informe delante"]:::final

    R1 -->|la orden| R2
    R2 -->|ruta de la casa| R3
    R3 -->|inventario| R4
    R4 -->|informe de la casa| R5
    R5 -->|zip validado| R6
    R6 -->|contenido leído| R7
    R6 -->|no se puede leer| R21
    R7 -->|repositorio confirmado| R8
    R8 -->|hallazgos técnicos| R9
    R9 -->|hallazgos de compatibilidad| R10
    R10 -->|con red| R11
    R10 -->|sin red| R20
    R11 -->|lo que dice el registro| R12
    R12 -->|peticiones que hacen falta| R13
    R13 -->|peticiones que quedan| R14
    R14 -->|alcanzan o no se sabe| R18
    R14 -->|no alcanzan| R15
    R15 -->|esperar| R16
    R15 -->|seguir| R18
    R16 -->|ya es la hora| R17
    R17 -->|alcanzan o no se sabe| R18
    R17 -->|no alcanzan tras esperar| R17b
    R17b -->|seguir con lo que quepa| R18
    R18 -->|repositorios comparados| R19
    R19 -->|lo preguntado a GitHub| R20
    R20 -->|hallazgos de reputación| R21
    R21 -->|veredicto| R22
    R22 -->|informe escrito| R23
    R23 -->|veredicto en pantalla| R24

    classDef disparador fill:#a5d8ff,stroke:#4a9eed,color:#1e1e1e
    classDef proceso fill:#d0bfff,stroke:#8b5cf6,color:#1e1e1e
    classDef decision fill:#fff3bf,stroke:#f59e0b,color:#1e1e1e
    classDef sinvuelta fill:#ffc9c9,stroke:#c92a2a,stroke-width:4px,color:#1e1e1e
    classDef final fill:#b2f2bb,stroke:#22c55e,color:#1e1e1e
```

R8 pasa cada descarga que encuentra al camino de una descarga (vista 3). Lo que falla o se cancela
sale por la vista 4.

| Caja | Hace | Entra | Sale | Falla |
|---|---|---|---|---|
| R1 | pone el revisor en marcha | la orden `python3 -m confielato`, con sus opciones (`--sin-red` entre ellas) | la orden recibida | un Python anterior al 3.12, o una opción mala: sale por E1 |
| R2 | pregunta la carpeta de ComfyUI, si no viene en la orden, y comprueba que lo es | la orden recibida | el estado con la ruta de la casa | tres rutas que no valen: sale por E1 |
| R3 | lee la instalación sin escribir nada en ella; si no aparece el núcleo o el entorno de Python, pide una segunda ruta: no adivina | el estado con la ruta de la casa | el estado con el inventario de la casa | sin una segunda ruta que valga: sale por E1 |
| R4 | enumera los temporales que dejó una revisión interrumpida (no los borra) y escribe el inventario en la carpeta de datos | el estado con el inventario de la casa | el estado con el informe de la casa | carpeta de datos sin permiso: sale por E3 |
| R5 | pregunta la ruta del zip, si no viene en la orden, y comprueba que lo es | el estado con el informe de la casa | el estado con el zip validado | tres rutas que no valen: sale por E1 |
| R6 | abre el zip sin extraerlo, con tope | el estado con el zip validado | el estado con el contenido del zip leído | lista ilegible o todo el zip cifrado: sale por E2, directo a R21 |
| R7 | enseña lo que dice el zip, pide de dónde se ha bajado y dice a quién preguntará (el registro, primero) y cuántas peticiones, contados los reintentos y las redirecciones | el estado con el zip leído | el estado con el repositorio confirmado, o sin él | — |
| R8 | busca indicios en el código leído, sin ejecutarlo; cada descarga sigue la vista 3 | el estado con el repositorio confirmado, o sin él | el estado con los hallazgos técnicos | un fichero que no se puede leer se anota y la mirada queda parcial |
| R9 | compara lo que pide el nodo con lo instalado | el estado con los hallazgos técnicos | el estado con los hallazgos de compatibilidad | — |
| R10 | separa la revisión que sale a la red de la que no; con `--sin-red`, o sin un repositorio confirmado, no se pregunta a nadie | el estado con los hallazgos de compatibilidad | «con red» o «sin red», con el estado | — |
| R11 | pregunta por el nodo, con su nombre público, si el zip lo declara. **Punto sin vuelta atrás:** el nombre ya ha llegado al registro, y cancelar después no lo recupera | «con red», con el estado | el estado con lo que dice el registro | sin conexión o respuesta ilegible: sale por E4 |
| R12 | cuenta cuántas hacen falta, de mínimo a máximo; el tope de 10 incluye los reintentos y las redirecciones | el estado con lo que dice el registro | el estado con las peticiones que hacen falta | — |
| R13 | pregunta a `/rate_limit`, que no gasta ninguna de las 60 por hora | el estado con las peticiones que hacen falta | el estado con las peticiones que quedan, o «no se pudo saber» | la consulta falla: sale por E7 |
| R14 | compara lo que queda con lo que hace falta | el estado con las peticiones que quedan, o «no se pudo saber» | «alcanzan», «no se pudo saber» o «no alcanzan», con el estado | — |
| R15 | avisa y deja elegir entre esperar, seguir o cancelar; esperar solo se ofrece si faltan menos de 15 minutos; en una revisión sin preguntas, sigue con lo que quepa | «no alcanzan», con el estado | «esperar» o «seguir con lo que quepa», con el estado | «cancelar»: sale por E5 |
| R16 | duerme hasta la hora que dio GitHub, con cuenta atrás | «esperar», con el estado | «ya es la hora», con el estado | Ctrl-C aquí cancela: sale por E5 |
| R17 | hace una sola consulta a `/rate_limit` | «ya es la hora», con el estado | «alcanzan», «no se pudo saber» o «no alcanzan tras esperar», con el estado | la consulta falla: sale por E7 |
| R17b | pregunta entre seguir con lo que quepa y cancelar; no hay segunda espera | «no alcanzan tras esperar», con el estado | «seguir con lo que quepa», con el estado | «cancelar»: sale por E5 |
| R18 | pregunta por el repositorio confirmado y luego por cada otro que declaren el zip o el registro, por orden de importancia | el estado, de R14, R15, R17 o R17b | el estado con los repositorios comparados | GitHub cierra la puerta: sale por E4 |
| R19 | pregunta por el autor del confirmado, por el de cada otro repositorio y, al final, por la lista de repositorios del primero | el estado con los repositorios comparados | el estado con lo preguntado a GitHub | GitHub cierra la puerta: sale por E4 |
| R20 | convierte lo preguntado en hallazgos; lo que no se preguntó queda como «no mirada», con su motivo | «sin red», con el estado, de R10; o el estado con lo preguntado a GitHub, de R19 | el estado con los hallazgos de reputación | — |
| R21 | aplica ocho reglas de arriba abajo; gana la primera que se cumple | el estado con los hallazgos de las tres miradas | el estado con el veredicto | — |
| R22 | guarda el informe de la revisión, con las conexiones hechas, y anota una línea en el índice | el estado con el veredicto | el estado con el informe escrito | carpeta de datos sin permiso: sale por E3 |
| R23 | pinta el veredicto en una línea, con la ruta del informe | el estado con el informe escrito | el veredicto en pantalla | — |
| R24 | nada: el programa ha terminado, con el código 0 | el veredicto en pantalla | la decisión tomada: instalar, cambiar o descartar el nodo | — |

**Las ocho reglas del veredicto (R21):**

| # | Se cumple si | Veredicto |
|---|---|---|
| 1 | no se pudo leer lo esencial: la lista del zip, o hay ficheros cifrados | NO SE PUEDE DECIDIR |
| 2 | el registro marca el nodo, su editor o su versión | NO LO DEJES PASAR |
| 3 | el zip viene de un repositorio sin parentesco con el que declaran el zip o el registro | NO LO DEJES PASAR |
| 4 | la mirada técnica tiene un hallazgo grave | NO LO DEJES PASAR |
| 5 | no encaja: choca con el núcleo, con un paquete o con un nodo instalado | NO LO DEJES PASAR |
| 6 | hay reparos de dos o más familias en código que corre solo, y la reputación es débil | NO LO DEJES PASAR |
| 7 | hay algún reparo | PASA CON REPAROS |
| 8 | nada de lo anterior | PUEDE PASAR |

**PUEDE PASAR no significa «seguro»:** significa que ninguna mirada ha encontrado nada que obligue
a pararse. Lo que quedó sin mirar se dice al lado del veredicto.

## Vista 2 · Lo que entra y lo que sale: la casa, el zip, las dos API y los informes

```mermaid
flowchart LR
    ACT1(["Quien revisa<br/>da la carpeta de ComfyUI y el zip<br/>decide con el informe"]):::actor
    ACT2(["Quien hizo el zip<br/>su código es lo que se revisa<br/>no lo controlamos"]):::actor
    GIT(["GitHub · api.github.com<br/>puede cerrar la puerta<br/>no lo controlamos"]):::actor
    REG(["Registro de Comfy · api.comfy.org<br/>puede no conocer el nodo<br/>no lo controlamos"]):::actor
    CASA[("LA CASA<br/>núcleo, entorno de Python y nodos<br/>solo lectura")]:::fichero
    ZIP[("EL ZIP<br/>el nodo que se revisa<br/>ni se extrae ni se ejecuta")]:::fichero
    DAT[("CARPETA DE DATOS<br/>informes/ e indice.jsonl")]:::fichero
    P1["P1 · Lector de la casa (R3)"]:::proceso
    P2["P2 · Lector del zip (R6)"]:::proceso
    P3["P3 · Mirador técnico (R8)"]:::proceso
    P4["P4 · Comparador de versiones (R9)"]:::proceso
    P5["P5 · Frontera de red<br/>(R11, R13, R17, R18, R19)"]:::sinvuelta
    P6["P6 · Juez del veredicto (R21)"]:::proceso
    P7["P7 · Escritor de informes (R4, R22)"]:::proceso

    ACT1 -->|la carpeta| CASA
    ACT1 -->|el zip| ZIP
    ACT2 -.->|lo que hizo| ZIP
    CASA -->|solo lectura| P1
    ZIP -->|en memoria| P2
    P2 -->|contenido| P3
    P2 -->|lo que pide| P4
    P1 -->|inventario| P4
    P1 -->|inventario| P7
    P5 <-->|solo lectura| GIT
    P5 <-->|solo lectura| REG
    P3 -->|hallazgos| P6
    P4 -->|hallazgos| P6
    P5 -->|lo que contestan| P6
    P6 -->|veredicto| P7
    P7 -->|informes| DAT

    classDef actor fill:#ffd8a8,stroke:#f59e0b,color:#1e1e1e
    classDef fichero fill:#e9ecef,stroke:#868e96,color:#1e1e1e
    classDef proceso fill:#d0bfff,stroke:#8b5cf6,color:#1e1e1e
    classDef sinvuelta fill:#ffc9c9,stroke:#c92a2a,stroke-width:4px,color:#1e1e1e
```

**Los ficheros**

- **La casa:** la carpeta de ComfyUI de quien revisa. Se lee y no se escribe nada en ella.
- **El zip:** el nodo que se revisa. Se abre en memoria, con tope: ni se extrae ni se ejecuta.
- **Carpeta de datos:** lo único que se escribe. Es `data/`, dentro de la del programa e ignorada
  por git, o la que diga `CONFIELATO_DATOS`. Lleva `informes/`, con una carpeta por informe
  (`informe.md` para leer e `informe.json` con los mismos datos), e `indice.jsonl`, con una línea
  por revisión. La carpeta tiene permisos `0700` y los ficheros, `0600`.

| Caja | Hace | Entra | Sale |
|---|---|---|---|
| P1 | lee las versiones, los paquetes instalados y los nodos | la carpeta de la casa | el inventario de la casa |
| P2 | abre el zip en memoria, con tope | el zip | el contenido leído, con lo no leído anotado |
| P3 | busca indicios en el código sin ejecutarlo; nunca importa, ejecuta ni instala nada del nodo | el contenido leído y la versión de `torch` de la casa | los hallazgos técnicos |
| P4 | compara lo que pide el nodo con lo instalado | el contenido leído y el inventario | los hallazgos de compatibilidad |
| P5 | abre las conexiones, solo a dos sitios; es el único módulo con red, sin credenciales y solo de lectura. **Punto sin vuelta atrás:** lo enviado no se recupera | el nombre público de un nodo, de un repositorio o de su autor | lo que contestan, que R20 convierte en hallazgos, y el recuento de peticiones |
| P6 | aplica reglas ordenadas; gana la primera | los hallazgos de las tres miradas | el veredicto con sus razones |
| P7 | escribe el informe en la carpeta de datos | un inventario o un veredicto | el informe, en `.md` y en `.json` |

**Nunca se envía:** las rutas de quien revisa · los nombres de los nodos instalados · nada de la
casa. Solo salen nombres públicos: el del nodo que se revisa, el de un repositorio y el de su autor.

**Nunca se ejecuta:** el código del nodo ni su `install.py`. Tampoco se instalan sus paquetes: se
lee.

**Nunca se escribe** en la casa. Lo único que se escribe vive en la carpeta de datos.

## Vista 3 · El camino de una descarga

Desde que el código del nodo nombra una descarga hasta la fila que enseña el informe. ConFielato no
descarga nada de esas direcciones: solo las lee.

```mermaid
flowchart TD
    D1["D1 · Disparador<br/>la mirada técnica encuentra una descarga"]:::disparador
    D2{"D2 · ¿Está escrita<br/>la dirección?"}:::decision
    D3["D3 · Fila de una dirección<br/>no escrita"]:::resultado
    D4["D4 · Clasificar lo que se baja"]:::proceso
    D5{"D5 · ¿De quién es?"}:::decision
    D6{"D6 · ¿Está fijada?"}:::decision
    D7{"D7 · ¿Qué hace el código<br/>con ello?"}:::decision
    D8{"D8 · ¿Qué versión<br/>de torch hay?"}:::decision
    D9["D9 · Poner la gravedad"]:::proceso
    NOTA["Nota<br/>una fila que informa"]:::resultado
    REPARO["Reparo<br/>una fila que pide mirar"]:::reparo
    GRAVE["Grave<br/>una fila que para"]:::fallo

    D1 -->|dirección| D2
    D2 -->|no escrita| D3
    D2 -->|escrita, entera o en parte| D4
    D4 -->|tipo| D5
    D5 -->|origen| D6
    D6 -->|fijada o móvil| D7
    D7 -->|se carga con torch.load| D8
    D7 -->|otros usos| D9
    D8 -->|protege o no protege| D9
    D9 -->|nota| NOTA
    D9 -->|reparo| REPARO
    D9 -->|grave| GRAVE

    classDef disparador fill:#a5d8ff,stroke:#4a9eed,color:#1e1e1e
    classDef proceso fill:#d0bfff,stroke:#8b5cf6,color:#1e1e1e
    classDef decision fill:#fff3bf,stroke:#f59e0b,color:#1e1e1e
    classDef resultado fill:#c3fae8,stroke:#06b6d4,color:#1e1e1e
    classDef reparo fill:#fff3bf,stroke:#f59e0b,color:#1e1e1e
    classDef fallo fill:#ffe8cc,stroke:#f76707,color:#1e1e1e
```

| Caja | Hace | Entra | Sale |
|---|---|---|---|
| D1 | recoge la dirección tal como está escrita | un fichero de código del zip | la dirección o su expresión, con su línea |
| D2 | mira si la dirección es un literal | la dirección o su expresión, con su línea | «escrita», «en parte escrita» o «no escrita» |
| D3 | anota la expresión, con todas sus líneas en una sola fila | «no escrita», con la expresión | la fila «no se puede saber de dónde baja leyendo»: reparo, o grave si lo descargado se ejecuta; nunca nota |
| D4 | lo clasifica por la extensión visible | «escrita» o «en parte escrita», con la dirección | el tipo: dato, pesos con *pickle*, código o desconocido |
| D5 | compara el propietario con el repositorio confirmado | el tipo, con la dirección | «propio», «tercero», «sitio de pesos» o «desconocido», con el tipo |
| D6 | mira si la referencia es un commit completo | el origen, con el tipo | «fijada» o «móvil», con el origen |
| D7 | sigue el uso en el mismo fichero | «fijada» o «móvil», con el origen | «solo se baja», «se carga» o «se ejecuta» |
| D8 | lee la versión de `torch` de la casa: la protección de `torch.load` solo cuenta desde la 2.6.0 | «se carga con `torch.load`» | «protege» o «no protege»; si la versión no se sabe, «no protege» |
| D9 | aplica la tabla de abajo y sus modificadores | lo que dicen D4 a D8 | nota, reparo o grave, con su razón |

**La raya (D9):**

| Qué se baja | Se ejecuta | No se ejecuta |
|---|---|---|
| código, programa o paquete | grave | reparo; grave si el origen es desconocido |
| pesos con *pickle* | grave si se cargan sin protección | reparo si solo se bajan; nota si se cargan con protección |
| dato | grave | nota; reparo si el origen es desconocido |
| desconocido | grave | reparo |

**Los modificadores,** en este orden:

- una referencia móvil sube un escalón si lo descargado es código o *pickle*;
- que sea del propio nodo lo baja un escalón; en los pesos con *pickle*, solo si está fijado a un
  commit completo;
- `trust_remote_code=True` manda sobre los anteriores: reparo si la revisión está fijada, grave si
  no;
- nada baja de reparo si la dirección no está escrita.

**Adónde va cada fila:** todas salen en «Descargas del nodo». Una nota no pesa en el veredicto; un
reparo lo deja, como mínimo, en PASA CON REPAROS; un grave, en NO LO DEJES PASAR.

## Vista 4 · Las salidas fuera de lo normal

Por dónde sale cada una y qué queda hecho.

```mermaid
flowchart LR
    Y1(["GitHub y el registro de Comfy<br/>pueden cerrar la puerta<br/>no los controlamos"]):::actor
    Y2(["Quien pulsa Ctrl-C<br/>el sistema operativo<br/>no los controlamos"]):::actor
    R1["R1, R2, R3, R5"]:::proceso -.-> E1["E1 · Entrada que no vale<br/>código 2"]:::fallo
    R6["R6"]:::proceso -.-> E2["E2 · Zip que no se puede leer<br/>no se puede decidir · código 0"]:::fallo
    R4["R4, R22"]:::proceso -.-> E3["E3 · Carpeta de datos sin permiso<br/>el informe sale por pantalla · sigue"]:::fallo
    R11["R11, R18, R19"]:::proceso -.-> E4["E4 · GitHub o el registro<br/>cierran la puerta · sigue"]:::fallo
    R13["R13, R17"]:::proceso -.-> E7["E7 · Falla la consulta del límite<br/>sigue"]:::fallo
    R15["R15, R17b"]:::decision -.->|cancelar| E5["E5 · Cancelar<br/>código 3"]:::fallo
    R16["R16"]:::proceso -.->|Ctrl-C durante la espera| E5
    Y1 -->|no contestan| E4
    Y2 -->|en cualquier otro punto| E6["E6 · Ctrl-C<br/>código 130"]:::fallo

    classDef actor fill:#ffd8a8,stroke:#f59e0b,color:#1e1e1e
    classDef proceso fill:#d0bfff,stroke:#8b5cf6,color:#1e1e1e
    classDef decision fill:#fff3bf,stroke:#f59e0b,color:#1e1e1e
    classDef fallo fill:#ffe8cc,stroke:#f76707,color:#1e1e1e
```

| Caja | Hace | Entra | Sale | Destino |
|---|---|---|---|---|
| E1 | avisa de lo que falta | un Python anterior al 3.12, una opción mala, o tres rutas seguidas que no valen (una sola, si la revisión va sin preguntas); viene de R1, R2, R3 y R5 | el aviso impreso | termina con el código 2; si falló en R5, el informe de la casa ya está guardado |
| E2 | deja el veredicto en «no se puede decidir» | la lista de entradas ilegible, o todo el zip cifrado; viene de R6 | el veredicto con su causa | se saltan las tres miradas; el informe se escribe y el programa termina con el código 0 |
| E3 | avisa de que no se guarda y enseña el informe entero | una carpeta de datos donde no se puede escribir; viene de R4 y R22 | el aviso y el informe, por pantalla | la revisión sigue |
| E4 | deja de pedir al sitio que cierra la puerta; sin conexión, a los dos | sin conexión, límite agotado (403 o 429), certificado que no vale, o respuesta ilegible o demasiado grande; viene de R11, R18 y R19 | la reputación, parcial o sin mirar, con su causa | la revisión sigue sin esperar; el informe lo dice |
| E5 | escribe el informe «REVISIÓN CANCELADA», sin pedir más a GitHub, y muestra su ruta | «cancelar», de R15 o R17b; o Ctrl-C mientras duerme la espera, de R16 | el informe, sin veredicto y con las conexiones hechas | termina con el código 3 |
| E6 | escribe «Interrumpido» y a qué se había conectado, sin traza | Ctrl-C en cualquier otro punto, también ante una pregunta | la línea impresa | termina con el código 130, sin informe |
| E7 | sigue sin saber el límite, y avisa si GitHub cierra la puerta | `/rate_limit` sin respuesta, ilegible o con un error; viene de R13 y R17 | «no se pudo saber el límite de antemano» | la revisión sigue |

**Si se cierra la entrada** (no hay quien conteste): antes de leer el zip, sale por E1; después,
deja el informe «REVISIÓN CANCELADA» y termina con el código 130.
