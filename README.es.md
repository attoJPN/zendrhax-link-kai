# Zendrhax Link Kai

[English](README.md) · [日本語](README.ja.md) · **Español**

> App de la comunidad para Muse. No la hace, respalda ni mantiene Meta.

Zendrhax Link Kai es un fork de
[rody8708/zendrhax-link](https://github.com/rody8708/zendrhax-link)
(Apache License 2.0).
Mantiene la funcionalidad base — convertir un PC con Windows en un dispositivo
de [Muse](https://muse.ai) — y mejora la experiencia en japonés y las
llamadas de voz.
(En resumen, amplía la app para que puedas disfrutar las llamadas con la voz
que quieras.)

> Se desarrolla mediante vibe coding con IA generativa (Muse).
> Las traducciones también dependen de Muse.
> Las decisiones de diseño y la verificación en el dispositivo las hace una
> persona.

## Diferencias respecto al original

- **Interfaz e instalador en japonés**
- **Lectura en voz alta (TTS) de lo que dice Muse en el modo de llamada
  «solo actuar»**
  - Habla con cualquier voz TTS, no con la voz oficial de Muse
    (no se incluye ningún TTS; instálalo por separado, p. ej. consultando a
    Muse).
  - Proveedores: compatible con OpenAI (Irodori, etc.), VOICEVOX /
    AivisSpeech, compatible con MiniMax (algunos TTS no están verificados)
  - Configura el TTS que vas a usar en Ajustes (las claves API se guardan
    cifradas con DPAPI); si no se configura, no hay lectura en voz alta.
  - TTS local: registro de cualquier comando de arranque, con inicio
    automático del servicio para hablar
    - Ejemplo de configuración del comando de arranque para usar irodori-cpu
      instalado en WSL Linux
      ```powershell
      wsl.exe -- bash -lc "exec $HOME/.local/bin/irodori-cpu serve irodori-tts-v5-pdd4 --add-voice muse=$HOME/ai/models/irodori/muse-voice.voice.gguf"
      ```
  - Silencio automático del micrófono mientras habla (evita bucles de eco con
    altavoces)
- **Llamadas de voz a chats secundarios**
  - Elección del chat secundario al que llamar
  - Cambio en tiempo real durante la llamada (icono ⇄ / comando de voz
    «cambia al chat secundario ○○»)
  - Las palabras para cambiar por voz usan un «diccionario de alias» que
    puede trabajar junto con Muse (detalles más abajo)
- **Capturas limitadas a una ventana** (solo captura la ventana destino)
- **Tamaño personalizado de la mascota** (48–512 px)
- **Mayor compatibilidad de dispositivos Bluetooth de vinculación**
  - Verificado con el TP-Link UB500 v3 (Realtek RTL8761BU)

## Instalación

Descarga `ZendrhaxLink-Kai-Setup-<version>.exe` desde
[Releases](https://github.com/attoJPN/zendrhax-link-kai/releases) y ejecútalo.

- La distribución no tiene firma de código, así que SmartScreen avisará. Elige «Más
  información» → «Ejecutar de todas formas».
- Reemplaza la instalación original (no pueden coexistir). Se conservan los
  ajustes, los datos de vinculación, etc.
- Las versiones tienen la forma `<base original>-kai.<serie>`
  (p. ej. `0.1.143-kai.1`)

## Skill del diccionario de alias (lado Muse)

Las palabras para cambiar a un chat secundario por voz consultan el
diccionario de alias `chat-aliases.json`.
Este archivo puede actualizarse automáticamente con una skill de Muse.
La skill está incluida en este repositorio en `skills/chat-aliases/`, así que
pide a tu propio Muse que «instale la skill de este repositorio».

- La skill es una función opcional para mayor comodidad.

## Soporte y política de PR

- Informa de los problemas y peticiones específicos de Kai en los Issues de
  este repositorio (no los presentes en el proyecto original)
- Las funciones de Kai se propondrán al proyecto original como PR siempre que
  sea posible.

Para explicaciones de la app que no sean funciones específicas de Kai, consulta
el [README original](https://github.com/rody8708/zendrhax-link).
