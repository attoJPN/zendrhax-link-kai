# Zendrhax Link 改 インストーラー仕様メモ

段階PR＋Fork配布（方向#3）の第一歩。バニラのインストーラーパイプラインをそのまま使い、
改向けに最小限だけ変える。

## バニラのパイプライン（installer/build.ps1）

1. バージョン決定: Kai方式（下記「バージョン番号」）。csproj の `<Version>`＋`<KaiVersion>` から
   `0.1.143-kai.1` を組み立てる。
2. `dotnet publish`（self-contained、win-x64）を `build\stage` へ。
3. Python 3.14.11 本体（`tools\get_python.py` が公式パッケージを取得し、venv の元になる）から必要分だけコピーし、`engine\requirements.txt`
   （ハッシュ固定）と venv の実パッケージが完全一致するか検証して同梱。
4. エンジン（`engine\musewin`）＋公式SDK（`vendor\muse-gadget-sdk\linux\src`）をコピー。
   Opus DLL と Microsoft コンテナ実行ファイルは `tools\get_opus.py` / `get_mxc.py` が
   ハッシュ固定で取得して同梱。LICENSE / NOTICE / THIRD-PARTY-NOTICES も同梱。
5. 私的データ（pairing/identity/token/permissions 等）が混入していないか検査。
6. 同梱Pythonでエンジンが import できるかスモークテスト。
7. Inno Setup 6（ISCC）で `installer\ZendrhaxLink.iss` をコンパイル。
   日本語インストーラーには Inno Setup 6.5.0+ 同梱の Japanese.isl が必要（改で追加済み）。
8. 更新署名: `installer\signing-key.ps1` の ECDSA 鍵（DPAPI保存）で `.sig` を作り verify。
   アプリはこの署名が検証できるインストーラーだけを自動更新で入れる。

前提ツール: .NET 10 SDK / Python（同梱用 3.14.11 は自動取得。+ `engine\.venv` に requirements 導入済み）/
Inno Setup 6.5+ / PowerShell 7（署名時のみ）/ git（バージョン算出）。

## 改での変更点

- **同一性**: AppId・インストール先（`%LOCALAPPDATA%\Programs\ZendrhaxLink`）・
  データフォルダ（`%LOCALAPPDATA%\MuseWindows`）はバニラと同一。
  改インストーラーはバニラを置き換える更新として働き、設定・ペアリング・略称辞書が引き継がれる。
  併用（サイドバイサイド）はできない。表示名のみ「Zendrhax Link 改」、出力ファイル名は
  `ZendrhaxLink-Kai-Setup-<version>.exe`。
- **エンジン同梱**: インストール後は exe の隣の `engine\` を使うため、
  apply-engine-glue も `MUSEWIN_ENGINE_DIR` も不要（環境変数が残っていてもそちらが優先される点に注意。
  インストーラー版へ移行したら環境変数は外すこと）。
- **自動更新**: バニラのリポジトリ（rody8708/zendrhax-link）を向いたままだと改がバニラで
  上書きされるため、`Updater.Repository` を空にして更新チェック自体を無効化し、
  設定の既定も OFF にした。Fork配布リポジトリが決まったら Repository にその名前を入れ、
  改用の署名鍵を作成して `app\UpdateKey.cs` の公開鍵を差し替える。
- **署名**: 改用の鍵がまだ無いため `build.ps1 -SkipSigning` を追加。
  署名なしでも手動インストールは可能（SmartScreen警告は出る）。自動更新は上記の通り無効。
- **個人データ**: 同梱の `engine\musewin\data\chat-aliases.example.json` に実チャットID・
  タイトルが入っていたため空 `{}` にした。利用者の辞書はデータフォルダ側
  `chat-aliases.json` が正で、エンジンが活動を検知したチャットを自動追記する。
  build.ps1 の混入検査にも「例辞書にUUIDらしき値があれば失敗」を追加。
- **ワンクリック**: `tools\build-installer.bat` が前提チェック（dotnet / py / Inno Setup）、
  venv が無ければ作成＋依存導入、`build.ps1 -SkipSigning` 実行まで行う。

## バージョン番号

Kai方式: **バニラのベース版数 + Kai連番**（例 `0.1.143-kai.1`）。単一の源は
`app/ZendrhaxLink.csproj` の `<Version>`（バニラベース）と `<KaiVersion>`（連番）。
表示・インストーラーファイル名は `0.1.143-kai.1`、AssemblyVersion/FileVersion と
インストーラーの VersionInfoVersion は数値の `0.1.143.1`。
運用: バニラへリベースしたら `<Version>` を新しいベースに更新し `<KaiVersion>` を 1 に戻す。
Kaiだけのリリースでは `<KaiVersion>` を +1 する。
注意: アプリ内の更新判定は数値バージョン比較のみ。将来フォーク更新を有効化する際は
この数値が単調に増えることを確認すること（ベース更新で必ず増える）。

## 残作業（公開前）

- Inno Setup 6.5+ の導入と実ビルド確認（Windows実機）。
- 改用署名鍵の作成・保管（`signing-key.ps1` は鍵生成時に `app\UpdateKey.cs` を書き換える。
  実行は配布リポジトリ決定後が望ましい）と、コード署名証明書の要否判断（SmartScreen対策、有料）。
- Fork配布リポジトリ名の決定 → `Updater.Repository` 設定・自動更新有効化。
- README（日本語・英語）整備、略称辞書SKILL.md同梱。
- インストーラー版でのペアリング・通話・TTS・スクリーンショットの実機確認。
