namespace MuseWindows;

/// <summary>
/// Cada texto de la app, en español como está escrito en las pantallas y en el
/// código, con su traducción al inglés. <c>python tools/check_strings.py</c>
/// avisa si falta o sobra alguno.
/// </summary>
internal static class Strings
{
    public static readonly Dictionary<string, string> English = new()
    {
        ["Permitir esta acción en esta ventana durante 3 minutos"] = "Allow this action in this window for 3 minutes",
        ["Permitir activar este mismo control durante 3 minutos"] = "Allow operating this same control for 3 minutes",
        ["El permiso temporal cubre hasta 10 veces este mismo control en esta ventana de {0}, nunca otro botón. Para revocarlo, pausa a Muse."] = "Temporary permission covers up to 10 uses of this same control in this {0} window, never another button. Pause Muse to revoke it.",
        ["Muse quiere activar un control sin mover el ratón"] = "Muse wants to operate a control without moving the mouse",
        ["Windows leerá también el texto visible en una imagen de la ventana. Muse recibirá el texto reconocido."] = "Windows will also read visible text from an image of this window. Muse will receive the recognized text.",
        ["El permiso temporal cubre hasta 10 acciones del mismo tipo en cualquier control de esta ventana de {0}. Muse identifica la tarea. Para revocarlo, pausa a Muse."] = "Temporary permission covers up to 10 actions of the same kind on any control in this {0} window. Muse identifies the task. Pause Muse to revoke it.",
        ["Seleccionar"] = "Select",
        ["Cambiar el estado"] = "Toggle",
        ["Desplegar"] = "Expand",
        ["Contraer"] = "Collapse",
        ["Permitir por 3 minutos"] = "Allow for 3 minutes",
        ["Excluir"] = "Exclude",
        ["Quitar exclusión"] = "Remove exclusion",
        ["Abiertas ahora"] = "Open now",
        ["Bloqueado de fábrica. Muse no puede ver ni tocar 1Password, Bitwarden, KeePass, LastPass, NordPass, Proton Pass, Authy y otros gestores y autenticadores, ni sus archivos, ni las páginas de contraseñas de cualquier navegador ni donde lo guardan, ni el Administrador de credenciales de Windows. Vale para la pantalla, los archivos, los comandos y los servidores MCP. En los comandos solo se lee su texto: frena, no es una garantía."] = "Blocked by default. Muse can't see or touch 1Password, Bitwarden, KeePass, LastPass, NordPass, Proton Pass, Authy and other password managers and authenticators, their files, any browser's password pages or where browsers keep them, or Windows Credential Manager. It covers the screen, files, commands and MCP servers. For commands only their text is checked: it is a brake, not a guarantee.",
        ["Bloquear los gestores de contraseñas"] = "Block password managers",
        ["Dejarlo bloqueado"] = "Keep it blocked",
        ["Muse podría ver sus ventanas, leer sus archivos y los de las contraseñas de tu navegador, y usarlos en comandos, según el resto de permisos.\n\nUna contraseña que llega al chat ya no se puede borrar de ahí."] = "Muse could see their windows, read their files and your browser's password files, and use them in commands, depending on your other permissions.\n\nA password that reaches the chat can't be removed from there.",
        ["Quitar el bloqueo"] = "Lift the block",
        ["¿Dejar que Muse llegue a tus gestores de contraseñas?"] = "Let Muse reach your password managers?",
        ["Apps excluidas"] = "Excluded apps",
        ["Apps excluidas ({0})"] = "Excluded apps ({0})",
        ["Buscar el .exe"] = "Find the .exe",
        ["Buscar por nombre"] = "Search by name",
        ["Elegir archivo .exe…"] = "Choose an .exe file…",
        ["Excluir una aplicación"] = "Exclude an app",
        ["Instaladas"] = "Installed",
        ["Muse no podrá llegar a estos programas de ninguna forma: ni ver o usar sus ventanas, ni sus archivos, ni nombrarlos en comandos o servidores MCP. Con alguna excluida, solo puede hacer fotos de ventanas sueltas, nunca de la pantalla entera."] = "Muse can't reach these programs in any way: not their windows, not their files, not naming them in commands or MCP servers. While any app is excluded, it can only capture single windows, never the whole screen.",
        ["Ninguna coincide."] = "No matches.",
        ["Para un programa que no sale en las otras listas: elige su archivo .exe."] = "For a program that isn't in the other lists: choose its .exe file.",
        ["Se excluye el programa entero, por su ejecutable: todas sus ventanas, su programa y sus carpetas. Muse no podrá verlo, usarlo, abrirlo ni leer sus archivos."] = "The whole program is excluded by its executable: all its windows, its program and its folders. Muse can't see it, use it, open it or read its files.",
        ["Cubre la pantalla, los archivos, los comandos y los servidores MCP: tampoco puede abrir, cerrar ni leer los archivos o carpetas de esas apps. En archivos y comandos se reconocen por el nombre del programa y sus carpetas: frena, no es una garantía. El modo aislado lo cierra de verdad."] = "It covers the screen, files, commands and MCP servers: Muse can't open, close or read those apps' files or folders either. In files and commands they are recognized by the program's name and folders: it is a brake, not a guarantee. Isolated mode closes that for real.",
        ["El modo aislado está encendido: Windows niega a los comandos, las terminales y los servidores MCP que arranca la app las carpetas de datos de estas apps y de los gestores de contraseñas, lleguen como lleguen, y las apps siguen funcionando. Carpetas cerradas así: {0}. Las carpetas donde están instaladas no se pueden cerrar así (no guardan tus datos). Un comando sí puede hacer una foto de la pantalla con su ventana a la vista."] = "Isolated mode is on: Windows denies the commands, the terminals and the MCP servers the app starts the data folders of these apps and of password managers, however they get there, and the apps keep working. Folders closed this way: {0}. The folders where they are installed cannot be closed this way (they do not hold your data). A command can still take a screenshot with their window in view.",
        ["Carpetas de apps excluidas y gestores de contraseñas cerradas por Windows: {0}."] = "Folders of excluded apps and password managers closed by Windows: {0}.",
        ["{0} ya está excluida."] = "{0} is already excluded.",
        ["{0} · ya excluida"] = "{0} · already excluded",
        ["Ninguna aplicación excluida"] = "No apps excluded",
        ["Con el permiso de pantalla, Muse puede reconocer texto en imágenes. Con el permiso de control, también puede activar botones en segundo plano."] = "With screen access, Muse can recognize text in images. With control access, it can also activate buttons in the background.",
        ["1 proyecto con permisos propios"] = "1 project with custom permissions",
        ["Abrir chat"] = "Open chat",
        ["Actividad reciente"] = "Recent activity",
        ["Apariencia"] = "Appearance",
        ["Aquí aparecerán las acciones que Muse solicite en este PC."] = "Actions Muse requests on this PC will appear here.",
        ["Bloqueado"] = "Blocked",
        ["Bloquear"] = "Block",
        ["Chat con Muse"] = "Chat with Muse",
        ["Completa la vinculación para usar Muse en este equipo."] = "Finish pairing to use Muse on this PC.",
        ["Comprueba los detalles antes de decidir."] = "Check the details before you decide.",
        ["Conexión"] = "Connection",
        ["Control"] = "Control",
        ["Controla lo que Muse puede hacer en este equipo."] = "Control what Muse can do on this PC.",
        ["Apagado"] = "Off",
        ["Encendido"] = "On",
        ["Este PC rechaza las solicitudes de Muse hasta que reanudes."] = "This PC will decline requests from Muse until you resume.",
        ["Gestionar"] = "Manage",
        ["Hay {0} solicitudes pendientes."] = "{0} requests are waiting.",
        ["Inicio"] = "Home",
        ["Muse en tu PC"] = "Muse on your PC",
        ["Muse está en pausa"] = "Muse is paused",
        ["Muse necesita tu permiso"] = "Muse needs your permission",
        ["Perfil activo"] = "Active profile",
        ["Permitido"] = "Allowed",
        ["Permitir siempre"] = "Always allow",
        ["Permitir una vez"] = "Allow once",
        ["Preguntar"] = "Ask",
        ["Revisar solicitud"] = "Review request",
        ["Sistema"] = "System",
        ["Tema claro"] = "Light theme",
        ["Tema oscuro"] = "Dark theme",
        ["Usar tema de Windows"] = "Use Windows theme",
        ["Ver conexión"] = "View connection",
        ["Ver proyectos"] = "View projects",
        ["Ver todo"] = "View all",
        ["{0} proyectos con permisos propios"] = "{0} projects with custom permissions",
        ["Cerrando Zendrhax Link y finalizando las tareas pendientes…"] = "Closing Zendrhax Link and finishing pending tasks…",
        ["Descarga cancelada."] = "Download cancelled.",
        ["Espera a que termine la vinculación para actualizar."] = "Wait for pairing to finish before updating.",
        ["Guardando permiso…"] = "Saving permission…",
        ["La descarga no avanzó. Vuelve a intentarlo."] = "The download stalled. Please try again.",
        ["Las herramientas de archivos guardan copias de hasta 100 MiB por archivo durante un máximo de 14 días, con 1 GiB en total. Si falla la copia se cancela el cambio. Los comandos de terminal quedan fuera."] =
            "File tools keep copies up to 100 MiB per file for up to 14 days, with a total limit of 1 GiB. Changes are cancelled if the backup fails. Terminal commands are excluded.",
        ["No se confirmó el permiso. Reintenta antes de cerrar. Al reiniciar se usarán los últimos permisos guardados."] =
            "The permission was not confirmed. Retry before closing. Restarting will restore the last saved permissions.",
        ["No se pudo borrar la copia de las claves que la vinculación dejó en su Linux. La app lo vuelve a intentar sola; si no quieres esperar, pulsa «Quitar el Linux de vinculación» y se borra entera."] = "Could not delete the copy of the keys that pairing left in its Linux. The app keeps trying on its own; if you would rather not wait, press “Remove the pairing Linux” and all of it is deleted.",
        ["No se pudo verificar el adaptador original. Comprueba la conexión y vuelve a intentarlo."] =
            "Could not verify the original adapter. Check the connection and try again.",
        ["No se pudo verificar que este Linux pertenezca a Zendrhax Link. Se ha conservado."] =
            "Could not verify that this Linux distribution belongs to Zendrhax Link. It has been kept.",
        ["Primero hay que devolver el adaptador Bluetooth original."] = "Return the original Bluetooth adapter first.",
        // La virtualización que WSL necesita
        ["A Windows le falta activar «Plataforma de máquina virtual», que su Linux integrado necesita para arrancar. Pulsa «Continuar»: la app la activa (pide permiso de administrador) y después habrá que reiniciar el PC."] =
            "Windows still needs “Virtual Machine Platform” turned on; its built-in Linux cannot start without it. Press “Continue”: the app turns it on (it asks for administrator permission) and then the PC has to be restarted.",
        ["La virtualización está apagada en la BIOS/UEFI de este PC, y el Linux integrado de Windows la necesita. Reinicia, entra en la configuración de la BIOS/UEFI y actívala (suele llamarse Intel VT-x, AMD-V o SVM). Después abre esta app y pulsa «Continuar»."] =
            "Virtualization is turned off in this PC's BIOS/UEFI, and the Linux built into Windows needs it. Restart, open the BIOS/UEFI setup and turn it on (it is usually called Intel VT-x, AMD-V or SVM). Then open this app and press “Continue”.",
        ["Windows tiene la virtualización activada, pero no la ha puesto en marcha. Reinicia el PC, abre esta app y pulsa «Continuar». Si ya reiniciaste y sigue igual, puede que el hipervisor de Windows esté desactivado (algunos juegos y emuladores lo piden): mira «Detalles técnicos»."] =
            "Windows has virtualization turned on, but has not started it. Restart the PC, open this app and press “Continue”. If you already restarted and nothing changed, the Windows hypervisor may be disabled (some games and emulators ask for that): see “Technical details”.",
        ["El Linux integrado de Windows dice que este equipo no puede arrancar máquinas virtuales. Comprueba que la virtualización está activada en la BIOS/UEFI; si este Windows es a su vez una máquina virtual, activa en ella la virtualización anidada. Mira «Detalles técnicos»."] =
            "The Linux built into Windows says this computer cannot start virtual machines. Check that virtualization is turned on in the BIOS/UEFI; if this Windows is itself a virtual machine, turn on nested virtualization for it. See “Technical details”.",
        ["No se pudo activar «Plataforma de máquina virtual». Actívala a mano en «Activar o desactivar las características de Windows», reinicia el PC y pulsa «Continuar»."] =
            "“Virtual Machine Platform” could not be turned on. Turn it on by hand in “Turn Windows features on or off”, restart the PC and press “Continue”.",
        ["Virtualización de Windows"] =
            "Windows virtualization",
        ["Activada: el Linux integrado de Windows puede arrancar."] =
            "On: the Linux built into Windows can start.",
        ["A Windows le falta activar «Plataforma de máquina virtual», que su Linux integrado necesita."] =
            "Windows still needs “Virtual Machine Platform” turned on; its built-in Linux needs it.",
        ["El asistente de Conexión la activa por ti; después hay que reiniciar el PC."] =
            "The assistant in Connection turns it on for you; then the PC has to be restarted.",
        ["La virtualización está apagada en la BIOS/UEFI de este PC. Sin ella no se puede vincular."] =
            "Virtualization is turned off in this PC's BIOS/UEFI. Pairing is not possible without it.",
        ["Reinicia, entra en la configuración de la BIOS/UEFI y actívala (suele llamarse Intel VT-x, AMD-V o SVM)."] =
            "Restart, open the BIOS/UEFI setup and turn it on (it is usually called Intel VT-x, AMD-V or SVM).",
        ["Windows tiene la virtualización activada, pero no la ha puesto en marcha."] =
            "Windows has virtualization turned on, but has not started it.",
        ["Reinicia el PC. Si sigue igual, puede que el hipervisor de Windows esté desactivado: el asistente de Conexión dice cómo volver a activarlo en «Detalles técnicos»."] =
            "Restart the PC. If nothing changes, the Windows hypervisor may be disabled: the assistant in Connection says how to turn it back on under “Technical details”.",
        ["Este Windows no puede arrancar máquinas virtuales, y la vinculación las necesita."] =
            "This Windows cannot start virtual machines, and pairing needs them.",
        ["Si este Windows es a su vez una máquina virtual, activa en ella la virtualización anidada."] =
            "If this Windows is itself a virtual machine, turn on nested virtualization for it.",
        ["No se pudo hacer este paso como administrador. Vuelve a intentarlo; si se repite, mira «Detalles técnicos»."] =
            "This step could not be done as administrator. Try again; if it happens again, see “Technical details”.",
        ["Windows dijo que había instalado el Linux de vinculación, pero no aparece. Reinicia el PC, abre esta app y " +
         "pulsa «Continuar». Si sigue igual, mira «Detalles técnicos»."] =
            "Windows said it installed the pairing Linux, but it is not there. Restart the PC, open this app and " +
            "press “Continue”. If it happens again, see “Technical details”.",
        ["El Linux de vinculación se descargó, pero Windows no deja comprobar que es el de esta app. Reinicia el PC y " +
         "pulsa «Continuar»: no se descargará otra vez. Si sigue igual, mira «Detalles técnicos»."] =
            "The pairing Linux was downloaded, but Windows does not let this app check that it is its own. Restart " +
            "the PC and press “Continue”: it will not be downloaded again. If it happens again, see “Technical details”.",
        ["¿Cerrar sin confirmar los permisos?"] = "Close without confirming permissions?",
        ["Al reiniciar pueden volver los permisos anteriores. Puedes cancelar y reintentar el guardado."] =
            "Previous permissions may return when restarting. You can cancel and retry saving.",
        ["Cerrar de todos modos"] = "Close anyway",
        ["Reintentar"] = "Retry",
        ["Se eliminará permanentemente la distribución {0} con todos sus archivos. La vinculación actual se conserva. Si algún día vuelves a vincular y el móvil falla, olvida antes este PC en los ajustes de Bluetooth del teléfono."] =
            "The distribution {0} and all its files will be permanently deleted. Your current pairing will be kept. If you ever pair again and the phone fails, forget this PC first in the phone's Bluetooth settings.",
        ["Termina la vinculación y guarda los permisos antes de actualizar."] = "Finish pairing and save permissions before updating.",
        ["Copia de recuperación · {0}"] = "Backup · {0}",
        ["Las últimas 2.000 acciones de Muse en este PC, de la más reciente a la más antigua."] = "The last 2,000 actions by Muse on this PC, newest first.",

        // --- Ventana principal y bandeja ---
        ["Zendrhax Link"] = "Zendrhax Link",
        ["Actividad"] = "Activity",
        ["Permisos"] = "Permissions",
        ["Vigilancia"] = "Monitoring",
        ["Proyectos"] = "Projects",
        ["Crear un archivo de texto"] = "Create a text file",
        ["Lo que se escribe en el archivo"] = "What is written to the file",
        ["Anterior"] = "Previous",
        ["¿Es tu móvil?"] = "Is it your phone?",
        ["Escribir en «{0}»: {1}"] = "Type in “{0}”: {1}",
        ["Pulsar {0} en «{1}»"] = "Press {0} in “{1}”",
        ["Pulsar {0} en «{1}». {2}"] = "Press {0} in “{1}”. {2}",
        ["Muse quiere conectar con otro equipo"] = "Muse wants to connect to another computer",
        ["Para abrir {0}"] = "To open {0}",
        ["Al conectar, Windows entra con tu usuario y le manda a ese equipo una huella de tu contraseña. Permítelo solo si es un equipo tuyo o de confianza"] =
            "When it connects, Windows signs in as you and sends that computer a fingerprint of your password. Allow it only if it is your own computer or one you trust",
        ["Ya le dejaste leer este archivo, pero ha cambiado desde entonces: por eso se vuelve a preguntar"] =
            "You already let it read this file, but it has changed since then: that is why it asks again",
        ["Es la primera vez que Muse usa esta herramienta, o ha cambiado desde que la aceptaste. Si la permites, no se vuelve a preguntar por ella mientras no cambie"] =
            "This is the first time Muse uses this tool, or it changed since you accepted it. If you allow it, you will not be asked about it again while it stays the same",
        ["Usar esta herramienta"] = "Use this tool",
        ["Pega: {0}"] = "Pastes: {0}",
        ["Pega archivos: {0}"] = "Pastes files: {0}",
        ["Pega una imagen"] = "Pastes a picture",
        ["El portapapeles está vacío"] = "The clipboard is empty",
        ["Pega algo que tu gestor de contraseñas marcó como privado"] = "Pastes something your password manager marked as private",
        ["No se pudo ver qué hay en el portapapeles"] = "Could not see what is in the clipboard",
        ["Sí, lo estoy vinculando yo"] = "Yes, I am pairing it",
        ["¿Tu móvil enseña este código?"] = "Does your phone show this code?",
        ["Sí, es el mismo"] = "Yes, it is the same",
        ["Tu móvil debe enseñar ahora este mismo código. Si coincide, acéptalo primero aquí y luego en el móvil: tienes unos 25 segundos. Si es otro, o tu móvil no enseña ninguno, di que no."] =
            "Your phone must be showing this same code right now. If it matches, accept it here first and then on the phone: you have about 25 seconds. If it is different, or your phone shows none, say no.",
        ["Un móvil que ya vinculaste antes con un código quiere volver a vincularse. Si dices que sí, recibe tu token de Muse. Di que sí solo si lo estás haciendo tú ahora."] =
            "A phone you paired before with a code wants to pair again. If you say yes, it receives your Muse token. Say yes only if you are doing it right now.",
        ["Esperando tu respuesta: ¿es tu móvil?"] = "Waiting for your answer: is it your phone?",
        ["No se vinculó: dijiste que no era tu móvil, o no respondiste a tiempo. Tu token no salió de este PC. Vuelve a intentarlo cuando quieras."] =
            "Not paired: you said it was not your phone, or did not answer in time. Your token did not leave this PC. Try again whenever you like.",
        ["Siguiente"] = "Next",
        ["Aquí solo se mira. Para permitirlo o no, vuelve a la ventana de permiso. Muse no puede leer esta ventana."] =
            "This is only for looking. To allow it or not, go back to the permission window. Muse can't read this window.",
        ["Archivo entero"] = "Whole file",
        ["Buscar en el archivo"] = "Search the file",
        ["Lo que Muse quiere escribir"] = "What Muse wants to write",
        ["Lo que cambia"] = "What changes",
        ["Ninguno"] = "None",
        ["Ver el archivo entero"] = "See the whole file",
        ["Ver todos los cambios"] = "See all the changes",
        ["{0} de {1}"] = "{0} of {1}",
        ["Lo que se escribe en esta parte"] = "What this part writes",
        ["No se pudo abrir esa carpeta: ya no está en ese sitio."] = "That folder could not be opened: it is no longer there.",
        ["Mantener el PC despierto mientras Muse trabaja"] = "Keep the PC awake while Muse works",
        ["Mientras Muse ejecuta algo, y unos minutos después, Windows no se suspende por inactividad: así no pierde el PC a mitad de un trabajo. La pantalla se apaga como siempre, y cerrar la tapa lo suspende igual. Con poca batería no se aplica."] =
            "While Muse is running something, and for a few minutes after, Windows does not go to sleep from inactivity, so it does not lose the PC in the middle of a job. The screen turns off as usual, and closing the lid still suspends it. It does not apply on low battery.",
        ["Ahora mismo el PC se mantiene despierto: Muse está trabajando."] = "Right now the PC is being kept awake: Muse is working.",
        ["Saber si estás en el PC"] = "Knowing whether you are at the PC",
        ["Para que Muse no te interrumpa en mal momento: no abre ventanas en medio de una partida y, si no estás, te escribe al chat en vez de preguntar en el PC."] =
            "So that Muse does not interrupt you at a bad moment: it does not open windows in the middle of a game and, if you are away, it writes to you in the chat instead of asking at the PC.",
        ["Decirle a Muse si estás en el PC"] = "Tell Muse whether you are at the PC",
        ["Muse puede consultar cuánto hace que no tocas el teclado ni el ratón, si el PC está bloqueado, si tienes algo a pantalla completa y si le escribes desde esta app o desde otro sitio. No ve qué estás haciendo."] =
            "Muse can check how long since you touched the keyboard or mouse, whether the PC is locked, whether you have something full screen, and whether you write to it from this app or from somewhere else. It does not see what you are doing.",
        ["Decirle también qué programa tienes delante"] = "Also tell it which program you have in front",
        ["Además, el nombre del programa que tienes delante (por ejemplo, el navegador o un juego). Nunca el título de la ventana: ni la página, ni el documento, ni con quién hablas."] =
            "Also the name of the program you have in front (for example, the browser or a game). Never the window title: not the page, not the document, not who you are talking to.",
        ["Ver si estás en el PC"] = "Check whether you are at the PC",
        ["Las carpetas donde trabajas. Muse las ve y sabe dónde está cada cosa sin que le des la ruta en el chat. No lo encierran ahí. En cada una puedes elegir qué le dejas hacer."] =
            "The folders you work in. Muse sees them and knows where everything is without you giving it the path in the chat. They do not confine it there. For each one you can choose what you let it do.",
        ["Añadir carpeta…"] = "Add folder…",
        ["Todavía no hay ninguno. Añade la carpeta de un proyecto para que Muse la conozca."] =
            "None yet. Add a project's folder so Muse knows about it.",
        ["Quitar un proyecto solo lo saca de esta lista: la carpeta no se toca, y vuelven a valer en ella los permisos del resto del PC. Borrar carpetas enteras y lo demás que no tiene vuelta atrás se sigue preguntando aunque un proyecto trabaje sin preguntar, salvo que hayas apagado esa pregunta en Permisos. Muse puede guardar lo que aprende de cada proyecto (cómo se compila, cómo se prueba) en un archivo AGENTS.md dentro de su carpeta; puedes leerlo y corregirlo."] =
            "Removing a project only takes it off this list: the folder is not touched, and the permissions of the rest of the PC apply to it again. Deleting whole folders and anything else that cannot be undone is still asked even in a project that works without asking, unless you turned that question off in Permissions. Muse can keep what it learns about each project (how to build it, how to test it) in an AGENTS.md file inside its folder; you can read and correct it.",
        ["Como en el resto del PC"] = "Same as the rest of the PC",
        ["Esa carpeta es demasiado amplia para abrirla sin preguntar: contiene cosas tuyas o de Windows que no son del proyecto. Se queda con los permisos que tenía."] =
            "That folder is too wide to open without asking: it holds things of yours or of Windows that are not part of the project. It keeps the permissions it had.",
        ["La lista de proyectos se cambió con la app cerrada: ninguno trabaja ya sin preguntar. Revísala."] =
            "The projects list was changed while the app was closed: none of them works without asking any more. Review it.",
        ["La lista de proyectos"] = "The projects list",
        ["Leer y cambiar archivos sin preguntar"] = "Read and change files without asking",
        ["Muse lee los archivos de esta carpeta sin preguntar, pero no los cambia ni ejecuta comandos en ella."] =
            "Muse reads the files in this folder without asking, but does not change them or run commands in it.",
        ["Muse lee y cambia los archivos de esta carpeta sin preguntar. Los comandos te los pregunta siempre, aunque antes eligieras «No volver a preguntarme»."] =
            "Muse reads and changes the files in this folder without asking. It always asks you about commands, even if you chose “Don't ask me again” before.",
        ["Muse lee, cambia archivos y ejecuta comandos en esta carpeta sin que los veas antes. Si en un comando se ve algo de fuera, o no está claro, te pregunta. Un programa o un script del proyecto puede tocar otras cosas por dentro: eso la app no lo ve."] =
            "Muse reads, changes files and runs commands in this folder without you seeing them first. If a command shows something outside it, or it is not clear, you are asked. A program or script in the project can touch other things on the inside: the app does not see that.",
        ["Muse no lee, no cambia y no ejecuta nada en esta carpeta. Si en el resto del PC dejas los comandos sin preguntar, un comando que esconda la ruta podría llegar a ella."] =
            "Muse does not read, change or run anything in this folder. If commands run without asking on the rest of the PC, a command that hides the path could still reach it.",
        ["Muse te pregunta antes de leer, cambiar un archivo o ejecutar un comando en esta carpeta, aunque en el resto del PC no lo haga. Tampoco valen aquí las veces que elegiste «No volver a preguntarme»."] =
            "Muse asks you before reading, changing a file or running a command in this folder, even if it does not on the rest of the PC. The times you chose “Don't ask me again” do not count here either.",
        ["No entrar"] = "Keep out",
        ["No lo permites en ese proyecto"] = "You do not allow it in that project",
        ["No se pudo guardar el cambio. Si ibas a quitar preguntas, se siguen haciendo."] =
            "The change could not be saved. If you were turning questions off, they are still asked.",
        ["Permisos aquí: {0}"] = "Permissions here: {0}",
        ["Preguntarme todo"] = "Ask me everything",
        ["Qué puede hacer Muse en esta carpeta"] = "What Muse can do in this folder",
        ["Solo leer"] = "Read only",
        ["Trabajar sin preguntar"] = "Work without asking",
        ["Esto vale por encima de la página Permisos: aunque allí lo tengas en «Bloquear», aquí Muse podrá hacerlo. Pausar a Muse lo para todo igualmente."] =
            "This takes priority over the Permissions page: even if it is set to “Block” there, Muse can do it here. Pausing Muse still stops everything.",
        ["Estos proyectos tienen permisos propios, que valen por encima de lo que elijas aquí: {0}."] = "These projects have their own permissions, which take priority over what you choose here: {0}.",
        ["Se aplican los ajustes de la página Permisos."] = "The settings on the Permissions page apply.",
        ["Es en un proyecto tuyo en el que pediste que esto se pregunte"] =
            "It is in a project of yours where you chose to be asked about this",
        ["Es en un proyecto que trabaja sin preguntar, pero este comando puede tocar cosas de fuera: por eso se pregunta"] =
            "It is in a project that works without asking, but this command may touch things outside it: that is why you are asked",
        ["Esa carpeta ya está en la lista."] = "That folder is already on the list.",
        ["Ya hay demasiados proyectos. Quita alguno antes de añadir otro."] = "There are too many projects. Remove one before adding another.",
        ["Esa carpeta no se puede añadir. Elige una carpeta de este PC."] = "That folder cannot be added. Choose a folder on this PC.",
        ["Añadir proyecto"] = "Add project",
        ["Cambiar proyecto"] = "Edit project",
        ["Nombre"] = "Name",
        ["Nota para Muse (opcional)"] = "Note for Muse (optional)",
        ["Qué es, cómo se compila o se prueba, qué no debe tocar…"] = "What it is, how to build or test it, what it must not touch…",
        ["La carpeta no está ahora mismo"] = "The folder is not there right now",
        ["Cambiar"] = "Edit",
        ["Muse puede cambiar cosas en este PC sin preguntarte cuando reciba un aviso de esta página."] =
            "Muse can change things on this PC without asking you when it gets a notice from this page.",
        ["De qué se entera Muse sin que tú se lo digas. Él te lo cuenta; las decisiones son tuyas."] =
            "What Muse finds out without you telling it. It tells you; the decisions are yours.",
        ["Podrás cambiar esto en cuanto la app termine de arrancar."] = "You can change this as soon as the app finishes starting.",
        ["Recargar Muse"] = "Reload Muse",
        ["Configuración"] = "Settings",
        ["Abrir Zendrhax Link"] = "Open Zendrhax Link",
        ["Cerrar Zendrhax Link"] = "Quit Zendrhax Link",

        // --- Estado de la conexión ---
        ["Iniciando…"] = "Starting…",
        ["No se encuentra el motor"] = "The engine is missing",
        ["Sin emparejar con Muse"] = "Not paired with Muse",
        ["Conectando con Muse…"] = "Connecting to Muse…",
        ["Conectado a {0}"] = "Connected to {0}",
        ["Sin conexión; reintentando…"] = "No connection; trying again…",
        ["Muse se está reiniciando; vuelve solo"] = "Muse is restarting; it comes back by itself",
        ["Esperando a que Muse despierte…"] = "Waiting for Muse to wake up…",
        ["Aparecieron o cambiaron por fuera de la app. No se mandan a Muse hasta que las revises en Rutinas."] = "They appeared or changed outside the app. They are not sent to Muse until you review them in Routines.",
        ["Cierra Zendrhax Link del todo (icono junto al reloj, «Salir») y ábrelo otra vez. Si sigue igual, reinicia el PC."] = "Close Zendrhax Link completely (icon next to the clock, “Quit”) and open it again. If nothing changes, restart the PC.",
        ["Copia este informe y mándaselo al autor. El detalle está en el archivo engine.log de la carpeta de datos de la app."] = "Copy this report and send it to the author. The detail is in the engine.log file in the app's data folder.",
        ["El motor falla al arrancar ({0})."] = "The engine fails when starting ({0}).",
        ["El motor no arranca: hay otra copia suya abierta en este PC."] = "The engine does not start: another copy of it is open on this PC.",
        ["El motor no arranca; mira Diagnóstico"] = "The engine does not start; see Diagnostics",
        ["El motor se cierra antes de arrancar (código {0})."] = "The engine closes before it starts (code {0}).",
        ["El motor se detuvo (código {0})."] = "The engine stopped (code {0}).",
        ["Es mía"] = "It's mine",
        ["Esta rutina no se guardó desde la app, o cambió por fuera. No se manda a Muse hasta que la leas entera y digas que es tuya; si no la reconoces, quítala."] = "This routine was not saved from the app, or it changed outside it. It is not sent to Muse until you read it in full and say it is yours; if you do not recognise it, remove it.",
        ["Hay programas que guardan claves en variables de entorno de Windows (por ejemplo OPENAI_API_KEY o GITHUB_TOKEN), y un comando puede leerlas. Encendido, los comandos, las terminales y los servidores MCP que arranca la app nacen sin las variables con nombre o forma de clave. Las herramientas que usen esas claves dejarán de encontrarlas. Frena, no es una garantía: esas variables están también en el registro de Windows, y leerlas de ahí se te pregunta siempre."] = "Some programs keep keys in Windows environment variables (for example OPENAI_API_KEY or GITHUB_TOKEN), and a command can read them. When on, the commands, terminals and MCP servers the app starts are born without the variables named or shaped like a key. Tools that use those keys will stop finding them. It slows things down, it is not a guarantee: those variables are also in the Windows registry, and reading them from there is always asked.",
        ["Hay rutinas que no guardaste desde Zendrhax Link"] = "There are routines you did not save from Zendrhax Link",
        ["Informar de un problema"] = "Report a problem",
        ["Instala Zendrhax Link encima; no borra tus datos. Si sigue igual, mira si el antivirus bloquea el python.exe de Zendrhax Link."] = "Install Zendrhax Link on top; it does not delete your data. If nothing changes, check whether the antivirus blocks Zendrhax Link's python.exe.",
        ["Las terminales que Muse tiene abiertas nacieron con tus claves a la vista. Al encenderlo se cierran, con lo que esté en marcha dentro. No se puede deshacer."] = "The terminals Muse has open were started with your keys in view. Turning this on closes them, with whatever is running inside. It cannot be undone.",
        ["Lee las variables de entorno guardadas en Windows, donde están las claves que pediste ocultar: por eso se pregunta siempre"] = "It reads the environment variables stored in Windows, where the keys you asked to hide are: that is why it is always asked",
        ["Ocultar mis claves a los comandos"] = "Hide my keys from commands",
        ["Se ha abierto la página de problemas de Zendrhax Link en GitHub (hace falta una cuenta de GitHub, que es gratis). Cuenta qué pasa y pega el informe con Ctrl+V: ya está copiado. No lleva nombres, rutas, tokens ni conversaciones."] = "Zendrhax Link's problems page on GitHub has opened (you need a GitHub account, which is free). Say what happens and paste the report with Ctrl+V: it is already copied. It has no names, paths, tokens or conversations.",
        ["Suele ser el antivirus: mira si ha bloqueado o puesto en cuarentena el python.exe de Zendrhax Link y permítelo. Después instala Zendrhax Link encima; no borra tus datos."] = "It is usually the antivirus: check whether it has blocked or quarantined Zendrhax Link's python.exe and allow it. Then install Zendrhax Link on top; it does not delete your data.",
        ["Windows no dejó arrancar el motor (código {0})."] = "Windows did not let the engine start (code {0}).",
        ["¿Cerrar las terminales abiertas?"] = "Close the open terminals?",
        ["Motor detenido; reiniciando…"] = "Engine stopped; restarting…",

        // --- Actividad ---
        ["Muse todavía no ha pedido nada a este PC."] = "Muse has not asked this PC for anything yet.",
        ["Lo denegaste"] = "You said no",
        ["No respondiste a tiempo"] = "You did not answer in time",
        ["Desactivado en Permisos"] = "Turned off in Permissions",
        ["Permitido, pero falló"] = "Allowed, but it failed",
        ["Permitido siempre"] = "Always allowed",
        ["Permitido (ya lo habías aceptado)"] = "Allowed (you had already accepted it)",
        ["Permitido sin preguntar"] = "Allowed without asking",
        ["Lo permitiste"] = "You allowed it",
        ["Ejecutar un comando"] = "Run a command",
        ["Ejecutar un comando como administrador"] = "Run a command as administrator",
        ["Ver la pantalla"] = "See the screen",
        ["Leer un archivo"] = "Read a file",
        ["Ver una imagen o un documento"] = "Look at a picture or a document",
        ["{0} · página {1}"] = "{0} · page {1}",
        ["Muse quiere ver una imagen o un documento tuyo"] = "Muse wants to look at one of your pictures or documents",
        ["La imagen sale de tu PC hacia Muse, como una captura, y aparecerá en tu chat. De un PDF verá la página que pida"] =
            "The picture leaves your PC for Muse, like a screenshot, and it will show in your chat. Of a PDF it sees the page it asks for",
        ["Cambiar un archivo"] = "Change a file",
        ["Lo denegaste desde el chat"] = "You declined it from the chat",
        ["Lo permitiste desde el chat"] = "You allowed it from the chat",
        ["Espera tu respuesta en el chat"] = "Waiting for your answer in the chat",
        ["Responder a los permisos desde el chat"] = "Answer permission requests from the chat",
        ["Muse te pide los permisos en el chat, en vez de en una ventana del PC, y contestas «sí» o «no» desde donde estés. Para actuar como administrador hace falta además el permiso de abajo."] =
            "Muse asks you for permissions in the chat, instead of in a window on the PC, and you answer \u201Cyes\u201D or \u201Cno\u201D from wherever you are. Acting as administrator also needs the permission below.",
        ["Lo que el PC vigila por su cuenta"] = "What the PC watches by itself",
        ["Cuando pasa algo de lo que enciendas aquí, el PC se lo dice a Muse y Muse te lo cuenta en el chat. Necesita «Avisar a Muse de lo que pasa en el PC» encendido."] = "When something you turn on here happens, the PC tells Muse and Muse tells you in the chat. It needs \u201CTell Muse what happens on the PC\u201D turned on.",
        ["Discos casi llenos"] = "Drives almost full",
        ["Cuando a un disco le quedan menos de 10 GB libres."] = "When a drive has less than 10 GB free.",
        ["Programas que fallan"] = "Programs that fail",
        ["Cuando un programa se cierra por un error o deja de responder. Muse verá el nombre del programa."] = "When a program closes because of an error or stops responding. Muse will see the program's name.",
        ["Descargas terminadas"] = "Finished downloads",
        ["Cuando termina de bajar un archivo en tu carpeta Descargas. Muse verá su nombre y su tamaño."] = "When a file finishes downloading into your Downloads folder. Muse will see its name and size.",
        ["Reinicio pendiente"] = "Restart pending",
        ["Cuando Windows necesita reiniciar para terminar una actualización."] = "When Windows needs a restart to finish an update.",
        ["Dejar que Muse actúe por su cuenta"] = "Let Muse act by itself",
        ["Apagado, Muse solo investiga, te cuenta qué pasó y qué propone, y espera tu respuesta. Encendido, puede resolverlo él con lo que tengas permitido."] = "Off, Muse only looks into it, tells you what happened and what it suggests, and waits for your answer. On, it can sort it out itself with whatever you have allowed.",
        ["¿Dejar que Muse actúe por su cuenta?"] = "Let Muse act by itself?",
        ["Con esto encendido, cuando el PC le avise de algo Muse podrá resolverlo sin preguntarte: cerrar programas, borrar o mover archivos, o lo que le dejen hacer tus permisos. Te contará después lo que hizo y quedará en Actividad.\n\n" +
         "Solo afecta a los avisos de esta sección. Puedes apagarlo cuando quieras."] =
            "With this on, when the PC tells it about something Muse can sort it out without asking you: close programs, delete or move files, or whatever your permissions let it do. It will tell you afterwards what it did, and it is recorded in Activity.\n\n" +
            "It only affects the notices in this section. You can turn it off whenever you want.",
        ["Aprobar también administrador desde el chat"] = "Also approve administrator from the chat",
        ["Tu «sí» en el chat vale también para lo que Muse pida como administrador. Solo funciona con el permiso de arriba y «Actuar como administrador» encendidos."] =
            "Your \u201Cyes\u201D in the chat also counts for what Muse asks to do as administrator. It only works with the permission above and \u201CAct as administrator\u201D turned on.",
        ["¿Aprobar también administrador desde el chat?"] = "Also approve administrator from the chat?",
        ["Como administrador, un comando puede cambiar cualquier cosa de este PC. Con esto encendido, " +
         "tu «sí» en el chat bastará para que se ejecute, sin la ventana de Muse en el PC.\n\n" +
         "Aprobarás lo que Muse te cuente, no el comando exacto. Si Windows está configurado para " +
         "pedir confirmación, su aviso seguirá saliendo en el PC; si no lo está, tu «sí» será lo único " +
         "que haya por medio. El comando que se ejecute queda en Actividad. Puedes apagarlo cuando quieras."] =
            "As administrator, a command can change anything on this PC. With this on, your \u201Cyes\u201D in the chat " +
            "is enough for it to run, without Muse's window on the PC.\n\n" +
            "You will be approving what Muse tells you, not the exact command. If Windows is set to ask for " +
            "confirmation, its prompt will still appear on the PC; if it is not, your \u201Cyes\u201D is the only thing " +
            "in between. The command that runs is recorded in Activity. You can turn it off whenever you like.",
        ["¿Responder a los permisos desde el chat?"] = "Answer permission requests from the chat?",
        ["Cuando Muse necesite un permiso te lo pedirá él en el chat, al momento, y no saldrá la ventana del PC. " +
         "Si tu siguiente mensaje es «sí» o «no», valdrá como pulsar el botón.\n\n" +
         "Aprobarás lo que Muse te cuente, con sus palabras: la app no puede comprobar que lo describa " +
         "bien, así que es menos seguro que responder en el PC. Lo que se ejecute queda en Actividad. " +
         "Para actuar como administrador hay un permiso aparte. Puedes apagarlo cuando quieras."] =
            "When Muse needs a permission it will ask you in the chat, right away, and the window on the PC will not appear. " +
            "If your next message is \u201Cyes\u201D or \u201Cno\u201D, it counts as pressing the button.\n\n" +
            "You will be approving what Muse tells you, in its own words: the app cannot check that it describes " +
            "it well, so this is less safe than answering at the PC. What runs is recorded in Activity. " +
            "Acting as administrator has its own permission. You can turn it off whenever you want.",
        ["Terminal «{0}»"] = "Terminal \u201C{0}\u201D",
        ["Trabajo en segundo plano «{0}»"] = "Background job \u201C{0}\u201D",
        ["Sesión «{0}»"] = "Session \u201C{0}\u201D",
        ["Ejecutando: {0}"] = "Running: {0}",
        ["Lo último: {0}"] = "Last: {0}",
        ["Las terminales que Muse dejó abiertas. No tienen ventana, pero aquí puedes ver lo que hay en cada una, escribir en ella o cerrarla."] =
            "The terminals Muse left open. They have no window, but here you can see what is in each one, type in it or close it.",
        ["Ninguna ahora mismo."] = "None right now.",
        ["Ver"] = "View",
        ["Cerrar"] = "Close",
        ["Terminal de Muse"] = "Muse's terminal",
        ["Esto es lo que Muse ve ahora mismo. Se actualiza solo."] = "This is what Muse sees right now. It updates by itself.",
        ["Esto es lo último que ha salido. Lo que escribas se entrega a lo que esté en marcha."] =
            "This is the latest output. What you type goes to whatever is running.",
        ["Esta terminal ya está cerrada."] = "This terminal is closed.",
        ["Escribe aquí y pulsa Enter"] = "Type here and press Enter",
        ["Escribe aquí; no se verá"] = "Type here; it will not be shown",
        ["Enviar"] = "Send",
        ["Parar (Ctrl+C)"] = "Stop (Ctrl+C)",
        ["Ocultar lo que escribo (para una contraseña)"] = "Hide what I type (for a password)",
        ["Lo que escribas aquí va directo a esta terminal y no se guarda en Actividad."] =
            "What you type here goes straight to this terminal and is not kept in Activity.",
        ["Cerrar esta terminal"] = "Close this terminal",
        ["Muse quiere cambiar un archivo tuyo"] = "Muse wants to change one of your files",
        ["Lo que cambia: se quita (-) y se pone (+)"] = "What changes: removed (-) and added (+)",
        ["Buscar archivos"] = "Find files",
        ["Buscar un texto en archivos"] = "Search for text in files",
        ["Buscar aquí archivos y textos"] = "Find files and text here",
        ["Muse quiere ver qué archivos tienes"] = "Muse wants to see which files you have",
        ["Muse quiere buscar un texto en tus archivos"] = "Muse wants to search for text in your files",
        ["Archivos con el nombre «{0}»"] = "Files named \u201C{0}\u201D",
        ["El texto «{0}»"] = "The text \u201C{0}\u201D",
        ["En el archivo {0}"] = "In the file {0}",
        ["En la carpeta {0} y las que tiene dentro"] = "In the folder {0} and the ones inside it",
        ["No volver a preguntarme por búsquedas en este archivo"] = "Don't ask me again about searches in this file",
        ["No volver a preguntarme por búsquedas en esta carpeta"] = "Don't ask me again about searches in this folder",
        ["Verá los nombres de los archivos de esa carpeta y de las que tiene dentro, no su contenido"] =
            "It will see the names of the files in that folder and the ones inside it, not their contents",
        ["Verá las líneas donde aparezca ese texto, en cualquier archivo de esa carpeta"] =
            "It will see the lines where that text appears, in any file in that folder",
        ["Guardar un archivo"] = "Save a file",
        ["Ver el estado del PC"] = "See the PC's status",
        ["Carpetas cerradas ({0})"] = "Closed folders ({0})",
        ["Carpetas cerradas"] = "Closed folders",
        ["Aún no hay ninguna carpeta cerrada: se eligen en la pestaña «Carpetas cerradas»."] = "No folder is closed yet: you choose them in the \u201cClosed folders\u201d tab.",
        ["Carpetas cerradas por Windows: {0}."] = "Folders closed by Windows: {0}.",
        ["El modo aislado está encendido: Windows niega estas carpetas a los comandos, las terminales y los servidores MCP que arranca la app, lleguen como lleguen. Las carpetas del sistema no llevan esa marca: para ellas sigue solo el freno. Con «Usar el ratón y el teclado» encendido, Muse podría abrir un archivo de esas carpetas desde otro programa."] = "Isolated mode is on: Windows denies these folders to the commands, the terminals and the MCP servers the app starts, however they get there. System folders do not carry that mark: for them only the brake remains. With \u201cUse the mouse and keyboard\u201d on, Muse could open a file from those folders in another program.",
        ["En los archivos y las búsquedas el cierre es exacto. En los comandos y en MCP se reconoce la carpeta por su ruta o su nombre: frena, pero no es una garantía total, porque un comando rebuscado podría llegar sin nombrarla. El modo aislado lo cierra de verdad. Con «Usar el ratón y el teclado» encendido, Muse podría abrir un archivo de esas carpetas desde otro programa."] = "For files and searches the lock is exact. In commands and MCP the folder is recognised by its path or name: it is a brake, not a full guarantee, because a contrived command could reach it without naming it. Isolated mode closes that for real. With \u201cUse the mouse and keyboard\u201d on, Muse could open a file from those folders in another program.",
        ["Lo que esto no cierra: {0}."] = "What this does not close: {0}.",
        ["Los comandos de Muse no pueden escribir en ninguna carpeta: añade una en la página Proyectos."] = "Muse's commands cannot write in any folder: add one on the Projects page.",
        ["Los comandos de Muse solo escriben en: {0}."] = "Muse's commands can only write in: {0}.",
        ["Modo aislado encendido"] = "Isolated mode is on",
        ["Modo aislado"] = "Isolated mode",
        ["Modo aislado (encendido)"] = "Isolated mode (on)",
        ["Ver el modo aislado"] = "See isolated mode",
        ["Un espacio aislado (sandbox) dentro de tu misma cuenta de Windows: los comandos, las terminales y los servidores MCP que arranca la app se ejecutan con menos confianza, como las pestañas de un navegador. No hace falta otra cuenta. Viene apagado."] = "A sandbox inside your own Windows account: the commands, the terminals and the MCP servers the app starts run with less trust, like a browser's tabs. No other account is needed. Off by default.",
        ["• Solo escriben en tus Proyectos y en una carpeta temporal propia: no instalan programas ni cambian ajustes de Windows."] = "• They only write in your Projects and in a temporary folder of their own: they cannot install programs or change Windows settings.",
        ["• Windows les niega, lleguen como lleguen, tus carpetas cerradas, los datos de esta app y las carpetas de datos de las apps excluidas y de los gestores de contraseñas."] = "• Windows denies them, however they get there, your closed folders, this app's data and the data folders of excluded apps and password managers.",
        ["• No leen el portapapeles ni los títulos de tus ventanas."] = "• They cannot read the clipboard or the titles of your windows.",
        ["• Los comandos de administrador quedan apagados."] = "• Administrator commands are turned off.",
        ["Ejecutar aislado todo lo que Muse lanza en este PC. Al encenderlo se cierran las terminales que Muse tuviera abiertas y sus servidores MCP arrancan de nuevo."] = "Run isolated everything Muse launches on this PC. Turning it on closes the terminals Muse had open and restarts its MCP servers.",
        ["Lo que no aísla: el ratón y el teclado de Muse, que actúan en tu sesión; una foto de pantalla hecha por un comando; y los programas tuyos que maneje un servidor MCP (Blender, Unity). No cierra las carpetas del sistema ni las de instalación de los programas: no son tuyas y Windows no deja. Mientras una de tus carpetas esté cerrada, tampoco la leen por su cuenta las apps de la Tienda (Fotos, Reproductor multimedia). No funcionan aislados: los instaladores, ping, curl y las descargas de PowerShell y .NET; git, npm, node y Python sí descargan."] = "What it does not isolate: Muse's mouse and keyboard, which act in your session; a screenshot taken by a command; and programs of yours that an MCP server drives (Blender, Unity). It does not close the system folders or the folders where programs are installed: they are not yours and Windows does not allow it. While one of your folders is closed, Store apps (Photos, Media Player) cannot read it on their own either. These do not work isolated: installers, ping, curl and PowerShell and .NET downloads; git, npm, node and Python do download.",
        ["Poniendo las marcas de Windows…"] = "Applying the Windows marks…",
        ["Windows no aceptó la marca, o la dejó a medias, en: {0}. Pasa en unidades sin permisos de Windows (USB, red), con carpetas o archivos que no son tuyos (los creó otra cuenta o un programa abierto como administrador) y con archivos que otro programa protege. Si es un proyecto, puede que los comandos de Muse no puedan escribir en él."] = "Windows did not accept the mark, or left it half done, on: {0}. It happens on drives without Windows permissions (USB, network), with folders or files that are not yours (another account or a program run as administrator created them) and with files another program protects. If it is a project, Muse's commands may not be able to write in it.",
        ["Muse no puede lanzar comandos, terminales ni servidores MCP: Windows no dejó proteger {0}, que tenía que quedar cerrada o de solo lectura. Arregla sus permisos, quítala de su lista (carpetas cerradas, apps excluidas o proyectos), o apaga el modo aislado. La app lo vuelve a intentar sola."] = "Muse cannot launch commands, terminals or MCP servers: Windows did not let the app protect {0}, which had to be closed or read-only. Fix its permissions, remove it from its list (closed folders, excluded apps or projects), or turn isolated mode off. The app retries by itself.",
        ["Windows no dejó quitar la marca de: {0}. Sigue cerrada como estaba; se intenta otra vez al abrir la app y al cambiar el modo."] = "Windows did not let the mark be removed from: {0}. It stays closed as it was; the app tries again when it opens and when the mode changes.",
        ["Modo aislado apagado"] = "Isolated mode is off",
        ["Nivel estricto: contenedor de Microsoft"] = "Strict level: Microsoft container",
        ["Con el modo aislado encendido, lo que Muse lanza va además dentro de un contenedor de Windows 11 (Microsoft Execution Containers). Solo lee tus Proyectos, sus herramientas, Windows y los programas instalados, no el resto de tus carpetas; no llega a localhost ni a la red de casa; y Windows le niega también las carpetas donde están instaladas las apps excluidas. Viene apagado. Al cambiarlo se cierran las terminales de Muse y sus servidores MCP arrancan de nuevo."] = "With isolated mode on, what Muse launches also runs inside a Windows 11 container (Microsoft Execution Containers). It only reads your Projects, their tools, Windows and installed programs, not the rest of your folders; it cannot reach localhost or your home network; and Windows also refuses it the folders where excluded apps are installed. Off by default. Changing it closes Muse's terminals and restarts its MCP servers.",
        ["Lo que cambia con el nivel estricto: un servidor que Muse arranque (una web en localhost) no se ve desde tu navegador; lo que un comando deja en marcha se cierra al acabar, salvo las terminales de Muse; git usa una copia de tu .gitconfig y npm no lee tu .npmrc; los programas instalados desde la Tienda de Microsoft pueden no arrancar dentro. No cierra la foto de pantalla hecha por un comando, ni el ratón y el teclado de Muse. Necesita Windows 11 24H2 o posterior con las actualizaciones al día: si falta, sigue el modo aislado normal y aquí se avisa. El contenedor es de Microsoft y envía a Microsoft datos de diagnóstico de cada ejecución (cuándo empieza y acaba, y si falla); eso no se puede apagar."] = "What changes with the strict level: a server Muse starts (a site on localhost) cannot be opened from your browser; what a command leaves running is closed when it ends, except Muse's terminals; git uses a copy of your .gitconfig and npm does not read your .npmrc; programs installed from the Microsoft Store may not start inside. It does not close a screenshot taken by a command, nor Muse's mouse and keyboard. It needs Windows 11 24H2 or later, fully updated: if that is missing, normal isolated mode stays and this page says so. The container is Microsoft's and sends Microsoft diagnostic data about each run (when it starts and ends, and whether it fails); that cannot be turned off.",
        ["El modo aislado está encendido en su nivel estricto: Windows niega a los comandos, las terminales y los servidores MCP que arranca la app las carpetas de estas apps y de los gestores de contraseñas, también donde están instaladas, lleguen como lleguen, y las apps siguen funcionando. Carpetas cerradas así: {0}. Un comando sí puede hacer una foto de la pantalla con su ventana a la vista."] = "Isolated mode is on at its strict level: Windows refuses the commands, the terminals and the MCP servers the app starts the folders of these apps and of password managers, including where they are installed, however they try, and the apps keep working. Folders closed this way: {0}. A command can still take a picture of the screen with their window in view.",
        ["El nivel estricto está encendido, pero no hace nada hasta que enciendas el modo aislado."] = "The strict level is on, but it does nothing until you turn isolated mode on.",
        ["Nivel estricto encendido: lo que Muse lanza va dentro de un contenedor de Microsoft. Fuera de tus Proyectos, sus herramientas, Windows y los programas instalados no lee nada, y no llega a localhost ni a la red de casa."] = "Strict level on: what Muse launches runs inside a Microsoft container. Outside your Projects, their tools, Windows and installed programs it reads nothing, and it cannot reach localhost or your home network.",
        ["El nivel estricto no está en marcha: a esta instalación le falta el ejecutor de contenedores de Microsoft. Sigue el modo aislado normal. Reinstala la app para recuperarlo."] = "The strict level is not running: this installation is missing Microsoft's container runner. Normal isolated mode stays. Reinstall the app to get it back.",
        ["El nivel estricto no está en marcha: este Windows no tiene el contenedor de Microsoft (hace falta Windows 11 24H2 o posterior con las actualizaciones al día). Sigue el modo aislado normal."] = "The strict level is not running: this Windows does not have Microsoft's container (it needs Windows 11 24H2 or later, fully updated). Normal isolated mode stays.",
        ["Demasiado amplias para cerrarlas con Windows, porque llevan dentro lo que Windows o la app necesitan: {0}. Siguen cerradas solo para las herramientas de archivos. Cierra subcarpetas concretas."] = "Too wide for Windows to close, because they hold what Windows or the app need: {0}. They stay closed only for the file tools. Close specific subfolders instead.",
        ["La última vez ({0}) no llegó al chat de Muse. Puedes mandarla a mano."] = "Last time ({0}) it did not reach Muse's chat. You can send it by hand.",
        ["La última vez ({0}) se mandó, pero no llegó la confirmación de que Muse la recibió. Mira el chat antes de mandarla otra vez."] = "Last time ({0}) it was sent, but no confirmation came that Muse received it. Check the chat before sending it again.",
        ["No se pudo guardar el cambio."] = "The change could not be saved.",
        ["con «Usar el ratón y el teclado» sin apagar, Muse puede abrir un archivo desde otro programa"] = "with \u201cUse the mouse and keyboard\u201d not turned off, Muse can open a file from another program",
        ["los programas tuyos que manejan los servidores MCP no van aislados ({0})"] = "the programs of yours that MCP servers drive are not isolated ({0})",
        ["un comando puede hacer una foto de lo que haya en pantalla"] = "a command can take a picture of whatever is on screen",
        ["El modo aislado está encendido y esto escribe fuera de tus proyectos: por eso se pregunta siempre"] = "Isolated mode is on and this writes outside your projects: that is why it is always asked",
        ["Rutinas"] = "Routines",
        ["Encargos que le repites a Muse. Guárdalos con un nombre y mándalos con un clic, o a una hora cada día. La app escribe el encargo en el chat, como si lo escribieras tú. Una rutina también puede llevar pasos que el PC hace seguidos: pídele a Muse que te guarde una y aquí la verás, paso a paso, antes de aceptarla."] = "Requests you repeat to Muse. Save them with a name and send them with one click, or at a set time every day. The app types the request in the chat, as if you wrote it. A routine can also carry steps the PC does back to back: ask Muse to save one for you and you will see it here, step by step, before you accept it.",
        ["Nueva rutina"] = "New routine",
        ["Una rutina con hora se manda sola solo si esta app está abierta (también vale en la bandeja) y Muse está conectado a esa hora. Si no, ese día se salta. Los permisos son los de siempre: lo que Muse haga con el encargo te lo preguntará igual que si se lo escribes tú."] = "A routine with a time is only sent by itself if this app is open (the tray counts) and Muse is connected at that time. Otherwise that day is skipped. Permissions are the usual ones: whatever Muse does with the request, it asks you just as if you had typed it.",
        ["Solo cuando la mandes tú"] = "Only when you send it",
        ["Mandar ahora"] = "Send now",
        ["Mandada. La respuesta de Muse llega al chat."] = "Sent. Muse's answer arrives in the chat.",
        ["No se pudo mandar: Muse no está conectado ahora."] = "It could not be sent: Muse is not connected right now.",
        ["Ninguna rutina todavía."] = "No routines yet.",
        ["Por ejemplo: Resumen de la mañana"] = "For example: Morning summary",
        ["Lo que se le escribe a Muse"] = "What is typed to Muse",
        ["Hora de cada día (opcional)"] = "Time of day (optional)",
        ["Cambiar la rutina"] = "Change the routine",
        ["Ponle un nombre."] = "Give it a name.",
        ["Escribe lo que quieres pedirle a Muse."] = "Write what you want to ask Muse.",
        ["La hora se escribe así: 08:30 o 17:05. Déjala vacía para mandarla solo a mano."] = "Write the time like this: 08:30 or 17:05. Leave it empty to send it only by hand.",
        ["Es demasiado largo."] = "It is too long.",
        ["Mayús"] = "Shift",
        ["Espacio"] = "Space",
        ["Adjuntar, recortar la pantalla o dictar"] = "Attach, snip the screen or dictate",
        ["Recortar un trozo de la pantalla"] = "Snip a piece of the screen",
        ["Dictar con la voz"] = "Dictate with your voice",
        ["Windows no pudo abrir el recorte de pantalla."] = "Windows could not open the screen snip.",
        ["Una combinación de teclas que abre el chat rápido desde cualquier programa, y lo cierra si ya está abierto."] = "A key combination that opens the quick chat from any program, and closes it if it is already open.",
        ["Abrir el chat rápido con el teclado"] = "Open the quick chat with the keyboard",
        ["Abre el recorte de pantalla de Windows y deja la imagen en el chat rápido, lista para que escribas tu pregunta."] = "Opens the Windows screen snip and leaves the picture in the quick chat, ready for you to type your question.",
        ["Recortar la pantalla para preguntarle a Muse"] = "Snip the screen to ask Muse about it",
        ["Abre el chat rápido con el dictado por voz de Windows (Win+H). La voz la reconoce Windows con el servicio de Microsoft, según tu configuración; esta app no graba ni envía el audio."] = "Opens the quick chat with Windows voice typing (Win+H). Your voice is recognized by Windows through Microsoft's service, according to your settings; this app does not record or send the audio.",
        ["Dictarle a Muse con la voz"] = "Dictate to Muse with your voice",
        ["Alguna de esas combinaciones no se pudo activar: otro programa ya la usa, o la has elegido dos veces. Elige otra."] = "One of those combinations could not be turned on: another program already uses it, or you chose it twice. Choose another.",
        ["Cerrar las carpetas del sistema"] = "Close the system folders",
        ["Cerrar mis carpetas personales"] = "Close my personal folders",
        ["Esa carpeta no se puede cerrar: lleva dentro cosas que la app, Muse o Windows necesitan para funcionar. Elige una carpeta más concreta."] = "That folder cannot be closed: it holds things the app, Muse or Windows need to work. Choose a more specific folder.",
        ["Escritorio, Documentos, Descargas, Imágenes, Vídeos, Música y OneDrive."] = "Desktop, Documents, Downloads, Pictures, Videos, Music and OneDrive.",
        ["Excluir una carpeta"] = "Exclude a folder",
        ["Muse no podrá leer, buscar ni cambiar nada en estas carpetas, ni ejecutar comandos o herramientas MCP que las nombren, aunque tenga permiso sin preguntar. Viene apagado."] = "Muse will not be able to read, search or change anything in these folders, nor run commands or MCP tools that name them, even with permission to act without asking. It comes turned off.",
        ["Ninguna carpeta excluida"] = "No folder excluded",
        ["Windows, Archivos de programa, ProgramData y las carpetas de los demás usuarios de este PC. Los programas siguen funcionando: lo que se cierra es que Muse entre en ellas."] = "Windows, Program Files, ProgramData and the folders of this PC's other users. Programs keep working: what is closed is Muse going into them.",
        ["Anular el apagado o el reinicio que está en marcha"] = "Cancel the shutdown or restart that is counting down",
        ["Apagar el PC dentro de {0} min"] = "Shut down the PC in {0} min",
        ["Apagar, reiniciar o suspender"] = "Shut down, restart or sleep",
        ["Bloquear la sesión"] = "Lock the session",
        ["Brillo al {0} %"] = "Brightness at {0}%",
        ["Brillo al {0} % en la pantalla {1}"] = "Brightness at {0}% on screen {1}",
        ["Brillo de la pantalla"] = "Screen brightness",
        ["Colocar una ventana"] = "Arrange a window",
        ["Como al pulsar Win+L"] = "Like pressing Win+L",
        ["Dejar un texto en el portapapeles"] = "Put a text on the clipboard",
        ["El texto que deja en el portapapeles"] = "The text it puts on the clipboard",
        ["El texto que hayas copiado, o los nombres de los archivos copiados"] = "The text you copied, or the names of the files you copied",
        ["El título y el programa de cada ventana abierta"] = "The title and program of each open window",
        ["Leer lo que tengas copiado y dejarte un texto listo para pegar. Lo que copia un gestor de contraseñas no se lee."] = "Read what you have copied and leave you a text ready to paste. What a password manager copies is not read.",
        ["Leer lo que tienes copiado"] = "Read what you copied",
        ["Llevar a la pantalla {0}"] = "Move to screen {0}",
        ["Maximizar"] = "Maximize",
        ["Minimizar"] = "Minimize",
        ["Muse podrá cambiar el volumen y el brillo y bloquear tu sesión sin avisarte antes."] = "Muse will be able to change the volume and brightness and lock your session without telling you first.",
        ["Muse podrá leer lo que tengas copiado en cualquier momento, sin avisarte antes, y cambiarlo por un texto suyo. Lo que copies puede ser privado."] = "Muse will be able to read what you have copied at any time, without telling you first, and replace it with a text of its own. What you copy may be private.",
        ["Muse quiere anular el apagado en marcha"] = "Muse wants to cancel the shutdown in progress",
        ["Muse quiere apagar tu PC"] = "Muse wants to shut down your PC",
        ["Muse quiere bloquear tu sesión de Windows"] = "Muse wants to lock your Windows session",
        ["Muse quiere colocar una de tus ventanas"] = "Muse wants to arrange one of your windows",
        ["Muse quiere dejarte un texto listo para pegar"] = "Muse wants to leave you a text ready to paste",
        ["Muse quiere leer lo que tienes copiado"] = "Muse wants to read what you copied",
        ["Muse quiere reiniciar tu PC"] = "Muse wants to restart your PC",
        ["Muse quiere suspender tu PC"] = "Muse wants to put your PC to sleep",
        ["Muse quiere usar el brillo de la pantalla"] = "Muse wants to use the screen brightness",
        ["Muse quiere usar el volumen de tu PC"] = "Muse wants to use your PC's volume",
        ["Muse quiere ver qué ventanas tienes abiertas"] = "Muse wants to see which windows you have open",
        ["Poner en la mitad de abajo"] = "Put on the bottom half",
        ["Poner en la mitad de arriba"] = "Put on the top half",
        ["Poner en la mitad derecha"] = "Put on the right half",
        ["Poner en la mitad izquierda"] = "Put on the left half",
        ["Preguntarme antes de cada cambio"] = "Ask me before each change",
        ["Preguntarme cada vez"] = "Ask me every time",
        ["Recomendado. Verás cada vez que quiera leer lo que copiaste o dejarte un texto."] = "Recommended. You will see every time it wants to read what you copied or leave you a text.",
        ["Recomendado. Verás qué va a cambiar antes de que lo haga."] = "Recommended. You will see what it is going to change before it does.",
        ["Reiniciar el PC dentro de {0} min"] = "Restart the PC in {0} min",
        ["Restaurar"] = "Restore",
        ["Silenciar el sonido"] = "Mute the sound",
        ["Solo ver cómo está"] = "Only see how it is set",
        ["Subir o bajar el volumen y el brillo, silenciar el sonido y bloquear tu sesión de Windows."] = "Turn the volume and brightness up or down, mute the sound and lock your Windows session.",
        ["Suspender el PC ahora"] = "Put the PC to sleep now",
        ["Suspender, apagar o reiniciar el PC, también a una hora. Viene apagado. Muse te preguntará cada vez: se cierra lo que tengas abierto."] = "Put the PC to sleep, shut it down or restart it, also after a while. It comes turned off. Muse will ask you every time: whatever you have open gets closed.",
        ["Traer al frente"] = "Bring to the front",
        ["Un texto de {0} caracteres"] = "A text of {0} characters",
        ["Usar el portapapeles"] = "Use the clipboard",
        ["Ver qué ventanas hay abiertas"] = "See which windows are open",
        ["Volumen al {0} %"] = "Volume at {0}%",
        ["Volumen del PC"] = "PC volume",
        ["Volumen, brillo y bloqueo"] = "Volume, brightness and lock",
        ["Volver a activar el sonido"] = "Turn the sound back on",
        ["{0}: la ventana «{1}»"] = "{0}: the window “{1}”",
        ["Verá lo que tengas copiado en este momento, sea lo que sea. Lo que copia un gestor de contraseñas no se lee"] = "It will see whatever you have copied right now. What a password manager copies is not read",
        ["Sustituye lo que tengas copiado ahora"] = "It replaces what you have copied now",
        ["No se cierra nada. Para volver hace falta tu contraseña o tu PIN"] = "Nothing is closed. Getting back in takes your password or PIN",
        ["Se cerrará lo que tengas abierto. Lo que no esté guardado se puede perder"] = "Whatever you have open will be closed. Unsaved work may be lost",
        ["Muse se desconecta hasta que el PC vuelva a encenderse"] = "Muse disconnects until the PC is on again",
        ["Si esa ventana tiene algo sin guardar, el programa te preguntará antes de cerrarse"] = "If that window has unsaved work, the program will ask you before closing",
        ["Verá el título y el programa de cada ventana abierta, no lo que hay dentro"] = "It will see the title and program of each open window, not what is inside",
        ["Consultar qué puede hacer en este PC"] = "Check what it can do on this PC",
        ["Buscar en la actividad"] = "Search activity",
        ["Fecha"] = "Date",
        ["Cualquier fecha"] = "Any date",
        ["Hoy"] = "Today",
        ["Ayer"] = "Yesterday",
        ["Últimos 7 días"] = "Last 7 days",
        ["Últimos 30 días"] = "Last 30 days",
        ["Un día concreto"] = "A specific day",
        ["Elige un día"] = "Pick a day",
        ["Tipo de acción"] = "Type of action",
        ["Todos los tipos"] = "All types",
        ["Comandos"] = "Commands",
        ["Archivos"] = "Files",
        ["Pantalla, ratón y teclado"] = "Screen, mouse and keyboard",
        ["Avisos del PC a Muse"] = "Messages from the PC to Muse",
        ["Estado y ayuda"] = "Status and help",
        ["Resultado"] = "Result",
        ["Cualquier resultado"] = "Any result",
        ["Hecho"] = "Done",
        ["Falló"] = "Failed",
        ["No se ejecutó"] = "Not run",
        ["Quitar filtros"] = "Clear filters",
        ["{0}–{1} de {2}"] = "{0}–{1} of {2}",
        ["{0}–{1} de {2} que coinciden ({3} en total)"] = "{0}–{1} of {2} that match ({3} in all)",
        ["Página {0} de {1}"] = "Page {0} of {1}",
        ["← Más recientes"] = "← Newer",
        ["Más antiguas →"] = "Older →",
        ["Nada coincide con esos filtros."] = "Nothing matches those filters.",
        ["¿Cerrar Zendrhax Link?"] = "Quit Zendrhax Link?",
        ["Muse dejará de poder usar este PC hasta que vuelvas a abrir la app, y las terminales que tenga abiertas se cerrarán."] =
            "Muse won't be able to use this PC until you open the app again, and any terminals it has open will close.",
        ["Todas las pantallas"] = "All screens",
        ["La pantalla principal"] = "The main screen",
        ["La pantalla {0}"] = "Screen {0}",
        ["La ventana «{0}»"] = "The window “{0}”",

        // --- Permisos ---
        ["Elige qué puede hacer Muse en este PC. Los cambios se aplican al momento."] =
            "Choose what Muse can do on this PC. Changes apply right away.",
        ["Podrás cambiar los permisos en cuanto la app termine de arrancar."] =
            "You can change the permissions as soon as the app finishes starting.",
        ["Sí"] = "Yes",
        ["Ejecutar comandos"] = "Run commands",
        ["Abrir programas, buscar y ordenar archivos, cambiar ajustes. Es lo que más cosas le deja hacer a Muse."] =
            "Open programs, find and tidy files, change settings. This is what lets Muse do the most.",
        ["Preguntarme antes de cada comando"] = "Ask me before each command",
        ["Recomendado. Verás el comando exacto y tú decides si se ejecuta."] =
            "Recommended. You see the exact command and decide whether it runs.",
        ["Actuar como administrador"] = "Act as administrator",
        ["Para lo que Windows solo deja hacer a un administrador, como instalar programas. Muse te preguntará cada vez y después Windows te pedirá confirmación."] =
            "For what Windows only lets an administrator do, such as installing programs. Muse asks you every time, and then Windows asks you to confirm.",
        ["Leer lo que hay en una ventana o hacer una foto de la pantalla, para ver lo que tú ves. Las fotos aparecen en el chat; la lectura, no. Solo mira: para hacer clic o escribir necesita el permiso de abajo."] =
            "Read what is in a window, or take a picture of the screen, to see what you see. Pictures show up in the chat; readings do not. It only looks: to click or type it needs the permission below.",
        ["Leer una ventana"] = "Read a window",
        ["Aviso del PC a Muse"] = "Message from the PC to Muse",
        ["Avisar a Muse de lo que pasa en el PC"] = "Tell Muse what happens on the PC",
        ["Muse puede dejarle encargos al PC: que le escriba cuando termine un trabajo, llegue una hora, aparezca un archivo o vuelvas al PC. Cada aviso es un mensaje en tu chat."] =
            "Muse can leave the PC things to watch for: message it when a job ends, a time comes, a file appears or you are back at the PC. Each one is a message in your chat.",
        ["Lo que Muse le ha encargado al PC"] = "What Muse has asked the PC to watch for",
        ["Cuando ocurra, el PC le escribirá a Muse en el chat. Puedes quitar cualquiera."] =
            "When it happens, the PC will message Muse in the chat. You can remove any of them.",
        ["Nada ahora mismo."] = "Nothing right now.",
        ["Cada día a las {0}"] = "Every day at {0}",
        ["El {0}"] = "On {0}",
        ["Cuando termine lo que corre en la terminal «{0}»"] = "When what runs in the terminal “{0}” ends",
        ["Cuando cambie lo que pone la ventana «{0}»"] = "When what the window “{0}” says changes",
        ["Cuando se cierre el programa «{0}»"] = "When the program “{0}” closes",
        ["Cuando cambie «{0}»"] = "When “{0}” changes",
        ["Cuando la batería baje al {0} %"] = "When the battery drops to {0}%",
        ["Cuando en el disco {0} queden menos de {1} GB"] = "When drive {0} has less than {1} GB free",
        ["Cuando vuelvas al PC"] = "When you are back at the PC",
        ["Cuando lleves {0} minutos sin usar el PC"] = "When you have not used the PC for {0} minutes",
        ["cada vez que pase"] = "every time it happens",
        ["Nota de Muse: {0}"] = "Muse's note: {0}",
        ["Deja al PC pendiente de algo, para que avise a Muse cuando ocurra"] =
            "Leaves the PC watching for something, to tell Muse when it happens",
        ["La ventana que tenías delante"] = "The window you had in front",
        ["La ventana que tengas delante"] = "The window you have in front",
        ["Muse quiere leer lo que hay en una ventana"] = "Muse wants to read what is in a window",
        ["Muse recibirá sus botones, casillas y textos, por escrito. No aparece nada en el chat."] =
            "Muse will get its buttons, boxes and text, in writing. Nothing shows up in the chat.",
        ["Leerá el texto entero, también lo que hay que bajar para ver"] = "It will read the whole text, also what you have to scroll down to see",
        ["Verá los textos que haya en esa ventana, también los privados. Las contraseñas no se leen"] =
            "It will see the text in that window, private text included. Passwords are not read",
        ["Es más largo de lo que se ve aquí. Pulsa «Ver el archivo entero» antes de decidir"] =
            "It is longer than what is shown here. Press \"See the whole file\" before you decide",
        ["Después leerá lo que quede en esa ventana, para comprobar el resultado"] =
            "Afterwards it will read what is left in that window, to check the result",
        ["Usar el ratón y el teclado"] = "Use the mouse and keyboard",
        ["Señalarte algo en la pantalla"] = "Show you something on the screen",
        ["Hacer clic y escribir en tus programas, como lo harías tú. Para saber dónde pulsar necesita ver la pantalla. No puede tocar las ventanas de Muse ni los avisos de seguridad de Windows."] =
            "Click and type in your programs, as you would. To know where to click it needs to see the screen. It cannot touch Muse's own windows or Windows security prompts.",
        ["Preguntarme antes de cada acción"] = "Ask me before each action",
        ["Recomendado. Verás qué va a pulsar y qué va a escribir antes de que lo haga."] =
            "Recommended. You will see what it is going to click and type before it does.",
        ["¿Dejar que Muse use el ratón y el teclado?"] = "Let Muse use the mouse and keyboard?",
        ["Muse podrá hacer clic y escribir en tus programas como si fueras tú: enviar un mensaje, " +
         "aceptar un aviso, comprar o borrar algo.\n\n" +
         "Te preguntará antes de cada acción y verás qué va a hacer. Mientras actúa, puedes pararlo " +
         "moviendo el ratón. Puedes apagarlo cuando quieras."] =
            "Muse will be able to click and type in your programs as if it were you: send a message, " +
            "accept a prompt, buy or delete something.\n\n" +
            "It will ask you before each action and you will see what it is going to do. While it acts, you can " +
            "stop it by moving the mouse. You can turn this off whenever you like.",
        ["Muse podrá hacer clic y escribir en tus programas sin que lo veas antes, como si fueras tú. " +
         "Podrás pararlo moviendo el ratón."] =
            "Muse will be able to click and type in your programs without you seeing it first, as if it were you. " +
            "You can stop it by moving the mouse.",
        ["Muse quiere usar el ratón y el teclado"] = "Muse wants to use the mouse and keyboard",
        ["Lo que va a hacer, en este orden"] = "What it will do, in this order",
        ["Traer al frente la ventana «{0}»"] = "Bring the “{0}” window to the front",
        ["Hacer clic"] = "Click",
        ["Hacer doble clic"] = "Double-click",
        ["Hacer clic con el botón derecho"] = "Right-click",
        ["Mover el ratón"] = "Move the mouse",
        ["Arrastrar con el ratón desde «{0}» hasta «{1}»"] = "Drag with the mouse from “{0}” to “{1}”",
        ["Arrastrar con el ratón"] = "Drag with the mouse",
        ["Desplazar hacia arriba"] = "Scroll up",
        ["Desplazar hacia abajo"] = "Scroll down",
        ["Desplazar hacia arriba en «{0}» hasta que aparezca un texto con «{1}» (como mucho {2} veces)"] = "Scroll up in \u201c{0}\u201d until a text with \u201c{1}\u201d shows up ({2} times at most)",
        ["Desplazar hacia abajo en «{0}» hasta que aparezca un texto con «{1}» (como mucho {2} veces)"] = "Scroll down in \u201c{0}\u201d until a text with \u201c{1}\u201d shows up ({2} times at most)",
        ["Escribir: {0}"] = "Type: {0}",
        ["Pulsar {0}"] = "Press {0}",
        ["Esperar un momento"] = "Wait a moment",
        ["Esperar a que aparezca «{0}»"] = "Wait until “{0}” shows up",
        ["Esperar a que desaparezca «{0}»"] = "Wait until “{0}” is gone",
        ["Parar si aparece «{0}»"] = "Stop if “{0}” shows up",
        ["{0} en «{1}»"] = "{0} in “{1}”",
        ["Acciones: {0}"] = "Actions: {0}",
        ["Mientras lo hace, no toques el ratón ni el teclado. Para pararlo, mueve el ratón o mantén pulsada Esc"] =
            "While it does this, do not touch the mouse or keyboard. To stop it, move the mouse or hold Esc",
        ["Si la pantalla ha cambiado desde la última foto, puede pulsar en otro sitio"] =
            "If the screen has changed since the last picture, it may click somewhere else",
        ["Preguntarme cada vez que quiera mirar"] = "Ask me each time before it looks",
        ["Recomendado. Sabrás cada vez que Muse mira tu pantalla y qué va a ver."] =
            "Recommended. You know every time Muse looks at your screen and what it will see.",
        ["Leer archivos"] = "Read files",
        ["Ver el contenido de tus documentos y otros archivos."] = "See what is in your documents and other files.",
        ["Preguntarme antes de leer cada archivo"] = "Ask me before reading each file",
        ["Recomendado. Verás qué archivo quiere abrir."] = "Recommended. You see which file it wants to open.",
        ["Crear y modificar archivos"] = "Create and change files",
        ["Crear archivos nuevos y cambiar los que ya tienes."] = "Create new files and change the ones you have.",
        ["Preguntarme antes de guardar cada archivo"] = "Ask me before saving each file",
        ["Recomendado. Verás qué archivo va a crear o cambiar."] =
            "Recommended. You see which file it is going to create or change.",
        ["Memoria, espacio en disco y versión de Windows. No lee tus archivos ni cambia nada."] =
            "Memory, disk space and Windows version. It does not read your files or change anything.",
        ["Cuando marcas «No volver a preguntarme por esto mismo», Muse puede repetir esa misma acción sin preguntarte. Aquí puedes quitarla."] =
            "When you tick “Don't ask me again for this”, Muse can repeat that same action without asking. You can remove it here.",
        ["Nada todavía."] = "Nothing yet.",
        ["Quitar"] = "Remove",
        ["Leer este archivo"] = "Read this file",
        ["Ejecutar este comando"] = "Run this command",
        ["En la carpeta {0}"] = "In the folder {0}",
        ["¿Dejar que Muse actúe como administrador?"] = "Let Muse act as administrator?",
        ["Como administrador, un comando puede cambiar cualquier cosa de este PC: instalar o quitar " +
         "programas, cambiar ajustes de Windows o tocar archivos de otras personas que lo usan.\n\n" +
         "Nada se hará sin ti. Verás cada petición en una ventana de Muse y, si la aceptas, " +
         "Windows te pedirá confirmación otra vez. Puedes apagarlo cuando quieras."] =
            "As administrator, a command can change anything on this PC: install or remove " +
            "programs, change Windows settings or touch the files of other people who use it.\n\n" +
            "Nothing happens without you. You see each request in a Muse window and, if you accept it, " +
            "Windows asks you to confirm again. You can turn it off whenever you like.",
        ["Activar"] = "Turn on",
        ["Dejarlo apagado"] = "Leave it off",
        ["¿Dejar de preguntar?"] = "Stop asking?",
        ["Muse podrá ejecutar cualquier comando en tu PC sin que lo veas antes: " +
         "abrir programas, borrar archivos o cambiar ajustes."] =
            "Muse will be able to run any command on your PC without you seeing it first: " +
            "open programs, delete files or change settings.",
        ["Muse podrá mirar tu pantalla cuando quiera, sin avisarte antes. Verá lo que tengas a la vista " +
         "en ese momento, también lo privado."] =
            "Muse will be able to look at your screen whenever it wants, without telling you first. It sees " +
            "whatever is on it at that moment, private things included.",
        ["Muse podrá crear y cambiar cualquier archivo tuyo sin que lo veas antes."] =
            "Muse will be able to create and change any of your files without you seeing it first.",
        ["Muse podrá leer cualquier archivo tuyo sin que lo veas antes."] =
            "Muse will be able to read any of your files without you seeing it first.",
        ["Todo lo que haga seguirá apareciendo en Actividad, y puedes volver a activar la pregunta cuando quieras."] =
            "Everything it does still shows up in Activity, and you can turn the question back on whenever you like.",
        ["Dejar de preguntar"] = "Stop asking",
        ["Seguir preguntando"] = "Keep asking",

        // --- Configuración ---
        ["Iniciar con Windows"] = "Start with Windows",
        ["Zendrhax Link se abre solo, junto al reloj, al encender el PC. Así tu PC está listo cuando le pidas algo desde el móvil."] =
            "Zendrhax Link opens by itself, next to the clock, when the PC starts. That way your PC is ready when you ask for something from your phone.",
        ["Seguir en segundo plano al cerrar la ventana"] = "Keep running when the window is closed",
        ["Al cerrar la ventana, tu PC sigue conectado a Muse. Para cerrarlo del todo, usa el icono junto al reloj o el botón de abajo."] =
            "When you close the window, your PC stays connected to Muse. To quit completely, use the icon next to the clock or the button below.",
        ["Avisarme cuando Muse me escriba"] = "Notify me when Muse writes to me",
        ["Un aviso de Windows cuando Muse te escribe y no tienes su chat delante."] =
            "A Windows notification when Muse writes to you and its chat is not in front of you.",
        ["Idioma"] = "Language",
        ["Mostrar la mascota en el escritorio"] = "Show the mascot on the desktop",
        ["La mascota de tu Muse, suelta en el escritorio cuando esta ventana está cerrada o minimizada. Un clic abre un chat rápido y dos abren la app; el botón derecho saca el menú y puedes arrastrarla adonde quieras. Si Muse te escribe, te lo dice en un globo. Se aparta mientras Muse usa la pantalla y en los juegos a pantalla completa."] =
            "Your Muse's mascot, loose on the desktop while this window is closed or minimized. Click it for a quick chat or double-click it to open the app; right-click it for the menu, and drag it wherever you like. When Muse writes to you, it tells you in a bubble. It steps aside while Muse uses the screen and in full-screen games.",
        ["Tamaño de la mascota"] = "Mascot size",
        // --- Chat rápido ---
        ["Chat rápido"] = "Quick chat",
        ["Abrir el chat completo"] = "Open the full chat",
        ["Cerrar el chat rápido"] = "Close the quick chat",
        ["Escribe a {0}"] = "Write to {0}",
        ["Espera tu respuesta en el chat completo"] = "Waiting for your answer in the full chat",
        ["Sin créditos"] = "Out of credits",
        ["Trabajando…"] = "Working…",
        ["Conectado"] = "Connected",
        ["Sin conexión con Muse: no se ha enviado."] = "Not connected to Muse: it wasn't sent.",
        ["No se sabe si llegó. Míralo en el chat completo."] = "We can't tell whether it arrived. Check the full chat.",
        ["Es demasiado largo para el chat rápido."] = "It's too long for the quick chat.",
        ["No se ha podido enviar. Prueba otra vez."] = "It couldn't be sent. Try again.",
        ["Archivo en este PC: {0}"] = "File on this PC: {0}",
        ["Imagen"] = "Picture",
        ["Archivo"] = "File",
        ["Trayendo la imagen…"] = "Getting the picture…",
        ["Ábrelo en el chat completo."] = "Open it in the full chat.",
        ["Adjuntar"] = "Attach",
        ["Adjuntar una imagen o un archivo"] = "Attach a picture or a file",
        ["Quitar lo adjunto"] = "Remove the attachment",
        ["No se ha podido adjuntar."] = "It couldn't be attached.",
        ["Solo caben {0} archivos en cada mensaje."] = "Each message can have up to {0} files.",
        ["Ver vista previa"] = "Show preview",
        ["Esa página no da vista previa."] = "That page has no preview.",
        ["Esa imagen no se puede mandar."] = "That picture can't be sent.",
        ["Hay más en el chat completo."] = "There's more in the full chat.",
        ["Ha contestado con algo que aquí no se ve. Ábrelo en el chat completo."] = "The reply has something that can't be shown here. Open it in the full chat.",
        ["Pequeña"] = "Small",
        ["Mediana"] = "Medium",
        ["Grande"] = "Large",
        ["El idioma de esta app. El chat de Muse tiene el suyo."] =
            "The language of this app. The Muse chat has its own.",
        ["Automático (el de Windows)"] = "Automatic (same as Windows)",
        ["¿Reiniciar Muse para cambiar el idioma?"] = "Restart Muse to change the language?",
        ["El idioma nuevo se aplica al reiniciar la app. Tu PC se desconecta de Muse unos segundos " +
         "y las terminales que Muse tenga abiertas se cierran."] =
            "The new language applies when the app restarts. Your PC disconnects from Muse for a few seconds " +
            "and any terminals Muse has open are closed.",
        ["Reiniciar ahora"] = "Restart now",
        ["Ver qué cambió y deshacer"] = "See what changed and undo",
        ["Lo deshiciste tú desde Actividad"] = "You undid it from Activity",
        ["Quisiste deshacerlo desde Actividad, pero falló"] =
            "You tried to undo it from Activity, but it failed",
        ["Deshacer este cambio"] = "Undo this change",
        ["No hay nada que deshacer"] = "Nothing to undo",
        ["Deshacer"] = "Undo",
        ["Quitar el archivo"] = "Remove the file",
        ["Qué cambió"] = "What changed",
        ["Copia guardada el {0}, justo antes de este cambio."] =
            "Copy kept on {0}, right before this change.",
        ["Rojo (−): como estaba en la copia y como volverá. Verde (+): como está ahora; se quitará."] =
            "Red (−): how it was in the copy, and how it will be again. Green (+): how it is now; it will be removed.",
        ["Y {0} líneas más que no caben aquí."] = "And {0} more lines that do not fit here.",
        ["Se compara con el archivo tal como está ahora, con todo lo que cambió después. Antes de deshacer se guarda otra copia, así que podrás volver atrás desde aquí."] =
            "It is compared with the file as it is now, including everything that changed afterwards. Another copy is kept before undoing, so you can go back from here.",
        ["Este archivo no existía antes de ese cambio. Deshacer lo quita de su carpeta."] =
            "This file did not exist before that change. Undoing removes it from its folder.",
        ["Este archivo ya no existe. Deshacer lo devuelve como estaba en la copia."] =
            "This file no longer exists. Undoing brings it back as it was in the copy.",
        ["Líneas añadidas desde esa copia: {0}. Líneas quitadas: {1}. Deshacer lo deja como estaba."] =
            "Lines added since that copy: {0}. Lines removed: {1}. Undoing puts it back as it was.",
        ["El archivo cambió, pero es demasiado grande para enseñarlo línea a línea (antes {0}, ahora {1}). Deshacer lo deja como estaba."] =
            "The file changed, but it is too big to show line by line (before {0}, now {1}). Undoing puts it back as it was.",
        ["El archivo cambió, pero no es texto que se pueda enseñar línea a línea (antes {0}, ahora {1}). Deshacer lo deja como estaba."] =
            "The file changed, but it is not text that can be shown line by line (before {0}, now {1}). Undoing puts it back as it was.",
        ["El archivo ya está igual que en esa copia."] = "The file is already the same as in that copy.",
        ["Ese archivo no existía antes de ese cambio, y ahora tampoco."] =
            "That file did not exist before that change, and it does not exist now either.",
        ["Ahora hay una carpeta con ese nombre, así que el archivo no se puede devolver."] =
            "There is a folder with that name now, so the file cannot be put back.",
        ["No se pudo leer el archivo o su copia. Puede que otro programa lo tenga abierto."] =
            "The file or its copy could not be read. Another program may have it open.",
        ["Esa copia ya no se guarda. Las copias se borran a los 14 días, o antes si entre todas pasan de 1 GB."] =
            "That copy is no longer kept. Copies are deleted after 14 days, or sooner if together they go over 1 GB.",
        ["Esa copia ya no se guarda."] = "That copy is no longer kept.",
        ["Hecho: se quitó {0}."] = "Done: {0} was removed.",
        ["Hecho: {0} vuelve a estar como antes."] = "Done: {0} is back as it was.",
        ["No se pudo deshacer; el archivo no se ha tocado. Puede que otro programa lo tenga abierto."] =
            "It could not be undone; the file was not touched. Another program may have it open.",
        ["{0} bytes"] = "{0} bytes",
        ["{0:N0} KB"] = "{0:N0} KB",
        ["{0:N1} MB"] = "{0:N1} MB",
        ["— Línea {0} —"] = "— Line {0} —",
        ["Más tarde"] = "Later",
        ["Conexión con Muse"] = "Connection to Muse",
        ["Este PC"] = "This PC",
        ["{0} · Dispositivo {1}"] = "{0} · Device {1}",
        ["Volver a conectar"] = "Reconnect",
        ["Token y vinculación"] = "Token and pairing",
        ["Cambiar el token de Muse o ver cómo se vincula este PC."] =
            "Change the Muse token or see how this PC is paired.",
        ["Abrir"] = "Open",
        ["Desvincular este PC"] = "Unpair this PC",
        ["Este PC deja de estar disponible para Muse hasta que lo vincules otra vez."] =
            "This PC stops being available to Muse until you pair it again.",
        ["Desvincular"] = "Unpair",
        ["¿Desvincular este PC?"] = "Unpair this PC?",
        ["Muse dejará de poder usar este PC. Para volver a usarlo tendrás que vincularlo otra vez " +
         "con el móvil.\n\nQuítalo también en la app de Muse: Ajustes › Dispositivos."] =
            "Muse will no longer be able to use this PC. To use it again you will have to pair it again " +
            "with your phone.\n\nRemove it in the Muse app too: Settings › Devices.",
        ["Cancelar"] = "Cancel",
        ["Este PC todavía no está vinculado a tu cuenta de Muse. Abre «Token y vinculación» para ver cómo se hace."] =
            "This PC is not paired with your Muse account yet. Open “Token and pairing” to see how.",
        ["Falta una parte de la aplicación (el motor). Vuelve a instalar Zendrhax Link."] =
            "A part of the app (the engine) is missing. Install Zendrhax Link again.",
        ["Aplicación"] = "App",
        ["Carpeta de registros"] = "Logs folder",
        ["Por si necesitas ayuda: aquí se guarda lo que pasa en la app."] =
            "In case you need help: what happens in the app is kept here.",
        ["Abrir carpeta"] = "Open folder",
        ["Cerrar Zendrhax Link por completo"] = "Quit Zendrhax Link completely",
        ["Tu PC se desconecta de Muse hasta que vuelvas a abrir la app."] =
            "Your PC disconnects from Muse until you open the app again.",
        ["{0} (compilada el {1})"] = "{0} (built {1})",
        ["Hecho por Zendrhax."] = "Made by Zendrhax.",
        ["Actualizaciones"] = "Updates",
        ["Versión de Zendrhax Link"] = "Zendrhax Link version",
        ["Ver novedades"] = "What's new",
        ["Buscar actualizaciones"] = "Check for updates",
        ["Buscar actualizaciones automáticamente"] = "Check for updates automatically",
        ["Una vez al día, la app pregunta a GitHub si hay una versión nueva. No envía ningún dato tuyo y nunca instala nada sin que lo pidas."] =
            "Once a day, the app asks GitHub whether there is a new version. It sends none of your data and never installs anything unless you ask.",
        ["Hay una versión nueva: {0}. Tienes la {1}."] = "A new version is available: {0}. You have {1}.",
        ["Actualizar a {0}"] = "Update to {0}",
        ["Abrir la página de descarga"] = "Open the download page",
        ["Tienes la última versión ({0})."] = "You have the latest version ({0}).",
        ["Tienes la versión {0}."] = "You have version {0}.",
        ["No se pudo consultar si hay una más nueva. Comprueba tu conexión a internet."] =
            "Could not check for a newer one. Check your internet connection.",
        ["Buscando…"] = "Checking…",
        ["¿Actualizar a la versión {0}?"] = "Update to version {0}?",
        ["La app se cierra, se actualiza y vuelve a abrirse sola. Tu PC se desconecta de Muse alrededor de un minuto y las terminales que Muse tenga abiertas se cierran."] =
            "The app closes, updates and opens again by itself. Your PC disconnects from Muse for about a minute and any terminals Muse has open are closed.",
        ["Actualizar ahora"] = "Update now",
        ["Descargando… {0} %"] = "Downloading… {0}%",
        ["Instalando…"] = "Installing…",
        ["La descarga no coincide con la versión publicada y no se instaló. Inténtalo más tarde."] =
            "The download does not match the published version and was not installed. Try again later.",
        ["No se pudo descargar la actualización. Inténtalo más tarde o usa «Ver novedades» para bajarla a mano."] =
            "The update could not be downloaded. Try again later or use “What's new” to download it yourself.",
        ["Hay una versión nueva de Zendrhax Link"] = "A new version of Zendrhax Link is available",
        ["Versión {0}. Ábrela en Configuración para actualizar."] = "Version {0}. Open Settings to update.",
        ["Zendrhax Link {0}. App de la comunidad para Muse; no es un producto oficial de Meta."] =
            "Zendrhax Link {0}. A community app for Muse; not an official Meta product.",

        // --- Conexión ---
        ["Un momento, la app está arrancando…"] = "One moment, the app is starting…",
        ["Dos pasos para que Muse pueda usar este PC. Solo se hacen una vez."] =
            "Two steps so Muse can use this PC. You only do them once.",
        ["Este PC ya está listo. Desde aquí puedes cambiar el token."] =
            "This PC is ready. You can change the token from here.",
        ["Guarda tu token de Muse"] = "Save your Muse token",
        ["Token guardado en este PC."] = "Token saved on this PC.",
        ["Cambiarlo"] = "Change it",
        ["El token es una clave personal que permite a este PC conectarse a tu cuenta de Muse. Lo creas tú en la web de Muse y lo pegas aquí. No lo compartas con nadie."] =
            "The token is a personal key that lets this PC connect to your Muse account. You create it on the Muse website and paste it here. Do not share it with anyone.",
        ["1. Abre la página de tokens, inicia sesión y crea uno."] = "1. Open the tokens page, sign in and create one.",
        ["Abrir la página de tokens"] = "Open the tokens page",
        ["2. Cópialo y pégalo aquí."] = "2. Copy it and paste it here.",
        ["Token de Muse"] = "Muse token",
        ["Empieza por mgst_"] = "Starts with mgst_",
        ["Guardar"] = "Save",
        ["No se pudo guardar el token en este PC. Inténtalo de nuevo."] =
            "The token could not be saved on this PC. Try again.",
        ["Eso no parece un token de Muse. Cópialo entero desde la página de tokens (empieza por mgst_) y pégalo otra vez."] =
            "That does not look like a Muse token. Copy the whole thing from the tokens page (it starts with mgst_) and paste it again.",
        ["Vincula este PC con tu Muse"] = "Pair this PC with your Muse",
        ["Vinculado. {0}."] = "Paired. {0}.",
        ["Este PC ya está vinculado con tu Muse."] = "This PC is already paired with your Muse.",
        ["Ir al chat"] = "Go to the chat",
        ["Volver a vincular"] = "Pair again",
        ["Quitar el Linux de vinculación"] = "Remove the pairing Linux",
        ["La app de Muse del móvil busca los dispositivos nuevos con una señal Bluetooth que Windows no sabe emitir. Este asistente lo resuelve por ti: prepara un Linux pequeño dentro de Windows, le presta el Bluetooth unos minutos para vincular y lo devuelve. Solo se hace una vez."] =
            "The Muse app on your phone looks for new devices with a Bluetooth signal that Windows cannot send. This assistant handles it for you: it sets up a small Linux inside Windows, lends it Bluetooth for a few minutes to pair, and gives it back. You only do it once.",
        ["Guarda antes el token del paso 1: la vinculación lo necesita."] = "Save the token from step 1 first: pairing needs it.",
        ["Ahora, en el móvil"] = "Now, on your phone",
        ["Abre la app de Muse › Ajustes › Dispositivos › Añadir dispositivo y elige «{0}». Si no aparece, activa «Allow community devices» en esa pantalla. Tienes unos minutos. El móvil pedirá emparejarse por Bluetooth y enseñará un código: compáralo con el que saldrá aquí."] =
            "Open the Muse app › Settings › Devices › Add device and choose “{0}”. If it does not show up, turn on “Allow community devices” on that screen. You have a few minutes.",
        ["El Bluetooth de este PC sigue prestado al Linux, así que Windows no lo tiene."] =
            "This PC's Bluetooth is still lent to the Linux, so Windows does not have it.",
        ["Devolverlo a Windows"] = "Give it back to Windows The phone will ask to pair over Bluetooth and show a code: compare it with the one that will appear here.",
        ["El Bluetooth no ha vuelto"] = "Bluetooth has not come back",
        ["Windows tiene el adaptador pero no consigue arrancarlo. Se arregla apagando el PC del todo (Apagar, no Reiniciar), desenchufándolo un minuto y encendiéndolo de nuevo."] =
            "Windows has the adapter but cannot start it. To fix it, shut the PC down completely (Shut down, not Restart), unplug it for a minute and turn it on again.",
        ["Detalles técnicos"] = "Technical details",
        ["Hacerlo a mano con la guía"] = "Do it by hand with the guide",
        ["Ya lo hice a mano, comprobar"] = "I did it by hand, check",
        ["Dejarlo como está"] = "Leave it as it is",
        ["Este PC todavía no aparece vinculado. Si acabas de hacerlo a mano, revisa el último paso de la guía."] =
            "This PC does not show as paired yet. If you have just done it by hand, check the last step of the guide.",
        ["Comprobando este PC…"] = "Checking this PC…",
        ["Vincular ahora"] = "Pair now",
        ["Continuar"] = "Continue",
        ["Preparar este PC"] = "Set up this PC",
        ["Preparar Windows"] = "Get Windows ready",
        ["Instala o actualiza WSL, el Linux integrado de Windows, y activa la virtualización de Windows si le falta. Pide permiso de administrador y, si Windows lo necesita, reiniciar el PC."] =
            "Installs or updates WSL, the Linux built into Windows, and turns on Windows virtualization if it is missing. It asks for administrator permission and, if Windows needs it, a restart.",
        ["Devolver el Bluetooth a Windows"] = "Return Bluetooth to Windows",
        ["Al terminar, la app devuelve el adaptador y retira el permiso que creó para compartirlo."] =
            "When finished, the app returns the adapter and removes the sharing permission it created.",
        ["Instalar Ubuntu en WSL"] = "Install Ubuntu in WSL",
        ["Un Ubuntu aparte, solo para vincular: no toca tus archivos ni otros Linux que tengas. Es una descarga de varios cientos de MB."] =
            "A separate Ubuntu, only for pairing: it does not touch your files or any other Linux you have. It is a download of several hundred MB.",
        ["Instalar usbipd-win"] = "Install usbipd-win",
        ["El programa gratuito que presta dispositivos USB a ese Linux. Lo instala Windows y puede pedir permiso de administrador."] =
            "The free program that lends USB devices to that Linux. Windows installs it and may ask for administrator permission.",
        ["Permitir que se preste el Bluetooth"] = "Allow Bluetooth to be lent",
        ["Marca «{0}» como prestable. Pide permiso de administrador; el Bluetooth sigue funcionando en Windows. Al terminar, salga bien o mal, se desmarca y Windows vuelve a pedir permiso."] =
            "Marks “{0}” as lendable. It asks for administrator permission; Bluetooth keeps working in Windows. When it ends, whether it worked or not, it is unmarked and Windows asks for permission again.",
        ["Marca el adaptador Bluetooth como prestable. Pide permiso de administrador; el Bluetooth sigue funcionando en Windows. Al terminar, salga bien o mal, se desmarca y Windows vuelve a pedir permiso."] =
            "Marks the Bluetooth adapter as lendable. It asks for administrator permission; Bluetooth keeps working in Windows. When it ends, whether it worked or not, it is unmarked and Windows asks for permission again.",
        ["Vincular con el móvil"] = "Pair with your phone",
        ["Presta el Bluetooth al Linux unos minutos, vinculas desde la app de Muse y vuelve a Windows. Antes te pide confirmación."] =
            "Lends Bluetooth to the Linux for a few minutes, you pair from the Muse app, and it goes back to Windows. It asks you to confirm first.",
        ["Prestando el Bluetooth al Linux…"] = "Lending Bluetooth to the Linux…",
        ["Preparando el Bluetooth en el Linux… La primera vez tarda un par de minutos."] =
            "Getting Bluetooth ready in the Linux… The first time takes a couple of minutes.",
        ["Esperando a que vincules desde el móvil…"] = "Waiting for you to pair from your phone…",
        ["Devolviendo el Bluetooth a Windows…"] = "Giving Bluetooth back to Windows…",
        ["Preparando Windows… Acepta el aviso de administrador."] = "Getting Windows ready… Accept the administrator prompt.",
        ["Descargando el Linux… Puede tardar varios minutos."] = "Downloading the Linux… It can take several minutes.",
        ["Instalando usbipd… Acepta el aviso de Windows si aparece."] = "Installing usbipd… Accept the Windows prompt if it appears.",
        ["Acepta el aviso de administrador de Windows."] = "Accept the Windows administrator prompt.",
        ["No aceptaste el aviso de administrador de Windows, así que no se cambió nada. Pulsa otra vez cuando quieras."] =
            "You did not accept the Windows administrator prompt, so nothing was changed. Press again whenever you want.",
        ["Cancelado."] = "Cancelled.",
        ["Windows tiene que reiniciarse para terminar de instalar su Linux integrado. Reinicia el PC, abre esta app y pulsa «Continuar»."] =
            "Windows has to restart to finish installing its built-in Linux. Restart the PC, open this app and press “Continue”.",
        ["No se pudo instalar o actualizar WSL, el Linux integrado de Windows. Mira «Detalles técnicos»."] =
            "WSL, the Linux built into Windows, could not be installed or updated. See “Technical details”.",
        ["No se pudo descargar el Linux de vinculación. Comprueba la conexión a internet y el espacio libre en el disco."] =
            "The pairing Linux could not be downloaded. Check your internet connection and the free space on the disk.",
        ["Este Windows no tiene el instalador de aplicaciones (winget). Instala «usbipd-win» a mano desde su página y pulsa «Continuar»."] =
            "This Windows does not have the app installer (winget). Install “usbipd-win” by hand from its page and press “Continue”.",
        ["No se pudo instalar usbipd. Mira «Detalles técnicos»."] = "usbipd could not be installed. See “Technical details”.",
        ["Este PC no tiene Bluetooth, o está desactivado. Actívalo o conecta un adaptador Bluetooth USB y pulsa otra vez."] =
            "This PC has no Bluetooth, or it is turned off. Turn it on or plug in a USB Bluetooth adapter and press again.",
        ["El Bluetooth de este PC no va por USB, así que no se puede prestar. Conecta un adaptador Bluetooth USB y pulsa otra vez."] =
            "This PC's Bluetooth is not a USB device, so it cannot be lent. Plug in a USB Bluetooth adapter and press again.",
        ["No se pudo dar permiso para prestar el Bluetooth. Mira «Detalles técnicos»."] =
            "Permission to lend Bluetooth could not be given. See “Technical details”.",
        ["No se pudo prestar el Bluetooth al Linux. Mira «Detalles técnicos»."] = "Bluetooth could not be lent to the Linux. See “Technical details”.",
        ["El Linux de vinculación no arranca. Reinicia el PC y vuelve a intentarlo; si sigue igual, mira «Detalles técnicos»."] = "The pairing Linux does not start. Restart the PC and try again; if it still fails, see “Technical details”.",
        ["El Linux no pudo instalar lo que necesita. Comprueba la conexión a internet y vuelve a intentarlo."] =
            "The Linux could not install what it needs. Check your internet connection and try again.",
        ["El Linux integrado de este Windows no trae el controlador de Bluetooth. Actualiza WSL y vuelve a intentarlo."] =
            "The Linux built into this Windows does not include the Bluetooth driver. Update WSL and try again.",
        ["El Linux no consiguió poner en marcha este adaptador Bluetooth. Puede que no sea compatible: prueba con otro adaptador USB."] =
            "The Linux could not start this Bluetooth adapter. It may not be compatible: try another USB adapter.",
        ["Se acabó el tiempo sin que el móvil vinculara este PC. Ten la app de Muse abierta en «Añadir dispositivo» y vuelve a intentarlo. Si el móvil ya tenía este PC en sus ajustes de Bluetooth, olvídalo allí antes."] =
            "Time ran out before the phone paired this PC. Keep the Muse app open on “Add device” and try again.",
        ["Muse no aceptó el token. Crea uno nuevo, guárdalo en el paso 1 y vuelve a intentarlo."] =
            "Muse did not accept the token. Create a new one, save it in step 1 and try again.",
        ["La vinculación no se completó. Vuelve a intentarlo; si se repite, mira «Detalles técnicos»."] =
            "Pairing did not finish. Try again; if it keeps happening, see “Technical details”.",
        ["La app está en una carpeta que el Linux no puede leer. Instálala en un disco de este PC."] =
            "The app is in a folder the Linux cannot read. Install it on a disk of this PC.",
        ["Algo no salió bien. Mira «Detalles técnicos» y vuelve a intentarlo."] = "Something went wrong. See “Technical details” and try again. If the phone already had this PC in its Bluetooth settings, forget it there first.",
        ["¿Prestar el Bluetooth unos minutos?"] = "Lend Bluetooth for a few minutes?",
        ["Mientras dura la vinculación, Windows se queda sin Bluetooth: un ratón, teclado o auriculares Bluetooth dejarán de funcionar hasta que termine.\n\nTen el móvil a mano, con su Bluetooth encendido y la app de Muse abierta.\n\nEn algunos PC el Bluetooth no vuelve solo al terminar. Si pasa, se arregla apagando el equipo del todo y desenchufándolo un minuto."] =
            "While pairing lasts, Windows has no Bluetooth: a Bluetooth mouse, keyboard or headphones will stop working until it finishes.\n\nKeep your phone at hand, with its Bluetooth on and the Muse app open.\n\nOn some PCs Bluetooth does not come back by itself afterwards. If that happens, shutting the computer down completely and unplugging it for a minute fixes it.",
        ["Vincular"] = "Pair",
        ["Ahora no"] = "Not now",
        ["¿Quitar el Linux de vinculación?"] = "Remove the pairing Linux?",
        ["Después de esto, Muse podrá pedir cosas a este PC y tú decides qué permites en la sección Permisos."] =
            "After this, Muse can ask this PC for things and you decide what to allow in the Permissions section.",
        ["Volver"] = "Back",
        ["Guía para vincular este PC"] = "Guide to pairing this PC",
        ["Abrir en el navegador"] = "Open in the browser",

        // --- Ventana de permiso ---
        ["Muse pide permiso"] = "Muse asks for permission",
        ["Tú decides si lo hace."] = "You decide whether it does.",
        ["Muse quiere ejecutar un comando en tu PC"] = "Muse wants to run a command on your PC",
        ["Muse quiere hacer un cambio como administrador"] = "Muse wants to make a change as administrator",
        ["Muse quiere ver tu pantalla"] = "Muse wants to see your screen",
        ["Muse quiere leer un archivo tuyo"] = "Muse wants to read one of your files",
        ["Muse quiere reemplazar un archivo tuyo"] = "Muse wants to replace one of your files",
        ["Muse quiere crear un archivo en tu PC"] = "Muse wants to create a file on your PC",
        ["Con permisos de administrador"] = "With administrator rights",
        ["Podrá cambiar cualquier cosa de este PC. Si lo permites, Windows te pedirá confirmación a continuación."] =
            "It will be able to change anything on this PC. If you allow it, Windows will ask you to confirm next.",
        ["Muse dice que es para"] = "Muse says it is to",
        ["Muse no ha explicado para qué lo quiere."] = "Muse has not said what it wants this for.",
        ["En {0}"] = "In {0}",
        ["Todas tus pantallas"] = "All your screens",
        ["Tu pantalla {0}"] = "Your screen {0}",
        ["Tu pantalla principal"] = "Your main screen",
        ["Muse recibirá una imagen de lo que se vea en ese momento."] =
            "Muse will get a picture of what is showing at that moment.",
        ["Ten en cuenta"] = "Keep in mind",
        ["El archivo ya existe y se reemplaza. Antes se guarda una copia de cómo está ahora (si no pasa de 100 MB)"] =
            "The file already exists and will be replaced. A copy of it as it is now is kept first (if it is under 100 MB)",
        ["Deshacer un cambio en un archivo"] = "Undo a change to a file",
        ["Ver las copias de archivos guardadas"] = "See the kept copies of files",
        ["Muse quiere deshacer un cambio quitando un archivo que creó"] = "Muse wants to undo a change by removing a file it created",
        ["Muse quiere devolver un archivo a como estaba antes"] = "Muse wants to put a file back as it was before",
        ["Vuelve a como estaba el {0}"] = "It goes back to how it was on {0}",
        ["Antes se guarda una copia de cómo está ahora, por si quieres volver atrás"] =
            "A copy of it as it is now is kept first, in case you want to go back",
        ["Copias de archivos antes de cambiarlos"] = "Copies of files before they are changed",
        ["Se ejecuta en la carpeta {0}"] = "It runs in the folder {0}",
        ["Ver el comando exacto"] = "See the exact command",
        ["Ver los detalles"] = "See the details",
        ["No volver a preguntarme por esto mismo"] = "Don't ask me again for this",
        ["Si no respondes en {0}, no se hará."] = "If you do not answer within {0}, it will not be done.",
        ["No permitir"] = "Don't allow",
        ["Permitir"] = "Allow",

        // --- Avisos que el motor deduce al leer el comando (engine/musewin/approvals.py) ---
        ["Parte del comando está cifrada o se arma sobre la marcha: no se puede saber bien qué hace"] =
            "Part of the command is encoded or built on the fly: there is no telling exactly what it does",
        ["Borra archivos o carpetas"] = "Deletes files or folders",
        ["Instala o quita programas"] = "Installs or removes programs",
        ["Se conecta a internet o descarga algo"] = "Connects to the internet or downloads something",
        ["Cambia la configuración de Windows"] = "Changes Windows settings",
        ["Cierra programas o apaga el equipo"] = "Closes programs or shuts the computer down",
        ["Crea, mueve o cambia archivos"] = "Creates, moves or changes files",
        ["Abre un programa o una ventana"] = "Opens a program or a window",
        ["Usa una terminal que sigue abierta en segundo plano"] = "Uses a terminal that stays open in the background",
        ["Verá todo lo que haya a la vista en ese momento, también lo privado: " +
         "mensajes, correos o contraseñas que estén en pantalla"] =
            "It will see everything on screen at that moment, private things included: " +
            "messages, mail or passwords that are showing",
        ["Pausar a Muse"] = "Pause Muse",
        ["Reanudar a Muse"] = "Resume Muse",
        ["En pausa"] = "Paused",
        ["Muse estaba en pausa"] = "Muse was paused",
        ["Muse está en pausa: este PC rechaza todo lo que pida hasta que reanudes. Tampoco hay llamadas ni salen solas las rutinas."] =
            "Muse is paused: this PC refuses everything it asks for until you resume. There are no calls and routines do not go out by themselves either.",
        ["El freno de mano: al encenderlo, este PC rechaza todo lo que pida Muse, corta lo que tuviera a medias, " +
         "cuelga la llamada o «Solo actuar» que hubiera y deja de escribirle, hasta que lo apagues. En pausa no se " +
         "puede llamar ni salen solas las rutinas. También está en el icono junto al reloj. Las terminales que " +
         "Muse dejó abiertas siguen en marcha, salvo que en la pestaña «Terminales» elijas cerrarlas al pausar."] =
            "The handbrake: while it is on, this PC refuses everything Muse asks for, cuts off whatever it was " +
            "in the middle of, hangs up any call or \u201cAct only\u201d and stops writing to it, until you turn it off. " +
            "While paused you cannot call and routines do not go out by themselves. It is also on the icon next to " +
            "the clock. Terminals Muse left open keep running, unless you choose in the “Terminals” tab to " +
            "close them when pausing.",

        // Diagnóstico
        ["Abrir Configuración"] = "Open Settings",
        ["Abrir Permisos"] = "Open Permissions",
        ["Abrir Conexión"] = "Open Connection",
        ["Abrir fecha y hora"] = "Open date and time",
        ["Activa la hora automática en Windows; con el reloj mal, Muse rechaza la conexión."] = "Turn on automatic time in Windows; with the wrong clock, Muse refuses the connection.",
        ["Actualiza en Configuración › Actualizaciones."] = "Update in Settings › Updates.",
        ["Ahora mismo no hay Bluetooth, pero este PC ya está vinculado y no lo necesita."] = "There is no Bluetooth right now, but this PC is already paired and does not need it.",
        ["Arregla primero lo que indica «Internet y servidor de Muse»."] = "First fix what \"Internet and Muse server\" says.",
        ["Aviso"] = "Warning",
        ["Bien"] = "OK",
        ["Bluetooth"] = "Bluetooth",
        ["Carpeta de datos"] = "Data folder",
        ["Comprobando… puede tardar hasta un minuto."] = "Checking… this can take up to a minute.",
        ["Comprobar de nuevo"] = "Check again",
        ["Comprueba la fecha y la hora del PC. Si están bien, un antivirus o un proxy está inspeccionando la conexión: excluye esta app."] = "Check this PC's date and time. If they are right, an antivirus or a proxy is inspecting the connection: exclude this app.",
        ["Conectado: Muse puede usar este PC."] = "Connected: Muse can use this PC.",
        ["Copiar informe"] = "Copy report",
        ["Crea uno nuevo en Muse y pégalo en Conexión."] = "Create a new one in Muse and paste it in Connection.",
        ["Créalo en Muse y pégalo en Conexión."] = "Create it in Muse and paste it in Connection.",
        ["De lo que Muse puede hacer: {0} sin preguntar, {1} preguntándote y {2} sin permitir."] = "Of what Muse can do: {0} without asking, {1} asking you and {2} not allowed.",
        ["Desde que arrancó el motor: {0} conexiones, {1} avisos y {2} errores en su registro."] = "Since the engine started: {0} connections, {1} warnings and {2} errors in its log.",
        ["Bluetooth en la red local"] = "Bluetooth on the local network",
        ["El Bluetooth de este PC ya no está compartido."] = "This PC's Bluetooth is no longer shared.",
        ["Dejar de compartirlo"] = "Stop sharing it",
        ["No está compartido con otros equipos."] = "It is not shared with other computers.",
        ["El adaptador Bluetooth sigue compartido: el programa usbipd lo ofrece a los equipos de tu red local. Solo hace falta mientras se vincula."] = "The Bluetooth adapter is still shared: the usbipd program offers it to the computers on your local network. That is only needed while pairing.",
        ["Deja de compartirlo; Windows te pedirá permiso de administrador. Si lo compartes a propósito para otra cosa, déjalo así."] = "Stop sharing it; Windows will ask for administrator permission. If you share it on purpose for something else, leave it as it is.",
        ["No se pudo dejar de compartir el Bluetooth: sigue compartido por la red local. Vuelve a intentarlo."] = "Could not stop sharing Bluetooth: it is still shared on the local network. Try again.",
        ["El Bluetooth de este PC sigue compartido por la red local, y solo hace falta mientras se vincula. Deja de compartirlo: Windows te pedirá permiso de administrador."] = "This PC's Bluetooth is still shared on the local network, and that is only needed while pairing. Stop sharing it: Windows will ask for administrator permission.",
        ["Dejando de compartir el Bluetooth… Acepta el aviso de administrador de Windows."] = "Stopping the sharing of Bluetooth… Accept the Windows administrator prompt.",
        ["No aceptaste el aviso de administrador de Windows, así que el Bluetooth sigue compartido por la red local."] = "You did not accept the Windows administrator prompt, so Bluetooth is still shared on the local network.",
        ["El Bluetooth de este PC sigue compartido por la red local"] = "This PC's Bluetooth is still shared on the local network",
        ["Solo hace falta mientras se vincula. Deja de compartirlo en Diagnóstico."] = "It is only needed while pairing. Stop sharing it in Diagnostics.",
        ["Windows no puede cifrar las claves de la vinculación, y sin cifrar no se guardan. Reinicia el PC y vuelve a intentarlo."] = "Windows cannot encrypt the pairing keys, and they are not saved unencrypted. Restart the PC and try again.",
        ["Windows no pudo cifrar el token, y sin cifrar no se guarda. Reinicia el PC y vuelve a intentarlo."] = "Windows could not encrypt the token, and it is not saved unencrypted. Restart the PC and try again.",
        ["Cifrado de las claves"] = "Key encryption",
        ["Copia de las claves en el Linux"] = "Copy of the keys in the Linux",
        ["No se pudo confirmar que se borró la copia de las claves que la vinculación dejó en su Linux."] = "Could not confirm that the copy of the keys pairing left in its Linux was deleted.",
        ["La app lo sigue intentando sola. Si no quieres esperar, quita ese Linux en Conexión: la vinculación se conserva."] = "The app keeps trying on its own. If you would rather not wait, remove that Linux in Connection: the pairing is kept.",
        ["Las claves se guardan cifradas con Windows."] = "The keys are saved encrypted with Windows.",
        ["Hay claves guardadas sin cifrar: Windows no pudo cifrarlas."] = "Some keys are saved unencrypted: Windows could not encrypt them.",
        ["La app lo sigue intentando sola. Si dentro de un rato sigue igual, reinicia el PC."] = "The app keeps trying on its own. If it is still like this after a while, restart the PC.",
        ["Windows no deja leer ahora mismo un archivo de claves, así que no se sabe si está cifrado."] = "Windows will not let a key file be read right now, so it is not known whether it is encrypted.",
        ["Suele ser el antivirus o una copia de seguridad que lo tiene cogido. La app lo sigue intentando sola: vuelve a comprobarlo en un momento."] = "It is usually the antivirus or a backup holding it. The app keeps trying on its own: check again in a moment.",
        ["Otro programa, quizá el antivirus, tiene cogido el archivo de las claves, así que aún no se sabe si quedaron cifradas. La app lo sigue intentando sola: espera un momento antes de vincular otra vez."] = "Another program, perhaps the antivirus, is holding the key file, so it is not yet known whether the keys ended up encrypted. The app keeps trying on its own: wait a moment before pairing again.",
        ["Windows no deja leer el archivo de las claves que ya tenía este PC: otro programa, quizá el antivirus, lo tiene cogido. No se ha empezado a vincular. Vuelve a intentarlo en un momento."] = "Windows will not let the app read the key file this PC already had: another program, perhaps the antivirus, is holding it. Pairing was not started. Try again in a moment.",
        ["No se pudo quitar el Linux de vinculación. Reinicia el PC y vuelve a intentarlo."] = "Could not remove the pairing Linux. Restart the PC and try again.",
        ["Windows no dejó guardar cifradas las claves renovadas de la vinculación, así que de momento solo están en la memoria."] = "Windows did not let the renewed pairing keys be saved encrypted, so for now they are only in memory.",
        ["La app lo reintenta sola. Si se cierra antes de conseguirlo, puede que haya que vincular este PC otra vez."] = "The app keeps trying on its own. If it closes before succeeding, you may have to pair this PC again.",
        ["Otra petición esperaba ya tu respuesta en el chat"] = "Another request was already waiting for your answer in the chat",
        ["Devolver el Bluetooth"] = "Return Bluetooth",
        ["Devuélvelo a Windows."] = "Return it to Windows.",
        ["Devuélvelo desde aquí o reinicia el PC."] = "Return it from here or restart the PC.",
        ["Diagnóstico"] = "Diagnostics",
        ["El Bluetooth sigue prestado al Linux de vinculación: Windows no lo tiene."] = "Bluetooth is still lent to the pairing Linux: Windows does not have it.",
        ["El asistente de Conexión lo instala por ti."] = "The assistant in Connection installs it for you.",
        ["El motor está arrancando."] = "The engine is starting.",
        ["El motor no pudo terminar la comprobación."] = "The engine could not finish the check.",
        ["El motor no respondió a tiempo."] = "The engine did not answer in time.",
        ["El motor se detuvo y la app lo está reiniciando."] = "The engine stopped and the app is restarting it.",
        ["El reloj del PC está desajustado unos {0} minutos."] = "This PC's clock is off by about {0} minutes.",
        ["El token caducó o se revocó. Crea uno nuevo en Muse, pégalo en Conexión y vuelve a vincular."] = "The token expired or was revoked. Create a new one in Muse, paste it in Connection and pair again.",
        ["Elige en Permisos qué le dejas hacer."] = "Choose in Permissions what you let it do.",
        ["Espera unos segundos y vuelve a comprobar."] = "Wait a few seconds and check again.",
        ["Espera unos segundos y vuelve a comprobar. Si sigue igual, reinícialo."] = "Wait a few seconds and check again. If nothing changes, restart it.",
        ["Este PC está vinculado con tu Muse."] = "This PC is paired with your Muse.",
        ["Este PC no tiene Bluetooth."] = "This PC has no Bluetooth.",
        ["Este PC todavía no está vinculado con tu Muse."] = "This PC is not paired with your Muse yet.",
        ["Este informe no lleva nombres, rutas, tokens ni conversaciones."] = "This report has no names, paths, tokens or conversations.",
        ["Está en marcha."] = "It is running.",
        ["Falla"] = "Problem",
        ["Falla la resolución de nombres (DNS). Prueba con otra red; algunas redes de empresa o de escuela lo bloquean."] = "Name resolution (DNS) is failing. Try another network; some company or school networks block it.",
        ["Falta WebView2, el componente de Microsoft que muestra el chat dentro de la app."] = "WebView2 is missing: the Microsoft component that shows the chat inside the app.",
        ["Falta por instalar: {0}."] = "Not installed yet: {0}.",
        ["Faltan los pasos de arriba; después se conecta solo."] = "The steps above are missing; after that it connects by itself.",
        ["Funciona, con 1 aviso."] = "It works, with 1 warning.",
        ["Funciona, con {0} avisos."] = "It works, with {0} warnings.",
        ["Funciona."] = "It works.",
        ["Hay 1 cosa que arreglar. Empieza por la primera en rojo."] = "There is 1 thing to fix. Start with the first one in red.",
        ["Hay Internet, pero algo corta la conexión con el servidor de Muse."] = "There is Internet, but something cuts the connection to Muse's server.",
        ["Hay Internet, pero no se encuentra el servidor de Muse."] = "There is Internet, but Muse's server cannot be found.",
        ["Hay un token guardado."] = "A token is saved.",
        ["Hay una versión más nueva que la {0}."] = "There is a newer version than {0}.",
        ["Hay {0} cosas que arreglar. Empieza por la primera en rojo."] = "There are {0} things to fix. Start with the first one in red.",
        ["Herramientas para vincular"] = "Pairing tools",
        ["Informe copiado. Pégalo donde pidas ayuda: no lleva nombres, rutas, tokens ni conversaciones."] = "Report copied. Paste it wherever you ask for help: it has no names, paths, tokens or conversations.",
        ["Instala «WebView2 Runtime» desde la web de Microsoft y reinicia la app. Lo demás funciona sin él."] = "Install \"WebView2 Runtime\" from Microsoft's website and restart the app. Everything else works without it.",
        ["Internet y servidor de Muse"] = "Internet and Muse server",
        ["La app está en pausa: Muse no puede hacer nada en este PC."] = "The app is paused: Muse cannot do anything on this PC.",
        ["La app no puede escribir en su carpeta de datos."] = "The app cannot write to its data folder.",
        ["La app puede guardar sus datos."] = "The app can save its data.",
        ["La conexión se cortó y la app la está reintentando."] = "The connection dropped and the app is retrying.",
        ["La conexión segura con el servidor de Muse falla."] = "The secure connection to Muse's server is failing.",
        ["La vinculación está en marcha; se comprueba al terminar."] = "Pairing is in progress; it is checked when it finishes.",
        ["La vinculación guardada está dañada o es de otro token."] = "The saved pairing is damaged or belongs to another token.",
        ["Lo que hay guardado no tiene el formato de un token de Muse."] = "What is saved does not look like a Muse token.",
        ["Mira en Muse que el dispositivo siga activo en tu cuenta y espera unos minutos: la app reintenta sola."] = "Check in Muse that the device is still active on your account and wait a few minutes: the app retries by itself.",
        ["Motor de la app"] = "App engine",
        ["Muse rechaza las credenciales de este PC."] = "Muse rejects this PC's credentials.",
        ["Muse reconoce este PC, pero ahora no le deja conectarse."] = "Muse knows this PC, but is not letting it connect right now.",
        ["Navegador del chat"] = "Chat browser",
        ["No está en pausa."] = "Not paused.",
        ["No hay ningún token guardado."] = "No token is saved.",
        ["No se encuentra el motor de la app."] = "The app's engine cannot be found.",
        ["No se pudo comprobar."] = "It could not be checked.",
        ["No se puede conectar porque no se llega al servidor de Muse."] = "It cannot connect because Muse's server cannot be reached.",
        ["No se sabe si el Bluetooth volvió a Windows tras la última vinculación."] = "It is not known whether Bluetooth came back to Windows after the last pairing.",
        ["Nota"] = "Note",
        ["Para comprobar la red, la app abre una conexión con el servidor de Muse, sin credenciales, y lee su hora. El informe solo lleva versiones, el resultado de cada comprobación y contadores: ni el nombre del PC, ni el de tu Muse, ni rutas, ni el token."] = "To check the network, the app opens a connection to Muse's server, without credentials, and reads its time. The report only has versions, the result of each check and counters: not this PC's name, your Muse's name, paths or the token.",
        ["Para vincular hace falta un adaptador Bluetooth; uno USB sirve."] = "Pairing needs a Bluetooth adapter; a USB one works.",
        ["Pausa"] = "Pause",
        ["Reanudar"] = "Resume",
        ["Reanúdala cuando quieras que vuelva a trabajar."] = "Resume it when you want it to work again.",
        ["Reinicia el PC. Si sigue igual, desactívalo y vuelve a activarlo en el Administrador de dispositivos."] = "Restart the PC. If nothing changes, disable it and enable it again in Device Manager.",
        ["Reiniciar el motor"] = "Restart the engine",
        ["Reinícialo y vuelve a comprobar."] = "Restart it and check again.",
        ["Resultado que esta versión de la app no conoce."] = "A result this version of the app does not know.",
        ["Revisa el Wi-Fi o el cable y vuelve a comprobar."] = "Check the Wi-Fi or the cable and check again.",
        ["Revisa, pieza por pieza, lo que hace falta para que Muse use este PC, y dice qué falla y cómo arreglarlo. Solo mira: no cambia nada."] = "Checks, piece by piece, what Muse needs to use this PC, and says what is failing and how to fix it. It only looks: it changes nothing.",
        ["Se llega al servidor de Muse, a través del proxy del sistema."] = "Muse's server is reachable, through the system proxy.",
        ["Se llega al servidor de Muse."] = "Muse's server is reachable.",
        ["Si no vuelve en unos minutos, reinicia el motor."] = "If it does not come back in a few minutes, restart the engine.",
        ["Solo hacen falta para vincular, y este PC ya está vinculado."] = "They are only needed for pairing, and this PC is already paired.",
        ["Suele ser un antivirus o la protección de carpetas de Windows. Permite Zendrhax Link y reinicia la app."] = "It is usually an antivirus or Windows' folder protection. Allow Zendrhax Link and restart the app.",
        ["Suele ser un cortafuegos, un antivirus, una VPN o un proxy. Desactiva la VPN o prueba con otra red."] = "It is usually a firewall, an antivirus, a VPN or a proxy. Turn the VPN off or try another network.",
        ["Suele tardar menos de un minuto. Vuelve a comprobar."] = "It usually takes less than a minute. Check again.",
        ["Tienes la {0}."] = "You have {0}.",
        ["Todo en orden."] = "Everything is in order.",
        ["Todo está en «Bloquear»: Muse se conecta, pero no puede hacer nada."] = "Everything is set to \"Block\": Muse connects, but cannot do anything.",
        ["Tu Muse ya no reconoce este PC: se quitó de su lista de dispositivos."] = "Your Muse no longer knows this PC: it was removed from its device list.",
        ["Ver el informe que se copia"] = "See the report that gets copied",
        ["Versión de la app"] = "App version",
        ["Vinculación con Muse"] = "Pairing with Muse",
        ["Vincúlalo en Conexión; se hace una sola vez."] = "Pair it in Connection; it is done only once.",
        ["Vuelve a instalar Zendrhax Link; instalar encima no borra tus datos."] = "Install Zendrhax Link again; installing over it does not delete your data.",
        ["Vuelve a vincular en Conexión."] = "Pair again in Connection.",
        ["Vuelve a vincularlo en Conexión."] = "Pair it again in Connection.",
        ["WSL, el Linux de vinculación y usbipd están listos."] = "WSL, the pairing Linux and usbipd are ready.",
        ["WebView2 {0}."] = "WebView2 {0}.",
        ["Windows dice que este PC no tiene Internet."] = "Windows says this PC has no Internet.",
        ["Windows tiene el adaptador Bluetooth, pero no arranca."] = "Windows has the Bluetooth adapter, but it does not start.",
        ["el Linux de vinculación"] = "the pairing Linux",
        ["idioma"] = "language",
        ["informe de diagnóstico"] = "diagnostic report",
        ["motor"] = "engine",

        // Perfiles de permisos
        ["Perfil"] = "Profile",
        ["Personalizado"] = "Custom",
        ["Solo mirar"] = "Look only",
        ["Preguntar todo"] = "Ask everything",
        ["Trabajo"] = "Work",
        ["Manos libres"] = "Hands-free",
        ["Mi perfil"] = "My profile",
        ["Guardar como «Mi perfil»"] = "Save as “My profile”",
        ["Guardado. «Mi perfil» ya está en la lista para volver a estos permisos cuando quieras."] =
            "Saved. “My profile” is now in the list, to come back to these permissions whenever you want.",
        ["Muse puede leer archivos y ver la pantalla, preguntándote cada vez. No ejecuta comandos ni cambia nada."] =
            "Muse can read files and see the screen, asking you each time. It runs no commands and changes nothing.",
        ["Lo de fábrica: Muse te pregunta antes de cada comando, cada archivo y cada mirada. Sin ratón ni administrador."] =
            "The factory setting: Muse asks you before every command, every file and every look. No mouse, no administrator.",
        ["Comandos y archivos sin preguntar, para que trabaje seguido. Te pregunta para ver la pantalla, usar el ratón o actuar como administrador. Nadie ve sus comandos antes: un error suyo puede borrar o cambiar cosas tuyas."] =
            "Commands and files without asking, so it can work without stopping. It asks you to see the screen, use the mouse or act as administrator. Nobody sees its commands first: a mistake of its can delete or change things of yours.",
        ["Todo sin preguntar, también la pantalla y el ratón. Solo te pregunta para actuar como administrador. Es dejarle tu sitio en el PC: actúa como tú en todo lo que tengas abierto."] =
            "Everything without asking, the screen and the mouse too. It only asks you to act as administrator. It is letting it sit in your place at the PC: it acts as you in everything you have open.",
        ["Los permisos que guardaste como tuyos."] = "The permissions you saved as your own.",
        ["Los permisos de ahora no coinciden con ningún perfil. Elige uno para cambiarlos todos de una vez, o guárdalos como «Mi perfil»."] =
            "The current permissions match no profile. Pick one to change them all at once, or save them as “My profile”.",
        ["Un perfil no cambia el chat, la vigilancia ni lo demás."] = "A profile does not change the chat, monitoring or anything else.",
        ["sin preguntar"] = "without asking",
        ["preguntándote"] = "asking you",
        ["apagado"] = "off",
        ["¿Cambiar al perfil «{0}»?"] = "Switch to the “{0}” profile?",
        ["Este perfil deja a Muse hacer más que ahora. Cambia esto:"] = "This profile lets Muse do more than now. It changes this:",
        ["«Sin preguntar» quiere decir que Muse lo hará sin que lo veas antes. Todo seguirá apareciendo en Actividad, y puedes cambiar de perfil cuando quieras."] =
            "“Without asking” means Muse will do it without you seeing it first. Everything will still show up in Activity, and you can switch profile whenever you want.",
        ["Aplicar el perfil"] = "Apply profile",

        // Las pestañas de Permisos
        ["Qué puede hacer"] = "What it can do",
        ["Desde el chat"] = "From the chat",
        ["Terminales"] = "Terminals",
        ["Terminales ({0})"] = "Terminals ({0})",
        ["Ya aceptado"] = "Already accepted",
        ["Ya aceptado ({0})"] = "Already accepted ({0})",
        ["Elige si quieres bloquear, revisar o permitir cada acción. Permitir significa que Muse puede actuar sin preguntarte."] =
            "Choose whether to block, review or allow each action. Allow lets Muse act without asking you.",
        ["Para dar los permisos cuando no estás delante del PC. Viene apagado."] =
            "For giving permissions when you are away from the PC. It comes switched off.",

        // La pausa que también cierra las terminales
        ["Cerrarlas al pausar a Muse"] = "Close them when pausing Muse",
        ["Al pausar a Muse se cierran también estas terminales, con lo que esté en marcha dentro (una compilación, " +
         "un servidor). Viene apagado: sin esto, la pausa las deja seguir."] =
            "Pausing Muse also closes these terminals, with whatever is running in them (a build, a server). " +
            "It comes switched off: without it, a pause lets them keep running.",
        ["¿Cerrar ahora las terminales abiertas?"] = "Close the open terminals now?",
        ["Muse está en pausa, así que al encenderlo se cierran ya las terminales que dejó abiertas, con lo que " +
         "esté en marcha dentro. No se puede deshacer."] =
            "Muse is paused, so turning this on closes right now the terminals it left open, with whatever is " +
            "running in them. This cannot be undone.",
        ["Cerrarlas"] = "Close them",
        ["Nombra la carpeta de la propia app, donde están tus permisos y claves: por eso se pregunta siempre aquí"] =
            "It names the app's own folder, where your permissions and keys are: that is why it is always asked here",
        ["Se dejó como estaba"] = "It was put back as it was",
        ["Bloqueado: es de la propia app"] = "Blocked: it belongs to the app itself",
        ["Cambio en los ajustes hecho fuera de la app"] = "Settings changed from outside the app",
        ["Los permisos"] = "The permissions",
        ["Las reglas de «permitir siempre»"] = "The \"always allow\" rules",
        ["La pausa de Muse"] = "The pause of Muse",
        ["{0}: cambio hecho con la app cerrada"] = "{0}: changed while the app was closed",
        ["{0}: cambio hecho desde fuera de la app"] = "{0}: changed from outside the app",
        ["Alguien cambió los ajustes de Zendrhax Link desde fuera"] = "Someone changed the Zendrhax Link settings from outside",
        ["Los permisos se cambiaron con la app cerrada y han vuelto a los de fábrica. Revísalos."] =
            "The permissions were changed while the app was closed and are back to the defaults. Review them.",
        ["Las reglas de «permitir siempre» se cambiaron con la app cerrada y se han quitado."] =
            "The \"always allow\" rules were changed while the app was closed and have been removed.",
        ["La pausa se cambió con la app cerrada: Muse sigue en pausa hasta que la quites."] =
            "The pause was changed while the app was closed: Muse stays paused until you lift it.",
        ["Se han dejado como estaban. Míralo en Actividad."] = "They were put back as they were. See Activity.",
        ["Con los comandos sin preguntar, Muse puede cambiar cualquier archivo de este PC, incluidos estos permisos."] =
            "With commands not asked first, Muse can change any file on this PC, including these permissions.",
        ["Preguntar siempre lo que no tiene vuelta atrás"] =
            "Always ask before what cannot be undone",
        ["Aunque los comandos estén en «sin preguntar», se te pregunta antes de borrar carpetas enteras fuera de tus proyectos, formatear un disco, tocar el arranque, borrar claves del registro, desinstalar programas, borrar una cuenta, vaciar la Papelera o descartar trabajo en git. Solo lee el texto del comando: frena los errores, no es una garantía."] =
            "Even with commands set to “without asking”, you are asked before deleting whole folders outside your projects, formatting a disk, touching the boot settings, deleting registry keys, uninstalling programs, deleting an account, emptying the Recycle Bin or discarding work in git. It only reads the text of the command: it stops mistakes, it is not a guarantee.",
        ["¿Dejar de preguntar lo que no tiene vuelta atrás?"] =
            "Stop asking before what cannot be undone?",
        ["Con esto apagado y los comandos en «sin preguntar», Muse podrá borrar carpetas enteras, formatear un disco o desinstalar programas sin que nadie lo vea antes.\n\nLas copias de 14 días solo cubren lo que Muse cambia con sus herramientas de archivos, no lo que borra un comando."] =
            "With this off and commands set to “without asking”, Muse can delete whole folders, format a disk or uninstall programs without anyone seeing it first.\n\nThe 14-day copies only cover what Muse changes with its file tools, not what a command deletes.",
        ["Preguntar antes de borrar, enviar o comprar"] =
            "Ask before deleting, sending or buying",
        ["Aunque el ratón y el teclado estén en «sin preguntar», se te pregunta antes de pulsar un botón que diga que borra, empieza de cero, envía, publica, compra o paga, en cualquier programa, página o juego. Solo entiende español e inglés, y no ve los iconos sin texto, los atajos de teclado ni un Intro que envía un mensaje: frena los errores, no es una garantía. Necesita el permiso de ver la pantalla."] =
            "Even with the mouse and keyboard set to “without asking”, you are asked before Muse presses a button that says it deletes, starts over, sends, publishes, buys or pays, in any program, page or game. It only understands Spanish and English, and it does not see icons without text, keyboard shortcuts or an Enter that sends a message: it stops mistakes, it is not a guarantee. It needs the permission to see the screen.",
        ["¿Dejar de preguntar antes de borrar, enviar o comprar?"] =
            "Stop asking before deleting, sending or buying?",
        ["Con esto apagado y el ratón en «sin preguntar», Muse podrá pulsar botones como «Borrar», «Empezar de cero», «Enviar» o «Comprar» sin que lo veas antes. Lo que pase en esa página o programa no lo puede deshacer esta app."] =
            "With this off and the mouse set to “without asking”, Muse can press buttons like “Delete”, “Start over”, “Send” or “Buy” without you seeing it first. This app cannot undo what happens in that page or program.",
        ["Va a pulsar algo que borra o empieza de cero: puede no tener vuelta atrás, por eso se pregunta siempre"] =
            "It is about to press something that deletes or starts over: it may not be possible to undo, so it is always asked",
        ["Va a pulsar algo que envía o publica en tu nombre: por eso se pregunta siempre"] =
            "It is about to press something that sends or publishes in your name, so it is always asked",
        ["Va a pulsar algo que compra, paga o da dinero: por eso se pregunta siempre"] =
            "It is about to press something that buys, pays or gives money, so it is always asked",
        ["Apagarlo"] =
            "Turn it off",
        ["Dejarlo encendido"] =
            "Leave it on",
        ["Borra carpetas enteras o muchos archivos a la vez, fuera de tus proyectos: no tiene vuelta atrás, por eso se pregunta siempre"] =
            "It deletes whole folders or many files at once, outside your projects: it cannot be undone, so it is always asked",
        ["Formatea o borra un disco, o cambia el arranque de Windows: no tiene vuelta atrás, por eso se pregunta siempre"] =
            "It formats or wipes a disk, or changes how Windows boots: it cannot be undone, so it is always asked",
        ["Borra claves enteras del registro de Windows: no tiene vuelta atrás, por eso se pregunta siempre"] =
            "It deletes whole keys from the Windows registry: it cannot be undone, so it is always asked",
        ["Desinstala programas o componentes de Windows: por eso se pregunta siempre"] =
            "It uninstalls programs or Windows components, so it is always asked",
        ["Borra una cuenta de usuario de Windows: no tiene vuelta atrás, por eso se pregunta siempre"] =
            "It deletes a Windows user account: it cannot be undone, so it is always asked",
        ["Escribe en la carpeta Inicio de Windows o en un perfil de PowerShell: lo que quede ahí se ejecutará solo, al entrar en Windows o al abrir PowerShell. Por eso se pregunta siempre"] =
            "Writes to Windows' Startup folder or a PowerShell profile: whatever is left there runs by itself, when you sign in to Windows or open PowerShell. That's why it always asks",
        ["Ya hay un archivo ahí y se sustituye entero. Lo que tiene ahora no se enseña aquí"] =
            "There is already a file there and it is replaced whole. What it has now is not shown here",
        ["No es texto: aquí solo se ve su tamaño y cómo empieza, no lo que hace. Permítelo solo si sabes qué es"] =
            "It isn't text: here you only see its size and how it starts, not what it does. Only allow it if you know what it is",
        ["Tiene caracteres invisibles o que cambian el orden del texto, marcados como ⟦U+…⟧: lo que se ve podría no ser lo que se hace"] =
            "It has invisible characters, or characters that reorder the text, marked as ⟦U+…⟧: what you see might not be what it does",
        ["Vacía la Papelera de reciclaje, que es la vuelta atrás de lo borrado: por eso se pregunta siempre"] =
            "It empties the Recycle Bin, which is the way back for what was deleted, so it is always asked",
        ["Descarta trabajo sin guardar o reescribe el historial en git: no tiene vuelta atrás, por eso se pregunta siempre"] =
            "It discards unsaved work or rewrites history in git: it cannot be undone, so it is always asked",
        ["Muse ejecuta comandos sin que los veas antes"] =
            "Muse runs commands without you seeing them first",
        ["Muse usa el ratón y el teclado sin que lo veas antes"] =
            "Muse uses the mouse and keyboard without you seeing it first",
        ["Muse actúa en este PC sin que lo veas antes"] =
            "Muse acts on this PC without you seeing it first",
        ["Un error suyo puede borrar o estropear cosas de tu cuenta de Windows: archivos, programas, ajustes. Lo que borra un comando no tiene copia."] =
            "A mistake of its can delete or break things in your Windows account: files, programs, settings. What a command deletes has no copy.",
        ["Lo que no tiene vuelta atrás se te sigue preguntando."] =
            "What cannot be undone is still asked first.",
        ["Tampoco se pregunta lo que no tiene vuelta atrás: ese freno está apagado."] =
            "What cannot be undone is not asked either: that brake is off.",
        ["Con el ratón y el teclado actúa como tú en cualquier programa o web donde tengas la sesión abierta: puede enviar un mensaje o confirmar una compra."] =
            "With the mouse and keyboard it acts as you in any program or website where you are signed in: it can send a message or confirm a purchase.",
        ["Pasa con cualquier IA que actúa sin revisión: mira Actividad de vez en cuando."] =
            "This happens with any AI that acts without review: look at Activity from time to time.",
        ["A mano"] = "By hand",
        ["Algunos programas, como Blender o Unity, ofrecen sus propias herramientas por MCP. Añade aquí los que quieras: Muse verá sus herramientas junto a las demás, cada servidor con su permiso. Entran apagados. Aunque un servidor esté en «sin preguntar», cada herramienta se pregunta la primera vez, y otra vez si cambia."] = "Some programs, like Blender or Unity, offer their own tools over MCP. Add the ones you want here: Muse will see their tools next to the others, each server with its own permission. They start off. Even when a server is set to not ask, each tool is asked about the first time, and again if it changes.",
        ["Apagado: no se arranca y Muse no ve sus herramientas."] = "Off: it is not started and Muse does not see its tools.",
        ["Argumentos"] = "Arguments",
        ["Arrancando…"] = "Starting…",
        ["Authorization: Bearer …, una por línea"] = "Authorization: Bearer …, one per line",
        ["Añadir"] = "Add",
        ["Añadir servidor"] = "Add server",
        ["Añadir un servidor MCP"] = "Add an MCP server",
        ["Busca los servidores que ya tienes apuntados en Claude Desktop, Codex, Cursor o VS Code. Solo se leen: esos programas no cambian."] = "Looks for the servers you already have set up in Claude Desktop, Codex, Cursor or VS Code. They are only read: those programs do not change.",
        ["no existe el programa {0}. Si lo importaste de otro programa, puede que su configuración esté vieja: quítalo y añádelo otra vez."] = "the program {0} does not exist. If you imported it from another program, its setting may be old: remove it and add it again.",
        ["no existe la carpeta {0}."] = "the folder {0} does not exist.",
        ["el programa no se pudo arrancar."] = "the program could not start.",
        ["no contestó a tiempo. Si es un puente a un programa, como Blender o Unity, ábrelo y activa su complemento."] = "it did not answer in time. If it is a bridge to a program, like Blender or Unity, open it and turn on its add-on.",
        ["el servidor se cerró al arrancar."] = "the server closed when starting.",
        ["no hay nada escuchando en esa dirección."] = "nothing is listening at that address.",
        ["pide una clave que falta o no vale."] = "it needs a key that is missing or wrong.",
        ["Buscar en este PC"] = "Search this PC",
        ["Claves (si las pide)"] = "Keys (if it needs them)",
        ["Claves guardadas cifradas: {0}"] = "Keys saved encrypted: {0}",
        ["Con claves: {0}"] = "With keys: {0}",
        ["Del servidor MCP «{0}», un programa de este PC"] = "From the MCP server “{0}”, a program on this PC",
        ["Dirección"] = "Address",
        ["Dirección: {0}"] = "Address: {0}",
        ["Ejecuta código: se pregunta siempre"] = "Runs code: always asked",
        ["Ejecuta dentro de ese programa código que escribe Muse: puede hacer cualquier cosa, por eso se pregunta siempre"] = "Runs code written by Muse inside that program: it can do anything, so it is always asked",
        ["Eso no parece un servidor MCP: le falta el programa o la dirección."] = "That does not look like an MCP server: it has no program or address.",
        ["Falta el nombre, el programa o una dirección que empiece por http."] = "The name, the program or an address starting with http is missing.",
        ["Herramientas de «{0}» ({1})"] = "Tools of “{0}” ({1})",
        ["Importar"] = "Import",
        ["La lista de servidores MCP"] = "The list of MCP servers",
        ["Las claves se guardan cifradas en este PC. Muse no las ve."] = "Keys are saved encrypted on this PC. Muse does not see them.",
        ["Leer"] = "Read",
        ["Lo que añadas entra apagado. Tú eliges después si Muse lo usa preguntándote o sin preguntar."] = "What you add starts off. Afterwards you choose whether Muse uses it asking you or without asking.",
        ["Los datos que se le mandan"] = "The data sent to it",
        ["Marca los que quieras añadir:"] = "Tick the ones you want to add:",
        ["Muse dejará de ver sus herramientas y se borran las claves que guardaste para él. El programa no se toca."] = "Muse will stop seeing its tools and the keys you saved for it are deleted. The program is not touched.",
        ["Muse podrá usar las herramientas de este servidor sin que lo veas antes: lo que ese programa permita hacer, como crear o borrar cosas dentro de él.\n\nLas herramientas que ejecutan código que escribe Muse se seguirán preguntando, si tienes encendido «Preguntar siempre lo que no tiene vuelta atrás». Todo queda en Actividad."] = "Muse will be able to use this server's tools without you seeing them first: whatever that program allows, like creating or deleting things inside it.\n\nTools that run code written by Muse will still be asked, if “Always ask what can't be undone” is on. Everything stays in Activity.",
        ["Muse quiere usar una herramienta de «{0}»"] = "Muse wants to use a tool of “{0}”",
        ["NOMBRE=valor, una por línea"] = "NAME=value, one per line",
        ["Ninguno todavía."] = "None yet.",
        ["No arrancó: {0}"] = "It did not start: {0}",
        ["No hay servidores apuntados en Claude Desktop, Codex, Cursor ni VS Code."] = "There are no servers set up in Claude Desktop, Codex, Cursor or VS Code.",
        ["No he encontrado ningún servidor en ese texto. Comprueba que sea el bloque JSON completo."] = "No server found in that text. Check that it is the whole JSON block.",
        ["No responde: {0}"] = "Not responding: {0}",
        ["No se pudieron cifrar sus claves, así que no se ha añadido."] = "Its keys could not be encrypted, so it was not added.",
        ["No se pudo guardar la lista."] = "The list could not be saved.",
        ["Pega aquí el bloque de configuración que trae el servidor en sus instrucciones."] = "Paste here the configuration block the server gives in its instructions.",
        ["Pegar configuración"] = "Paste configuration",
        ["Preguntarme antes de cada herramienta"] = "Ask me before each tool",
        ["Probando…"] = "Testing…",
        ["Probar y ver herramientas"] = "Test and see tools",
        ["Programa"] = "Program",
        ["Programa: {0}"] = "Program: {0}",
        ["Recomendado. Verás qué herramienta quiere usar y con qué datos."] = "Recommended. You will see which tool it wants to use and with what data.",
        ["Responde, pero no ofrece ninguna herramienta."] = "It responds, but offers no tools.",
        ["Responde. Da 1 herramienta a Muse."] = "Responding. Gives Muse 1 tool.",
        ["Responde. Da {0} herramientas a Muse."] = "Responding. Gives Muse {0} tools.",
        ["Servidores MCP"] = "MCP servers",
        ["Servidores MCP ({0})"] = "MCP servers ({0})",
        ["Si es un puente a un programa, como Blender o Unity, ábrelo primero y activa su complemento."] = "If it is a bridge to a program, like Blender or Unity, open it first and turn on its add-on.",
        ["Un programa"] = "A program",
        ["Un servidor corre con tu cuenta de Windows y puede hacer lo que su programa permita: añade solo los que conozcas. Las herramientas que ejecutan código se preguntan siempre. Lo que devuelven es información para Muse, no órdenes tuyas."] = "A server runs with your Windows account and can do whatever its program allows: add only the ones you know. Tools that run code are always asked. What they return is information for Muse, not orders from you.",
        ["Una dirección"] = "An address",
        ["Usar una herramienta de un servidor MCP"] = "Use a tool of an MCP server",
        ["Ya hay 12 servidores, el máximo: quita alguno antes de añadir otro."] = "There are already 12 servers, the maximum: remove one before adding another.",
        ["Ya tienes uno con este nombre."] = "You already have one with this name.",
        ["sin más detalle"] = "no more detail",
        ["«{0}» no responde"] = "“{0}” is not responding",
        ["¿Dejar que Muse use «{0}» sin preguntar?"] = "Let Muse use “{0}” without asking?",
        ["¿Quitar «{0}»?"] = "Remove “{0}”?",
        ["El chat se ha cerrado varias veces"] = "The chat has closed several times",
        ["El resto de la app sigue funcionando. Si usas MSI Afterburner, RivaTuner u otro programa que muestre los FPS encima de los juegos, ciérralo y prueba otra vez."] =
            "The rest of the app keeps working. If you use MSI Afterburner, RivaTuner or another program that shows FPS on top of games, close it and try again.",
        ["Volver a cargar el chat"] = "Load the chat again",
        ["A esta instalación le falta el componente de sonido. Vuelve a instalar la app."] = "This installation is missing the sound component. Install the app again.",
        ["Activar mi micrófono"] = "Unmute my microphone",
        ["Cerrar el aviso"] = "Close the notice",
        ["Colgar"] = "Hang up",
        ["Colgar la llamada"] = "Hang up the call",
        ["En llamada"] = "On a call",
        ["No se pudo abrir tu micrófono: sigue silenciado. Prueba otra vez."] = "Your microphone could not be opened: it is still muted. Try again.",
        ["No se pudo silenciar tu micrófono: sigue abierto. Prueba otra vez o cuelga."] = "Your microphone could not be muted: it is still open. Try again or hang up.",
        ["Silenciando tu micrófono…"] = "Muting your microphone…",
        ["Abriendo tu micrófono…"] = "Opening your microphone…",
        ["El micrófono no se silenció"] = "The microphone was not muted",
        ["Micrófono sin confirmar"] = "Microphone not confirmed",
        ["No se sabe si tu micrófono está abierto: puede estarlo. Silencíalo otra vez o cuelga."] = "It is not known whether your microphone is open: it may be. Mute it again or hang up.",
        ["Tus rutinas con hora no salen solas por ahora"] = "Your timed routines are not going out by themselves for now",
        ["La app no pudo guardar el sello que las protege. Lo sigue intentando; mientras, puedes mandarlas a mano desde Rutinas."] = "The app could not save the seal that protects them. It keeps trying; meanwhile, you can send them by hand from Routines.",
        ["No se pudo comprobar que los permisos fueran los que guardaste. Se conserva lo que protege (carpetas cerradas, apps excluidas, bloqueos) y lo demás vuelve a lo de fábrica. Revísalos."] = "The app could not check that the permissions were the ones you saved. What protects is kept (closed folders, excluded apps, blocks) and the rest goes back to the defaults. Review them.",
        ["«Solo actuar» se cerró al pausar a Muse."] = "\u201cAct only\u201d closed when you paused Muse.",
        ["La llamada se colgó al pausar a Muse."] = "The call hung up when you paused Muse.",
        ["Muse está en pausa. Reanúdalo para usar «Solo actuar»."] = "Muse is paused. Resume it to use \u201cAct only\u201d.",
        ["Muse está en pausa. Reanúdalo para llamar."] = "Muse is paused. Resume it to call.",
        ["«Solo actuar» no se abrió"] = "\u201cAct only\u201d did not open",
        ["La llamada no se abrió"] = "The call did not open",
        ["Llamada con Muse"] = "Call with Muse",
        ["Micrófono silenciado"] = "Microphone muted",
        ["Solo actuar"] = "Act only",
        ["Abriendo «Solo actuar»…"] = "Opening \u201cAct only\u201d…",
        ["Abrir o cerrar «Solo actuar» con el teclado"] = "Open or close \u201cAct only\u201d from the keyboard",
        ["Cerrar «Solo actuar»"] = "Close \u201cAct only\u201d",
        ["Como Muse en una llamada, pero sin oírle: le hablas y lo hace en el PC, y puedes pedirle otra cosa mientras trabaja. Mientras está abierto, el micrófono de este PC se envía a Muse y lo que dices queda escrito en tu chat; esta app no graba nada. Lo que Muse conteste lo verás escrito en el chat rápido. Se cierra solo tras 10 minutos sin hablar o a los 30 minutos."] = "Like a call with Muse, but without hearing it: you speak and it does it on the PC, and you can ask for something else while it works. While it is open, this PC's microphone is sent to Muse and what you say is written in your chat; this app records nothing. Whatever Muse answers shows up written in the quick chat. It closes by itself after 10 minutes with nobody speaking, or at 30 minutes.",
        ["El modo «Solo actuar» está apagado. Enciéndelo en Configuración."] = "\u201cAct only\u201d mode is off. Turn it on in Settings.",
        ["Modo «Solo actuar»"] = "\u201cAct only\u201d mode",
        ["Modo «Solo actuar» (de prueba)"] = "\u201cAct only\u201d mode (experimental)",
        ["Solo actuar: Muse escucha y hace, sin hablar"] = "Act only: Muse listens and acts, without talking",
        ["Solo actuar: {0} te escucha"] = "Act only: {0} is listening",
        ["Una combinación de teclas que abre «Solo actuar» desde cualquier programa, y lo cierra si ya está abierto."] = "A key combination that opens \u201cAct only\u201d from any program, and closes it if it is already open.",
        ["en llamada; el micrófono va hacia Muse"] = "on a call; the microphone is going to Muse",
        ["«Solo actuar» abierto; el micrófono va hacia Muse"] = "\u201cAct only\u201d is open; the microphone is going to Muse",
        ["«Solo actuar» llegó a los 30 minutos y se cerró."] = "\u201cAct only\u201d reached 30 minutes and closed.",
        ["«Solo actuar» se cerró solo tras 10 minutos sin que nadie hablara."] = "\u201cAct only\u201d closed by itself after 10 minutes with nobody speaking.",
        ["Dejar de oír a {0}"] = "Stop hearing {0}",
        ["Este PC no está vinculado con Muse."] = "This PC isn't paired with Muse.",
        ["La llamada llegó a los 30 minutos y se colgó."] = "The call reached 30 minutes and hung up.",
        ["La llamada se colgó sola tras un minuto sin que nadie hablara."] = "The call hung up by itself after a minute with nobody speaking.",
        ["La llamada se cortó por un fallo. Prueba otra vez."] = "The call was cut off by a failure. Try again.",
        ["Llamada de voz con Muse"] = "Voice call with Muse",
        ["Llamando a {0}…"] = "Calling {0}…",
        ["Llamar a Muse por voz"] = "Call Muse by voice",
        ["No se pudo conectar la llamada. Comprueba que Muse está conectado."] = "The call couldn't connect. Check that Muse is connected.",
        ["No se pudo usar el micrófono o los altavoces. En Windows, mira Configuración → Privacidad y seguridad → Micrófono y permite el acceso a las aplicaciones de escritorio."] = "The microphone or the speakers couldn't be used. In Windows, go to Settings → Privacy & security → Microphone and let desktop apps access it.",
        ["Silenciar mi micrófono"] = "Mute my microphone",
        ["Tu micrófono está silenciado"] = "Your microphone is muted",
        ["Un botón de teléfono en el chat rápido para hablar con Muse en directo. Durante la llamada, el micrófono de este PC se envía a Muse y lo que dices queda escrito en tu chat; esta app no graba ni guarda el sonido. Se cuelga sola tras un minuto sin que nadie hable. Con «Ver a Muse hablar», la mascota enseña en directo el vídeo que manda Muse; de este PC no sale ninguna imagen."] = "A phone button in the quick chat to talk with Muse live. During the call, this PC's microphone is sent to Muse and what you say is written in your chat; this app doesn't record or keep the sound. It hangs up by itself after a minute with nobody speaking. With \u201cSee Muse talk\u201d, the mascot shows live the video Muse sends; no picture leaves this PC.",
        ["Ver a Muse hablar"] = "See Muse talk",
        ["La mascota enseña en directo el vídeo de Muse durante la llamada, en vez de una animación. Gasta alrededor de 1 Mbit/s mientras dura. Solo con la mascota a la vista; si el vídeo no arranca, la llamada sigue solo con voz."] = "The mascot shows Muse's live video during the call, instead of an animation. It uses about 1 Mbit/s while it lasts. Only with the mascot on screen; if the video doesn't start, the call goes on with voice only.",
        ["Uso auriculares"] = "I use headphones",
        ["Volver a oír a {0}"] = "Hear {0} again",
        ["{0} está trabajando…"] = "{0} is working…",
        ["{0} habla"] = "{0} is speaking",
        ["{0} te escucha"] = "{0} is listening",
        ["La llamada de voz está apagada. Enciéndela en Configuración."] = "The voice call is off. Turn it on in Settings.",
        ["Con auriculares el micrófono sigue abierto mientras Muse habla, y puedes interrumpirle. Con altavoces se cierra mientras habla, para que no se oiga a sí mismo."] = "With headphones the microphone stays open while Muse speaks, and you can interrupt. With speakers it closes while Muse speaks, so it doesn't hear itself.",
        ["Lanza la rutina de pasos «{0}» y dime cómo fue."] = "Run the step routine \u201c{0}\u201d and tell me how it went.",
        ["Si la guardas, Muse podrá lanzarla por su nombre y este PC hará estos pasos seguidos, sin consultarle entre uno y otro. Léelos: es exactamente lo que se ejecutará."] = "If you save it, Muse will be able to run it by name and this PC will do these steps back to back, without consulting Muse in between. Read them: this is exactly what will run.",
        ["Ya tienes una rutina con ese nombre: sus pasos se cambian por estos."] = "You already have a routine with that name: its steps are replaced by these.",
        ["Ya tienes una rutina con ese nombre: estos pasos son para ella."] = "You already have a routine with that name: these steps are for it.",
        ["Una rutina no da ningún permiso: cada paso se permite, se pregunta o se niega igual que si Muse lo mandara suelto."] = "A routine grants no permission: each step is allowed, asked or refused just as if Muse sent it on its own.",
        ["Muse propone guardar una rutina de pasos"] = "Muse proposes saving a step routine",
        ["No guardar"] = "Don't save",
        ["La rutina no se guardó"] = "The routine was not saved",
        ["Además: {0}"] = "Also: {0}",
        ["Ejecutar este comando: {0}"] = "Run this command: {0}",
        ["En la carpeta {0}"] = "In the folder {0}",
        ["En la ventana «{0}», con el ratón y el teclado:"] = "In the window \u201c{0}\u201d, with the mouse and keyboard:",
        ["Leer el texto de la ventana «{0}» y dárselo a Muse"] = "Read the text of the window \u201c{0}\u201d and give it to Muse",
        ["Leer el texto de la ventana que esté delante y dárselo a Muse"] = "Read the text of whichever window is in front and give it to Muse",
        ["Dejar este texto en el portapapeles: {0}"] = "Leave this text on the clipboard: {0}",
        ["Pasos que hace el PC cuando Muse la lanza:"] = "Steps the PC does when Muse runs it:",
        ["Quitar sus pasos (queda como una rutina de texto)"] = "Remove its steps (it stays as a text routine)",
        ["Muse puede ver las rutinas de pasos que guardaste, lanzarlas por su nombre y proponerte una nueva, que solo se guarda si tú la aceptas. No da ningún permiso: cada paso se permite, se pregunta o se niega como siempre."] = "Muse can see the step routines you saved, run them by name and propose a new one, which is only saved if you accept it. It grants no permission: each step is allowed, asked or refused as always.",
        ["Lanzar tus rutinas de pasos"] = "Run your step routines",
        ["Puede lanzarse sola: si Muse deja un aviso con esta rutina, el PC hace sus pasos cuando salte, sin esperar a que nadie se lo pida."] = "May run by itself: if Muse leaves a notice with this routine, the PC does its steps when it fires, without waiting for anyone to ask.",
        ["Puede lanzarse sola cuando salte un aviso de Muse"] = "May run by itself when a notice from Muse fires",
        ["Muse puede dejar un aviso (cuando acabe una descarga, a una hora…) que lance esta rutina: el PC hará sus pasos sin nadie delante, puede que mientras trabajas. Cada paso sigue pasando por tus permisos, y mover el ratón o pausar a Muse la para. Como mucho 6 a la hora."] = "Muse can leave a notice (when a download ends, at a set time…) that runs this routine: the PC will do its steps with nobody watching, maybe while you work. Each step still goes through your permissions, and moving the mouse or pausing Muse stops it. At most 6 an hour.",
        ["Al saltar, el PC lanzará sola tu rutina «{0}», si la tienes marcada para eso en Rutinas."] = "When it fires, the PC will run your routine \u201c{0}\u201d by itself, if you marked it for that in Routines.",
        ["Ver tus rutinas de pasos"] = "See your step routines",
        ["Lanzar una rutina de pasos"] = "Run a step routine",
        ["Proponerte una rutina de pasos"] = "Propose a step routine to you",
        ["«{0}» · pasos: {1}"] = "\u201c{0}\u201d · steps: {1}",
        ["La rutina «{0}»"] = "The routine \u201c{0}\u201d",
    };
}
