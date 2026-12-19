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
| Opus (`opus.dll`, libopus 1.3.1), for the sound of a call with video. The file is the Windows build shipped inside the discord.py 2.7.1 package (MIT, https://github.com/Rapptz/discord.py); nothing else of that package is included | BSD-3-Clause, notice below | https://opus-codec.org |
| Microsoft Execution Containers runner (`wxc-exec.exe` 1.2.0, unmodified and signed by Microsoft; taken from the `@microsoft/mxc-sdk` npm package), for the strict level of isolated mode. It sends Microsoft required diagnostic data on each run | MIT | https://github.com/microsoft/mxc |
| winrt-runtime and winrt-Windows.* (PyWinRT) | MIT | https://github.com/pywinrt/pywinrt |
| .NET runtime | MIT | https://github.com/dotnet/runtime |
| Windows App SDK, with WinUI 3 and the WebView2 SDK | Microsoft Software License Terms for the Windows App SDK | https://github.com/microsoft/WindowsAppSDK |
| Microsoft Visual C++ runtime (`vcruntime140*.dll`, shipped with Python) | Microsoft redistributable terms | https://www.python.org |

The installer itself is built with Inno Setup (https://jrsoftware.org/isinfo.php),
under the Inno Setup licence.

## Opus licence notice

Copyright 2001-2011 Xiph.Org, Skype Limited, Octasic, Jean-Marc Valin, Timothy B. Terriberry, CSIRO, Gregory Maxwell,
Mark Borgerding, Erik de Castro Lopo

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the
following conditions are met:

- Redistributions of source code must retain the above copyright notice, this list of conditions and the following
  disclaimer.
- Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following
  disclaimer in the documentation and/or other materials provided with the distribution.
- Neither the name of Internet Society, IETF or IETF Trust, nor the names of specific contributors, may be used to
  endorse or promote products derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES,
INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY,
WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

## Not included: installed or used on your PC

- Microsoft Edge WebView2 Runtime: part of Windows, shows the muse.ai chat.
- The pairing assistant downloads, only when you ask it to: Windows Subsystem
  for Linux (Microsoft), Ubuntu 24.04 with BlueZ and Python packages
  (Canonical and their authors), and usbipd-win (GPL-3.0,
  https://github.com/dorssel/usbipd-win). They are installed from their
  official sources and are not part of this app.

"Muse" and "Meta" are trademarks of their owners. Zendrhax Link is a community
app: it is not made, endorsed or supported by Meta.
