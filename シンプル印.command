#!/bin/bash
# シンプル印 起動スクリプト / double-click launcher
# ダブルクリックでアプリが起動します。

cd "$(dirname "$0")"

# tkinter 対応の Python (python.org 版) を優先。なければ homebrew を試す。
PY=""
for c in \
  "/Library/Frameworks/Python.framework/Versions/Current/bin/python3" \
  "/Library/Frameworks/Python.framework/Versions/3.14/bin/python3" \
  "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3" \
  "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3" \
  "/usr/bin/python3" ; do
  if [ -x "$c" ] && "$c" -c 'import tkinter, PIL' 2>/dev/null; then
    PY="$c"; break
  fi
done

if [ -z "$PY" ]; then
  echo "⚠️  tkinter + Pillow が使える Python が見つかりません。"
  echo "   python.org 版 Python 3 をインストールするか、"
  echo "   homebrew で 'brew install python-tk' と 'pip3 install Pillow' を実行してください。"
  echo ""
  echo "このウィンドウを閉じるには何かキーを押してください…"
  read -n 1
  exit 1
fi

"$PY" "$(dirname "$0")/simple_seal.py"
rc=$?

if [ $rc -ne 0 ]; then
  echo ""
  echo "アプリが終了コード $rc で終了しました。"
  echo "このウィンドウを閉じるには何かキーを押してください…"
  read -n 1
fi
