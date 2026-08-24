# Stamps — シンプル印 / 職印くん

macOS と Windows で使える、オフライン完結型の電子印鑑アプリです。作成した印影は背景が透明な PNG としてコピーまたは保存できます。

| アプリ | 用途 | 主な印面 |
| --- | --- | --- |
| **SimpleSeal（シンプル印）** | 個人の認印・電子印鑑 | 姓名、丸型 / 角型、傾き |
| **ShokuinKun（職印くん）** | 部署印・日付印 | 部署、日付、氏名、単円 / 二重円 |

## 主な特徴

- Noto Serif CJK SC を内蔵し、中国語・日本語の姓名を初回起動から正しく表示
- 選択したシステムフォントに文字がない場合も、内蔵フォントへ自動フォールバック
- 透明 PNG を macOS / Windows のクリップボードへコピー
- PNG / JPEG（職印くんは BMP も）へ保存
- mm 単位の寸法、線幅、朱色 / 黒 / 任意色、150〜1200 dpi（職印くん）
- 設定をユーザー領域へ保存し、画像や入力内容を外部へ送信しない完全オフライン動作
- `⌘↵` / `Ctrl+Enter` でコピー、`⌘S` / `Ctrl+S` で保存

## 配布版

GitHub の **Releases** から対象 OS のファイルを取得してください。

- macOS: `SimpleSeal-macOS-arm64.zip` / `ShokuinKun-macOS-arm64.zip`
- Windows x64: `SimpleSeal.exe` / `ShokuinKun.exe`、または両方を含む `Stamps-Windows-x64.zip`

配布版には Python、Tk、Pillow、内蔵フォントが含まれます。利用者側で Python や追加ライブラリをインストールする必要はありません。

> macOS 版は ad-hoc 署名済みですが、Apple Developer ID による公証は行っていません。初回起動時は、配布元を確認したうえで Finder の「開く」を使用してください。

> Windows 版はコード署名証明書で署名していません。初回起動時に Microsoft Defender SmartScreen が表示された場合は、配布元と Release の SHA-256 を確認してから実行してください。

## ソースから実行

Python 3.10 以降、Tk 8.6 以降が必要です。

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python simple_seal.py
.venv/bin/python shokuin_kun.py
```

Windows では `.venv/bin/` を `.venv\Scripts\` に読み替えてください。

## テスト

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python simple_seal.py --self-test
.venv/bin/python shokuin_kun.py --self-test
```

macOS の実ウィンドウ寸法回帰テストは次のコマンドで実行できます。

```bash
RUN_GUI_TESTS=1 .venv/bin/python -m unittest \
  tests.test_seal_apps.ShokuinWindowTests.test_copy_feedback_does_not_resize_the_window -v
```

## スタンドアロン版のビルド

依存関係は固定されています。

```bash
.venv/bin/pip install -r requirements-build.txt
.venv/bin/python -m PyInstaller --clean --noconfirm packaging/SimpleSeal.spec
.venv/bin/python -m PyInstaller --clean --noconfirm packaging/ShokuinKun.spec
```

PyInstaller の出力はビルドを実行した OS 専用です。macOS では `dist/*.app`、Windows では `dist/*.exe` が生成されます。Windows 版は GitHub Actions でもテスト、ビルド、凍結後セルフテストを自動実行します。

## 設定ファイル

- macOS: `~/Library/Application Support/SimpleSeal/`、`~/Library/Application Support/ShokuinKun/`
- Windows: `%APPDATA%\SimpleSeal\`、`%APPDATA%\ShokuinKun\`

## ライセンスと帰属

アプリのソースコードは [MIT License](./LICENSE) で提供します。内蔵する Noto Serif CJK SC は [SIL Open Font License 1.1](./assets/fonts/OFL.txt) です。

職印くんは Akihiro Hashi 氏の Windows ソフト「職印くん32」(C) 1994, 2008 を参考にした独立実装であり、原作者・原著作権者とは無関係です。
