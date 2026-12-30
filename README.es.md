# Zendrhax Link

[English](README.md) · **Español**

[![Pruebas](https://github.com/rody8708/zendrhax-link/actions/workflows/pruebas.yml/badge.svg?branch=main)](https://github.com/rody8708/zendrhax-link/actions/workflows/pruebas.yml)

> App de la comunidad para Muse. No la hace, respalda ni mantiene Meta.

Zendrhax Link convierte tu PC con Windows en un dispositivo de
[Muse](https://muse.ai). Le hablas a Muse como siempre, desde el móvil o desde
la propia app, y Muse trabaja en tu PC. Tú decides qué puede hacer (bloquear,
preguntar o permitir cada tipo de acción), y todo lo que hace queda registrado.

No reemplaza a Muse: Muse sigue siendo el agente. Esta app solo le da las
herramientas de tu PC.

![Página de inicio: la conexión, lo último que hizo Muse y los permisos en uso](media/capturas/12-inicio.png)

**[Descargar el último instalador](https://github.com/rody8708/zendrhax-link/releases/latest)** ·
[Descargar el vídeo de demostración (1 min 20 s, 6 MB, con el diseño anterior)](https://github.com/rody8708/zendrhax-link/raw/main/media/zendrhax-link-demo.mp4)

## Qué puede hacer Muse en tu PC

- Ejecutar comandos y mantener terminales abiertas entre mensajes, también
  como administrador si lo activas. Uno que tarda más de minuto y medio
  (compilar, instalar) sigue solo: Muse no se queda esperando ni lo repite, y
  tu PC le avisa en el chat al terminar. Mientras, puede ver cómo va o pararlo.
- Leer, buscar, crear y editar archivos como un agente de código, con copia
  de cada archivo antes de cambiarlo. En Actividad ves qué cambió y lo
  deshaces tú con un clic.
- Mirar una imagen que tengas en el disco, o una página de un PDF: una foto,
  un escaneo, un diseño, una gráfica. Va con el mismo permiso que leer
  archivos, y la imagen que recibe Muse la ves tú también en tu chat.
- Leer lo que dice un Word, un Excel, un PowerPoint o un PDF, sin que Office
  esté instalado: el texto, las hojas con sus celdas, las diapositivas con
  sus notas. Va con el mismo permiso que leer archivos. En los PDF el texto
  lo saca el reconocimiento de Windows mirando cada página: puede equivocarse
  en una cifra o en el orden de las columnas.
- Ver la pantalla, como foto o como texto, y usar el ratón y el teclado.
- Reconocer texto visible con el OCR local de Windows. Muse recibe el texto.
- Saber qué se mueve en un juego o una página dibujada: hacia dónde y a qué
  velocidad, por escrito y sin mandar fotos. No sabe qué es lo que se mueve, y
  tarda segundos en actuar: no sirve para juegos de reflejos.
- Activar controles compatibles en segundo plano sin mover el puntero.
- Hacer de un tirón una secuencia previsible (un «Guardar como», un
  instalador): Muse manda todos los pasos a la vez y el PC espera a que
  aparezca cada botón y lo pulsa por su nombre, sin consultar a Muse entre
  paso y paso. Si algo no aparece a tiempo, o sale lo que Muse dijo que sería
  mala señal, se para ahí. Solo ahorra tiempo en lo previsible: decidir sigue
  siendo cosa de Muse, y cada decisión suya tarda segundos.
- Leer entera una página o una conversación, sin fotos, y esperar a que
  terminen de contestarle.
- Señalarte algo en la pantalla: si le preguntas dónde está un botón, lo
  rodea con un recuadro. No pulsa nada.
- Saber cuáles son tus carpetas de trabajo (Proyectos), para que no tengas
  que pegar rutas en el chat, con permisos distintos en cada una si quieres.
- Enterarse de lo que pasa en el PC: un trabajo que terminó, un
  recordatorio, un disco lleno, un programa que falla, una descarga acabada.
- Mantener el PC despierto mientras trabaja y mirar si estás en el PC antes
  de interrumpirte.
- Leer lo que has copiado y dejarte un texto listo para pegar (portapapeles).
- Cambiar el volumen y el brillo, bloquear la sesión y, si lo activas,
  suspender, reiniciar o apagar el PC, también a una hora. Apagar y reiniciar
  se preguntan siempre.
- Colocar, minimizar, maximizar o cerrar ventanas por su nombre, sin ir a
  base de clics. Cerrar es pedirlo: el programa puede preguntar si guardas.

## Hablar con Muse sin abrir la app

La mascota de tu Muse puede vivir suelta en el escritorio (se enciende en
Configuración). Un clic saca un **chat rápido**, y también está en el menú del
icono junto al reloj:

- La respuesta llega ahí mismo, con las fotos que Muse crea o manda. Sus
  respuestas sugeridas salen como botones.
- Le mandas una imagen por mensaje y hasta cinco archivos, con el clip, pegando
  o arrastrando. A la imagen se le quitan datos como el lugar donde se hizo; de
  los demás archivos Muse recibe la ruta, y los lee en tu PC si tiene permiso.
- **Enseñarle un archivo sin escribir:** suéltalo sobre la mascota, o enciende
  en Configuración la entrada «Enseñar a Muse» del botón derecho del
  Explorador (en Windows 11 sale dentro de «Mostrar más opciones»). El archivo
  queda adjunto en el chat rápido; no se manda nada hasta que lo mandes tú.
- Los enlaces no se visitan solos: la vista previa sale si la pides.
- Si Muse te escribe, la mascota te lo dice en un globo de cómic que se va solo.
  Tócalo para contestar.
- Lo que escribes a Muse en otro sitio (el móvil, el chat de la app) también
  se ve aquí, para que la conversación no quede a medias.
- Todo queda también en tu chat de siempre. Un «sí» escrito ahí no aprueba
  permisos: esos salen en la ventana de la app.

Con el teclado, desde cualquier programa (se eligen en Configuración):

- **Abrir el chat rápido**: Ctrl + Alt + M de fábrica. Otra vez, lo cierra.
- **Recortar la pantalla**: abre el recorte de Windows y deja la imagen en el
  chat rápido, lista para tu pregunta. Viene apagado. La imagen queda también
  en el portapapeles, como en cualquier recorte.
- **Dictar con la voz**: abre el chat rápido con el dictado de Windows
  (Win + H). Viene apagado. La voz la reconoce Windows con el servicio de
  Microsoft, según tu configuración; la app no graba ni envía audio.
- **Abrir o cerrar «Solo actuar»**: viene apagado, como el modo (más abajo).

El recorte y el dictado están también en el botón del clip del chat rápido.

### Llamada de voz

Un botón de teléfono en el chat rápido para hablar con Muse en directo. Viene
**apagada**; se enciende en Configuración.

- Mientras dura, **el micrófono de este PC se envía a Muse** y su voz suena
  por tus altavoces. La app no graba ni guarda el sonido.
- Lo que dices y lo que contesta Muse quedan escritos en tu chat (los
  transcribe Muse), y se ven en el chat rápido.
- Muse puede usar el PC mientras habláis, con los mismos permisos de siempre.
  Un «sí» dicho de viva voz no aprueba permisos: esos salen en la ventana de
  la app.
- La barra de la llamada dice cómo va (te escucha, habla, trabaja) y tiene
  tres botones: silenciar tu micrófono, dejar de oír a Muse y colgar. También
  se cuelga desde el menú del icono junto al reloj.
- **Ver a Muse hablar** (encendido de fábrica, se quita en Configuración): si
  la mascota está puesta, durante la llamada enseña en directo el vídeo que
  manda Muse, moviendo la boca de verdad, en vez de una animación. El vídeo
  solo baja: de tu PC no sale ninguna imagen, ni de la cámara ni de la
  pantalla. La app lo dibuja y lo tira, no lo guarda. Gasta alrededor de
  1 Mbit/s, y en ese modo el sonido y el vídeo van cifrados (SRTP) directos
  al servidor de medios de Muse, no por la conexión de siempre. Si el vídeo
  no arranca, la llamada sigue solo con voz.
- Se cuelga sola tras un minuto sin que nadie hable, a los 30 minutos, al
  cerrar la app o al desvincular. Solo la empiezas tú: Muse no puede llamar,
  alargar la llamada ni volver a abrir tu micrófono.
- Con altavoces, el micrófono se cierra mientras Muse habla, para que no se
  oiga a sí mismo; por eso no puedes interrumpirle. Con «Uso auriculares»
  sigue abierto.
- Con «Ver a Muse hablar» apagado, o si el vídeo no llega, la mascota usa la
  animación de llamada de tu Muse, que es un bucle.

### Solo actuar (de prueba)

La misma llamada, pero **callada**: le hablas a Muse y lo hace en el PC, sin
oírle. Viene **apagado**; se enciende en Configuración, donde también se le
pone un atajo de teclado. Con él encendido sale un botón de rayo en el chat
rápido.

- Mientras está abierto, **el micrófono de este PC se envía a Muse**, igual
  que en una llamada, y lo que dices queda escrito en tu chat. Todo lo que se
  diga cerca del micrófono le llega, y puede tomarlo como un encargo.
- La voz de Muse no suena. Por eso el micrófono queda abierto todo el rato,
  también con altavoces, y **puedes pedirle otra cosa mientras trabaja**.
- Muse no sabe que no le oyes: sigue diciendo lo que va a hacer. Eso no
  retrasa lo que hace (la orden llega al PC mientras habla), y lo que diga lo
  ves escrito en el chat rápido. Si te pregunta algo, lo lees ahí.
- **Con el atajo no se abre nada:** queda a la vista solo la mascota, con una
  insignia pequeña de micrófono pegada a ella por fuera, que no le tapa nada
  y la sigue si la mueves. Verde: te escucha. Azul con un rayo: está
  trabajando. Rojo con el micrófono tachado: lo has silenciado. Un clic en la
  insignia lo silencia o lo devuelve; un clic en la mascota saca el chat
  rápido. La misma insignia sale en las llamadas normales.
- Si la mascota no está a la vista (no la tienes puesta, la app está delante,
  hay algo a pantalla completa o Muse está usando la pantalla), la señal es
  una pastilla abajo a la derecha, junto al reloj, con una equis para cerrar.
- Con el botón del rayo se abre en el chat rápido, y ahí la barra dice si te
  escucha o está trabajando, y tiene silenciar tu micrófono y cerrar. También
  se cierra con el mismo atajo y desde el menú del icono junto al reloj, que
  mientras tanto dice que el micrófono está abierto.
- Si se cierra solo y el chat rápido no está a la vista, te lo dice la
  mascota (o un aviso de Windows), salvo con «No molestar» puesto.
- Si **no puede abrirse o se corta por un fallo**, se dice siempre, también
  con «No molestar»: lo dice la mascota y, si no está a la vista, un aviso de
  Windows o, cuando Windows no los enseñaría, una pastilla ámbar junto al
  reloj durante unos segundos. Un clic en ella saca el chat rápido con el
  motivo.
- Se cierra solo tras 10 minutos sin que nadie hable, a los 30 minutos, al
  cerrar la app o al desvincular. Sin vídeo.
- Los permisos son los de siempre, y lo que no tiene vuelta atrás se sigue
  preguntando en la ventana de la app.
- Lo que tarda cada encargo lo pone sobre todo Muse: unos 3 a 5 segundos
  desde que terminas de hablar hasta que llega la orden.

### Rutinas

En **Rutinas** guardas con un nombre los encargos que le repites a Muse y los
mandas con un clic, o solos a una hora cada día. La app escribe el encargo en
el chat como si lo escribieras tú, así que los permisos son los de siempre.
Una rutina con hora solo sale si la app está abierta (vale en la bandeja) y
Muse está conectado a esa hora; si no, ese día se salta. Muse no puede guardar,
cambiar ni quitar rutinas. Una rutina sale como mucho una vez al día por sí sola: se
apunta antes de mandarla, y si no se puede apuntar no sale. Si la app no llega
a saber si Muse la recibió, lo dice en la lista y no la repite sola.

Las rutinas llevan un sello. Una que aparezca en el archivo sin haberla
guardado tú desde la app, o que cambie por fuera, no se manda: la app te avisa,
te la enseña entera y espera a que digas «Es mía» o la quites. El sello sube
el listón, no es un muro: otro programa que corra con tu misma cuenta de
Windows podría falsificarlo. Si la app no consigue guardar ese sello la
primera vez, te avisa y ninguna sale sola hasta que pueda (a mano sí). Y si un
guardado falla a medias, la rutina que tenías sigue como estaba: la lista se
escribe aparte y se cambia de una vez, con la versión anterior de copia.

**Rutinas de pasos.** Una rutina también puede llevar pasos: una lista corta
(hasta 12) de órdenes que el PC hace seguidas, sin que Muse piense entre una y
otra. Por ejemplo: abrir tres programas, esperar a que salga una ventana,
pulsar un botón por su nombre y leer lo que hay. Muse la lanza por su nombre
y recibe al final cómo fue cada paso y lo que devolvió cada uno: una rutina
que abre y lee cuatro ventanas le da las cuatro lecturas, no solo la última
(si entre todas pasan de unas 80 000 letras, se recortan y se dice cuáles).
Un paso puede también desplazar una lista hasta que aparezca un texto, para
lo que quedó más arriba o más abajo de lo que se ve.

- **Los pasos no los escribes tú.** Pídele a Muse que haga la tarea una vez y
  que te la guarde como rutina. Muse solo puede *proponerla*: la app te
  enseña cada paso con palabras, entero, y solo se guarda si pulsas
  «Guardar». Después la ves en **Rutinas**, con sus pasos, y puedes quitarla
  o quitarle los pasos.
- **No da ningún permiso.** Cada paso pasa por lo mismo que si Muse lo mandara
  suelto: tus interruptores, las preguntas, la pausa, el freno de los botones,
  las apps excluidas y las carpetas cerradas. Si un paso necesita tu «sí», la
  rutina te lo pregunta ahí; si dices que no, se para.
- **Qué puede llevar:** un comando, ratón y teclado en una ventana dicha y
  señalando por el nombre de lo que se pulsa (nunca por píxeles), leer una
  ventana, la lista de ventanas, colocar una ventana, dejar un texto en el
  portapapeles, volumen y brillo. Fuera quedan los comandos de administrador,
  apagar o bloquear el PC, cambiar archivos, las terminales, los servidores
  MCP y otra rutina.
- **Qué ahorra y qué no.** Ahorra las vueltas de Muse entre paso y paso: una
  tarea de cinco pasos fijos pasa de cinco pensadas a una. No ahorra lo que
  pide criterio (qué es nuevo, qué importa, qué contestar), ni las preguntas
  de permiso. Y es frágil ante los cambios: si una ventana cambia de nombre o
  un botón de texto, la rutina se para en ese paso y Muse sigue a mano; lo ya
  hecho no se deshace. Mover el ratón mientras corre también la para, como
  cualquier acción de pantalla.
- Los pasos van dentro del sello: si alguien cambia uno por fuera, la rutina
  sale como extraña y Muse ya no puede lanzarla hasta que la revises. Se
  apaga entero en **Permisos → Lanzar tus rutinas de pasos** (viene
  encendido). Una rutina dura como mucho 4 minutos, y solo corre una a la vez.
- **Una rutina que se lanza sola (apagado de fábrica).** Muse puede dejar un
  aviso («cuando acabe esta descarga», «a las 9») y pedir que, al saltar, el
  PC lance una de tus rutinas de pasos sin que nadie se lo pida en ese
  momento; después Muse recibe un mensaje con cómo fue. Solo vale para las
  rutinas que tú marques como **«Puede lanzarse sola»** al cambiarla en
  **Rutinas**: Muse no puede marcarla, y si no lo está el aviso sale igual
  pero no se lanza nada. Tenlo claro antes de marcar una: el PC moverá el
  ratón y el teclado sin nadie delante de la conversación, quizá mientras
  trabajas. Cada paso sigue pasando por tus permisos y tus preguntas; mover
  el ratón, pausar a Muse o apagar «Lanzar tus rutinas de pasos» la paran
  (apagarlo deja acabar el paso en marcha y corta los demás);
  y como mucho se lanzan 6 solas en una hora. En **Vigilancia** ves qué encargo
  de Muse lanzaría una rutina y puedes quitarlo. Si Muse te propone pasos
  nuevos para una rutina marcada, la marca se quita.

<p>
  <img src="media/capturas/13-mascota-globo.png" width="49%" alt="La mascota dice el mensaje de Muse en un globo con barra de tiempo">
  <img src="media/capturas/14-chat-rapido-trabajando.png" width="49%" alt="Chat rápido: la mascota enseña que Muse está trabajando">
  <img src="media/capturas/15-chat-rapido.png" width="49%" alt="Chat rápido: la respuesta de Muse con respuestas sugeridas como botones">
  <img src="media/capturas/16-chat-rapido-imagen.png" width="49%" alt="Chat rápido: un gráfico que hizo Muse">
</p>

## Tú mandas

Arriba de **Permisos** una línea dice cómo estás ahora (si Muse puede actuar
solo, si lee o cambia cosas sin preguntar, si pregunta antes, o si no puede
nada) y qué cambiar para dejarle menos.

**Sin preguntar durante un rato** (15 minutos, 30, 1 hora o 2): para una
tarea, lo que tienes en «preguntar» deja de preguntarse ese rato y vuelve
solo. Lo apagado sigue apagado; actuar como administrador, apagar el PC, usar
otras IA y los servidores MCP no cambian. No se guarda en ningún archivo: pausar a Muse o
cerrar la app lo acaba. Solo lo abres tú, desde la app: Muse no tiene ninguna
orden para abrirlo ni alargarlo. Mientras dura es lo mismo que tenerlo en «sin
preguntar»: lo que Muse lea en una web o en un archivo puede torcerle el rumbo
sin que nadie lo vea antes. Se ve en la página Permisos, no en la mascota ni
junto al reloj.

**Más de un Muse** (Configuración → Muse de este PC): añades otro Muse y
cambias de uno a otro. Cada uno guarda su vinculación y su inicio de sesión
del chat, solo se usa uno a la vez y cambiar reinicia la app. Los permisos,
los proyectos, las rutinas y la Actividad son del PC y valen para todos: lo
que abres para uno está abierto para el otro, y en Actividad no se distingue
cuál de los dos actuó. Solo lo cambias tú; Muse no.

En **Permisos → Apps excluidas** eliges las aplicaciones que Muse no puede leer,
fotografiar ni controlar: de las abiertas ahora, las instaladas o eligiendo su
`.exe`. Cubre todo: sus ventanas, sus archivos y carpetas, y los comandos o
llamadas MCP que los nombren. Con alguna exclusión activa solo se pueden capturar
ventanas permitidas. En archivos y comandos se reconocen por el nombre del
programa y sus carpetas: frena, no es una garantía. Con el modo aislado
(más abajo) es Windows quien niega a los comandos de Muse las carpetas de
datos de esas apps.

Los gestores de contraseñas y autenticadores (1Password, Bitwarden, KeePass,
LastPass, Authy y otros), las páginas de contraseñas de cualquier navegador
(Edge, Chrome, Firefox y los demás, por la dirección de la pestaña), los archivos donde los navegadores guardan las
contraseñas y el Administrador de credenciales de Windows están **bloqueados de
fábrica** para todo: pantalla, archivos, comandos y MCP. Se puede quitar en la
misma pestaña. En los comandos solo se lee su texto: frena, no es una garantía.

En **Permisos → Carpetas cerradas**: un interruptor para tus
carpetas personales (Escritorio, Documentos, Descargas, Imágenes, Vídeos,
Música y OneDrive), otro para las del sistema (Windows, Archivos de programa,
ProgramData y las carpetas de otros usuarios) y una lista con las que tú
elijas. Vienen apagados. Con una carpeta cerrada, Muse no puede leerla,
buscar en ella ni cambiarla, aunque los archivos estén en «sin preguntar», y
se rechazan los comandos y las herramientas MCP que la nombren. Solo tú lo
cambias, desde la app.

Hasta dónde llega: en los archivos y las búsquedas el cierre es exacto. En los
comandos y en MCP se reconoce la carpeta por su ruta o su nombre, así que un
comando rebuscado podría llegar sin nombrarla; y con el ratón y el teclado
encendidos, Muse podría abrir un archivo de ahí desde otro programa. Para que
el cierre no dependa de leer el comando está el modo aislado.

**Modo aislado** (**Permisos → Modo aislado**, apagado de fábrica): un espacio
aislado (sandbox) dentro de tu misma cuenta. Los comandos de Muse, las
terminales que abre y los servidores MCP que arranca la app se ejecutan con el
nivel de integridad Bajo de Windows y con una barrera que solo llevan ellos.
Cada carpeta cerrada lleva una marca que Windows comprueba al abrir cada
archivo. No hace falta otro usuario ni ser administrador. Con él:

- Un comando no puede leer una carpeta cerrada, llegue como llegue: otra ruta,
  un enlace, otro programa, el Explorador, una tarea programada, WMI o WSL. Se
  probó todo eso y Windows lo negó. Tampoco puede quitar la marca.
- La carpeta de datos de la app (el token, los permisos, la actividad) queda
  cerrada igual.
- Las carpetas de datos de las apps excluidas y de los gestores de contraseñas
  quedan cerradas solo para lo que lanza Muse: esas apps siguen funcionando.
- Los comandos solo pueden **escribir** en tus Proyectos (los que no estén en
  solo lectura o cerrados) y en una carpeta temporal propia. No pueden instalar
  programas ni cambiar ajustes de Windows, y algunas herramientas no funcionan
  (`ping`, instaladores, las que guardan caché en tu perfil).
- `curl` y las descargas de PowerShell y .NET no funcionan aisladas: Windows no
  presta su conexión segura a un programa aislado. git, npm, node y Python sí
  descargan.
- Un comando no lee el portapapeles ni los títulos de otras ventanas.
- Los comandos de administrador quedan apagados, y lo que Muse escriba con las
  herramientas de archivos fuera de tus Proyectos se pregunta siempre.
- Si una carpeta es a la vez un proyecto y la carpeta de una app excluida,
  manda la exclusión. Un proyecto de solo lectura dentro de otro abierto sigue
  sin poder escribirse.
- Al encenderlo o cambiar una carpeta, ningún comando sale hasta que Windows
  ha terminado de cerrar las carpetas.
- Si Windows no deja cerrar una carpeta, la deja a medias o no deja quitarle la
  marca después, la app lo dice con su nombre y lo vuelve a intentar.

Lo que el modo aislado **no** cierra, y la app te lo dice según tus ajustes:

- Con el ratón y el teclado encendidos, Muse actúa en tu sesión y puede abrir
  un archivo desde otro programa.
- Un comando puede hacer una foto de lo que haya en pantalla.
- Un programa tuyo que maneje un servidor MCP (Blender, Unity, o uno por
  dirección) no va aislado: su herramienta lee lo que ese programa pueda.
- Las carpetas del sistema y las de instalación de los programas (Archivos de
  programa) no se pueden cerrar así: no son tuyas. Para ellas sigue el freno.
- Los archivos donde un navegador guarda las contraseñas solo quedan cerrados
  por Windows si excluyes ese navegador; si no, sigue el freno.
- Mientras una carpeta esté cerrada así, tampoco la leen por su cuenta las apps
  de la Tienda (Fotos, Reproductor multimedia).
- En una unidad sin permisos de Windows (USB en FAT o exFAT, muchas de red) la
  marca no se puede poner; la app avisa de cuáles. Tampoco en una carpeta o un
  archivo que no sea tuyo (lo creó otra cuenta de Windows o un programa abierto
  como administrador): si hay alguno dentro de una carpeta cerrada, la app
  avisa de que esa carpeta quedó a medias.
- Un proyecto cerrado que sea tu perfil entero o un disco no se cierra con
  Windows (dejarían de funcionar otros programas): la app lo avisa y ahí sigue
  solo el cierre de las herramientas de archivos.
- Los comandos heredan las variables de entorno de tu sesión, con o sin modo
  aislado. Si guardas claves en variables de entorno, un comando puede leerlas,
  salvo que enciendas «Ocultar mis claves a los comandos» (más abajo).

Al apagarlo o desinstalar la app, las marcas se quitan.

**Nivel estricto** (en la misma pestaña, apagado de fábrica; solo cuenta con el
modo aislado encendido): lo que Muse lanza va además dentro de un contenedor de
Windows 11 (Microsoft Execution Containers, de Microsoft). El modo aislado
normal deja leer casi todo el PC salvo lo cerrado; el contenedor solo deja leer
lo que se le nombra. Con él:

- Un comando solo lee tus Proyectos, sus herramientas (las carpetas del PATH),
  Windows y los programas instalados. El resto de tu perfil y de tus discos
  recibe «Acceso denegado» sin que tengas que cerrarlo.
- Las carpetas donde están instaladas las apps excluidas también quedan
  negadas.
- `localhost` y la red de casa quedan cerrados para los comandos; internet
  sigue, y `curl` vuelve a funcionar.
- No pone marcas en tus carpetas: la lista viaja con cada comando.

Lo que cambia y lo que **no** cierra:

- Un comando sigue pudiendo hacer una foto de la pantalla, y el ratón y el
  teclado de Muse siguen igual.
- Un servidor que Muse arranque (una web en `localhost`) no se ve desde tu
  navegador.
- Lo que un comando deja en marcha se cierra al acabar, salvo las terminales
  de Muse.
- git usa una copia de tu `.gitconfig` y npm no lee tu `.npmrc`. Una
  herramienta instalada en tu perfil y fuera del PATH no arranca.
- Los programas instalados desde la Tienda de Microsoft (winget, el Python de
  la Tienda) pueden no arrancar dentro. Si tu PowerShell 7 viene de la Tienda,
  las terminales de Muse usan el PowerShell que trae Windows (5.1).
- Hace falta Windows 11 24H2 o posterior con las actualizaciones al día. Si
  falta, sigue el modo aislado normal y la app lo avisa.
- El contenedor es de Microsoft y envía a Microsoft datos de diagnóstico de
  cada ejecución (cuándo empieza y acaba, y si falla). No se puede apagar; si
  no lo quieres, deja el nivel estricto apagado.

Para acciones directas, puedes autorizar hasta diez operaciones del mismo tipo
en la misma ventana durante tres minutos. Activar un botón o marcar una
casilla cubre solo ese mismo control; elegir, desplegar o contraer cubre
cualquier control de la ventana. Solo lo concede la ventana de permiso del PC, nunca el chat.
Pausar a Muse revoca el permiso.

- Cada tipo de acción tiene tres posiciones: desactivado, preguntar cada vez
  o sin preguntar.
- Los perfiles las cambian todas de una vez: Solo mirar, Preguntar todo,
  Trabajo, Manos libres o el tuyo guardado. Solo tú cambias de perfil, desde
  la app; si un perfil deja a Muse hacer más, enseña qué cambia y pregunta
  antes.
- Puedes añadir los servidores MCP de tus programas (Blender, Unity y otros).
  Empiezan apagados, y cada herramienta se pregunta la primera vez que Muse la
  usa, aunque el servidor esté en "sin preguntar", y otra vez si cambia.
- Antes de abrir una ruta de otro equipo, la app te pregunta, aunque los
  archivos estén en "sin preguntar": solo con mirarla, Windows inicia sesión
  allí con tu cuenta. Los equipos donde están tus proyectos ya cuentan como
  permitidos.
- Cuando Muse tiene que preguntar, una ventana explica qué quiere hacer y
  para qué, en palabras normales. También puedes responder desde el chat,
  desde el móvil, cuando no estás en el PC: enciende **Permisos → «Responder a
  los permisos desde el chat»** (viene apagado). Vale en el chat principal y en
  los laterales: Muse añade a su pregunta una referencia corta (como ZL-47K9M)
  y tu «sí» solo cuenta si esa pregunta es lo último que Muse dijo en ese chat.
  Si Muse pregunta dos cosas en un mismo mensaje, no contestes solo «sí»: el PC
  no puede saber a cuál. Si una pregunta caduca en el PC con ese interruptor
  apagado, la app le dice a Muse que existe, para que te lo cuente.
- Actividad guarda qué se hizo, cuándo y con qué resultado, con buscador y
  filtros.
- De fábrica, ejecutar comandos, leer o cambiar archivos, ver la pantalla, el
  portapapeles y los mandos del PC (volumen, brillo, bloquear) preguntan cada
  vez. Administrador, ratón y teclado, suspender o apagar, las aprobaciones
  por chat y la vigilancia vienen desactivados.

<p>
  <img src="media/capturas/08-permiso-comando.png" width="49%" alt="Muse pide permiso para ejecutar un comando">
  <img src="media/capturas/09-permiso-crear-archivo.png" width="49%" alt="Muse pide permiso para crear un archivo">
</p>

## Antes de instalarla

Esta app deja que una IA use tu PC: ejecutar comandos, cambiar archivos, ver
la pantalla y manejar el ratón y el teclado, incluso como administrador si lo
permites.

**El riesgo no es de esta app: es de dejar actuar a una IA sin revisarla.**
Pasa igual con Muse, Claude, Codex o cualquier agente con acceso a un PC: se
equivocan, y un error con acceso total tiene consecuencias. Lo que decides tú
es cuánto puede hacer sin que lo veas antes.

- **De fábrica, pregunta.** Ves el comando o el archivo exacto antes de que
  ocurra. El ratón, el teclado y administrador vienen apagados.
- **"Sin preguntar" es decisión tuya, y es darle la llave.** Con "Ejecutar
  comandos" sin preguntar, un error de Muse puede borrar o estropear cualquier
  cosa de tu cuenta de Windows: archivos, programas, ajustes, también los
  permisos de esta app. Lo que borra un comando no tiene copia: las copias de
  14 días solo cubren lo que cambia con sus herramientas de archivos.
- **Con el ratón y el teclado sin preguntar, actúa como tú** en cualquier
  programa o web donde tengas la sesión abierta: puede enviar un mensaje o
  confirmar una compra.
- **Mientras esté así, la app lo dice** arriba en Permisos, y todo lo que hace
  queda en Actividad.
- **Lo que no tiene vuelta atrás se pregunta siempre**, aunque los comandos
  estén en "sin preguntar": borrar carpetas enteras fuera de tus proyectos,
  formatear un disco, tocar el arranque, borrar claves del registro,
  desinstalar, borrar una cuenta, vaciar la Papelera o descartar trabajo en
  git. Puedes apagarlo.
- **Y antes de pulsar un botón que borra, empieza de cero, envía o compra**,
  aunque el ratón esté en "sin preguntar". Lee lo que pone en el botón, en
  español o inglés: no ve un icono sin texto, un atajo de teclado ni un Intro
  que envía un mensaje. También puedes apagarlo.
- **Usar otra IA de tu PC tiene su propio permiso.** Muse puede encargarle
  trabajo a Claude, Codex, Ollama y otras, con un comando o escribiendo en su
  ventana, y esa IA actúa con sus permisos, no con los de esta app: podría
  tocar lo que a Muse le cerraste, o cambiar esta app. En **Permisos → Usar
  otras IA** eliges bloquearlo, que te pregunte cada vez (así viene, aunque los
  comandos o el ratón estén en "sin preguntar") o que no pregunte. Reconoce las
  más conocidas por su nombre: no ve una con otro nombre, un programa que lance
  una por dentro, la IA integrada en un editor ni una IA abierta en el
  navegador. Frena, no es una garantía.
  Un encargo que nombre la carpeta de esta app o sus ajustes se rechaza siempre.
  Si lo tienes en "sin preguntar", tampoco se te pregunta por lo que le diga a
  esa IA, ni para mandarle el mensaje. La app solo lee el encargo: uno que lo
  pida sin nombrarla pasa, y lo que la otra IA haga por su cuenta no lo ve.
- **Puedes ocultar tus claves a los comandos** (Permisos, apagado de fábrica).
  Hay programas que guardan claves en variables de entorno de Windows
  (`OPENAI_API_KEY`, `GITHUB_TOKEN`...). Encendido, los comandos, las
  terminales, los comandos de administrador y los servidores MCP que arranca
  la app nacen sin las variables con nombre o forma de clave; las herramientas
  que las usen dejan de encontrarlas. Frena, no es una garantía: esas
  variables están también en el registro de Windows, y leerlas de ahí se te
  pregunta siempre, pero un comando rebuscado puede no nombrarlo.
- **Cada proyecto puede tener sus permisos:** trabajar sin preguntar en uno,
  solo leer en otro, no entrar en un tercero.
- **Un borde verde que late rodea la pantalla, y Muse tiene su propio cursor**,
  con su mascota al lado si tu Muse la comparte, mientras la mira o usa el ratón y
  el teclado con las herramientas de la app. Un script o un programa que Muse
  abra con un comando podría usar la pantalla sin encenderlo.

  <img src="media/capturas/17-cursor-de-muse.png" width="49%" alt="El cursor de Muse con su mascota pulsa una tecla, con el borde verde alrededor de la pantalla">
  <img src="media/capturas/18-muse-senala.png" width="49%" alt="Muse señala un botón y dice para qué es">
- **Lo que la app no promete.** Ese freno lee el texto del comando: para
  errores, no un script que esconda lo que hace. La app protege sus propios
  ajustes y te avisa si cambian por fuera, pero no es una caja fuerte frente a
  un agente con comandos libres.
- Puedes parar a Muse en cualquier momento con "Pausar a Muse", en el icono
  junto al reloj o en Permisos: el PC rechaza todo hasta que reanudes. La
  pausa cuelga también la llamada o «Solo actuar» que hubiera y no deja abrir
  otra, y las rutinas con hora no salen: las que tocaban salen al reanudar si
  sigue siendo ese día, no las cambiaste y no cerraste la app. Si lo eliges, la pausa cierra
  también las terminales que Muse dejó abiertas. Un comando largo que seguía en
  segundo plano se corta siempre, y también si cierras la app. Los comandos y las
  terminales en marcha se ven, y se paran uno a uno, en la página «En marcha».
- Si pones el ratón y el teclado en «Bloquear» o «Preguntar» mientras Muse
  está a mitad de una orden de varios pasos, la orden se corta antes del paso
  siguiente.
- En una llamada, la app enseña el micrófono como silenciado solo cuando el
  motor lo confirma. Mientras tanto dice «silenciando…», y si la confirmación
  no llega en tres segundos dice que sigue abierto. Al reabrirlo pasa lo
  contrario: desde que la orden sale ya no se enseña silenciado, y si el motor
  no contesta dice que no se sabe si está abierto. Si dudas, cuelga.
- Los [términos de Muse](https://muse.ai/terms) piden supervisión humana: no
  dejes que borre datos o cambie la configuración del sistema sin revisarlo.
- Lo que Muse haga en tu PC es responsabilidad tuya. La app se entrega tal
  cual, sin garantía (ver [LICENSE](LICENSE)).
- Usa tu propio token y no lo compartas: es una credencial de tu cuenta.

## Estado del proyecto

Para que sepas qué estás instalando:

- **Es un proyecto personal**, de una sola persona y en su tiempo libre. Va por
  la 0.1.x: cambia a menudo y puede fallar.
- **Está escrito con ayuda de asistentes de IA**; el historial del repositorio
  lo muestra. Cada cambio pasa cientos de pruebas automáticas, en el PC del
  autor y en GitHub, antes de publicarse.
- **Se usa a diario en un solo PC**, con Windows 11 y procesador x64. En otros
  equipos se ha probado poco, y en Windows 10 y en ARM, nada.
- **Lo que las pruebas automáticas no cubren:** el Bluetooth, WSL, la
  vinculación y un Muse de verdad. Eso se prueba a mano, y no en cada versión.
- **Poco probado en uso real:** el modo aislado y su nivel estricto (con
  carpetas y apps de prueba, no con las de verdad), «Ocultar mis claves a los
  comandos», las rutinas con hora, el dictado, el recorte de pantalla, los
  mandos del PC (volumen, brillo, suspender, apagar), la llamada de voz, la
  mascota en directo, el modo «Solo actuar» y que Muse mire imágenes y PDF
  del disco (visto una vez con un Muse de verdad; lo demás, con archivos de
  prueba).
- **Visto con un Muse de verdad, pero poco:** que un comando largo siga solo y el
  PC avise al terminar (dos veces; en la última, sin gastar turnos esperando).
  Pararlo desde la app, solo con dobles.
- **Nuevo y sin probar con un Muse de verdad:** «Sin preguntar durante un
  rato», leer documentos de Word, Excel, PowerPoint y PDF, «Enseñar a Muse»,
  y tener más de un Muse en el PC. Se probaron con dobles y con documentos
  de prueba. **Vincular un segundo Muse no se ha probado nunca**: la app
  aparta lo del primero y empieza de cero, pero el paso por Bluetooth con una
  segunda cuenta está por ver.
- **Lleva dos binarios de terceros descargados aparte**, sin modificar y
  comprobados por su huella al crear el instalador: la biblioteca de sonido
  Opus (para ver a Muse hablar en la llamada) y el ejecutor de contenedores
  de Microsoft (para el nivel estricto del modo aislado). El de Microsoft
  solo se ejecuta si enciendes el nivel estricto. Sus licencias, y las del
  resto de dependencias, están en
  [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
- **No tiene una auditoría de seguridad profesional.** En diciembre de 2026 se
  hizo una revisión interna. Lo que encontró, lo que se hizo con cada cosa y
  qué protecciones son firmes y cuáles solo frenan está en
  [SECURITY.md](SECURITY.md).
- **Problemas conocidos:** en algún PC el motor no arranca después de
  actualizar, y la causa no está encontrada; Diagnóstico dice el motivo que ve.
  RivaTuner (el contador de FPS de MSI Afterburner) puede cerrar el navegador
  interno del chat; la app lo vuelve a abrir sola. El resto, en las
  [incidencias](https://github.com/rody8708/zendrhax-link/issues).

## Qué necesitas

- Windows 11 de 64 bits. El instalador también acepta Windows 10 versión
  2004 o posterior, pero ahí no está probada.
- Un PC con procesador Intel o AMD (x64). En los PC con ARM (Snapdragon) no se
  ha probado.
- La app está en español, inglés y japonés. La traducción al japonés se hizo con
  IA; se agradecen las correcciones de personas nativas.
- Tu propia cuenta de Muse y la app de Muse en el móvil.
- Tu propio token del SDK de dispositivos, de
  <https://gadgets.muse.ai/settings/sdk-tokens>.
- Un adaptador Bluetooth USB (el interno suele serlo), solo para vincular.
- La virtualización activada en la BIOS/UEFI del PC (casi todos la traen
  activada), solo para vincular. La app lo comprueba, activa el componente de
  Windows que hace falta y te avisa si lo que falta es el ajuste de la BIOS.

## Instalar

1. Descarga `ZendrhaxLink-Setup-<versión>.exe` de
   [Releases](https://github.com/rody8708/zendrhax-link/releases/latest) y
   ejecútalo. Se instala para tu usuario, sin administrador. El instalador
   no está firmado para Windows, así que SmartScreen avisa la primera vez. Si
   quieres comprobarlo antes de abrirlo, mira [más abajo](#comprobar-el-instalador).
2. Abre la app y sigue "Conexión": pega tu token y vincula el PC.
3. Elige tus permisos.

<a id="comprobar-el-instalador"></a>
**Comprobar el instalador (opcional).** Cada instalador lleva al lado un archivo
`.sig`, firmado con una clave que no está en GitHub. La app lo comprueba sola al
actualizarse; para uno que bajes a mano, pon los dos archivos y
[`verify.ps1`](installer/verify.ps1) en la misma carpeta y ejecuta allí:

```powershell
powershell -ExecutionPolicy Bypass -File verify.ps1 ZendrhaxLink-Setup-<versión>.exe
```

Vale lo que valga tu copia de `verify.ps1`: guarda la que ya sea de fiar para las
versiones siguientes. No quita el aviso de SmartScreen.

La vinculación se hace una sola vez, por Bluetooth, con la app de Muse del
móvil (Ajustes › Dispositivos, con "Allow community devices" activado).
Windows no puede emitir el anuncio Bluetooth que el móvil busca, así que la
app lo hace a través de un Linux pequeño propio. El móvil y la app enseñan el
mismo código de seis cifras: si coincide, acéptalo primero en el PC y luego en
el móvil. Después dale a continuar; cuando el móvil enseñe una red wifi (puede
llamarse «Use current connection»), déjala elegida y dale a continuar otra vez:
hasta entonces no termina de vincularse, y tu wifi no cambia. Si la app de Muse
da un error, dale a conectar de nuevo. Sin tu sí, el token no sale del PC.

Si ya habías vinculado antes y ahora el móvil falla o no enseña el código,
olvida este PC (`MuseGadget…`) en los ajustes de Bluetooth del teléfono e
inténtalo otra vez.

Sobre el Linux y tu Bluetooth:

- Instala WSL, un Ubuntu propio y usbipd-win desde sus sitios oficiales
  (varios cientos de MB), solo cuando pulsas el botón. Windows pide
  administrador en algunos de esos pasos.
- Le presta tu adaptador Bluetooth a ese Linux unos minutos y lo devuelve al
  terminar, al fallar o al cancelar. Mientras tanto Windows se queda sin
  Bluetooth.
- Cierra antes Steam y los juegos: si un programa está usando el Bluetooth,
  Windows no deja prestarlo. La app te dice cuál es, si Windows lo apuntó.
- Comparte el adaptador solo cuando aceptas vincular, y deja de compartirlo
  al acabar el intento, salga bien o mal. Windows pide administrador las dos
  veces. Si dices que no, o cierras la app a medias, sigue compartido en tu
  red local: la app te avisa y tiene el botón para dejar de compartirlo. Lo
  mismo si vinculaste con la 0.1.47 o anterior.
- En algunos PC el adaptador no vuelve hasta apagar el PC del todo. La app
  te lo dice si pasa.
- Se ha hecho de principio a fin en dos PC; con el código de seis cifras, que
  llegó en la 0.1.78, en uno. Con otros adaptadores y móviles está sin probar.

| | |
|---|---|
| ![Conexión: el asistente de vinculación y sus pasos](media/capturas/00-primeros-pasos.png) | ![El asistente espera a que añadas el dispositivo desde la app de Muse](media/capturas/00b-vincular-movil.png) |

Después la app vive junto al reloj (y, si quieres, también como mascota en el
escritorio), arranca con Windows si quieres y se actualiza desde Configuración
cuando pulsas el botón.

**Si no conecta**, abre **Diagnóstico** en la app. Revisa el token, la
vinculación, la red, la conexión con Muse, el Bluetooth y lo demás, dice en
claro qué falla y cómo arreglarlo, y tiene un botón **Copiar informe** para
pedir ayuda. El informe no lleva nombres, rutas, tokens ni conversaciones.

**Si pone «El motor no arranca; mira Diagnóstico»**, la parte de la app que
habla con Muse se cierra nada más abrirse. Diagnóstico dice por qué (otra copia
abierta, el antivirus, una instalación a medias o un error) y qué hacer.

**Para avisar de un fallo**, pulsa **Informar de un problema** en Diagnóstico:
copia el informe y abre el
[formulario de problemas](https://github.com/rody8708/zendrhax-link/issues/new?template=bug.yml)
en GitHub (hace falta una cuenta, que es gratis). Cuenta qué pasa y pega el
informe. La app no envía nada por su cuenta: lo mandas tú.

**Si pone «Muse se está reiniciando; vuelve solo»**, el servidor de tu Muse avisó
de que se reiniciaba: suele volver en un par de minutos sin que hagas nada.

**Si se queda en «Esperando a que Muse despierte…»** o en «Sin conexión;
reintentando…» y antes funcionaba, puede que el servidor de tu Muse esté dormido:
Meta lo suspende a ratos, y por ahora no deja que
un dispositivo lo despierte
([aviso abierto](https://github.com/meta/muse-gadget-sdk/issues/701)).
Abre Muse en el móvil, en la web o en el chat de la app, y el PC se conecta solo.

## Capturas

| | |
|---|---|
| ![Permisos: el perfil, y bloquear, preguntar o permitir para cada tipo de acción](media/capturas/02-permisos.png) | ![Inicio con el tema claro](media/capturas/12b-inicio-claro.png) |
| ![Actividad](media/capturas/01-actividad.png) | ![Proyectos](media/capturas/04-proyectos.png) |
| ![Vigilancia](media/capturas/05-vigilancia.png) | ![Presencia y encargos](media/capturas/06-vigilancia-presencia-encargos.png) |
| ![En marcha: los comandos y las terminales de Muse](media/capturas/03-en-marcha.png) | ![Configuración](media/capturas/07-configuracion.png) |
| ![Una terminal que Muse tiene abierta](media/capturas/11-terminal.png) | ![Muse pide ver la pantalla](media/capturas/10-permiso-ver-pantalla.png) |

Todas las capturas y el vídeo salen de una copia de demostración con datos
inventados. Hay más en [`media/`](media).

## Privacidad

- Sin servidores propios ni telemetría. La app habla con Muse (Meta) por el
  SDK oficial y muestra muse.ai sin modificarla.
- Una excepción, de Microsoft y apagada de fábrica: con el nivel estricto del
  modo aislado, el ejecutor de contenedores de Microsoft le envía a Microsoft
  datos de diagnóstico de cada ejecución, y eso no se puede apagar. Con el
  nivel estricto apagado, ese programa no se ejecuta.
- A Muse le llega lo que tú permites: la salida de los comandos, los
  archivos que lee, las fotos o el texto de las ventanas y los avisos del PC
  que actives. Lo que Meta hace con ello lo rigen sus
  [términos](https://muse.ai/terms) y su [privacidad](https://muse.ai/privacy).
- El token, la vinculación, los permisos, el historial de Actividad y los
  registros se quedan en tu PC. El token y las claves de la vinculación van
  cifrados para tu cuenta de Windows; si Windows no puede cifrarlos, no se
  escriben en el disco. El historial oculta lo que parece una contraseña o una
  clave, también si el mismo valor vuelve a salir en un error. Ninguna de las dos cosas protege de un programa que
  ya corra con tu cuenta.
- Si pides la vista previa de un enlace en el chat rápido, tu PC visita esa página
  y ella ve tu dirección IP. Si no la pides, no la visita.
- Una vez al día la app pregunta a GitHub si hay una versión nueva. Se apaga
  en Configuración.
- Una imagen o una página de PDF que Muse mira sale de tu PC hacia Muse
  (Meta), igual que una captura, y queda en tu chat. La app la manda reducida
  y dibujada de nuevo, sin los datos que la foto llevaba dentro (dónde y con
  qué cámara se hizo); lo que se ve en la imagen sí le llega. La app no la
  guarda ni apunta en sus registros de qué archivo se trata.
- El texto de un documento que Muse lee (Word, Excel, PowerPoint, PDF) le
  llega a Muse (Meta), como cualquier archivo que lee. La app no lo guarda ni
  lo apunta en sus registros.
- Lo que Muse lee de tu portapapeles le llega a Muse, como un archivo que lee.
  La app no guarda ese texto ni lo apunta en sus registros.
- El dictado es el de Windows: el audio lo reconoce Windows con el servicio de
  Microsoft, según tu configuración. Ahí la app no graba ni envía audio.
- En una llamada de voz, que solo empiezas tú y viene apagada, el micrófono de
  este PC se envía a Muse hasta que se cuelga. La app no graba el sonido ni
  apunta lo que se dice; Muse lo deja escrito en tu chat, como cualquier
  mensaje. Con «Ver a Muse hablar», el vídeo de Muse baja a tu PC y se
  dibuja en la mascota sin guardarse; de tu PC no sube ninguna imagen.
- El modo «Solo actuar», que también viene apagado, es esa misma llamada sin
  oír a Muse: el micrófono se envía a Muse mientras esté abierto (hasta 10
  minutos sin hablar, 30 en total).
- Las rutinas se guardan en tu PC y salen como mensajes tuyos a Muse. Los
  pasos de una rutina de pasos se le enseñan a Muse cuando los pide.
- «Informar de un problema» abre GitHub en tu navegador. El informe va en tu
  portapapeles y lo pegas tú: no lleva nombres, rutas ni conversaciones, y la
  app enseña el texto exacto antes de copiarlo.

## Límites

- El token del SDK es para uso personal y no comercial, según los
  [términos del Gadget SDK](https://gadgets.muse.ai/sdk-terms). Por eso la
  app es gratuita, no lleva anuncios y nunca incluye un token: cada persona
  pone el suyo. No está en tiendas de aplicaciones, como la de Microsoft; sí en
  winget, el catálogo público de instaladores de Windows. Esos términos no
  dicen qué pasa con una app pública en la que cada uno pone su token, y Meta
  no lo ha aclarado.
- El SDK no tiene soporte de Meta y puede cambiar o dejar de funcionar sin
  aviso.
- Desde el PC se pueden mandar imágenes al chat, pero no otros archivos: es un
  límite del SDK.
- Algunos programas no dejan que se capture su ventana: juegos con sistema
  antitrampas, vídeo protegido, algunas apps de bancos. Muse no puede verlos; la
  app se lo dice para que no insista, y no intenta saltárselo.
- De una imagen del disco, Muse ve una copia de 2000 píxeles de lado como
  mucho; para la letra pequeña tiene que pedir un trozo. Abre lo que Windows
  sabe abrir (JPEG, PNG, GIF, BMP, TIFF, WebP; HEIC si tu PC tiene ese
  códec) y los PDF sin contraseña. Word, Excel y similares no son imágenes:
  su texto se lee con otra herramienta.
- De un documento Muse recibe el texto, no el aspecto: sin imágenes, gráficos
  ni formato. No se abren los .doc, .xls y .ppt antiguos, los protegidos con
  contraseña ni los de OpenDocument. El texto de un PDF sale por
  reconocimiento óptico, cinco páginas cada vez.
- Con más de un Muse, las rutinas con hora y los avisos van al Muse que esté
  conectado en ese momento.
- Meta puede suspender el servidor de tu Muse, y entonces el PC sale sin conexión
  hasta que abras Muse.
- Muse actúa con los permisos de tu usuario de Windows.
- Las protecciones frente a los comandos (apps excluidas, carpetas cerradas, el
  freno, ocultar las claves) leen el texto del comando: frenan un error, no a
  un comando que esconda lo que hace. Solo con el modo aislado es Windows quien
  niega el acceso, y tampoco lo cubre todo. La tabla completa está en
  [SECURITY.md](SECURITY.md).
- Nada de esto defiende de un programa malicioso que ya corra con tu cuenta de
  Windows.

## Para desarrolladores

- `engine/`: el dispositivo, en Python, sobre el
  [Muse Gadget SDK](https://github.com/meta/muse-gadget-sdk)
  oficial de Meta (en `vendor/`, sin modificar).
- `app/`: la app de Windows, C# y WinUI 3.
- `installer/`: el instalador, Inno Setup.
- `tools/get_opus.py` y `tools/get_mxc.py`: al crear el instalador bajan la
  biblioteca Opus y el ejecutor de contenedores de Microsoft, fijados por su
  huella. No están en el repositorio.

La documentación técnica completa está en [docs/TECNICO.md](docs/TECNICO.md).

## Licencia

Hecho por Zendrhax. [Apache 2.0](LICENSE); ver también [NOTICE](NOTICE) y los
[avisos de terceros](THIRD-PARTY-NOTICES.md).

"Muse" y "Meta" son marcas de sus dueños. La licencia cubre el código; usar
el SDK con Muse sigue sujeto a los términos del token.
