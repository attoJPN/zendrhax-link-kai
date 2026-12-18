# Third-party notices

Zendrhax Link is licensed under the Apache License 2.0 (see `LICENSE` and
`NOTICE`). Its installer also carries the components below, each under its own
licence. Exact versions are the ones in the installed app; every Python
package keeps its licence file in its `.dist-info` folder under
`python\Lib\site-packages`.

## Included in the installer

| Component | Licence | Source |
|---|---|---|
| Muse Gadget SDK (unmodified, `vendor\muse-gadget-sdk`), © Meta Platforms, Inc. and affiliates | Apache-2.0 | https://github.com/facebookincubator/muse-gadget-sdk |
| Python 3.13 runtime and standard library (`python\LICENSE.txt`) | PSF-2.0 | https://www.python.org |
| cryptography | Apache-2.0 OR BSD-3-Clause | https://github.com/pyca/cryptography |
| cffi | MIT-0 | https://github.com/python-cffi/cffi |
| pycparser | BSD-3-Clause | https://github.com/eliben/pycparser |
| typing_extensions | PSF-2.0 | https://github.com/python/typing_extensions |
| websockets | BSD-3-Clause | https://github.com/python-websockets/websockets |
| sounddevice, for the voice call's microphone and speakers | MIT | https://github.com/spatialaudio/python-sounddevice |
| PortAudio (`libportaudio64bit.dll`, shipped inside sounddevice; the ASIO build is left out) | MIT | https://www.portaudio.com |
| winrt-runtime and winrt-Windows.* (PyWinRT) | MIT | https://github.com/pywinrt/pywinrt |
| .NET runtime | MIT | https://github.com/dotnet/runtime |
| Windows App SDK, with WinUI 3 and the WebView2 SDK | Microsoft Software License Terms for the Windows App SDK | https://github.com/microsoft/WindowsAppSDK |
| Microsoft Visual C++ runtime (`vcruntime140*.dll`, shipped with Python) | Microsoft redistributable terms | https://www.python.org |

The installer itself is built with Inno Setup (https://jrsoftware.org/isinfo.php),
under the Inno Setup licence.

## Not included: installed or used on your PC

- Microsoft Edge WebView2 Runtime: part of Windows, shows the muse.ai chat.
- The pairing assistant downloads, only when you ask it to: Windows Subsystem
  for Linux (Microsoft), Ubuntu 24.04 with BlueZ and Python packages
  (Canonical and their authors), and usbipd-win (GPL-3.0,
  https://github.com/dorssel/usbipd-win). They are installed from their
  official sources and are not part of this app.

"Muse" and "Meta" are trademarks of their owners. Zendrhax Link is a community
app: it is not made, endorsed or supported by Meta.
