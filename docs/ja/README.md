[简体中文](../README.md) | [English](../en/README.md) | **日本語**

# XB-SVCB ドキュメント

利用者、開発者、プラグイン作者向けの資料をまとめています。プロジェクトの日本語概要は[ルートREADME](../../README.ja.md)を参照してください。

`docs/`配下の現行Markdownには日本語版があります。v0.0.32以前のリリースノートは中国語のみですが、v0.1.0以降は英語版と日本語版も提供します。`docs/`外のpackage資料は、中国語のままの場合に明記しています。

## 利用者向け

- [インストール、ソース実行、トラブルシューティング](getting-started.md): ハードウェア別パッケージ、ランタイム構成、起動モード、データディレクトリ、一般的な修復方法。
- [Python 3.12とROCm 10への移行](python312-rocm10.md): AMD環境、モデル互換性、依存関係の移行。
- [FastAPI連携](api.md): サービス起動、認証、タスクAPI、アップロード、ダウンロード、呼び出し例。
- [API管理の変更](api-management.md): ドメイン設定と複数API Key管理。
- モデルの重み、マニフェスト、設定は外部モデルコミュニティで管理されます。リリースビルド前にローカルの `assets/models/` へ完全に同期してください。

## 開発者向け

- [レイヤー制約（DDD）](../ddd-architecture.md): 層の依存ルール、ポートとアダプタ、構成ルート、新機能の配置指針。`app/tests/test_architecture.py`が検証します。
- [システムアーキテクチャ](architecture.md): Pythonバックエンド、Vueフロントエンド、Worker、キュー、モデル、音声ツールの責務と接続。
- [起動と推論の流れ](startup-chain.md): アプリ起動、通常タスク、リアルタイム処理。
- [開発とリリース](development.md): リポジトリ構成、テスト、フロントエンドビルド、JUCE Host、インストーラー作成。
- [テストと受け入れ](testing.md): 自動テスト分類、package統合、hardware受け入れ範囲。
- [インストーラーガイド](../../installer/README.md) **中国語**: PyInstaller、ランタイム、オフラインwheelhouse、Inno Setup分割アーカイブ。
- [共有ランタイムと互換構成](runtime-consolidation.md): CUDA共有層、ROCm 10共有環境、CPU / DirectML互換構成、修復範囲。
- [エンジン管理](engine-management.md): 4 つの歌声変換エンジンのみを管理し、UVR / PyMSS / 歌声強化は従来のインストール方法を維持します。ホームは選択済み変換エンジンのみ検出し、共有実行環境の解放と復元は ModelScope リポジトリから設定します。
- [コントリビューションガイド](../../CONTRIBUTING.md) **中国語**: Issue、開発環境、テスト、Pull Requestの要件。

## プラグイン作者向け

- [プラグイン開発概要](plugins/README.md)
- [プラグイン開発完全ガイド](plugin-development.md)
- [Plugin SDK README](../../plugin-sdk/README.md) **中国語**

## アーキテクチャ資料

- [システムアーキテクチャ図](../archify/xb-svcb-system.architecture.html)：5つのレーン、分離境界、説明カード付き。元データは`archify/xb-svcb-system.architecture.json`です。
- [システムアーキテクチャ SVG](../archify/xb-svcb-system.architecture.svg)：同じ図の静止画版で、ルートREADMEはこちらを直接埋め込みます。
- [起動・推論シーケンス図](../archify/xb-svcb-startup-inference.sequence.html)（[静止画SVG](../archify/xb-svcb-startup-inference.sequence.svg)）：起動、カバータスク、エディターとAI編集の3段階。元データは`archify/xb-svcb-startup-inference.sequence.json`です。
- JSONを変更したら`python docs/archify/render.py`でHTMLとSVGを再生成します。`python docs/archify/render.py --check`はレイアウト検証のみ（ノードの重なり、ノードを貫通する接続線、文字のはみ出し）を行うので、コミット前の確認に使えます。

## リリースノート

全バージョンの履歴は[`docs/release-notes`](../release-notes/)にあります。v0.1.0以降のリリースノートは簡体字中国語、英語、日本語で公開します。

- [v1.0](../release-notes/release_notes_v1_0.ja.md): AI音声編集アシスタント、VST3パラメータマッピング、低メモリPyMSS分離、音声エディターの性能改善、同一ウィンドウの起動アニメーションとAPIトレイモード。
- [v0.1.2](../release-notes/release_notes_v0_1_2.ja.md): PyMSS連携付きワークフローストア、階層プレビュー、ダイアログ統一、ダウンロード済みワークフローの接続修正、DDD境界の整理。追加修正：MIDI音符の削除でミュート、ピッチカーブの一筆単位分割と「続けて描く」、ワークフローの接続線がノードサイズ変更に追従。
- [v0.1.1](../release-notes/release_notes_v0_1_1.ja.md): MIDIサブエディターとピッチカーブ、カスタムワークフロー、リアルタイム変換とRVCスタックの更新、インストーラーの文字コード修正。
- [v0.1.0](../release-notes/release_notes_v0_1_0.ja.md): 作成と推論、オーディオエディター、多言語UIとインストーラー、オンラインセットアップ、モデルリポジトリ変更。
- [v0.0.32](../release-notes/release_notes_v032.md): Python 3.12、ROCm 10、DirectML推論の修正。
- [v0.0.31](../release-notes/release_notes_v031.md): 共有ランタイム、初回ガイド、高音・ベルティングの安定性。
