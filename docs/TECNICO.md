# Zendrhax Link: documentación técnica

> App de la comunidad para Muse. No la hace, respalda ni mantiene Meta.
> Antes se llamaba "Muse para Windows".

Esto es la referencia completa: cómo está hecha la app, cada comando que
recibe Muse y lo que se ha probado. Para instalarla y usarla basta la portada:
[en español](../README.es.md) o [en inglés](../README.md). Qué garantiza cada
protección, qué no, y lo que encontró la revisión de seguridad de diciembre de
2026 están en [SECURITY.md](../SECURITY.md).

App de escritorio que convierte este PC en un dispositivo de Muse. Le hablas a
Muse como siempre, desde el móvil o desde la propia app, y Muse trabaja en el
PC:

- ejecuta comandos y mantiene terminales abiertas, también como administrador;
- lee, busca y cambia archivos como un agente de código;
- ve la pantalla (como foto o como texto) y usa el ratón y el teclado;
- se entera de lo que pasa en el PC: lo que él encarga y lo que tú mandas
  vigilar (discos, programas que fallan, descargas, reinicios pendientes).

Tú decides qué puede hacer, con un interruptor por cada cosa: desactivado,
preguntar cada vez (en una ventana del PC o en el chat) o sin preguntar. Todo
lo que hace queda en Actividad.

No reemplaza a Muse: Muse sigue siendo el agente. Esta app solo le da las
herramientas del PC.

## Antes de instalarla

Esta app deja que una IA use tu PC: ejecutar comandos, cambiar archivos, ver
la pantalla y manejar el ratón y el teclado, incluso como administrador si lo
activas.

- De fábrica, ejecutar comandos, leer o cambiar archivos y ver la pantalla
  piden permiso cada vez; administrador, ratón y teclado, las aprobaciones
  por chat y la vigilancia vienen desactivados. Cada permiso que pongas en
  "sin preguntar" es decisión tuya.
- Los [términos de Muse](https://muse.ai/terms) piden supervisión humana: no
  dejes que borre datos o cambie la configuración del sistema sin revisarlo.
- Lo que Muse haga en tu PC es responsabilidad tuya. La app se entrega tal
  cual, sin garantía (ver [LICENSE](../LICENSE)).
- Usa tu propio token y no lo compartas: es una credencial de tu cuenta.

## Cómo funciona

1. Se empareja una vez con la app de Muse del móvil por Bluetooth LE
   (Ajustes › Dispositivos, con "Allow community devices" activado). Ver
   "Emparejado" más abajo.
2. Queda en la bandeja de Windows, conectada a tu Muse por una sesión cifrada.
3. Cuando Muse necesita el PC, envía un comando. Según tus permisos, la app
   lo ejecuta, lo rechaza o te pregunta antes, explicando qué quiere hacer.
4. El resultado vuelve a Muse, que responde en el mismo chat.

## Partes

| Carpeta | Qué contiene | Tecnología |
|---|---|---|
| `engine/` | Dispositivo: emparejado, sesión con Muse, ejecución de comandos | Python, a partir del Linux Device SDK oficial |
| `app/` | Ventana de chat (muse.ai incrustado), bandeja, aprobaciones, actividad, permisos, vigilancia, diagnóstico y ajustes | C# + WinUI 3 |
| `installer/` | Instalador para un PC sin nada: lleva la app, el motor y su Python | Inno Setup |
| `docs/` | La guía de vinculación que la app muestra (`vincular.html`, `pairing.html`) y este documento | HTML, Markdown |
| `media/` | Capturas y vídeo de demostración, hechos con datos de ejemplo; no van en el instalador | PNG, MP4 |

El motor parte del [Muse Gadget SDK](https://github.com/meta/muse-gadget-sdk)
de Meta (Apache 2.0). Se reutiliza el emparejado, la sesión cifrada y el cliente
de Muse. Se adaptan a Windows tres piezas:

- Servidor Bluetooth: BlueZ pasa a la API GATT de Windows.
- Ejecutor de comandos: `bash` pasa a PowerShell con el usuario actual.
- Servicio de fondo: `systemd` y `/var/lib` pasan a app de bandeja y `%LOCALAPPDATA%`.

Las aprobaciones se enganchan donde el ejemplo oficial `command_guard`
intercepta cada comando (`Service.run_command`).

La copia del SDK es del 30 de diciembre de 2026 (el commit está en
`vendor/muse-gadget-sdk/VENDORED.txt`). Lo que cambia para la app:

- **Nombre del PC en Muse:** una vinculación nueva usa `gadget-xxxxxx`; las de
  antes conservan su `homelink-xxxxxx`, que está guardado con ellas.
- **Muse dormido:** si la conexión responde 502, 503 o 504, el SDK pide a Meta
  que lo despierte, como mucho cada 30 segundos.
- **Por qué no hay conexión:** el evento `status` lleva `why`
  (`service_win.why_disconnected`). `restarting` si el servidor avisó de que se
  reiniciaba (`service.notice` 1012) hace menos de 5 minutos; `waking` si no se le
  alcanza. La app lo enseña en ámbar, sin el «Sin conexión» en rojo.
- **Cambio de vinculación:** al quitarla o cambiarla, la sesión anterior se
  cierra y ya no ejecuta nada. El SDK lo comprueba antes de cada envío y de cada
  comando; si el archivo no ha cambiado, `secret_store.py` contesta con lo ya
  leído, para que un antivirus que lo coja un momento no corte la conexión.
- **Renovación de claves que se corta** (copia del 20 de diciembre): Meta gasta
  la clave de renovación al recibirla y acepta la anterior una sola vez; dos
  respuestas perdidas seguidas desvinculaban el PC. Ahora el SDK:
  - apunta la renovación antes de pedirla (`.rotation.json`, con una huella de
    la clave, nunca la clave) y borra el apunte cuando las nuevas están guardadas;
  - la hace en un hilo propio (`rotate_tokens`), que guarda las claves nuevas en
    cuanto llegan aunque el servicio ya esté parando o cancelado;
  - al parar espera a esa renovación como mucho 8 segundos
    (`ROTATION_STOP_WAIT_S`); la app da 10 al motor antes de matarlo;
  - si una renovación pudo llegar a Meta sin respuesta, no la repite hasta
    pasados 5 minutos;
  - si aun así Meta rechaza la clave, quita la vinculación y deja una nota sin
    claves (`.pairing.held`, solo el id del PC). La app no enseña esa nota:
    dice que hay que vincular, como con cualquier vinculación perdida.
- **Una vinculación que Muse quita** (copia del 29 de diciembre): antes de borrar
  nada, el SDK deja una marca (`rejected.json`, con una huella de la vinculación,
  nunca las claves). Si el borrado se corta o no puede, al reiniciar el motor no
  vuelve a conectar con ella y lo termina de borrar. La app la da por no
  vinculada desde que está la marca (`secret_store.has_pairing`).
  El motor se lo dice en cuanto lo ve (`_tell_if_unpaired`), sin que haya que
  reiniciarla; hasta la 0.1.150 la app se quedaba en «Sin conexión; reintentando…».
- **Escrituras por trozos** (`file.write`, copia del 29 de diciembre): cada una va
  a un archivo propio de nombre al azar (`.musegadget-…`) en la carpeta de
  destino. Un trozo que falla se deshace y se puede mandar otra vez, y al cambiar
  de dueño las que estaban a medias se borran.
- **Llamadas** (copia del 29 de diciembre): conectan aunque falle el DNS si el
  servidor dio sus direcciones, descartan el vídeo dañado y cuentan lo que tarda
  el sonido dentro del aparato antes de abrir el micrófono y de colgar.
  Con el PC muy cargado ya no se pierde un trozo de micrófono de más, y si Windows
  pierde sonido, al colgar queda la cuenta en el registro (`PortAudio reported…`).
  La copia del 30 de diciembre deja además que una videollamada con auriculares se
  cuelgue aunque haya sonido del micrófono acumulado; está sin probar en una de
  verdad.
- **Lo que el motor sustituye para eso** (`_bootstrap.py`, `secret_store.py`,
  `file_writes.py`, `service_win.py`):
  - `config._sync_dir`: el SDK asegura cada guardado abriendo la carpeta con
    `os.open`, que en Windows falla siempre (`PermissionError`); sin sustituirlo
    ningún guardado terminaría bien. Aquí se vacía la carpeta con
    `FlushFileBuffers` y, si Windows no deja, se sigue sin error.
  - `config.end_rotation`: no borra el apunte mientras las claves nuevas estén
    solo en memoria (cuando Windows no pudo cifrarlas o escribirlas).
  - `fcntl.flock`: con `LockFileEx`, que distingue un bloqueo ocupado de un fallo
    y permite varios lectores a la vez. El SDK necesita las dos cosas para
    comprobar el dueño justo antes de escribir.
  - `config._saved_record` y `config.pairing_state`: el SDK compara el archivo tal
    cual, y aquí está cifrado. Se compara descifrado, y unas claves que esta
    cuenta de Windows no puede abrir cuentan como que no están; si no, no dejarían
    vincular otra vez.
  - `config.pairing_is`: sigue contestando con lo ya leído, pero mira siempre la
    marca de vinculación quitada.
  - `fileops.write` y `fileops.drop`: los del SDK solo funcionan en Unix.
    `file_writes.py` hace lo mismo con lo que ofrece Windows y contesta igual.
  - Si la vinculación no se deja leer (un antivirus), se vuelve a mirar a los 5
    segundos; el SDK espera 30.
  - El aviso del SDK de que Muse actúa sin preguntar no se escribe en el registro:
    aquí pregunta la app.
  - Pruebas: `engine/tests/test_token_rotation_win.py` y
    `engine/tests/test_sdk_windows.py`, con claves inventadas y sin red. No se ha
    probado con una renovación real cortada.
  - Con un Muse de verdad y la copia del 29 de diciembre, en el PC del autor:
    comandos, crear un archivo, uno por trozos (tres, y llegó entero), una
    videollamada de 45 s, silenciar y abrir el micrófono en otra, quitar el PC
    desde Muse y volver a vincularlo.

## Uso del motor

Desde `engine/`, con las dependencias de `requirements.txt` instaladas:

| Comando | Qué hace |
|---|---|
| `python -m musewin info` | Muestra el nombre esperado, el que anuncia Windows y el estado |
| `python -m musewin check` | Prueba 3 segundos si el adaptador puede anunciar (`STARTED` = sí) |
| `python -m musewin token` | Pide el token SDK sin mostrarlo y lo guarda |
| `python -m musewin -v pair` | Abre el emparejado Bluetooth durante diez minutos |
| `python -m musewin -v run` | Conecta con Muse y atiende sus comandos, pidiendo permiso en pantalla |
| `python -m musewin unpair` | Olvida el emparejado |

El estado se guarda en `%LOCALAPPDATA%\MuseWindows\state`. Pruebas sin móvil ni
Bluetooth: `python -m unittest discover -s engine/tests`.

El SDK oficial está en `vendor/muse-gadget-sdk` sin modificar; `engine/musewin`
sustituye lo que depende de Linux:

| Archivo | Qué sustituye |
|---|---|
| `_bootstrap.py` | Bloqueo de archivos, carpeta de estado, certificados, cuentas de Unix |
| `executor_win.py` | `system.run` con PowerShell (7 si está, si no 5.1); procesos y `device.health` de Windows |
| `elevated.py` | No sustituye nada: añade `system.admin`, un comando como administrador con el aviso de Windows por medio |
| `sessions.py` | No sustituye nada: añade `muse-session`, terminales que siguen abiertas entre comandos |
| `terminal.py` | No sustituye nada: la consola de verdad de `muse-session -Tty` (ConPTY y una pantalla virtual) |
| `screen.py` | No sustituye nada: añade `screen.capture`, una foto de la pantalla que se manda a Muse como mensaje con imagen |
| `desktop_input.py` | No sustituye nada: añade `screen.input`, clics y teclas en los programas del dueño |
| `screen_text.py` | No sustituye nada: añade `screen.read`, lo que hay en una ventana como texto (con `data/read_window.ps1`) |
| `pointing.py` | No sustituye nada: añade `screen.point`, una marca en la pantalla del dueño alrededor de algo |
| `window_watch.py` | No sustituye nada: los lectores de los encargos de ventana de `muse-watch` |
| `watches.py` | No sustituye nada: añade `muse-watch`, encargos para que el PC le escriba a Muse cuando ocurre algo |
| `pair_assistant.py` | No sustituye nada: el asistente que hace por el usuario los pasos de WSL para vincular (ver "Emparejado") |
| `notices.py` | No sustituye nada: cómo se redacta lo que el PC le escribe a Muse (frase para el dueño, en su idioma, y bloque de instrucciones para Muse) |
| `senses.py` | No sustituye nada: lo que el PC vigila por su cuenta (discos, programas que fallan, descargas, reinicio pendiente) para contárselo a Muse |
| `chat_approval.py` | No sustituye nada: si el dueño no está en el PC, Muse le pide el permiso en el chat y el motor lee su respuesta |
| `chat_shapes.py` | No sustituye nada: recuerda qué chats laterales se han movido hace poco, para escucharlos mientras un permiso espera, y apunta la forma de sus avisos (nombres de campos, nunca texto ni identificadores) |
| `picture_files.py` | No sustituye nada: añade `file.view`, mirar una imagen del disco o una página de un PDF; el dibujo lo hace `data/view_picture.ps1` con los componentes de Windows |
| `doc_files.py` | No sustituye nada: añade `file.doc`, leer el texto de un Word, Excel, PowerPoint o PDF. Los tres primeros los abre con la biblioteca estándar de Python; el PDF lo lee `data/read_pdf.ps1` con el reconocimiento de texto de Windows |
| `free_while.py` | No sustituye nada: «Sin preguntar durante un rato». Lleva el reloj de la ventana que el dueño abre desde la app y avisa a la app cuando se acaba |
| `text_files.py` | No sustituye nada: añade `file.text`, `file.glob`, `file.grep`, `file.edit` y `file.create`: leer, buscar, cambiar y crear archivos como un agente de código |
| `permissions.py` | Qué deja hacer el dueño por tipo de acción: desactivado, preguntar o sin preguntar |
| `approvals.py` | Pregunta al usuario antes de cada comando; reglas de "permitir siempre"; registro de actividad |
| `caution.py` | No sustituye nada: lo que el PC le recuerda a Muse cuando un comando se ejecuta sin que el dueño lo vea |
| `press_brake.py` | No sustituye nada: reconoce los botones que borran, envían o compran, para preguntar antes de pulsarlos |
| `pc_help.py` | No sustituye nada: `device.help`, lo que Muse puede hacer en este PC ahora mismo y cómo |
| `app_update.py` | No sustituye nada: lo que la app cuenta de su versión, para que Muse lo sepa y avise de una nueva |
| `file_backup.py` | No sustituye nada: guarda cada archivo antes de que `file.create`, `file.write` o `file.edit` lo cambien, y añade `file.backups` y `file.restore` para deshacer |
| `long_commands.py` | No sustituye nada: un comando que tarda sigue en segundo plano, y añade `system.job` para ver cómo va o pararlo |
| `long_output.py` | No sustituye nada: guarda entera la salida de un comando que no cabe en un mensaje y devuelve su principio, su final y dónde está |
| `projects.py` | No sustituye nada: la lista de carpetas de trabajo del dueño, que Muse ve en `device.help` con sus notas y el estado de git |
| `quick_chat.py` | No sustituye nada: manda lo que el dueño escribe en el chat rápido y cuenta a la app qué hace y dice Muse |
| `chat_extras.py` | No sustituye nada: las imágenes, archivos, enlaces y botones que Muse manda al chat, para el chat rápido |
| `motion.py` | No sustituye nada: qué se mueve en una ventana, en texto, comparando varias imágenes en el PC |
| `muse_picture.py` | No sustituye nada: pide la imagen y las animaciones del Muse del dueño para el cursor y la mascota |
| `writing_from.py` | No sustituye nada: deduce si el dueño escribió su último mensaje en la app de este PC, en la web o en la app del móvil |
| `presence.py` | No sustituye nada: `device.presence` dice si el dueño está delante del PC, ausente, con la sesión bloqueada u ocupado con algo a pantalla completa |
| `awake.py` | No sustituye nada: mientras Muse trabaja, le pide a Windows que no se suspenda por inactividad |
| `service_win.py` | Arranque del servicio; se registra como `windows-pc` con su guía (`data/guide.md`) |
| `app_link.py` | Conversación con la app: una línea JSON por mensaje (`python -m musewin serve`) |

Permisos: cada tipo de acción (ejecutar comandos, leer archivos, guardar
archivos, ver el estado del PC) puede estar desactivado, preguntar cada vez o
ir sin preguntar. Por defecto todo pregunta, menos el estado del PC, que no lee
datos, y actuar como administrador, que viene apagado y no admite "sin
preguntar". Lo que pregunta muestra el comando o la ruta exactos; sin respuesta en 2
minutos, no se ejecuta. Aprobar el primer trozo de un archivo que se lee cubre
los siguientes de ese archivo durante 10 minutos; al escribir no: cada trozo de
`file.write` se pregunta y enseña sus bytes (el texto, o el tamaño, la huella y
cómo empieza si es binario). Lo que se crea, edita o escribe se enseña entero
hasta 400 líneas o 60.000 caracteres; si es más largo, la ventana lo dice y no
se puede aprobar desde el chat. La salida guardada de un comando
(`long_output`) se lee sin preguntar, salvo con ese tipo de lectura apagado. "Permitir siempre" guarda una
regla para ese comando exacto en esa carpeta, o para leer ese archivo; guardar
archivos no admite reglas.

Sin preguntar no significa sin criterio: cuando un comando se ejecuta sin que
el dueño lo vea (permiso en "sin preguntar" o regla de "permitir siempre"),
el único filtro es Muse, y la app se lo dice (`caution.py`). No frena ni
pregunta nada:

- La guía del dispositivo le pide medir las consecuencias de lo que no tiene
  vuelta atrás (borrar, sobrescribir, desinstalar, ajustes del sistema),
  preferir el camino reversible, preguntar en el chat si duda y contar después
  lo que cambió.
- Ante un botón de una página o un programa el freno es `press_brake.py`, que solo
  lee su nombre. Para lo que no ve, la guía, la ayuda y `screen.input` le piden que pregunte antes de
  pulsar lo que borra, reinicia, envía, publica o compra, salvo que se lo hayan
  pedido. Es una instrucción, no un bloqueo.
- El primer comando sin revisar de cada arranque devuelve esa misma
  instrucción junto a su resultado (`owner_note`).
- Un comando que parece difícil de deshacer (`Remove-Item`, `winget
  uninstall`, `git reset --hard`, `reg delete`...) devuelve además el aviso de
  contarle al dueño lo que cambió. Es una pista por el texto del comando, no
  un filtro: no detecta todo ni impide nada.

En `%LOCALAPPDATA%` + `MuseWindows` quedan `permissions.json`,
`always-allow.json` y `activity.jsonl` (cada comando y cómo acabó).
Actividad carga en segundo plano hasta 2.000 entradas recientes. El motor rota el
registro al llegar a 4 MiB y conserva hasta tres archivos anteriores. Al escribir
limpia archivos de historial sin cambios desde hace más de 30 días. Las acciones
con copia muestran el identificador de recuperación.

La aplicación espera la confirmación del motor al guardar permisos. Si falla el
disco, las restricciones se aplican en la sesión y la app permite reintentar.
Una ampliación de permisos solo entra en vigor tras guardar. Qué restringe lo
dice `permissions.restricts`: en casi todos es ir hacia «deny», pero en los
interruptores de `PROTECTS` (`lock.*`, `system.vaults`, `system.brake`,
`screen.brake`, `pause.terminals`) «allow» es la protección puesta, así que
apagarlos es ampliar y no vale sin guardarse. Una restricción que solo rige en
la sesión también llega a Windows: las marcas del modo aislado se repasan
aunque el guardado fallara. Cada aprobación
lleva un identificador único y al perder el motor se cierran las pendientes.

Una lectura de pantalla tarda. Si mientras tanto el dueño apaga el permiso,
pausa o excluye esa app, lo leído no se entrega: `screen.input` devuelve solo
lo que hizo (`_view_withdrawn`, que además olvida la lectura), y `screen.read`,
`screen.capture` y `screen.windows` devuelven el rechazo de siempre
(`run_command` lo vuelve a mirar al terminar).

Con `run` pregunta un cuadro Sí/No de Windows; con `serve` pregunta la app.

### Como administrador (`system.admin`)

El motor corre como el usuario. `system.admin` es un comando propio (no existe
en el SDK) para lo que necesita privilegios.

- Apagado de fábrica. Se enciende en Permisos › "Actuar como administrador",
  con una confirmación que explica qué supone.
- Cada uso pide dos permisos: la ventana de la app y, después, el aviso de
  Windows (UAC). El aviso de Windows no dice qué comando va a ejecutarse, así
  que la ventana de la app no se puede quitar ni recordar: no hay "sin
  preguntar" ni "no volver a preguntarme".
- El motor lanza un ayudante con el verbo `runas` (`elevated.py`). El comando
  viaja en la línea de órdenes del ayudante, fijada en el momento del aviso; el
  resultado vuelve por una conexión local con un número de un solo uso.
- Lo que corre elevado es solo `powershell.exe` de `System32`, con su programa
  entero en `-EncodedCommand`. Nada de la carpeta de la app (Python, `.py`),
  que es del usuario: cualquier programa suyo podría cambiarla y esperar al
  siguiente sí del dueño. `PSModulePath` se limita a los módulos de Windows, y
  el comando corre con el PowerShell de Muse solo si está en Windows o en
  Archivos de programa; si no, con el de Windows.
- El ayudante pone el límite de tiempo (el motor no puede matar un proceso
  elevado) y no hereda las credenciales del motor.
- Sin `muse-session`: una terminal elevada que aceptara texto de procesos sin
  privilegios sería una puerta trasera.
- En una cuenta que no es administradora, Windows pide la contraseña de un
  administrador y el comando corre con esa otra cuenta.
- El aviso de Windows muestra "Windows PowerShell" como programa.

### Ver la pantalla (`screen.capture`)

Muse no ve el PC. Con este comando pide una foto de la pantalla (o de una sola
ventana, por una parte de su título) y el motor se la manda.

- La foto no vuelve en el resultado del comando: el protocolo no lleva imágenes
  ahí. Se envía como **mensaje con imagen del dispositivo** (`send_image` del
  SDK), así que aparece en el chat como enviada desde este PC, y Muse contesta a
  ese mensaje. El parámetro `note` vuelve con la imagen, para que Muse sepa qué
  buscaba. El resultado del comando trae el tamaño, la zona de pantalla que
  cubre, la escala y los títulos de las ventanas abiertas.
- `screen.py` usa la API de Windows con `ctypes`, sin dependencias. La foto va en
  JPEG de calidad 90, que hace GDI+: en una pantalla de 2560 x 1440 tarda unas
  centésimas (el PNG de antes, más de medio segundo) y pesa la tercera parte.
  Si GDI+ no puede, va en PNG; el OCR, que no sale del PC, usa una imagen ampliada y sin
  comprimir (BMP): encogida, como la que se manda, perdía líneas enteras.
  Muse acepta imágenes de hasta 2 MiB: la foto se reduce a 1920 px de lado largo
  y, si aun así pesa más, se sigue reduciendo. Una ventana sola suele llegar a
  tamaño real.
- Permiso propio en la app ("Ver la pantalla"), con pregunta de fábrica. Cada
  foto es distinta: no hay "no volver a preguntarme" por petición, solo el
  interruptor general.
- El aviso de Windows (UAC) y la pantalla de bloqueo no salen en la foto.
- **A qué chat va.** La orden que llega de Muse no dice desde qué chat la
  pide; solo Muse lo sabe. `session_id` (también en `file.view` y, por la foto
  automática, en `screen.input`) la manda a ese chat lateral; sin él va al
  principal. El resultado le dice a Muse a cuál fue, para que lo ponga la
  próxima vez. Si el dueño dio el «sí» en un chat lateral y Muse no puso
  `session_id`, el motor ya sabe cuál es y la manda allí
  (`WindowsService._to_its_chat`). Con «Ver la pantalla» en «Permitir»
  depende de que Muse lo ponga. Visto una vez con un Muse de verdad
  (2026-12-22, 0.1.141): una captura permitida en un chat lateral llegó a ese
  chat. Sin probar así: la foto que no necesita permiso, `file.view` y la foto
  automática de `screen.input`.
- Con esto Muse solo mira; para actuar está `screen.input`.
- Cada foto aparece en el chat del dueño y no hay forma de ocultarla: el
  protocolo solo acepta imágenes como mensajes. Por eso lo normal es que Muse
  lea la ventana (`screen.read`) y deje la foto para cuando leer no basta.

### Una ventana minimizada

Antes, `screen.read` y `screen.capture` respondían «pídele al dueño que la
abra», y Muse hacía justo eso. Ahora:

- Si el dueño deja a Muse usar ratón y teclado sin preguntar (`screen.input`
  en «permitir»), el PC la restaura y sigue: es lo mismo que haría Muse con
  `screen.input`, con sus mismas barreras (nunca la ventana de esta app, un
  aviso de seguridad ni una ventana de administrador).
- Si no, no se toca nada y el error le dice cómo restaurarla él con
  `screen.input` (que pasará por la aprobación que el dueño tenga puesta).

### Cómo trabajar, en general (`device.help`, tema `working`)

Una ventana minimizada era un caso; lo de fondo es cómo trabaja Muse. La ayuda
lleva una forma de trabajar que no habla de ningún programa: ir a por lo que
el dueño quiere y no solo a por lo que escribió, hacer él todo lo que el PC le
deja y pedir solo lo que es del dueño (una decisión, un secreto, una
aprobación), tratar un error o un resultado vacío como una pista, no decir
«no hay nada» sin haber mirado en todos los sitios y decir dónde miró,
comprobar antes de avisar, más cuidado cuanto más se puede romper, y sacar de
cada corrección del dueño la regla general y guardarla en su memoria. Y antes
que eso, mirar el PC en lugar de contestar de memoria: ventanas, archivos,
versiones y lo que alguien escribió cambian, y la memoria se queda vieja sin
avisar. Su memoria es para cómo le gustan las cosas al dueño.

Para contar lo que hizo, Muse tiene el tema `done` de `device.help`: las
últimas 30 líneas del registro de actividad (hora, comando, resumen, quién lo
permitió y si salió bien o falló), escritas por el PC y no por Muse. No salen
las preguntas de ayuda ni lo que hizo el dueño desde la app (deshacer un
cambio, ajustes cambiados por fuera), y no guarda contenidos: lo que decía
una ventana o un archivo se vuelve a leer. Lo que Muse sacó de otro sitio (sus
apps conectadas, la web, su memoria) no aparece, y el tema se lo recuerda.
Como `device.help`, no pregunta al dueño y contesta también en pausa.

El resumen de `device.help` lleva además la lista exacta de comandos que el
PC registró con Muse, sacada al registrarse (los del motor y `device.guide`,
que añade la sesión del SDK cuando hay guía), más `muse-session` y
`muse-watch` dentro de `system.run`. Así, si el dueño pregunta con qué puede
trabajar, Muse no la cuenta de memoria. Como la guía (`device.guide`) no le
llega sola (al conectarse el SDK solo anuncia que existe), el resumen le pide
que la lea una vez al empezar cada conversación.

El resumen (una frase) abre siempre `device.help`; el detalle está en el tema
`working`. Es una instrucción al modelo, no una garantía. Una prueba impide
que se cuele ahí un caso concreto.

### Leer una ventana (`screen.read`)

Lo que hay en una ventana, **por escrito y dentro del resultado del comando**:
no sale nada en el chat. Es la forma normal de mirar la pantalla.

- Windows deja preguntar a cada programa qué tiene a la vista (UI Automation):
  botones, casillas, enlaces y textos, con su nombre, su estado y su posición.
  `screen_text.py` lanza `data/read_window.ps1` con el Windows PowerShell 5.1
  que trae el sistema y las clases de .NET: sin dependencias nuevas. El
  recorrido va en C# dentro del script: en PowerShell se perdían las respuestas
  «sí» de Windows (seleccionado, con foco, contraseña, fuera de la vista) y los
  programas clásicos salían sin un solo botón.
- Solo se cuenta lo que se ve: lo que queda fuera de la ventana no sale, y de lo
  que asoma a medias se da el centro de la parte visible, que es donde se pulsa.
- A Muse le llega una lista numerada, una línea por elemento:
  `2 Button "Guardar" (260,257)`. El número sirve como `element` en
  `screen.input`; `find` busca en ventanas largas. Se leen hasta 1500
  elementos y se escriben 250 por respuesta.
- Sin `window` se lee la ventana que el dueño tiene delante, **sin contar las
  de esta app**: quien habla con Muse desde aquí quiere la de detrás.
- **Las contraseñas no se leen**: de un campo que el programa marca como de
  contraseña solo sale que está ahí. Tampoco su nombre, porque en los programas
  clásicos el «nombre» es lo escrito. Si un programa no lo marca, no se puede saber.
- Se rige por el permiso "Ver la pantalla": leer una ventana es verla. La
  ventana de permiso dice qué ventana y avisa de que verá sus textos.
- Límite conocido: no todos los programas describen su ventana. Vídeo, juegos
  y algunas apps (por ejemplo una de Flutter mostrando vídeo) devuelven cero
  elementos; a Muse se le dice que ahí use la foto.
- **El lector se queda abierto** (`screen_text.Helper`, el script con `-Follow`):
  arrancarlo cuesta de medio segundo a dos, y abierto contesta en centésimas.
  Sirve las lecturas, la comprobación de antes de pulsar y la dirección de la
  pestaña. Entre pregunta y pregunta no mira nada. Se cierra a los 3 minutos sin
  ninguna y cuando se cierra el motor; si falla o tarda, se cierra y se abre otro.
  `full_text`, las vigilancias y las acciones directas siguen con su propio proceso.

### Usar el ratón y el teclado (`screen.input`)

Muse manda una lista corta de pasos (clic, doble clic, clic derecho, mover,
arrastrar, rueda, escribir, teclas, esperar) y `desktop_input.py` los hace con
`SendInput`, como si los hiciera el dueño. Sin dependencias: `ctypes`.

- **Apagado de fábrica.** Encenderlo pide confirmación; después pregunta antes
  de cada acción, y esa pregunta se puede quitar como en los demás permisos.
- **El texto y las teclas tienen destino.** Van a la ventana de `window`, si no
  a la última ventana leída, si no a la del primer clic del lote; si no hay
  ninguna, no se escribe. El permiso lo dice («Escribir en «X»: …»). Antes de
  cada tecla, y de cada carácter cuando hay que vigilar, se comprueba que la
  ventana de delante es esa o un diálogo suyo (`GetAncestor` con
  `GA_ROOTOWNER`); si se puso otra delante, se para ahí, sin el resto ni el
  Enter.
- Muse señala con `element`, el número de un elemento de su última lectura
  (`screen.read`), o con píxeles de **lo último que vio**: esa lectura o una
  foto. Sin nada reciente (5 minutos) no hay clics. Si lo que vio era una
  ventana, se trae al frente y se comprueba que nada la tapa en ese punto.
- **Antes de pulsar un elemento se mira si sigue ahí.** Con el ratón ya encima,
  `screen_text.Eye` (el mismo script, con `-Follow`) dice qué hay en ese punto, y
  tiene que ser el mismo: la misma identidad de Windows y el mismo nombre. Si la
  página lo volvió a crear, vale si es igual y no hay otro que se llame como él.
  Si no coincide, o no se puede mirar, no se pulsa: Muse recibe qué pasos se
  hicieron y la ventana leída de nuevo.
  - Si después de esa lectura nueva elige **el mismo elemento en el mismo sitio**,
    se pulsa: pasa con lo que cambia de nombre solo (un reloj) o tiene encima una
    capa que no se ve.
  - Los navegadores contestan la primera vez con lo que recordaban, así que se
    pregunta dos veces y cuenta la segunda: una décima por clic.
  - Límites: con `x` e `y` no hay nombre con el que comparar y no se comprueba;
    mover el ratón y la rueda tampoco. Entre mirar y pulsar quedan unas centésimas.
- **Ventanas que Muse no puede tocar:** las de esta app (ahí es donde el dueño
  le da o le quita permiso: no puede pulsar su propio "Permitir"), los avisos
  de seguridad de Windows y los programas que corren como administrador.
- **Cómo reconoce el motor la app** (`desktop_input.own`): por el nombre del
  programa (`zendrhaxlink.exe` y el anterior, `musewindows.exe`) y por el
  número de proceso que la app le pasa al arrancarlo (`MUSEWIN_APP_PID`), que
  vale aunque el ejecutable se llame de otra forma. De la 0.1.15 a la 0.1.45
  el motor solo miraba el nombre anterior al cambio de nombre, así que la
  barrera no saltaba: con ratón y teclado permitidos, Muse podía pulsar en la
  ventana de la app, y «la ventana de delante» podía ser la de permiso. Lo
  avisó un usuario el 2026-12-14. Desde entonces `screen.read` tampoco lee la
  ventana de la app cuando Muse la pide por su título (antes solo se la
  saltaba al elegir «la de delante»). Una prueba compara ahora el nombre del
  guardia con el del proyecto y el del instalador.
- **El dueño manda:** si mueve el ratón o mantiene pulsada Esc, se deja lo que
  quedaba y a Muse se le dice que pregunte antes de seguir.
- La ventana de permiso cuenta los pasos en orden y sin coordenadas ("Hacer
  clic en «Bloc de notas»", "Escribir: …", "Pulsar Ctrl+S"); los datos exactos
  están en "Ver los detalles".
- Una petición mal formada se le devuelve a Muse sin molestar al dueño.
- El resultado trae **una lectura nueva de la ventana que quedó delante**
  (si el dueño deja ver la pantalla), así que Muse comprueba qué pasó sin
  pedir otra foto. La ventana de permiso lo avisa. Se lee a los 0,4 s y se repite
  hasta que dos lecturas seguidas dicen lo mismo y algo ha cambiado desde lo que
  Muse vio, o hasta que pasan 1,2 s más: leer ya es tan rápido que, si no, la
  ventana saldría a medio cambiar. Si el último paso fue una pausa, lo que Muse ya
  esperó se descuenta: tras 1,6 s o más se lee una sola vez.
- **Una pausa larga puede acabar antes.** Si el último paso es una pausa de 1,5 s
  o más, la ventana se mira cada cuarto de segundo en otro hilo. En cuanto ya no
  es como Muse la leyó y lleva 0,8 s quieta (1,5 s en un navegador, que carga a
  ratos), la pausa termina y el resultado lo dice (`wait_ended_early`). Si no
  cambió nada, cambia sin parar, casi no tiene elementos, no se deja leer o lo
  último que Muse vio fue una foto, dura lo que pidió. Mover el ratón, Esc y la
  pausa la cortan igual que siempre.
- **Pasos que miran por su cuenta.** `wait_for` (con `name`, o `gone`, y
  `seconds`, 30 como mucho y 60 entre todos los de una petición) lee la ventana
  cada 0,15 s hasta que haya un control con ese texto exacto y encendido, o
  hasta que no quede ninguno (en una ventana con menos de ocho controles cada
  lectura tarda 0,6 s más, porque se repite por si el programa aún despierta). Y `click`, `double_click`, `right_click`, `move`
  y `scroll` admiten `name` (y `kind`) en lugar de `element`: el control se
  busca en la ventana tal como está en ese momento y solo se pulsa si coincide
  exactamente uno; si aún no está, se mira hasta un segundo más (cada 0,05 s),
  y dos con ese nombre no se esperan. Un clic por nombre al que sigue otro paso
  que también mira la ventana (`wait_for` o `name`) no espera a ciegas a que el
  programa reaccione: el siguiente ya aguarda lo que haga falta. Medido con una
  ventana de prueba, cinco clics por nombre en una orden pasaron de 3,6 s a
  2,1 s; por número siguen en 2,9 s, porque ahí nada vuelve a mirar. Lo que hay
  bajo el ratón se comprueba en cada clic como antes (0,1 s cada uno). Se lee
  la ventana de los pasos o, si lo tiene delante, un diálogo suyo. Tras el primero de estos pasos ya no valen números ni píxeles
  de la lectura anterior. Un `scroll` por nombre admite además `until` (un
  texto) y `times` (1 a 15; 8 si no se dice): el ratón se pone sobre ese
  control y se desplaza `amount` muescas cada vez hasta que en la ventana
  haya un control cuyo texto *contenga* ese (`_seek`, `_holds`; sin distinguir
  mayúsculas). Si ya está, no desplaza. Antes de cada vuelta se mira lo mismo
  que antes de un paso (pausa, permiso, el ratón del dueño, lo que hay bajo
  el puntero, los `stop_if`) y entre vuelta y vuelta se dejan 0,25 s para que
  la lista cargue. Para, diciéndolo, tras `times` vueltas o cuando dos
  lecturas seguidas son iguales (el final de lo que carga así). `stop_if` lleva hasta cinco nombres ante los que se
  para. Si algo no llega a tiempo, hay dos con ese nombre o sale un `stop_if`,
  no se hace ese paso ni los siguientes y Muse recibe la ventana leída de
  nuevo. Todo lo demás es lo de siempre: el clic pasa por las mismas
  comprobaciones (ventanas propias, apps excluidas, otra ventana encima, que el
  control siga bajo el ratón), el dueño lo corta moviendo el ratón, con Esc o
  con la pausa, y hace falta el permiso de ver la pantalla; si se retira a
  medias, se para y no se entrega nada leído. Lo mismo con el permiso de
  ratón y teclado: `Permissions.tightened("screen.input")` cuenta las veces
  que se restringió, la orden guarda la cuenta al empezar y, antes de cada
  paso con efecto y tras cada espera, comprueba que no cambió (`still`). Si
  cambió, se corta («before step N of M») aunque después se vuelva a permitir.
  Las acciones directas (`screen_actions.run_direct`) llevan la misma cuenta:
  la miran al empezar, tras preparar y justo antes de mandar la acción al
  control, igual que la pausa. El freno de «borrar, enviar,
  comprar» juzga el nombre antes de pedir permiso y vuelve a mirar lo de
  alrededor justo antes de pulsar. El permiso enseña cada paso con su nombre:
  «Esperar a que aparezca «Guardar»», «Hacer clic en «Guardar»». La orden
  declara 105 s de plazo, porque Muse corta a los 30 s si no se dice otra cosa.
  Límites: el nombre tiene que ser el exacto (sin distinguir mayúsculas), así
  que no sirve en ventanas dibujadas que no dan nombres; un control que cambia
  de nombre según el idioma no se encuentra; y no acelera nada que haya que
  pensar: solo quita las idas y vueltas a Muse entre pasos ya decididos.
- Límite conocido: con "Ejecutar comandos" sin preguntar, un comando de Muse
  corre como el dueño y también podría manejar ventanas o cambiar estos
  permisos; `screen.input` no añade ni quita nada a eso.

Si la ventana que queda delante no se deja leer (menos de 3 elementos: juegos,
vídeo, apps de Flutter como Zapeo), el motor manda una foto de esa ventana en
vez de la lectura, sin que Muse la pida: un viaje menos por cada paso. Solo
con "Ver la pantalla" encendido y sin preguntar; si pregunta cada vez, Muse
tiene que pedir la foto con `screen.capture` como antes.

**Ventanas que no se dejan capturar.** Un programa puede pedir a Windows que su
ventana no salga en capturas (`SetWindowDisplayAffinity`). Antes a Muse le llegaba
una foto en negro sin explicación, y seguía probando: pasó el 30 de diciembre de
2026 con un juego. Ahora `screen.protected` lo mira antes de cada foto y Muse
recibe el motivo en `screen.capture`, `screen.read` (también con `ocr` y `motion`) y
`screen.input`. No se manda la pantalla entera en su lugar, porque enseñaría lo que
hay detrás; si Muse la pide, el resultado avisa de que falta esa ventana. La app no
intenta saltárselo. Pruebas: `engine/tests/test_protected_window.py`, con una
ventana de verdad.

Si lo último que Muse vio tiene más de 5 minutos, los clics se rechazan (la
pantalla puede haber cambiado) y no se hace nada; el propio rechazo trae la
lectura de ahora, o manda la foto si la ventana no se deja leer, para que
Muse repita los pasos sin tener que pedir antes la pantalla.

### Control directo, OCR y exclusiones de pantalla

El motor usa los [patrones de UI Automation](https://learn.microsoft.com/en-us/dotnet/framework/ui-automation/ui-automation-control-patterns-overview)
y el [OCR de Windows](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine).
La implementación está en `screen_actions.py`, `desktop_input.py`, `executor_win.py`
y los scripts de `data/`. El SDK existente se conserva sin cambios.

- **Lectura opcional por imagen.** `screen.read` admite `{"window":"Informe","ocr":true}`.
  Conserva los números de los controles y añade `ocr` con hasta 12 000 caracteres
  reconocidos, cada línea con su `(x,y)` en la ventana para pulsarla, o `ocr_error`. El texto puede ser privado y se devuelve a Muse.
  La imagen se procesa en memoria, sin enviarse al chat. Se omite el OCR si
  la lista de controles se recortó o hay campos marcados como contraseña.
  Un programa puede dibujar texto sensible sin identificarlo. Depende de los
  idiomas OCR instalados. No se combina con `full_text`.
- **Ventanas lentas.** El límite de 5 segundos del lector cuenta lo que tarda en
  recorrer lo recibido, no lo que tardó el programa en darlo. Hasta la 0.1.161, una
  ventana que tardaba más salía vacía aunque su contenido ya hubiera llegado.
- **Ventanas dibujadas.** Un juego o un lienzo no describe lo que dibuja: la lista
  de controles sale igual aunque todo cambie. Si Muse señala por píxeles y la lista
  ni se inmuta, o si ya pidió ahí `ocr`, cada paso suyo en esa ventana trae el texto
  reconocido (hasta 4000 caracteres, unos 0,3 s), sin mandar fotos al chat, hasta que
  cambia la ventana o su título. `observation` se decide entonces por ese texto, y el
  freno de repeticiones también.
- **Qué se mueve (`motion.py`).** `screen.read` admite `motion: true`, solo o con `ocr`, y
  los pasos en una ventana dibujada lo traen solos si algo se movía. Se toman siete
  imágenes de la ventana en 0,8 s (`screen.glances`, reducidas a 320 puntos) y se comparan
  aquí: lo que se aparta del fondo se sigue de una a otra, lo lento se busca corriendo la
  primera sobre la última, y si cambia casi todo se mira si se corre la imagen entera.
  A Muse le llega en texto: color, tamaño, sitio, dirección y velocidad. Las imágenes no
  se guardan ni salen del PC. Se hace a la vez que el reconocimiento de texto, así que
  suma unos 0,5 s. Mismas barreras que el OCR: apps excluidas, contraseñas y permisos.
  Límites: no sabe **qué** es lo que se mueve, dos cosas muy juntas salen como una, y
  entre que se mira y se pulsa pasan segundos. Sirve para apuntar a algo que se mueve
  despacio o para esperar a que pare, no para juegos de reflejos.
- **Acción directa.** Tras leer, `screen.input` admite por ejemplo
  `{"steps":[{"do":"toggle","element":3}],"task":"Elegir columnas"}`.
  Un solo paso por petición. Los verbos son `invoke`, `toggle`, `select`,
  `expand` y `collapse`. Se comprueba ventana, proceso, identidad y estado
  del control. Se usa la ventana original sin solicitar el foco ni mover el
  cursor. La aplicación de destino puede cambiar el foco por su cuenta.
  El campo `focus` indica si el motor observó que la ventana pasó al frente
  (`target_came_forward`), otro cambio (`changed`) o ninguno (`unchanged`).
  Si el control no lo admite o no responde, no se intenta un clic automático.
  Las acciones físicas siguen disponibles.
- **Resultado.** En una acción directa, `verification` indica si se observó
  el estado esperado. Invocar un botón por sí solo no demuestra que se guardó
  el documento. Los pasos físicos devuelven `checks` con señales de foco,
  título, puntero y cambios del control cuando se pueden medir. Se conserva
  la lectura final. El motor acepta una petición de pantalla a la vez para
  no intercambiar números de dos lecturas durante la aprobación.
- **Repeticiones.** Si la misma petición produce tres lecturas o imágenes
  idénticas a las anteriores, se detiene un cuarto intento durante 45 segundos.
  No cubre secuencias diferentes, ventanas que cambian constantemente ni casos
  sin observación comparable. El historial usa huellas en memoria.
- **Permiso temporal.** En modo Preguntar, para una acción directa con `task`,
  la casilla del diálogo local permite hasta diez operaciones, incluida la primera,
  durante tres minutos sin renovar el plazo. El alcance es la misma ventana, proceso,
  título, descripción y tipo de operación; con `invoke` (un botón: Enviar, Eliminar...)
  además el mismo control, igual que con `toggle` (una casilla), y con las demás cualquier control de la ventana. Un paso
  directo o el OCR se pueden aprobar una vez desde el chat; el permiso temporal no.
  La descripción la proporciona Muse y no demuestra el propósito. La pausa,
  una modificación de permisos o la desconexión invalidan el permiso.
  No se guarda en disco ni se concede desde el chat.
- **Exclusiones.** Se guardan como `block.<ejecutable>` en el archivo de permisos
  sellado, al margen de los perfiles. Afectan a las herramientas de pantalla y,
  con `exclusions.py`, a todo lo demás: `file.*` rechaza el .exe y las carpetas del
  programa (en %APPDATA%, %LOCALAPPDATA%, Programs, Packages y Program Files, por
  nombre; las búsquedas no entran), y `system.run`, `system.admin` y MCP que lo
  nombren no se ejecutan (`Decision.PROTECTED`). Un nombre de menos de 5 letras solo
  cuenta con su «.exe».
  Con exclusiones se desactivan las capturas de monitor, incluidas las automáticas.
  Se identifica el proceso dueño de la ventana. No se distingue entre pestañas
  ni se oculta lo que otra aplicación permitida muestre.
- **Gestores de contraseñas (`vaults.py`).** Interruptor `system.vaults`, encendido
  de fábrica («allow» es bloqueo puesto, como `system.brake`). Sus ventanas cuentan
  como excluidas (y con una abierta no hay capturas de monitor). En los navegadores
  (`vaults.BROWSERS`) se lee la dirección de la pestaña con UI Automation
  (`read_window.ps1 -Address`, barra `OmniboxViewViews` o `urlbar-input`), sin
  dársela a Muse; si es una de `vaults.PAGES` (edge://wallet, chrome://password-manager,
  about:logins, las webs de los gestores...) la ventana cuenta como excluida. Se
  recuerda 20 s por ventana y título que lo es; que no lo es, solo 3 s, y se olvida tras cada
  `screen.input` (la pestaña puede llevar a la bóveda sin cambiar de título); si no se lee la dirección, decide el título. `file.*` rechaza
  sus carpetas de datos, los archivos de bóveda (.kdbx, .1pux...) y los de
  contraseñas de los navegadores; las búsquedas no entran ni los listan.
  `system.run`, `system.admin` y las herramientas MCP que los nombren, o que
  nombren el Administrador de credenciales o DPAPI, no se ejecutan ni se
  preguntan (`Decision.PROTECTED`). Solo se lee el texto: es un freno.

### Leer y buscar en archivos (`file.text`, `file.glob`, `file.grep`)

`file.read` del SDK entrega bytes en base64, 64 KiB por llamada y desde una
posición: vale para copiar un archivo, no para leerlo. `text_files.py` añade
tres comandos que solo leen:

| Comando | Qué hace |
|---|---|
| `file.text` | El texto tal cual, por líneas (`offset`, `limit`, `numbers`). Hasta 2000 líneas por defecto (20000 como mucho) o 192 KiB por respuesta; dice el tamaño, el total de líneas y `next_offset` |
| `file.glob` | Qué archivos hay, por patrón (`*.pdf`, `**/*.py`, `src/**/*.cs`), los más recientes primero. Hasta 200 rutas (2000 como mucho) |
| `file.grep` | Dónde aparece un texto o una expresión regular, en un archivo o en una carpeta y sus subcarpetas: `ruta:línea: texto`, con `glob`, `literal`, `ignore_case`, `context` y `files_only` |

- **Permiso:** los tres se rigen por "Leer archivos" (`SAME_AS` en
  `permissions.py`). Al preguntar, la ventana dice qué se busca y en qué
  carpeta; "no volver a preguntarme" vale para las búsquedas en esa misma
  carpeta, y aceptar un archivo vale para leerlo con `file.text` o `file.read`.
- **Codificaciones:** UTF-8, UTF-16/32 con marca y, si no es UTF-8 válido,
  Windows-1252. Un archivo con bytes nulos no es texto: se rechaza con el
  aviso de usar `file.read`.
- **Lo que se salta al recorrer carpetas:** `.git`, `node_modules`, entornos
  de Python, `AppData` y, en la carpeta personal, las carpetas que empiezan
  por punto (`.gradle`, `.nuget`…). Se entra si el patrón las nombra.
- **Topes:** `file.glob` para a los 15 s y `file.grep` a los 25 s o al llegar
  al límite de coincidencias; al buscar en una carpeta se saltan los archivos
  de más de 8 MB. Cuando algo se corta, la respuesta lo dice (`truncated`,
  `note`) para que Muse acote la búsqueda.
- Los 192 KiB por respuesta son lo mismo que ya puede devolver `system.run`
  (96 KiB por flujo). PDF, Word y similares no son texto: para esos está
  `file.doc`.

### Mirar una imagen del disco (`file.view`, `picture_files.py`)

Muse ve fotos de la pantalla, pero un archivo de imagen era para él solo un
nombre. `file.view` le manda la imagen por el mismo camino que una captura
(`send_image` del SDK), así que el dueño la ve también en su chat.

| Parámetro | Qué es |
|---|---|
| `path` | Ruta absoluta de la imagen o del PDF |
| `page` | Página de un PDF (o cuadro de un TIFF o GIF), desde 1 |
| `area` | Un trozo, ampliado: `left`, `top`, `right`, `bottom` en tantos por ciento |
| `note` | Lo que Muse quiere mirar; vuelve con la imagen |
| `session_id` | El chat lateral al que debe llegar |

- **Es leer un archivo.** `permissions.SAME_AS` lo rige por `file.read`, y está
  en las listas `READS` de `own_files`, `vaults`, `exclusions` y `folder_lock`:
  lo cerrado para leer está cerrado para mirar. Una prueba recorre los cuatro
  módulos para que no se quede ninguno atrás. Los permisos por proyecto y las
  rutas de otros equipos valen igual, porque van por `path`.
- **La pregunta al dueño** dice «Muse quiere ver una imagen o un documento
  tuyo» y avisa de que la imagen sale hacia Muse y aparecerá en el chat.
  Aceptado un archivo, sus otras páginas y trozos no se vuelven a preguntar
  durante 10 minutos mientras siga siendo el mismo (`_goes_on` y
  `_continuation_key` en `approvals.py`); «no volver a preguntar» vale para
  leerlo de cualquier forma.
- **Si el archivo cambia mientras se dibuja, no se manda.** Con el texto basta
  con no devolver lo leído; una imagen enviada no se puede retirar, así que el
  ejecutor pregunta antes de mandarla (`still_accepted`, que el servicio ata a
  `Approver.read_still_good`).
- **Quién dibuja:** el motor lee el archivo (hasta 200 MB) y se lo pasa por la
  entrada estándar a `data/view_picture.ps1`, que usa `BitmapDecoder` y
  `Windows.Data.Pdf` de Windows y GDI+ para el JPEG. El script no recibe la
  ruta ni escribe en disco. Que sea un PDF lo dice la marca `%PDF-` del
  principio, no la extensión.
- **Lo que sale:** un JPEG de `MAX_SIDE` (2000) píxeles de lado como mucho y
  menos de 1,9 MB (Muse admite 2 MiB): si no cabe, baja la calidad y luego el
  tamaño. Va sobre blanco, girado como dice la foto, y sin sus metadatos,
  porque se dibuja de nuevo. Un PDF se dibuja directamente a ese tamaño, y con
  `area` a más detalle.
- **Lo que no abre:** PDF con contraseña, Word, Excel y los formatos para los
  que Windows no tenga códec (HEIC, si falta). El error se lo dice a Muse.
- **Registros:** medidas y bytes; ni la ruta, ni el nombre, ni la nota. En
  Actividad queda la ruta y la página, como con cualquier lectura.

### Leer un documento (`file.doc`, `doc_files.py`)

`file.text` solo sirve para texto. `file.doc` saca el texto de un .docx,
.xlsx, .pptx (y sus variantes con macros o de plantilla) o de un PDF.

| Parámetro | Qué es |
|---|---|
| `path` | Ruta absoluta del documento |
| `part` | Desde qué parte: página de PDF, diapositiva, hoja de Excel o trozo de Word, desde 1 |
| `row` | En Excel, desde qué fila de esa hoja |

- **Es leer un archivo:** mismo permiso (`permissions.SAME_AS`), mismas listas
  `READS`, misma pregunta al dueño («Muse quiere leer un documento tuyo») y
  misma continuación de 10 minutos para las partes siguientes del mismo
  archivo.
- **Word, Excel y PowerPoint** son un ZIP con XML dentro. Se abren con
  `zipfile` y `ElementTree`: no hace falta Office y nada de dentro se
  ejecuta. `_Package` pone topes (número de entradas, tamaño de cada parte) y
  rechaza los XML con `<!DOCTYPE` o `<!ENTITY`, los que no son UTF-8 y las
  relaciones que apuntan fuera del paquete o a internet.
- **Lo que sale:** de Word, los párrafos en orden, los títulos con `#`, las
  listas con `- `, las tablas con ` | ` y las notas y comentarios al final;
  de PowerPoint, cada diapositiva con sus tablas y sus notas; de Excel, cada
  hoja fila a fila con lo que se ve en la celda (las fechas como fecha, con
  los dos calendarios de Excel) y `next` para seguir en la fila siguiente.
  Las fórmulas no se recalculan: sale el último valor guardado.
- **El PDF** se dibuja página a página en memoria y se lee con el
  reconocimiento de texto de Windows (`data/read_pdf.ps1`, que recibe los
  bytes por la entrada estándar, nunca la ruta, y no escribe en disco). Cinco
  páginas por llamada. La respuesta lleva una nota que dice que es lectura
  óptica: puede fallar en una cifra, en una palabra suelta o en el orden de
  las columnas. Si hace falta precisión, `file.view` enseña la página.
- **Lo que no abre:** .doc, .xls y .ppt antiguos, documentos con contraseña,
  OpenDocument, y PDF en un PC sin idioma de reconocimiento instalado. El
  error se lo dice a Muse.
- **Si el archivo cambia mientras se lee, no se devuelve** (`still_accepted`,
  igual que en `file.view`).
- **Registros:** tipo, parte y número de caracteres; ni la ruta ni el texto.

### Cambiar un trozo de un archivo (`file.edit`)

Con `file.write` Muse tenía que reescribir el archivo entero para cambiar una
línea. `file.edit` (también en `text_files.py`) sustituye `old_text` por
`new_text` y deja el resto como estaba.

- `old_text` debe aparecer una sola vez; si aparece varias, el error dice en
  qué líneas, y `replace_all` las cambia todas. Si no aparece pero una línea
  coincide salvo por espacios o sangría, el error lo dice.
- `edits` lleva hasta 50 cambios que se aplican en orden: o todos o ninguno.
- Conserva la codificación (y su marca), los finales de línea (`\r\n` aunque
  Muse escriba `\n`) y los permisos del archivo. Se escribe en un temporal y
  se cambia de golpe (`os.replace`).
- Devuelve las líneas cambiadas con tres de contexto, numeradas, para que Muse
  compruebe sin volver a leer.
- **Permiso:** el de "Crear y modificar archivos". La ventana enseña el archivo
  y lo que cambia: lo que se quita (`-`) y lo que se pone (`+`). No se puede
  recordar: cada cambio se pregunta.
- No crea archivos (eso es `file.write`) ni toca binarios o archivos de más
  de 16 MB.

### Crear un archivo de texto (`file.create`)

`file.write` es del SDK: pide el contenido en base64 y, para comprobarlo, su
huella SHA-256. Muse no tiene forma de llamar al PC desde un programa de su
máquina: todo lo que manda lo escribe el propio modelo, y un modelo de lenguaje
no reproduce bien 18 KB de base64 a mano. En el primer uso real un carácter mal
copiado hizo que el PC rechazara el archivo (bien rechazado) y Muse tuvo que
escribirlo otra vez con PowerShell.

`file.create` (en `text_files.py`) recibe el texto tal cual:

- Sin base64 ni huella. Se guarda en UTF-8, con las líneas como llegan
  (`crlf` las pone al estilo de Windows, para `.bat` y `.cmd`). Hasta 2 MiB.
- No pisa un archivo que ya existe salvo con `overwrite`; entonces se guarda
  copia y la respuesta trae el `backup` para `file.restore`. Deshacer una
  creación quita el archivo.
- Crea las carpetas que falten.
- Usa el permiso de «crear y cambiar archivos». La ventana enseña el nombre,
  la carpeta, para qué lo quiere Muse y cómo empieza el archivo (12 líneas).
  En Actividad queda la ruta, nunca el contenido.

`file.write` queda para archivos binarios pequeños. Lo que hacen los modelos
de Muse en su máquina (imágenes, fotos, vídeos) no debe viajar por ahí: la
ayuda le dice que lo adjunte al chat o lo deje en un enlace para que el PC lo
descargue entero.

### Comprobar antes de decir «hecho»

La app no puede obligar a Muse a probar lo que hace, pero sí ponérselo delante
cuando importa:

- La respuesta de `file.create`, `file.edit` y del último trozo de
  `file.write` trae un campo `next`: no está terminado hasta mirarlo como lo
  verá el dueño, y hay que decir qué se comprobó y qué no.
- Las descripciones de esos comandos, que Muse tiene siempre a la vista, dicen
  lo mismo.
- El tema `checking` de `device.help` da la regla por tipo de trabajo (un
  documento o un currículum, una página, un programa, datos, una imagen, una
  instalación) y líneas probadas: el texto que pinta una página y sus errores
  de script con Edge sin ventana, validar un JSON, la sintaxis de un script de
  Python, Node o PowerShell sin ejecutarlo, y el tamaño de una imagen.

Es una instrucción, no un candado: en Actividad se ve si después de crear algo
hubo una comprobación.

### Si estás en el PC (`device.presence`)

Para que Muse elija cuándo y cómo avisar. La consulta no pregunta al dueño ni
ejecuta nada, y responde uno de cuatro estados:

- **Está** (`here`): alguien tocó el teclado o el ratón hace menos de 5 minutos.
- **Ocupado** (`busy`): hay algo a pantalla completa (un juego, una película,
  una presentación). Muse no debe abrir ventanas, quitar el foco ni usar el
  ratón: lo deja en el chat o espera. Windows también lo dice por la capa
  transparente de otro programa, así que se comprueba la ventana de delante.
- **Ausente** (`away`): 5 minutos o más sin tocar nada. Mejor el chat que una
  ventana en el PC.
- **Bloqueado** (`locked`): la sesión está bloqueada.

**Desde dónde escribes** (`writing_from.py`). El chat dentro de la app es la
web de Muse, y a Muse le llega como escrito «desde la web». El motor deduce si
fue en este PC: el mensaje lleva la marca de la web (`hatch-web`), la app
tenía el chat delante y alguien acababa de tocar el teclado o el ratón. No
mira la página ni el texto. Se lo dice a Muse en `device.presence`
(`writing_from`: `this_pc`, `web`, `muse_app` o `unknown`) y en la respuesta
de lo primero que pida después de cada mensaje (`owner_writes_from`). Si Muse
contesta sin usar el PC para nada, no se entera: un aparato no puede añadir
nada a un mensaje del dueño.

**Privacidad.** Dice si el dueño está, no con qué. Hay dos interruptores en la
página Vigilancia:

- "Decirle a Muse si estás en el PC": encendido de fábrica.
- "Decirle también qué programa tienes delante": **apagado** de fábrica. Aun
  encendido, solo da el nombre del programa; el título de la ventana (la
  página, el documento, con quién se habla) no sale nunca, y el registro de
  Actividad tampoco lo guarda.

Límite: quien deja a Muse ejecutar comandos sin preguntar ya le permite listar
ventanas por su cuenta; la consulta le dice que no lo haga para curiosear.

### El PC no se duerme mientras Muse trabaja (`awake.py`)

Windows se suspende por inactividad aunque haya una compilación en marcha, y
entonces Muse pierde el PC a medias. El motor le pide a Windows que no se
suspenda (`PowerCreateRequest`, la misma vía que usa un reproductor de vídeo):

- mientras un comando de Muse se ejecuta,
- durante 10 minutos después de su último comando, y
- mientras una de sus sesiones tiene algo corriendo, hasta 3 horas después de
  su último comando (un servidor que se quedó abierto no desvela el PC para
  siempre).

No se aplica sin enchufar y con menos del 25 % de batería. Solo evita la
suspensión por inactividad: la pantalla se apaga como siempre, y cerrar la tapa
o pulsar el botón de encendido suspende igual. Al cerrar la app se suelta.

El dueño lo apaga en Configuración › "Mantener el PC despierto mientras Muse
trabaja" (encendido de fábrica); la misma tarjeta dice cuándo está actuando.
Muse lo ve en `device.help`. Windows lo lista en `powercfg /requests`.

### Proyectos (`projects.py`)

Un agente de código se abre dentro de una carpeta y ahí lo encuentra todo.
Muse llega al PC «desde fuera»: el dueño tenía que darle la ruta en el chat
cada vez. La página **Proyectos** de la app guarda las carpetas de trabajo,
cada una con un nombre y una nota corta.

- **Abrir:** cada proyecto tiene un botón que abre su carpeta en el Explorador.
- **Muse las ve en su ayuda:** `device.help` lista nombre y ruta, y el tema
  `projects` añade la nota del dueño, el archivo de notas y el estado de git
  (rama y cuántos cambios hay sin confirmar).
- **Notas que crecen con el uso:** si la carpeta tiene `AGENTS.md` (o
  `CLAUDE.md`), Muse lo lee antes de empezar; lo que aprende (cómo se compila,
  cómo se prueba) lo apunta ahí con el permiso de archivos de siempre. El
  dueño puede leerlo y corregirlo.
- **La lista es del dueño:** Muse solo la lee. Quitar un proyecto lo saca de
  la lista y no toca la carpeta.
- **No encierra a Muse:** dice dónde están las cosas. Se guarda en
  `%LOCALAPPDATA%\MuseWindows\projects.json` (hasta 40).

Probado en la app con datos aparte: añadir con el selector de carpetas de
Windows, cambiar, cancelar, quitar, carpeta repetida y carpeta que ya no está.

#### Permisos por proyecto (`project_access.py`)

Al añadir o cambiar un proyecto, el dueño elige qué puede hacer Muse en esa
carpeta. Sin elegir nada, valen los permisos de siempre.

| Nivel | Leer | Cambiar archivos | Comandos |
|---|---|---|---|
| Como en el resto del PC | general | general | general |
| Preguntarme todo | pregunta | pregunta | pregunta |
| Leer y cambiar archivos sin preguntar | sí | sí | pregunta |
| Trabajar sin preguntar | sí | sí | sí |
| Solo leer | sí | no | no |
| No entrar | no | no | no |

- **Para cerrar, vale cualquier pista.** Un archivo cuenta como del proyecto se
  escriba como se escriba su ruta; un comando, si se ejecuta ahí, nombra la
  carpeta o llega a ella con una ruta relativa. Una búsqueda hecha desde más
  arriba no entra en los proyectos cerrados, y si dentro hay uno de
  «preguntarme todo», se pregunta.
- **Para abrir, hay que estar dentro de verdad.** La ruta se resuelve con sus
  enlaces. Un comando solo se ejecuta sin preguntar si su `cwd` está en la
  carpeta y en su texto no se ve nada de fuera: otra ruta, `..`, `~`, una
  variable, un comodín que encaja con algo de fuera, otro intérprete, `muse-session`, o un programa que actúa sobre el PC
  entero (`reg`, `winget`, `shutdown`...). En la duda vale el permiso general, y
  la ventana dice por qué se pregunta.
- **Lo que un nivel manda preguntar se pregunta siempre,** aunque antes se
  eligiera «No volver a preguntarme por esto mismo»: esas reglas no valen ahí, y
  la ventana no ofrece guardar otra. Vale para «Preguntarme todo» y para los
  comandos de «Leer y cambiar archivos sin preguntar». Hasta la 0.1.50 las reglas
  de antes ganaban. Lo único que no se repite es seguir leyendo por partes un
  archivo ya aceptado mientras siga siendo el mismo y no cambie (10 minutos; escribir por partes sí se pregunta cada vez), y
  cambiar un permiso o un nivel lo corta.
- **Seguir leyendo va ligado al archivo, no a su ruta.** Al aceptar se apunta qué
  archivo es, su tamaño y su fecha (`_file_mark`). Si otro ocupa su sitio, crece o se
  reescribe, la parte siguiente se pregunta y la ventana dice por qué; si cambia mientras
  se lee, lo leído no se entrega. Un registro que crece pregunta en cada parte. No se
  detecta un cambio que conserve tamaño y fecha, que exige ya un programa en el PC.
- **Lo que un nivel abre manda sobre la página Permisos,** también sobre un «No
  permitir» general: es una elección del dueño para esa carpeta. Lo dicen el
  cuadro del proyecto y un aviso en Permisos con los nombres de esos proyectos.
- **Proyecto dentro de otro:** manda el más interior que tenga un nivel puesto.
- **Lo que no cambia:** `system.admin` nunca se abre, y siguen el freno, la pausa
  y la protección de los archivos de la app.
- **Carpetas demasiado amplias** (un disco, la carpeta del usuario, Windows,
  Archivos de programa) no se pueden abrir sin preguntar; cerrarlas, sí.
- `projects.json` lleva sello, como los permisos: si cambia por fuera se repone y
  se avisa; si cambió con la app cerrada, los niveles que abren algo se pierden y
  los que cierran se quedan.

**Límites.** En los comandos de archivos la ruta se comprueba de verdad. De un
comando solo se lee el texto: un script del proyecto puede tocar cosas de fuera,
y con los comandos en «sin preguntar» en todo el PC, uno que esconda la ruta
puede llegar a un proyecto cerrado.

### Leer un texto entero y esperar una respuesta (`screen.read` con `full_text`)

La lista numerada sirve para pulsar, no para leer: recorta cada texto a 120 letras
y solo trae lo que está a la vista. Muse resumía, leía la respuesta anterior o
hacía una foto tras otra mientras bajaba por la página.

- **`full_text`** da el texto de la página o del documento, palabra por palabra y
  en orden, también lo que hay que bajar para ver, en una sola lectura. Lo saca
  del mismo sitio que la lista (UI Automation). De los campos de contraseña no
  sale nada.
- **`find`** hace que empiece en el último sitio donde aparece eso: con lo último
  que Muse escribió, lo que sigue es la respuesta nueva y no una anterior.
- **`wait`** (60 s como mucho) mira cada segundo y vuelve cuando el texto ha
  cambiado y lleva 4 s quieto, o a los 12 s si no cambia nada. Dice cuál de las
  dos fue, o si seguía cambiando. La pausa corta la espera.
- Un texto quieto no siempre ha terminado: si la otra parte se queda pensando más
  de 4 s a mitad, Muse recibe lo que haya y el aviso de mirar cómo acaba.
- Tras enviar algo con `screen.input`, el resultado le dice a Muse que es pronto
  para ver una respuesta y le da con qué decidir si esperarla: otra IA contesta al
  momento, una persona puede tardar y un foro no contesta en el acto. Lo decide
  Muse, que sabe dónde escribió. Antes daba su turno por terminado siempre.
- Lo que Muse dice por voz lo decide Muse: la app le da el texto y las
  instrucciones (tema `reading`), pero no puede obligarla a leerlo tal cual.

### Señalar algo en la pantalla (`screen.point`, `pointing.py`, `ScreenPointer.cs`)

«¿Dónde está el botón de guardar?»: Muse da el `element` de su última lectura
(o `x` e `y` de su última foto) y un texto corto, y la app dibuja un recuadro
alrededor con un letrero. No pulsa nada ni mueve el ratón.

- **Solo señala lo que sigue ahí**: la misma comprobación que antes de un clic.
  Mientras dura (10 s; de 2 a 30), el motor lo vuelve a mirar cada 0,7 s y quita
  la marca si la ventana se mueve, se cierra, se tapa o cambia en ese punto. Con
  `x` e `y` no se puede comparar el contenido: solo se vigila la ventana.
- **Permiso:** se apaga con «Ver la pantalla», pero no pregunta, porque a Muse no
  le cuenta nada nuevo y no cambia nada. Queda en Actividad. Si la ventana está
  detrás de otra, solo la trae al frente si puede usar ratón y teclado sin
  preguntar; si no, le dice a Muse que te lo pida.
- **El letrero empieza por el nombre de Muse** y el texto tiene 120 caracteres
  como mucho: nadie debe tomarlo por un aviso de Windows. No se dibuja sobre la
  ventana de esta app ni sobre los avisos de seguridad.
- Se hace clic a través de ella y no coge el foco. Sí sale en las capturas, al
  contrario que el borde. La pausa la quita.

### El borde mientras Muse usa la pantalla (`screen_use.py`, `ScreenBorder.cs`)

Mientras Muse ve la pantalla, lee una ventana o usa el ratón y el teclado, la app
rodea todas las pantallas con un borde verde, el color de la marca (Codex usa
azul y Claude, naranja). El motor avisa del primer comando que empieza y del
último que acaba; la app lo deja 6 segundos más para que no parpadee entre un
paso y otro, y lo quita al momento al pausar o si el motor se cierra.

- Respira despacio (un ciclo de 2,6 s, del 100 % al 40 %) con un resplandor
  hacia dentro, para que se note sin mirarlo. Si el dueño quitó las
  animaciones de Windows, se queda fijo.
- Son cuatro tiras por pantalla: el centro queda libre, se hace clic a través de
  ellas, no cogen el foco y no salen en la lista de ventanas.
- No salen en las capturas ni en las grabaciones (`WDA_EXCLUDEFROMCAPTURE`), así
  que tampoco en las fotos que recibe Muse.
- Solo lo encienden los comandos de pantalla. Un script que haga fotos o mueva el
  ratón desde `system.run` no.

### El cursor de Muse y la mascota (`muse_picture.py`, `MuseCursor.cs`, `DeskMascot.cs`)

**El cursor.** Cuando Muse va a actuar en un punto, el motor se lo dice antes a
la app (`desktop_input.shown` → evento `cursor`) y una flecha verde va hasta
allí; al pulsar se encoge como un muelle y salta un destello (`CursorArt.Press`
y `Burst`). Junto a la flecha va la mascota del Muse del
dueño, sin ningún texto. Con un control pulsado sin ratón (`element` y `do`)
va al centro del control, y el ratón del dueño no se mueve. Se hace clic a
través de él, no coge el foco, no sale en las capturas y se quita con el borde.

**El puntero de Windows** (`PointerVeil.cs`). Se dibuja siempre por encima de
cualquier ventana, así que no se puede tapar: se esconde, con la función de la
Lupa (`MagShowSystemCursor`), solo mientras está justo debajo del de Muse. Si el
dueño lo aparta más de 8 píxeles, vuelve. Al quitarse el de Muse se enseña y se
mueve un píxel de ida y vuelta, porque Windows no lo repinta hasta que se mueve;
nunca se le pone «donde estaba», que podría desviar un clic de Muse. Si la app
se cierra de golpe lo devuelve Windows; si se cuelga, un reloj aparte a los dos
segundos.

**La imagen.** Es la que Meta da a los aparatos: `GET /api/gadget/identity`,
servicio `gadget`, sobre la conexión ya abierta, con el permiso
`gadget.identity.read`. Se pide al conectar y cada hora; el motor la pasa a la
app (`muse_picture`) y después las animaciones que tenga
(`muse_clip`): `idle`, `working`, `waking`, `making_something`,
`waiting_for_subagents` y `milestone_level_up`. No se guarda en disco: los cuadros los saca
de la memoria el lector de vídeo de Windows (`VideoFrames.cs`, 15 por segundo).
Si ese Muse no la da
(401, 403 o 404) no se insiste, y queda la flecha sola. El fondo liso se
recorta desde los bordes (`CursorArt.Figure`).

**La mascota en el escritorio.** Configuración → "Mostrar la mascota en el
escritorio" (apagado de fábrica), en tres tamaños: 72, 112 y 168 píxeles a
escala 100 %. Sale solo con la ventana de la app cerrada o minimizada. Un clic
saca el chat rápido, dos abren la app, el botón derecho saca el menú del icono de junto al reloj, y se
arrastra; el sitio se guarda en `app-settings.json`, y si esa pantalla ya no
está, va entera a la más cercana. Se aparta mientras Muse usa la pantalla y con
algo a pantalla completa (`FullScreen.cs`: se miran las ventanas, porque Windows
también lo dice por la capa transparente de otro programa, que puede estar puesta
todo el día). Sin imagen de Muse, lleva el icono de la app. Es una
ventana de la app: Muse no puede pulsarla, y no sale en las capturas. Un punto
verde dice que Muse ha escrito y el dueño aún no lo ha visto.

**La mascota habla** (`MascotBubble.cs`, `BubbleArt.cs`). Con la mascota a la
vista y los avisos de mensajes encendidos, un mensaje nuevo sale de ella en un
globo de cómic, y el aviso de Windows va al centro de notificaciones sin saltar
(`SuppressPopup`). Como mucho cuatro renglones y 170 letras. Una barra se gasta
en 5 a 14 segundos, según lo largo que sea, y el globo se va solo; con el ratón
encima se para. Un clic saca el chat rápido y el botón derecho lo quita. Va con
la mascota si se arrastra, y se quita si ella se aparta o se abre el chat
rápido. Con «No molestar» no sale, y el aviso va como siempre. No coge el foco,
no sale en las capturas y es una ventana de la app: Muse no puede pulsarla.

**Qué animación toca** (`quick_chat.Doing`, `MascotMood.cs`). El evento
`agent.status` del chat dice qué hace Muse (`activity_code`), y con él eligen
los aparatos de Meta: `online` es reposo, y un código que no se conoce es
trabajar. `needs_approval` y `out_of_credits` también van en reposo. Si ese
Muse no tiene la animación del código, se usa `working`; si tampoco, `idle`.
Dos se ven una sola vez: `waking` al arrancar, y `milestone_level_up` al acabar
un trabajo de 30 segundos o más. Esto último es cosa nuestra: el SDK no dice
cuándo usarlas. Hasta que llega el primer estado, un mensaje nuevo del dueño
cuenta como `working`. En el registro queda el código, nunca la frase.

### El chat rápido (`quick_chat.py`, `QuickChatWindow.xaml`, `QuickTalk.cs`)

Un globo junto a la mascota (o abajo a la derecha, desde el menú del icono de
junto al reloj) para escribirle a Muse sin abrir la app.

- Lo que se manda sale con `send_chat` del SDK por la conexión de este PC, y
  acaba en el chat de siempre. Como lo manda la app, se sabe seguro que el
  dueño está en este PC, y `device.presence` lo dice (`writing_from`).
- Si Muse está a medias de algo, su servidor no se lo entrega hasta que acaba.
- La respuesta llega según se escribe (`muse_says`). Se guardan los últimos 30
  mensajes, en memoria; ni en disco ni en el registro.
- **Botones** (`chat_extras.py`). Las respuestas que Muse ofrece llegan en `widgets`,
  y en el texto queda una marca `[[hatch_widget:…]]` que se quita, también de los
  avisos. Salen dentro del mensaje y con el borde a rayas, como en el chat de Muse.
  Pulsar uno manda su texto.
- **Imágenes de Muse.** Llegan como `delta.presentation`: un archivo suelto en
  `data.file` (`kind: file`), y las que Muse crea, en la lista `data.images`
  (`kind: image`), de la que salen hasta ocho. Cada una trae una dirección
  `…://workspace/ruta`. Se bajan con `GET /fs/raw/workspace/ruta` por la conexión de
  siempre (documentado en el SDK), hasta 8 MB, y se quedan en memoria. De otros
  archivos se dice el nombre.
- **Enlaces.** Solo llega la dirección. **El PC no la visita por su cuenta**: alguien
  podría engañar a Muse para que metiera ahí datos del dueño, y visitarla ya sería
  mandarlos. «Ver vista previa» la visita una vez: solo https, nunca direcciones de la
  red de casa ni del PC (se comprueba la dirección y se conecta a esa misma), sin
  cookies y con topes de tamaño y tiempo.
- **Adjuntar** (botón, Ctrl+V o arrastrar). Una imagen por mensaje, con `send_image`.
  Se vuelve a guardar antes (`ChatPicture.cs`): cabe en los 2 MB del SDK y no viajan
  los datos de dentro de la foto, como el sitio donde se hizo. De los demás archivos,
  hasta cinco, viaja la ruta en el texto: Muse los lee en el PC si tiene permiso.
- **Un «sí» escrito ahí no aprueba nada.** Es un mensaje de un aparato, y Muse
  puede hacer que un aparato escriba en el chat. Por eso, durante los 10
  minutos siguientes a un mensaje del globo, los permisos salen en la ventana
  de la app aunque esté encendido responder desde el chat, y lo que esperaba
  un «sí» en el chat se olvida. Vuelven al chat cuando el dueño escribe desde
  otro sitio.
- Es una ventana de la app: Muse no puede pulsarla ni escribir en ella, y se
  quita mientras usa la pantalla.
- **Lo que el dueño escribe en otro sitio** (el móvil, el chat de la app) también
  sale (`quick_chat.OwnerLines`, evento `owner_said`): se toma del `message.user`
  del chat principal y se quita lo que el propio globo mandó, para no repetirlo.
- **Recortar la pantalla** (`QuickChatWindow.Snip`). Abre el recorte de Windows
  (`ms-screenclip:`), esconde el globo y espera una imagen nueva en el
  portapapeles (por su número de secuencia); la adjunta como cualquier imagen
  pegada y el globo vuelve. Si el recorte se cierra sin recortar, vuelve igual.
  La imagen se queda en el portapapeles: lo hace Windows, no la app.
- **Dictar** (`QuickChatWindow.Dictate`). Pone el foco en la caja y pulsa Win+H
  con `SendInput`. La voz la reconoce Windows, con el servicio de Microsoft que
  el dueño tenga configurado: la app ni graba ni manda audio.

### Llamada de voz (`voice_talk.py`, `QuickChatWindow.Call.cs`)

Hablar con Muse en directo, con la llamada de voz del SDK de Meta
(`musegadget.voice_call.VoiceCall`). Apagada de fábrica (`calls` en
`app-settings.json`); el botón de teléfono del chat rápido solo sale con ella
encendida.

- **Solo la abre el dueño.** La app manda `call_start` al motor; Muse no tiene
  ningún comando para llamar, alargar la llamada ni quitar un silencio.
- **Conexión aparte.** `voice_talk.connect` abre una `LinkSession` propia con
  `register_device=False` y sin comandos, como hace el SDK en su línea de
  órdenes: la conexión de siempre sigue siendo la única que recibe los
  comandos de Muse, con los permisos de siempre. Por eso Muse puede usar el PC
  mientras se habla.
- **Sonido.** `sounddevice` (PortAudio) abre el micrófono y los altavoces a
  24 kHz. Con altavoces la llamada es de un sentido cada vez (`half_duplex`):
  el micrófono se cierra mientras Muse habla. Con «Uso auriculares»
  (`call_headphones`) queda abierto.
- **Silencios.** `call_mute` cambia dos interruptores (`Switches`); la app
  manda solo el que se tocó (`EngineClient.MuteMic`/`MuteSound`), así que dos
  clics seguidos no se pisan. El del micrófono se aplica **al captar**
  (`Audio._capture_callback`): un trozo captado en silencio entra ya como
  ceros, y al silenciar se tira lo que esperaba en la cola y se reinicia el
  filtro de 48 kHz, para que nada captado en silencio salga al quitarlo
  (`mic_turn` cuenta los cambios y cubre el silencio que empieza y acaba entre
  dos trozos). Con el sonido silenciado se reproducen ceros. Cada llamada
  empieza sin silencios.
- **Silencio confirmado.** Cada `call_mute` lleva un número (`n`) y el motor
  lo devuelve en todos los estados (`mute_n`). `CallMicOff` es lo que el motor
  confirmó; lo pedido queda en camino (`MicWanted`, de donde parte el
  siguiente clic) y `MicShownOff` solo es cierto con el silencio confirmado y
  sin ningún «ábrelo» que haya salido y siga sin respuesta (`_micOpenSent`,
  `MicMayBeOpen`): esa duda no la quita el plazo, solo un estado con un
  `mute_n` igual o mayor que el de ese «ábrelo». Mientras dura, `MicChange`
  vale `unknown` («No se sabe si tu micrófono está abierto»), la señal va en
  ámbar y el siguiente clic silencia. Al vencer el plazo la app pregunta al
  motor (`call_state` → `Talk.tell`, que repite el estado). La cuenta parte
  de cero en cada llamada, en la app y en el motor, y un estado con un
  `mute_n` menor que otro ya recibido (`_muteSeen`) es viejo: de él solo se
  toma en qué anda la llamada. Un estado con un `mute_n` menor que el de la
  última petición no la da por atendida. Si la orden no sale (`Send` devuelve
  falso) o pasan 3 s sin respuesta (`MuteUnanswered`, con el reloj de
  `App.WatchMute`), `MicChange` vale `failed`: la barra dice que el micrófono
  sigue abierto y la señal se pone ámbar, no roja.
- **Cuándo acaba.** Al colgar (`call_stop`, también en el menú de la bandeja),
  tras 60 s sin que nadie hable (`IDLE_S`), a los 30 minutos (`MAX_S`), al
  desvincular y al cerrarse el motor. El micrófono se cierra siempre, también
  si la llamada falla.
- **Solo actuar (`quiet`, `act_only` y `act_key` en `app-settings.json`,
  apagado de fábrica).** La misma llamada con `call_start` `quiet: true`: el
  sonido de Muse se cambia por ceros de principio a fin (no se le puede
  devolver la voz), la llamada no es de un sentido cada vez (`half_duplex`
  apagado: como nada suena, Muse no se oye a sí mismo y el micrófono sigue
  abierto mientras «habla» o trabaja), aguanta 10 minutos sin que nadie hable
  (`QUIET_IDLE_S`) y nunca pide el vídeo. El estado `speaking` no se manda: la
  app solo dice «te escucha» o «está trabajando». Muse no sabe que no se le
  oye; en la prueba real siguió anunciando cada acción, pero la orden llegó al
  PC 1,3 s después de empezar a hablar, con la frase a medias, y una petición
  nueva dicha mientras trabajaba cortó su frase y llegó como orden unos 3 s
  después. Decirle por el chat que no hablara no cambió nada, así que la app no
  le manda ninguna consigna. El atajo (`HotKeys.Act`) abre el modo sin abrir
  el chat rápido, y lo cierra si ya está abierto; solo se registra con el modo
  encendido. Si no puede abrirlo (sin conexión), saca el chat rápido, que dice
  por qué. El texto del icono de la bandeja dice que el micrófono está abierto
  durante cualquier llamada.
- **La señal del micrófono (`MicArt.cs`, `MicPill.cs`).** En cualquier
  llamada, `App.ShowMic` calcula `MicArt.Of(CallState, CallMicOff)` (abriendo,
  escucha, trabaja, silenciado) y lo enseña en una ventana propia, `MicPill`,
  que tiene dos formas. Con la mascota a la vista es una insignia suelta
  (`MicArt.Dot`, un 20 % del lado de la mascota, entre 22 y 44 puntos) que
  `MicArt.Beside` coloca FUERA de ella, pegada a su esquina de abajo a la
  derecha, o a la izquierda si ahí no cabe en su pantalla; la sigue al
  arrastrarla y un clic manda `call_mute`. Sobre la mascota no se pinta nada:
  una primera versión con un aro y una insignia encima tapaba la figura y sus
  animaciones, y se quitó. Si la mascota no está a la vista, es una pastilla
  abajo a la derecha de la pantalla principal, con la insignia (silenciar),
  el texto (chat rápido) y una equis (`call_stop`). Con el chat rápido a la
  vista no sale ninguna de las dos: lo dice su barra. No salen en las
  capturas, como el resto de lo que la app pone encima. Un final con texto
  (`CallTexts.Ended`) lo dice el globo de la mascota, o un aviso de Windows,
  cuando el chat rápido no está a la vista. Si se cerró solo, el globo
  respeta «No molestar»; la señal del micrófono no lo respeta nunca. Un FALLO
  (`CallProblem` con algo: no pudo empezar o se cortó) se dice siempre: el
  globo sale aunque haya «No molestar»; sin mascota basta el aviso de Windows
  si saltaría (`Toasts.Pops`) y, si no («No molestar» o los avisos de la app
  apagados), `MicPill` enseña 12 s una pastilla ámbar, con el aviso guardado
  sin saltar para que no la tape (`MicSign.Failed`, que `MicArt.Of` nunca devuelve: no es
  un micrófono abierto); la equis la quita y un clic saca el chat rápido con
  el motivo (`QuickChatWindow.Tell`). Antes de esto, un atajo que no lograba
  abrir la llamada con «No molestar» puesto no dejaba nada a la vista.
- **Lo que la app sabe.** El evento `call` lleva el estado (`connecting`,
  `listening`, `speaking`, `working`, `ended`), los silencios y, al acabar, el
  motivo o el fallo (`unpaired`, `offline`, `microphone`, `no_audio`,
  `failed`). `engine.log` apunta cuánto duró y cuántas respuestas hubo, nunca
  lo que se dijo.
- **Lo que se dice sale en el chat rápido.** Muse lo transcribe y lo deja en el
  chat como `message.user` de este PC con `chat_context.device = "app-audio"`;
  `quick_chat.OwnerLines` lo pasa como `owner_said` con `spoken: true` cuando ya
  trae texto. Para los permisos por chat sigue siendo de este PC (`pc`), no del
  dueño en la app de Muse (`owner`): un «sí» hablado no aprueba nada.
- **Con vídeo (`call_video`, `LiveVideo.cs`, `LivePicture.cs`, `App.Live.cs`).**
  Con «Ver a Muse hablar» (`call_video` en `app-settings.json`, encendido de
  fábrica) y la mascota puesta, la app manda `call_start` con `video: true` y
  el motor hace la videollamada del SDK (`musegadget.video_call.VideoCall`):
  el mismo sonido, más el vídeo H.264 de la figura de Muse (448×768, 25
  imágenes por segundo, alrededor de 1 Mbit/s). No sube ninguna imagen. La
  señalización va por la conexión Noise; **el sonido y el vídeo van por SRTP
  directos al servidor de medios de Muse** (UDP, o TCP al mismo puerto).
  - `voice_talk.Picture` pasa cada trozo a la app como evento `call_video`
    (base64) desde un hilo propio, con una cola de 60: si la app no da abasto
    tira trozos y pide a Muse un cuadro entero (`needs_keyframe`).
  - La app los lee fuera del hilo de la interfaz, los abre con el
    decodificador H.264 de Windows (Media Foundation, en su hilo), recorta la
    figura del fondo blanco (`LivePicture.Figure`) y se la da a
    `DeskMascot.Live`. Solo se dibuja el último cuadro; nada se guarda.
  - Sin cuadros durante 1,5 s, o si el decodificador falla, la mascota vuelve
    a la animación de llamada; al llegar más, al vídeo.
  - La videollamada no avisa de sus estados como la de voz: «habla» sale del
    volumen del sonido que llega (`LOUD`) y «trabaja» del estado del chat
    (`quick_chat.Doing.working`).
  - Opus: el SDK lo pide para el sonido de la videollamada y lo busca en el
    sistema. `tools/get_opus.py` baja el paquete `discord.py` 2.7.1 de PyPI,
    comprueba su huella y la del archivo, y deja solo `opus.dll` (libopus
    1.3.1, 64 bits) en `engine/musewin/bin/`; `build.ps1` lo ejecuta y el
    instalador lo lleva. `voice_talk.opus_ready` carga esa y ninguna otra.
  - Si falta Opus, o la videollamada no arranca, se hace la llamada de voz de
    siempre. Si se corta el camino de medios (`media_lost`), la llamada acaba
    con el aviso de conexión.
- **La mascota.** `muse_picture` pide además las animaciones `connecting` y
  `call_idle` (`avatar.call_idle_videos`). `MascotMood.Call` las elige: la de
  conectar, la de trabajar mientras Muse hace algo y la de llamada el resto del
  tiempo; un Muse que no las tenga sigue con las de siempre. Con vídeo, la
  figura en directo va por encima de ellas mientras llegan cuadros.

### Atajos de teclado (`HotKeys.cs`, `TrayIcon.cs`)

Tres atajos que valen desde cualquier programa, elegidos en Configuración de una
lista corta de combinaciones con dos teclas de control: abrir el chat rápido
(`quick_key`, de fábrica `ctrl+alt+m`), recortar la pantalla (`snip_key`) y dictar
(`voice_key`), estos dos apagados. Se guardan en `app-settings.json`.

- Se registran con `RegisterHotKey` en la ventana oculta del icono de la bandeja,
  que recibe `WM_HOTKEY`. Si otro programa ya tiene la combinación, o está
  elegida dos veces, Configuración lo dice.
- El del chat lo abre y lo cierra; con la app delante abre el chat entero. El
  recorte y el dictado van siempre al globo.
- Muse podría pulsar un atajo con el teclado, pero lo que abre es una ventana de
  la app, y en ella no puede escribir ni pulsar.

### Rutinas (`Routines.cs`, `RoutinesView.xaml`)

Encargos del dueño guardados con nombre: hasta 30, de 4000 caracteres, con una
hora «HH:mm» opcional. La página las lista en una fila cada una (nombre, cuándo sale
y si la última no llegó); el texto y los pasos se ven al tocarla. Las que cambiaron
por fuera van primero y siempre abiertas.

- Están en `routines.json`, en la carpeta de datos de la app. Los comandos de
  archivos de Muse rechazan esa carpeta y un comando que la nombre se pregunta
  siempre (`own_files.py`), para que no se deje encargos a sí mismo. El motor no
  guarda ninguna: las de pasos se las pide a la app (más abajo).
- Mandar una es escribir su texto en el chat con `chat_send`, igual que desde el
  chat rápido. Los permisos de lo que Muse haga después son los de siempre.
- La que sale sola a su hora va con `auto`: el dueño puede no estar, así que ni
  se le dice a Muse que escribe desde este PC ni se llevan los permisos a la
  ventana del PC. La que se manda con «Mandar ahora» cuenta como escrita aquí.
- Con hora, un reloj de la app mira cada 30 segundos; la manda si ya es su hora,
  no han pasado 10 minutos y hoy no se ha mandado (`last_run`). Sin conexión no
  cuenta como mandada y se reintenta dentro de esos 10 minutos. Con la app
  cerrada, ese día se salta.
- **Una vez, y se sabe cómo acabó** (`Routines.Run`, `Confirm`). Antes de
  mandarla se guarda `last_run` con `state: "pending"`; si el archivo no se deja
  escribir, la que sale sola no sale (se mandaría cada 30 segundos) y a mano sí,
  porque el dueño está delante. Además la app recuerda en memoria qué mandó hoy:
  aunque el archivo diga otra cosa, no la repite sola. El motor contesta a cada
  `chat_send` con `chat_sent`, y con eso queda `sent` o `failed`. Una que se
  queda en `pending` (la app se cerró antes de saberlo) o en `failed` se enseña
  así en la lista y no se repite sola: mandar dos veces lo mismo es peor que
  decirle al dueño que mire el chat.
- **El sello** (`Routines.Print`, `RoutineSeal.cs`). `routines.seal` guarda,
  cifrado con la protección de datos de Windows para esta cuenta (`CryptProtectData`,
  con una sal propia), la huella SHA-256 de cada rutina: identificador, nombre,
  hora y texto. `last_run` y `state` no entran. Al leer, la que no coincide con
  su huella sale con `Strange`: no le toca salir sola (`Due`), `Run` la rechaza
  también a mano, y la página la enseña entera con «Es mía» (`Accept`) en vez de
  «Mandar ahora». Guardar desde la app sella lo que el dueño conoce; cambiar
  una en su cuadro la da por suya. La app avisa con una notificación una vez
  por cada lista distinta de extrañas.
- **La primera vez y el sello que falta.** `Begin`, al arrancar, sella lo que
  haya (también si no hay ninguna) y deja una marca en
  `HKCU\Software\ZendrhaxLink` (`RoutinesSealed`). Desde entonces, si el
  archivo del sello falta o no se deja leer, todas son extrañas: no vuelve a
  ser «la primera vez». Una copia de prueba (`MUSEWIN_DATA_DIR`) no usa la
  marca. El desinstalador la quita. Si ese primer sello no se puede guardar
  (`Unsealed`), las rutinas se ven y se pueden mandar a mano, pero `Due` no da
  ninguna: no salen solas. La app avisa una vez y reintenta `Begin` cada medio
  minuto.
- **Guardar sin perder la anterior** (`Save`). Son dos archivos y cualquiera
  de las dos escrituras puede fallar. Va en tres pasos: un sello que vale
  para lo de antes y para lo nuevo (dos huellas por rutina, separadas por
  «|»), la lista, y el sello solo con lo nuevo. Se corte donde se corte, lo
  que hay en el archivo es una versión del dueño que el sello reconoce.
  El sello intermedio (`SealBoth`) conserva, de las huellas que ya tenía, la
  de lo que hay en el archivo en ese momento (todas, si no se pudo leer) y
  añade la nueva: repetir un guardado que falló no deja sin huella a la
  versión en disco, ni acumula las de los intentos.
- **El archivo, entero o nada** (`WriteWhole`, `ReadWhole`). La lista se
  escribe en `routines.json.tmp`, se relee para comprobar que quedó entera y
  ocupa el sitio del archivo de una vez (`File.Replace`), con la versión
  anterior en `routines.json.bak`. Al leer, un archivo que está pero no es una
  lista entera se cambia por esa copia; uno vacío (`[]`) no es un archivo
  roto, y uno que no se deja leer no se cambia por la copia, que puede ser
  más vieja. Lo recuperado de la copia puede salir como extraño si el sello
  ya no lo reconoce: el dueño lo revisa.
- **Respuestas tardías** (`Confirm`). De cada rutina se recuerda el número de
  su último envío; la respuesta de uno anterior no cambia su estado.
- **Con Muse en pausa.** El reloj de la app no manda ninguna: las que tocaban
  se apuntan en memoria (`Hold`), con la huella de la versión a la que le
  tocó, y `Freed` las da al reanudar si sigue siendo ese día y la rutina es
  la misma. Una que el dueño cambió o quitó en la pausa deja de estar
  retenida, y la versión nueva espera a su hora. Si la app se cierra entre medias, se pierden. El motor rechaza
  además un `chat_send` con `auto` en pausa (`problem: paused`). «Mandar
  ahora» es del dueño y sale también en pausa.
- **Lo que no cierra.** Otro programa que corra con la cuenta del dueño puede
  pedirle a Windows que descifre y vuelva a cifrar el sello. Evita que baste
  con escribir un JSON para dejarle un encargo a Muse. A Muse la carpeta ya se
  le cierra por otro lado (`own_files`, y el modo aislado).

### Rutinas de pasos (`step_routines.py`, `RoutineSteps.cs`, `App.Routines.cs`)

Una rutina puede llevar `steps`: hasta 12 órdenes que el PC ejecuta seguidas
cuando Muse la lanza por su nombre.

| Comando | Qué hace |
|---|---|
| `routine.list` | Las rutinas de pasos del dueño: nombre y pasos |
| `routine.run` | Lanza una por su nombre. Devuelve cómo fue cada paso y lo que devolvió cada uno |
| `routine.save` | Propone una al dueño. No guarda nada: devuelve `saved` según lo que él conteste |

Los tres se rigen por el interruptor `routine.run` (encendido o apagado; viene
encendido).

- **Dónde viven.** En `routines.json`, en la app, como cualquier rutina: el
  motor no guarda nada. Para listar o lanzar, el motor pregunta a la app
  (`routines_wanted` → `routines`, con un número) y espera 10 s
  (`step_routines.Desk`). La app solo da las del dueño, selladas y con pasos
  (`Routines.Offered`); sin el primer sello, ninguna.
- **Un paso** es `{"command", "params"}`, con los parámetros que ese comando
  lleva suelto. Valen `system.run`, `screen.input`, `screen.read`,
  `screen.windows`, `screen.arrange`, `clipboard.write`, `pc.volume` y
  `pc.brightness`. Un paso `screen.input` tiene que decir su `window` y
  señalar por `name`: ni píxeles, ni números de elemento, ni arrastres, ni
  acciones directas, que pertenecen a una lectura. `task` y `timeout_ms` no
  van. Todo escrito, 8000 bytes como mucho. Se comprueba al proponer
  (`checked`) y otra vez al lanzar, sobre lo que la app devuelve.
- **Lanzar no da permisos** (`WindowsService._routine`). Cada paso vuelve a
  entrar por `_run_command`, el camino de cualquier comando de Muse: pausa,
  sesión bloqueada, permiso, pregunta en el PC o en el chat, frenos, apps
  excluidas, carpetas cerradas, y su línea en Actividad. Al primer paso que
  no acaba bien, la rutina se para y Muse recibe `completed: false`,
  `stopped_at`, el error de ese paso y el paso entero (`failed_step`), para
  seguir a mano desde ahí; lo hecho no se deshace. Lo que devolvió cada paso
  va en `steps[n].result` (`fitted`): enteros los que leen (`screen.read`,
  `screen.windows`, `system.run`) y el último; de un paso que solo actúa,
  1500 letras. Entre todos, 80 000 letras (`MAX_RESULT_CHARS`): lo que cabe
  va entero y lo que no se reparte a partes iguales, con sus textos largos
  cortados y la marca `cut`. En Actividad la rutina deja cómo fue, sin
  repetir lo que leyó cada paso, que ya tiene su línea. Una rutina
  dura 240 s como mucho (cada paso recibe el tiempo que queda) y solo corre
  una a la vez.
- **Apagar `routine.run` corta la que está en marcha**, la lance Muse o el PC.
  Al empezar se apunta cuántas veces se ha retirado ese permiso
  (`Permissions.tightened`), y se compara antes de cada paso y tras esperar el
  «sí» de un paso (`withdrawn`): si cambió, no se hace ninguno más, aunque el
  dueño las haya vuelto a encender. El paso que ya se estaba ejecutando acaba.
  Muse recibe `steps_done` y que no siga a mano sin preguntar; en Actividad
  queda cuántos se hicieron. Hasta la 0.1.140 los pasos restantes corrían.
- **Proponer** (`routine.save`). El motor comprueba los pasos y manda
  `routine_proposed`; la app (`App.ProposeRoutine`) abre su ventana en
  Rutinas con un cuadro que enseña cada paso con palabras
  (`RoutineSteps.Describe`): lo que la frase no sabe contar sale tal cual
  está escrito, para que nada de un paso quede sin ver. El botón por defecto
  es «No guardar». Se cierra solo a los 110 s (el motor espera 120). Con la
  app en pausa, otra propuesta abierta u otro cuadro abierto, se rechaza sin
  enseñar nada. Si el dueño acepta, `Routines.Keep` la guarda: nueva, o como
  los pasos de la que ya se llama así (su texto y su hora no cambian). Una
  extraña con ese nombre no recibe pasos.
- **El sello cubre los pasos.** Los pasos se guardan escritos de una sola
  forma (`RoutineSteps.Canon`) y entran en la huella (`Routines.Print`): la
  de una rutina sin pasos es la de siempre, así que las de antes siguen
  selladas. Un paso cambiado por fuera, o unos pasos que no valgan, vuelven
  la rutina extraña: no se ofrece a Muse.
- **Lo que queda escrito.** En el registro del motor, cuántos pasos y en cuál
  se paró. En Actividad, el nombre de la rutina y cuántos pasos; lo que
  escriben los pasos no. Cada paso deja además su línea de siempre.
- **Lo que no cierra.** Un comando dentro de un paso es tan opaco como
  cualquier comando: el dueño lee su texto al guardarla, y con «Ejecutar
  comandos» en «Permitir» corre sin más pregunta, igual que suelto. Las
  rutinas no esperan «a que algo cambie» más allá de `wait_for` (30 s por
  espera, 60 por paso de pantalla).
- **Probado con un Muse de verdad, una vez** (20 de diciembre de 2026, PC del
  autor): Muse propuso una rutina de 8 pasos de pantalla, el dueño la guardó
  y corrió entera en 8,0 s. Su primera propuesta la rechazó `checked` y la
  corrigió sola. Un lanzamiento un segundo después de pulsar «Guardar» se
  paró en el paso 1 porque el ratón del dueño aún se movía (`stopped by the
  owner`); el siguiente corrió entero.
- **Lanzarse sola** (`WindowsService.run_alone`, `Routine.Alone`). Un encargo
  de `muse-watch` puede llevar `-Routine '<nombre>'` (se guarda en el encargo
  como `routine`). Cuando ocurre, `watch_pc` llama una vez a `run_alone`
  antes de mandar el aviso, y apunta cómo fue en el propio encargo
  (`notice.routine`, `Watcher.ran`): si el aviso no sale a la primera, la
  rutina no se repite. `run_alone` pide las rutinas a la app y solo corre la
  que llega con `alone: true`; la marca la pone el dueño en el cuadro de
  cambiar la rutina, entra en la huella (`Routines.Print`: marcarla o
  desmarcarla por fuera la vuelve extraña) y `Routines.Keep` la quita cuando
  se aceptan pasos nuevos. Antes de correr mira la pausa, el interruptor
  `routine.run`, el tope (`MAX_ALONE_PER_HOUR`, 6 completadas o paradas por
  hora) y que no haya otra en marcha; después cada paso pasa por
  `_run_command` como siempre, así que una pregunta de permiso sale igual y
  sin respuesta el paso se niega. Lo que devolvió se guarda una hora en
  memoria (`_alone_kept`, solo la última) y Muse lo pide con `routine.run`,
  `name` y `last: true`, que no corre nada. El aviso que sale al chat
  (`notices.with_routine`) añade una línea para el dueño y, dentro del
  bloque para Muse, qué hacer: no relanzarla, pedir `last`, o que no se
  lanzó y por qué (`not_allowed`, `off`, `limit`, `busy`, `refused`). El
  nombre y el error pasan por `clean`: no pueden cerrar el bloque. En
  Actividad queda `routine.run` con «nombre · alone»; en la página
  Vigilancia, el encargo dice qué rutina lanzaría. Límite: el cuándo lo decide Muse, y
  un paso de comando no se para porque el dueño esté usando el PC.
- **Sin probar:** con comandos dentro, con preguntas de permiso en medio, y
  que Muse siga a mano tras un paso que falla. Que vuelvan todas las
  lecturas se vio una vez con un Muse de verdad (cuatro lecturas, enteras).
  El desplazar hasta un texto (`until`) y el lanzarse sola por un aviso solo
  se han probado con dobles: no con un Muse, una lista ni un aviso de verdad,
  donde cada programa carga a su manera. Lo demás, con dobles de Muse,
  de la app y de la pantalla, y la ventana de la propuesta en una copia de
  la app con un motor simulado.

### El portapapeles, los mandos del PC y las ventanas (`clipboard.py`, `pc_controls.py`, `window_arrange.py`)

| Comando | Permiso | Qué hace |
|---|---|---|
| `clipboard.read` | `pc.clipboard` | El texto copiado (hasta 100 000 caracteres) o las rutas de los archivos copiados (hasta 50). De una imagen solo dice que la hay |
| `clipboard.write` | `pc.clipboard` | Deja un texto listo para pegar. La ventana de permiso enseña el texto |
| `pc.volume` | `pc.controls` | Ver o cambiar el volumen (0 a 100) y silenciar |
| `pc.brightness` | `pc.controls` | Ver o cambiar el brillo, de todas las pantallas o de una. Portátiles (WMI) y monitores que lo aceptan por el cable (DDC/CI) |
| `pc.lock` | `pc.controls` | Bloquear la sesión, como Win+L |
| `pc.power` | `pc.power` | Suspender, apagar o reiniciar, ahora o en unos minutos, o anular un apagado en marcha |
| `screen.windows` | como `screen.capture` | La lista de ventanas: programa, título, pantalla y estado |
| `screen.arrange` | como `screen.input` | Traer delante, minimizar, maximizar, restaurar, cerrar, poner en una mitad o pasar a otra pantalla |

- `pc.clipboard` y `pc.controls` vienen en «Preguntar». `pc.power` viene apagado y
  solo tiene «Bloquear» y «Preguntar»: nunca va sin preguntar.
- **Lo que no se lee del portapapeles:** lo que copió un gestor de contraseñas o
  una app excluida, y lo marcado como privado por quien lo copió
  (`ExcludeClipboardContentFromMonitorProcessing`, `Clipboard Viewer Ignore`, o
  `CanIncludeInClipboardHistory` / `CanUploadToCloudClipboard` a cero). Una sola
  regla, `clipboard._private`, para leerlo (`read`) y para enseñar en el permiso
  qué se pegaría (`peek`). Se decide con el portapapeles ya abierto, junto con el
  contenido: entre mirar quién lo puso y leerlo nadie lo cambia. Una marca que
  no se deja leer, o más corta de lo debido, cuenta como privada.
- **Las llamadas a Windows van tipadas y por un solo sitio** (`clipboard._api`):
  sin tipos, `GlobalLock` devuelve el puntero cortado a 32 bits y leer ahí tumba
  el motor. Para escribir se abre el portapapeles con una ventana dueña de solo
  mensajes: abierto sin dueña, `EmptyClipboard` lo deja sin dueño y Windows
  puede rechazar `SetClipboardData`. Si vaciar o poner falla, se dice que no.
  `tests/test_clipboard_native.py` lo prueba con Windows de verdad en una
  estación de ventanas aparte, que tiene su propio portapapeles: el del dueño
  no se toca.
- El texto del portapapeles no se escribe en el registro ni en Actividad: solo
  cuántos caracteres eran.
- **Ventanas.** Se eligen por título o programa. Valen las mismas defensas que
  para el ratón y el teclado (`desktop_input._guard`): no se tocan las ventanas
  de la app, las de apps excluidas o gestores de contraseñas, las de seguridad
  ni las de un programa con más privilegios. Cerrar es mandar `WM_CLOSE`: el
  programa puede preguntar si se guarda.

### Carpetas cerradas a Muse (`folder_lock.py`)

En Permisos → Carpetas cerradas. Tres cosas, todas apagadas de fábrica y que solo
cambia el dueño desde la app:

- `lock.personal`: Escritorio, Documentos, Descargas, Imágenes, Vídeos, Música y
  OneDrive, estén donde estén (carpetas conocidas de Windows).
- `lock.system`: Windows, Archivos de programa, ProgramData y los perfiles de los
  demás usuarios.
- `folder.<ruta>`: las carpetas que el dueño elige, hasta 60. No se acepta una
  que contenga lo que la app necesita para funcionar (la unidad entera, la
  carpeta del usuario, la de la app o la de sus datos).

Qué cubre:

| Vía | Cómo |
|---|---|
| `file.*` | La ruta ya resuelta (enlaces y nombres cortos incluidos) se compara con las carpetas cerradas. Exacto |
| Búsquedas (`file.glob`, `file.grep`) | No entran en una carpeta cerrada aunque se busque desde más arriba |
| `system.run`, `system.admin` | Se rechaza si la carpeta de trabajo, el texto del comando o un acceso directo la nombran: ruta completa, `%VARIABLE%`, `$env:`, `~`, nombre suelto desde la carpeta de trabajo, o las formas de pedirle la carpeta a Windows (`GetFolderPath`, `shell:`) |
| MCP | Se rechaza la llamada cuyos argumentos la nombran |
| Pantalla | Una ventana del Explorador que enseña una carpeta cerrada cuenta como app excluida: no se lee, no se fotografía y no se usa |
| `clipboard.write`, texto que Muse teclea | Se rechaza si nombra la carpeta |

**Lo que no es.** Por sí solo no es una barrera de Windows: en comandos, MCP y
pantalla frena, no garantiza, y así lo dice la app. La barrera es el modo
aislado, que el dueño enciende aparte.

### El modo aislado (`isolation.py`, `isolated_launch.py`)

Interruptor `lock.isolated` (Permisos → Modo aislado, pestaña propia), apagado
de fábrica y solo del dueño. No usa otra cuenta de Windows ni pide
administrador.

**Dos piezas que solo aguantan juntas.** Un token restringido con una regla de
denegación en la carpeta, solo, no aguanta: con el nivel Medio el propio comando
quita la regla, o le pide el archivo al Explorador, a una tarea programada o a
WMI. Los niveles de integridad sí: un proceso de nivel Bajo no puede subirse el
nivel, ni cambiar los permisos o la marca de un objeto de nivel Medio, ni pedirle
nada a los servicios del dueño. Por debajo del nivel Bajo (se probó) PowerShell,
Python y git no arrancan. El modo aislado usa el nivel Bajo para todo y, encima,
el token restringido para lo que la marca no puede cerrar: las apps excluidas.

**Cómo se lanza.** `system.run` pasa por `isolation.wrap`: el motor lanza
`python -I -S isolated_launch.py <programa…>`, que restringe su token a sus
mismos grupos más uno propio (`BARRIER`), lo baja a
`S-1-16-4096`, crea el proceso suspendido con `CreateProcessAsUserW`, lo mete en
un trabajo (job) con `JOB_OBJECT_UILIMIT_READCLIPBOARD | HANDLES` y lo reanuda.
Si un paso falla, el programa no se ejecuta (sale con 125). Los hijos heredan
nivel y trabajo: las terminales de `muse-session` nacen aisladas porque las abre
un comando aislado. Los servidores MCP de programa pasan por el mismo sitio
(`mcp_servers.launch`). Lo interno del motor (leer una página, el OCR) no.

**Las marcas.** `isolation.sync` las deja como piden los permisos y los
proyectos, y guarda en `isolation.json` cuáles puso y qué había antes:

| Carpeta | Marca | Efecto para un proceso aislado |
|---|---|---|
| Las personales (`lock.personal`), las elegidas (`folder.*`), los proyectos cerrados | `S:(ML;OICI;NRNWNX;;;ME)` | Ni leer, ni escribir, ni ejecutar |
| La carpeta de datos de la app | La misma | El token, los permisos y la actividad, cerrados |
| Proyectos en general, preguntar, editar o libre; `sessions\` y `watches\` de los datos | `S:(ML;OICI;NW;;;LW)` | Puede escribir |
| `WebView2\` de los datos | `S:(ML;OICI;NW;;;ME)` | Como sin marca: el navegador del chat usa procesos de nivel Bajo |

**La barrera de las apps excluidas.** Sus carpetas no pueden llevar la marca
de cerrado: Chromium, WebView2 y las apps de la Tienda tienen procesos propios
de nivel Bajo y dejarían de funcionar. Llevan un permiso que niega todo a
`BARRIER`, el SID de servicio de un servicio que no existe
(`S-1-5-80-425295839-…`). `CreateRestrictedToken` pone ese SID en la lista de
«SID restringidos» del token de lo que lanza Muse, junto a todos los grupos que
el token ya tenía: Windows comprueba cada acceso otra vez contra esa lista, y lo
único que cambia es lo que niegue algo a `BARRIER`. Ni el dueño ni los procesos
de nivel Bajo de otras apps lo llevan. `isolation.bar` lo pone
(`SetEntriesInAclW` + `SetNamedSecurityInfoW`, que lo reparte hacia dentro) en
las carpetas de `exclusions.folders` (las apps de `block.*`) y de
`vaults.folders` (los gestores, mientras `system.vaults` no esté quitado), y
recorre la carpeta para ponérselo también a lo que tenga permisos propios y no
herede: sin eso, ese archivo se abría por su ruta. Donde Windows no deja
porque es donde está instalado el programa (Archivos de programa, Windows: no
es del dueño ni están ahí sus datos) no se pone y no cuenta como fallo. En una
carpeta de datos sí cuenta: va a `failed` y la app la nombra. Si la carpeta la
recibe y falla algo de dentro, lo puesto se queda (y apuntado, para quitarlo),
pero no cuenta como cerrada ni se da por repasada.
`unbar` lo quita reescribiendo los permisos sin esa regla. Precio del token
restringido: `schannel` no le da credenciales (`SEC_E_NO_CREDENTIALS`), así que
`curl.exe`, `Invoke-WebRequest` y `HttpClient` fallan; a git se le pone
`http.sslBackend=openssl` por el entorno, y node, npm y Python traen su TLS.

Windows hereda la marca hacia dentro. Un archivo *movido* dentro desde la misma
unidad conserva la suya: un vigilante por carpeta (`ReadDirectoryChangesW`) se la
pone al llegar. Repasar una carpeta la recorre entera, así que se hace una vez
por arranque del motor y al cerrarla; `sync` se llama al arrancar, al cambiar
`lock.isolated`, `lock.personal`, `system.vaults`, una carpeta o una app excluida, y al cambiar los proyectos. Al encender se cierran las terminales abiertas y se
relanzan los servidores MCP de programa: nacieron sin aislar. Al apagar o al
desinstalar (`python -m musewin unseal`) se quitan y vuelve la marca que hubiera.

**Donde el dueño solo tiene «Modificar»** (`set_label`, `_label_as_owner`).
Cambiar la marca pide a Windows el derecho `WRITE_OWNER`. «Control total» lo
trae; «Modificar» no, y ser el dueño de la carpeta tampoco (el dueño solo recibe
leer y cambiar los permisos). En el perfil el usuario tiene control total, pero
en una carpeta creada en otra unidad (`D:\`) hereda «Modificar» de «Usuarios
autentificados» y `SetNamedSecurityInfoW` contesta 5 (se comprobó: abrir la
carpeta con `WRITE_DAC` vale, con `WRITE_OWNER` no). Ahí la app, cuando el
intento directo da 5, se da ese derecho a sí misma con una regla heredable,
pone la marca y deja los permisos exactamente como estaban; lo puede hacer
porque cambiar los permisos de lo suyo es derecho de cualquier dueño, sin
administrador. Windows, al cambiar permisos, recalcula los heredados de esa
carpeta, como cuando se editan desde el Explorador. Lo que no es del usuario no
se puede marcar sin administrador: una carpeta que creó otra cuenta o un
programa abierto como administrador (su dueño es el grupo Administradores) va a
`failed`. Son cuatro recorridos la primera vez (dar el derecho, marcar, devolver
los permisos, comprobar); en los arranques siguientes, si la marca ya está y
llegó a todo, basta el de comprobar.

**Se comprueba que la marca llegó a todo** (`_reached`). Si dentro de una
carpeta hay algo cuya marca el usuario no puede cambiar (no es suyo, o tiene
permisos propios que no lo dejan), Windows marca la carpeta, se salta ese
archivo y contesta que todo fue bien (se comprobó). Por eso `set_label`, tenga
el usuario control total o no, recorre después la carpeta leyendo la marca de
cada cosa (`GetFileSecurityW`, unas 20 000 por segundo; marcar lleva algo más
del doble) y solo devuelve 0 si todo lleva la de la carpeta. Si no, la carpeta
va a `failed` y no cuenta como cerrada; lo puesto se queda, y apuntado. No
cuenta lo que lleva una marca propia (otra carpeta marcada, que tiene su
repaso) ni un enlace a otra carpeta: Windows no reparte la marca a través de
él (se comprobó). El dueño lo arregla dándose «Control total» en lo que falle
(Propiedades → Seguridad), que pide administrador si no es suyo.

**Cuando dos reglas caen en la misma carpeta** (`_zones`). Una exclusión gana a
un proyecto abierto: un proyecto que sea la carpeta de una app excluida, o esté
dentro, no se abre. Una app excluida dentro de un proyecto abierto lleva su
barrera igual. Un proyecto de solo lectura dentro de uno abierto lleva la marca
de «sin marca» para no heredar el «se puede escribir». `outside` decide por la
carpeta marcada más cercana, así que nada de eso cuenta como zona de escritura.
Un proyecto cerrado demasiado amplio (el perfil, un disco, lo que lleve dentro
lo que la app o Windows necesitan: `folder_lock.too_wide`) no se cierra con
Windows; va a `wide` y la app lo dice.

**La lista de lo marcado** (`isolation.json`). Nada se marca sin estar antes en
la lista guardada: si no se puede guardar, esa carpeta no se toca y va a
`failed`. Nada sale de la lista sin haberse desmarcado: si Windows no deja
quitar una marca (o la unidad no está conectada) se queda apuntada, va a `left`
y se reintenta en cada repaso; `clear` tampoco la olvida. Una lista dañada se
guarda aparte (`isolation.damaged`) y se rehace mirando qué carpetas, de las que
llevarían marca con los ajustes de ahora, la llevan de verdad. Una que no se
deja leer no se pisa: no se toca nada, y nada se lanza aislado hasta poder
leerla. La marca que una carpeta tenía antes se guarda para devolverla, salvo
que sea justo la que se va a poner: eso es lo que queda de una lista perdida.

**Nada sale antes de que las marcas estén** (`asked`, `settle`, `wait_ready`).
Cada cambio de permisos o de proyectos pide turno (`asked`) en el mismo momento,
antes de lanzar el hilo que repasa. `settle` lee los permisos y los proyectos
ya dentro de su turno, así que dos cambios seguidos nunca dejan puesto lo del
primero, y al terminar dice hasta qué turno llegó. `system.run` y el arranque de
un servidor MCP esperan con `wait_ready` (hasta 20 s) a que no quede ningún
turno pendiente; si no, no se lanza y se le dice a Muse que lo intente después.
**Un repaso terminado no basta.** Si al acabar una carpeta que tenía que
quedar cerrada (`closed`), o la carpeta de datos de una app excluida
(`barred`), no lo está, o una que estaba abierta no se pudo devolver a como
estaba, `settle` la deja en `unsafe` y `wait_ready` devuelve falso:
`system.run`, las terminales y los servidores MCP no se lanzan y Muse recibe
`NOT_SAFE`. Cada intento pide otro repaso, como mucho uno por minuto
(`RETRY_S`), así que un fallo pasajero se arregla solo. Un proyecto que no se
pudo abrir no retiene nada: le quita a Muse, no le da. Sí retiene la marca
`plain` de un proyecto de solo lectura que está dentro de uno abierto
(`_must`): sin ella heredaría el «se puede escribir» del de fuera. La app lo enseña en
Permisos → Modo aislado.
Al arrancar el motor hay un turno pendiente: el primer repaso. Los servidores
MCP se relanzan después del repaso, no antes.

**Además.** `system.admin` se rechaza (saldría del aislamiento). Lo que Muse
escriba con `file.*` fuera de las carpetas abiertas se pregunta siempre, aunque
los archivos estén en «sin preguntar» (`Verdict.isolated`): un archivo dejado
donde Windows o el dueño lo ejecuten después saldría del aislamiento. `TEMP`,
`TMP` y las cachés de npm, pip y uv apuntan a `LocalLow\ZendrhaxLink`, que
Windows ya abre al nivel Bajo. `device.help` le cuenta
a Muse dónde puede escribir.

**Probado contra una carpeta cerrada, todo negado:** PowerShell, cmd, Python,
robocopy, la ruta `\\?\`, un enlace duro, quitar la marca (icacls, Set-Acl,
takeown), el Explorador por COM, `schtasks`, WMI, BITS, `\\localhost\C$`, WSL
y leer el portapapeles. Contra una carpeta con la barrera, negado también:
leerla y listarla con cmd, PowerShell, Python y robocopy, la ruta `\\?\`,
quitar la regla (icacls, Set-Acl, takeown), el Explorador por COM y WMI; y un
proceso de nivel Bajo sin la barrera (como los de la propia app) la lee. `tests/test_isolation.py` repite lo esencial con Windows
de verdad en carpetas temporales.

**Lo que no cierra.** El ratón y el teclado (`screen.input`) actúan en la sesión
del dueño. Un comando aislado puede fotografiar la pantalla: se probó darle una
estación de ventanas propia y vuelve a la del dueño con `OpenWindowStation`. Un
servidor MCP por dirección no va aislado, ni el programa del dueño que maneje
uno de programa (Blender, Unity): solo se aísla el puente. Las carpetas del sistema no llevan
marca (no son del dueño y Windows las necesita), ni se puede poner la barrera en
la carpeta de instalación de una app excluida. Un archivo movido dentro de la
carpeta de una app después recibe la barrera en el repaso siguiente (no hay
vigilante ahí). Los archivos de contraseñas de un navegador solo quedan tras la
barrera si el dueño excluye el navegador. Las apps de la
Tienda son de nivel Bajo: tampoco leen por su cuenta una carpeta cerrada. En
FAT, exFAT y muchas unidades de red no hay marcas: la app lista dónde falló.
Tampoco se marca lo que no es del usuario (otra cuenta, o creado como
administrador): también se lista.
`ping` y las herramientas de msys (si hay otra abierta sin aislar) fallan.
Los comandos heredan el entorno del dueño (sin `MUSEGADGET_*`, `MUSEWIN_*` ni
`WEBVIEW2_*`), con o sin modo aislado: una clave guardada en una variable de
entorno la puede leer un comando, salvo que el dueño encienda `system.secrets`.

### El nivel estricto del modo aislado (`container.py`, `container_launch.py`)

Interruptor `lock.container` (misma pestaña), apagado de fábrica; solo cuenta
con `lock.isolated` encendido. Lo que la app lanza para Muse va dentro de un
contenedor de proceso de Windows 11 (Microsoft Execution Containers, MXC), con
el ejecutor oficial `wxc-exec.exe` 1.2.0, sin modificar y firmado por Microsoft.
`tools/get_mxc.py` lo baja fijado por su huella a `engine/musewin/bin` (carpeta
fuera de git) y `installer/build.ps1` lo exige. Licencia MIT.

**Por qué.** El modo aislado deja leer casi todo el PC salvo lo marcado; el
contenedor solo deja leer lo que se le nombra. Cierra además lo que el modo
normal no puede: las carpetas de instalación de las apps excluidas, `localhost`
y la red de casa. Y `curl` funciona.

**Cuándo se usa.** `container.active()`: los dos interruptores encendidos y
`wxc-exec --probe` dice `tier: base-container` con carpetas negadas. Hace falta
Windows 11 24H2 o posterior al día (compilaciones 26100.9278, 26200.9278,
26300.9550 o posteriores). Si no, `container.wrap` devuelve `isolation.wrap`
(el modo normal) y el motor manda `strict_ok: false` con el porqué
(`missing`: falta el ejecutor; `windows`: este Windows no lo trae); la app lo
enseña como aviso. Las marcas del modo aislado se siguen poniendo igual: son el
respaldo.

**Qué se le nombra** (`container.policy`, desde las mismas zonas que las
marcas, `isolation._zones`):

- Leer y escribir: los proyectos abiertos, `isolation.work_folder()` y, de los
  datos de la app, solo `sessions` y `watches`.
- Solo leer: los proyectos de solo lectura, el Python y las herramientas del
  motor, y las carpetas del PATH que existen (nunca un disco entero, ni una que
  lleve dentro el perfil o los datos de la app).
- Negadas: las carpetas cerradas, las de las apps excluidas y los gestores de
  contraseñas (con sus carpetas de instalación) y los datos de la app.
- Lo demás queda negado sin nombrarlo. Windows y Archivos de programa se leen
  sin nombrarlos.

Se comprobó que **una concesión gana a la marca de «cerrado»** del modo aislado
y a la negación de la carpeta que la contiene. Por eso `policy` no concede nada
que esté dentro de una carpeta cerrada, de una app excluida o de los datos de la
app (salvo esas dos carpetas).

**Cómo se lanza.** `container.wrap(argv)` escribe la política en
`<datos>\containers\<id>.json` (carpeta negada al contenedor) y devuelve
`python -I -S container_launch.py wxc-exec.exe <política> <programa>...`. El
lanzador (solo biblioteca estándar) le añade la línea de comandos, la carpeta
de trabajo y el entorno, lo pasa a `wxc-exec` en un archivo (el entorno no cabe
en la línea de comandos), devuelve su código de salida y borra los dos archivos.
Si falla sale con 125 y no ejecuta nada. La red va con salida abierta
(`internetClient`), entrada cerrada y `hostLoopback` cerrado, salvo para los
servidores MCP de programa (`wrap(argv, loopback=True)`), que hablan por
`localhost` con el programa del dueño. La interfaz va con `ui.disable: false`
(con `true` no arrancan git, node ni PowerShell), sin portapapeles ni inyección.

**El entorno.** El contenedor no hereda el de quien lo lanza: se le pasa
entero. Windows le cambia `TEMP`, `TMP` y `LOCALAPPDATA` a un perfil propio que
se vacía al acabar. `container.environment` añade `GIT_CONFIG_GLOBAL` (una
copia del `.gitconfig` del dueño en la carpeta de trabajo: sin ella git no hace
commit), `npm_config_userconfig` y `MUSEWIN_CONTAINED=1`.

**Las terminales** (`sessions.py`). Lo que un comando deja en marcha muere con
su contenedor, y un contenedor no ve los procesos de otro ni el del motor. Por
eso, con `MUSEWIN_CONTAINED=1`:

- `muse-session start` no arranca el anfitrión: deja `contained: true` en
  `meta.json` y lo arranca el motor (`container.Hosts`, un hilo que mira la
  carpeta de sesiones; hasta 8 a la vez), cada uno en su contenedor.
- «Sigue vivo» no se pregunta por número de proceso sino por un candado de
  archivo (`msvcrt.locking`) que Windows suelta al morir el proceso:
  `alive.lock` el anfitrión, `engine.lock` el motor.
- `muse-session stop`, si no puede matarla desde su contenedor, deja
  `kill.request` y la mata el motor.

**Lo que no cierra.** La foto de pantalla desde un comando (se probó: sale
bien), el ratón y el teclado de Muse, los servidores MCP por dirección, el
programa del dueño que maneje uno de programa, y las variables de entorno (se
le pasan, y las guardadas en `HKCU\Environment` se leen).

**Lo que cuesta.** Un servidor que Muse arranque en una terminal solo se
alcanza desde esa misma terminal: ni desde otro comando ni desde el navegador
del dueño. Una herramienta instalada en el perfil y fuera del PATH no arranca.
npm no lee el `.npmrc` del dueño. Un programa de la Tienda de Microsoft (un
alias de `WindowsApps`) solo arranca como raíz del contenedor: lanzado desde
otro programa de dentro falla con «The file cannot be accessed by the system»
(se probó con `pwsh` y `winget`). `system.run` no lo nota, porque su intérprete
es la raíz; las terminales sí, así que `sessions._shell` usa ahí el PowerShell
5.1 de Windows cuando el intérprete del dueño viene de la Tienda.

**Datos a Microsoft.** `wxc-exec` envía cuatro eventos de diagnóstico
«obligatorios» por ejecución (inicio, fin, fallos), y no se pueden apagar. La
app lo dice en el interruptor.

**Probado** (`engine/tests/test_container.py`, con el contenedor real en
carpetas temporales; se salta donde Windows no lo tiene): leer y escribir el
proyecto; no escribir el de solo lectura; negadas la carpeta cerrada, una sin
nombrar, la de una app excluida, los datos de la app y una carpeta cerrada
dentro de un proyecto abierto; `system.run` del motor de principio a fin, con
una terminal abierta en un comando y usada en el siguiente; negada también por
`\\?\`, enlace duro, unión y PowerShell; código de salida, entrada y entorno;
lo que el comando deja en marcha muere; `localhost` cerrado para un comando y
abierto para un servidor MCP; y una terminal pedida desde un comando, que el
motor arranca, sobrevive al comando y no lee la carpeta cerrada. A mano,
además: `\\localhost\D$`, portapapeles, Explorador por COM, WMI, tareas
programadas y escribir en el registro, todo negado.

**Sin probar.** Carpetas personales y apps excluidas reales, servidores MCP
reales dentro, npm y pip instalando, y otra versión de Windows que la del autor
(Windows 11 Home, compilación 26300).

### Las claves en variables de entorno (`secret_env.py`)

Interruptor `system.secrets` («Ocultar mis claves a los comandos»), apagado de
fábrica; como `system.brake`, «allow» es que está puesto, y está en
`permissions.PROTECTS`. Recortar el entorno a una lista corta rompería las
herramientas del dueño, así que se quita solo lo que parece una clave:

- **Por el nombre** (`NAME`, sin distinguir mayúsculas): contiene `SECRET`,
  `PASSWORD`, `PASSWD`, `PASSPHRASE`, `TOKEN`, `CREDENTIAL` o `APIKEY`, o una de
  sus partes (separadas por `_`, `.` o `-`) es `KEY`, `KEYS`, `PAT`, `AUTH`,
  `PASS`, `PWD` o `DSN`. Fuera quedan `GIT_CONFIG_KEY_n`, `SSH_AUTH_SOCK`, `PWD`
  y `OLDPWD`.
- **Por el valor** (`VALUE`): claves con forma conocida (`sk-…`, `ghp_…`,
  `github_pat_…`, `xoxb-…`, `glpat-…`, `AKIA…`, `AIza…`, un JWT) y direcciones
  con usuario y contraseña (`postgres://ana:clave@…`).

Dónde se aplica: `WindowsExecutor._child_options` (comandos y, por herencia, las
terminales de `muse-session` y los avisos de `muse-watch`),
`mcp_servers._environment` (lo heredado; las claves que el dueño le puso a ese
servidor en la app se le dan) y el comando elevado (`elevated.hide`: las dos
reglas viajan al PowerShell elevado, que las aplica al proceso del comando; una
prueba comprueba que .NET y Python dicen lo mismo). Al encenderlo se cierran las
terminales abiertas y se relanzan los servidores MCP de programa: nacieron con
el entorno de antes. `device.help` se lo cuenta a Muse (`secret_env.TOPIC`).

**Es un freno.** Las variables que el dueño guardó en Windows están en
`HKCU\Environment` (y las del equipo en `HKLM\…\Session Manager\Environment`).
Con el interruptor puesto, un `system.run` o `system.admin` cuyo texto nombra
ese sitio, `Win32_Environment` o `GetEnvironmentVariable(…, 'User')` se pregunta
siempre, sin «permitir siempre» (`secret_env.asks`, motivo `secrets` en
`approvals._GRAVE_HINTS`). Uno que lo esconda pasa. Sin el modo aislado, además,
un programa puede leer el entorno de otro proceso del dueño. El registro solo
dice cuántas variables parecen una clave, nunca sus nombres.

### Los comandos que tardan (`long_commands.py`)

**Por qué.** En una prueba con un Muse de verdad (23-12-2026), un `system.run` de
145 segundos terminó bien, pero a los 128 Muse ya había dejado de esperarlo y lo
lanzó otra vez. Es una sola observación; en otra, a los 100 segundos, sí esperó.
Repetir una compilación solo pierde tiempo; repetir algo que instala, publica o
borra, no.

**Qué hace.** A los 90 segundos (`HAND_OVER_S`), `system.run` y `system.admin`
contestan `still_running` con un identificador (`j-` y seis cifras al azar), lo
último que escribió y que no lo repita. El comando sigue en su hilo, con el mismo
aislamiento, y puede durar una hora (`MAX_S`) o lo que Muse pidiera en
`timeout_ms`. Si por ese límite se iba a cortar en los 15 segundos siguientes, se
le espera. Caben 8 a la vez; con más, el siguiente se espera entero, como antes.

- **Al terminar**, `service_win.tell_long_commands` se lo escribe a Muse en el
  chat: cuánto duró y el código de salida. **No lo que imprimió:** es texto de
  fuera y en el chat llegaría como si lo dijera el dueño. Eso lo lee con
  `system.job`. Cuentan 20 avisos por hora, como los de `muse-watch`; los demás
  esperan. Si Muse ya leyó el resultado, no se le avisa. Va siempre al chat
  principal: la orden no dice desde qué chat se dio.
- **`system.job`** da el estado y lo último que escribió o, si acabó, todo lo que
  habría devuelto; con `stop`, lo para (los de administrador, no). No pregunta: es
  un comando que ya se dejó ejecutar. Con el permiso de comandos apagado, o en
  pausa, no contesta. Se recuerdan los 20 últimos, en memoria.
- **No se repite.** El mismo comando en la misma carpeta, mientras sigue en
  marcha, se rechaza antes de preguntar al dueño (`WindowsExecutor.objection`). Se
  compara el texto: uno escrito de otra forma pasa.
- **La pausa lo corta** y no se avisa después; `system.job` dice que lo paró el
  dueño. Al cerrar el motor también se corta. Mientras dura, el PC no se suspende.
- **Con «Avisar a Muse de lo que pasa en el PC» apagado** sigue igual en segundo plano, pero se le
  dice a Muse que no habrá aviso y que pregunte él.
- **Dentro de una terminal** el fallo volvía: con el Muse del autor (23-12-2026), un
  comando de 150 segundos se lanzó una sola vez, pasó a segundo plano y el aviso
  llegó, pero Muse lo hizo con `muse-session … -Wait 100` y después gastó otra orden
  en esperar un minuto más. Desde entonces `-Wait` tiene un tope de 75 segundos
  (`sessions.MAX_WAIT_S`) y la guía, la ayuda y el propio mensaje de «sigue en
  marcha» le dicen que deje un `muse-watch session` y cierre el turno. Repetida
  la prueba ese día con la 0.1.146, Muse usó `system.run` sin terminal: una orden, el
  paso a segundo plano a los 90 segundos, el aviso a los 150 y `system.job` para leer
  el resultado, sin nada en medio. El tope dentro de una terminal no se ha visto
  todavía con un Muse de verdad.
- **En una rutina de pasos** no se aplica: cada paso espera su resultado, con los
  límites de siempre (`WindowsExecutor.to_the_end`). Las herramientas MCP que
  tardan tampoco pasan a segundo plano.

El registro lleva el identificador, los segundos y el código de salida; nunca el
comando ni su salida. Se prueba con PowerShell de verdad y un doble de Muse
(`tests/test_long_commands.py`).

### La salida larga de un comando (`long_output.py`)

Un mensaje a Muse lleva como mucho 96 KiB por flujo (es el límite del SDK).
Antes, lo que no cabía se perdía, y se perdía el final: de una compilación
llegaba el principio y no el error.

- Cuando la salida de `system.run` no cabe, se guarda entera en
  `%LOCALAPPDATA%\MuseWindows\output` y a Muse le llega el principio (hasta
  16 KiB), el final (hasta 64 KiB), una marca con lo que falta y la ruta del
  archivo (`stdout_file`, `stderr_file`).
- Muse lee el resto por líneas con `file.text` o lo registra con `file.grep`.
  Para esos archivos no se pregunta al dueño: es la salida de un comando que
  ya se le dejó ejecutar. Escribir en ellos sí sigue el permiso de siempre.
- Los archivos duran 7 días, con un tope de 500 MB entre todos y de 200 MB
  por salida.
- `system.admin` no lo usa todavía: su salida se sigue cortando a 96 KiB.

Probado compilando esta app con salida detallada (187 KB): llegó el final
("Build succeeded", avisos y errores) y el archivo tenía la salida entera.

### Deshacer un cambio (`file.backups`, `file.restore`)

Un agente de código trabaja tranquilo porque tiene git; Muse en un PC no lo
tiene. `file_backup.py` es la red de seguridad:

- Antes de que `file.create`, `file.edit` o `file.write` (con su último trozo) cambien un
  archivo, se guarda cómo estaba, y el resultado lleva un `backup` con el
  identificador de esa copia. Si el cambio no llega a hacerse, la copia se
  descarta.
- `file.restore` con ese identificador deja el archivo como en la copia. Si
  el archivo no existía antes del cambio, lo quita. Antes guarda lo que hay,
  así que deshacer también se puede deshacer. Se rige por el permiso de
  "Crear y cambiar archivos" y tiene su propia ventana de aprobación.
- `file.backups` lista las copias (todas, o las de un archivo o carpeta). No
  se pregunta: solo enseña rutas de archivos que el propio Muse cambió.
- Las copias están en `%LOCALAPPDATA%\MuseWindows\backups`, una carpeta por
  día y cada archivo con la hora delante de su nombre, para que el dueño las
  entienda sin la app (Configuración › "Copias de archivos antes de
  cambiarlos" abre la carpeta). `index.jsonl` dice de dónde salió cada una.
- Se conservan hasta 14 días y 1 GiB en total. Si el archivo supera 100 MiB
  o no se puede guardar la copia y su índice, la operación se cancela. La
  restauración protege su copia de origen mientras guarda el estado actual.
- Crear sin sobrescribir publica el temporal con una operación exclusiva de
  Windows. Las ediciones comprueban el contenido de nuevo antes de reemplazarlo.
- **No cubre** lo que Muse cambie o borre con un comando (`system.run`): ahí
  la app no sabe qué archivos se tocan. La ayuda de Muse se lo dice.

**El dueño también deshace, desde Actividad.** Cada acción que dejó una copia
lleva el enlace "Ver qué cambió y deshacer":

- La app pide al motor `backup_show` y enseña una ventana con el archivo, la
  hora de la copia y las diferencias con el archivo **tal como está ahora**
  (en rojo lo que había y volverá, en verde lo que hay y se quitará). Mirar
  no cambia nada. `Backups.compare` compara línea a línea archivos de texto
  de hasta 1 MiB y enseña hasta 400 líneas; de lo demás dice los tamaños.
- "Deshacer" manda `backup_restore`: el motor restaura con el mismo código que
  `file.restore`, sin preguntar a nadie (lo pide el dueño), y lo anota en
  Actividad como "Lo deshiciste tú desde Actividad" (decisión `owner`). Esa
  acción lleva su propia copia, así que deshacer se puede deshacer.
- Si el archivo no existía antes del cambio, el botón es "Quitar el archivo".
  Si ya está igual que la copia, la copia caducó o hay una carpeta en su
  sitio, la ventana lo dice y no ofrece deshacer.
- Como se compara con el archivo de ahora, deshacer un cambio antiguo se lleva
  también los cambios posteriores a ese archivo; la ventana lo avisa y las
  diferencias lo enseñan.
- Solo la app puede pedirlo, por su canal con el motor: para Muse no son
  comandos. Funciona también con Muse en pausa.

Probado: `RecoveryTest` y, en la copia de desarrollo con el motor de prueba
y archivos reales de una carpeta de demostración, comparar, deshacer,
deshacer el deshacer, quitar un archivo creado y recuperarlo, un archivo
que no es texto y una copia sin nada que deshacer, en español y en inglés.

### El PC avisa a Muse (`muse-watch`)

Muse solo se entera de lo que pasa en el PC cuando ejecuta un comando. Con
`muse-watch`, dentro de `system.run`, deja un encargo y el motor **le escribe
en el chat cuando ocurre**, con la nota que él mismo dejó ("lee la salida y
dime si compiló").

| Encargo | Avisa cuando |
|---|---|
| `in 20min`, `at 17:00`, `at '2026-12-24 09:00'` | llega la hora |
| `session <nombre>` | termina lo que corre en esa terminal de `muse-session` |
| `process <nombre o pid>` | ese programa se cierra |
| `window <título>` | cambia lo que pone esa ventana y lleva 10 s quieta: alguien contestó |
| `file <ruta>` | aparece, cambia o se borra; en una carpeta, algo nuevo |
| `battery <porcentaje>` | con batería y a ese nivel o menos |
| `disk <unidad> <GB>` | queda menos espacio libre que ese |
| `back [minutos]` | el dueño vuelve a usar el PC tras ese rato fuera |
| `away <minutos>` | nadie ha tocado el PC en ese tiempo |

- Cada encargo avisa **una vez**; con `-Repeat` sigue pendiente (`at HH:mm`
  pasa a ser cada día). `muse-watch list` y `cancel` los gestionan.
- El aviso es `send_chat` del SDK: un mensaje del dispositivo en el chat
  principal. Muse responde como a cualquier mensaje, así que el dueño lo ve.
  Cómo se redacta está en «Cómo se redactan los avisos» más abajo.
- Los encargos son archivos JSON en `%LOCALAPPDATA%\MuseWindows\watches` y
  **sobreviven a cerrar la app**: un recordatorio para mañana sigue ahí. Un
  aviso que no puede salir (sin conexión) espera hasta un día.
- **Control del dueño:** interruptor "Avisar a Muse de lo que pasa en el PC"
  en la página Vigilancia (apagado: ni se crean ni se envían) y, más abajo,
  la lista de lo que Muse tiene encargado, con "Quitar". Cada aviso enviado
  queda en Actividad.
- Topes: 20 encargos, 20 avisos por hora y uno por minuto del mismo encargo.
- `watches.py` es a la vez la herramienta (se ejecuta suelta con `python -I`,
  solo biblioteca estándar) y el vigilante que importa el motor, que mira
  cada 2 segundos.
- **`window`** (`window_watch.py`) es para quien tarda minutos en contestar, como
  otra IA que está trabajando. Un lector propio mira cada 3 segundos y solo
  devuelve una huella del texto, nunca lo que pone. Parte de lo último que Muse
  leyó en esa ventana, así que también cuenta lo que llegó justo después. Lo que
  se escribe en una casilla no cuenta. Tres a la vez como mucho, y solo con «Ver la
  pantalla» en «sin preguntar»: si no, estaría mirando sin que el dueño lo viera
  pedir. Con la pausa deja de mirar y al reanudar sigue desde donde estaba. No
  enciende el borde verde; se ve en la lista de encargos. Límites: si la otra parte
  se para más de 10 s a mitad, avisa antes de tiempo. Y la ventana tiene que estar a
  la vista: un navegador minimizado o tapado del todo deja de actualizar la página
  (comprobado con Edge), y el aviso llega cuando vuelve a verse.
- Trampa conocida: PowerShell lee `30s` y `1d` como números; por eso las
  unidades son `sec`, `min`, `h`, `day`.
- Límite: con el PC apagado o suspendido no se mira nada; lo que tocaba
  entonces se avisa al volver, diciendo que llega tarde.

### Cómo se redactan los avisos (`notices.py`)

Todo lo que el PC le escribe a Muse por su cuenta (encargos de `muse-watch`,
vigilancia y versión nueva) sale en el chat, así que tiene dos lectores y dos
partes:

```
Aviso de tu PC «MI-PC»: al disco C: le quedan 4,2 GB libres de 476 GB.
[Para Muse, automático; el dueño no lo escribió. Decide el dueño: investiga solo leyendo; … Después espera su respuesta.]
```

- **La primera línea es para el dueño**: una frase corta, en el idioma de la
  app (`language` de `app-settings.json`; sin elegir, el de Windows), con el
  dato exacto y sin identificadores. Varios hechos a la vez van en una lista
  corta. La hora, con reloj de 12 horas, como en la app.
- **El bloque entre corchetes es para Muse**: que el mensaje es automático,
  qué puede hacer y qué no (igual que antes: solo leer salvo que el dueño
  encendiera «actuar por su cuenta»; nunca instalar la actualización), su
  nota si el aviso lo pidió él, y cómo contarlo: una o dos frases, en el
  idioma del dueño, con los datos exactos y, si su chat las tiene, opciones
  para tocar. Es una instrucción al modelo, no una garantía. El dueño también
  lo lee, así que es corto: una prueba impide que pase de 300 caracteres. Lo
  que no cabe (por ejemplo, que actualizar desconecta el PC un minuto) está en
  `device.help`.
- **Los hechos no cambian con el idioma**: cada uno es un `Fact`, el texto en
  inglés de siempre (el que va al registro) con su clave y sus datos, y de ahí
  sale la frase en español o en inglés. Un hecho sin clave se dice con su
  texto de siempre.
- Los nombres que vienen de fuera (un archivo descargado, un programa, la
  nota) pasan por `clean`: una línea, largo acotado y sin corchetes, para que
  ninguno pueda cerrar el bloque de Muse ni abrir otro.
- En Actividad se guarda la misma frase que leyó el dueño.
- El texto que acompaña a una **captura de pantalla** sigue la misma forma:
  «Captura de la ventana «…» en tu PC, a las 12:39:10 p. m.» y, entre
  corchetes, por qué llegó (Muse la pidió, es de después de sus pasos, o lo
  que veía era antiguo) y su nota.
- `muse-watch` ejecuta `watches.py` suelto y aislado (`python -I`), así que
  ahí `notices.py` se carga por su ruta, de la misma carpeta.

### Lo que el PC vigila por su cuenta (`senses.py`)

Con `muse-watch` Muse se entera de lo que él mismo encargó. Esto es lo otro:
cosas que el dueño quiere tener vigiladas **siempre, sin que nadie las
encargue**. Cuando pasa alguna, el motor se lo escribe a Muse y Muse se lo
cuenta al dueño en el chat (y de ahí al aviso de Windows y al teléfono).

| Interruptor (permiso) | Avisa cuando | Cada cuánto mira |
|---|---|---|
| Discos casi llenos (`sense.disk`) | a un disco fijo le quedan menos de 10 GB libres (o de la décima parte, si es pequeño) | 1 min |
| Programas que fallan (`sense.crash`) | un programa se cierra por un error o deja de responder (registro de Windows, con `wevtutil`) | 5 min |
| Descargas terminadas (`sense.downloads`) | termina de escribirse un archivo nuevo en la carpeta Descargas | 20 s |
| Reinicio pendiente (`sense.restart`) | Windows necesita reiniciar para terminar una actualización | 30 min |

- **El dueño decide.** El mensaje le dice a Muse que puede investigar, pero
  solo leyendo, que cuente qué pasó y qué propone, y que espere la respuesta.
  Con "Dejar que Muse actúe por su cuenta" (`sense.act`, apagado de fábrica y
  con aviso al encenderlo) el mensaje le deja resolverlo él y contarlo después.
- **Es una instrucción, no un candado:** el PC no distingue un comando que lee
  de uno que cambia algo. Lo que Muse puede ejecutar lo siguen decidiendo los
  permisos de siempre; con "Ejecutar comandos" en preguntar, nada se ejecuta
  sin el dueño.
- Todos vienen **apagados**, en la página Vigilancia, y necesitan "Avisar a
  Muse de lo que pasa en el PC" encendido.
- Al encender uno no se cuenta lo que ya había (fallos antiguos, archivos que
  ya estaban), salvo lo que sigue siendo cierto: un disco que ya está casi
  lleno o un reinicio ya pendiente se avisan una vez.
- Cada cosa se avisa **una vez**: un disco no se repite hasta que se recupera
  (un 20 % por encima del límite) y vuelve a bajar; el reinicio, hasta que se
  hace y vuelve a hacer falta. Lo ya contado se guarda en
  `%LOCALAPPDATA%\MuseWindows\senses.json` y no se repite al reabrir la app.
- Lo que pasa junto sale en **un solo mensaje** (espera 45 s por si hay más),
  con al menos 5 minutos entre dos mensajes y 6 por hora como mucho. Lo que no
  puede salir (sin conexión) sigue pendiente.
- Cada aviso enviado queda en Actividad. A Muse le llega el nombre del
  programa o del archivo, no su contenido.
- No se retiene nada mientras hay un juego a pantalla completa: una
  notificación no interrumpe (Windows la guarda en el centro de
  notificaciones) y, sin `sense.act`, Muse no toca nada.
- Límites: cada aviso despierta a Muse y es un mensaje en el chat del dueño;
  solo se vigila con la app abierta y la sesión iniciada.

### Rutas de otros equipos (`local_paths.py`)

Solo con mirar si existe `\\equipo\carpeta`, Windows se presenta allí con el usuario del dueño y una
huella de su contraseña. Por eso la pregunta va antes que cualquier otra comprobación:

- `foreign` dice a qué equipo lleva una ruta, también a través de enlaces, sin tocarlo. Vale para la
  ruta, el `cwd`, el patrón de una búsqueda y el archivo de una copia que se restaura.
- Si lleva a otro equipo se pregunta aunque los archivos estén en «sin preguntar» (`pc.network`). El
  «sí» vale para ese equipo hasta que se cierre la app; los de los proyectos del dueño ya cuentan.
- Si no se puede saber adónde lleva, no se abre.
- Las comprobaciones de los archivos de la app, los proyectos y el freno no siguen una ruta de otro
  equipo sin ese «sí».
- **Límites.** Una unidad de red conectada (`Z:`) cuenta como de este PC: ya la conectó el dueño. Y un
  comando puede abrir la red por su cuenta: ahí decide el permiso de ejecutar comandos.

### Servidores MCP (`mcp_servers.py`, `McpAddDialog.cs`)

Programas como Blender o Unity ofrecen sus herramientas por MCP. El dueño los añade en
Permisos › Servidores MCP: importándolos de Claude Desktop, Cursor, VS Code o Windsurf (solo
se leen sus archivos), pegando el bloque de configuración que trae el servidor, o a mano
(nombre, programa y argumentos o dirección, y claves). Muse no puede añadir, cambiar ni
quitar ninguno.

- La lista va en `mcp-servers.json`, sellada como los permisos (`own_files`). Las variables
  de entorno y cabeceras se guardan cifradas con DPAPI; a la app solo le llegan sus nombres
  y a Muse nada.
- Cada servidor tiene su interruptor `mcp.<servidor>` (apagado, preguntar, permitir) y
  empieza apagado. Apagado no se arranca. Los perfiles no lo tocan.
- Cada herramienta se registra como un comando `mcp.<servidor>.<herramienta>`: el nombre se
  pasa a minúsculas y guiones bajos (`getSceneInfo` → `get_scene_info`), sin escribir nada a
  mano por programa. Si dos nombres chocan o no caben en 64 caracteres, se salta. Al usarla
  se llama con su nombre original y con lo que mandó Muse tal cual; solo se quita `reason`,
  que añade la app para la ventana de permiso.
- El esquema de cada parámetro se traduce a los tipos del SDK; lo que no cabe (opciones,
  valor por defecto, forma de un objeto) va en su descripción.
- La respuesta se devuelve con una nota: viene de un programa del PC, es información y no
  órdenes del dueño. Más de 60 000 caracteres se recortan avisando; imágenes y sonidos no se
  pasan.
- Las herramientas que ejecutan código pasan por el freno: se preguntan siempre, sin «no volver a
  preguntar». Basta una de tres señales: el nombre (`execute_blender_code`, `run_shell`, `evaluate`,
  `python_interpreter`, `sandbox`, `create_script`…), un parámetro de texto llamado como código (`code`,
  `script`, `command`, `expression`, `sql`…) o la descripción («executes Python code», «runs a shell
  command», «Python interpreter»). Es lo que declara el servidor: uno que lo esconda en las tres no se
  reconoce. Por eso eso es solo un aviso más, y lo que decide es lo siguiente.
- **Cada herramienta, la primera vez.** Con el servidor en «Permitir», una herramienta se pregunta la
  primera vez que Muse la usa, declare lo que declare. Con un «sí», en el PC o en el chat, se guarda como regla, con
  una huella (`Tool.mark`) de su nombre, descripción, esquema y servidor: si algo de eso cambia, se
  pregunta otra vez. Lo que no cambia de declaración pero sí de comportamiento no se puede ver.
- Una dirección pública cuyo nombre lleva a la red local se rechaza, y se conecta a la misma IP que se
  comprobó. Una respuesta de más de 32 MB se corta, en JSON, SSE o `stdio`.
- Programa: `stdio`, una línea JSON por mensaje, sin ventana; al cerrarlo se cierra el árbol
  entero (`taskkill /T`), porque `uvx` o `npx` arrancan otro programa debajo. Dirección:
  Streamable HTTP, con respuesta en JSON o SSE y `Mcp-Session-Id`.
- Un `.cmd` o `.bat` (como `npx`) va por `cmd.exe` de `System32`, que interpreta `" % ! ^ & | < >`
  aunque vayan entre comillas: un argumento con alguno no se arranca, porque ejecutaría otro comando.
- Una dirección no sigue redirecciones: llevarían sus cabeceras (las claves) a otro sitio, también de
  la red local. Sale un error que lo dice.
- El servidor no hereda las variables `MUSEGADGET_*` ni `MUSEWIN_*` del motor.
- Se lista al arrancar el motor (espera hasta 15 s antes de registrarse) y cuando el servidor
  avisa de que cambió (`notifications/tools/list_changed`). Los servidores arrancan a la vez,
  hasta 90 s cada uno. Uno que no responde (un puente a un programa cerrado) se vuelve a probar
  cada 2 minutos, o al pulsar «Probar»; así un programa que se abre después entra solo. Si cambian las herramientas que ve
  Muse, el motor cierra la sesión y se registra otra vez; si Muse está a media tarea (una orden en
  marcha, o la última hace menos de 30 s), cuando acabe, con 10 minutos de tope. Si son las que Muse
  ya tiene, no se corta nada: al arrancar, un programa cerrado hace terminar el repaso 90 s después.
- «Probar» arranca el servidor un momento, aunque esté apagado, y enseña sus herramientas.

### La ayuda para Muse (`device.help`)

La guía del dispositivo (`data/guide.md`) tiene un tope de 4096 bytes que pone
el protocolo de Meta, y Muse solo la lee cuando la necesita; lo que tiene
siempre delante son las descripciones de los comandos. Por eso el detalle vive
en un comando aparte, sin tope, al que apuntan la guía y la descripción de
`system.run`:

- `device.help` sin parámetros devuelve el estado real en ese momento: cómo
  está cada tipo de acción (sin preguntar, con aprobación o apagado), si el
  dueño responde a las aprobaciones en el chat o solo en el PC, si
  administrador se puede aprobar por chat, qué vigila el PC por su cuenta y
  si Muse puede actuar sobre ello, si los avisos de Windows están encendidos,
  y la lista de temas.
- Con `topic` devuelve instrucciones: `approvals`, `clipboard`, `status`
  (ventanas abiertas, memoria, memoria gráfica por programa, discos),
  `files`, `projects`, `screen`, `sessions`, `watch`, `recipes`, `checking`,
  `admin` y `limits`.
- Nunca pregunta al dueño ni ejecuta nada en el PC: solo lee los ajustes de
  la app. Queda anotado en Actividad.
- Es una consulta, no un aviso: si el dueño cambia un permiso, Muse lo ve la
  próxima vez que la llame o cuando un comando falle diciendo por qué.

El portapapeles y el estado detallado del PC no son comandos propios: Muse
los alcanza con `system.run` (`Get-Clipboard`, `Set-Clipboard`, `Get-Process`,
contadores de GPU), con el permiso de ejecutar comandos, y la ayuda le dice
cómo. Leer el portapapeles está probado; escribirlo, no.

El tema `recipes` son comandos de PowerShell para lo que Muse hacía
improvisando: mirar el estado de git antes de editar, arrancar un sitio web
local y comprobar que responde (también el texto ya pintado por sus scripts,
con Edge sin ventana), ver qué programa ocupa un puerto, qué herramientas hay
instaladas, abrir un archivo o una carpeta en la pantalla del dueño, descargar
y comprobar la huella, comprimir y descomprimir, y ver qué ocupa espacio. Solo
entran líneas ejecutadas antes por la vía de Muse (`system.run`) en un PC con
Windows 11 y PowerShell 7; una prueba automática comprueba que cada línea
cierra sus comillas y llaves.

El tema `files` explica además cómo mover archivos entre la máquina de Muse y
el PC, porque el SDK no da un canal de archivo entero: `file.write` y
`file.read` por trozos de 64 KiB, descargar directamente en el PC lo que
viene de internet, y decidir antes dónde debe acabar el resultado. Al chat el
PC solo puede mandar imágenes; para entregar un archivo, Muse lo guarda y
puede abrir el Explorador con él seleccionado (`explorer.exe /select`, probado
desde un comando), y el dueño lo abre o lo arrastra al chat.

### Diagnóstico (`diagnosis.py`, `Diagnosis.cs`)

La página **Diagnóstico** responde a «no me conecta»: revisa cada pieza, dice
qué falla y cómo se arregla, y ofrece el botón que lo arregla.

| Comprobación | Quién la hace | Qué puede decir |
|---|---|---|
| Motor de la app | la app | en marcha, arrancando, detenido, no responde, no está |
| Token de Muse | el motor | guardado, falta, no tiene formato de token |
| Cifrado de las claves | el motor | cifradas; guardadas sin cifrar; solo en la memoria porque no se pudieron guardar; no se sabe, porque un archivo no se deja leer |
| Vinculación | el motor | vinculado, sin vincular, vinculación dañada |
| Internet y servidor de Muse | el motor | se llega; sin Internet; falla el DNS; algo corta la conexión; falla la conexión segura; reloj desajustado |
| Conexión con Muse | el motor | conectado; conectando; reintentando; credenciales rechazadas; dispositivo quitado; no le deja ahora |
| Pausa, permisos, carpeta de datos | el motor | en pausa; todo en «Bloquear»; no se puede escribir |
| Bluetooth, virtualización y herramientas para vincular | el motor, con el asistente de vinculación | prestado al Linux, no arranca, no hay; virtualización apagada en Windows o en la BIOS; qué falta por instalar |
| Bluetooth en la red local | el motor, con el asistente de vinculación | sin compartir; sigue compartido (botón «Dejar de compartirlo») |
| Copia de las claves en el Linux | el motor, con el asistente de vinculación | solo sale si no se pudo confirmar que se borró (botón «Abrir Conexión») |
| Navegador del chat, versión | la app | falta WebView2; hay una versión nueva |

Cómo lo sabe el motor:

- **La conexión**, por un contador (`Journal`) enganchado a su propio registro:
  compara la *plantilla* de cada mensaje del SDK (cómo acabó la última sesión,
  si la API rechazó el token, si Muse quitó el dispositivo), nunca el texto ya
  formado, así que no guarda ningún dato. Al conectar, lo anterior se olvida.
- **La red**, con lo que el SDK ya usa para saber si hay conexión
  (`network.is_online`, que respeta el proxy). Si no se llega, distingue por
  qué: Windows dice que no hay Internet, no se resuelve el nombre, o algo
  corta la conexión. Si se llega, abre HTTPS con el servidor de Muse, sin
  credenciales, y lee su cabecera de hora: más de cinco minutos de diferencia
  es un aviso de reloj.
- **Bluetooth y WSL**, preguntando al asistente de vinculación, que vuelve a
  mirar como cuando se abre Conexión.

Dos reglas, con su prueba: **solo mira** (no reintenta, no devuelve el
Bluetooth, no instala; los arreglos los pulsa el dueño) y **nada personal sale
de ahí**. Cada comprobación viaja como identificador, estado, código y, como
mucho, números o síes y noes: la app descarta cualquier texto. El informe de
«Copiar informe» se arma solo con eso, las versiones (app, motor, Python,
Windows, WebView2) y los contadores del registro; los tipos de error se
aceptan solo si son un identificador. No lleva el nombre del PC ni el de Muse,
rutas, token ni conversaciones, y la página enseña el texto exacto antes de
copiarlo.

Una prueba del motor comprueba que la app tiene un texto para cada resultado
que el motor puede dar.

**Cuando el motor no arranca** (`EngineStop.cs`). Al cerrarse el motor, la app
guarda su código de salida y mira sus últimas 40 líneas (`EngineClient.CopyLog`
las va recordando): si dicen que ya hay otro motor abierto (`other_copy`), si
acaban en un error de Python (`crash`, del que solo se guarda el nombre del
tipo), si no escribió nada (`no_start`: Python no llegó a arrancar) o si
Windows no dejó lanzarlo (`blocked`, con su código de error). Con dos cierres
seguidos sin haber llegado a hablar, Diagnóstico dice el motivo y qué hacer, y
el informe lo lleva como código y nombre de error, sin rutas ni mensajes. Con
tres, el estado de la app pasa de «Motor detenido; reiniciando…» a «El motor
no arranca; mira Diagnóstico». El detalle completo sigue en `engine.log`, que
cada arranque del motor empieza de cero.

**Informar de un problema.** El botón copia el informe y abre en el navegador
el formulario del repositorio (`.github/ISSUE_TEMPLATE/bug.yml`). La dirección
no lleva nada del usuario: el informe va en el portapapeles y lo pega él. La
app no envía nada por su cuenta.

### Pausar a Muse (`pause.py`)

El freno de mano del dueño: un interruptor arriba en Permisos y una entrada en
el menú del icono junto al reloj ("Pausar a Muse" / "Reanudar a Muse").

- En pausa, el motor rechaza al momento todo lo que pida Muse, sin preguntar
  ni mirar permisos o reglas, con un texto que le dice que el dueño lo paró y
  que no reintente. Solo `device.help` sigue respondiendo, y empieza diciendo
  que el PC está en pausa. En Actividad queda como "Muse estaba en pausa".
- Al pausar se corta el comando que estuviera en marcha (el árbol de procesos
  entero) y Muse recibe que se cortó a medias; las ventanas de permiso
  abiertas se cierran como denegadas. Una pausa que llega mientras se
  pregunta gana a la respuesta.
- El PC tampoco le escribe a Muse por su cuenta (encargos de `muse-watch`,
  vigilancia, aviso de versión nueva, rutinas con hora) hasta que se reanuda.
- Al pausar se cuelga la llamada o «Solo actuar» que hubiera
  (`Talk.stop("paused")`), y en pausa `call_start` se rechaza con el problema
  `paused`, que la app enseña siempre. Lo que el dueño escribe él en el chat
  sigue saliendo.
- Se guarda en `paused.json`, junto a los permisos: sobrevive a reiniciar el
  motor, la app o el PC. Pausar vale aunque no se pueda guardar; reanudar,
  solo si se guardó. Un archivo ilegible cuenta como pausa.
- La ventana muestra una barra de aviso con "Reanudar a Muse" en todas las
  páginas, y el estado de la cabecera y del icono dice "En pausa".

- Las terminales de `muse-session` que Muse dejó abiertas: de fábrica la pausa
  no las toca (no es Muse actuando) y se cierran a mano en la
  página «En marcha». Con el interruptor "Cerrarlas al pausar a Muse" de esa página
  (`pause.terminals`, apagado de fábrica), la pausa las cierra también, con lo
  que corra dentro: se les pide a todas que cierren, se espera 3 s una sola
  vez y a la que siga abierta se le mata el árbol de procesos
  (`sessions.stop_open`). Encenderlo ya en pausa las cierra en ese momento, y
  la app lo avisa antes. Es un ajuste del dueño: ningún perfil lo toca y Muse
  no tiene comando que lo cambie; su ayuda le dice que una terminal que falta
  pudo cerrarla el dueño.

Lo que no hace: no puede cortar un comando de administrador ya lanzado, porque
corre elevado.

Probado: `PauseTest` (rechazo, ayuda, reinicio, corte de un comando en
marcha, cierre de preguntas) y, en la copia de desarrollo con el motor de
prueba, el interruptor, la barra, Actividad y el reinicio del motor. El
13 de diciembre de 2026 el dueño la probó con Muse en la app instalada. El
menú de la bandeja no tiene prueba automática.

### La página Permisos, por secciones

Arriba va **Perfil** y, al final de la página, **Pausar a Muse**, que también está
en la barra de título de la ventana. En medio, las pestañas, para que cada cosa
se busque en su sitio y no en una lista larga:

| Pestaña | Qué tiene |
|---|---|
| Qué puede hacer | «Bloquear», «Preguntar» o «Permitir» por tipo de acción: comandos, administrador, ver la pantalla, ratón y teclado, leer y escribir archivos, estado del PC |
| Desde el chat | Responder a los permisos desde el chat, y si eso vale también para administrador |
| Servidores MCP | Los servidores MCP del dueño, cada uno con su interruptor |
| Apps excluidas | Las apps que Muse no puede tocar y los gestores de contraseñas |
| Carpetas cerradas (n) | Las carpetas personales, las del sistema y las que elija el dueño (`folder_lock.py`) |
| Modo aislado | El interruptor `lock.isolated`, lo que cierra y lo que no (`isolation.py`), y su nivel estricto `lock.container`, con el aviso si este Windows no tiene el contenedor (`container.py`) |
| Ya aceptado (n) | Lo que se marcó con «No volver a preguntarme por esto mismo», para quitarlo |

«Carpetas cerradas» y «Ya aceptado» dicen en su nombre cuántas cosas hay, para no
tener que entrar a mirar. Las terminales no están aquí: no llevan permiso y tienen
su sitio en «En marcha». Con la ventana estrecha, la fila de pestañas se desliza de lado (rueda
del ratón o arrastre) y la elegida se pone a la vista.

### La página «En marcha» (`RunningView.xaml`, `BackgroundJob.cs`)

Lo que Muse tiene funcionando sin que se vea una ventana. El menú dice cuántas
cosas hay.

- **Comandos en segundo plano** (los que pasaron de 90 segundos): qué es, cuánto
  lleva y si va como administrador. Al tocar uno se ve el comando entero, la
  carpeta y lo último que escribió. «Parar» pide confirmación y corta también los
  de administrador. Los que terminaron quedan detrás de un enlace.
- **Terminales:** ver, escribir o cerrar, y el interruptor «Cerrarlas al pausar».
- El motor manda el evento `jobs` solo cuando cambia algo que no sea el reloj; los
  segundos los cuenta la app. «Parar» es la orden `job_stop`, del dueño: Muse
  recibe después un aviso que dice que lo paró él y que no lo repita.

Las filas son `Controls/FoldRow`, el mismo listado que usa la página Rutinas.

La ventana de la app no se deja encoger por debajo de 560 × 760 (píxeles
independientes de la escala; `Win32.KeepAtLeast`, con el tamaño mínimo del
presentador de Windows App SDK): más pequeña, el chat y las pestañas se
desfiguraban. Nunca pide más que la pantalla en la que está, y se recalcula al
llevarla a otra con otra escala.

### Perfiles de permisos (`profiles.py`, `Profiles.cs`)

Arriba en **Permisos**, un desplegable cambia de una vez los seis permisos con
los que Muse actúa. Lo demás (chat, vigilancia, presencia, estado del PC) no lo
toca ningún perfil.

| Perfil | Comandos | Administrador | Ver pantalla | Ratón y teclado | Leer | Escribir |
|---|---|---|---|---|---|---|
| Solo mirar (`look`) | no | no | pregunta | no | pregunta | no |
| Preguntar todo (`careful`, lo de fábrica) | pregunta | no | pregunta | no | pregunta | pregunta |
| Trabajo (`work`) | sin preguntar | pregunta | pregunta | pregunta | sin preguntar | sin preguntar |
| Manos libres (`free`) | sin preguntar | pregunta | sin preguntar | sin preguntar | sin preguntar | sin preguntar |
| Mi perfil (`mine`) | lo que el dueño guardó con «Guardar como Mi perfil» | | | | | |

- **Solo el dueño cambia de perfil.** La app lo pide al motor (`set_profile`);
  no hay comando ni herramienta con la que Muse llegue ahí, y una prueba lo
  vigila.
- **Lo que amplía, se confirma.** Si el perfil elegido deja hacer más que
  ahora, un diálogo lista permiso por permiso de qué a qué cambia, con
  «Cancelar» por defecto. Si solo quita, se aplica al momento.
- **Todo o nada.** `Permissions.set_many` escribe los seis de una vez; con un
  permiso o un modo que no existe no cambia ninguno. Si falla el disco, lo que
  el perfil restringe queda restringido durante la sesión y nada se amplía.
- El perfil actual no se guarda: se deduce de los permisos. Si al tocar un
  interruptor dejan de coincidir con un perfil, el desplegable dice
  «Personalizado» y aparece «Guardar como Mi perfil»
  (`%LOCALAPPDATA%\MuseWindows\profiles.json`; un archivo dañado se ignora
  entero).
- Como administrador, ningún perfil pasa de «preguntar».

### Cómo estás ahora (`PermissionProfiles.PostureOf`)

La barra de arriba de **Permisos** está siempre a la vista y resume en una
línea lo que Muse puede hacer con los permisos de ahora, en cuatro niveles:
actúa solo (comandos o ratón sin preguntar), lee o cambia sin preguntar,
pregunta antes, o no puede nada. Dice también qué cambiar para dejarle menos.
Con «Sin preguntar durante un rato» abierto cuenta los permisos que rigen de
verdad en ese momento, no los guardados.

### Sin preguntar durante un rato (`free_while.py`, `FreeWhile.cs`)

Tener todo en «sin preguntar» es cómodo y se queda así para siempre. Esto lo
abre para una tarea y lo cierra solo.

- **Qué abre:** solo lo que está en «preguntar», y solo de `FREE_KINDS`
  (comandos, pantalla, ratón y teclado, leer, escribir, portapapeles, mandos
  del PC). Lo apagado sigue apagado. `system.admin`, `pc.power`, `ai.use`, los
  servidores MCP y todas las protecciones (frenos, carpetas, apps excluidas,
  modo aislado) quedan como están.
- **Dónde vive:** en la memoria del motor (`Permissions._free_until`, con el
  reloj monótono, para que cambiar la hora del PC no lo alargue ni lo acorte). No se
  escribe en disco: `as_dict()` sigue devolviendo lo guardado y
  `effective()` lo que rige. Cerrar la app lo acaba.
- **Cómo acaba:** al pasar el tiempo, cuando el dueño pulsa «Volver a
  preguntar ya» o al pausar a Muse. Al acabar sube `tightened` de esos
  permisos, así que lo que se empezó dentro de la ventana no continúa, y se
  olvidan las aprobaciones pendientes.
- **Quién lo abre:** solo la app, con la orden `{"op":"set_free","minutes":N}`
  (15, 30, 60 o 120). No hay ningún comando de Muse que lo abra, lo alargue o
  lo cierre; una prueba mira que `set_free` solo exista en `on_op`. Con Muse
  en pausa no se abre.
- **Lo que sabe Muse:** `device.help` le dice que es temporal, hasta qué hora,
  y que no pida alargarlo.
- **Lo que ve el dueño:** la tarjeta de Permisos con la hora a la que acaba,
  cuánto queda y lo que está abierto, y antes de abrirlo un aviso con la lista
  exacta. No se enseña en la mascota ni en la bandeja.
- **Motor y app no se contradicen.** El motor manda los segundos que quedan
  (`left`), no la hora, y la app los descuenta con un reloj que no cambia con
  la hora de Windows; la hora solo se calcula para enseñarla. Hasta la 0.1.143
  la app comparaba horas de pared, y en la madrugada en que se atrasa el reloj
  daba por cerrado un rato que seguía abierto y quitaba el botón de acabarlo
  (el motor respetaba el plazo). Ahora solo el motor lo da por cerrado: con el
  tiempo agotado, o si no se entiende lo que dice, la tarjeta lo cuenta y deja
  «Volver a preguntar ya». El motor mira cada 30 segundos si se acabó, para
  avisar enseguida cuando el PC vuelve de estar suspendido.

### Enseñarle un archivo a Muse (`ShowToMuse.cs`)

Dos caminos para lo mismo: dejar un archivo adjunto en el chat rápido sin
escribir su ruta. En ninguno se manda nada: lo manda el dueño.

- **Soltarlo sobre la mascota.** La ventana de la mascota acepta archivos
  (`DragAcceptFiles`, `WM_DROPFILES`).
- **«Enseñar a Muse» en el Explorador.** Un interruptor de Configuración,
  apagado de fábrica, escribe la entrada en
  `HKCU\Software\Classes\*\shell\ZendrhaxLink.Show` (solo este usuario, sin
  permisos de administrador; el desinstalador la quita). La entrada abre la
  app con `--show "archivo"`. Si la app ya estaba abierta, Windows le pasa la
  línea de órdenes a la que está en marcha; si no, arranca junto al reloj y
  abre solo el chat rápido.
- De la línea de órdenes solo se aceptan rutas enteras de este PC o de la red
  (`ShowToMuse.Usable`), como mucho 16, y el chat rápido adjunta las que
  existen. La primera imagen viaja como imagen y lo demás como ruta, igual
  que con el clip.

### Más de un Muse en el PC (`MuseAccounts.cs`)

- **Qué es de cada Muse:** la carpeta de vinculación (`state`, con el token,
  la identidad del dispositivo y las claves) y la del inicio de sesión del
  chat (`WebView2`). El Muse de siempre usa esas dos; otro usa
  `state-<id>` y `WebView2-<id>`, con un id de seis letras o cifras. Todo
  dentro de `%LOCALAPPDATA%\MuseWindows`.
- **Qué es del PC:** permisos, proyectos, rutinas, Actividad, copias,
  ajustes. El motor los busca en la carpeta de encima de la de estado
  (`config.state_dir().parent`), que no cambia.
- **Cómo se cambia:** `muse-accounts.json` guarda la lista y cuál se usa.
  `Paths.Muse` lo lee una vez al abrir la app; cambiar de Muse guarda el
  archivo y reinicia la app, así el motor y el chat nunca van cada uno con un
  Muse distinto. El motor no sabe que hay más de uno: solo recibe otra
  `MUSEGADGET_STATE_DIR`.
- **Lo que no puede pasar:** un id que no sean seis letras o cifras se tira
  al leer el archivo, y un «actual» que no esté en la lista vuelve al Muse
  de siempre, así que el archivo nunca lleva a una carpeta de fuera.
- **Cerrado para Muse:** `own_files.data_folder()` es la carpeta entera de la
  app, así que la vinculación de todos los Muse y `muse-accounts.json` están
  cerrados a sus herramientas de archivos, se use el que se use
  (`test_muse_accounts.py`). No hay ninguna orden de Muse para añadir,
  cambiar o quitar uno.
- **Añadir otro** reinicia la app con una carpeta de estado vacía: es la
  primera configuración de siempre (token y vinculación). El dispositivo
  tiene otra identidad y por tanto otro nombre de Bluetooth.
- **Quitar uno** borra sus dos carpetas de este PC. En la cuenta de ese Muse
  el PC sigue en Dispositivos hasta que el dueño lo quite allí.

### La ventana de permiso

Está pensada para quien no sabe leer un comando:

- El título dice qué quiere hacer Muse ("ejecutar un comando", "reemplazar un
  archivo tuyo", "hacer un cambio como administrador").
- "Muse dice que es para": el parámetro `reason` que Muse manda con el comando,
  una frase sin tecnicismos. Es la palabra de Muse, no una garantía; si no la
  manda, la ventana lo dice y enseña el comando abierto.
- "Ten en cuenta": avisos que el motor deduce del comando (`approvals.hints`):
  borra archivos, instala programas, descarga de internet, cambia la
  configuración de Windows, cierra programas, parte cifrada. Que no salga
  ninguno no significa que sea inofensivo.
- El comando exacto, entero, está en "Ver el comando exacto".
- "No volver a preguntarme por esto mismo" guarda la regla de siempre (ese
  comando exacto en esa carpeta, o leer ese archivo).

### Responder a los permisos desde el chat

Quien le escribe a Muse desde el teléfono no puede pulsar "Permitir" en el
PC. Con el interruptor "Responder a los permisos desde el chat" (Permisos;
viene apagado), el permiso se lo pide Muse en el chat, con sus palabras, y
el «sí» o «no» del dueño vale como el botón.

Con el interruptor apagado, si una pregunta caduca en la ventana del PC, la
negativa que recibe Muse añade que ese interruptor existe y dónde está, para
que se lo cuente al dueño (`_ANSWER_IN_CHAT` en `service_win.py`). Solo en ese
caso: no cuando el dueño dijo que no ni cuando ya lo tiene encendido. Muse
sigue sin poder encenderlo.

1. Con el interruptor encendido no sale la ventana de permiso, esté el dueño
   donde esté: el chat también está en la app del PC. Esperar primero a la
   ventana se probó y hacía lenta cada pregunta.
2. El motor no ejecuta el comando y se lo devuelve a Muse al momento
   (`asked_chat`), diciéndole que le pida permiso al dueño en el chat.
3. Muse se lo pide y el dueño responde. El motor lee esa respuesta él mismo,
   del chat (`chat_approval.py`); no vale lo que Muse diga que respondió.
   El rechazo y la ayuda le piden a Muse que, si su chat puede enseñar
   opciones que se tocan, ofrezca dos, solo "Sí" y "No", para responder con un
   toque. Es una instrucción al modelo, no una garantía.
4. Muse repite el comando, exactamente el mismo, y pasa una vez, o se niega.
   Tras un «sí», el rechazo, la ayuda y el propio resultado (`go_on`) le dicen
   que siga con la tarea en ese mismo turno. Antes no se decía, y un usuario
   avisó de que Muse se paraba tras cada permiso (incidencia n.º 2,
   2026-12-22). Es una instrucción al modelo, no una garantía, y no está
   comprobado que esa fuera la causa. Visto una vez con un Muse de verdad
   (2026-12-22, 0.1.141, en un chat lateral): tras el «sí» a un comando pidió
   el siguiente a los 3 s, sin que el dueño le dijera nada.

- **Quién responde.** Cada `message.user` del chat trae de qué aparato salió
  (`chat_context.device_id`) y, si se escribió en la app de Muse,
  `metadata.client_app_id`. Cuenta un mensaje escrito en la app de Muse, no
  uno de este PC ni de otro aparato del SDK (Muse puede hacer que un aparato
  escriba en el chat), cuyo texto entero sea «sí» o «no». La marca la pone el
  servidor con lo que dice el cliente (`x-app-id`): la del SDK (`musegadget`)
  se rechaza siempre, y el motor anota en su registro qué marca respondió,
  para fijar la lista de apps de Muse (`_OWNER_APPS`) con las reales.
- **Lo que no se ve entero.** Al escribir un archivo, Muse enseña en el chat lo
  que cambia o, si es nuevo, cómo empieza (`write_view`, 40 líneas). Si no cabe,
  el «sí» no vale, y tampoco si `file.write` reemplaza un archivo que ya existe: hace
  falta «sí, sin verlo entero», o decir que no y
  aprobarlo en el PC, donde «Ver el archivo entero» lo enseña todo.
- **La regla: lo último que Muse dijo en ese chat es la pregunta.** Vale igual
  en el principal y en los laterales, con una petición esperando o con varias
  (`_judge`). Un «sí» o un «no» del dueño se aplica a una petición solo si el
  último mensaje de Muse en ese chat anterior a él trae su referencia y ninguna
  otra (`_Said.asks`), y si, cuando cita un mensaje (`reply_to_message_id`), es
  justo ese. Si no, lo que esperaba en ese chat se
  olvida y Muse recibe otra referencia al repetir la orden. Hasta la 0.1.142 el
  principal no pedía referencia («el primer mensaje del dueño después de que
  Muse hablara») y un lateral solo miraba lo último que dijo Muse si esperaban
  varias: un «sí» a «¿quieres un resumen más largo?» aprobaba el volumen que
  seguía esperando (lo encontró una revisión externa el 2026-12-22 en un chat
  lateral; al reproducirlo salió también en el principal).
  - Cuenta como dicho un mensaje de Muse desde su primer trozo de texto, si solo
    trae botones (`widgets`) o si llega entero al final. Uno vacío no cuenta, ni
    una fila del historial que el chat no enseña (`visibility`).
  - Si el dueño escribe otra cosa, la petición se olvida y su referencia deja de
    valer. Visto con un Muse de verdad (2026-12-22, en el principal): Muse volvió
    a preguntar con la referencia vieja, sin repetir la orden, y un «sí» a eso
    no habría aprobado nada. Ahora el rechazo y la ayuda le dicen que antes de
    volver a preguntar repita la orden y use la referencia que reciba.
  - Si Muse pregunta sin la referencia, el «sí» no cuenta y no hay cómo unirlo a
    nada. Visto con un Muse de verdad (2026-12-30): preguntó por el portapapeles
    sin ponerla, el dueño dijo «sí» dos veces y, como el rechazo era siempre el
    mismo, Muse repetía la pregunta igual. Ahora se apunta (`_miss`) y el rechazo
    siguiente empieza por ahí: que la respuesta no contó porque faltaba la
    referencia, que fue fallo suyo y que la ponga. No aprueba nada.
  - Una cita a cualquier otro mensaje no aprueba nada, se conozca o no: del
    chat solo se sigue lo que Muse dice mientras algo espera (`SIDE_MESSAGES`
    mensajes), así que uno anterior a la petición no se conoce. Antes solo se
    descartaba la cita a un mensaje conocido, y un «sí» que citaba una pregunta
    anterior a la petición la aprobaba (revisión externa del 2026-12-22, sobre
    el arreglo sin publicar). Lo ilegible tampoco vale (`UNREADABLE`). Sin cita,
    el campo llega vacío. Visto con un Muse de verdad (2026-12-22, principal):
    citar otro mensaje no aprobó, y citar la pregunta sí.
  - Los botones de una pregunta vieja se pueden seguir pulsando, y su «Sí» llega
    como un mensaje escrito, sin cita. En esa misma prueba aprobó la petición
    nueva. De qué mensaje es el botón viene en `metadata.message_origin`
    (`kind` `options_widget`, `message_id`); ahora se le aplica la misma regla
    que a una cita (`ChatMessage.tapped`), y un origen que no se entiende no
    vale.
  - Visto con un Muse de verdad, con todo lo anterior puesto (2026-12-22, el
    volumen). En el principal: el botón viejo no aprobó y el de la pregunta sí;
    dos preguntas seguidas (volumen y resumen) y un «sí», no aprobó; el botón
    «No» negó. En un lateral: ni la cita a otro mensaje ni el botón viejo
    aprobaron. El registro dice por qué no contó cada una. El «sí» que cita la
    pregunta se vio en el principal antes del arreglo de los botones.
  - El orden es el de la hora de comienzo del servidor (`started_at_ms`) y, si
    falta, el de llegada. Un «sí» que llega tarde se compara con lo que Muse
    había dicho antes de su hora, no con lo último que se oyó.
  - Muse corta la escucha de vez en cuando. Al volver a escuchar
    (`listening_again`) se borra lo último oído, porque en el hueco pudo decir
    otra cosa. En el principal lo resuelve el historial (`_read_history`), con
    la misma regla, y si se oyó algo que él aún no trae, manda lo que se oyó.
    De un lateral no se sabe leer el historial: el «sí» no cuenta y se vuelve
    a preguntar.
  - Límite: un mensaje que junta el permiso y otra pregunta no se puede separar.
    El rechazo y la ayuda le piden a Muse que no lo haga y que no escriba nada
    después; es una instrucción al modelo, no una garantía.
  - `test_chat_consent.py` forma todas las conversaciones cortas (de hasta 3
    pasos, o 4 con una sola petición en un chat) y compara lo que decide el
    motor con la regla escrita aparte: 3 120 con una petición, en un chat
    lateral y en el principal en directo, por el historial y por los dos; 1 884
    con la misma en tres chats; 3 615 con dos peticiones; 8 496 con un corte
    en cada sitio posible; 9 516 citando o pulsando botones (de la pregunta, de
    lo anterior, de antes de la petición, algo propio o algo ilegible), y 6 692
    con citas, botones y cortes. `ZL_CONSENT_DEPTH=4` añade un paso más (unos 40 s);
    también pasó. Rompiendo la regla a propósito de ocho formas, las pruebas
    fallaron las ocho veces; y otras ocho con las citas y los botones. Todo eso,
    con dobles de Muse.
- **En qué chat se pregunta.** Un chat
  lateral es otra conversación en paralelo, y un «sí» dicho en una no puede
  aprobar lo que se pidió en otra. Hasta la 0.1.137 el motor no leía los chats
  laterales: la petición se quedaba esperando y tapaba a las demás (incidencia
  n.º 2, reproducida en el PC del autor el 2026-12-21). Ahora:
  - Cada petición en espera lleva una referencia nueva (`new_reference`, como
    `ZL-47K9M`), que el rechazo `asked_chat` le da a Muse para que la ponga al
    final de su pregunta, esté en el chat que esté (`_WITH_REFERENCE` en
    `service_win.py`, y la ayuda). No es un secreto: distingue esa petición de
    cualquier otra cosa que se diga en cualquier chat.
  - Los eventos de un chat lateral no llegan con los del chat principal: hay
    que suscribirse a él (`subscribe_chat(session_id)`). `chat_shapes.SideChats`
    recuerda los que se han movido en las últimas 6 horas (por los avisos
    `sessions.updated` que sí llegan con el chat principal). Mientras algo
    espera, `WindowsService._follow_side` escucha los 3 más recientes y pasa
    lo que llega a `ChatApprovals.take_side`; deja de escuchar en cuanto nada
    espera, a los 15 minutos o al cortarse la conexión.
  - `take_side` solo lee filas que son de ese chat (`is_thread` cierto y su
    `session_id`; llegan con `transcript_surface` «main_chat»). Junta el texto
    de cada mensaje de Muse según llega (`delta.text_append`, los últimos
    20 000 caracteres, en memoria y solo mientras algo espera) y, si trae la
    referencia (`mentions`: con guion o sin él, en mayúsculas o no), ese chat
    queda como el de la pregunta. El primero gana.
  - La respuesta es el siguiente `message.user` del dueño en ese mismo chat,
    con las reglas de siempre: escrito en la app de Muse, no por este PC ni
    por un aparato del SDK, entero «sí» o «no», posterior al comienzo del
    mensaje de Muse (`metadata.started_at_ms`) y no mientras el PC tecleaba.
    Si escribe otra cosa, lo pendiente se olvida.
  - En cuanto la referencia aparece en un chat, ningún otro decide esa petición
    ni la borra, ni en directo ni al leer el historial (`_Question.place`).
    Hasta la 0.1.140, un «sí» o un «no» a otra cosa en el principal decidía lo
    preguntado en un lateral.
  - Sin la referencia, ningún chat cuenta para nada, y lo que llegue de
    un chat lateral por la suscripción del chat principal se sigue descartando.
  - En el registro queda que Muse preguntó en un chat lateral y qué se
    respondió; nunca un texto, la referencia ni de qué chat se trata (los
    chats se nombran «#1», «#2»).
  - Límites: es una instrucción al modelo; si Muse no escribe la referencia,
    la respuesta no se lee y hay que pedirlo desde el chat principal. Tampoco
    se lee en un chat lateral del que el motor no haya sabido nada desde que
    arrancó (basta escribir en él). Probado con dobles de Muse y visto una
    vez con un Muse de verdad (2026-12-21, en el PC del autor): la orden quedó
    en espera, Muse escribió la referencia a los 2 s, el dueño contestó a los
    13 s y la orden se ejecutó; el motor escuchó 23 eventos y dejó de escuchar
    al momento. El 2026-12-22 (0.1.141), un «sí» en el principal con una orden
    esperando en un chat lateral no la aprobó. Ese día, con la 0.1.142, el
    volumen se permitió desde el principal mientras una orden esperaba en un
    chat lateral, y la orden siguió esperando. Sin probar con un Muse de
    verdad: contestar después la del chat lateral, un «sí» allí desde los
    últimos arreglos, un «no» allí, dos chats laterales a la vez y la app del
    móvil.
- **Cuándo.** Tiene que ser el primer mensaje del dueño después de la pregunta,
  según la hora del servidor. Si el dueño escribe otra cosa, lo pendiente se
  olvida y Muse tiene que volver a pedirlo.
- **Una respuesta, una petición.** Una pregunta que ya está atada a un chat
  lateral (el PC vio allí su referencia) no tapa a las demás: solo se contesta
  allí. Hasta la 0.1.141 las tapaba, y una pregunta sin contestar en un chat
  lateral dejaba sin permisos al principal (visto el 2026-12-22). Dos en el
  mismo mensaje no las aprueba ningún «sí». Si Muse repite desde otro chat algo
  que ya está atado, se le dice que solo vale allí (`tied`).
  Con las demás solo puede esperar una a la vez. Así que mientras
  Muse tiene una pregunta hecha en el principal, cualquier otra cosa que necesite
  permiso se rechaza sin guardarla (`busy_chat`) y tendrá que pedirla después,
  con su propia pregunta. Lo mismo durante 60 s si aún no consta que haya
  preguntado: su pregunta puede estar llegando. Hasta la 0.1.47, un «sí» valía para todo lo que
  estuviera pendiente.
- **Para lo que se pidió, entero.** La petición se identifica con una huella
  del comando y de todos sus parámetros (`approvals.exact_of`), también el
  contenido de un archivo que el permiso enseña recortado. Si Muse repite
  algo distinto, aunque se vea igual, hay que volver a pedirlo. Solo queda
  fuera `reason`, que es lo que Muse cuenta y no se ejecuta.
- **Nada pendiente sobrevive a un cambio.** Apagar el interruptor, cambiar un
  permiso o un perfil, o pausar a Muse borra lo que esperaba respuesta y los
  «sí» sin usar.
- **Límites.** No guarda "no volver a preguntarme" (salvo la primera vez de una herramienta MCP cuyo
  servidor ya está en «Permitir»), y para `system.admin`
  hace falta además un segundo interruptor, "Aprobar también administrador
  desde el chat" (`chat.approve.admin`, apagado de fábrica): donde Windows
  eleva sin avisar, ese «sí» es lo único que queda entre Muse y el sistema. Lo pendiente caduca a los 15 minutos y un «sí» sin usar, a
  los 10. En Actividad queda como "Lo permitiste desde el chat".
- **Qué se aprueba.** El dueño lee lo que Muse le cuenta, no el comando. El
  «sí» vale para lo que el motor tenía pendiente, exacto, pero el motor no
  puede comprobar que Muse lo haya descrito bien. También depende de que el
  servidor de Muse diga de verdad quién escribió cada mensaje. Es menos
  seguro que responder en el PC, y la app lo dice al encenderlo.
- **Por qué no pregunta el PC.** Se probó (2026-12-10): lo que manda un
  aparato sale en el chat como escrito por el dueño, y el servidor no lo
  entrega hasta que Muse acaba su turno; la pregunta llegaba cuando el
  comando ya había caducado.

Estado (2026-12-10): probado con Muse de verdad (pidió permiso, el dueño
respondió «sí» y el comando repetido se ejecutó). Los mensajes de Muse llegan
en directo sin hora, así que la respuesta se confirma leyendo el historial
cuando Muse repite el comando. Cada comando distinto necesita su «sí». El
registro del motor (`chat approval: ...`) dice qué pasó en cada paso.

### Lo que es de la propia app (`own_files.py`)

En `%LOCALAPPDATA%\MuseWindows` están los permisos, las reglas de «permitir
siempre», la pausa, el token, las claves del dispositivo, la sesión del chat y
Actividad. Quien escriba ahí se da permisos sin pasar por ninguna ventana (lo
avisó un usuario el 2026-12-14, junto con el fallo del guardia de ventanas).
Lo que hay:

- **Los comandos de archivos lo rechazan siempre.** `file.read`, `file.text`,
  `file.glob`, `file.grep`, `file.write`, `file.edit`, `file.create` y
  `file.restore` devuelven un error si la ruta cae en esa carpeta, diga lo que
  diga el permiso, y antes de validar o preguntar nada. Escribir en la carpeta
  donde está instalado el programa se rechaza igual (el motor es código que se
  puede cambiar). La ruta se compara resuelta (enlaces, mayúsculas, `\\?\`,
  nombres cortos, otra entrada a la misma carpeta) y las búsquedas desde más
  arriba no entran. Excepción: leer la salida larga de un comando
  (`long_output`). En Actividad queda como «Bloqueado: es de la propia app».
- **Un comando que nombre esa carpeta se pregunta siempre en el PC**, aunque
  los comandos estén en «sin preguntar»: nunca por el chat ni con «permitir
  siempre», y la ventana lo dice. Solo lee el texto del comando: es un freno,
  no un muro.
- **Sello.** Lo que la app guarda (permisos, reglas, pausa) deja al lado la
  huella de lo guardado (`.seal`). Cada 3 s se compara el archivo con lo que
  la app tiene en memoria: si alguien lo cambió, se repone, se anota en
  Actividad y sale un aviso de Windows. Al arrancar, si el archivo no es el
  que la app selló, se cambió con la app cerrada: los permisos vuelven a los
  de fábrica, las reglas se quitan y la pausa se queda puesta, y se avisa. Un
  archivo sin sello (de una versión anterior) se acepta y se sella. Un sello
  que está y no se deja leer (`own_files.seal_state` → `unreadable`, tras
  cuatro intentos) no es «sin sello»: cuenta como cambiado. En los permisos,
  de ese archivo se conserva solo lo que restringe frente a lo de fábrica
  (`Permissions._kept`), para no reabrir una carpeta cerrada por un fallo de
  lectura, y la app lo dice con otro texto (`permissions_unread`).
- **Sin ratón ni teclado mientras un permiso espera en el chat.** Con el
  ratón y el teclado en «sin preguntar», Muse podría teclear el «sí» en un
  chat abierto en el navegador, que llega como escrito por el dueño. Mientras
  haya una pregunta esperando, `screen.input` no se ejecuta; y un «sí» que
  llega a la vez que el PC teclea no cuenta.
- **La ventana de la app** tampoco se fotografía por su título
  (`screen.capture`), igual que no se lee ni se pulsa.

**Lo que no impide.** Con «Ejecutar comandos» en «sin preguntar», Muse actúa
con el usuario de Windows del dueño: puede escribir en esa carpeta escondiendo
la ruta, rehacer el sello o cambiar Actividad. La app lo dice al quitar la
pregunta («…puede cambiar cualquier archivo de este PC, incluidos estos
permisos») y en la portada. Cerrarlo de verdad exige separar el motor en un
servicio de Windows con otro usuario.

**El riesgo queda a la vista.** No se dice solo al encenderlo: mientras los
comandos o el ratón y el teclado estén en «sin preguntar», la página Permisos
lleva arriba un aviso fijo (`PermissionProfiles.Risk`) con lo que puede pasar
y si el freno sigue puesto. Los diálogos de «sin preguntar», el de cambiar de
perfil y la descripción de «Trabajo» y «Manos libres» dicen lo mismo. La
portada lo plantea como lo que es: el riesgo de dejar actuar a cualquier IA
sin revisarla, no algo propio de esta app.

### El freno: lo que no tiene vuelta atrás (`brake.py`)

Con «Ejecutar comandos» en «sin preguntar» nadie ve el comando antes de que se
ejecute, y las copias de 14 días solo cubren lo que Muse cambia con sus
herramientas de archivos: lo que borra un comando no tiene copia. Por eso hay
comandos que se preguntan aunque el permiso diga que no:

- **Borrar en bloque** (`Remove-Item -Recurse`, `rm -r`, `rd /s`, `del /s`, un
  borrado con comodines, o uno que recibe por tubería lo que borra) cuando el
  destino no está dentro de un proyecto del dueño (página Proyectos) ni de la
  carpeta temporal. Borrar `node_modules` o `build` dentro de un proyecto no
  frena; borrar el proyecto entero, sí. Se sigue la carpeta de trabajo (`cwd`,
  `cd`) y se resuelven `~`, `$HOME` y las variables de entorno; una ruta que
  no se sabe leer (`$carpeta`, otro intérprete como WSL o bash) frena.
  También `[IO.Directory]::Delete`, `rmtree` y `robocopy /MIR`.
- **Discos y arranque:** `Format-Volume`, `format X:`, `Clear-Disk`,
  `diskpart`, `bcdedit`, `cipher /w`, borrar puntos de restauración.
- **Registro:** `reg delete` de una clave entera, `Remove-Item` sobre `HKCU:`.
- **Desinstalar:** `winget`/`choco`/`scoop uninstall`, `msiexec /x`,
  `Remove-AppxPackage`, quitar componentes de Windows.
- **Cuentas:** `Remove-LocalUser`, `net user … /delete`.
- **La Papelera:** `Clear-RecycleBin`.
- **git:** `reset --hard`, `clean -f`, `push --force`.

Se pregunta como cualquier permiso (ventana del PC o chat), con el motivo en
primer lugar, y un «permitir siempre» no lo cubre ni se ofrece. Lo que no
frena queda como estaba: `taskkill`, `pip uninstall` o borrar un archivo
suelto solo llevan la nota de `caution.py`. Mandar una carpeta a la Papelera
no frena, y la ayuda de Muse le da la receta: es la salida con vuelta atrás.

El interruptor es `system.brake` («Preguntar siempre lo que no tiene vuelta
atrás», en Permisos › Acciones). Viene encendido, ningún perfil lo toca y
apagarlo pide confirmación.

**Lo que no ve.** Solo lee el texto del comando: un script que borra por
dentro, un programa propio o un comando armado con variables pasan. Frena el
error, que es lo corriente; no a quien quiera saltárselo.

### El freno de los botones (`press_brake.py`)

Con el ratón y el teclado en «sin preguntar», un clic en algo que borra, empieza de
cero, envía, publica, compra o paga se le pregunta al dueño igual, en el PC o en el
chat. El interruptor es `screen.brake` (Permisos › Acciones), encendido de fábrica y
aparte del de los comandos: quien no quiera que se le pregunte por cada «Enviar» no
tiene que quitar el otro. Ningún perfil lo toca.

- **Con número de elemento**, el nombre ya se sabe de la lectura: se pregunta antes de
  mover nada. Justo antes de pulsar se comprueba, como siempre, que sigue siendo ese.
- **Por píxeles**, se mira con el ratón ya encima y antes de pulsar: el control que haya
  debajo o, si está dibujado, el texto reconocido más cercano (0,1 s o 0,4 s), con las líneas que
  tenga pegadas encima y debajo: en una fila de menú, el título y su explicación son un botón. Se
  lee un primer plano del clic, ampliado al doble, y la ventana entera si ahí no hay nada o es un «Aceptar»
  (una foto encogida pierde líneas enteras). Una palabra
  mal reconocida («Ace ptar») se corrige solo si es de las que deciden algo. El registro dice qué miró y
  si pregunta, nunca lo que ponía. Si es de
  los que se preguntan no se pulsa, el motor pregunta en ese momento y, con un sí, repite
  la petición. El sí vale para ese botón: si entonces pone otra cosa, se pregunta otra vez.
- **Con los permisos en el chat**, mientras se espera la respuesta no se usa el ratón ni el teclado, salvo
  para repetir ese mismo clic: es entonces cuando el PC lee el «sí» y lo pulsa, una vez.
- **A mitad de una lista de pasos** se para ahí, y a Muse se le dice qué quedó hecho.
- **«Aceptar», «Sí», «OK»** solo cuentan si alrededor se avisa de una pérdida («no se puede
  deshacer», «¿borrar…?»).
- También Mayús+Supr, e Intro o Espacio si el foco de la última lectura está en un botón de
  esos.

**Lo que no ve.** Otro idioma, un icono sin nombre, un atajo, un Intro que envía un
mensaje, o un clic dado desde un comando. Y necesita el permiso de ver la pantalla: si está
desactivado, no mira. Frena el error, no a quien quiera saltárselo.

### Usar otras IA (`other_ai.py`)

Muse puede lanzar `claude`, `codex` u `ollama run`, o escribir en la ventana de una de
ellas. Lo que esa IA haga después no pasa por aquí, así que tiene su propio permiso,
`ai.use`: preguntar (de fábrica), sin preguntar o bloqueado. Se suma al de comandos y al
de ratón y teclado, no los sustituye.

- **En preguntar**, se pregunta cada vez, aunque el permiso de abajo esté en «sin
  preguntar»: no lo cubren «permitir siempre», el rato sin preguntar ni un proyecto libre.
- **Bloqueado** se rechaza sin preguntar y a Muse se le dice por qué. También no arranca
  un servidor MCP cuyo programa sea otra IA (`Hub.program`).
- **En un comando** se mira qué programa arranca cada instrucción (`brake._statements`),
  también dentro de `cmd /c`, `powershell -Command`, `wsl`, `Start-Process`, `npx`, `uvx`,
  `docker`, un enlace (`claude://`), una llamada a su dirección y un script local que
  nombre (hasta 64 KB). `CLAUDE.md`, `claude --version` o un mensaje de commit que la
  nombre no cuentan.
- **En una terminal** (`muse-session`) donde quedó una abierta, lo que se le envía cuenta.
  Se recuerda en memoria: reiniciar el motor lo olvida.
- **En una ventana** cuenta por su programa y solo al actuar: leerla o fotografiarla va
  por el permiso de pantalla. Si se descubre al llegar a ella, no se toca nada, se pregunta
  y, con un sí, se repite (`HeldAi`, como el freno de los botones).

- **Nunca para tocar esta app** (`about_app`). Se lee el encargo: el texto del comando y su
  carpeta, los scripts y documentos que nombra, lo que los pasos escriben o pegan y los
  textos de una llamada MCP. Si nombra la carpeta de datos o la del programa, o un archivo
  de ajustes junto al nombre de la app, se rechaza en cualquier modo (`Decision.PROTECTED`).
  Si solo nombra Zendrhax Link, la pregunta lo avisa: puede ser trabajo sobre su código, que
  es otra carpeta. Un documento que la nombra, igual.
- **«Sin preguntar» es sin preguntar.** De la 0.1.156 a la 0.1.159 nombrar Zendrhax Link se
  preguntaba también así, y el freno de los botones paraba además el envío: con todo en
  «permitir», cada mensaje a otra IA costaba una o dos preguntas (visto el 2026-12-30). Ahora
  ninguna. Solo el botón de mandar lo escrito (`press_brake.message`) y solo si la ventana,
  mirada también al ir a pulsar, es de otra IA (`_all_to_an_ai`, `_is_ai`): publicar, borrar o
  comprar en ella se sigue preguntando, y «Enviar» en otro programa también.
- **A Muse se le recuerda** (`RULE`) en cada pregunta por el chat y en cada resultado.

**Lo que no ve.** Un encargo sobre la app que no la nombre, que vaya a trozos en varias
órdenes o que esté en un archivo que el comando no nombra; de lo pegado, solo el principio.
Una IA con otro nombre, un programa propio que lance una por dentro, la
integrada en un editor (VS Code, Cursor) y las que se abren en el navegador.

### Sesiones (`muse-session`)

`system.run` arranca un PowerShell nuevo cada vez y dura 10 minutos como mucho.
`muse-session` le da a Muse una terminal que conserva carpeta, variables y
programas en marcha, trabajos en segundo plano y la forma de contestar a lo que
un programa pregunte. No añade comandos al protocolo: Muse lo escribe dentro de
un `system.run` normal, así que pasa por los mismos permisos, la misma ventana
de aprobación y el mismo registro de actividad.

| Orden | Qué hace |
|---|---|
| `muse-session start [nombre] [-Cwd carpeta]` | Abre una sesión |
| `muse-session send <nombre> '<texto>' [-Wait s]` | Ejecuta el texto; si ya hay algo en marcha, se lo escribe como respuesta |
| `muse-session run '<comando>' [-Name n] [-Wait s]` | Un comando en segundo plano; la sesión se cierra al acabar |
| `muse-session read <nombre> [-Wait s] [-All] [-Tail n]` | La salida nueva desde la última lectura |
| `muse-session list` / `stop <nombre>` / `stop -All` | Ver y cerrar |

- Cada sesión es un proceso suelto (el anfitrión) con un PowerShell dentro; la
  salida va a `sessions/<nombre>/output.log`, junto a la carpeta de estado.
- El comando viaja en un archivo y PowerShell avisa al terminarlo: la entrada
  queda libre para las respuestas y la orden sabe cuándo acabó y con qué código.
- Las sesiones viven lo que vive el motor: se cierran al salir de la app, al
  reiniciar el motor y si el motor muere. Ocho abiertas como mucho.
- Estas sesiones hablan con PowerShell por tuberías, sin consola: para un
  programa de pantalla completa o que lee teclas está la terminal de abajo.
- Muse lo aprende de la guía del dispositivo (`data/guide.md`) y de la
  descripción de `system.run`.

#### Una terminal de verdad (`-Tty`)

Un editor, un menú con flechas, un paginador o un programa que lee una clave
necesitan una consola. `muse-session start <nombre> -Tty` abre el PowerShell
dentro de una pseudoconsola de Windows (ConPTY, Windows 10 1809 o posterior):

| Orden | Qué hace |
|---|---|
| `muse-session start <nombre> -Tty [-Cols 120] [-Rows 30] [-Cwd carpeta]` | Abre la terminal |
| `muse-session send <nombre> '<texto>' [-NoEnter] [-Wait s] [-Until '<texto>']` | Teclea el texto y pulsa Enter |
| `muse-session keys <nombre> <tecla> [<tecla> ...]` | Pulsa teclas: `enter`, `esc`, `tab`, flechas, `f1`…`f12`, `ctrl+c`, `alt+x`… Lo que no es una tecla se teclea tal cual: `keys vim esc ':wq' enter` |
| `muse-session read <nombre> [-Wait s] [-Until '<texto>']` | La pantalla ahora |
| `muse-session resize <nombre> [-Cols n] [-Rows n]` | Cambia el tamaño de una terminal abierta |

- `terminal.py` tiene las dos piezas, solo con la biblioteca estándar: `Pty`
  (ConPTY con `ctypes`) y `Screen`, que interpreta las secuencias de terminal
  y mantiene qué hay en cada celda: cursor, borrados, zona de desplazamiento,
  pantalla alternativa de los programas de pantalla completa, caracteres
  anchos. Contesta a las preguntas habituales del programa (posición del
  cursor, tipo de terminal).
- Cada respuesta trae las líneas que salieron por arriba desde la última
  lectura (el historial, en `output.log`) y después la pantalla tal como está,
  con la posición del cursor.
- Aquí no hay "comando terminado": la respuesta llega cuando la pantalla lleva
  un momento quieta (1,5 s) o cuando aparece el texto de `-Until`.
- El anfitrión se crea en su propio grupo de procesos, que ignora Ctrl+C y lo
  hereda a sus hijos; `Pty` lo vuelve a activar para que `ctrl+c` pare lo que
  haya dentro.
- **Resaltado, no colores:** la pantalla es texto. De los colores solo se
  guarda qué texto está resaltado (vídeo inverso o color de fondo), que es
  como un menú marca la opción elegida; va debajo de la pantalla como
  `highlighted: line 3 "Guardar"`. No hay ratón: se maneja con teclas.
- **El dueño la ve desde la app:** la página «En marcha» lista las sesiones (el motor manda el evento `sessions` cuando
  cambian) con "Ver" y "Cerrar". "Ver" abre `TerminalWindow`: la misma
  pantalla que lee Muse, refrescada cada 0,7 s (`session_screen`), una caja
  para escribir (`session_type`), "Parar (Ctrl+C)" y cerrar (`session_stop`).
- **Claves:** una petición de contraseña se ve y se puede contestar, pero lo
  que Muse teclea queda en el registro de actividad; la ayuda le dice que no
  teclee las contraseñas del dueño y que le avise. El dueño la escribe en la
  ventana de la terminal con "Ocultar lo que escribo": eso no pasa por Muse
  ni queda en Actividad.
- Lo tecleado viaja al anfitrión por `input.jsonl`; el anfitrión lo pisa con
  espacios en cuanto lo lee, para que no quede escrito en el disco.

Estado (2026-12-09): el motor conecta y se registra con Muse, y Muse ya ha
ejecutado comandos aprobados en este PC. Se registra con `platform: "linux"`
(valor fijo del SDK); la guía le dice a Muse que es Windows y usa PowerShell.

## La app (`app/`)

WinUI 3 sin empaquetar, con el Windows App SDK incluido. Compilar y abrir:

```powershell
dotnet build app -c Debug
app\bin\x64\Debug\net10.0-windows10.0.22621.0\win-x64\ZendrhaxLink.exe
```

- Lanza el motor (`engine\.venv\Scripts\python.exe -m musewin serve`) y lo
  reinicia si se cae. Busca `engine/` subiendo desde el `.exe`, o en la
  variable `MUSEWIN_ENGINE_DIR`. Si la app se cierra, el motor se detiene solo.
- Icono en la bandeja: clic para abrir, clic derecho para el menú (sigue el
  modo claro u oscuro de Windows). Cerrar la ventana la deja en la bandeja;
  "Cerrar Muse" la cierra de verdad. `--tray` arranca sin abrir la ventana.
- Enlaces del chat (`ChatLinks.cs`): un enlace externo que el chat abre en
  ventana nueva va al navegador predeterminado, donde el dueño tiene sus
  sesiones. Se quedan en la app las páginas de Muse y de cuenta de Meta
  (`muse.ai`, `meta.com`, `meta.ai`, `facebook.com`, `instagram.com` y sus
  subdominios), las ventanas que piden medidas (los diálogos de inicio de
  sesión), las que el dueño no pidió y todo lo que no sea http(s). La
  navegación dentro de la propia página no se toca.
- Memoria: lo que más ocupa es el navegador del chat (WebView2, 400–600 MB con
  muse.ai abierto). Con la ventana cerrada un minuto, la app lo suelta y se
  queda en unos 200 MB entre app y motor; al reabrirla, el chat se vuelve a
  cargar.
- Notificaciones: cuando Muse escribe y su chat no está delante, sale un aviso
  de Windows (se apaga en Configuración). El motor se entera escuchando el chat
  (`subscribe_chat` del SDK), sin mandar nada, y arma cada respuesta a partir
  de sus trozos igual que el SDK. En `engine.log` quedan las líneas
  `chat messages: …` (nombres de eventos, nunca su contenido). Son
  notificaciones modernas (`Toasts.cs`): con "No molestar" quedan en el centro
  de notificaciones.
- Idioma: español, inglés y japonés, a elegir en Configuración (por defecto, el
  de Windows; si no es ninguno de los tres, inglés). Cambiarlo reinicia la app.
  Las horas van en formato de 12 horas (de 24 en japonés) y las fechas en el
  orden del idioma. El japonés llegó en la 0.1.161, hecho con IA por un
  colaborador. Aún no cubre la guía de vinculación (sale en inglés), lo que el PC
  escribe en el chat (`notices.py`) ni contestar 「はい」 o 「いいえ」 a un permiso.
- Ventana principal, con menú a la izquierda: **Inicio** (la conexión, lo que espera tu permiso, lo último que hizo Muse y el perfil, que se puede cambiar ahí con la misma confirmación), **Chat con Muse** (muse.ai en WebView2, con el menú recogido a los iconos para dejarle el sitio,
  sesión en `WebView2` dentro de la carpeta de datos), **Actividad** (qué
  pidió Muse y qué pasó, sin nombres técnicos; con buscador y filtros por fecha, tipo de acción y resultado sobre las últimas 2000 acciones; en páginas de 50, y lo que llega mientras miras una página antigua espera a que vuelvas a la primera), **Permisos** (un selector
  «Bloquear / Preguntar / Permitir» por tipo de acción; quitar la pregunta pide
  confirmación; "Actuar como administrador" y "Usar el ratón y el teclado" vienen apagados; también las terminales que Muse
  tiene abiertas y lo aceptado para siempre), **Proyectos** (las carpetas donde trabajas, para que Muse sepa dónde está cada cosa, y qué puede hacer en cada una), **Vigilancia** (de qué se entera Muse sin que se lo digan: los
  avisos del PC, lo que vigila por su cuenta y lo que Muse le tiene encargado) y **Configuración** (iniciar con Windows, seguir en segundo
  plano, avisos de mensajes, idioma, volver a conectar, token y vinculación, desvincular, cerrar Muse).
- Tema claro, oscuro o el de Windows, desde la barra de título o Configuración (`AppSettings.ApplyTheme`). Los avisos
  no heredan el tema de la ventana: se abren siempre con `ShowThemed()`, y los colores propios se piden con `LinkBrush()`.
- **Conexión**: está siempre en el menú y se abre sola en un PC sin configurar. Paso 1, guardar el
  token SDK (se pega en una casilla oculta; el motor lo valida y lo guarda, no
  se registra). Paso 2, la vinculación: un asistente enseña los cinco pasos
  (WSL, un Linux propio, usbipd, permiso para prestar el Bluetooth y vincular),
  hace los que falten al pulsar un botón y pide confirmación antes de prestar
  el Bluetooth (ver "Emparejado"). La guía para hacerlo a mano
  (`docs/vincular.html`, o `docs/pairing.html` en inglés) y "Ya lo hice a mano,
  comprobar" siguen ahí.
- Iniciar con Windows escribe la app con `--tray` en la clave `Run` del
  usuario; no necesita administrador.
- Ventana de permiso: siempre encima, explica la petición sin tecnicismos
  (ver "La ventana de permiso"), con "No permitir" y "Permitir una vez" ("Permitir siempre" al marcar la casilla). Cerrarla es
  no permitir.

| Archivo | Qué hace |
|---|---|
| `Program.cs`, `App.xaml.cs` | Arranque, una sola instancia, bandeja y ventanas de permiso |
| `EngineClient.cs` | Proceso del motor y sus mensajes |
| `MainWindow.xaml` | Barra de título, menú lateral y el chat |
| `Views/` | Las páginas Inicio, Conexión, la guía de vinculación, Actividad, Permisos, Proyectos, Vigilancia y Configuración |
| `Controls/` | `SettingCard` (una fila de ajustes) y `PermissionCard` (un permiso con su selector) |
| `AppSettings.cs`, `SettingsFile.cs` | Inicio con Windows, segundo plano, avisos, idioma y actualizaciones; cómo se lee y se guarda su archivo |
| `Updater.cs` | Actualizaciones: consulta la última versión publicada en GitHub, baja su instalador, comprueba su huella y lo ejecuta |
| `Loc.cs`, `Strings.En.cs`, `Strings.Ja.cs` | El idioma: los textos se escriben en español y los otros dos los traducen al inglés y al japonés |
| `Toasts.cs` | Notificaciones de Windows |
| `ApprovalWindow.xaml` | La pregunta al usuario |
| `TrayIcon.cs`, `Win32.cs` | Icono de bandeja con la API de Windows |
| `ScreenBorder.cs` | El borde de color mientras Muse usa la pantalla |
| `ScreenPointer.cs`, `PointMark.cs` | El recuadro y el letrero de lo que Muse señala; dónde va cada uno |
| `MuseCursor.cs`, `CursorArt.cs` | El cursor de Muse; cómo se dibujan la flecha, el aro y la mascota recortada |
| `DeskMascot.cs`, `MascotMood.cs` | La mascota suelta en el escritorio: clic, menú y arrastre; qué animación le toca |
| `QuickChatWindow.xaml`, `QuickTalk.cs` | El chat rápido: el globo, y lo que se dice en él |
| `QuickChatWindow.Extras.cs`, `ChatPicture.cs` | Lo que se adjunta, y las imágenes, enlaces y botones de Muse |
| `VideoFrames.cs` | Los cuadros de un vídeo corto, con Media Foundation |
| `MusePicture.cs` | Abre la imagen y las animaciones de la mascota con los códecs de Windows |
| `Overlay.cs` | Las ventanas que solo se ven, comunes al borde, al cursor y a lo que se señala |
| `tools/make_icon.py` | Genera `Assets/zendrhax-link.ico`, el icono propio de la app (una Z con dos eslabones, en los colores de Zendrhax) |

**Textos nuevos.** Se escriben en español, en el `.xaml` o con `Loc.T("…")`, y
se añade su traducción en `Strings.En.cs` y en `Strings.Ja.cs`.
`python tools/check_strings.py` (en la raíz) avisa de los que falten o sobren.

**Los ajustes de la app (`app-settings.json`).** Cada uno se lee por separado: uno
con un tipo que no es el suyo vuelve a lo de fábrica y los demás se conservan.
Un archivo dañado, o que no se deja leer, no impide abrir la app; se dice con un
aviso, y los avisos con el texto de Muse quedan apagados si no se sabe cómo
estaban. El archivo dañado se aparta en `app-settings.json.damaged`. Se guarda
escribiendo aparte y cambiando el archivo de una vez; si no se puede, Configuración
dice que el cambio vale solo hasta cerrar la app y deja volver a intentarlo, y
al cerrar se intenta una vez más. Los permisos no están aquí: los guarda el motor.

**Probar sin tocar la instalación.** Con `MUSEWIN_DATA_DIR` la app usa otra
carpeta de datos (ajustes, sesión del chat, registros) y puede abrirse junto a
la instalada.

## Instalador (`installer/`)

    powershell -ExecutionPolicy Bypass -File installer/build.ps1

Deja `dist/ZendrhaxLink-Setup-<versión>.exe` (unos 70 MB). La versión es `0.1.N`: los dos
primeros números salen de `app/ZendrhaxLink.csproj` y `N` es el número de commits (uno más si hay
cambios sin confirmar). Configuración enseña además cuándo se compiló.
Publica la app con .NET incluido, copia el Python con el que se creó
`engine/.venv` (sin pip, pruebas ni Tk), las bibliotecas que el motor usa, el
motor y el SDK oficial, comprueba que el motor arranca con ese Python y
compila `ZendrhaxLink.iss` con Inno Setup 6. Lo que falte (el .NET que se
reparte, Opus y el ejecutor de contenedores) se baja de su sitio oficial.

**Python y .NET van dentro, así que sus parches de seguridad llegan solo con una
versión nueva de la app**: actualizar Windows no los cambia. Los dos están
fijados, y el instalador no se genera si lo que quedó dentro es otra cosa:

| Qué | Dónde se fija | Cómo se sube |
|---|---|---|
| Python | `engine/.python-version` y la huella de `tools/get_python.py` | Cambiar los dos y volver a crear `engine/.venv` |
| .NET | `ShippedNetVersion` en `app/ZendrhaxLink.csproj` | Cambiarlo |

Hasta la 0.1.143 se repartía el Python que hubiera en el PC (3.13.6) y el último
.NET que conociera el SDK instalado (10.0.9), los dos con meses de retraso. Se
pasó a Python 3.14 porque la rama 3.13 ya solo publica código fuente, sin
versión para Windows. Conviene mirarlo cada mes: .NET saca parches el segundo martes.

- Se instala para el usuario actual, sin administrador, en la carpeta
  `Programs/ZendrhaxLink` de `%LOCALAPPDATA%`. Instalar encima actualiza; una
  instalación hecha con el nombre anterior sigue en `Programs/MuseWindows` y
  el instalador le quita el ejecutable y los accesos directos viejos.
- La carpeta de datos se sigue llamando `MuseWindows`, para no perder la
  vinculación ni los permisos al actualizar.
- Lleva `LICENSE`, `NOTICE` y `THIRD-PARTY-NOTICES.md`.
- Pide cerrar la app si sigue abierta, crea el acceso del menú Inicio y, si se
  marca, el del escritorio y el inicio con Windows.
- Se reemplaza el inventario de desinstalación para no heredar la regla antigua
  que borraba todo el directorio. Los archivos ajenos se conservan. Pueden quedar
  cachés o componentes obsoletos que no figuren en el inventario nuevo.
- El paquete no lleva credenciales ni datos: la vinculación, los permisos y
  el historial siguen en la carpeta de datos. Al desinstalar se pregunta si
  borrarlos ("No" por defecto; en silencio nunca se borran).
- No está firmado: Windows SmartScreen avisa la primera vez.
- Con `/SILENT /RELAUNCH=1` vuelve a abrir la app al terminar: es como la
  lanza la propia app al actualizarse.

### Actualizaciones desde la app (`Updater.cs`)

Las versiones se publican como *releases* del repositorio, con el instalador
adjunto y la etiqueta `v0.1.N`. En Configuración › Actualizaciones:

- La app pregunta a GitHub por la última versión publicada una vez al día
  (20 segundos después de abrirse y cada 24 horas) y al pulsar "Buscar
  actualizaciones". Se puede apagar. Si hay una más nueva, avisa una vez con
  una notificación de Windows.
- Una actualización exige un único instalador con versión y ruta iguales a la
  etiqueta. La descarga permite cancelar y deja de esperar tras 30 segundos
  sin progreso. Se aplaza durante la vinculación.
- Nada se instala solo. Al pulsar "Actualizar a ..." y confirmar, descarga el
  instalador, comprueba que su tamaño y su huella SHA-256 son los que GitHub
  publica para ese archivo, lo ejecuta y la app se cierra; el instalador la
  vuelve a abrir. Tarda alrededor de un minuto y las sesiones abiertas de
  Muse se cierran.
- Solo acepta un instalador llamado `ZendrhaxLink-Setup-<versión>.exe` que
  venga de las releases de este repositorio, por HTTPS. Si la release no trae
  huella, o lo descargado no coincide, no instala nada y ofrece abrir la
  página de descarga.
- Firma: además de la huella de GitHub, cada instalador lleva al lado su firma
  (`ZendrhaxLink-Setup-<versión>.exe.sig`, ECDSA P-256 sobre su SHA-256), hecha
  con una clave que no está en GitHub: `installer/signing-key.ps1` la crea una
  vez, la guarda cifrada para el usuario de Windows (DPAPI) y deja una copia
  cifrada con contraseña para guardar fuera del PC. `build.ps1` firma al
  terminar y falla sin clave. La app lleva la parte pública (`UpdateKey.cs`) y
  no instala nada sin firma válida, y la comprueba otra vez, con el archivo
  bloqueado, justo antes de abrirlo: quien entre en la cuenta de GitHub puede
  publicar, pero no que se instale solo. Si la clave se pierde, hay que
  reinstalar a mano una versión con otra.
- `installer/verify.ps1` hace la misma comprobación con un instalador bajado a mano
  (Windows PowerShell 5.1 o PowerShell 7), y `build.ps1` la pasa al acabar de firmar.
  Quien baje el script a la vez que el instalador se fía de GitHub para los dos.
- Las versiones anteriores a la 0.1.74 no comprueban la firma: la primera
  actualización a una versión con firma se fía aún solo de la huella.
- Al pulsar "Actualizar", la app vuelve a preguntar a GitHub antes de descargar: si desde que
  avisó se publicó otra versión, instala esa, la última.
- Muse también se entera (`engine/musewin/app_update.py`): la app le dice al
  motor qué versión hay instalada y si hay una más nueva. `device.help` lo
  muestra, y el PC le escribe a Muse una vez por versión para que se lo cuente
  al dueño aunque no esté delante del PC. Usa el permiso de los avisos del PC
  a Muse. Muse no puede instalarla: no hay comando para ello y el aviso se lo
  dice; actualizar sigue siendo cosa del dueño en la app.
- Probado de punta a punta el 12-12-2026, de la 0.1.19 a la 0.1.20: detectó
  la release, descargó, verificó, se cerró, se actualizó y se reabrió sola,
  conservando la vinculación y los permisos.
- Lleva la guía de vinculación (`docs/`) y los scripts de WSL (`engine/tools/wsl/`).
- Emparejar un PC nuevo sigue siendo el paso de WSL de abajo.

### Paquete de winget (`installer/winget.ps1`)

    powershell -ExecutionPolicy Bypass -File installer/winget.ps1 -Version 0.1.44

Escribe en `dist/winget/manifests/z/Zendrhax/ZendrhaxLink/<versión>/` los
cuatro archivos del paquete `Zendrhax.ZendrhaxLink` a partir de las plantillas
de `installer/winget/` y los valida con `winget validate`. No instala ni envía
nada. Antes comprueba que la release `v<versión>` está publicada y que el
instalador de `dist/` pesa y tiene la huella del publicado. El paquete se
envía aparte, como una petición a `microsoft/winget-pkgs`, una por versión;
no hace falta enviarlas todas. El código de salida 7 del instalador (la app
está abierta) se declara como «en uso por la aplicación».

## Emparejado (una sola vez, desde WSL)

Estado (2026-12-09): emparejado con la app de Muse de Android. `pairing.json`
está en la carpeta de estado de Windows.

El emparejado **no se puede hacer desde Windows**. La app espera un anuncio con
el UUID del servicio y un dato de fabricante, más el nombre `MuseGadgetXXXXXX`
en la respuesta de escaneo (`vendor/.../protocols/README.md`, Gadget setup v2).
La API de Windows (`GattServiceProvider`) solo emite un paquete de 31 bytes,
sin dato de fabricante ni respuesta de escaneo, y aborta si no caben el UUID de
128 bits y el nombre. `python -m musewin pair` queda como experimento; no lo
encuentra la app.

Se hace con el SDK oficial sin modificar dentro de WSL (Ubuntu 24.04), que usa
la misma identidad y token que el motor de Windows:

1. Windows, una vez: instalar `usbipd-win` y, como administrador,
   `usbipd bind --busid <BUSID>` del adaptador Bluetooth (`usbipd list`).
2. `usbipd attach --wsl --busid <BUSID>` (Windows se queda sin Bluetooth).
3. En WSL como root: `sh engine/tools/wsl/setup-bluetooth.sh` (BlueZ instalado;
   baja el firmware RTL8852CU y lo deja donde el núcleo de WSL lo lee).
4. En WSL como root: `sh engine/tools/wsl/pair.sh /mnt/c/Users/<usuario>/AppData/Local/MuseWindows/state`
   y añadir el dispositivo en la app de Muse. Copia `pairing.json` a Windows.
   El token de Windows está cifrado: el script lo pide por el teclado. Cuando
   escriba `ZL-CODIGO 1 123456`, si el móvil enseña ese código, se responde
   `si 1` y después se acepta en el móvil.
5. `usbipd detach --busid <BUSID>` devuelve el adaptador a Windows y, como
   administrador, `usbipd unbind --busid <BUSID>` deja de compartirlo.

La misma guía, escrita para el usuario, está en `docs/vincular.html` y se abre
desde "Conexión".

### El asistente de la app (`pair_assistant.py`)

**El móvil se identifica con un código.** El SDK de Meta manda el token del PC
al móvil al terminar la vinculación, y en modo comunidad no comprueba quién hay
al otro lado: cualquier aparato cercano que complete el saludo lo recibiría.
`pair_wsl.py` cambia eso desde fuera, sin tocar los archivos del SDK:

- Las características del servicio Bluetooth pasan a `secure-read`,
  `secure-write` y `secure-notify`: BlueZ solo las abre por una conexión LE
  Secure Connections autenticada. Sin vínculo no se lee ni se escribe nada. La
  excepción es el primer intento con un móvil nuevo, que se explica más abajo.
- Registra un agente `DisplayYesNo`. BlueZ le pasa el código de seis cifras que
  también enseña el móvil, el script escribe `ZL-CODIGO <n> <código>` y la app lo
  enseña en Conexión. Cualquier otra forma de emparejar se rechaza.
- La respuesta (`si <n>` o `no <n>`) lleva el número de la pregunta, y la de la app
  también el código que el dueño tenía delante: una que llega tarde no vale para
  otro. Hay 25 s, porque el Bluetooth corta un emparejado parado 30 s. Sin
  respuesta se puede repetir desde el móvil; un «no» termina con `phone_declined`.
- Un solo aparato por vinculación: hecho el vínculo no entra otro, y lo que
  escriba un aparato distinto se ignora.
- Un móvil que ya pasó el código conserva su clave mientras exista ese Linux y no
  ve otro. Entonces se pregunta antes de soltar el token (`ZL-CONFIRMAR <n>`), con
  55 s para contestar. Un sí vale para ese móvil hasta que se cierre la ventana; sin
  respuesta, el token no sale y el móvil puede volver a intentarlo.
- El móvil espera a que el dueño conteste: `confirm_on_this_pc` usa el modo
  `confirm_press` del protocolo (el de los aparatos con botón) en vez del
  `confirm_app` del SDK de Linux. Tras el saludo va `confirm_required`, la app de
  Muse espera hasta 60 s y el sí del dueño hace de botón. Con `confirm_app` apenas
  esperaba, y había que contestar a toda prisa o repetir.
- **Con un móvil nuevo, el código sale durante esa espera** (`Gate.open`). Si salía al
  conectar, la app de Muse daba error antes de mandar nada y había que repetir. Ahora
  el saludo va por una conexión todavía sin cifrar y, tras `confirm_required`, el PC
  pide el código con `Pair`. El token no sale y no se acepta ninguna cuenta hasta que
  el dueño acepta el código y BlueZ da por hecho el vínculo en esa misma conexión.
  Mientras se compara no se oye nada, y se tira lo que hubiera llegado antes: quien se
  colara en la conexión sin cifrar no puede dejar puesta su cuenta. Lo que sí ve
  cualquiera cerca en ese saludo: el nombre y la versión del dispositivo y las claves
  públicas de la sesión.
- Eso se intenta una vez, y solo si el Linux no tiene ningún vínculo: una dirección
  conocida se puede copiar. Si la conexión cambia o el código no se acepta, el programa
  vuelve a empezar en la misma ventana (`_again`) con el servicio cerrado, como antes:
  el móvil que quedó vinculado entra sin otra pregunta, y a otro se le pide el código
  al conectar.
- Si el dueño quitó el Linux, el móvil guarda una clave que ya nadie tiene: hay
  que olvidar el PC en los ajustes de Bluetooth del teléfono.
- El permiso para crear vínculos (`Pairable`) se reintenta mientras BlueZ contesta
  `Busy`: aún aplica el cambio que acaba de hacer el SDK. La 0.1.78 y la 0.1.79 no
  esperaban y la ventana se cerraba sola.

Probado con un móvil y el Realtek RTL8852CE el 16 de diciembre de 2026, aceptando
primero en el PC; al revés, ese móvil no llegó a vincularse. El 29 de diciembre, con
Python 3.14 y el SDK de ese día, se vinculó varias veces: con el código, la app de
Muse dio error en la primera conexión y al repetir entró sin código nuevo; con el
móvil ya conocido, entró a la primera contestando en 2 s y dio error cuando se tardó
más. De ahí salió `confirm_press`: ese mismo día, con el móvil ya conocido, la app
esperó la respuesta sin dar error. Con el código, el error siguió: el registro enseña
que salía antes de que la app mandara nada, y que cortaba 12 s después de aceptarlo en
el PC. Por eso ahora sale durante la espera. Probado ese día con ese móvil, olvidado
antes en los dos lados: el código salió con la app esperando, el dueño tardó 11 s en
aceptarlo y no hubo error.

**Tras el código falta la red.** La app de Muse pide `wifi_scan` y no manda
`provision_v2` hasta que se elige una y se continúa. El SDK de Linux ofrece solo la
conexión actual y no usa lo que vuelva, así que no cambia la wifi del PC. En esa prueba
el móvil se quedó ahí hasta que se cortó la conexión, volvió a entrar solo sin otro
código (`_again`) y terminó al elegir la red. Por eso el aviso `phone_again` («Ahora
termina en el móvil») lo explica, también con un móvil ya conocido.

`engine/tests/test_pair_wsl.py` pasa las respuestas con un móvil de mentira.
`engine/tests/linux_pairing_check.py` pasa el programa entero con ese móvil y un BlueZ de
mentira en un D-Bus propio (`dbus-run-session -- python3 engine/tests/linux_pairing_check.py`,
en un Linux); no entra en las pruebas de GitHub, que corren en Windows.

**Solo un Linux usa el adaptador.** Todos los de WSL comparten núcleo, y al aparecer
el adaptador el servicio de Bluetooth de cada uno intenta quedárselo.
`take_adapter.py` ocupa la dirección L2CAP que necesitan (ATT, PSM 31) mientras
aparece, los demás desisten, y la suelta para el de la app. No toca los otros Linux.

Esos pasos los da la app desde "Conexión", comprobando cada uno. El
motor mira qué hay ya en el PC (sin cambiar nada) y hace lo que falte cuando
el usuario pulsa el botón:

| Paso | Qué hace | Pide |
|---|---|---|
| `wsl` | `wsl --install --no-distribution`; si eso no lo instala, baja el `.msi` oficial de github.com/microsoft/WSL (unos 350 MB) a una carpeta nueva de `Windows\Temp` que solo pueden tocar los administradores, comprueba que lo firma Microsoft y lo instala desde ahí (así nadie lo cambia entre medias). `wsl.exe` y `msiexec.exe` van por su ruta de Windows, no por el PATH. `wsl --update` si es anterior a 2.6 | Administrador; reiniciar solo si Windows deja pendiente su componente `VirtualMachinePlatform` (o no se puede saber) |
| `linux` | `wsl --install Ubuntu-24.04 --name MuseVincular --no-launch`: un Ubuntu propio, que no toca los del usuario | Una descarga de varios cientos de MB |
| `usbipd` | `winget install dorssel.usbipd-win` | El aviso de Windows del instalador |
| `share` | `usbipd bind --busid <el del adaptador Bluetooth>` | Administrador |
| `pair` | `usbipd attach`, `setup-bluetooth.sh`, `pair.sh` y `usbipd detach`; al acabar, `usbipd unbind` | La confirmación del usuario en la app, y administrador al final |

- **Nada sin permiso.** El primer botón solo prepara (pasos 1 a 4). Prestar el
  Bluetooth es otro botón con su aviso: Windows se queda sin Bluetooth unos
  minutos y en algunos PC no vuelve hasta apagar del todo.
- **Si otro programa tiene cogido el Bluetooth**, Windows no lo suelta y
  `usbipd attach` falla. Le pasó al dueño con Steam el 2026-12-29, y la app
  solo decía que no se pudo prestar. Windows apunta quién fue (suceso 225 de
  `Microsoft-Windows-Kernel-PnP`, que se lee sin administrador y no depende del
  idioma): `Tools.blockers` lo busca y la app dice qué programa cerrar
  (`lend_blocked`). Si es una pieza de Windows (`_NOT_TO_CLOSE`), no la nombra y
  aconseja reiniciar. La app no cierra nada por su cuenta.
- **Por identidad, no por nombre.** La app guarda el nombre y el identificador de
  registro de su distribución en `wsl-managed.json`, y todo lo que ejecuta dentro va
  con `wsl --distribution-id`: el nombre lo puede tener cualquiera. Siguen yendo por
  nombre, tras comprobar que la identidad coincide, `usbipd attach`,
  `wsl --terminate` y `wsl --unregister`, que no admiten otra cosa; por ahí no pasa
  el token. Una distribución con ese nombre que la app no tenga apuntada no se usa
  ni se toca: se crea otra con un sufijo. Desde la 0.1.78 tampoco se adoptan las que
  creaban las versiones hasta la 0.1.34. Eliminar desde la app requiere que la
  identidad coincida.
- **La virtualización.** WSL 2 es una máquina virtual: sin el componente
  «Plataforma de máquina virtual», sin el hipervisor de Windows en marcha o
  con la virtualización apagada en la BIOS/UEFI, el Linux no llega a crearse
  (le pasó a un usuario el 2026-12-13, y el mensaje que vio no decía por
  qué). El asistente lo mira sin administrador (`Tools.virtual_machine`: si
  hay hipervisor en marcha y, solo si no lo hay, el estado del componente y
  lo que dice el procesador de la BIOS) y lo decide `vm_problem`. Es parte
  del paso 1, antes de descargar nada:
  - componente apagado: lo activa con DISM (aviso de administrador) y pide
    reiniciar; sin reiniciar, «Continuar» no vuelve a pedir administrador;
  - `vm_firmware_off`: la virtualización está apagada en la BIOS/UEFI. Eso
    solo puede cambiarlo el dueño; el mensaje dice dónde;
  - `vm_not_running`: está activada pero el hipervisor no arrancó. Falta
    reiniciar o está desactivado en el arranque; «Detalles técnicos» da la
    orden de `bcdedit` para volver a activarlo. La app no toca el arranque;
  - si no se pudo saber, no se bloquea nada.

  Con el hipervisor en marcha se da por bueno. Si aun así WSL responde que
  no puede arrancar (se reconoce por `HCS_E_HYPERV_NOT_INSTALLED`,
  `0x80370102` o el nombre del componente, que no cambian con el idioma), se
  cuenta esa causa en vez de «no se pudo descargar»: con el componente
  apagado, «Continuar» vuelve al paso 1 y lo activa; si no se ve el motivo
  (`vm_unavailable`, lo típico en un Windows que es a su vez una máquina
  virtual), no se bloquea el asistente. Diagnóstico tiene su línea,
  «Virtualización de Windows», mientras el PC no esté vinculado. Probado con
  un PC simulado y, solo leyendo, en un PC donde todo está bien; activar el
  componente no se ha probado en un PC real.
- **Al crearla.** Antes de `wsl --install` se apunta el nombre como pendiente
  (solo si ese nombre no existe todavía). Al acabar se espera hasta 20 s a que
  Windows apunte su identidad. Si no llega, se mira la lista de `wsl` y se dice
  cuál de las dos cosas pasó: `linux_missing` (el instalador dijo que acabó
  pero la distribución no está; lo típico es que falte reiniciar) o
  `linux_unreadable` (está, pero su identidad no se puede leer). Junto al nombre
  pendiente se apuntan las identidades que ya había: solo vale una que no
  estuviera. En el segundo caso, el siguiente intento no la descarga otra vez,
  solo vuelve a leer su identidad. Hasta
  la 0.1.42 los dos casos salían como "no se pudo verificar que este Linux
  pertenezca a Zendrhax Link" y cada reintento descargaba otra copia.
- **Devolución del adaptador.** `usbipd detach` se ejecuta al acabar, al
  fallar y al cancelar. Mientras está prestado hay una marca
  (`bluetooth-lent.json`); si el motor muere a medias, al arrancar lo devuelve.
  Si la app se cierra durante la vinculación, espera en segundo plano.
  Se verifica la instancia original, incluso si hay varios adaptadores.
  Si no se puede comprobar el estado se conserva la marca para reintentar.
- **Si no vuelve,** la app lo dice: prestado todavía (botón para devolverlo) o
  devuelto pero sin arrancar (apagar del todo; ver "Problemas conocidos").
- **Las claves se cifran lo primero.** El Linux deja `pairing.json` en claro en la
  carpeta de datos. En cuanto acaba se cifra, antes de devolver el Bluetooth y de
  limpiar el Linux, y se repasa después por si llegó tarde: que eso falle ya no
  las deja sin cifrar (hasta la 0.1.50, sí, hasta el siguiente arranque). Si
  Windows no puede cifrarlas, se borran. Siguen en claro los segundos que tarda
  el script del Linux en copiarlas y salir. La copia que hay dentro del Linux se
  borra al acabar; si no se puede, queda apuntado (`linux-copy.pending`), se
  reintenta al arrancar y, con la app abierta, a los 10 minutos y luego cada vez
  más espaciado, y la app ofrece quitar ese Linux entero.
- **No poder preguntar no es un «no».** La marca de la copia solo se quita si el
  borrado salió bien o si Windows confirma que ese Linux ya no existe, y eso se
  mira en el registro (`Lxss`), no en si WSL responde (hasta la 0.1.51, un WSL
  lento al arrancar la quitaba sin haber borrado nada). Igual con las claves: si
  otro programa tiene cogido `pairing.json`, no se dice «vinculado» hasta
  comprobar que quedó cifrado; se espera, se dice y se sigue intentando. Y si
  no se deja leer antes de empezar, no se vincula. Tampoco se descarga otro
  Linux porque WSL no contestara, ni se da por no compartido el Bluetooth
  porque no contestara usbipd.
- **Deja de compartirse.** `usbipd bind` no caduca: el servicio de usbipd
  ofrece el adaptador a la red local (puerto 3240, que su instalador abre en
  el cortafuegos) también tras reiniciar. Hasta la 0.1.47 la app no lo retiraba.
  Ahora preparar el PC no comparte nada: se comparte cuando el dueño acepta
  vincular y, si lo compartió la app (`bluetooth-shared.json`), se retira al
  acabar el intento: vinculado, fallido o cancelado. Windows pide administrador
  las dos veces, también en cada reintento. Sigue compartido si el dueño dice
  que no a ese aviso, si el adaptador no vuelve a Windows, si la app se cierra
  a medias (no es momento de pedir permisos) o si ya lo estaba de antes. En
  todos esos casos, con el PC vinculado o no, la app lo avisa en Conexión
  y en Diagnóstico, con un botón, y con un aviso de Windows al arrancar.
- **Sin restos.** La copia de la identidad que la vinculación deja en el Linux
  se borra al terminar. El token no se escribe allí: está cifrado para Windows
  y la app se lo pasa a ese único programa por el entorno (`WSLENV`), no en la
  línea de comandos ni en un archivo. El Linux se puede quitar desde la app.
- `setup-bluetooth.sh` instala lo que el SDK necesita (los paquetes de su
  instalador), pone `ca-certificates` al día (el SDK no conecta con la lista
  de 2024 que trae un Ubuntu recién descargado) y baja de kernel.org el firmware que el núcleo eche en falta,
  no solo el del Realtek.
- El Bluetooth tiene que ser un adaptador USB (interno o externo): es lo único
  que usbipd sabe prestar. Si no lo es, la app lo dice.
- usbipd solo presta el adaptador a un Linux en marcha, y WSL apaga el que no
  tiene nada abierto: el asistente lo mantiene despierto mientras dura la
  vinculación y lo apaga al devolver el adaptador (`wsl --terminate`, solo el
  suyo). Si el Linux no arranca, lo dice y no presta nada.

**Vinculación completada en dos PC con Bluetooth físico a través de WSL.**

- El 9 de diciembre de 2026 se vinculó el primer PC con el adaptador interno
  Realtek RTL8852CE, ejecutando los scripts a mano con WSL, usbipd y BlueZ.
- El 11 de diciembre de 2026 se completó la vinculación desde el asistente
  en un segundo PC, sin reiniciar. El `wsl.exe` de fábrica no consiguió instalar
  WSL y se ejecutó `wsl --install` a mano. La app instaló su Ubuntu y usbipd.
  Para completar la prueba hubo que mantener Linux en marcha al prestar el
  adaptador y actualizar los certificados de Ubuntu.

Queda por verificar la preparación totalmente automática desde un PC sin
WSL. En la vía alternativa del `.msi` se probaron la búsqueda del instalador
y la comprobación de firma, pero no se ejecutó la instalación.

## Si el chat se queda en blanco

El chat es una página dentro de WebView2, que corre en procesos aparte y se
puede caer solo. Visto en cuatro volcados: RivaTuner Statistics Server (viene
con MSI Afterburner) mete su `RTSSHooks64.dll` en él y a veces lo tumba a los
6 o 7 segundos de arrancar. Hasta la 0.1.103 la página se quedaba en blanco
hasta reabrir la app.

Ahora la app lo nota (`CoreProcessFailed`, o un arranque fallido), crea otro y
lo apunta en `app.log`. Tras tres caídas en dos minutos (`ChatRescue.cs`) deja
de insistir y lo dice, con un botón para volver a cargarlo; «Recargar Muse»
hace lo mismo. Si se repite: en RivaTuner, añade `msedgewebview2.exe` y pon su
"Application detection level" en "None".

## Problemas conocidos con el Bluetooth

Registro de lo probado el 2026-12-09 en este PC (adaptador interno Realtek
RTL8852CE, `USB\VID_13D3&PID_3586`, controlador 18.4020.2412.2301, Windows
10.0.26300). Está aquí para no repetir pruebas que ya fallaron.

**Windows no puede emitir el anuncio de vinculación**

- `GattServiceProvider` solo deja elegir el UUID del servicio; el nombre es el
  de la radio y no usa la respuesta de escaneo.
- `BluetoothLEAdvertisementPublisher` admite el dato de fabricante, pero
  rechaza UUID de servicio y nombre (`0x80070057`) y secciones crudas
  (`0x80070005`), también con anuncio extendido.
- Emitir los tres anuncios a la vez (UUID de Muse, nombre con un servicio de
  UUID corto y dato de fabricante aparte) no sirve: el móvil no muestra el PC.

**Quitarle el adaptador a Windows puede dejarlo bloqueado**

| Prueba | Resultado |
|---|---|
| WSL + usbipd + BlueZ (SDK oficial), por la mañana | Vinculó bien |
| Controlador WinUSB de Windows + Bumble | El chip dejó de responder a HCI nada más soltarlo el controlador de Realtek |
| Cliente USB/IP propio contra usbipd, 1.ª captura | Chip respondió en 10 ms; volvió a Windows limpio |
| Lo mismo, 2.ª captura 43 s después | El chip ya no respondió |

- Síntoma: las órdenes HCI caducan, `BTHUSB` registra los eventos 3 y 17 y el
  dispositivo queda con el código 43 (`CM_PROB_FAILED_POST_START`).
- No depende del método: usbipd es la misma pieza que usa WSL. No se sabe qué
  decide que salga bien o mal. En reposo Windows tiene el adaptador casi
  siempre suspendido (D2) y un anuncio de Windows no lo despierta; puede
  influir, pero no está comprobado.
- No lo arregla: reiniciar, un apagado de 28 s con la fuente enchufada, ni un
  reinicio del puerto USB (`IOCTL_USB_HUB_CYCLE_PORT`).
- Lo arregla: `shutdown /s /t 0`, interruptor de la fuente en O, botón de
  encendido 10 s, un minuto de espera y encender.
- Con el inicio rápido, tras "Apagar" Windows restaura el controlador con el
  error antiguo y no reintenta: hace falta "Reiniciar" o
  `pnputil /restart-device` como administrador.

**Qué quedó hecho y no se usa**

- Un servidor GATT con Bumble que compone el anuncio completo y un cliente
  HCI sobre USB/IP, probados contra un móvil simulado (`build/proto-b/`, fuera
  del control de versiones). Servirían con un adaptador USB externo, que se
  recupera desenchufándolo; no se ha probado con ninguno.
- El arreglo de verdad depende de Meta: que la app de Muse acepte el anuncio de
  Windows o permita vincular con un código.

## Plan

1. Emparejado Bluetooth. Hecho, desde WSL.
2. Motor conectado a Muse con los comandos básicos (`system.run`, `file.read`,
   `file.write`, `device.health`). Hecho.
3. Aprobaciones: permitir, permitir siempre y denegar; registro de actividad.
   Hecho.
4. App WinUI 3: bandeja, ventana de aprobación, actividad, permisos con
   interruptores y arranque con Windows. Hecho.
5. Ventana de chat con muse.ai incrustado (WebView2). Hecho.
6. Instalador, con Python y el motor dentro. Hecho.
7. Conexión dentro de la app: token y asistente de vinculación. Hecho.
   La vinculación sigue pasando por WSL, pero la lleva la app. Falta probarla
   de principio a fin en un PC sin nada instalado y con otros adaptadores.
8. Más capacidades para Muse: terminal persistente y terminal de verdad
   (`muse-session`, `-Tty`), actuar
   como administrador, ver la pantalla (foto o lectura como texto), usar el
   ratón y el teclado, avisos del PC a Muse (`muse-watch` y lo que el PC
   vigila por su cuenta) y leer y buscar en
   archivos (`file.text`, `file.glob`, `file.grep`) y cambiar un trozo de uno
   (`file.edit`). Hecho.
9. Portapapeles, mandos del PC, ventanas, atajos, rutinas, carpetas cerradas,
   modo aislado y ocultar las claves a los comandos. Hecho, y poco probado en
   uso real: ver «Qué está probado y qué no», al final.

## Requisitos

- Windows 11 con Bluetooth LE en rol de periférico.
- El SDK de .NET 10 (la app) y Python 3.14 (el motor). El Python exacto lo pone
  `tools/get_python.py` en `engine/.python`, sin instalar nada en el PC:

  ```powershell
  $python = python tools/get_python.py
  & "$python\python.exe" -m venv engine/.venv
  engine\.venv\Scripts\python.exe -m pip install -r engine/requirements.txt
  ```
- Un token SDK de <https://gadgets.muse.ai/settings/sdk-tokens>. Es una
  credencial: no se guarda en el repositorio.
- La app de Muse en el móvil, para emparejar.

## Privacidad

- La app no tiene servidores propios ni telemetría: no envía nada a Zendrhax
  ni a terceros, salvo lo que se dice abajo de GitHub y de las vistas previas. Habla con Muse (Meta) por el SDK oficial y muestra la web de
  muse.ai sin modificarla.
- A Muse le llega lo que tú permites: la salida de los comandos, el contenido
  de los archivos que lee, las imágenes del disco que mira (reducidas y sin
  sus metadatos), las capturas o el texto de las ventanas y los
  avisos del PC que actives. Lo que Meta hace con ello lo rigen sus
  [términos](https://muse.ai/terms) y su [privacidad](https://muse.ai/privacy).
- Del chat, la app lee los mensajes de Muse para avisarte con una
  notificación de Windows y, si lo activas, tus respuestas para tomarlas como
  aprobación. No guarda el texto de la conversación.
- En tu PC quedan, en la carpeta de datos: el token y la vinculación, tus
  permisos y ajustes, el historial de Actividad (qué se hizo, cuándo y con
  qué resultado), los registros técnicos y la sesión de muse.ai.
- El token y las claves de la vinculación se guardan cifrados con Windows
  (DPAPI, `secret_store.py`) para tu cuenta: quien copie esos archivos o use
  otra cuenta del PC no puede leerlos. Un programa que corra con tu cuenta sí
  puede pedirle a Windows que los descifre, y Muse ejecuta comandos con ella.
  Lo que una versión anterior dejara en claro se cifra al arrancar, y si no se
  puede, o el archivo no se deja leer, se sigue intentando. Si Windows
  no puede cifrar, nada nuevo se escribe en claro: el token no se guarda y la
  app lo dice, no se empieza a vincular, y las claves que el servicio renueva
  cada pocas horas se quedan en la memoria y se reintenta guardarlas; si el
  motor se cierra antes, puede hacer falta vincular otra vez. Lo que ya
  estuviera en claro se conserva, porque borrarlo desvincularía el PC, y
  Diagnóstico lo avisa. Si Windows
  ya no puede descifrarlos (otro PC, o una contraseña restablecida por un
  administrador), hay que pegar el token y vincular otra vez. Una versión
  anterior a esta no los sabe leer.
- El historial oculta con `•••` lo que parece una contraseña o una clave
  (`redact.py`): claves con prefijo conocido, `Bearer`, `nombre = valor` con un
  nombre que suena a secreto, contraseñas dentro de una dirección. Los valores
  que reconoce en la petición o en el error los tapa en toda la línea, también
  donde salgan sueltos. Es un filtro de texto: un secreto con otra forma, de
  menos de cuatro letras o transformado (en base64, por ejemplo) se guarda tal
  cual. No se aplica a lo que
  Muse recibe, ni a las reglas de «no volver a preguntarme», que guardan el
  comando entero porque tienen que reconocerlo. Lo ya guardado se repasa al
  arrancar.
- El asistente de vinculación descarga WSL, Ubuntu y usbipd-win de sus
  sitios oficiales, solo cuando tú lo pides.
- La página Diagnóstico, cuando la abres o pulsas «Comprobar de nuevo», abre
  una conexión con el servidor de Muse, sin credenciales, para ver si se llega
  y leer su hora. El informe que copia se queda en tu portapapeles: la app no
  lo envía a ningún sitio.
- Para saber si hay una versión nueva, la app pregunta a GitHub una vez al
  día por la última publicada. La petición lleva solo el nombre y la versión
  de la app; GitHub ve tu dirección IP, como cualquier sitio web. Se apaga en
  Configuración › Actualizaciones.
- Al desinstalar puedes borrar la carpeta de datos.
- El chat rápido no visita los enlaces que manda Muse. Con «Ver vista previa», tu
  PC abre esa página una vez, sin cookies, y ella ve tu dirección IP. Las imágenes
  del chat y las que adjuntas no se guardan en el disco.
- Lo que Muse lee del portapapeles le llega a Muse. El texto no se guarda ni se
  apunta: Actividad y `engine.log` llevan cuántos caracteres eran, no cuáles.
- El dictado es el de Windows (Win + H): el audio lo reconoce Windows con el
  servicio de Microsoft, según la configuración del usuario. Ahí la app no abre
  el micrófono, no graba y no envía audio.
- La llamada de voz es lo único en que la app abre el micrófono: mientras dura,
  el sonido va a Muse por la conexión cifrada de siempre. No se guarda en el
  disco ni se apunta; lo que se dice lo transcribe Muse en el chat.
- Con «Ver a Muse hablar», el sonido y el vídeo de la llamada van cifrados
  (SRTP) directos al servidor de medios de Muse, no por la conexión de
  siempre. El vídeo solo baja: de este PC no sale ninguna imagen. La app lo
  dibuja en la mascota y lo descarta; no lo guarda ni lo apunta.
- Las rutinas (`routines.json`) y su sello (`routines.seal`) se quedan en la
  carpeta de datos. Una rutina sale como un mensaje del dueño a Muse.
- «Informar de un problema» abre en el navegador el formulario del repositorio.
  La dirección no lleva nada del usuario; el informe va en el portapapeles y lo
  pega él.
- Con «Ocultar mis claves a los comandos», el registro dice cuántas variables
  parecen una clave, nunca sus nombres ni sus valores.

## Límites

- El token SDK es para uso personal y no comercial, según los
  [términos del Gadget SDK](https://gadgets.muse.ai/sdk-terms).
- El SDK no tiene soporte de Meta y puede cambiar o dejar de funcionar sin aviso.
- Por esos términos la app es gratuita: no se vende, no lleva anuncios y nunca
  incluye un token. No está en tiendas de aplicaciones, pero sí en winget, que es
  un catálogo público. Los términos no dicen qué pasa con una app pública en la que
  cada uno pone su token; a 30 de diciembre de 2026 Meta no había contestado a
  quienes lo preguntan en su repositorio (incidencias 953, 980 y 1024).
- Muse actúa con los permisos de tu usuario de Windows.
- **El servidor de Muse se duerme.** Meta suspende a ratos la máquina de cada
  Muse, aunque haya un dispositivo conectado: la conexión se corta
  (`control stream reset`) y volver a entrar da HTTP 502. El SDK pide despertarla
  (`POST /vm/wake`), pero Meta contesta 401 a los dispositivos. Vuelve sola a veces,
  y al abrir Muse en el móvil o en la web. Mientras, la app reintenta cada minuto y
  no hace falta vincular otra vez. Lo siguen en
  [una incidencia del SDK](https://github.com/meta/muse-gadget-sdk/issues/701).
  Si Muse avisa antes de cortar (`service.notice`), el código queda en `engine.log`.
- Lo que sigue no tiene arreglo dentro de la app, y se dice para no prometer más
  de lo que hay:
  - **Nombres de los controles.** Una página web puede llamar «Cancelar» a un
    botón que paga: la ventana de permiso enseña el nombre que da la página.
  - **Otros programas del usuario.** Cualquier programa que corra como tú puede
    pulsar «Permitir» en la ventana de permiso (UI Automation). La app no se
    defiende de un programa malicioso que ya tienes instalado.
  - **«Permitir siempre» de un comando** recuerda el texto del comando, no lo que
    hace por dentro: si un script cambia, el mismo comando hace otra cosa.
- Desde la 0.1.74 también:
  - Con Windows bloqueado (o con la ventana del UAC delante) no se lee ni se toca
    la pantalla, aunque esté en «sin preguntar».
  - Instalada en silencio por primera vez (winget), la app no arranca con Windows.
    Al actualizar se respeta lo que tenías.
  - Las copias de deshacer (`backups`, 14 días) quedan sin cifrar, como el archivo
    original al lado: cifrarlas con tu usuario no las protegería de programas que
    corren como tú, que son los que podrían leerlas.
  - Escribir en la carpeta Inicio o en un perfil de PowerShell se pregunta siempre,
    aunque el freno esté apagado: ahí lo escrito se ejecuta solo.
  - Un «sí» del chat para `screen.input` vale para la pantalla que Muse había
    leído, y por lo que hace la orden, no por sus letras (`same_screen.approved`).
    Hasta la 0.1.159 iba atado al texto: si Muse releía y el botón tenía otro
    número, o lo señalaba por el nombre en vez de por el número, se preguntaba dos
    veces lo mismo. Ahora cada paso se reduce a qué hace y sobre qué control, y
    sigue valiendo si eso, la ventana y su título son los mismos y Muse no hizo
    nada más que mirar. Una tecla suelta, un «Aceptar» o algo sin nombre piden que
    sea igual la ventana entera; las coordenadas de una foto, esa misma foto.
  - Un título de ventana que coincide con varias no se elige a ciegas: Muse tiene
    que dar el título exacto.
  - Los caracteres invisibles o que dan la vuelta al texto se ven en el permiso
    como `⟦U+202E⟧`.
  - El motor arranca con `-s -E` (sin la carpeta de paquetes de tu usuario ni
    variables `PYTHON*`); la app instalada no hace caso de `MUSEWIN_DATA_DIR`,
    `MUSEWIN_ENGINE_DIR` ni de las variables de WebView2 que cambian el navegador.
  - `system.admin` no se ejecuta si tu entorno tiene variables que cargan código en
    .NET (`COR_PROFILER`, `DOTNET_STARTUP_HOOKS`...), y solo usa el PowerShell de
    Windows o PowerShell 7 instalado en Archivos de programa.

## Licencia

Hecho por Zendrhax. [Apache 2.0](../LICENSE); ver también [NOTICE](../NOTICE) y los
[avisos de terceros](../THIRD-PARTY-NOTICES.md).

- Incluye el Muse Gadget SDK de Meta (`vendor/`, sin modificar), también
  Apache 2.0, con su propia licencia.
- "Muse" y "Meta" son marcas de sus dueños. Esta es una app de la comunidad:
  no la hace, respalda ni mantiene Meta.
- La licencia cubre el código. Usar el SDK con Muse sigue sujeto a los
  términos del token (uso personal y no comercial).

## Pruebas automáticas en GitHub

`.github/workflows/pruebas.yml` pasa las pruebas solas en cada subida a `main`
y en cada pull request, en un Windows de GitHub recién creado:

| Trabajo | Qué hace |
|---|---|
| Motor (Python) | Con el mismo Python que se reparte, Opus y el ejecutor de contenedores, instala `engine/requirements.txt` en un entorno nuevo, pasa `engine/tests` y comprueba con `tools/check_strings.py` que cada texto de la app tiene traducción |
| App (C#) | Compila `app/` y pasa `tests/windows` |
| Lo que va en el instalador | Monta el paquete entero (`build.ps1 -SkipInstaller`): versiones de Python y .NET, huellas, y que el motor arranca. Sin instalador ni firma |

- **Verde no es lo mismo que todo probado.** `tools/run_tests.py` enseña cada
  prueba saltada con su motivo y deja la cuenta por archivo en el resumen de la
  ejecución. Las del contenedor de Microsoft solo corren donde Windows lo tiene.
- Las acciones de GitHub van fijadas por su commit entero, y
  `.github/dependabot.yml` propone las nuevas una vez al mes en un pull request.

**Cambios en el SDK de Meta.** `.github/workflows/sdk.yml` mira cada día si Meta tocó
`linux/`, `protocols/` o la licencia desde el commit de `VENDORED.txt`; lo demás
(las placas ESP32) no cuenta. Si hay algo:

- Pone el SDK nuevo en una copia de usar y tirar y pasa las pruebas del motor. Ese
  trabajo corre código sin revisar, así que solo puede leer el repositorio.
- Lo cuenta en una incidencia, siempre la misma: qué cambió y si algo falla. La pone al
  día si hay más, la cierra cuando la app lleva lo último y, si la cierras tú, no
  insiste hasta el siguiente cambio.
- No sube código, no actualiza la app ni publica nada. Que pasen las pruebas no dice
  nada de las llamadas ni de vincular: eso se prueba con un Muse de verdad.
- GitHub apaga las tareas diarias si el repositorio pasa 60 días sin actividad, y
  avisa por correo; se vuelve a encender en «Actions».

Para traerlo a mano, `python tools/sdk.py look` dice qué hay nuevo y
`python tools/sdk.py apply` cambia la copia de `vendor/` entera. Para ensayar el aviso
sin abrir una incidencia, «Run workflow» en «Actions» con un commit de Meta en `desde`.

- `engine/requirements.txt` fija cada biblioteca a una versión exacta y a la
  huella de su archivo (`--require-hashes`): pip rechaza cualquier otro, aquí y
  en GitHub. `installer/build.ps1` no genera el instalador si el entorno tiene
  otra versión.
- Lo mismo con los paquetes de la app: `app/packages.lock.json` guarda la versión y
  la huella de cada paquete NuGet, y en GitHub y al crear el instalador la
  compilación se para si no coinciden.
- No genera el instalador ni publica nada, y no usa ningún secreto: el permiso
  del flujo es de solo lectura. Las releases se siguen haciendo a mano.
- Las ramas `ci/**` también lo disparan, para probar un cambio del propio
  flujo sin tocar `main`.
- Corre en una máquina que no es la del desarrollo, y eso encuentra cosas: la
  primera ejecución destapó que la carpeta de copias se podía alcanzar con una
  ruta en nombre corto de Windows (`RUNNER~1`), cosa que en el PC de
  desarrollo no ocurría. Volvió a pasar con el modo aislado: `isolation.outside`
  comparaba la ruta resuelta del archivo con la carpeta del proyecto tal como
  estaba escrita, y ahí daba por ajena una carpeta que era la misma; ahora
  resuelve las dos, y una prueba lo repite con un enlace a la carpeta. Lo que
  no puede probar es lo que necesita hardware o una cuenta: Bluetooth, WSL, la
  vinculación y Muse de verdad.
- Las pruebas se lanzan desde la raíz del repositorio (`discover -s
  engine/tests`), así que cada archivo de pruebas pone `engine/` en la ruta de
  Python por su cuenta: no puede depender de que otro archivo lo haya hecho
  antes.

## Verificación local de fiabilidad

Desde la raíz, con el entorno de Python preparado y el SDK de .NET 10 instalado,
ejecuta en PowerShell

```powershell
engine\.venv\Scripts\python.exe -X utf8 tools/run_tests.py
engine\.venv\Scripts\python.exe tools/check_strings.py
dotnet run --project tests/windows/WindowsChecks.csproj -c Release
dotnet build app/ZendrhaxLink.csproj -c Release -p:Platform=x64
```

Las pruebas del contenedor (`test_container.RealContainer`) lanzan el ejecutor
real de Microsoft, así que solo corren donde Windows lo tiene, y envían a
Microsoft sus datos de diagnóstico. Hay que lanzarlas desde una consola normal:
desde una consola que ya corre aislada (la de un asistente de IA, por ejemplo)
el PowerShell 7 de la Tienda no arranca dentro del contenedor («appears to be a
packaged (MSIX) app») y `test_system_run_and_its_terminals_through_the_engine`
falla sin que haya un fallo en la app. Se comprobó el 19 de diciembre de 2026:
desde PowerShell pasan las 33, con las dos formas de la ruta del alias de la
Tienda.

Las pruebas C# enlazan el actualizador y el cliente del motor. Usan una respuesta
HTTP en memoria, una carpeta temporal y sustitutos de WinUI. En la versión
0.1.35 se probaron con WSL y usbipd simulados los cambios en la recuperación
del adaptador y la identificación de la distribución.

## Qué está probado y qué no

Dicho tal cual, para la versión que incluye el modo aislado y lo que vino con él:

| Qué | Cómo se ha probado |
|---|---|
| Motor y app | Pruebas automáticas en cada cambio, en el PC del autor y en GitHub. Cubren la lógica, no un Muse de verdad. |
| El cambio a Python 3.14 | Todas las pruebas del motor, y consultar el adaptador Bluetooth y los aparatos de sonido, con el Python del paquete. Desde el 22 de diciembre, el uso diario con un Muse de verdad; el 29, vincular desde cero, volver a vincular y una videollamada. |
| Ajustes de la app dañados o sin poder guardarse | Con archivos inventados, y en una copia de la app: abrió con un ajuste estropeado, avisó de un cambio sin guardar y lo guardó al reintentar. Un disco lleno de verdad, no. |
| Uso diario | Un solo PC: Windows 11, x64, adaptador Bluetooth Realtek. |
| Actualizar desde la versión anterior | En ese PC, en cada versión, con la app en uso. Desde versiones antiguas, no. |
| Vinculación | A mano en ese PC, varias veces, hasta la serie 0.1.8x. No se repite en cada versión, ni se ha hecho en un PC limpio o con otros adaptadores. |
| Modo aislado | Con Windows de verdad, pero en carpetas temporales y con carpetas de apps de mentira: un comando aislado recibe «Access is denied» y no puede quitar la marca. No con carpetas personales, apps excluidas ni servidores MCP reales. |
| Nivel estricto del modo aislado | Con el contenedor real de Microsoft en el PC del autor (Windows 11 Home, compilación 26300), en carpetas temporales: archivos, otros caminos a la carpeta cerrada, `localhost`, lo que queda en marcha y una terminal de `muse-session`. No con carpetas personales, apps excluidas ni servidores MCP reales, ni con npm o pip instalando, ni en otro Windows. |
| Ocultar las claves | Un comando y un comando de administrador reales no ven una clave de prueba. No con herramientas reales que usen las suyas. |
| Sello de las rutinas | En una copia de la app con el cifrado real de Windows: una rutina metida por fuera no salió a su hora. |
| El motor que no arranca | Con tres motores de mentira (uno que falla, uno que dice que hay otra copia, uno que se cierra sin decir nada). No con un fallo real en otro PC. |
| Portapapeles | Con Windows de verdad en una estación de ventanas aparte, no con el portapapeles del usuario. |
| Volumen, brillo, bloquear, suspender, apagar | Solo simulado. |
| Usar otras IA (`ai.use`) | Los comandos, por su texto, y la petición entera con un escritorio simulado. Y con un Muse de verdad, el 29 de diciembre de 2026, con los permisos en el chat: un comando de Claude se paró, se preguntó y con el «sí» se ejecutó una vez; escribir en su ventana se paró y se preguntó; en «Bloquear» se rechazó sin preguntar. Escribir de verdad en la ventana de una, no. El rechazo de los encargos sobre esta app, solo con pruebas automáticas. |
| Mirar imágenes y PDF del disco (`file.view`) | El dibujo, con Windows de verdad e imágenes y PDF inventados (foto girada, fondo transparente, tira larga, PDF de dos páginas, PDF con contraseña). El envío, con un doble de Muse y una vez con un Muse de verdad (0.1.135: una imagen y una página de PDF, menos de un segundo cada una, sin pregunta porque el dueño tiene leer archivos sin preguntar). La ventana de permiso con un Muse de verdad, HEIC y PDF escaneados largos, no. |
| Leer documentos (`file.doc`) | Con Word, Excel y PowerPoint inventados (texto largo en partes, hojas con fechas, hoja larga, hoja ancha, notas de diapositivas, documentos hostiles) y con el reconocimiento de Windows de verdad sobre un PDF generado. Una pasada de solo lectura sobre 129 plantillas que trae Office (86 de Word, 25 de Excel, 16 de PowerPoint): ningún fallo. Con un Muse de verdad, PDF escaneados largos y libros grandes de uso real, no. |
| «Sin preguntar durante un rato» | Con un doble de Muse, del reloj y del temporizador (motor) y con mensajes simulados (app). La tarjeta, el aviso, la orden al motor y la vuelta a preguntar, en una copia de la app con un motor simulado; esa prueba sacó un cierre de la app al pulsar la tarjeta con el aviso abierto, ya corregido. Con un Muse de verdad, no. |
| «Enseñar a Muse» | La línea de órdenes y la entrada del Explorador, con una clave de registro de prueba; abrir la app con `--show` estando ya abierta, en una copia de la app (el archivo quedó adjunto y no se mandó nada). Soltar un archivo sobre la mascota a mano, pulsar la entrada de verdad en el Explorador y Windows 10, no. |
| Más de un Muse | El cuaderno de cuentas y sus carpetas, con carpetas temporales; que el motor cierre la vinculación de todos, con un directorio de prueba. En una copia de la app con un motor simulado: la ventana de «añadir» abierta y cancelada, y la app arrancada con un segundo Muse ya elegido (el motor recibió `state-<id>`). El botón que guarda y reinicia no se pulsó en esa prueba, porque un reinicio de la copia podría acabar en la app instalada. **Vincular un segundo Muse de verdad y el inicio de sesión de una segunda cuenta, nunca.** |
| Dictado | Sin probar: enciende el micrófono. |
| Llamada de voz | Una llamada real desde el botón de la app (159 s, con auriculares, sin errores) y dos desde un guion aparte con el mismo código del SDK (en una, Muse usó el PC mientras se hablaba). Con un motor de mentira: estados, silencios, avisos y animaciones de la mascota. El menú de la bandeja para colgar, sin probar. |
| Mascota en directo | Una videollamada real de 60 s desde un guion aparte (1462 cuadros, ninguno perdido; Muse usó el PC). El decodificador y el recorte, con ese vídeo guardado: los 1462 cuadros. En la app, solo reproduciendo ese vídeo con un motor de mentira: la mascota se mueve, vuelve a la animación si el vídeo se para y al vídeo cuando sigue. Una llamada real con vídeo desde el botón, sin probar. Windows sin decodificador H.264 (ediciones N), sin probar. |
| Recorte de pantalla | Abrirlo y cancelarlo. Un recorte completo, no. |
| Elegir una carpeta para cerrarla | La lista y «Quitar exclusión», sí. El cuadro de Windows para elegirla, no. |
| «Informar de un problema» | Que el botón existe y qué dirección abre. Pulsarlo, no. |
| Windows 10 y ARM | Sin probar. |
