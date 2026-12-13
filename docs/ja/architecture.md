[简体中文](../architecture.md) | [English](../en/architecture.md) | **日本語**

# システムアーキテクチャ

XB-SVCBはローカル優先のデスクトップアプリケーションです。フロントエンドが操作と状態表示、Pythonが処理の調整を担当し、高負荷のモデルと音声ツールは分離Worker、子プロセス、またはネイティブプロセスで実行されます。

## 全体構成

    入口
      デスクトップユーザー ──▶ pywebview + Vue 3 ──▶ Bridge API
      外部クライアント ──▶ FastAPI（任意、同じApiを再利用）
            │
            ▼
    ユースケース層 app/application（application/ports.py が宣言するポートにのみ依存）
      作品 / 変換 / モデル · エディター / レンダリング · AI編集アシスタント · リアルタイムカバー · ストア / プラグイン / メディア
            │                    │                      │
            ▼                    ▼                      ▼
    ランタイム（分離インタープリター、子プロセス、ネイティブプロセス）
      直列推論キュー → EngineRegistry → モデルWorker ×4（So-VITS-SVC / RVC / SeedVC / DDSP）
      分離Worker（UVR / PyMSS、常駐可能）· 強化・音程Worker · FFmpeg（ミックス / 変換 / 波形）
      プラグイン実行環境（制限付きiframe + Python Worker）· JUCE VST3 Host（ネイティブプロセス）
            │
            ▼
    データと資産
      .xb_svcb ユーザーデータ · assets/models オフラインモデル · engines/ エンジン · runtimes/ ランタイム · runtime.json

全体の配置と説明は[接続説明付きシステム構成図](../archify/xb-svcb-system.architecture.html)で確認できます。起動から推論までの流れは[起動・推論シーケンス図](../archify/xb-svcb-startup-inference.sequence.html)を参照してください。

## 接続の説明

| 接続 | 役割 |
| --- | --- |
| デスクトップユーザー -> pywebview + Vue | 音声、モデル、デバイス、推論パラメーターを選択し、タスク状態を表示します。 |
| 外部クライアント -> FastAPI | HTTPで音声をアップロードし、タスク作成、進捗確認、成果物のダウンロードを行います。既定では無効です。 |
| Vue -> Bridge API | `window.pywebview.api`を介してPythonメソッドを呼び出します。 |
| FastAPI -> Bridge API | HTTP層がデスクトップBridgeと同じ`Api`を再利用し、業務ルールの重複を防ぎます。 |
| Bridge API -> ユースケース層 | UIまたはHTTP要求を作品、変換、モデル、エディター、AI編集、リアルタイム、ストア、プラグインの各サービスへ振り分けます。 |
| ユースケース層 -> 直列推論キュー | 通常タスクとエディターの部分再推論が同じキューを共有し、GPUメモリのピークと状態を管理します。 |
| 直列推論キュー -> EngineRegistry | モデルの`framework`からSo-VITS-SVC、RVC、SeedVC、DDSP-SVCアダプターを選択します。 |
| EngineRegistry -> モデルWorker | 分離Workerを起動または再利用します。checkpointはWorker内で読み込みます。 |
| ユースケース層 -> 分離Worker | ボーカル・伴奏分離、残響除去などの前処理を実行し、リアルタイムモードでは常駐します。 |
| ユースケース層 -> 強化・音程Worker | 設定に応じてボーカル強化、F0、高音、MIDI音程の処理を行います。 |
| ユースケース層 -> FFmpeg | 正規化、LUFSバランス、ミックス、変換、波形生成、書き出しを行います。 |
| ユースケース層 -> プラグイン実行環境 / VST3 Host | プラグイン画面は制限付きiframe、PythonアクションはWorker、VST3はネイティブプロセスで実行します。 |
| AI編集アシスタント -> AI Gateway | `AiGateway`経由でOpenAI互換 / Anthropic / Geminiを呼び、ドメインコマンドだけを生成してファイルを直接変更しません。 |
| モデルWorker -> オフラインモデル資産 | 主モデル、基本モデル、F0、ボコーダー、設定を読み込み、`runtime.json`から実際のインタープリターを決めます。 |
| ユースケース層 -> ローカルユーザーデータ | モデル記録、作品、編集プロジェクト、プラグインデータ、設定、ログ、キャッシュを保存します。 |

## レイヤー契約

`app/api`（表示層）→ `app/application`（ユースケース層）→ `app/domain`（ドメイン層）。
`app/infrastructure`（アダプタ層）はユースケース層が宣言するポートを実装し、唯一の
組み立て場所は`app/composition.py`です。依存方向、ポートの規約、新機能の配置、
移行台帳は[レイヤー制約（DDD）](../ddd-architecture.md)にまとめてあり、
`app/tests/test_architecture.py`が自動検証します。

## 主なモジュール

### `app/main.py`

デスクトップのエントリです。単一起動、開発/本番モード判定、pywebviewウィンドウ作成、API結合、終了時のバックグラウンドサービス停止と一時ファイル削除を担当します。

### `app/api/`

表示層です。

- `bridge.py`: Vueへ公開するAPI。構成ルートは`app/composition.py`の`build_api()`で、インフラとアプリケーションサービスを組み立てます。
- `http_server.py`: 手動で開始・停止するFastAPI/Uvicornサービス。

### `app/composition.py`

構成ルート。インフラのアダプタとリポジトリを作成し、ユースケースサービスへ注入して表示層の`Api`を組み立てます。`main.py`は`build_api()`を呼ぶだけです。

### `app/application/`

ユースケースと処理調整層です。モデル、ワークフローストア（`workflow_hub_service` がページ分割検索、プレビュー、アップロード、ダウンロード、PyMSS 依存同期を担当）、作品、音楽ソース、音声編集（`audio_editor_service` がプロジェクト/クリップ/プラグインセッション、`editor_render_service` がレンダリングと波形を担当）、AI編集アシスタント（`ai_editor_service` が接続/残量/セッションとツールループを担当）、メディア試聴・書き出し、ドラッグ&ドロップ取り込み、テーマメディア、データディレクトリ保守、リアルタイム変換、プラグイン、変換タスクのサービスを含みます。通常の推論タスクは`conversion_service.py`から直列キューへ入ります。

### `app/domain/`

編集プロジェクト、タスク、モデルのドメインオブジェクトと列挙型、ワークフローストアのマニフェスト規則（`workflow_manifest.py`）、AIプロバイダーカタログとAIが呼べるエディターコマンド（`ai_providers.py`、`ai_editor_commands.py`）を保持し、pywebview、FastAPI、具体的なAIフレームワークへの依存を抑えます。

### `app/infrastructure/`

ファイル保存、パス、FFmpeg、システム音声、UVR、F0、エンジンアダプター、Workerを実装します。`svc_engine.py`、`rvc_engine.py`、`seedvc_engine.py`、`ddsp_engine.py`が各フレームワークの入口です。RVCアダプターは`engines/rvc`の公式推論スタックを読み込み、サードパーティの`rvc-python`には依存しません。ワークフローストアのModelScope検索、マニフェスト取得、子プロセスアップロードは`workflow_hub_client.py`にあり、`WorkflowHubGateway`ポートを実装します。AIプロバイダーの通信プロトコルと残量解析は`ai_gateway.py`、API Key保護は`secret_codec.py`、VST3ホストは`juce_vst3_host.py`にあります。

### `web/`

Vue 3 + Viteフロントエンドです。`views/`が画面（`views/workflows/market.vue`のワークフローストアを含む）、`stores/`が画面間状態、`components/workflow`が読み取り専用のワークフロープレビュー、`src/api/`がpywebview BridgeとHTTP型を管理します。

## 実行境界

- メイン環境にはデスクトップシェル、API、Application servicesだけを置きます。
- NVIDIA CUDA126/CUDA128は既定で二層を共有します。UVR、SeedVC、DDSPは`runtimes/core-*`、So-VITS-SVC、RVC、Vocalは`runtimes/svc-*`です。ROCm 10のSVC/RVC/Vocalは`runtimes/svc-rocm10`を共有し、他のROCmコンポーネントとCPU/DirectMLは分離環境を使います。旧環境は`.venv-*`へフォールバックできます。依存関係、Torch/デバイス、主要モジュール検証の成功後にだけ`runtime.json`へ登録します。[共有ランタイムと互換構成](runtime-consolidation.md)を参照してください。
- Workerは別プロセスですが、Python環境を分けた場合だけ依存関係も分離されます。共有インタープリターの別プロセスは、パッケージ競合を解消せず、OS権限サンドボックスでもありません。
- FastAPIとデスクトップUIは同じタスクキューを共有し、どちらから作成したタスクも同じアプリで確認できます。
- 通常タスクは原則直列です。リアルタイムモードはUVRとモデルWorkerを常駐させ、再読込を減らします。
