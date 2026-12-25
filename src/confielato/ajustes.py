# SPDX-License-Identifier: GPL-3.0-or-later
"""Los números y las listas con nombre de ConFielato (0.13, N64).

Reglas de este fichero:
  - Una constante por línea y con su comentario en la misma línea.
  - Tamaños en bytes; tiempos en segundos; textos y listas tal como los da 0.13.
  - Los valores son propuestas que se calibrarán con nodos reales.
"""

# --- Lectura del zip (0.2) ---------------------------------------------------------
TAMANO_MAXIMO_DEL_ZIP = 1 * 1024**3  # 1 GiB: por encima, el zip no se abre
MAXIMO_DE_ENTRADAS = 20000  # entradas que se revisan; el resto se cuenta sin mirar
TAMANO_MAXIMO_DE_FICHERO_A_LEER = 1 * 1024**2  # 1 MiB: tope de cada lectura de código; un fichero mayor se lee hasta ahí y se dice
TOTAL_MAXIMO_A_LEER = 64 * 1024**2  # 64 MiB: lo máximo que se lee de todos los ficheros de un zip juntos; lo que pasa no se lee y se dice (N05)
RATIO_MAXIMO_DE_COMPRESION = 200  # un fichero que declara más veces su tamaño comprimido no se lee
TAMANO_DECLARADO_QUE_ALARMA = 4 * 1024**3  # 4 GiB: total declarado sin comprimir que se registra como posible bomba

# --- Análisis del código (0.4, 1.7) ------------------------------------------------
LARGO_MINIMO_DE_UN_BLOB_SOSPECHOSO = 200  # caracteres: desde aquí un literal con aspecto de base64 o hexadecimal entra en F2
LARGO_MAXIMO_DE_UNA_LINEA_DE_CODIGO = 2000  # caracteres: desde aquí una línea de .py es «minificada» (F2)
TAMANO_MAXIMO_DE_PICKLE_A_EXAMINAR = 32 * 1024**2  # 32 MiB: de un pickle mayor se examina el principio hasta aquí y el informe dice que no se examinó entero
LARGO_MAXIMO_DEL_FIN_DEL_DIRECTORIO_DE_UN_ZIP = 65557  # bytes: el fin del directorio (22) más el mayor comentario que cabe (65 535); donde se busca
MAXIMO_DE_EVIDENCIAS_POR_HALLAZGO = 5  # líneas que se enseñan por hallazgo
LARGO_MAXIMO_DE_UNA_EVIDENCIA = 160  # caracteres que se copian de una línea en el informe

# --- Descargas y cargas (0.12, 1.8) ------------------------------------------------
SITIOS_DE_PESOS = ("huggingface.co", "hf.co", "civitai.com")  # dónde se publican modelos; NO son «de confianza», solo se distinguen de un anfitrión desconocido
SITIOS_OFICIALES_DE_PAQUETES = ("download.pytorch.org", "pypi.org", "files.pythonhosted.org")  # de dónde se espera un paquete; cualquier otro origen es desconocido
EXTENSIONES_DE_DATOS = (".safetensors", ".gguf", ".json", ".txt", ".yaml", ".csv", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")  # dato (0.12, punto 1)
EXTENSIONES_DE_PESOS_CON_PICKLE = (".ckpt", ".pt", ".pth", ".bin", ".pkl")  # pesos con pickle: cargarlos puede ejecutar código (0.12, punto 1)
EXTENSION_DE_PYTHON = ".py"  # un fichero con esta extensión es código de Python (forma del nodo, ficheros que corren solos)
EXTENSIONES_DE_CODIGO = (EXTENSION_DE_PYTHON, ".sh", ".js", ".so", ".dylib", ".dll", ".exe", ".whl", ".zip", ".tar", ".tar.gz", ".tar.bz2", ".tar.xz", ".pyc")  # código o programa; «.tar.*» de 0.12 con las compresiones habituales
LARGO_DE_UN_COMMIT_COMPLETO = 40  # caracteres hexadecimales: una referencia más corta no cuenta como fijada
PETICIONES_PARA_COMPARAR_REPOSITORIOS = 4  # peticiones que se reservan, dentro de MAXIMO_DE_PETICIONES, para comparar repositorios (0.11)
VERSION_DE_TORCH_CON_CARGA_PROTEGIDA_POR_DEFECTO = "2.6.0"  # desde esta versión de torch, torch.load sin weights_only carga con protección; antes, no
CARGAS_DE_PICKLE = ("pickle.load", "pickle.loads", "pickle.Unpickler", "torch.load", "joblib.load", "pandas.read_pickle", "shelve.open", "shelve.Shelf", "shelve.BsdDbShelf", "shelve.DbfilenameShelf", "dill.load", "dill.loads", "numpy.load", "numpy.lib.format.read_array")  # llamadas que se tratan como una carga de pickle (0.12)
CARGAS_DE_PICKLE_CONDICIONADAS = ("numpy.load", "numpy.lib.format.read_array")  # las de CARGAS_DE_PICKLE que solo cuentan con allow_pickle=True o con un valor que no se puede leer
PROFUNDIDAD_MAXIMA_DE_RESOLUCION = 3  # saltos que se siguen entre ficheros del zip para saber de dónde viene un nombre importado (1.8)
MAXIMO_DE_PASOS_DE_RESOLUCION_POR_FICHERO = 100000  # pasos: lo que cuesta, como mucho, saber de dónde viene cada nombre de un fichero; al llegar, su tabla queda incompleta (1.8, N68). Se cuentan pasos, nunca segundos
POSICION_DE_ALLOW_PICKLE = {"numpy.load": 3, "numpy.lib.format.read_array": 2}  # lugar (contando desde 1) en que cada carga condicionada recibe allow_pickle, para leerlo aunque se pase sin nombre (N27)
NOMBRES_DE_ALERTA_DE_CARGA = ("load", "loads", "Unpickler", "read_pickle", "read_array", "Shelf", "BsdDbShelf", "DbfilenameShelf")  # si no se pueden resolver, dan «carga posible sin resolver»
LLAMADAS_QUE_BAJAN_UN_FICHERO = ("huggingface_hub.hf_hub_download", "urllib.request.urlretrieve", "torch.hub.download_url_to_file", "torch.hub.load_state_dict_from_url")  # llamadas que bajan un fichero de una dirección (F4)
LLAMADAS_QUE_BAJAN_UN_REPOSITORIO = ("huggingface_hub.snapshot_download",)  # llamadas que bajan un repositorio entero de pesos, sin extensión visible (F4)
NOMBRE_DE_LLAMADA_QUE_BAJA_UN_MODELO = "from_pretrained"  # método que baja un modelo de Hugging Face la primera vez; se reconoce por el último segmento de su nombre (F4)
LLAMADAS_QUE_BAJAN_Y_EJECUTAN_CODIGO = ("torch.hub.load",)  # bajan un repositorio de GitHub y ejecutan su `hubconf.py`: código que se ejecuta (F4)
LLAMADAS_QUE_LEEN_UNA_DIRECCION = ("urllib.request.urlopen", "requests.get", "httpx.get")  # solo son una descarga si el mismo fichero escribe lo leído (F4)
ORDENES_QUE_BAJAN_E_INSTALAN = ("git clone", "pip install", "pip3 install")  # texto de una orden que baja código de una dirección y lo instala (F4)
IMPORTACION_POR_NOMBRE = "importlib.import_module"  # la llamada que importa un módulo por su nombre; el análisis la distingue de `__import__` (F1) y de las cargas de código (F4)
LLAMADAS_QUE_CARGAN_CODIGO = (IMPORTACION_POR_NOMBRE, "runpy.run_path", "runpy.run_module")  # junto a `exec`, `eval` y los programas, dicen que un fichero ejecuta lo que baja (F4)
ARGUMENTO_QUE_ABRE_LA_PUERTA_A_CODIGO_REMOTO = "trust_remote_code"  # con él a verdadero se ejecuta código de un repositorio de Hugging Face (N31)
ARGUMENTO_DE_REVISION = "revision"  # fija la versión de lo que se baja de Hugging Face; solo vale un commit completo (N31)
ARGUMENTO_DE_LA_URL = "url"  # nombre con el que una llamada recibe una dirección escrita entera (F4, F7)
ARGUMENTOS_QUE_LLEVAN_LA_DIRECCION = (ARGUMENTO_DE_LA_URL, "repo_id", "repo_or_dir", "pretrained_model_name_or_path")  # nombres con los que una llamada de descarga recibe la dirección; sin nombre, es el primero (F4)
ARGUMENTO_DEL_NOMBRE_DEL_FICHERO = "filename"  # el fichero que se baja de un repositorio de Hugging Face; de él sale la extensión (F4)
ANFITRION_DE_LOS_FICHEROS_DE_UNA_PUBLICACION = "objects.githubusercontent.com"  # ficheros de una publicación de GitHub, con firma temporal: no dicen de qué cuenta son, y es un anfitrión desconocido (0.12)
ANFITRIONES_DE_GISTS = ("gist.github.com", "gist.githubusercontent.com")  # un gist es de un tercero, móvil salvo que lleve el commit completo (0.12)
SEGMENTOS_QUE_NOMBRAN_UN_REPOSITORIO = 2  # en la ruta de una dirección, `cuenta/repositorio`: lo que viene después es la referencia o el fichero (F4)
PALABRA_DE_RUTA_DE_UN_ARBOL = "tree"  # en una dirección de GitHub, la ruta de un árbol: `/tree/<referencia>` (F4)
PALABRA_DE_RUTA_DE_UN_FICHERO_DEL_HUB = "resolve"  # en una dirección de un sitio de pesos, la ruta de un fichero: `/resolve/<referencia>/<fichero>` (F4)
PALABRAS_DE_RUTA_QUE_ANUNCIAN_UNA_REFERENCIA = ("blob", "raw", PALABRA_DE_RUTA_DE_UN_ARBOL, PALABRA_DE_RUTA_DE_UN_FICHERO_DEL_HUB, "archive", "zip", "tarball")  # en la ruta de una dirección, lo que sigue a una de ellas es la referencia: rama, etiqueta o commit (N25)
ANFITRIONES_QUE_PONEN_LA_REFERENCIA_TRAS_EL_REPOSITORIO = ("raw.githubusercontent.com",)  # anfitriones cuya ruta es propietario/repo/referencia/fichero, sin palabra delante de la referencia (N25)
REFERENCIA_QUE_SE_TOMA_SI_NO_SE_DICE = "main"  # lo que se baja sin decir referencia es la rama por defecto: móvil (N25)
ARGUMENTO_DE_CARGA_PROTEGIDA = "weights_only"  # con él a verdadero, `torch.load` solo carga datos (N28)
ARGUMENTO_DEL_MODULO_DE_PICKLE = "pickle_module"  # con él, `torch.load` carga con otro módulo y sin protección (N28)
LUGAR_DEL_MODULO_DE_PICKLE_EN_TORCH_LOAD = 3  # lugar (contando desde 1) en que `torch.load` recibe `pickle_module`, para leerlo aunque se pase sin nombre (N28)
CARGA_QUE_DEPENDE_DE_LA_VERSION = "torch.load"  # la única carga cuya protección depende de la versión de torch instalada (N28)

# --- Análisis del código, patrones de las familias (1.7) ---------------------------
MAXIMO_DE_ELEMENTOS_DE_UNA_CADENA_ARMADA = 20  # elementos literales: una cadena armada con chr() o bytes([...]) de más elementos entra en F2
CARACTERES_QUE_SE_ENSENAN_DE_UN_SECRETO = 4  # caracteres: de un secreto solo se enseñan los primeros (N21)
PREFIJOS_DE_UN_SECRETO = ("ghp_", "github_pat_", "hf_", "sk-", "AKIA", "xoxb-", "xoxp-")  # con qué empieza un secreto conocido; de lo que empiece así solo se enseñan los primeros caracteres (N21)
NOMBRES_QUE_EJECUTAN_TEXTO = ("exec", "eval", "compile")  # llamadas que construyen código al vuelo (F1)
ORIGENES_DE_TEXTO_OCULTO = ("base64.b64decode", "base64.decodebytes", "base64.b32decode", "binascii.unhexlify", "zlib.decompress", "marshal.loads", "bz2.decompress", "lzma.decompress", "codecs.decode")  # de dónde sale un texto que se ejecuta y lo vuelve grave (F1)
PARTE_DE_SERVIDOR_DE_UNA_BIBLIOTECA_DE_RED = "aiohttp.web"  # la mitad de `aiohttp` que atiende peticiones: ComfyUI y sus nodos la usan para responder a su propia página; no se conecta a nadie (F3)
LLAMADAS_QUE_ABREN_UN_SERVIDOR = ("run_app", "TCPSite", "UnixSite", "NamedPipeSite", "SockSite")  # las de esa parte que abren un servidor aparte del de ComfyUI: siguen contando como red (F3)
BIBLIOTECAS_DE_RED = ("requests", "urllib", "http.client", "socket", "httpx", "aiohttp", "websockets", "ftplib", "smtplib")  # bibliotecas cuya importación es una nota y cuya llamada es un reparo con su destino (F3)
PAGINAS_DE_GITHUB = "github.com"  # donde viven las páginas de un repositorio: de su dirección sale `propietario/repositorio` (0.11)
ANFITRION_DE_LA_API_DE_GITHUB = "api.github.com"  # uno de los dos únicos destinos (0.9)
ANFITRION_DEL_REGISTRO = "api.comfy.org"  # el otro destino: el registro de nodos de Comfy (0.9)
SITIOS_DE_GITHUB = (PAGINAS_DE_GITHUB, ANFITRION_DE_LA_API_DE_GITHUB, "raw.githubusercontent.com", "codeload.github.com", "gist.github.com", "objects.githubusercontent.com")  # anfitriones de GitHub, que se distinguen de uno desconocido (N16)
ANFITRIONES_LOCALES = ("localhost", "127.0.0.1", "::1", "0.0.0.0")  # anfitriones locales (N16)
PALABRAS_DE_RED_EN_UN_JS = ("fetch", "XMLHttpRequest", "WebSocket")  # palabras de red que se buscan en un .js (F3)
PALABRAS_DE_ESPIONAJE_EN_UN_JS = ("getUserMedia", "getDisplayMedia")  # palabras de cámara, micrófono y pantalla que se buscan en un .js (F10)
MODULO_QUE_LANZA_PROGRAMAS = "subprocess"  # importarlo sin llamarlo es una nota (F5)
LLAMADAS_QUE_EJECUTAN_PROGRAMAS = ("subprocess.*", "os.system", "os.popen", "os.exec*", "os.spawn*", "pty.spawn")  # un * al final quiere decir «cualquier nombre que empiece así» (F5)
RUTAS_DE_CREDENCIALES = (".ssh", ".aws", ".config/gh", ".netrc", ".env", "Login Data", "Cookies", "Keychains", "login.keychain")  # carpetas y ficheros de credenciales; se compara por componentes de ruta (F6)
LLAMADAS_AL_PORTAPAPELES = ("pyperclip.paste", "pyperclip.waitForPaste", "clipboard.paste", "pyclip.paste", "win32clipboard.GetClipboardData")  # leer el portapapeles (F6)
PALABRAS_DE_UN_SECRETO_EN_UNA_VARIABLE = ("TOKEN", "KEY", "SECRET")  # si el nombre de una variable de entorno las contiene, se lee un secreto (F6)
ARGUMENTOS_DE_INDICE_DE_PIP = ("--index-url", "--extra-index-url", "--find-links", "-i", "-f")  # argumentos de pip que cambian de dónde se baja (F7)
VARIABLES_DE_ENTORNO_DE_LA_CASA = ("HOME", "USERPROFILE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA")  # el entorno dice dónde vive el usuario, o dónde guarda Windows lo de todos: una ruta que empieza así sale del nodo (F8)
LLAMADAS_QUE_DAN_LA_CASA = ("pathlib.Path.home",)  # lo mismo, por una llamada; `expanduser` no está porque lo dice su argumento, que empieza por `~` (F8)
LLAMADAS_QUE_UNEN_RUTAS = ("os.path.join", "posixpath.join", "pathlib.Path", "pathlib.PurePath")  # una pieza absoluta que no va la primera manda sobre las anteriores (F8)
METODO_QUE_PEGA_TEXTOS = "join"  # `"/".join([a, b])`: su objeto es el separador y no el principio de la ruta (F8)
METODOS_QUE_UNEN_RUTAS = ("joinpath", "join")  # métodos que añaden trozos a una ruta; los demás la transforman, y sus argumentos no son trozos suyos (F8)
CARPETAS_DEL_NUCLEO = ("site-packages", "comfy_extras", "comfy/", "execution.py", "server.py", "main.py")  # partes del núcleo de ComfyUI y de Python en las que un nodo no escribe (F8)
RUTAS_DE_ARRANQUE_DEL_SISTEMA = (".zshrc", ".bashrc", ".zprofile", "LaunchAgents", "LaunchDaemons", "crontab", "launchctl")  # donde escribir persiste a través del arranque del sistema (F8)
CARPETAS_DE_ARRANQUE_DEL_SISTEMA = ("start menu", "autostart", "systemd", "init.d", "cron.d", ".profile", ".bash_profile", ".zshenv", "profile.ps1", "microsoft.powershell_profile.ps1")  # lo mismo, por componentes de ruta y sin distinguir mayúsculas: son palabras que solas podrían querer decir otra cosa (F8)
LLAMADAS_QUE_ESCRIBEN_EN_EL_REGISTRO_DE_WINDOWS = ("winreg.SetValue*", "winreg.CreateKey*", "winreg.DeleteKey*", "winreg.DeleteValue", "win32api.RegSetValue*", "win32api.RegCreateKey*", "win32api.RegDelete*")  # cambian el registro de Windows; leerlo no es un hallazgo (F8)
CLAVE_DE_ARRANQUE_DEL_REGISTRO_DE_WINDOWS = "currentversion\\run"  # donde Windows apunta lo que arranca con él: `…\CurrentVersion\Run` y `RunOnce`, en minúsculas (F8)
LLAMADAS_QUE_ABREN_UN_FICHERO = ("open", "io.open", "codecs.open")  # escriben si su modo lo dice; la ruta es su primer argumento (F8)
LUGAR_DEL_MODO_AL_ABRIR = 2  # lugar (contando desde 1) del modo en esas llamadas; en `ruta.open(modo)` es el primero (F8)
RUTAS_QUE_TOCA_CADA_LLAMADA = {"shutil.rmtree": (1,), "os.remove": (1,), "os.unlink": (1,), "os.rmdir": (1,), "os.rename": (1, 2), "os.replace": (1, 2), "shutil.move": (1, 2), "shutil.copy": (2,), "shutil.copy2": (2,), "shutil.copyfile": (2,), "shutil.copytree": (2,), "os.symlink": (2,), "os.link": (2,)}  # lugar (contando desde 1) de las rutas que cada llamada borra, mueve o escribe (F8)
NOMBRES_DE_LAS_RUTAS_POR_SU_LUGAR = {1: ("path", "src", "file", "filename"), 2: ("dst",)}  # cómo se llaman esos argumentos cuando se pasan con nombre (F8)
METODOS_DE_UNA_RUTA_QUE_ESCRIBEN = ("write_text", "write_bytes", "touch", "symlink_to", "hardlink_to")  # métodos de `pathlib`: la ruta es el objeto (F8)
METODOS_DE_UNA_RUTA_QUE_BORRAN = ("unlink", "rmdir")  # ídem, los que borran (F8)
ATRIBUTOS_QUE_ESCRIBEN_O_BORRAN = ("write", "write_text", "write_bytes", "rename", "replace", "remove", "unlink", "rmtree", "rmdir", "move", "copy", "copy2", "copyfile", "copytree", "touch", "symlink")  # nombres de llamada que escriben, mueven o borran (F8)
LLAMADAS_QUE_BORRAN = ("shutil.rmtree", "os.remove", "os.unlink", "os.rmdir")  # borrar con una ruta calculada es un reparo (F8)
LLAMADAS_DE_ESPIONAJE = ("ImageGrab.*", "pyautogui.screenshot", "mss.*", "pynput.*", "keyboard.*", "cv2.VideoCapture", "sounddevice.*", "pyaudio.*")  # captura de pantalla, teclado, cámara y micrófono (F10)
TEXTOS_DE_MINERIA = ("stratum+tcp://", "xmrig", "minerd")  # minería de criptomonedas (F10)
BIBLIOTECA_DE_UNA_CONCHA_INVERSA = "socket"  # junto con LLAMADA_QUE_REDIRIGE_LA_ENTRADA y una concha, es una concha inversa (F10)
LLAMADA_QUE_REDIRIGE_LA_ENTRADA = "os.dup2"  # la segunda pieza de una concha inversa (F10)
CONCHAS_DE_ORDENES = ("/bin/sh", "/bin/bash")  # la tercera pieza de una concha inversa (F10)
CABECERAS_DE_UN_FICHERO_GENERADO = ("generated", "autogenerado", "auto-generated")  # si la cabecera de un .py las dice, una línea larga baja a nota (F2)
CARPETAS_DE_CONTEXTO_QUE_BAJAN = ("tests", "docs", "examples", ".github", "scripts")  # carpetas cuyos hallazgos bajan un escalón (N17)
LARGO_MINIMO_DE_UN_SECRETO = 16  # caracteres que siguen a un prefijo de secreto para que se tome por uno (N21)
CARPETAS_DE_DOCUMENTACION = ("docs",)  # carpetas del zip cuyo texto vale para saber si una variable está documentada (F6)

CARPETA_DE_RESTOS_DEL_FINDER = "__MACOSX"  # carpeta que el Finder de macOS añade a un zip: se ignora sin aviso (0.2, N07)
FICHERO_DE_RESTOS_DEL_FINDER = ".DS_Store"  # fichero que el Finder añade a cada carpeta: se ignora sin aviso (0.2, N07)
FICHERO_DE_INICIO_DE_UN_NODO = "__init__.py"  # ComfyUI lo importa al arrancar: decide la forma del nodo y corre solo (0.3, 0.6)
FICHERO_DE_INSTALACION = "install.py"  # el gestor de nodos lo ejecuta tras instalar los requisitos: corre solo (0.6)
FICHERO_DE_ARRANQUE_PREVIO = "prestartup_script.py"  # ComfyUI lo ejecuta antes de cargar nada: corre solo (0.6)
FICHERO_DE_CONSTRUCCION = "setup.py"  # corre al instalar el paquete: corre solo (0.6)
FICHEROS_QUE_CORREN_SOLOS = (FICHERO_DE_INSTALACION, FICHERO_DE_ARRANQUE_PREVIO, FICHERO_DE_INICIO_DE_UN_NODO, FICHERO_DE_CONSTRUCCION)  # en la raíz del nodo: su código corre sin que nadie lo llame y se revisa con un escalón más (0.6)
REGISTRO_DE_NODOS_CLASICO = "NODE_CLASS_MAPPINGS"  # el nombre con el que un nodo de la forma clásica registra sus nodos (0.3)
PUNTO_DE_ENTRADA_DE_NODOS_NUEVO = "comfy_entrypoint"  # el nombre con el que un nodo de la forma nueva se anuncia a ComfyUI (0.3)
CLASES_DE_NODOS_NUEVOS = ("ComfyNode", "ComfyExtension")  # clases de las que heredan los nodos de la forma nueva: una clase que hereda de ellas parece un nodo (0.3)
ATRIBUTOS_DE_UN_NODO_CLASICO = ("INPUT_TYPES", "RETURN_TYPES", "FUNCTION")  # los tres que tiene una clase con la forma de un nodo clásico (0.3)
FICHERO_DE_PROYECTO = "pyproject.toml"  # donde un nodo de la forma nueva declara su sección de Comfy (0.3)
SECCION_DE_PYPROJECT_DE_COMFY = "[tool.comfy]"  # su presencia en el proyecto es un indicio de que es un nodo (0.3)
FICHEROS_DE_UNA_APLICACION = ("app.py", "main.py", "__main__.py", "manage.py")  # su presencia, en un zip sin forma de nodo, dice que parece una aplicación (0.3)
EXTENSIONES_DE_UN_MODELO = (".safetensors", ".gguf", ".ckpt", ".pt", ".pth", ".bin")  # un zip sin código con estas extensiones parece un modelo (0.3)
EXTENSION_DE_UN_FLUJO_DE_TRABAJO = ".json"  # un zip sin código ni modelos con esta extensión parece unos flujos de trabajo (0.3)

# --- Examen de pickle (N33, F9) ----------------------------------------------------
MODULOS_DE_PICKLE_PELIGROSOS = ("os", "posix", "nt", "subprocess", "sys", "socket", "shutil", "ctypes", "importlib", "pickle", "_pickle", "marshal", "dill", "cloudpickle", "joblib")  # un pickle que importa de ellos, o de lo que cuelga de ellos, es grave (F9); `importlib` entero: todo lo suyo carga o ejecuta código; igual los seis que cargan otro pickle o código (`pickle`, `_pickle`, `marshal`, `dill`, `cloudpickle`, `joblib`)
IMPORTACIONES_DE_PICKLE_PELIGROSAS = ("builtins.eval", "builtins.exec", "builtins.__import__", "builtins.getattr")  # importaciones sueltas que también lo vuelven grave (F9); `builtins` entero no, porque `set` o `slice` salen en pickles legítimos
OPERACIONES_DE_PICKLE_QUE_EMPUJAN_TEXTO = ("STRING", "BINSTRING", "SHORT_BINSTRING", "UNICODE", "BINUNICODE", "SHORT_BINUNICODE", "BINUNICODE8")  # dejan un texto en la pila: de ahí salen módulo y nombre
OPERACIONES_DE_PICKLE_QUE_IMPORTAN = ("GLOBAL", "INST")  # importan un nombre que traen escrito en su argumento («módulo nombre»)
OPERACION_DE_PICKLE_QUE_IMPORTA_DE_LA_PILA = "STACK_GLOBAL"  # importa el nombre que dejaron los dos últimos textos
OPERACIONES_DE_PICKLE_QUE_RECUERDAN = ("PUT", "BINPUT", "LONG_BINPUT", "MEMOIZE")  # guardan en la memoria del pickle lo que hay en la cima
OPERACIONES_DE_PICKLE_QUE_RECUPERAN = ("GET", "BINGET", "LONG_BINGET")  # sacan de esa memoria lo que se guardó
OPERACION_DE_PICKLE_QUE_DUPLICA = "DUP"  # repite lo de arriba de la pila
OPERACIONES_DE_PICKLE_QUE_EMPUJAN_BYTES = ("BINBYTES", "SHORT_BINBYTES", "BINBYTES8", "BYTEARRAY8")  # dejan unos bytes en la pila: lo que `pickle.loads` recibiría
OPERACIONES_DE_PICKLE_QUE_AGRUPAN = ("TUPLE", "TUPLE1", "TUPLE2", "TUPLE3")  # juntan lo que sacan en una tupla: los argumentos de una llamada
OPERACION_DE_PICKLE_QUE_LLAMA = "REDUCE"  # llama a lo de debajo con la tupla de arriba
OPERACION_DE_PICKLE_QUE_IMPORTA_Y_LLAMA = "INST"  # importa un nombre y lo llama con lo que hay sobre la marca
LLAMADAS_QUE_CARGAN_OTRO_PICKLE = ("pickle.loads", "_pickle.loads")  # un pickle que las llama sobre unos bytes lleva otro pickle dentro: se examina (F9)
LLAMADA_QUE_ESCRIBE_BYTES = "_codecs.encode"  # así guardan los protocolos 0 a 2 un `bytes`: un texto y su codificación
PROFUNDIDAD_MAXIMA_DE_PICKLE_ANIDADO = 3  # niveles de pickle dentro de pickle que se examinan; el siguiente se avisa y no se mira
MAXIMO_DE_PICKLES_SEGUIDOS = 64  # pickles seguidos que se examinan en un fichero; un formato legítimo trae cinco, el resto es relleno
PICKLES_DEL_FORMATO_ANTIGUO_DE_TORCH = 5  # número mágico, versión, información del sistema, el objeto y las claves de los tensores
NUMERO_MAGICO_DEL_FORMATO_ANTIGUO_DE_TORCH = 119547037146038801333356  # el primer pickle de ese formato guarda este número (0x1950a86a20f9469cfc6c) y nada más
OPERACIONES_DE_UN_PICKLE_QUE_SOLO_GUARDA_UN_NUMERO = ("PROTO", "FRAME", "LONG1", "STOP")  # las únicas instrucciones del primer pickle de ese formato

# --- Versiones (0.5) ---------------------------------------------------------------
LARGO_MAXIMO_DE_UN_NUMERO_DE_VERSION = 20  # cifras: un número de una versión o de una condición con más cifras no se sabe leer; se mide antes de convertirlo

# --- Compatibilidad (0.5, 0.6, 0.8) ------------------------------------------------
FICHERO_DE_REQUISITOS = "requirements.txt"  # donde un nodo, o el núcleo, declara lo que pide; sus `-r` solo se siguen dentro del zip (0.5)
PROFUNDIDAD_MAXIMA_DE_REQUISITOS_ANIDADOS = 5  # saltos de `-r` que se siguen entre ficheros de requisitos del zip; más allá no se lee (0.5)
ORDENES_DE_PIP = ("pip", "pip3")  # cómo se escribe `pip` en una llamada que instala (0.6)
SUBORDEN_DE_PIP_QUE_INSTALA = "install"  # la subórden de `pip` que baja e instala (0.6)
ARGUMENTOS_DE_PIP_QUE_LEEN_REQUISITOS = ("-r", "--requirement")  # `pip install -r requirements.txt`: normal, no añade dependencias (0.6)
QUIEN_ES_EL_NUCLEO = "ComfyUI (el núcleo)"  # cómo se nombra al núcleo cuando un choque dice con quién choca (N38)
CLAVE_DE_REQUIRES_COMFYUI = "requires-comfyui"  # en `[tool.comfy]` del `pyproject.toml`: las versiones de ComfyUI que el nodo admite (0.5, 0.8)
NOMBRES_DE_PAQUETE_POR_IMPORTACION = ("PIL:pillow", "cv2:opencv-python", "yaml:pyyaml", "sklearn:scikit-learn", "skimage:scikit-image")  # `import:paquete` cuyo nombre no es el del paquete que lo trae; si no, se toman por iguales (0.8)
MODULO_DE_LAS_RUTAS_DE_COMFYUI = "folder_paths"  # el módulo de ComfyUI que dice dónde van los modelos y las salidas: escribir en lo que da es una nota (F8)
MODULOS_QUE_PONE_COMFYUI = ("comfy", "comfy_extras", "comfy_api", "comfy_execution", MODULO_DE_LAS_RUTAS_DE_COMFYUI, "nodes", "server", "execution", "latent_preview", "node_helpers", "model_management")  # `import` que ComfyUI trae consigo: no son paquetes que haya que instalar; [sin comprobar] contra una instalación real (0.8)

# --- Red y reputación (0.9, 0.11) --------------------------------------------------
ANFITRIONES_PERMITIDOS = (ANFITRION_DE_LA_API_DE_GITHUB, ANFITRION_DEL_REGISTRO)  # los únicos destinos; una prueba comprueba que son exactamente estos dos
MAXIMO_DE_PETICIONES = 10  # peticiones por revisión, contados los reintentos y cada salto de una redirección; /rate_limit no cuenta
MAXIMO_DE_CONSULTAS_DEL_LIMITE = 2  # veces que se pregunta a /rate_limit: una antes de pedir a GitHub y una al despertar de la espera
MAXIMO_DE_PAGINAS_DE_REPOSITORIOS = 3  # páginas de cien repositorios para contar nodos y estrellas
REPOSITORIOS_POR_PAGINA = 100  # lo que trae una página llena de la lista de repositorios de un autor: si la última página viene llena, hay más (0.9)
CLAVES_DE_LA_DIRECCION_DEL_REPOSITORIO = ("Repository", "Source", "Source Code")  # en `[project.urls]`, por este orden: la primera que esté es la afirmación Z (0.11)
PREFIJO_DEL_TEMA_DE_UN_NODO = "comfyui"  # un tema (topic) del repositorio que empieza así lo hace parecer un nodo (N52)
PALABRA_DEL_NOMBRE_DE_UN_NODO = "comfy"  # el nombre del repositorio que la contiene lo hace parecer un nodo (N52)
PALABRA_DE_LA_DESCRIPCION_DE_UN_NODO = "comfyui"  # la descripción que la contiene lo hace parecer un nodo (N52)
MARCAS_DEL_REGISTRO = ("banned", "deleted", "flagged")  # estados del registro que paran el veredicto, sin distinguir mayúsculas; valen del nodo, del editor o de la versión (N50)
ESTADO_DE_UNA_VERSION_SIN_DAR_POR_BUENA = "pending"  # no es una marca: cuenta como una señal de reputación débil (N50)
TIEMPO_DE_ESPERA_POR_PETICION = 10  # segundos de espera por petición
TIEMPO_MAXIMO_DE_LA_RED = 40  # segundos de espera total de la red en una revisión
REINTENTOS = 1  # un reintento, no más
ESPERA_ENTRE_REINTENTOS = 2  # segundos entre un intento y su reintento
TAMANO_MAXIMO_DE_RESPUESTA = 2 * 1024**2  # 2 MiB: una respuesta mayor se descarta
VERSION_DEL_PROGRAMA = "1.0"  # sale en la cabecera `User-Agent` de la red (0.9)
CABECERA_DE_IDENTIDAD = "ConFielato/{version} (revisor de solo lectura)"  # `User-Agent`, fija (0.9); `{version}` es VERSION_DEL_PROGRAMA
TIPO_QUE_SE_ACEPTA = "application/json"  # la cabecera `Accept`, fija (0.9)
RUTA_DE_LA_CONSULTA_DEL_LIMITE = "/rate_limit"  # la ruta que no gasta ninguna de las sesenta peticiones de GitHub [C10]
PASO_DE_LA_CUENTA_ATRAS = 15  # segundos entre línea y línea de la cuenta atrás durante la espera del límite
ESPERA_MAXIMA_PARA_EL_LIMITE = 15 * 60  # segundos (15 min): hasta cuándo se ofrece esperar a que GitHub renueve el límite
MARGEN_TRAS_LA_RENOVACION = 5  # segundos que se duerme de más tras la hora de renovación que da GitHub, por si los relojes no coinciden
DIAS_DE_UN_AUTOR_NUEVO = 90  # autor con menos días en GitHub: señal débil
DIAS_DE_UN_REPOSITORIO_NUEVO = 30  # repositorio más joven: señal débil
ESTRELLAS_MINIMAS = 10  # menos estrellas: señal débil
DIAS_SIN_ACTUALIZAR_QUE_AVISAN = 365  # más sin empujes: señal débil
SENALES_QUE_HACEN_UNA_REPUTACION_DEBIL = 2  # de las cinco señales, desde cuántas la reputación es débil (0.7, N51)
FAMILIAS_DE_REPARO_QUE_PARAN_EL_CODIGO_QUE_CORRE_SOLO = 2  # reparos de familias distintas en código que corre solo que, con reputación débil, hacen NO LO DEJES PASAR (regla 6 de 0.7)
REGLAS_DEL_VEREDICTO = ("lo_esencial_sin_leer", "el_registro_lo_marca", "posible_suplantacion", "grave_tecnico", "por_encaje", "reparos_en_codigo_que_corre_solo_y_reputacion_debil", "algun_reparo", "nada_de_lo_anterior")  # las ocho reglas de 0.7, de arriba abajo: el número de la regla es el lugar en esta lista, contando desde 1

# --- Entrada y datos guardados (0.1, 0.10) -----------------------------------------
INTENTOS_DE_UNA_ENTRADA = 3  # veces que se vuelve a preguntar una carpeta o un zip que no valen
PERMISOS_DE_LA_CARPETA_DE_DATOS = 0o700  # lo que se guarda lo lee quien revisa
PERMISOS_DE_LOS_FICHEROS = 0o600  # ídem, para los ficheros
PYTHON_MINIMO = (3, 12)  # la versión con la que se prueba ConFielato; con una anterior no se arranca
CODIGO_DE_SALIDA_HECHA = 0  # salida de una revisión hecha, con informe y veredicto (N60)
CODIGO_DE_SALIDA_SIN_EMPEZAR = 2  # salida cuando no se pudo empezar (N60)
CODIGO_DE_SALIDA_CANCELADA = 3  # salida de una revisión cancelada (N60)
CODIGO_DE_SALIDA_INTERRUMPIDA = 130  # salida de un Ctrl-C en cualquier otro punto (N60)
VERSION_DEL_FORMATO_DEL_INFORME = 1  # para poder cambiarlo sin romper lo guardado
SANGRADO_DEL_JSON_DEL_INFORME = 2  # espacios de sangrado de `informe.json` (5.3)

# --- La línea de órdenes (5.1, 5.2) --------------------------------------------------------------------------------------
OPCION_CASA = "--casa"  # carpeta de ComfyUI
OPCION_NUCLEO = "--nucleo"  # dónde está el núcleo, si la casa es parcial
OPCION_ENTORNO = "--entorno"  # dónde está el entorno de Python, si no está en la casa
OPCION_ZIP = "--zip"  # el zip del nodo
OPCION_REPOSITORIO = "--repositorio"  # el repositorio del que se bajó el zip
OPCION_SIN_RED = "--sin-red"  # no abre ningún socket; es la única opción sin valor
AVISO_DE_OPCION_NO_VALIDA = "Opción no válida:"  # comienzo de X07; sigue un espacio, la opción y un punto
USO_DE_LA_LINEA_DE_ORDENES = "Uso: python3 -m confielato [--casa RUTA] [--nucleo RUTA] [--entorno RUTA] [--zip RUTA] [--repositorio PROPIETARIO/REPO] [--sin-red]"  # segunda línea de X07, palabra por palabra

# --- Leer un zip y guardar un informe (0.2, 0.10) ------------------------------------------------------------------------
TAMANO_DEL_TROZO_AL_LEER = 1024**2  # 1 MiB: de cuánto en cuánto se lee el zip para sacar su huella
EXTENSIONES_DE_CODIGO_QUE_SE_LEEN = (".py", ".js", ".sh")  # el código que se abre en memoria; los pickle y los ficheros de requisitos se leen además
DESPLAZAMIENTO_DEL_MODO_DE_UNIX_EN_UN_ZIP = 16  # bits: el modo de Unix de una entrada va en la parte alta de su atributo externo
MARCA_DE_CIFRADO_DE_UNA_ENTRADA = 1  # el primer bit de las marcas de una entrada dice que está cifrada
CARPETA_DE_LOS_INFORMES = "informes"  # dentro de la carpeta de datos (0.10)
FICHERO_DEL_INDICE = "indice.jsonl"  # dentro de la carpeta de datos: una línea por revisión (0.10)
FICHERO_DEL_INFORME_PARA_LEER = "informe.md"  # el informe, para quien lo lee: existe solo si está completo (N58)
FICHERO_DEL_INFORME_PARA_MAQUINAS = "informe.json"  # los mismos datos, para máquinas (N57)
PREFIJO_DE_UN_TEMPORAL = ".informe-"  # un temporal se llama `.informe-<contador>.tmp` (N58)
SUFIJO_DE_UN_TEMPORAL = ".tmp"  # cómo acaba el nombre de un temporal (N58)

# --- Cómo se reconoce una casa de ComfyUI por dentro (0.1, 0.8) ---
FICHERO_PRINCIPAL_DEL_NUCLEO = "main.py"  # el fichero que arranca el núcleo: con él se reconoce la carpeta del núcleo
CARPETA_DEL_NUCLEO = "comfy"  # la carpeta de código del núcleo, junto a `main.py`
CARPETA_DE_LOS_PAQUETES = "site-packages"  # donde un entorno de Python guarda lo instalado

# --- Código escondido en otros formatos: binarios y `.pyc` (F9, 0.4) ---
EXTENSIONES_DE_UN_BINARIO = (".so", ".dylib", ".dll", ".exe")  # bibliotecas y ejecutables; se juzgan por su extensión, porque sus bytes no se abren
EXTENSION_DE_PYTHON_COMPILADO = ".pyc"  # código de Python ya compilado: sin su fuente no se puede leer lo que hace
EXTENSIONES_DE_LA_FUENTE_DE_UN_BINARIO = (EXTENSION_DE_PYTHON, ".c", ".cc", ".cpp", ".cu", ".h", ".rs", ".go", ".pyx", ".m")  # lo que, con su mismo nombre, explica un binario

# --- Lo que `principal` necesita (4.5, 5.2, 5.3) ---
LARGO_MAXIMO_DEL_NOMBRE_DE_UN_NODO_EN_UNA_CARPETA = 40  # caracteres del nombre del nodo que entran en el nombre de la carpeta de su informe (5.3)
LARGO_DE_LA_HUELLA_CORTA = 12  # caracteres de la huella del zip que se usan como nombre cuando el nodo no tiene uno legible (5.3)
PRIMERA_PAGINA_DE_REPOSITORIOS = 1  # la lista de repositorios de un autor se pide desde la página 1
CODIGO_DE_HTTP_DESDE_EL_QUE_FALLA_EL_SERVIDOR = 500  # un 5xx se reintenta una vez (0.9)
EXTENSION_DE_JAVASCRIPT = ".js"  # el código del navegador de un nodo: se mira por búsqueda de texto (F3, F10)
SEGUNDOS_POR_MINUTO = 60  # para decir la cuenta atrás de la espera del límite en minutos y segundos (X15)
