# Zendrhax Link Kai

**日本語** · [English](README.md) · [Español](README.es.md)

> Muse向けのコミュニティアプリです。Metaが作成・推奨・保守するものではありません。

Zendrhax Link Kai は、[rody8708/zendrhax-link](https://github.com/rody8708/zendrhax-link)
（Apache License 2.0）のForkです。
Windows PCを[Muse](https://muse.ai)のデバイスにするという本体の機能はそのままに、
日本語環境と音声通話関係を強化しています。
（簡潔に言えば、任意のボイスでの通話が楽しめるように拡張しました。）

> 生成AI（Muse）とのバイブコーディングで開発されています。
> 翻訳もMuseに依存しています。
> 設計方針の判断と実機検証は人間が行っています。

## 本家との差分

- **UI／インストーラーの日本語対応**
- **「実行のみ」通話モードでMuse側発話内容の読み上げ（TTS）**
  - Muse公式のボイスではなく、任意のTTSボイスを使った通話が可能
    （TTSは同梱していません。Museに相談するなどで別途導入してください。）
  - 対応: OpenAI互換（Irodori等）／VOICEVOX・AivisSpeech／MiniMax互換（※一部TTSは未検証）
  - 設定画面にて利用TTSを設定（APIキーはDPAPIで暗号化保存されます）、未設定なら読み上げ無し。
  - ローカルTTS対応: 任意の起動コマンド登録・発話時自動サービス起動機能
    - WSL Linuxへインストールしたirodori-cpuを利用する場合のサービス起動コマンド設定例
      ```powershell
      wsl.exe -- bash -lc "exec $HOME/.local/bin/irodori-cpu serve irodori-tts-v5-pdd4 --add-voice muse=$HOME/ai/models/irodori/muse-voice.voice.gguf"
      ```
  - 読み上げ中の自動マイクミュート（スピーカー使用時のエコーループ防止）
- **サイドチャット通話**
  - 通話先サイドチャットの任意選択可能化
  - 通話中にリアルタイムで切替可能（⇄アイコン／音声コマンド「サイドチャット○○に切り替えて」）
  - 音声での切り替えワードは、Museと連携可能な「略称辞書」を利用（詳細後述）
- **ウィンドウ限定スクリーンショット**（対象ウィンドウのみ撮影）
- **マスコットのカスタムサイズ**（48〜512px指定可能）
- **ペアリング用Bluetoothデバイスの対応拡張**
  - TP-Link UB500 v3 (Realtek RTL8761BU)で動作確認

## インストール

[Releases](https://github.com/attoJPN/zendrhax-link-kai/releases) から
`ZendrhaxLink-Kai-Setup-<version>.exe` をダウンロードし、実行してください。

- コード署名なし配布のためSmartScreen警告が出ます。「詳細情報」→「実行」で進めます。
- 本家版とは置き換え更新になります（併用不可）。設定・ペアリングデータなどは引き継がれます。
- バージョン表記は `<本家ベース>-kai.<連番>`（例: `0.1.143-kai.1`）

## 略称辞書スキル（Muse側）

音声によるサイドチャットへの切替用ワードは、略称辞書 `chat-aliases.json` を参照しています。
このファイルはMuseのスキルで自動更新することが可能です。
スキルはリポジトリの `skills/chat-aliases/` に同梱されていますので、
自分のMuseに「このリポジトリのスキルを入れて」と頼んでください。

- スキルは利便性向上の為のオプション機能です。

## サポートとPR方針

- Kai特有の不具合・要望はこのリポジトリのIssuesへ（本家側へは出さないでください）
- 可能な限りKaiの機能は本家へPRしていく方針です。

Kai特有機能以外のアプリ説明は[本家README](https://github.com/rody8708/zendrhax-link)を参照してください。
