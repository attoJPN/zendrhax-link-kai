# Zendrhax Link

**English** · [Español](README.es.md)

[![Tests](https://github.com/rody8708/zendrhax-link/actions/workflows/pruebas.yml/badge.svg?branch=main)](https://github.com/rody8708/zendrhax-link/actions/workflows/pruebas.yml)

> Community app for Muse. It is not made, endorsed or maintained by Meta.

Zendrhax Link turns your Windows PC into a device for [Muse](https://muse.ai).
You talk to Muse as usual, from your phone or from the app, and Muse works on
your PC. You decide what it may do (block, ask or allow each kind of action), and
everything it does is logged.

It does not replace Muse: Muse is still the agent. This app only gives it the
tools of your PC.

![Home page: the connection, the latest things Muse did and the permissions in use](media/screenshots/12-home.png)

**[Download the latest installer](https://github.com/rody8708/zendrhax-link/releases/latest)** ·
[Download the demo video (1 min 20 s, 6 MB, Spanish captions, earlier design)](https://github.com/rody8708/zendrhax-link/raw/main/media/zendrhax-link-demo.mp4)

## What Muse can do on your PC

- Run commands and keep terminals open between messages, as administrator too
  if you turn that on. One that takes over a minute and a half (a build, an
  install) goes on by itself: Muse does not sit waiting or run it again, and
  your PC messages it in the chat when it ends. Meanwhile it can see how it is
  going or stop it.
- Read, search, create and edit files like a coding agent, with a backup of
  each file before it changes it. In Activity you see what changed and undo
  it yourself with one click.
- Look at a picture you have on disk, or at one page of a PDF: a photo, a
  scan, a design, a chart. It goes with the same permission as reading files,
  and you see the picture Muse receives in your chat too.
- Read what a Word, Excel, PowerPoint or PDF file says, without Office
  installed: the text, the sheets with their cells, the slides with their
  notes. It goes with the same permission as reading files. For PDFs the text
  comes from Windows' own recognition looking at each page: it can get a
  digit or the order of columns wrong.
- See the screen, as a picture or as text, and use the mouse and keyboard.
- Read visible text with local Windows OCR. Muse receives the recognized text.
- Know what moves in a game or a drawn page: which way and how fast, in words
  and without sending pictures. It does not know what the moving thing is, and
  it takes seconds to act: it is not for games that need fast reactions.
- Operate supported controls in the background without moving the pointer.
- Do a predictable sequence in one go (a "Save as", an installer): Muse sends
  all the steps at once and the PC waits for each button to show up and
  presses it by its name, without asking Muse between steps. If something
  does not show up in time, or what Muse said would be a bad sign appears, it
  stops there. It only saves time on what is predictable: deciding is still
  up to Muse, and each of its decisions takes seconds.
- Read a whole page or conversation, without pictures, and wait until the
  other side finishes answering.
- Point at something on the screen: ask where a button is and it draws a
  frame around it. It clicks nothing.
- Know your work folders (Projects), so you do not have to paste paths in the
  chat, with different permissions in each one if you want.
- Hear from the PC: a job that finished, a reminder, a full disk, a program
  that keeps crashing, a finished download.
- Keep the PC awake while it works, and check whether you are at the PC
  before interrupting you.
- Read what you copied and leave you a text ready to paste (clipboard).
- Change the volume and brightness, lock the session and, if you turn it on,
  sleep, restart or shut down the PC, also at a set time. Shutting down and
  restarting always ask.
- Place, minimize, maximize or close windows by name, without clicking
  around. Closing is a request: the program may ask whether to save.

## Talk to Muse without opening the app

Your Muse's mascot can live loose on the desktop (turn it on in Settings). One
click opens a **quick chat**, which is also in the tray icon's menu:

- The reply arrives right there, with the pictures Muse creates or sends. Its
  suggested replies show up as buttons.
- You can send one picture per message and up to five files, with the clip
  button, by pasting or by dragging. Details such as where a picture was taken
  are removed from it; for other files Muse gets the path, and reads them on
  your PC if it has permission.
- **Show it a file without typing:** drop it onto the mascot, or turn on in
  Settings the "Show to Muse" entry of File Explorer's right-click menu (on
  Windows 11 it appears under "Show more options"). The file is attached in
  the quick chat; nothing is sent until you send it.
- Links are not visited by themselves: the preview shows when you ask for it.
- When Muse writes to you, the mascot says it in a comic-style bubble that goes
  away by itself. Click it to reply.
- What you write to Muse elsewhere (your phone, the app's chat) shows here
  too, so the conversation is never left half-told.
- Everything also stays in your usual chat. A "yes" typed there does not approve
  permissions: those are asked in the app's window.

With the keyboard, from any program (you choose them in Settings):

- **Open the quick chat**: Ctrl + Alt + M out of the box. Again, it closes.
- **Snip the screen**: opens the Windows screen snip and leaves the picture in
  the quick chat, ready for your question. Off by default. The picture also
  stays in the clipboard, as with any snip.
- **Dictate with your voice**: opens the quick chat with Windows voice typing
  (Win + H). Off by default. Your voice is recognized by Windows through
  Microsoft's service, according to your settings; the app does not record or
  send audio.
- **Open or close "Act only"**: off by default, like the mode (below).

Snip and dictation are also in the quick chat's clip button.

### Voice call

A phone button in the quick chat to talk with Muse live. It is **off** by
default; turn it on in Settings.

- While it lasts, **this PC's microphone is sent to Muse** and its voice
  plays on your speakers. The app does not record or keep the sound.
- What you say and what Muse answers are written in your chat (Muse
  transcribes them), and show in the quick chat.
- Muse can use the PC while you talk, with the same permissions as always. A
  spoken "yes" does not approve permissions: those come up in the app's
  window.
- The call bar says how it is going (listening, speaking, working) and has
  three buttons: mute your microphone, stop hearing Muse, and hang up. You
  can also hang up from the menu of the icon next to the clock.
- **See Muse talk** (on by default, turn it off in Settings): if the mascot
  is on, during the call it shows live the video Muse sends, really moving
  its mouth, instead of an animation. The video only comes down: no picture
  leaves your PC, neither camera nor screen. The app draws it and discards
  it; it is not saved. It uses about 1 Mbit/s, and in that mode the sound
  and the video travel encrypted (SRTP) straight to Muse's media server,
  not over the usual connection. If the video does not start, the call goes
  on with voice only.
- It hangs up by itself after a minute with nobody speaking, at 30 minutes,
  when the app closes or when you unpair. Only you start it: Muse cannot
  call, extend the call or reopen your microphone.
- With speakers, the microphone closes while Muse speaks, so it does not
  hear itself; that is why you cannot interrupt. With "I use headphones" it
  stays open.
- With "See Muse talk" off, or if the video does not arrive, the mascot plays
  your Muse's call animation, which is a loop.

### Act only (experimental)

The same call, but **silent**: you speak to Muse and it does it on the PC,
without you hearing it. It is **off** by default; you turn it on in Settings,
where you can also give it a keyboard shortcut. With it on, a lightning
button shows up in the quick chat.

- While it is open, **this PC's microphone is sent to Muse**, as in a call,
  and what you say is written in your chat. Anything said near the microphone
  reaches Muse, and it may take it as a request.
- Muse's voice is not played. That is why the microphone stays open all the
  time, also with speakers, and **you can ask for something else while it
  works**.
- Muse does not know you cannot hear it: it still says what it is about to
  do. That does not delay the action (the command reaches the PC while it
  talks), and whatever it says shows up written in the quick chat. If it asks
  you something, you read it there.
- **The shortcut opens nothing:** only the mascot stays in view, with a small
  microphone badge next to it, outside the figure, which covers nothing of
  it and follows it when you move it. Green: it is listening. Blue with a bolt: it is
  working. Red with a crossed-out microphone: you muted it. A click on the
  badge mutes or unmutes; a click on the mascot brings up the quick chat. The
  same badge shows in ordinary calls.
- If the mascot is not in view (it is turned off, the app is in front,
  something is full screen or Muse is using the screen), the sign is a pill at
  the bottom right, next to the clock, with a cross to close.
- The lightning button opens it in the quick chat, where the bar says whether
  it is listening or working, and has mute-my-microphone and close. It also
  closes with the same shortcut and from the tray icon's menu, whose tooltip
  says the microphone is open meanwhile.
- If it closes by itself while the quick chat is not in view, the mascot
  tells you (or a Windows notification), unless "Do not disturb" is on.
- If it **cannot open or is cut off by a failure**, you are always told, also
  with "Do not disturb" on: the mascot says it and, when it is not in view,
  a Windows notification does or, when Windows would not show one, an amber
  pill next to the clock for a few seconds. A click on it brings up the quick
  chat with the reason.
- It closes by itself after 10 minutes with nobody speaking, at 30 minutes,
  when the app closes or when you unpair. No video.
- Permissions are the usual ones, and what cannot be undone is still asked in
  the app's window.
- How long each request takes is mostly up to Muse: about 3 to 5 seconds from
  the end of your sentence until the command arrives.

### Routines

In **Routines** you save, with a name, the requests you repeat to Muse and
send them with one click, or by themselves at a set time every day. The app
types the request in the chat as if you wrote it, so permissions are the usual
ones. A routine with a time only goes out if the app is open (the tray counts)
and Muse is connected at that time; otherwise that day is skipped. Muse cannot
save, change or remove routines. A routine goes out by itself at most once a day: it
is noted before it is sent, and if it cannot be noted it is not sent. If the
app never learns whether Muse received it, the list says so and it is not
repeated by itself.

Routines carry a seal. One that shows up in the file without you having saved
it from the app, or that changes outside it, is not sent: the app warns you,
shows it in full and waits until you say "It's mine" or remove it. The seal
raises the bar, it is not a wall: another program running under your same
Windows account could forge it. If the app cannot save that seal the first
time, it tells you and none goes out by itself until it can (by hand they
do). And if a save fails halfway, the routine you had stays as it was: the
list is written aside and swapped in at once, with the previous version kept
as a copy.

**Step routines.** A routine can also carry steps: a short list (up to 12) of
commands the PC does back to back, without Muse thinking in between. For
example: open three programs, wait for a window, press a button by its name
and read what is there. Muse runs it by name and gets, at the end, how each
step went and what each one returned: a routine that opens and reads four
windows gives it the four readings, not only the last one (if together they
exceed about 80,000 characters they are cut, and it says which). A step can
also scroll a list until a text shows up, for what is further up or down than
what is on screen.

- **You do not write the steps.** Ask Muse to do the task once and to save it
  as a routine. Muse can only *propose* it: the app shows you every step in
  plain words, in full, and it is saved only if you press "Save". You then see
  it under **Routines**, with its steps, and can remove it or remove its
  steps.
- **It grants no permission.** Each step goes through the same checks as if
  Muse sent it on its own: your switches, the questions, the pause, the button
  brake, excluded apps and closed folders. If a step needs your yes, the
  routine asks you there; if you say no, it stops.
- **What it can hold:** a command, mouse and keyboard in a named window and
  pointing by the name of what is pressed (never by pixels), reading a window,
  the window list, arranging a window, leaving a text on the clipboard, volume
  and brightness. Left out: administrator commands, shutting down or locking
  the PC, changing files, terminals, MCP servers and another routine.
- **What it saves and what it does not.** It saves Muse's round trips between
  steps: a task of five fixed steps goes from five rounds of thinking to one.
  It does not save what needs judgement (what is new, what matters, what to
  answer), nor the permission questions. And it is brittle to change: if a
  window is renamed or a button's text changes, the routine stops at that step
  and Muse goes on by hand; what was already done is not undone. Moving the mouse while
  it runs also stops it, like any screen action.
- The steps are inside the seal: if someone changes one outside the app, the
  routine shows as strange and Muse can no longer run it until you review it.
  It is turned off as a whole under **Permissions → Run your step routines**
  (on by default). A routine lasts 4 minutes at most, and only one runs at a
  time.
- **A routine that runs by itself (off by default).** Muse can leave a notice
  ("when this download ends", "at 9") and ask that, when it fires, the PC run
  one of your step routines with nobody asking at that moment; Muse then gets
  a message saying how it went. It only works for routines you mark as
  **"May run by itself"** when you edit one under **Routines**: Muse cannot
  mark it, and if it is not marked the notice still goes out but nothing
  runs. Be clear about it before marking one: the PC will move the mouse and
  keyboard with nobody in front of the conversation, maybe while you work.
  Each step still goes through your permissions and questions; moving the
  mouse, pausing Muse or turning off "Run your step routines" stops it (turning
  it off lets the step under way finish and cuts the rest); and at
  most 6 run by themselves in an hour. Under **Monitoring** you see which of
  Muse's watches would run a routine and can remove it. If Muse proposes new
  steps for a marked routine, the mark is removed.

<p>
  <img src="media/screenshots/13-mascot-bubble.png" width="49%" alt="The mascot says Muse's message in a bubble with a time bar">
  <img src="media/screenshots/14-quick-chat-working.png" width="49%" alt="Quick chat: the mascot shows that Muse is working">
  <img src="media/screenshots/15-quick-chat.png" width="49%" alt="Quick chat: Muse's reply with suggested answers as buttons">
  <img src="media/screenshots/16-quick-chat-picture.png" width="49%" alt="Quick chat: a chart Muse made">
</p>

## You stay in control

At the top of **Permissions** one line says how things stand now (whether
Muse can act on its own, reads or changes things without asking, asks first,
or can do nothing) and what to change to allow it less.

**No questions for a while** (15 minutes, 30, 1 hour or 2): for one task, what
you have set to "ask" stops being asked for that long and goes back by
itself. What is off stays off; acting as administrator, shutting down the PC,
using other AIs and MCP servers do not change. It is not saved to any file: pausing Muse or
closing the app ends it. Only you open it, from the app: Muse has no command
to open or extend it. While it lasts it is the same as "allow": what Muse
reads on a web page or in a file can steer it without anyone seeing it first.
It shows on the Permissions page, not on the mascot or next to the clock.

**More than one Muse** (Settings → This PC's Muse): you add another Muse and
switch between them. Each keeps its own pairing and its own chat sign-in,
only one is used at a time, and switching restarts the app. Permissions,
projects, routines and Activity belong to the PC and apply to all of them:
what you open for one is open for the other, and Activity does not tell
which of them acted. Only you switch; Muse cannot.

Under **Permissions → Excluded apps**, you pick apps Muse can't read, capture
or control: from the ones open now, the installed ones, or by choosing their
`.exe`. It covers everything: their windows, their files and folders, and
commands or MCP calls that name them. With any exclusions active, only allowed
windows can be captured. In files and commands they are recognized by the
program's name and folders: it is a brake, not a guarantee. With isolated
mode (below) it is Windows that denies Muse's commands the data folders of
those apps.

Password managers and authenticators (1Password, Bitwarden, KeePass, LastPass,
Authy and others), any browser's password pages (Edge, Chrome, Firefox and
the rest, read by the tab's address), the files where browsers keep passwords and Windows
Credential Manager are **blocked by default** for everything: screen, files,
commands and MCP. You can lift it in the same tab. For commands only their
text is checked: it is a brake, not a guarantee.

In **Permissions → Closed folders**: one switch for your personal
folders (Desktop, Documents, Downloads, Pictures, Videos, Music and OneDrive),
another for the system ones (Windows, Program Files, ProgramData and other
users' folders) and a list with the ones you choose. They are off by default.
With a folder closed, Muse cannot read it, search in it or change it, even
with files set to "without asking", and commands and MCP tools that name it
are refused. Only you change this, from the app.

How far it goes: for files and searches the lock is exact. In commands and MCP
the folder is recognized by its path or name, so a convoluted command could
reach it without naming it; and with mouse and keyboard on, Muse could open a
file from there in another program. Isolated mode exists so the lock does not
depend on reading the command.

**Isolated mode** (**Permissions → Isolated mode**, off by default): a sandbox
inside your own account. Muse's commands, the terminals it opens and the MCP
servers the app starts run at Windows' Low integrity level and with a barrier
only they carry. Every closed folder carries a mark that Windows checks
whenever a file is opened. No other user and no administrator rights are
needed. With it:

- A command cannot read a closed folder, however it gets there: another path,
  a link, another program, Explorer, a scheduled task, WMI or WSL. All of that
  was tried and Windows refused it. It cannot remove the mark either.
- The app's own data folder (the token, the permissions, the activity) is
  closed the same way.
- The data folders of excluded apps and of password managers are closed only
  to what Muse launches: those apps keep working.
- Commands can only **write** in your Projects (those not set to read only or
  closed) and in a temporary folder of their own. They cannot install programs
  or change Windows settings, and some tools do not work (`ping`, installers,
  tools that keep a cache in your profile).
- `curl` and PowerShell and .NET downloads do not work isolated: Windows does
  not lend its secure connection to an isolated program. git, npm, node and
  Python do download.
- A command cannot read the clipboard or the titles of other windows.
- Administrator commands are off, and whatever Muse writes with the file tools
  outside your Projects is always asked.
- If a folder is both a project and the folder of an excluded app, the
  exclusion wins. A read-only project inside an open one still cannot be
  written.
- When you turn it on or change a folder, no command starts until Windows has
  finished closing the folders.
- If Windows refuses to close a folder, leaves it half done or refuses to
  remove the mark later, the app names it and tries again.

What isolated mode does **not** close, and the app tells you according to your
settings:

- With mouse and keyboard on, Muse acts in your session and can open a file
  from another program.
- A command can take a picture of whatever is on screen.
- A program of yours that an MCP server drives (Blender, Unity, or one reached
  by address) is not isolated: its tool reads whatever that program can.
- System folders and the folders where programs are installed (Program
  Files) cannot be closed this way: they are not yours. The brake still
  applies to them.
- The files where a browser keeps its passwords are only closed by Windows if
  you exclude that browser; otherwise the brake applies.
- While a folder is closed this way, Store apps (Photos, Media Player) cannot
  read it on their own either.
- On a drive without Windows permissions (FAT or exFAT USB, many network
  drives) the mark cannot be set; the app says which ones. Nor on a folder or
  file that is not yours (another Windows account or a program run as
  administrator created it): if there is one inside a closed folder, the app
  says that folder was left half done.
- A closed project that is your whole profile or a whole drive is not closed
  by Windows (other programs would stop working): the app says so, and only
  the file tools' own closing applies there.
- Commands inherit the environment variables of your session, with or without
  isolated mode. If you keep keys in environment variables, a command can read
  them, unless you turn on "Hide my keys from commands" (below).

Turning it off, or uninstalling the app, removes the marks.

**Strict level** (same tab, off by default; it only counts with isolated mode
on): what Muse launches also runs inside a Windows 11 container (Microsoft
Execution Containers, by Microsoft). Normal isolated mode lets a command read
almost the whole PC except what is closed; the container only lets it read
what is named. With it:

- A command only reads your Projects, their tools (the PATH folders), Windows
  and installed programs. The rest of your profile and drives gets "Access is
  denied" without you having to close it.
- The folders where excluded apps are installed are refused too.
- `localhost` and your home network are closed to commands; the internet
  stays open, and `curl` works again.
- It puts no marks on your folders: the list travels with each command.

What changes and what it does **not** close:

- A command can still take a picture of the screen, and Muse's mouse and
  keyboard are unchanged.
- A server Muse starts (a site on `localhost`) cannot be opened from your
  browser.
- What a command leaves running is closed when it ends, except Muse's
  terminals.
- git uses a copy of your `.gitconfig` and npm does not read your `.npmrc`. A
  tool installed in your profile and outside the PATH does not start.
- Programs installed from the Microsoft Store (winget, the Store's Python)
  may not start inside. If your PowerShell 7 comes from the Store, Muse's
  terminals use the PowerShell that ships with Windows (5.1).
- It needs Windows 11 24H2 or later, fully updated. If that is missing,
  normal isolated mode stays and the app says so.
- The container is Microsoft's and sends Microsoft diagnostic data about each
  run (when it starts and ends, and whether it fails). That cannot be turned
  off; if you do not want it, leave the strict level off.

For direct actions you can authorize up to ten operations of the same kind
in the same window for three minutes. Activating a button or ticking a box
covers only that same control; selecting, expanding or collapsing covers any
control in the window. Only the PC's own permission window grants it, never the
chat. Pausing Muse revokes the grant.

- Each kind of action has three settings: off, ask me every time, or without
  asking.
- Profiles change them all at once: Look only, Ask everything, Work,
  Hands-free, or your own saved one. Only you can switch profile, from the
  app; a profile that lets Muse do more shows what changes and asks first.
- You can add the MCP servers of your programs (Blender, Unity and others).
  They start off, and each tool asks the first time Muse uses it, even
  if the server is set to not ask, and again if the tool changes.
- Before opening a path on another computer, the app asks you, even with files
  set to without asking: just looking at it makes Windows sign in there with
  your account. The computers where your projects are already count as allowed.
- When Muse has to ask, a window shows what it wants to do and why, in plain
  words. You can also answer from the chat, from your phone, when you are away
  from the PC: turn on **Permissions → "Answer permission requests from the
  chat"** (off by default). It works in the main chat and in side chats: Muse
  adds a short reference (like ZL-47K9M) to its question, and your "yes" only
  counts if that question is the last thing Muse said in that chat. If Muse
  asks two things in one message, do not answer just "yes": the PC cannot tell
  which one you mean. If a question times out on the PC with that switch off,
  the app tells Muse it exists, so Muse can point you to it.
- Activity keeps what was done, when and with what result, with search and
  filters.
- Out of the box, running commands, reading or changing files, seeing the
  screen, the clipboard and the PC controls (volume, brightness, lock) ask
  every time. Administrator, mouse and keyboard, sleep or shutdown, approvals
  from the chat and monitoring are off.

<p>
  <img src="media/screenshots/08-ask-command.png" width="49%" alt="Muse asks to run a command">
  <img src="media/screenshots/09-ask-create-file.png" width="49%" alt="Muse asks to create a file">
</p>

## Before you install

This app lets an AI use your PC: run commands, change files, see the screen
and control the mouse and keyboard, even as administrator if you allow it.

**The risk does not come from this app: it comes from letting an AI act
without review.** It is the same with Muse, Claude, Codex or any agent with
access to a PC: they make mistakes, and a mistake with full access has
consequences. What you decide is how much it can do without you seeing it
first.

- **Out of the box, it asks.** You see the exact command or file before it
  happens. Mouse, keyboard and administrator come turned off.
- **"Without asking" is your decision, and it hands over the key.** With "Run
  commands" set to without asking, a mistake by Muse can delete or break
  anything in your Windows account: files, programs, settings, including this
  app's own permissions. What a command deletes has no copy: the 14-day copies
  only cover what it changes with its file tools.
- **With mouse and keyboard set to without asking, it acts as you** in any
  program or website where you are signed in: it can send a message or confirm
  a purchase.
- **While it is like that, the app says so** at the top of Permissions, and
  everything it does stays in Activity.
- **What cannot be undone is always asked**, even with commands set to
  "without asking": deleting whole folders outside your projects, formatting a
  disk, touching the boot settings, deleting registry keys, uninstalling,
  deleting an account, emptying the Recycle Bin or discarding work in git. You
  can turn it off.
- **So is pressing a button that deletes, starts over, sends or buys**, even
  with the mouse set to "without asking". It reads what the button says, in
  Spanish or English: it does not see an icon without text, a keyboard shortcut
  or an Enter that sends a message. You can turn it off too.
- **Using another AI on your PC has its own permission.** Muse can hand work to
  Claude, Codex, Ollama and others, with a command or by typing in their
  window, and that AI acts with its own permissions, not this app's: it could
  touch what you closed to Muse, or change this app. Under **Permissions → Use
  other AIs** you choose to block it, to be asked each time (the default, even
  if commands or the mouse are set to "without asking") or not to be asked. It
  recognizes the best known ones by name: it does not see one under another
  name, a program that starts one inside, the AI built into an editor, or an AI
  open in the browser. It is a brake, not a guarantee.
  A task that names this app's folder or its settings is always refused. If
  you set it to "without asking", you are not asked for anything you tell that
  AI either, not even to send it the message. The app only reads the task: one that asks for it without naming the app gets through,
  and what the other AI does on its own is not seen.
- **You can hide your keys from commands** (Permissions, off by default). Some
  programs keep keys in Windows environment variables (`OPENAI_API_KEY`,
  `GITHUB_TOKEN`...). When on, the commands, terminals, administrator commands
  and MCP servers the app starts are born without the variables named or
  shaped like a key; tools that use them stop finding them. It slows things
  down, it is not a guarantee: those variables are also in the Windows
  registry, and reading them from there is always asked, but a contrived
  command may not name it.
- **Each project can have its own permissions:** work without asking in one,
  read only in another, keep out of a third.
- **A pulsing green border surrounds the screen, and Muse has its own cursor**,
  with its mascot beside it if your Muse shares it, while it looks at it or uses the
  mouse and keyboard with the app's own tools. A script or program that Muse
  starts with a command could use the screen without turning it on.

  <img src="media/screenshots/17-muse-cursor.png" width="49%" alt="Muse's cursor with its mascot presses a key, with the green border around the screen">
  <img src="media/screenshots/18-muse-points.png" width="49%" alt="Muse points at a button and says what it is for">
- **What the app does not promise.** That brake reads the text of the command:
  it stops mistakes, not a script that hides what it does. The app protects
  its own settings and tells you if they change from outside, but it is not a
  vault against an agent with free commands.
- You can stop Muse at any time with "Pause Muse", on the icon next to the
  clock or under Permissions: the PC refuses everything until you resume.
  Pausing also hangs up any call or "Act only" and does not let you open
  another, and timed routines do not go out: the ones that came due go out
  when you resume, if it is still that day, you did not change them and you
  did not close the app. If
  you choose so, pausing also closes the terminals Muse left open. A long
  command still going in the background is always stopped, and also if you
  close the app. Running commands and terminals can be seen, and stopped one by
  one, on the "Running" page.
- If you set mouse and keyboard to "Block" or "Ask" while Muse is in the
  middle of an order with several steps, the order stops before the next
  step.
- In a call, the app shows the microphone as muted only once the engine
  confirms it. Until then it says "muting…", and if no confirmation comes
  within three seconds it says the microphone is still open. Reopening works
  the other way round: from the moment the order goes out it is no longer
  shown as muted, and if the engine does not answer it says it is not known
  whether it is open. If in doubt, hang up.
- The [Muse terms](https://muse.ai/terms) ask for human oversight: do not let
  it delete data or change system settings without reviewing it.
- What Muse does on your PC is your responsibility. The app comes as is, with
  no warranty (see [LICENSE](LICENSE)).
- Use your own token and do not share it: it is a credential of your account.

## Project status

So you know what you are installing:

- **It is a personal project**, by one person in their spare time. It is at
  0.1.x: it changes often and it can fail.
- **It is written with the help of AI assistants**; the repository history
  shows it. Every change passes hundreds of automated tests, on the author's
  PC and on GitHub, before it is published.
- **It is used daily on a single PC**, with Windows 11 and an x64 processor.
  It has had little testing on other machines, and none on Windows 10 or ARM.
- **What the automated tests do not cover:** Bluetooth, WSL, pairing and a
  real Muse. Those are tested by hand, and not for every version.
- **Lightly tested in real use:** isolated mode and its strict level (with
  test folders and test apps, not real ones), "Hide my keys from commands",
  timed routines, dictation, the screen snip, the PC controls (volume,
  brightness, sleep, shut down), the voice call, the live mascot, "Act
  only" mode, and Muse looking at pictures and PDFs on disk (seen once with a
  real Muse; the rest, with test files).
- **Seen with a real Muse, but little:** a long command going on by itself with
  the PC telling Muse when it ends (twice; the last time, without spending turns
  waiting). Stopping one from the app, only with stand-ins.
- **New and not tested with a real Muse:** "No questions for a while",
  reading Word, Excel, PowerPoint and PDF documents, "Show to Muse", and
  having more than one Muse on the PC. They were tested with stand-ins and
  test documents. **Pairing a second Muse has never been tested**: the app
  sets the first one's data aside and starts from scratch, but the Bluetooth
  step with a second account remains to be seen.
- **It ships two third-party binaries downloaded separately**, unmodified and
  checked by their hash when the installer is built: the Opus audio library
  (to see Muse talk during a call) and Microsoft's container runner (for the
  strict level of isolated mode). Microsoft's one only runs if you turn the
  strict level on. Their licences, and those of the other dependencies, are
  in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
- **It has no professional security audit.** An internal review was done in
  December 2026. What it found, what was done about each finding, and which
  protections are firm and which only slow things down is in
  [SECURITY.md](SECURITY.md).
- **Known problems:** on some PC the engine does not start after updating,
  and the cause has not been found; Diagnostics says the reason it sees.
  RivaTuner (the FPS counter of MSI Afterburner) can close the chat's built-in
  browser; the app reopens it by itself. The rest is in the
  [issues](https://github.com/rody8708/zendrhax-link/issues).

## Requirements

- Windows 11, 64-bit. The installer also accepts Windows 10 version 2004 or
  later, but that has not been tested.
- A PC with an Intel or AMD processor (x64). On ARM PCs (Snapdragon) it has not
  been tested.
- The app is in Spanish, English and Japanese. The Japanese translation was made
  with AI; corrections from native speakers are welcome.
- Your own Muse account and the Muse app on your phone.
- Your own device SDK token, from
  <https://gadgets.muse.ai/settings/sdk-tokens>.
- A USB Bluetooth adapter (the built-in one usually is), only for pairing.
- Virtualization turned on in the PC's BIOS/UEFI (most PCs ship with it on),
  only for pairing. The app checks it, turns on the Windows feature it needs
  and tells you if the BIOS setting is the one missing.

## Install

1. Download `ZendrhaxLink-Setup-<version>.exe` from
   [Releases](https://github.com/rody8708/zendrhax-link/releases/latest) and
   run it. It installs for your user, without administrator. The installer is
   not signed for Windows, so SmartScreen warns the first time. If you want to
   check it before opening it, see [below](#check-the-installer).
2. Open the app and follow "Connection": paste your token and pair the PC.
3. Pick your permissions.

<a id="check-the-installer"></a>
**Check the installer (optional).** Each installer comes with a `.sig` file,
signed with a key that is not on GitHub. The app checks it by itself when it
updates; for one you download by hand, get both files and
[`verify.ps1`](installer/verify.ps1) into the same folder and run there:

```powershell
powershell -ExecutionPolicy Bypass -File verify.ps1 ZendrhaxLink-Setup-<version>.exe
```

It is only worth as much as your copy of `verify.ps1`: keep the one you already
trust for later versions. It does not remove the SmartScreen warning.

Pairing happens once, over Bluetooth, with the Muse app on your phone
(Settings › Devices, with "Allow community devices" on). Windows cannot send
the Bluetooth announcement the phone looks for, so the app does it through a
small Linux of its own. The phone and the app show the same six-digit code: if
they match, accept on the PC first and then on the phone. Then tap continue; when
the phone shows a Wi-Fi network (it may be called “Use current connection”), leave
it selected and tap continue again: pairing does not finish until then, and your
Wi-Fi does not change. If the Muse app shows an error, tap connect again. Without
your yes, the token does not leave the PC.

If you paired before and now the phone fails or shows no code, forget this PC
(`MuseGadget…`) in the phone's own Bluetooth settings and try again.

About the Linux and your Bluetooth:

- It installs WSL, its own Ubuntu and usbipd-win from their official sources
  (several hundred MB), only when you press the button. Windows asks for
  administrator for some of these steps.
- It lends your Bluetooth adapter to that Linux for a few minutes and gives
  it back when it finishes, fails or is cancelled. Meanwhile Windows has no
  Bluetooth.
- Close Steam and any games first: if a program is using Bluetooth, Windows
  will not let it be lent. The app tells you which one, if Windows recorded it.
- It shares the adapter only after you agree to pair, and stops sharing it
  when the attempt ends, whether it worked or not. Windows asks for
  administrator both times. If you decline, or close the app midway, it stays
  shared on your local network: the app tells you and has the button to stop
  it. The same goes if you paired with 0.1.47 or earlier.
- On some PCs the adapter does not come back until the PC is fully powered
  off. The app tells you if that happens.
- It has been done from start to finish on two PCs; with the six-digit code,
  which came in 0.1.78, on one. Other adapters and phones are untested.

| | |
|---|---|
| ![Connection: the pairing assistant and its steps](media/screenshots/00-getting-started.png) | ![The assistant waits for you to add the device from the Muse app](media/screenshots/00b-pair-phone.png) |

After that the app lives in the tray (and, if you want, as a mascot on the
desktop too), starts with Windows if you want, and updates itself from Settings
when you press the button.

**If it does not connect**, open **Diagnostics** in the app. It checks the
token, the pairing, the network, the connection to Muse, Bluetooth and the
rest, says in plain words what is failing and how to fix it, and has a
**Copy report** button for asking for help. The report has no names, paths,
tokens or conversations.

**If it says "The engine does not start; see Diagnostics"**, the part of the
app that talks to Muse closes as soon as it opens. Diagnostics says why
(another copy open, the antivirus, a half-finished install or an error) and
what to do.

**To report a bug**, press **Report a problem** in Diagnostics: it copies the
report and opens the
[problem form](https://github.com/rody8708/zendrhax-link/issues/new?template=bug.yml)
on GitHub (you need an account, which is free). Say what happens and paste the
report. The app sends nothing by itself: you send it.

**If it says "Muse is restarting; it comes back by itself"**, your Muse's server
said it was restarting: it usually comes back within a couple of minutes without
you doing anything.

**If it stays on "Waiting for Muse to wake up…"** or "No connection; trying
again…" and it worked before, your Muse's server may be asleep: Meta suspends it
at times, and for now does not let a device
wake it ([open report](https://github.com/meta/muse-gadget-sdk/issues/701)).
Open Muse on your phone, on the web or in the app's chat, and the PC connects by
itself.

## Screenshots

| | |
|---|---|
| ![Permissions: profile, and block, ask or allow for each kind of action](media/screenshots/02-permissions.png) | ![Home in the light theme](media/screenshots/12b-home-light.png) |
| ![Activity](media/screenshots/01-activity.png) | ![Projects](media/screenshots/04-projects.png) |
| ![Monitoring](media/screenshots/05-monitoring.png) | ![Presence and watches](media/screenshots/06-monitoring-presence-watches.png) |
| ![Running: Muse's commands and terminals](media/screenshots/03-running.png) | ![Settings](media/screenshots/07-settings.png) |
| ![A terminal Muse has open](media/screenshots/11-terminal.png) | ![Muse asks to see the screen](media/screenshots/10-ask-see-screen.png) |

All screenshots and the video come from a demo copy with made-up data. More
in [`media/`](media), with Spanish ones in [`media/capturas/`](media/capturas).

## Privacy

- No servers of its own and no telemetry. The app talks to Muse (Meta)
  through the official SDK and shows muse.ai without modifying it.
- One exception, Microsoft's and off by default: with the strict level of
  isolated mode, Microsoft's container runner sends Microsoft diagnostic data
  on each run, and that cannot be turned off. With the strict level off, that
  program is never run.
- Muse receives what you allow: command output, the files it reads, pictures
  or text of windows, and the PC notices you turn on. What Meta does with
  that is covered by its [terms](https://muse.ai/terms) and
  [privacy policy](https://muse.ai/privacy).
- The token, pairing, permissions, Activity history and logs stay on your PC.
  The token and the pairing keys are encrypted for your Windows account; if
  Windows cannot encrypt them, they are not written to disk. The history hides
  what looks like a password or a key, also when the same value comes back in
  an error. Neither protects you from a program that already runs as you.
- If you ask for the preview of a link in the quick chat, your PC visits that page
  and the page sees your IP address. If you do not ask, it is not visited.
- Once a day the app asks GitHub whether there is a newer version. You can
  turn that off in Settings.
- A picture or a PDF page that Muse looks at leaves your PC for Muse (Meta),
  like a screenshot, and stays in your chat. The app sends it made smaller and
  redrawn, without the data the photo carried inside (where and with which
  camera it was taken); what can be seen in the picture does reach Muse. The
  app does not keep it or write to its logs which file it was.
- The text of a document Muse reads (Word, Excel, PowerPoint, PDF) reaches
  Muse (Meta), like any file it reads. The app does not keep it or write it
  to its logs.
- What Muse reads from your clipboard reaches Muse, like a file it reads. The
  app does not store that text or write it to its logs.
- Dictation is the Windows one: the audio is recognized by Windows with
  Microsoft's service, according to your settings. There the app does not
  record or send audio.
- In a voice call, which only you start and is off by default, this PC's
  microphone is sent to Muse until it hangs up. The app does not record the
  sound or log what is said; Muse leaves it written in your chat, like any
  message. With "See Muse talk", Muse's video comes down to your PC and is
  drawn on the mascot without being saved; no picture goes up from your PC.
- "Act only" mode, also off by default, is that same call without hearing
  Muse: the microphone is sent to Muse while it is open (up to 10 minutes
  with nobody speaking, 30 in total).
- Routines are stored on your PC and go out as your own messages to Muse. The
  steps of a step routine are shown to Muse when it asks for them.
- "Report a problem" opens GitHub in your browser. The report goes to your
  clipboard and you paste it: it carries no names, paths or conversations, and
  the app shows the exact text before copying it.

## Limits

- The SDK token is for personal, non-commercial use, under the
  [Gadget SDK terms](https://gadgets.muse.ai/sdk-terms). That is why the app
  is free, has no ads and never ships with a token: each person uses their own.
  It is not in app stores such as Microsoft's; it is in winget, the public
  catalog of Windows installers. Those terms do not say what applies to a public
  app where each person brings their own token, and Meta has not clarified it.
- The SDK has no support from Meta and may change or stop working without
  notice.
- Pictures can be sent to the chat from the PC, but not other files: that is a
  limit of the SDK.
- Some programs do not let their window be captured: games with anti-cheat,
  protected video, some banking apps. Muse cannot see them; the app tells it so
  it does not keep trying, and does not try to get around it.
- Of a picture on disk, Muse sees a copy of at most 2000 pixels on its long
  side; for small print it has to ask for a part. It opens what Windows can
  open (JPEG, PNG, GIF, BMP, TIFF, WebP; HEIC if your PC has that codec) and
  PDFs without a password. Word, Excel and the like are not pictures: their
  text is read with another tool.
- Of a document, Muse gets the text, not the look: no pictures, charts or
  formatting. Old .doc, .xls and .ppt files, password-protected ones and
  OpenDocument files are not opened. A PDF's text comes from optical
  recognition, five pages at a time.
- With more than one Muse, timed routines and notices go to whichever Muse
  is connected at that moment.
- Meta may suspend your Muse's server, and the PC then shows as not connected
  until you open Muse.
- Muse acts with the permissions of your Windows user.
- The protections against commands (excluded apps, closed folders, the brake,
  hiding keys) read the text of the command: they stop a mistake, not a
  command that hides what it does. Only with isolated mode is it Windows that
  denies access, and that does not cover everything either. The full table is
  in [SECURITY.md](SECURITY.md).
- None of this defends against a malicious program already running under your
  Windows account.

## For developers

- `engine/`: the device, in Python, built on Meta's official
  [Muse Gadget SDK](https://github.com/meta/muse-gadget-sdk)
  (in `vendor/`, unmodified).
- `app/`: the Windows app, C# and WinUI 3.
- `installer/`: the installer, Inno Setup.
- `tools/get_opus.py` and `tools/get_mxc.py`: when the installer is built they
  download the Opus library and Microsoft's container runner, pinned by their
  hash. They are not in the repository.

The full technical documentation is in Spanish:
[docs/TECNICO.md](docs/TECNICO.md).

## License

Made by Zendrhax. [Apache 2.0](LICENSE); see also [NOTICE](NOTICE) and the
[third-party notices](THIRD-PARTY-NOTICES.md).

"Muse" and "Meta" are trademarks of their owners. The license covers the
code; using the SDK with Muse is still subject to the token terms.
