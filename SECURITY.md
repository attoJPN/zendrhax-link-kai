# Security · Seguridad

[English](#english) · [Español](#español)

## English

Zendrhax Link lets an AI agent (Muse) use your PC. This page says, without
decoration, what each protection really does, what it does not do, and what a
security review found. It is a personal project: there is no security team, no
response-time promise and no bug bounty. Only the latest version gets fixes.

### Reporting a security problem

- **Something that fails, with nothing sensitive in it:** use the
  [bug form](https://github.com/rody8708/zendrhax-link/issues/new?template=bug.yml),
  or the **Report a problem** button in the app's Diagnostics page.
- **A vulnerability whose details should not be public yet:** open an
  [issue](https://github.com/rody8708/zendrhax-link/issues/new) that says only
  that you found a security problem, without the details. The author will
  answer there to agree on a private way to send them. There is no private
  reporting channel set up yet.

Please do not paste tokens, pairing files, conversations or anything personal
in an issue: issues are public.

### What each protection guarantees

Muse acts with your Windows user. The app decides what it hands to Muse; it
is not a sandbox around Muse, except where "isolated mode" says so below.

| Protection | Who enforces it | What it does not stop |
|---|---|---|
| A permission per action (off, ask, allow) | The app. Every request from Muse passes through it. | A command you allow can do anything your Windows user can. "Always allow" remembers the text of a command, not what a script does inside. |
| Pause | The app. The PC refuses everything until you resume; it hangs up any call or "Act only", does not let you open another, and holds timed routines. | What you write to Muse yourself still goes out. |
| Excluded apps and password managers | Exact for the app's own screen, mouse, keyboard and file tools. For commands and MCP calls, by reading their text. | A command that hides the name, a copy of the program under another name, or a screenshot taken by a command. |
| Closed folders | Exact for the file tools. For commands and MCP calls, by reading their text. | A command that builds the path in pieces or asks another program to open the file. |
| Isolated mode (off by default) | Windows. What the app launches for Muse (commands, terminals, MCP servers) runs at low integrity with a restricted token, and Windows denies it the closed folders, the app's own data and the data folders of excluded apps. | The mouse and keyboard; a screenshot taken by a command; programs that were already running (an editor with its own MCP server reads what that editor can read); system folders and the folder where a program is installed. |
| The brake for what cannot be undone | The app, by reading the text of the command. | A script that hides what it does. |
| The button brake | The app, by reading the name of the button. | A button with only an icon, a keyboard shortcut, or an Enter that sends a message. |
| Using other AIs (asks by default) | The app, by reading the command (and a script it names) and by the program of the window. Asked every time even if commands or the mouse are set to "allow"; it can be blocked. A task that names this app's folder or settings is always refused; when you are asked, one that names Zendrhax Link says so. | An AI under another name, a program that starts one inside, the AI built into an editor, or one open in the browser; a task about this app that does not name it, comes in pieces or sits in a file the command does not name. Once you allow it, what that AI does follows its own permissions, and it can reach what you closed to Muse. |
| Strict level of isolated mode (off by default; needs Windows 11 24H2 or later, fully updated) | Windows, through Microsoft Execution Containers. What the app launches for Muse runs inside a container that only reads the folders named to it: your Projects, their tools, Windows and installed programs. The rest of your profile and drives, the folders where excluded apps are installed, `localhost` and the home network are refused. | The mouse and keyboard; a screenshot taken by a command; programs that were already running; the environment variables. Where Windows lacks the container, normal isolated mode stays and the app says so. Microsoft's runner sends Microsoft diagnostic data on each run, and that cannot be turned off. |
| Hide my keys from commands (off by default) | The app. What it launches starts without the environment variables named or shaped like a key. | The Windows registry, where those variables also live (reading them from there is always asked, unless the command hides it); and, without isolated mode, the environment of your other programs. |
| Token and pairing keys encrypted | Windows (DPAPI), for your account. | A program running as you can ask Windows to decrypt them. |
| The seal on settings and routines | The app notices a change made outside it and asks you. | A program running as you can forge the seal. |
| Step routines (on by default) | The app. Muse can run one you saved and propose a new one; only you save it, after the app shows you every step. Each step goes through the same permission, question, pause and brakes as a command sent on its own. | It grants nothing, but it also checks nothing new: a step you allow without asking runs without asking inside a routine too. What a step's command really does is as visible as any command: its text. |
| A routine that runs by itself (off by default, per routine) | The app. A notice Muse left (`muse-watch … -Routine`) runs a step routine when it fires, only if you marked that routine "May run by itself"; the mark is inside the seal and Muse cannot set it. At most 6 an hour, one at a time, never while paused, and each step is still allowed, asked or refused as always. | Muse chooses *when*: it can leave a notice that fires soon, or often (up to the hourly cap). The PC then acts with nobody watching the conversation, possibly while you use it; a screen step stops if you move the mouse, a command step does not. Mark only routines whose steps are harmless at any moment. |
| Signed updates | The app checks an ECDSA signature made with the author's key before installing an update. | The first download: the installer has no Windows (Authenticode) signature, so SmartScreen warns. `installer/verify.ps1` checks the same signature by hand. |
| Secrets hidden in the Activity history | A text filter. | A secret in a shape it does not recognize. |
| The green border while Muse uses the screen | The app's own screen tools. | A script Muse starts with a command could use the screen without it. |
| Voice call (off by default) | The app. Only you start it, from the quick chat; Muse has no command that starts a call, extends it or reopens your microphone. It hangs up by itself after a minute of silence, at 30 minutes, when the app closes and when you unpair. | While it is on, this PC's microphone is sent to Muse, and what is said ends up written in your chat. The app's call bar is only in view with the quick chat; without it, what shows the open microphone is Windows' own indicator, and hanging up is in the tray menu. A spoken "yes" never approves a permission. With "See Muse talk" (on by default once calls are on), the call also brings Muse's video down and the sound and video go encrypted (SRTP) straight to Muse's media server, a network path apart from the usual one; no picture is sent from this PC, and the app does not save the video. |
| "Act only" mode (off by default, experimental) | The app. It is the voice call without playing Muse's voice; only you open it, from the quick chat or with its shortcut, and Muse has no command that opens it, extends it or reopens your microphone. It closes by itself after 10 minutes with nobody speaking, at 30 minutes, when the app closes and when you unpair. | While it is open, this PC's microphone is sent to Muse the whole time, also while Muse is working, and for longer than in a call: anything said near it reaches Muse and may be taken as a request. Muse still talks; the app only does not play it, and what it says is written in your chat. The open microphone is shown the whole time, in any call: by the quick chat's bar, by a small badge next to the desktop mascot or, when the mascot is not in view, by a pill next to the clock; the tray icon's tooltip and Windows' own indicator say it too. The badge and the pill do not depend on "Do not disturb": they always show. A spoken "yes" never approves a permission. |
| "No questions for a while" (off until you start it) | The app. For 15 minutes to 2 hours, what you have set to "ask" is not asked; what is off stays off, and administrator, power and MCP servers do not change. It lives only in memory: pausing Muse, closing the app or the time running out ends it, and what was started inside it does not carry on. Only you open it; Muse has no command to open or extend it. | While it lasts it is "allow": a web page or file with hidden instructions can steer Muse with nobody checking each step. It shows only on the Permissions page. |
| Reading documents (`file.doc`) | The app, with the same permission and the same closed doors as reading files. Word, Excel and PowerPoint files are read as data by the app (nothing in them runs, no Office); a PDF is drawn and read by Windows' own PDF and text-recognition components. | A flaw in Windows' PDF or recognition components would not be contained by the app. What the document says reaches Muse (Meta). |
| More than one Muse on the PC | The app. Each Muse has its own pairing and chat sign-in folder inside the app's folder, which is closed to Muse's file tools whichever one is in use; only you add, switch or remove one, from Settings, and Muse has no command for it. | Permissions, projects, routines and Activity are shared: what you open for one Muse is open for the other. A program running as you can change which Muse is used on the next start. |

Nothing here defends against a malicious program that already runs under your
Windows account: it can press "Allow" in the permission window, read the same
files and forge the seals.

### The December 2026 review

An internal review of the code at version 0.1.109. It was not an independent
professional audit. It found twelve problems, all in features that had not
been published yet. Ten were fixed before publishing:

1. If saving failed while a protection was being turned off, it could end up
   off. Now the previous state is kept.
2. A project could override an excluded app in the same folder, and a
   read-only project inside an editable one could be written. Now the
   exclusion wins and the nearest rule decides.
3. Windows could refuse to protect a folder and the app did not say so. Now
   the app names the folder and does not count it as closed.
4. The list used to undo the Windows marks could be lost. Now nothing is
   marked before it is written down, and nothing is removed from the list
   before it is undone.
5. A screen read in progress could be delivered after you withdrew the
   permission. Now it is discarded.
6. In isolated mode a command could start before the folders were closed.
   Now it waits.
7. A "closed" project could be as wide as your whole profile or a drive. Now
   it is not closed by Windows, and the app warns.
8. The paste preview showed text that the clipboard marked as private. Now it
   follows the same rule as reading.
9. A type mismatch could close the engine when reading the clipboard. Fixed.
10. A routine could be sent twice. Now it goes out by itself at most once a
    day, and when it is not known whether it arrived, the app says so and
    does not repeat it.

Two were only reduced:

11. Commands inherit your environment variables, which may hold keys. There is
    now a switch to hide the ones that look like keys, off by default. It is
    a brake, with the limits in the table.
12. The integrity of the settings depends on local files. Routines now carry a
    seal and a routine that appears from outside is not sent until you review
    it, but a program running as you can still forge it.

After that review, the tests on GitHub's machine found one more: the check
that tells Muse whether a file is outside its writable folders compared a
resolved path with an unresolved one, so a folder reached through a Windows
short name was treated as foreign. Fixed.

A second review, on 19 December 2026 (version 0.1.124), found nine more.
All nine are fixed, each with its test:

1. Unmuting the microphone could let out up to about 0.3 s captured while it
   was muted, if sending was lagging. The mute is now applied when the sound
   is captured, and what was waiting is dropped.
2. Setting mouse and keyboard to "Block" while an order was waiting for a
   button did not stop the next click. Now the order stops before its next
   step.
3. Isolated mode: when Windows refused to close a folder, the app warned but
   still launched commands. Now nothing is launched (commands, terminals, MCP
   servers) while a closed folder or an excluded app's data folder is not
   closed; the app says which one and retries by itself.
4. Pressing "mute sound" right after "mute microphone" could reopen the
   microphone. Each button now changes only its own switch.
5. The pause did not hang up a call, did not prevent "Act only" and did not
   hold routines. Now it does all three.
6. A permissions seal that could not be read was treated as missing, so the
   file was trusted. Now only what restricts Muse is kept from that file
   (closed folders, excluded apps, blocks); the rest goes back to the
   defaults, and you are told.
7. If the first routines seal could not be saved, timed routines still went
   out. Now none goes out by itself until it can be saved.
8. A routine save that failed halfway could replace the previous version and
   leave it marked as foreign. Now the previous one stays, and stays yours.
9. A late answer from an older send could change how the latest send of a
   routine was shown. Now only the latest send counts.

These were tested with stand-ins (a fake microphone, a fake desktop, Windows
errors that the tests make up, storage in memory), not with a real call, a
real folder that Windows refuses, or a disk that really fails.

A second check of those nine fixes, the same day (version 0.1.125), confirmed
them and found five more defects, three of them in the fixes themselves. All
five are fixed, each with its test:

1. Direct actions (ticking a box or pressing a button through accessibility)
   did not look at the permission again before acting. Now they do, like the
   other steps, and the pause stops them too.
2. Isolated mode: a read-only project inside a writable one needs its own
   mark, or it inherits "can be written". If Windows refused that mark, the
   app warned but still launched commands. Now nothing is launched until it
   is in place.
3. A routine held by the pause went out on resuming even if you had changed
   its hour or text meanwhile. Now what is held is the version that came due;
   a changed one waits for its own hour.
4. The routines file was written in place, so a write cut halfway could leave
   it unreadable. Now it is written aside, checked and swapped in at once,
   and the previous version is kept as a copy.
5. The app showed the microphone as muted as soon as you asked, before the
   engine confirmed it. Now it says "muting…" until the engine confirms that
   very request, and if no confirmation comes within three seconds it says
   the microphone is still open.

Tested the same way: with stand-ins, and the routines file in a temporary
folder. Not with a real call or a disk that really fails.

A third check, of version 0.1.126, confirmed those five and left two points
open, both in those same fixes. Both are fixed, each with its test:

1. When reopening the microphone, the app could still show it as muted when
   the engine might already have opened it: if the confirmation took more
   than three seconds, if you pressed open and mute one after the other, or
   if an old answer arrived late. Now, from the moment an "open" order goes
   out, the app does not show the microphone as muted until the engine
   answers that request or a later one. If it does not answer in time, the
   app says it is not known whether the microphone is open, asks the engine,
   and the next click mutes it. An answer older than one already received no
   longer changes what is shown.
2. If saving a routine failed twice in a row, the routine you had lost its
   seal and stopped going out by itself until a save worked. Now a repeated
   save keeps the seal of the version that is still in the file.

Tested with stand-ins and, for the microphone, in a copy of the app with a
simulated engine. Not with a real call.

A fourth check, of version 0.1.140, no longer reproduced those two and found
two more. Both are fixed, each with its test:

1. With approvals from the chat on, a "yes" or "no" to something else in the
   main chat could decide a request Muse had asked about in a side chat. Now,
   once the PC has seen the request's reference in a side chat, only that
   chat can answer it. What it left open in the main chat is closed by the
   fifth check, below.
2. Turning off "Run your step routines" did not stop a routine already
   running. Now the step under way finishes and no other runs, even if you
   turn it back on, whether Muse or the PC started it.

Both tested with stand-ins. The first was also seen once with a real Muse, on
the author's PC (2026-12-22, version 0.1.141): a "yes" in the main chat, while
a command waited in a side chat, did not approve that command.

A fifth check, of version 0.1.142, found that a "yes" could approve something
you were not answering. With approvals from the chat on, if Muse asked for a
permission in a side chat, then asked you something else (a longer summary, for
example) and you said "yes", the PC took it as the permission. Looking into it
we saw the main chat did the same, even when Muse had not asked for the
permission there. Version 0.1.142 checked this only when several requests were
waiting.

Now there is one rule for every chat: a "yes" or "no" only counts if the last
thing Muse said in that chat is the question, with its reference (like
ZL-47K9M) and no other. If Muse changed the subject, the request is forgotten
and Muse has to ask again. The tests build every short conversation (questions,
other subjects and answers, in one or several chats, with one or two requests,
and with cuts in what the PC hears) and compare the result with the rule
written separately.

A sixth check, of that fix before it was published, found one more way: a "yes"
that quoted an older message of Muse, from before the request, still approved
the request. Now, if your answer quotes a message, it only counts when the
quoted message is that very question. Quoting anything else, or something the
PC cannot recognise, approves nothing. The tests now include quotes too.

Trying it with a real Muse showed one more: the "Yes" button of an old question
can still be tapped, and it approved the new request that was waiting. Now a
button only counts if it belongs to that very question.

Each fix was tried on 2026-12-22, on the author's PC, with a real Muse,
changing the volume. In the main chat, a "yes" to another question,
a "yes" quoting another message and the button of an old question approved
nothing; the button of the right question and a "yes" quoting it did. In a side
chat, the quote of another message and the old button approved nothing either.
The cuts in what the PC hears were tested only with stand-ins for Muse.

What stays open: if Muse puts the permission and another question in the same
message, the PC cannot tell which one your "yes" answers. Muse is told not to,
which is an instruction, not a guarantee. If a message asks two things, answer
in other words or say "no".

### What has not been tested

- Isolated mode and "Hide my keys" with real personal folders, real excluded
  apps and real MCP servers. They were tested with test folders, test apps and
  a test key.
- The strict level of isolated mode beyond the author's PC (Windows 11 Home,
  build 26300): tested there with Microsoft's real container, in temporary
  folders. Not with real personal folders or excluded apps, not with real MCP
  servers, not with npm or pip installing packages, and not on another
  Windows version.
- Dictation, a complete screen snip, and the volume, brightness, sleep and
  shut-down controls on a real PC (simulated tests only).
- The voice call beyond the author's PC: one real call was made from the
  app's button (about two and a half minutes, with headphones) and two from a
  test script. Muting and unmuting the microphone was tested in another real
  call from the app: Muse did not hear what was said while muted. The tray's
  hang-up was tested only with a simulated call.
- "Act only" mode from the app: the silent call was made once for real, three
  minutes, from a test script (six requests; Muse acted on all of them and
  took a new request while working), and once from the installed app with
  its shortcut (one request). The app's button, bar, limits, and the
  microphone sign on the mascot and the pill were tested only with a
  simulated call, in a copy of the app.
- The live mascot ("See Muse talk") beyond one real 45-second video call from
  the app, on the author's PC, and another from a test script. Windows editions without the H.264 decoder (the
  N editions without the Media Feature Pack) are untested: there the call
  should stay with the animation.
- Step routines with a real Muse beyond one trial on the author's PC: Muse
  proposed a routine of 8 screen steps, the owner saved it and it ran in full
  in 8 seconds. Not tested with commands inside, with permission questions in
  the middle, nor Muse going on by hand after a step fails. Returning every
  reading was seen once with a real Muse (four readings came back whole);
  scrolling until a text shows up, and a routine run by itself from a notice,
  were tested only with stand-ins, not with a real Muse, a real list or a
  real notice. The rest was
  tested with a stand-in for Muse and for the screen, and the proposal window
  in a copy of the app with a simulated engine.
- That a long command goes on in the background and Muse waits for the message
  instead of running it again (`system.job`): seen twice with a real Muse. It did
  not repeat it and the message arrived; the first time it spent a turn waiting
  in a terminal, the second time none. Stopping one, from the app or by Muse, was
  tried only with stand-ins.
- Pairing on a clean PC and with Bluetooth adapters other than the author's.
- Muse looking at a picture or a PDF page on disk (`file.view`): seen once
  with a real Muse on the author's PC (one picture and one PDF page, under a
  second each, with "Read files" set to not ask); the rest, with made-up
  pictures and PDFs and a stand-in for Muse. Not tested: the permission
  window with a real Muse, HEIC photos, scanned PDFs of many pages, or other
  Windows versions. The file is decoded by Windows' own picture and PDF
  components, in a helper process that runs with the owner's rights, like a
  viewer the owner opens: a flaw in those components would not be contained
  by the app.
- "No questions for a while": tested with a stand-in for Muse and for the
  clock, and seen in a copy of the app with a simulated engine. Not with a
  real Muse. Up to 0.1.143, on the night the clocks go back, the app could say
  that Muse was asking again while the period was still open, and take away the
  button to end it; the period itself never lasted longer than chosen. Now the
  app shows what the engine says is left, and only the engine closes it.
- Python and .NET come inside the installer, so their security fixes reach you
  only with a new version of this app: updating Windows does not change them.
  Up to 0.1.143 they were several months behind. Now the versions are fixed in
  the repository, and the installer is not built with any others.
- Reading documents (`file.doc`): tested with made-up Word, Excel and
  PowerPoint files, with the templates Office ships, and with a generated PDF
  read by Windows' real text recognition. Not tested: a real Muse, large
  real-world workbooks, scanned PDFs of many pages, documents in right-to-left
  or vertical scripts.
- "Show to Muse": the Explorer entry was checked with a test registry key,
  and opening the app with a file was seen in a copy of the app (the file
  ended up attached in the quick chat and nothing was sent). Dropping a file
  onto the mascot by hand, clicking the real Explorer entry, and Windows 10
  were not tested.
- Answering a permission from a side chat: tested with stand-ins for Muse,
  and seen working once with a real Muse on the author's PC (2026-12-21):
  Muse wrote the reference 2 seconds after the command was held, the owner
  answered yes in that side chat and the command ran. Again on 2026-12-22 with
  version 0.1.141: a screenshot allowed in a side chat arrived in that chat,
  and after the "yes" to one command Muse asked for the next by itself, 3
  seconds later. It depends on Muse writing the reference the PC gives it: if
  Muse leaves it out, the answer is not read. Once the PC
  knows a question belongs to a side chat, another one can wait in a different
  chat. Seen once with a real Muse on 2026-12-22, with version
  0.1.142: a command waited in a side chat, the volume was allowed from the
  main chat, and the command kept waiting. Not tested with a real Muse:
  answering the side chat's question after that, a "yes" in a side chat since
  the latest fixes, a "no" in a side chat (in the main chat it worked), a
  picture that needs no permission asked from a side chat, two side chats
  talking at once, and a side chat on the phone app.
- More than one Muse: the list of Muses and their folders were tested with
  test folders. In a copy of the app with a simulated engine, the "add"
  window was opened and cancelled (nothing saved), and the app was started
  with a second Muse already chosen (the engine got that Muse's own folder).
  The button that saves and restarts was not pressed in that trial; renaming
  and removing were tested only as functions. **Pairing a second real Muse
  was never tested**, nor the chat sign-in of a second account.
- Windows 10 and ARM PCs.

## Español

Zendrhax Link deja que un agente de IA (Muse) use tu PC. Esta página dice, sin
adornos, qué hace de verdad cada protección, qué no hace y qué encontró una
revisión de seguridad. Es un proyecto personal: no hay equipo de seguridad, ni
plazo de respuesta prometido, ni recompensas. Solo se arregla la última versión.

### Avisar de un problema de seguridad

- **Algo que falla, sin nada delicado:** usa el
  [formulario de problemas](https://github.com/rody8708/zendrhax-link/issues/new?template=bug.yml)
  o el botón **Informar de un problema** de la página Diagnóstico de la app.
- **Una vulnerabilidad cuyos detalles no deberían ser públicos todavía:** abre
  una [incidencia](https://github.com/rody8708/zendrhax-link/issues/new) que
  diga solo que has encontrado un problema de seguridad, sin los detalles. El
  autor contestará ahí para acordar una vía privada. Aún no hay un canal
  privado preparado.

No pegues en una incidencia tokens, archivos de vinculación, conversaciones ni
nada personal: las incidencias son públicas.

### Qué garantiza cada protección

Muse actúa con tu usuario de Windows. La app decide qué le da a Muse; no es
una caja cerrada alrededor de Muse, salvo donde lo dice el «modo aislado».

| Protección | Quién la hace cumplir | Qué no impide |
|---|---|---|
| Un permiso por acción (apagado, preguntar, permitir) | La app. Toda petición de Muse pasa por ella. | Un comando que permites puede hacer lo mismo que tu usuario de Windows. «Permitir siempre» recuerda el texto del comando, no lo que un script hace por dentro. |
| Pausa | La app. El PC rechaza todo hasta que reanudes; cuelga la llamada o «Solo actuar» que hubiera, no deja abrir otra y retiene las rutinas con hora. | Lo que tú le escribas a Muse sigue saliendo. |
| Apps excluidas y gestores de contraseñas | Exacta en las herramientas de pantalla, ratón, teclado y archivos de la app. En comandos y llamadas MCP, leyendo su texto. | Un comando que esconda el nombre, una copia del programa con otro nombre o una foto de pantalla hecha por un comando. |
| Carpetas cerradas | Exacta en las herramientas de archivos. En comandos y llamadas MCP, leyendo su texto. | Un comando que arme la ruta a trozos o le pida a otro programa que abra el archivo. |
| Modo aislado (apagado de fábrica) | Windows. Lo que la app lanza para Muse (comandos, terminales, servidores MCP) corre con integridad baja y un token restringido, y Windows le niega las carpetas cerradas, los datos de la app y las carpetas de datos de las apps excluidas. | El ratón y el teclado; una foto de pantalla hecha por un comando; los programas que ya estaban abiertos (un editor con su propio servidor MCP lee lo que ese editor pueda leer); las carpetas del sistema y la carpeta donde está instalado un programa. |
| El freno de lo que no tiene vuelta atrás | La app, leyendo el texto del comando. | Un script que esconda lo que hace. |
| El freno de los botones | La app, leyendo el nombre del botón. | Un botón con solo un icono, un atajo de teclado o un Intro que envía un mensaje. |
| Usar otras IA (de fábrica pregunta) | La app, leyendo el comando (y el script que nombre) y por el programa de la ventana. Se pregunta cada vez aunque los comandos o el ratón estén en «sin preguntar»; se puede bloquear. Un encargo que nombre la carpeta o los ajustes de esta app se rechaza siempre; cuando se te pregunta, uno que nombre Zendrhax Link lleva un aviso. | Una IA con otro nombre, un programa que lance una por dentro, la integrada en un editor o una abierta en el navegador; un encargo sobre esta app que no la nombre, que vaya a trozos o que esté en un archivo que el comando no nombra. Si lo permites, lo que haga esa IA lo deciden sus permisos, y puede llegar a lo que a Muse le cerraste. |
| Nivel estricto del modo aislado (apagado de fábrica; pide Windows 11 24H2 o posterior con las actualizaciones al día) | Windows, con Microsoft Execution Containers. Lo que la app lanza para Muse corre dentro de un contenedor que solo lee las carpetas que se le nombran: tus Proyectos, sus herramientas, Windows y los programas instalados. El resto de tu perfil y de tus discos, las carpetas donde están instaladas las apps excluidas, `localhost` y la red de casa quedan negados. | El ratón y el teclado; una foto de pantalla hecha por un comando; los programas que ya estaban abiertos; las variables de entorno. Donde Windows no tiene el contenedor sigue el modo aislado normal y la app lo avisa. El ejecutor de Microsoft envía a Microsoft datos de diagnóstico de cada ejecución, y eso no se puede apagar. |
| Ocultar mis claves a los comandos (apagado de fábrica) | La app. Lo que lanza nace sin las variables de entorno con nombre o forma de clave. | El registro de Windows, donde esas variables también están (leerlas de ahí se pregunta siempre, salvo que el comando lo esconda); y, sin modo aislado, el entorno de tus otros programas. |
| Token y claves de vinculación cifrados | Windows (DPAPI), para tu cuenta. | Un programa que corra como tú puede pedirle a Windows que los descifre. |
| El sello de los ajustes y las rutinas | La app nota un cambio hecho por fuera y te pregunta. | Un programa que corra como tú puede falsificar el sello. |
| Rutinas de pasos (encendido de fábrica) | La app. Muse puede lanzar una que guardaste y proponer una nueva; solo la guardas tú, después de que la app te enseñe cada paso. Cada paso pasa por el mismo permiso, pregunta, pausa y frenos que un comando suelto. | No da nada, pero tampoco comprueba nada nuevo: un paso que permites sin preguntar corre sin preguntar también dentro de una rutina. Lo que hace de verdad el comando de un paso se ve igual que en cualquier comando: por su texto. |
| Una rutina que se lanza sola (apagado de fábrica, por rutina) | La app. Un aviso que dejó Muse (`muse-watch … -Routine`) lanza una rutina de pasos al saltar, solo si marcaste esa rutina como «Puede lanzarse sola»; la marca va dentro del sello y Muse no puede ponerla. Como mucho 6 a la hora, una a la vez, nunca en pausa, y cada paso se permite, se pregunta o se niega como siempre. | El *cuándo* lo elige Muse: puede dejar un aviso que salte pronto, o a menudo (hasta el tope por hora). El PC actúa entonces sin nadie mirando la conversación, quizá mientras lo usas; un paso de pantalla se para si mueves el ratón, un paso de comando no. Marca solo rutinas cuyos pasos no hagan daño en ningún momento. |
| Actualizaciones firmadas | La app comprueba una firma ECDSA hecha con la clave del autor antes de instalar una actualización. | La primera descarga: el instalador no lleva firma de Windows (Authenticode), así que SmartScreen avisa. `installer/verify.ps1` comprueba la misma firma a mano. |
| Secretos ocultos en el historial de Actividad | Un filtro de texto. | Un secreto con una forma que no reconoce. |
| El borde verde mientras Muse usa la pantalla | Las herramientas de pantalla de la app. | Un script que Muse lance con un comando podría usar la pantalla sin él. |
| Llamada de voz (apagada de fábrica) | La app. Solo la empiezas tú, desde el chat rápido; Muse no tiene ningún comando que empiece una llamada, la alargue o vuelva a abrir tu micrófono. Se cuelga sola tras un minuto de silencio, a los 30 minutos, al cerrar la app y al desvincular. | Mientras dura, el micrófono de este PC se envía a Muse, y lo que se dice acaba escrito en tu chat. La barra de la llamada solo se ve con el chat rápido; sin él, lo que enseña el micrófono abierto es el indicador de Windows, y colgar está en el menú del icono junto al reloj. Un «sí» dicho de viva voz nunca aprueba un permiso. Con «Ver a Muse hablar» (encendido de fábrica una vez encendidas las llamadas), la llamada baja además el vídeo de Muse, y el sonido y el vídeo van cifrados (SRTP) directos al servidor de medios de Muse, un camino de red aparte del de siempre; de este PC no sale ninguna imagen, y la app no guarda el vídeo. |
| Modo «Solo actuar» (apagado de fábrica, de prueba) | La app. Es la llamada de voz sin reproducir la voz de Muse; solo lo abres tú, desde el chat rápido o con su atajo, y Muse no tiene ningún comando que lo abra, lo alargue o vuelva a abrir tu micrófono. Se cierra solo tras 10 minutos sin que nadie hable, a los 30 minutos, al cerrar la app y al desvincular. | Mientras está abierto, el micrófono de este PC se envía a Muse todo el rato, también mientras Muse trabaja, y durante más tiempo que en una llamada: lo que se diga cerca le llega y puede tomarlo como un encargo. Muse sigue hablando; la app solo no lo reproduce, y lo que dice queda escrito en tu chat. El micrófono abierto se enseña todo el rato, en cualquier llamada: en la barra del chat rápido, en una insignia pequeña pegada a la mascota del escritorio o, si la mascota no está a la vista, en una pastilla junto al reloj; también lo dicen el texto del icono junto al reloj y el indicador de Windows. La insignia y la pastilla no dependen de «No molestar»: salen siempre. Un «sí» dicho de viva voz nunca aprueba un permiso. |
| «Sin preguntar durante un rato» (apagado hasta que lo empiezas) | La app. Durante 15 minutos a 2 horas, lo que tienes en «preguntar» no se pregunta; lo apagado sigue apagado, y administrador, apagar el PC y los servidores MCP no cambian. Vive solo en memoria: pausar a Muse, cerrar la app o que pase el tiempo lo acaba, y lo que empezó dentro no sigue. Solo lo abres tú; Muse no tiene ninguna orden para abrirlo ni alargarlo. | Mientras dura es «permitir»: una web o un archivo con instrucciones escondidas puede torcer a Muse sin que nadie revise cada paso. Solo se ve en la página Permisos. |
| Leer documentos (`file.doc`) | La app, con el mismo permiso y las mismas puertas cerradas que leer archivos. Word, Excel y PowerPoint los lee la app como datos (nada de dentro se ejecuta, sin Office); un PDF lo dibujan y lo leen los componentes de PDF y de reconocimiento de texto de Windows. | Un fallo de esos componentes de Windows no lo contendría la app. Lo que dice el documento le llega a Muse (Meta). |
| Más de un Muse en el PC | La app. Cada Muse tiene su carpeta de vinculación y de inicio de sesión del chat dentro de la carpeta de la app, cerrada a las herramientas de archivos de Muse se use el que se use; solo tú añades, cambias o quitas uno, desde Configuración, y Muse no tiene ninguna orden para ello. | Los permisos, los proyectos, las rutinas y la Actividad se comparten: lo que abres para un Muse está abierto para el otro. Un programa que corra como tú puede cambiar qué Muse se usa al abrir la app. |

Nada de esto defiende de un programa malicioso que ya corra con tu cuenta de
Windows: puede pulsar «Permitir» en la ventana de permiso, leer los mismos
archivos y falsificar los sellos.

### La revisión de diciembre de 2026

Una revisión interna del código en la versión 0.1.109. No fue una auditoría
profesional independiente. Encontró doce problemas, todos en funciones que aún
no se habían publicado. Diez se arreglaron antes de publicar:

1. Si fallaba el guardado al apagar una protección, podía quedar apagada.
   Ahora se conserva el estado anterior.
2. Un proyecto podía ganar a una app excluida en la misma carpeta, y un
   proyecto de solo lectura dentro de otro editable se podía escribir. Ahora
   gana la exclusión y manda la regla más cercana.
3. Windows podía negarse a proteger una carpeta sin que la app lo dijera.
   Ahora la app la nombra y no la cuenta como cerrada.
4. La lista para deshacer las marcas de Windows se podía perder. Ahora no se
   marca nada sin apuntarlo antes, ni se borra de la lista sin haberlo
   deshecho.
5. Una lectura de pantalla en curso se podía entregar después de quitar el
   permiso. Ahora se descarta.
6. En modo aislado, un comando podía salir antes de que las carpetas
   estuvieran cerradas. Ahora espera.
7. Un proyecto «cerrado» podía ser tan amplio como todo tu perfil o un disco.
   Ahora Windows no lo cierra, y la app avisa.
8. La vista previa de pegar enseñaba texto que el portapapeles marcaba como
   privado. Ahora sigue la misma regla que la lectura.
9. Un fallo de tipos podía cerrar el motor al leer el portapapeles. Arreglado.
10. Una rutina se podía mandar dos veces. Ahora sale sola como mucho una vez
    al día y, si no se sabe si llegó, la app lo dice y no la repite.

Dos solo se redujeron:

11. Los comandos heredan tus variables de entorno, que pueden llevar claves.
    Ahora hay un interruptor para ocultar las que parecen claves, apagado de
    fábrica. Es un freno, con los límites de la tabla.
12. La integridad de los ajustes depende de archivos locales. Las rutinas
    llevan ahora un sello y la que aparece por fuera no se manda hasta que la
    revises, pero un programa que corra como tú aún puede falsificarlo.

Después de esa revisión, las pruebas en la máquina de GitHub encontraron uno
más: la comprobación que le dice a Muse si un archivo queda fuera de sus
carpetas de escritura comparaba una ruta resuelta con otra sin resolver, así
que una carpeta alcanzada por su nombre corto de Windows se daba por ajena.
Arreglado.

Una segunda revisión, el 19 de diciembre de 2026 (versión 0.1.124), encontró
nueve más. Los nueve están arreglados, cada uno con su prueba:

1. Al quitar el silencio del micrófono podían salir hasta unos 0,3 s captados
   mientras estaba silenciado, si el envío iba retrasado. Ahora el silencio se
   aplica al captar el sonido, y lo que estaba esperando se tira.
2. Poner el ratón y el teclado en «Bloquear» mientras una orden esperaba un
   botón no paraba el clic siguiente. Ahora la orden se corta antes del paso
   siguiente.
3. Modo aislado: cuando Windows rechazaba cerrar una carpeta, la app avisaba
   pero seguía lanzando comandos. Ahora no se lanza nada (comandos,
   terminales, servidores MCP) mientras una carpeta cerrada o la carpeta de
   datos de una app excluida no esté cerrada; la app dice cuál y lo
   reintenta sola.
4. Pulsar «silenciar sonido» justo después de «silenciar micrófono» podía
   reabrir el micrófono. Ahora cada botón cambia solo su interruptor.
5. La pausa no colgaba la llamada, no impedía «Solo actuar» y no retenía las
   rutinas. Ahora hace las tres cosas.
6. Un sello de permisos que no se dejaba leer se trataba como si faltara, y
   el archivo se daba por bueno. Ahora de ese archivo solo se conserva lo que
   le deja a Muse menos (carpetas cerradas, apps excluidas, bloqueos); lo
   demás vuelve a lo de fábrica, y se te avisa.
7. Si el primer sello de las rutinas no se podía guardar, las rutinas con
   hora salían igual. Ahora ninguna sale sola hasta que se pueda guardar.
8. Un guardado de rutina que fallaba a medias podía sustituir la versión
   anterior y dejarla marcada como ajena. Ahora la anterior se queda, y sigue
   siendo tuya.
9. Una respuesta tardía de un envío anterior podía cambiar cómo se veía el
   último envío de una rutina. Ahora solo cuenta el último.

Se probaron con dobles (un micrófono de mentira, un escritorio de mentira,
errores de Windows inventados por las pruebas, almacenamiento en memoria), no
con una llamada real, una carpeta real que Windows rechace ni un disco que
falle de verdad.

Una segunda comprobación de esos nueve arreglos, el mismo día (versión
0.1.125), los confirmó y encontró cinco fallos más, tres de ellos en los
propios arreglos. Los cinco están arreglados, cada uno con su prueba:

1. Las acciones directas (marcar una casilla o pulsar un botón por
   accesibilidad) no volvían a mirar el permiso antes de actuar. Ahora sí,
   como los demás pasos, y la pausa también las corta.
2. Modo aislado: un proyecto de solo lectura dentro de uno con escritura
   necesita su propia marca, o hereda el «se puede escribir». Si Windows
   rechazaba esa marca, la app avisaba pero seguía lanzando comandos. Ahora no
   se lanza nada hasta que esté puesta.
3. Una rutina retenida por la pausa salía al reanudar aunque le hubieras
   cambiado la hora o el texto entre medias. Ahora lo retenido es la versión a
   la que le tocó; una cambiada espera a su propia hora.
4. El archivo de las rutinas se escribía en su sitio, así que una escritura
   cortada a medias podía dejarlo ilegible. Ahora se escribe aparte, se
   comprueba y se cambia de una vez, y la versión anterior queda de copia.
5. La app enseñaba el micrófono silenciado en cuanto lo pedías, antes de que
   el motor lo confirmara. Ahora dice «silenciando…» hasta que el motor
   confirma esa misma petición, y si la confirmación no llega en tres
   segundos dice que el micrófono sigue abierto.

Probados igual: con dobles, y el archivo de rutinas en una carpeta temporal.
No con una llamada real ni con un disco que falle de verdad.

Una tercera comprobación, de la versión 0.1.126, confirmó esos cinco y dejó
dos puntos abiertos, los dos en esos mismos arreglos. Están arreglados, cada
uno con su prueba:

1. Al reabrir el micrófono, la app podía seguir enseñándolo silenciado cuando
   el motor quizá ya lo había abierto: si la confirmación tardaba más de tres
   segundos, si pulsabas abrir y silenciar seguidos, o si una respuesta vieja
   llegaba tarde. Ahora, desde que sale un «ábrelo», la app no enseña el
   micrófono como silenciado hasta que el motor contesta a esa petición o a
   una posterior. Si no contesta a tiempo, la app dice que no se sabe si el
   micrófono está abierto, se lo pregunta al motor, y el siguiente clic lo
   silencia. Una respuesta más vieja que otra ya recibida no cambia lo que se
   enseña.
2. Si el guardado de una rutina fallaba dos veces seguidas, la rutina que
   tenías perdía su sello y dejaba de salir sola hasta que un guardado
   funcionara. Ahora un guardado repetido conserva el sello de la versión que
   sigue en el archivo.

Probados con dobles y, el del micrófono, en una copia de la app con un motor
simulado. No con una llamada real.

Una cuarta comprobación, de la versión 0.1.140, ya no reprodujo esos dos y
encontró otros dos. Están arreglados, cada uno con su prueba:

1. Con los permisos por chat encendidos, un «sí» o un «no» a otra cosa en el
   chat principal podía decidir algo que Muse había preguntado en un chat
   lateral. Ahora, en cuanto el PC ha visto la referencia de la petición en un
   chat lateral, solo ese chat puede contestarla. Lo que dejaba abierto en el
   principal lo cierra la quinta comprobación, más abajo.
2. Apagar «Lanzar tus rutinas de pasos» no paraba una rutina que ya estaba en
   marcha. Ahora acaba el paso en curso y no se hace ninguno más, aunque la
   vuelvas a encender, la lanzara Muse o el PC.

Los dos, probados con dobles. El primero se vio además una vez con un Muse de
verdad, en el PC del autor (2026-12-22, versión 0.1.141): un «sí» en el
principal, con una orden esperando en un chat lateral, no aprobó esa orden.

Una quinta comprobación, de la versión 0.1.142, encontró que un «sí» podía
aprobar algo a lo que no estabas contestando. Con los permisos por chat
encendidos, si Muse pedía un permiso en un chat lateral, luego te preguntaba
otra cosa (un resumen más largo, por ejemplo) y decías «sí», el PC lo tomaba
como el permiso. Al mirarlo vimos que el chat principal hacía lo mismo, incluso
si Muse no había pedido allí el permiso. La 0.1.142 solo miraba esto cuando
esperaban varias peticiones.

Ahora hay una sola regla para todos los chats: un «sí» o un «no» solo cuenta si
lo último que Muse dijo en ese chat es la pregunta, con su referencia (como
ZL-47K9M) y ninguna otra. Si Muse cambió de tema, la petición se olvida y tiene
que volver a preguntar. Las pruebas forman todas las conversaciones cortas
posibles (preguntas, otros temas y respuestas, en uno o varios chats, con una o
dos peticiones, y con cortes en lo que el PC oye) y comparan el resultado con la
regla escrita aparte.

Una sexta comprobación, de ese arreglo antes de publicarlo, encontró otra vía:
un «sí» que citaba un mensaje antiguo de Muse, anterior a la petición, todavía
la aprobaba. Ahora, si tu respuesta cita un mensaje, solo cuenta cuando el
mensaje citado es justo esa pregunta. Citar cualquier otro, o algo que el PC no
reconoce, no aprueba nada. Las pruebas ya incluyen también las citas.

Al probarlo con un Muse de verdad salió otra: el botón «Sí» de una pregunta
vieja se puede seguir pulsando, y aprobó la petición nueva que esperaba. Ahora
un botón solo cuenta si es de justo esa pregunta.

Cada arreglo se probó el 2026-12-22, en el PC del autor, con un Muse de verdad,
cambiando el volumen. En el chat principal, un «sí» a otra
pregunta, un «sí» que citaba otro mensaje y el botón de una pregunta vieja no
aprobaron nada; el botón de la pregunta correcta y un «sí» que la citaba, sí. En
un chat lateral, citar otro mensaje y el botón viejo tampoco aprobaron nada. Los
cortes en lo que el PC oye se probaron solo con dobles de Muse.

Lo que sigue abierto: si Muse junta en un mismo mensaje el permiso y otra
pregunta, el PC no puede saber a cuál responde tu «sí». Se le pide que no lo
haga, y eso es una instrucción, no una garantía. Si un mensaje pregunta dos
cosas, contesta con otras palabras o di «no».

### Lo que no está probado

- El modo aislado y «Ocultar mis claves» con carpetas personales reales, apps
  excluidas reales y servidores MCP reales. Se probaron con carpetas, apps y
  una clave de prueba.
- El nivel estricto del modo aislado fuera del PC del autor (Windows 11 Home,
  compilación 26300): ahí se probó con el contenedor real de Microsoft, en
  carpetas temporales. No con carpetas personales ni apps excluidas reales, ni
  con servidores MCP reales, ni con npm o pip instalando paquetes, ni en otra
  versión de Windows.
- El dictado, un recorte de pantalla completo y los mandos de volumen, brillo,
  suspender y apagar en un PC de verdad (solo pruebas simuladas).
- La llamada de voz fuera del PC del autor: se hizo una llamada real desde el
  botón de la app (unos dos minutos y medio, con auriculares) y dos desde un
  guion de prueba. Silenciar y abrir el micrófono se probó en otra llamada
  real desde la app: Muse no oyó lo dicho en silencio. Colgar desde la
  bandeja se probó solo con una llamada simulada.
- El modo «Solo actuar» desde la app: la llamada callada se hizo una vez de
  verdad, tres minutos, desde un guion de prueba (seis encargos; Muse hizo
  todos y aceptó uno nuevo mientras trabajaba), y una vez desde la app
  instalada con su atajo (un encargo). El botón, la barra, los plazos y la
  señal del micrófono en la mascota y en la pastilla se probaron solo con una
  llamada simulada, en una copia de la app.
- La mascota en directo («Ver a Muse hablar») más allá de una videollamada
  real de 45 segundos desde la app, en el PC del autor, y otra desde un guion
  de prueba. Las ediciones
  de Windows sin decodificador H.264 (las N sin el Media Feature Pack) están
  sin probar: ahí la llamada debería quedarse con la animación.
- Las rutinas de pasos con un Muse de verdad, más allá de una prueba en el PC
  del autor: Muse propuso una rutina de 8 pasos de pantalla, el dueño la
  guardó y corrió entera en 8 segundos. No se ha probado con comandos dentro,
  con preguntas de permiso en medio, ni que Muse siga a mano cuando un paso
  falla. Que vuelvan todas las lecturas se vio una vez con un Muse de verdad
  (cuatro lecturas, enteras); desplazar hasta que aparezca un texto, y una
  rutina lanzada sola por un aviso, se probaron solo con dobles, no con un
  Muse, una lista ni un aviso de verdad. El resto se probó con un doble de Muse y de la pantalla, y la ventana
  de la propuesta en una copia de la app con un motor simulado.
- Que un comando largo siga en segundo plano y Muse espere el aviso en vez de
  repetirlo (`system.job`): visto dos veces con un Muse de verdad. No lo repitió y
  el aviso llegó; la primera gastó un turno esperando en una terminal y la segunda,
  ninguno. Pararlo, desde la app o por orden de Muse, se probó solo con dobles.
- La vinculación en un PC limpio y con adaptadores Bluetooth distintos del del
  autor.
- Que Muse mire una imagen o una página de PDF del disco (`file.view`):
  visto una vez con un Muse de verdad en el PC del autor (una imagen y una
  página de PDF, menos de un segundo cada una, con «Leer archivos» sin
  preguntar); lo demás, con imágenes y PDF inventados y un doble de Muse. Sin
  probar: la ventana de permiso con un Muse de verdad, fotos HEIC, PDF
  escaneados de muchas páginas y otras versiones de Windows. El archivo lo abren los
  componentes de imagen y de PDF del propio Windows, en un proceso auxiliar
  con los permisos del dueño, como un visor que abre el dueño: un fallo de
  esos componentes no lo contendría la app.
- «Sin preguntar durante un rato»: probado con un doble de Muse y del
  reloj, y visto en una copia de la app con un motor simulado. Con un Muse
  de verdad, no. Hasta la 0.1.143, en la madrugada en que se atrasa el reloj la
  app podía decir que ya se preguntaba con el rato todavía abierto, y quitar el
  botón para acabarlo; el rato nunca duró más de lo elegido. Ahora la app
  enseña lo que el motor dice que queda, y solo el motor lo cierra.
- Python y .NET van dentro del instalador, así que sus arreglos de seguridad te
  llegan solo con una versión nueva de esta app: actualizar Windows no los
  cambia. Hasta la 0.1.143 llevaban varios meses de retraso. Ahora las versiones
  están fijadas en el repositorio, y el instalador no se genera con otras.
- Leer documentos (`file.doc`): probado con Word, Excel y PowerPoint
  inventados, con las plantillas que trae Office y con un PDF generado que
  lee el reconocimiento de texto de Windows de verdad. Sin probar: un Muse de
  verdad, libros de Excel grandes de uso real, PDF escaneados de muchas
  páginas y documentos en escrituras de derecha a izquierda o verticales.
- «Enseñar a Muse»: la entrada del Explorador se comprobó con una clave de
  registro de prueba, y abrir la app con un archivo se vio en una copia de la
  app (el archivo quedó adjunto en el chat rápido y no se mandó nada). Soltar
  un archivo sobre la mascota a mano, pulsar la entrada de verdad en el
  Explorador y Windows 10, sin probar.
- Responder a un permiso desde un chat lateral: probado con dobles de Muse,
  y visto funcionar una vez con un Muse de verdad en el PC del autor
  (2026-12-21): Muse escribió la referencia 2 segundos después de quedar la
  orden en espera, el dueño contestó que sí en ese chat lateral y la orden se
  ejecutó. Otra vez el 2026-12-22, con la 0.1.141: una captura permitida en un
  chat lateral llegó a ese chat, y tras el «sí» a un comando Muse pidió el
  siguiente él solo, a los 3 segundos. Depende de que Muse escriba la
  referencia que el PC le da: si no la pone, la respuesta
  no se lee. Cuando el PC ya sabe que una pregunta es de un chat lateral, otra
  puede esperar en un chat distinto. Visto una vez con un Muse de
  verdad el 2026-12-22, con la 0.1.142: una orden esperaba en un chat lateral,
  el volumen se permitió desde el principal y la orden siguió esperando. Sin
  probar con un Muse de verdad: contestar después la del chat lateral, un «sí»
  en un chat lateral desde los últimos arreglos, un «no» en un chat lateral (en
  el principal funcionó), una foto sin permiso pedida desde un chat lateral, dos
  chats laterales hablando a la vez y un chat lateral desde la app del móvil.
- Más de un Muse: la lista de Muses y sus carpetas se probaron con carpetas
  de prueba. En una copia de la app con un motor simulado se abrió y se
  canceló la ventana de «añadir» (sin guardar nada) y se arrancó la app con
  un segundo Muse ya elegido (el motor recibió la carpeta de ese Muse). El
  botón que guarda y reinicia no se pulsó en esa prueba; renombrar y quitar
  se probaron solo como funciones. **Vincular un segundo Muse de verdad no
  se ha probado nunca**, ni el inicio de sesión del chat de una segunda
  cuenta.
- Windows 10 y los PC con ARM.
