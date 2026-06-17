# シンプル印

姓（氏名）だけを入力して、**認印 / 電子印鑑** の画像を作れるシンプルなデスクトップアプリ。
背景完全透過の PNG としてクリップボードへ複写できるので、Word / Excel / PDF などにそのまま貼り付けられます。

![seal](https://img.shields.io/badge/seal-%E8%AA%8D%E5%8D%B0-c00000) ![platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-blue) ![license](https://img.shields.io/badge/license-MIT-green)

## 機能

- **丸型 / 角型** の枠を選べる
- **縦書き氏名** を中央に配置（楷書 認印スタイル、文字数に応じて自動でサイズ調整）
- **フォント** をシステムから自由に選択（明朝 / ゴシック / 楷書 など）
- **枠の太さ**・**寸法**（9〜18mm）・**文字色** を調整可（既定の朱色は朱肉の色にもとづく）
- **お辞儀ハンコ**：印章全体を −30°〜+30° で回転。角型でも回転時に枠が欠けないよう余白を確保
- **背景完全透過** PNG をクリップボードへ一発複写、またはファイル保存（PNG / JPEG）
- クロスプラットフォーム：macOS / Windows で動作

## 実行

Python 3 + Tkinter（標準添付）+ Pillow が必要。

```bash
pip install pillow
python3 simple_seal.py
```

## 配布用ビルド

**macOS** `.app`：
```bash
pyinstaller --windowed --noconfirm --name SimpleSeal --collect-submodules PIL simple_seal.py
```
> Mac では `.app` 名に日本語を使うとコード署名（codesign）に失敗するため、ASCII 名 `SimpleSeal` を使ってください（アプリのウィンドウタイトルは日本語のままです）。

**Windows** `.exe`：
このリポジトリの `.github/workflows/build-windows.yml` により、push のたび GitHub Actions 上で自動ビルドされます。Actions ページから `SimpleSeal-windows-zip` をダウンロードしてください。

## ライセンス

[MIT License](./LICENSE) — 商用・非商用問わず、自由にご利用・改変・再配布できます。
