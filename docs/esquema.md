# ConFielato · esquema

**Palabras:**

- **La casa:** la instalación de ComfyUI de quien revisa, con su núcleo, su entorno de Python y sus nodos.
- **Una mirada:** cada parte de la revisión: técnica, compatibilidad y reputación.
- **Un hallazgo:** algo que conviene mirar, con su gravedad: nota, reparo o grave.
- **El registro:** el registro de nodos de Comfy.

**Colores:** azul, disparador; morado, proceso; amarillo en rombo, decisión; turquesa, resultado; naranja,
fallo o resultado grave; verde, final; rojo de borde grueso, punto sin vuelta atrás. Un cilindro gris es un
fichero o una carpeta; una elipse, un actor que no controlamos.

## Vista 1 · El recorrido de una revisión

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

Las descargas que encuentra R8 siguen la vista 3. Lo que falla o se cancela sale por la vista 4.

| Caja | Lo que el dibujo no dice |
|---|---|
| R3 | Si no encuentra el núcleo o el entorno de Python, pregunta dónde están: no lo adivina. |
| R4 | Enumera los temporales que dejó una revisión interrumpida, y no los borra. |
| R6 | Lee el zip con topes de tamaño y sin extraerlo. |
| R7 | Antes de salir a la red, dice a quién va a preguntar y cuántas peticiones hará como mucho. |
| R8 | Un fichero que no se puede leer se anota y deja la mirada a medias. |
| R10 | Tampoco sale a la red si no se confirma un repositorio. |
| R11 | Envía el nombre público del nodo, si el zip lo declara: cancelar después no lo recupera. |
| R12 | El tope es de 10 peticiones, contados los reintentos y las redirecciones. |
| R13 | Esta consulta no gasta ninguna de las 60 por hora. |
| R15 | Esperar solo se ofrece si faltan menos de 15 minutos. Una revisión sin preguntas sigue con lo que quepa. |
| R17b | No hay una segunda espera. |
| R18 y R19 | Preguntan por orden de importancia, y lo que no cabe queda sin verificar. |
| R20 | Lo que no se preguntó queda como «no mirada», con su motivo. |
| R22 | El informe lleva las conexiones hechas. |

**El veredicto (R21)** lo da la primera regla que se cumple, y a su lado se dice lo que quedó sin mirar:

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

## Vista 2 · Lo que entra y lo que sale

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

- **Nunca ejecuta** el código del nodo ni su `install.py`, y tampoco instala sus paquetes.
- **Nunca escribe en la casa.** Solo escribe en la carpeta de datos: `data/`, que git ignora, o la que diga
  `CONFIELATO_DATOS`. Sus permisos son `0700`, y los de sus ficheros, `0600`.
- **Nunca envía nada de la casa.** A las dos API solo les da, sin credenciales, el nombre público del nodo, el
  del repositorio y el de su autor.

Cada informe tiene su carpeta en `informes/`, con `informe.md` para leer e `informe.json` con los mismos datos.
`indice.jsonl` lleva una línea por revisión.

## Vista 3 · El camino de una descarga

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

ConFielato no descarga nada de esas direcciones: solo las lee en el código.

| Caja | Cómo decide |
|---|---|
| D3 | Reúne en una fila todas las líneas de la misma expresión. Es un reparo, o grave si lo descargado se ejecuta. |
| D4 | Por la extensión que se ve en el código. |
| D5 | Compara el propietario con el repositorio confirmado. |
| D6 | Solo está fijada si lleva un commit completo. |
| D7 | Sigue el uso dentro del mismo fichero. |
| D8 | La protección de `torch.load` cuenta desde la 2.6.0. Si no se sabe la versión, no cuenta. |

**La gravedad (D9)** sale de esta tabla:

| Qué se baja | Se ejecuta | No se ejecuta |
|---|---|---|
| código, programa o paquete | grave | reparo; grave si el origen es desconocido |
| pesos con *pickle* | grave si se cargan sin protección | reparo si solo se bajan; nota si se cargan con protección |
| dato | grave | nota; reparo si el origen es desconocido |
| desconocido | grave | reparo |

Y se corrige en este orden:

1. Una referencia móvil sube un escalón si se baja código o *pickle*.
2. Que sea del propio nodo la baja un escalón; en los pesos con *pickle*, solo si está fijada.
3. `trust_remote_code=True` manda sobre lo anterior: reparo si la revisión está fijada, y grave si no.
4. Una dirección que no está escrita en el código no baja de reparo.

## Vista 4 · Las salidas fuera de lo normal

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

| Caja | Cuándo | Qué queda |
|---|---|---|
| E1 | Un Python anterior al 3.12, una opción mala o tres rutas que no valen (una, en una revisión sin preguntas) | El aviso; si falló en R5, también el informe de la casa |
| E2 | La lista de entradas no se puede leer, o todo el zip está cifrado | El informe, sin las tres miradas |
| E3 | No se puede escribir en la carpeta de datos | El informe, en pantalla |
| E4 | No hay conexión, se agota el límite, el certificado no vale o la respuesta no se puede leer | La reputación, parcial o sin mirar, con su causa |
| E5 | Se cancela en R15 o R17b, o con Ctrl-C durante la espera | El informe «REVISIÓN CANCELADA», sin veredicto |
| E6 | Ctrl-C en cualquier otro momento | Una línea que dice a qué se había conectado, sin informe del nodo |
| E7 | `/rate_limit` no contesta o no se entiende | La revisión, que sigue sin saber el límite |

Si se cierra la entrada y nadie puede contestar, sale por E1 antes de leer el zip; después, deja el informe
«REVISIÓN CANCELADA» y termina con el código 130.
