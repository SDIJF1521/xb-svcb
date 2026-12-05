[简体中文](../../plugins/publishing.md) | [English](../../en/plugins/publishing.md) | **日本語**

# Package、公開、Marketplace

pluginは`.xbplugin` ZIPとして配布します。MarketplaceはGitHub release assetをdownloadするJSON indexだけです。署名、hash、互換性・依存解決、version比較、自動更新、有効化後rollbackはありません。

## Package作成

```powershell
npm install
npm run pack
```

scaffoldはtypecheck -> frontend build -> manifest build -> validate -> ZIPを実行します。直接`xb-plugin pack . .\release\my-plugin-1.0.0.xbplugin`を呼ぶ場合、Vite、`tsx`、typecheckは先に動きません。

archiveにはmanifestと参照する`dist/frontend/index.html`、`plugin.py`、任意`vendor/`が必要です。source、test、READMEはruntimeに不要ですが、除外されなければ含まれます。

自動除外は`node_modules/`、`.git/`、`.venv/`、`__pycache__/`、`.pytest_cache/`、`*.xbplugin`です。`tests/`、`.env`、source map、lockfile、画像、custom cacheは除外されません。`isolated` packageは`vendor/`を除外し、`bundled` packageでは再構築して含めます。`.xbpluginignore`はないため、secret、private audio、log、旧packageを手動確認します。

## Host制限

| 対象 | 上限 |
| --- | --- |
| 圧縮`.xbplugin` | 20 MB |
| 展開宣言size | 50 MB |
| Manifest | 512 KB |
| Entry HTML | 2 MB |
| 単一`assetData()` / `assetUrl()` | 10 MB |
| Python worker call | 30秒 |
| Page request | 既定30秒 |

SDKはpack前に全sizeを検査しません。大型UI libraryも2 MB HTMLへ含まれます。画像・音声はpackage resourceとして`assetUrl()`で読み、model、dataset、大型audioは配布しないでください。

## ManifestとPython依存

`npm run validate`を実行し、安定ID、version更新、正しいruntime、最小permission、build済みfrontend entry、相対Python entry、page action、Python handlerを確認します。hostはversionをstring表示するだけでSemVer比較しません。

Python/hybrid pluginごとに専用Python 3.12 venvを作成し、hostは`xb_svcb_plugin`を提供します。hostや他pluginのthird-party packageは使えません。依存は`requirements.txt`へ固定します。既定の`isolated` modeではpackage時にpipを実行せず、導入時に`<data-dir>/plugin-environments/<id>/venv`を作成し、requirements導入後に`pip check`を行います。networkが必要な場合があります。offline・旧host向けには`bundled`を明示し、`npm run pack`でPython 3.12の`vendor/`を作成します。伝達licenseを監査し、`.venv`全体をcopyせず、size制限を守ります。uninstallは対象pluginの環境、code、dataだけを削除します。

## GitHub Release

公開repositoryを使い、READMEへscreenshot、ID/version/runtime、手動検証したXB-SVCB version、各permission理由、現在user権限でのPython実行、network/file/process、設定data、依存license、導入・更新・削除、isolated requirements導入時のnetwork利用、uninstall時の`plugin-data/<id>`と`plugin-environments/<id>`削除、既知制限を記載します。

1. version更新、clean dependency、validate、全test。
2. final archiveを実hostへ導入。
3. 同version tagとReleaseを作り、version付きassetをupload。
4. Releaseからdownloadして再導入。
5. 最後に`market.json`更新。同URL内容を黙って置換せず旧releaseを残します。

## Marketplace index

```json
{
  "plugins": [{
    "id": "com.example.hybrid-cover",
    "name": "Hybrid Cover Assistant",
    "version": "1.0.0",
    "description": "Vueで入力しPythonでtaskを作成します。",
    "author": "Your Name",
    "bundle_url": "https://github.com/OWNER/REPO/releases/download/v1.0.0/hybrid-cover-1.0.0.xbplugin"
  }]
}
```

`id`と`bundle_url`は必須で、不正recordはskipします。他fieldは表示用でunknown fieldは無視されます。download packageのmanifestが正式値で、indexのID/name/versionとのcross-checkはありません。

`https://raw.githubusercontent.com/OWNER/REPO/main/market.json`のような公開URLを使います。開始・redirect後URLはHTTPSの`github.com`、`api.github.com`、そのsubdomain、`githubusercontent.com`、そのsubdomainに限定します。index timeoutは20秒、bundleは30秒です。GitHub credentialを送らないためprivate repositoryは非対応です。

## 現在ない機能

- GPG、Sigstore、attestation、publisher identity検証。
- hostが認識する`sha256`。Release checksumは手動確認だけです。
- `min_app_version`、`max_app_version`、SDK/schema交渉、非互換install阻止。
- version比較、update badge、background download、自動更新。
- Marketplace側でのnpm、Python、system tool、plugin間依存の導入。download後のhostは各isolated Python pluginのrequirementsを専用venvへ導入します。
- file/entry検証、環境作成、依存導入の失敗時は旧codeと旧環境を復元しますが、有効化後のerrorは新releaseが必要です。

同一ID導入はcodeを置換し、専用環境を再構築し（新版がfrontendのみなら削除）、pluginを無効化し、`plugin-data/<id>`を保持します。version比較と自動data移行はありません。idempotent migrationを`on_enable`で行い、完了を`ctx.config`へ保存し、破壊的変更前にbackupしてください。uninstallは対象pluginのcode、data、環境を削除し、他plugin環境には影響しません。

## Securityとrelease gate

Pythonは現在user権限で動きます。必要permissionだけを説明付きで宣言し、無関係file/credentialを読まず、実行fileを黙ってdownloadせず、secretをsource/package/indexへ入れず、送信dataを説明し、外部process引数を検証し、requirementsと任意`vendor/`依存・licenseを監査し、sourceを公開してください。

公開前にclean build/test、browserとhost UI、Python成功/error、fresh installと同ID置換、manifest 1件、entry存在、cache/secretなし、size、third-party license、tag/release/manifest/index version、Release URL導入、未実装security/update機能の明記を確認します。[テスト](testing.md)も参照してください。
