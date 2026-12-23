# Zendrhax Link Kai

**English** · [日本語](README.ja.md) · [Español](README.es.md)

> A community app for Muse. It is not made, endorsed or maintained by Meta.

Zendrhax Link Kai is a fork of
[rody8708/zendrhax-link](https://github.com/rody8708/zendrhax-link)
(Apache License 2.0).
It keeps the base functionality — turning a Windows PC into a device for
[Muse](https://muse.ai) — and enhances the Japanese experience and voice
calls.
(In short, it extends the app so you can enjoy calls in any voice you like.)

> Developed by vibe coding with generative AI (Muse).
> Translations also rely on Muse.
> Design decisions and on-device verification are done by a human.

## Differences from upstream

- **Japanese UI / installer support**
- **Read-aloud (TTS) of Muse's speech in "act only" call mode**
  - Talk using any TTS voice, not Muse's official voice
    (no TTS is bundled; install one separately, e.g. by asking Muse).
  - Providers: OpenAI-compatible (Irodori, etc.), VOICEVOX / AivisSpeech,
    MiniMax-compatible (some TTS providers are unverified)
  - Configure the TTS to use in Settings (API keys are stored
    DPAPI-encrypted); if not set, there is no read-aloud.
  - Local TTS support: register any launch command, with automatic service
    start for speech
    - Example launch-command setting for using irodori-cpu installed in WSL
      Linux
      ```powershell
      wsl.exe -- bash -lc "exec $HOME/.local/bin/irodori-cpu serve irodori-tts-v5-pdd4 --add-voice muse=$HOME/ai/models/irodori/muse-voice.voice.gguf"
      ```
  - Automatic mic mute while speaking (prevents echo loops on speakers)
- **Side-chat voice calls**
  - Choose the side chat to call
  - Switch in real time during a call (⇄ icon / voice command
    "switch to side chat ○○")
  - Voice switching words use an "alias dictionary" that can work together
    with Muse (details below)
- **Window-limited screenshots** (captures only the target window)
- **Custom mascot size** (48–512 px)
- **Expanded pairing Bluetooth device support**
  - Verified with the TP-Link UB500 v3 (Realtek RTL8761BU)

## Install

Download `ZendrhaxLink-Kai-Setup-<version>.exe` from
[Releases](https://github.com/attoJPN/zendrhax-link-kai/releases) and run it.

- The distribution has no code signing, so SmartScreen will warn. Choose "More info"
  → "Run anyway".
- It replaces the upstream install (they cannot coexist). Settings, pairing
  data and the like are carried over.
- Versions look like `<upstream base>-kai.<serial>` (e.g. `0.1.143-kai.1`)

## Alias dictionary skill (Muse side)

The words for switching to a side chat by voice refer to the alias dictionary
`chat-aliases.json`.
This file can be updated automatically by a Muse skill.
The skill is bundled in this repository under `skills/chat-aliases/`, so ask
your own Muse to "install the skill from this repository".

- The skill is an optional feature for convenience.

## Support and PR policy

- Report Kai-specific issues and requests in this repository's Issues (please
  do not file them upstream)
- Kai features will be proposed upstream as PRs wherever possible.

For explanations of the app other than Kai-specific features, see the
[upstream README](https://github.com/rody8708/zendrhax-link).
