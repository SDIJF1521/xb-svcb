<div align="center">

[简体中文](README.md) | [English](README.en.md) | **日本語**

<img src="assets/icon/xb-svcb.png" width="132" alt="XB-SVCB Logo" />

# XB-SVCB · AIカバー制作ワークステーション

**セグメント単位で作り直せ、全工程の自動実行もできる**

タイムラインでセグメントごとにモデルを割り当て直し、エディターでクリップを部分再推論、音符単位で音程を編集、エフェクトチェーンで仕上げ。楽曲全体を一度に仕上げたい場合は、ボーカル分離から最終ミックスまで自動で実行できます。

<sub>So-VITS-SVC / RVC / SeedVC / DDSP-SVC · 複数歌手カバー · リアルタイム変換 · VST3とプラグイン · 楽曲ライブラリ · モデルハブ · ワークフローストア</sub>

<br/>

[![License](https://img.shields.io/badge/license-GPL--3.0--only-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/SDIJF1521/xb-svcb?include_prereleases&label=release&color=ff6b9d)](https://github.com/SDIJF1521/xb-svcb/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/SDIJF1521/xb-svcb/total?color=brightgreen&label=downloads)](https://github.com/SDIJF1521/xb-svcb/releases)
[![Stars](https://img.shields.io/github/stars/SDIJF1521/xb-svcb?style=flat&color=yellow)](https://github.com/SDIJF1521/xb-svcb/stargazers)

[![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)](#)
[![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)](#)
[![Vue](https://img.shields.io/badge/Vue%203-Element%20Plus-42b883?logo=vuedotjs&logoColor=white)](#)
[![Engines](https://img.shields.io/badge/engines-So--VITS--SVC%20·%20RVC%20·%20SeedVC%20·%20DDSP--SVC-8a2be2)](#architecture)
[![Docs](https://img.shields.io/badge/docs-ja-4a90e2?logo=readthedocs&logoColor=white)](docs/ja/README.md)
[![main](https://github.com/SDIJF1521/xb-svcb/actions/workflows/main.yml/badge.svg?branch=dev)](https://github.com/SDIJF1521/xb-svcb/actions/workflows/main.yml)

<br/>

### [⬇️ ModelScope版オンラインインストーラーをダウンロード](https://github.com/SDIJF1521/xb-svcb/releases/latest)

<sub>CPU / AMD / NVIDIA を自動選択 · Windows向けワンクリックインストール · フロントエンドと基本モデルを同梱 · Python / Node.jsの手動設定は不要</sub>

<sub>GitHub Releasesでは`XB-SVCB-Online-Setup-ModelScope.exe`を配布します。予備版`XB-SVCB-Online-Setup.exe`はGitHubで公開しないため、必要な場合は開発者へお問い合わせください。</sub>

<sub>💬 交流・サポート **1038366109** · 🌐 [公式サイト](https://xb-svcb.cn) · 📖 [ドキュメント](docs/ja/README.md)</sub>
</div>

---

| 🎛️ タイムライン | 🎚️ エディター | 🤖 AIアシスタント |
| :---: | :---: | :---: |
| 歌詞または無音検出で分割し、セグメントごとにモデルを割り当て | マルチトラック、音符、エフェクト、VST3 | 対話で編集、ツール呼び出しは元に戻せる |

## 🖥️ アプリケーション画面

<div align="center">
  <img src="docs/images/xb-svcb-app-ja.png" width="100%" alt="XB-SVCB AIカバー制作画面の日本語表示" />
  <br/>
  <sub>XB-SVCB 1.0 · 日本語で表示した実際のAIカバー制作画面</sub>
</div>

## ✨ 概要

XB-SVCBは、Windowsでローカル動作するAIカバー・音声制作ワークステーションです。UIにはVue 3、アプリケーションコアにはPythonを使用し、各AIフレームワークは独立した環境とWorkerプロセスで動作します。

複数バージョンの開発を経て、「一括自動処理」だけを売りにしていませんが、全自動の流れは残っており、既定の入口でもあります。一度の投入でボーカル分離、残響除去、F0解析、歌声変換、強化、ミックスまで実行できます。違いは、それがブラックボックスではないことです。完了後もタイムラインでセグメントごとにモデルを割り当て直し、エディターでクリップの部分再推論、音符単位の音程編集、エフェクトチェーンの調整ができ、変更は元に戻せます。

So-VITS-SVC、RVC、SeedVC、DDSP-SVCの4フレームワークに加え、UVR / PyMSSボーカル分離、AIボーカル強化、高音保護、Audio Editor Lite、AI編集アシスタント、システム音声のリアルタイム変換、オンライン楽曲ライブラリ、モデルハブ、ワークフローストア、プラグインに対応しています。

## 🧭 設計方針

- **自動と手動は同じ経路**: ワンクリックの流れで分離からミックスまで実行し、その結果はタイムラインとエディターへそのまま渡されます。別々の機能ではありません。
- **全体ではなく部分を直す**: クリップ単位の再推論、MIDIの音程編集、エフェクトチェーン、VST3は選択範囲やノードだけに作用し、他は変更しません。
- **非破壊編集**: 変更するのはプロジェクトJSONのみ。クリップやトラックの削除は参照を外すだけ、VST3は調整可能なノードとして残り、AIの1回の変更はまとめて元に戻せます。
- **再利用と拡張**: プロジェクトは保存して再度開けます。デスクトップUIとFastAPIは同じアプリケーションコアを共有し、プラグインとVST3で機能を拡張できます。

## 📱 モバイル版

独立したAndroid向けの**[XB-SVCB Mobile](https://github.com/SDIJF1521/XB-SVCB-Mobile)**（独立Gitリポジトリ、GPL-3.0-only）を用意しています。

作品・タスクの確認、カバータスクの作成と削除、声モデルと素材の管理、完成品のダウンロードに使用します。音声エディター、完全なタイムライン、カスタムワークフロー、リアルタイム変声はPC側専用です。本プロジェクトのFastAPIサービス経由で接続し、推論はデスクトップ側で実行されます。

- プロジェクト説明：[XB-SVCB-Mobile](https://github.com/SDIJF1521/XB-SVCB-Mobile)
- API契約：[docs/API.md](https://github.com/SDIJF1521/XB-SVCB-Mobile/blob/main/docs/API.md)
- ビルド：モバイルプロジェクトで `pwsh -File build-apk.ps1` を実行し、`dist/XB-SVCB-Mobile-0.1.2.apk` を生成

## 🚀 主な機能

### 自動で完走でき、部分ごとに作り直せるカバー制作

- **タイムライン分割**: 歌詞または無音検出で楽曲を分割し、タイムライン上で境界を調整して各セグメントに一つ以上のモデルを割り当て。複数歌手や合唱のカバーを制作できます。
- **一括処理**: 一度の投入でボーカル分離、残響除去、F0解析、歌声変換、強化、ミックスまで実行できます。完了後もAudio Editor Liteでボーカル分離、AI強化、部分再推論を単独で開始でき、問題のあるクリップだけを作り直せます。
- **高音保護**: モデルの音域を外れた箇所を自動検出し、部分的なピッチ調整と再推論によって高音を保護。原音程へ戻した後、確定した高音区間の超高域はSnake-HiFiGAN / NSF-HiFiGAN高音ボコーダーで再合成し、PSOLA由来の息混じり感と倍音欠落を補います。
- **歌詞とロール**: TXT / LRC歌詞の読み込み、役割管理、ソロ・デュエット・ハーモニー用テンプレート。

### レンダーボタンではなくエディター

エディターが扱うのは音声です。クリップ、音符、エフェクトチェーン、VST3ノードを編集し、歌詞テキストの書き換えは行いません。

- **マルチトラック編集**: Audio Editor Liteでマルチトラック編集、カット、フェード、チャンネル設定、エフェクト処理、WAV / MP3 / FLAC書き出し。内蔵のMIDIサブエディター（ピアノロール）でクリップの音程を音符単位で編集でき、試聴は常にMIDI音源ではなくクリップ音声を再生します。音符を削除すると、その歌唱区間は試聴と適用後にミュートされ、ピッチカーブは一筆ごとに分割されるため、一部分だけの描き直しや端点からの続け描きができます。
- **AI編集アシスタント**: DeepSeek / Kimi / SiliconFlow / OpenRouter / OpenAI / Claude / Geminiなどのモデルに対応し、ユーザーが入力したAPI KeyをWindows DPAPIで暗号化保存。接続保存時に各プロバイダーのAPIから利用可能なモデル一覧を自動取得（モデル名の手入力は不要）。残高またはローカルtoken使用量を表示し、ツール呼び出しでクリップ・トラック・ロール・エフェクトチェーン・VST3を直接編集します。VST3は調整可能なプラグインノードとして残り、1回のAI編集は元に戻せて、その後も手動編集を続けられます。FFT帯域エネルギー、スペクトル重心、高域比率、無音区間を読み取るスペクトル分析ツールを追加し、ノイズ除去・EQ・再推論の範囲を判断してから編集できます。
- **範囲指定の再推論と音量**: 現在のクリップ、トラック全体、指定ロールをまとめて再推論できます。空白区間はモデルに送らず、無音・ロック済み・短すぎるクリップは自動的にスキップします。先頭と末尾の無音は切り詰めてから元のタイムラインに補正して戻します。エフェクトと再推論の対象は現在の選択（クリップ／トラック／ロール）に応じて切り替わり、常にトラック全体になることはありません。ロールとトラックはそれぞれ音量を調整できます。
- **保存と再利用**: 音声編集の完成品を「マイ作品」へ直接保存でき、AIカバー作品と同じプレーヤー、ダウンロード、再編集の流れで扱えます。

### 音源・モデル・試聴

- **4フレームワーク**: So-VITS-SVC、RVC、SeedVC、DDSP-SVCモデルを統合管理し、フレームワーク別の推論パラメーターを設定。
- **エンジン管理**: So-VITS-SVC / RVC / SeedVC / DDSP-SVC の 4 つの歌声変換エンジンのみを管理し、選択を外すとそのエンジンのソースと重みを削除します。UVR・PyMSS・AI 歌声強化は従来のインストール・検出方法を維持します。ホームは選択済みの変換エンジンのみ検出します。インストーラーには SVC のエンジンファイルのみを同梱し、4 つの変換エンジンのソース・重み・共有実行環境に必要な各ハードウェアスタックのオフライン依存関係は ModelScope リポジトリ `lkpp233/xb_svcb_engine` から必要時にダウンロードします。
- **リアルタイム変換**: WASAPIループバックまたはVB-CABLEを利用し、伴奏を保ったままプレイヤー音声をリアルタイム変換。
- **モデルハブ**: ModelScopeでのモデル検索、アップロード、ダウンロード、バックグラウンド転送、再開、マニフェスト検証。
- **ワークフローストア**: AIカバーワークフローをアップロード、検索、ページ分割表示、プレビュー、ダウンロード。ダウンロード時はマニフェストに記載されたPyMSSモデルを同期し、AIカバーワークベンチで直接読み込めます。
- **楽曲ライブラリ**: NetEase Cloud Music、QQ Music、Kuwo Musicの楽曲・歌詞を検索、試聴、ダウンロード。
- **キュー試聴**: 曲をクリックした場合はその1曲だけを試聴し、キュー再生／連続試聴を選んだ場合のみキューを作成します。順番再生、リストループ、1曲リピート、シャッフル、ロスレス直通、イコライザーに対応し、試聴ページでは歌詞とMVも表示できます。
- **ハードウェア**: NVIDIA CUDA、Windows AMD ROCm 10、DirectML、CPUを選択可能。

### 開放と拡張

- **FastAPI**: 外部プログラム向けに、タスク作成、進捗確認、モデル管理、成果物ダウンロードを行うサービスを提供。
- **プラグイン**: カスタムページ、Python Plugin Worker、C++ JUCE VST3 Hostによる拡張。

## ⚡ クイックスタート

### システム要件

- Windows 10 1809 以降または Windows 11（64 ビット）。
- **Microsoft Visual C++ 2015-2022 x64 再頒布可能パッケージ（最新版）**: <https://aka.ms/vs/17/release/vc_redist.x64.exe>。既に導入済みでも実行し、「修復」を選んでください。古い場合や、他アプリが持つ古い `msvcp140.dll` に上書きされている場合、`onnxruntime` は import 時にクラッシュ（`0xC0000005`）し、インストーラーは 4/12 ステップまたは最後の共有ランタイム検証で停止します。詳細は[トラブルシューティング](#最終ステップで失敗uvr-プローブがクラッシュする)を参照。
- NVIDIA RTX 40 系以下は CUDA126、RTX 50 系は CUDA128、AMD は ROCm 10 を優先（DirectML も可）、対応 GPU がない場合は CPU。
- 64 ビット CPython 3.12.x と MinGit: インストーラーに同梱。ソース実行時のみ Python 3.12.x を別途用意し、Node.js 20.19+ または 22.12+ も必要です。

### インストーラーを使う

通常の利用では、GitHub Releasesの最新版からModelScope版`XB-SVCB-Online-Setup-ModelScope.exe`をダウンロードしてください。このインストーラーはModelScopeの`v1.0`リビジョンから検証済みオフラインパッケージを取得します。予備版`XB-SVCB-Online-Setup.exe`はGitHubで公開しないため、必要な場合は開発者から個別に入手してください。

1. オンラインインストーラーを実行し、自動検出を使用するか、CPU、ROCm 10、DirectML、CUDA126、CUDA128を手動で選択します。
2. 対応する完全パッケージのダウンロードとSHA-256検証が完了したら、アプリケーションのインストール先とユーザーデータの保存先を選択します。
3. インストーラーが同梱の Python 3.12 と MinGit を自動展開します。「インストール後に実行環境を構築」を有効にすれば、ローカルの Python / Git を選択する必要はありません。
4. デスクトップまたはスタートメニューからXB-SVCBを起動します。

完全なオフラインインストールでは、ハードウェア別パッケージのEXEと同じ接頭辞を持つすべてのBINファイルをダウンロードし、同じディレクトリに置いてください。パッケージには、ビルド済みフロントエンド、同梱 Python 3.12、同梱 MinGit、FFmpeg、各エンジンのソース、主要な基本モデル、選択したハードウェア向けのオフラインPython依存関係が含まれます。NVIDIA RTX 40シリーズ以前はCUDA126、RTX 50シリーズはCUDA128、Windows AMDではROCm 10を優先し、必要に応じてDirectMLを選択してください。対応GPUがない場合はCPUを使用します。DirectMLパッケージではPyMSSとDDSPの自動モードがCPU推論を使用し、PyMSSはDirectMLで高速化しません。

### ソースからインストール

ソースから実行するには、Windows、64ビットCPython 3.12.x、Node.js 20.19+または22.12+が必要です。リポジトリのルートでハードウェアに対応するコマンドを実行します。

```bat
setup_env.bat --cu128
setup_env.bat --cu126
setup_env.bat --rocm10
setup_env.bat --directml
setup_env.bat --cpu
```

CUDA126 / CUDA128では`runtimes/core-*`と`runtimes/svc-*`を共有します。ROCm 10ではSVC、RVC、ボーカル強化のランタイムを共有し、CPU / DirectMLでは分離環境を使用します。詳細な構成とトラブルシューティングは[日本語インストールガイド](docs/ja/getting-started.md)を参照してください。

コンポーネント単位のセットアップ例:

```bat
setup_env.bat --only uvr seedvc ddsp
setup_env.bat --only svc rvc vocal
setup_env.bat --only models
```

CUDA coreのUVR、SeedVC、DDSPは一つの単位として、まとめて修復してください。

### アプリケーションを起動

本番モードでは、ビルド済みの`web/dist`を読み込みます。

```bat
run.bat
```

フロントエンド開発では、一つ目のターミナルでViteを起動します。

```bat
cd web
npm install
npm run dev
```

別のターミナルでPythonバックエンドを起動します。

```bat
app\.venv\Scripts\python.exe app\main.py --dev
```

開発モードは既定で`http://localhost:5173`に接続します。別のURLを使う場合は`XB_DEV_URL`を設定してください。

## 🎼 基本ワークフロー

1. 「モデル管理」で音声モデルをインポートまたはダウンロードします。
2. 作成画面で楽曲、ボーカル分離方法、対象モデル、デバイスを選択します。
3. 単一モデルならそのままタスクを開始します。複数モデルの場合は歌詞を読み込むか無音検出でタイムラインを作成します。
4. セグメント境界を調整し、各セグメントに一つ以上のモデルを割り当てます。
5. 推論、強化、ミックスの完了後、ライブラリで試聴します。セグメントだけ気になる場合はタイムラインに戻るか、Audio Editor Liteへ送って部分再推論、音程編集、エフェクト処理を行います。
6. 完成品を書き出します。さらに調整する場合は編集プロジェクトを保存し、次回開いて続きから編集できます。

システム音声のリアルタイムモードでは、RVCまたはSeedVCモデルを一つ使用できます。プレイヤーのミックス音声を取り込み、UVRでボーカルを抽出・変換し、元の伴奏と再ミックスします。

<a id="architecture" name="architecture"></a>

## 🏗️ アーキテクチャ

デスクトップUIとFastAPIは、同じPythonアプリケーションコアを共有します。負荷の高いモデルと音声ツールは、独立したWorkerプロセス、子プロセス、またはネイティブプロセスで実行されます。

<p align="center">
  <img src="docs/archify/xb-svcb-system.architecture.svg" width="100%" alt="XB-SVCB システム構成図" />
</p>

> `docs/archify/xb-svcb-system.architecture.json` から生成：静止画 [`.svg`](docs/archify/xb-svcb-system.architecture.svg)、ガイド付きビューと説明カード付きの[`.html`](docs/archify/xb-svcb-system.architecture.html)。

接続の意味:

| 接続 | 役割 |
| --- | --- |
| デスクトップユーザー -> Vue + pywebview | 楽曲、モデル、パラメーターを選び、タスク状態を確認します。 |
| 外部クライアント -> FastAPI | HTTPでファイル送信、タスク作成、進捗確認、成果物取得を行います。既定では無効です。 |
| Vue -> Bridge API | pywebview経由でPythonメソッドを呼び出します。 |
| FastAPI -> Bridge API | HTTP層はデスクトップ入口と同じ`Api`とユースケースサービスを再利用します。 |
| Bridge API -> ユースケース層 | 作品、変換、モデル、エディター、AI編集、リアルタイム、ストア、プラグインへ振り分けます。 |
| ユースケース層 -> 推論キュー | 通常タスクとエディターの部分再推論が同じ直列キューを共有し、GPUメモリのピークを抑えます。 |
| 推論キュー -> EngineRegistry | モデルの`framework`からアダプターを選択します。 |
| EngineRegistry -> モデルWorker | 分離インタープリターで推論し、checkpointはWorker内でのみ読み込みます。 |
| ユースケース層 -> 分離 / 強化 / FFmpeg | ボーカル分離、残響除去、強化、ミックス、変換、波形生成を実行します。 |
| ユースケース層 -> プラグイン実行環境 / VST3 Host | プラグインのアクションはWorker、VST3はネイティブプロセスで実行します。 |
| AI編集アシスタント -> AIサービス | `AiGateway`経由で外部モデルを呼び、ドメインコマンドだけを生成してファイルを直接変更しません。 |
| モデルWorker -> モデル資産 / runtime.json | checkpointを読み込み、`runtime.json`から実際のインタープリターを決めます。 |
| ユースケース層 <-> `.xb_svcb` | モデル記録、タスク、作品、編集プロジェクト、プラグインデータ、設定、ログ、キャッシュを保存します。 |

メインプロセスはデスクトップシェル、API、処理の調整のみを担当し、すべてのモデルを一つのPythonプロセスには読み込みません。`runtime.json`が各コンポーネントと実際のインタープリターを対応付けます。

## 🔌 FastAPI連携

FastAPIは既定で無効です。アプリの「資料庫 → API接入」を開き、バインドアドレス、ポート、API Keyを設定して手動で起動します。

APIサービス稼働中はアプリがトレイモードになります。メインウィンドウを閉じてもシステムトレイに隠れるだけで、サービスはバックグラウンドで動作を続けます。アプリを終了してサービスを停止するには、トレイメニューの「XB-SVCB を終了」を選んでください。

モデル管理、単一・複数モデル推論、バッチ処理、ストリーミングアップロード、進捗・履歴・プリセット、成果物ダウンロード、Audio Editor Liteのプロジェクト操作に対応しています。デスクトップUIとHTTPクライアントは、同じアプリケーションサービスとタスクキューを利用します。[日本語APIガイド](docs/ja/api.md)を参照してください。

## 🧩 プラグインシステム

プラグインは`PluginService`が管理します。プラグイン画面は制限付きiframeで実行され、Client SDKとBridgeを介してホスト機能を使用します。Pythonおよびハイブリッドプラグインのアクションは独立したWorkerで実行されます。Vue / HTML / JavaScript画面、Python Worker、TypeScript / Python SDKコード、マニフェスト、権限、設定、リソースを含められます。

[日本語プラグインドキュメント](docs/ja/plugins/README.md)から始めてください。別パッケージの[Plugin SDK README](plugin-sdk/README.md)は現在中国語の正式資料です。

## 📁 リポジトリ構成

```text
xb-svcb/
├─ app/               Pythonバックエンド、サービス、アダプター、テスト
├─ web/               Vue 3 + Viteフロントエンド
├─ engines/           So-VITS-SVC、RVC（公式inferスタック）、SeedVC、DDSP-SVCなどのエンジン
├─ assets/            同梱モデル、ツール、オフラインwheelhouse
├─ install/           環境構築・モデル配置スクリプト
├─ installer/         PyInstaller / Inno Setupパッケージ
├─ native/            JUCE VST3 Host
├─ plugin-sdk/        Plugin SDK
├─ docs/              利用、設計、API、プラグインのドキュメント
├─ run.bat / run.ps1  ソース版の起動エントリ
└─ setup_env.bat      実行環境の構築エントリ
```

## 💾 データと設定

既定のユーザーデータディレクトリは`.xb_svcb`です。インポートしたモデル、作品、編集プロジェクト、アップロード、キャッシュ、ログ、設定、プラグイン、プラグインデータ、テーマ素材を保存します。アプリ内で移動するか、`XB_DATA_DIR`で変更できます。通常、インストーラーによる更新では上書きされません。

| 変数 | 用途 |
| --- | --- |
| `XB_DATA_DIR` | ユーザーデータディレクトリを変更。 |
| `XB_DEV` | `1`に設定すると開発モードを有効化。 |
| `XB_DEV_URL` | 開発用フロントエンドURLを変更。 |
| `XB_HF_MIRROR` / `HF_ENDPOINT` | Hugging Faceミラーを指定。 |
| `XB_PYPI_MIRROR` | Pythonパッケージのミラーを指定。 |
| `XB_GH_MIRROR` | GitHubリソースのミラーを指定。 |

## 🧪 開発とテスト

リポジトリのルートでバックエンドテストを実行します。

```bat
uv run --project app --with pytest --with scipy==1.13.1 pytest app/tests -q -rs
```

`web`ディレクトリでフロントエンドを検証します。

```bat
npm run type-check
npm run test:unit -- --run
npm run build
```

設計、起動処理、テスト、パッケージ作成、コントリビューター向け資料は[日本語ドキュメント目次](docs/ja/README.md)を参照してください。

## ❓ トラブルシューティング

### 最終ステップで失敗：UVR プローブがクラッシュする

`uvr_mdx` と `uvr_vr` の検査が `3221225477`（`0xC0000005`）で終了し、その前の `pip check` は `All installed packages are compatible` と表示されます。依存関係の衝突ではなく、`onnxruntime` が読み込むシステムの C++ ランタイムが壊れています。Windows のイベント ビューアー（アプリケーション ログ、イベント ID 1000）では、エラー モジュールが `MSVCP140.dll` と表示されます。

1. 最新の [Microsoft Visual C++ 2015-2022 x64 再頒布可能パッケージ](https://aka.ms/vs/17/release/vc_redist.x64.exe) を導入し、既に導入済みでも「修復」を実行してください。
2. それでもクラッシュする場合、他アプリが古い `msvcp140.dll` を `C:\Windows\System32` に上書きしています。「アプリと機能」で旧 `Microsoft Visual C++ 2015 Redistributable (x64) - 14.0.x` をアンインストールしてから、2015-2022 を修復してください。
3. 4 つのファイルが同一バージョンかつ 14.38 以上であることを確認します。

```powershell
foreach ($n in 'msvcp140.dll','msvcp140_1.dll','vcruntime140.dll','vcruntime140_1.dll') {
  "{0} {1}" -f $n, [System.Diagnostics.FileVersionInfo]::GetVersionInfo("$env:SystemRoot\System32\$n").FileVersion
}
```

4. import を確認してからインストーラーを再実行します。

```bat
runtimes\core-cu126\Scripts\python.exe -c "import onnxruntime; print('ORT_OK')"
setup_env.bat --cu126 --only uvr seedvc ddsp
```

アプリの再インストール、インストール先の変更、Python 環境の作り直しでは回避できません。原因はインストール先ではなくシステムのランタイムにあります。

### 推論時に `faiss` / `numpy` が見つからない（RVC 環境が更新されていない）

`No module named 'faiss'` や `No module named 'numpy'`（torch が `Failed to initialize NumPy` を出す場合もあります）は、アプリ更新後に RVC 実行環境を再インストールしていないことが原因です。この時点で人声分離は数分間実行済みになっています。

1. アプリを終了し、**インストール先**（`XB-SVCB.exe` があるフォルダー）でコマンドプロンプトを開きます。
2. `setup_env.bat --only rvc` を実行し、`faiss-cpu`、`numpy`、`fairseq-fixed` などの依存関係が入るまで待ちます。
3. CPU 環境の場合は次のコマンドで確認します。

```bat
.venv-rvc\Scripts\python.exe -c "import numpy, faiss, fairseq; print('RVC_DEPS_OK')"
```

4. アプリを再起動してタスクをやり直してください。

インストーラーのステップも失敗する場合は、RVC 環境に pip を入れてから不足パッケージを直接インストールします。

```bat
.venv-rvc\Scripts\python.exe -m ensurepip --upgrade
.venv-rvc\Scripts\python.exe -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple "numpy>=1.26.4,<2" "faiss-cpu>=1.8.0,<2"
```

新しいビルドでは、タスク開始時・システム状態ページ・推論エラーに不足パッケージ名と修復コマンドが表示されます。

### RVC 環境の修復で `No solution found`（オフライン whl の不足）

`setup_env.bat --only rvc` が次のように止まる場合があります。

```
error: No solution found when resolving dependencies
cause: Because there is no version of omegaconf==2.3.0 and all versions of
       fairseq-fixed depend on omegaconf==2.3.0 ...
```

インストールパッケージ内の `assets\wheels` オフライン whl が不完全です（fairseq-fixed の `omegaconf`、`hydra-core`、`antlr4-python3-runtime` などの依存が含まれていません）。インターネットに接続できる場合は、オンラインインストールに切り替えます。

```bat
cd /d <インストール先>
set XB_WHEELHOUSE_STRICT=0
setup_env.bat --only rvc
```

インストーラーはまずオフラインパッケージを試し、失敗すると清華ミラー → 騰訊ミラー → 公式 PyPI の順にフォールバックします。完全オフラインの環境では、修正済みのホイールハウスで作成したインストールパッケージが必要です（`antlr4` は sdist のみのため、パッケージ作成時に wheel へビルドされます）。

### PyMSS 分離が `not enough memory` で失敗する

ログに次のような出力がある場合：

```
Cannot separate track: ... error: [enforce fail at alloc_cpu.cpp:116] data.
DefaultCPUAllocator: not enough memory: you tried to allocate 1429241856 bytes.
```

モデルの破損ではなく、PyMSS の既定 `chunk_size: 960000`（約 21.8 秒）が CPU で約 1.4GB を一度に確保しようとし、メモリ不足になるためです。対処：

- **すぐの回避策**：分離エンジンを **UVR** に切り替える（高速・低メモリ）、他のメモリ消費アプリを終了する、より小さい PyMSS モデルを選ぶ。
- **Windows のページファイルを増やす（有効性を確認済み）**：「設定 → システム → バージョン情報 → システムの詳細設定 → パフォーマンス設定 → 詳細設定 → 仮想メモリ → 変更」で「すべてのドライブのページング ファイルのサイズを自動管理する」を解除し、システム用 SSD に初期サイズ 8192MB・最大 16384MB を設定して再起動します（RAM の 1.5 倍 / 3 倍でも可）。PyTorch の CPU 割り当てはコミット済みメモリを使うため、ページファイルが小さい／無効だと物理メモリに空きがあっても `DefaultCPUAllocator: not enough memory` になります。
- **新しいビルド**は `485100 → 264600 → 176400` とチャンクを下げて自動再試行し、`XB: PyMSS 内存不足，降低分块后重试` とログに出します。
- 起動前に低メモリ設定を固定することもできます（新しいビルド）：

```bat
set XB_PYMSS_CHUNK_SIZE=485100
set XB_PYMSS_BATCH_SIZE=1
```

古いビルドではモデルの YAML を直接編集すると PyMSS 本体が小さいチャンクを使います。ログの既定モデルの場合、バックアップしてから `<インストール先>\models\pymss\vocal\vocal_extraction\bs_roformer_voc_hyperacev2.yaml` を編集します。

```yaml
audio:
  chunk_size: 485100      # 元は 960000
...
inference:
  batch_size: 1           # 元は 2
  overlap_size: 24000     # 元は 48000
```

アプリを再起動すると、ログに `MSS model params: chunk_size: 485100, overlap_size: 24000` と `batch_size: 1` が出ます。まだメモリ不足なら `264600`（`overlap_size: 22050`）や `176400`（`overlap_size: 14700`）まで下げてください。モデルを再ダウンロードすると YAML は上書きされるので、再度変更が必要です。`mel_band_roformer_vocals_v2_gabox`（`chunk_size=352800 / batch_size=1`）のような軽いモデルなら編集不要です。

CPU 分離は遅く、40 秒の音声で約 2 分、4 分の曲では通常 10 分以上かかります。

## 🗺️ ロードマップ

現在のバージョン: **v1.0**

複数フレームワークでの推論、タイムライン式の複数歌手カバー、Audio Editor Lite、ModelScopeモデルハブ、FastAPI連携、CUDA / ROCm 10 / DirectML / CPU対応、プラグインランタイムは実装済みです。今後は歌詞の自動認識とタイムライン生成、モデルメタデータの標準化、プロジェクトの入出力と自動保存、対応フレームワークの追加、動画・歌詞動画の書き出し、Intel GPU / CPU / マルチGPUの最適化に取り組みます。

全バージョンの履歴は[リリースノート](docs/release-notes/)を参照してください。現行版は[v1.0リリースノート](docs/release-notes/release_notes_v1_0.ja.md)で確認できます。

## 🤝 コントリビューター

XB-SVCB の開発と保守に参加してくださったすべての皆様に感謝します。

> <a href="https://github.com/SDIJF1521" title="SDIJF1521 · YGXB"><img src="https://images.weserv.nl/?url=github.com/SDIJF1521.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="SDIJF1521" /></a>&nbsp;&nbsp;<a href="https://github.com/emptyelse" title="emptyelse"><img src="https://images.weserv.nl/?url=github.com/emptyelse.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="emptyelse" /></a>&nbsp;&nbsp;<a href="https://github.com/GFMAA" title="GFMAA"><img src="https://images.weserv.nl/?url=github.com/GFMAA.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="GFMAA" /></a>&nbsp;&nbsp;<a href="https://github.com/SugarCatCat" title="SugarCatCat · 糖猫猫"><img src="https://images.weserv.nl/?url=github.com/SugarCatCat.png&amp;mask=circle&amp;w=96&amp;h=96&amp;fit=cover&amp;output=png" width="96" height="96" alt="SugarCatCat" /></a>

コントリビューター：**SDIJF1521（YGXB） · emptyelse · GFMAA · SugarCatCat（糖猫猫）**。アバターから GitHub プロフィールを、[コントリビューター履歴](https://github.com/SDIJF1521/xb-svcb/graphs/contributors)からすべての記録を確認できます。プロジェクトへの参加方法は[コントリビューションガイド](CONTRIBUTING.md)を参照してください。

## 🙏 謝辞

- 同梱・デモ用音声モデルの大部分は**白菜工厂1145号员工**氏から提供されました。モデルの著作権は各作者に帰属します。各モデルのライセンスまたは許諾範囲内で使用してください。
- XB-SVCBは、[so-vits-svc](https://github.com/svc-develop-team/so-vits-svc)、[RVC / Retrieval-based-Voice-Conversion-WebUI](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI)、[Seed-VC](https://github.com/Plachtaa/seed-vc)、[DDSP-SVC](https://github.com/yxlllc/DDSP-SVC)、[Ultimate Vocal Remover](https://github.com/Anjok07/ultimatevocalremovergui)、[DeepFilterNet](https://github.com/Rikorose/DeepFilterNet)、[Pedalboard](https://github.com/spotify/pedalboard)、[ModelScope](https://www.modelscope.cn/)などのプロジェクトを利用しています。

## 📄 ライセンス

本プロジェクトが独自に作成したソースコードは、**[GNU General Public License v3.0 only](LICENSE)**で提供されます。Copyright © 2026 SDIJF1521。

同梱するサードパーティ製コンポーネント、モデル、リソースには、それぞれ元のライセンスが適用されます。特にso-vits-svc 4.1はAGPL-3.0、DDSP-SVC 6.3はMIT License、同梱のRVC推論スタックもMIT Licenseです。基本モデルとUVRモデルにも各上流プロジェクトの条件が適用され、GPL-3.0-onlyがそれらを置き換えることはありません。

## ⭐ Star History

<a href="https://www.star-history.com/?repos=sdijf1521%2Fxb-svcb&type=date&legend=bottom-right">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=sdijf1521/xb-svcb&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=sdijf1521/xb-svcb&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=sdijf1521/xb-svcb&type=date&legend=top-left" />
 </picture>
</a>
