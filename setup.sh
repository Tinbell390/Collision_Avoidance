#!/usr/bin/env bash
# 実験環境のセットアップ（Linux / macOS）
#   ./setup.sh               uv の確認 → 依存の導入 → 4環境のビルド確認
#   ./setup.sh --skip-build  ビルド確認を省略する
#   ./setup.sh --dev         教員・開発者向け（pytest なども導入する）
set -u
cd "$(dirname "$0")"

SKIP_BUILD=0
SYNC_ARGS=()
for arg in "$@"; do
  case "$arg" in
    --skip-build) SKIP_BUILD=1 ;;
    --dev) SYNC_ARGS=(--group dev) ;;
    -h|--help) sed -n '2,5p' "$0"; exit 0 ;;
    *) echo "不明なオプション: $arg"; exit 2 ;;
  esac
done

ENVIRONMENTS=(test espnow vehicle monitor)

echo "========================================"
echo " CollisionAvoidance setup"
echo "========================================"

# ---- 1. uv の確認 --------------------------------------------------------
# インストール直後はPATHに反映されていないことがあるため、既定の場所も探す
for dir in "$HOME/.local/bin" "$HOME/.cargo/bin"; do
  if ! command -v uv >/dev/null 2>&1 && [ -x "$dir/uv" ]; then
    export PATH="$dir:$PATH"
  fi
done

if ! command -v uv >/dev/null 2>&1; then
  echo "[1/4] uv が見つかりません。"
  if [ -t 0 ] && command -v curl >/dev/null 2>&1; then
    read -r -p "uv をインストールしますか？（管理者権限は不要です）[y/N] " answer
    if [ "$answer" = "y" ] || [ "$answer" = "Y" ]; then
      curl -LsSf https://astral.sh/uv/install.sh | sh
      export PATH="$HOME/.local/bin:$PATH"
    fi
  fi
  if ! command -v uv >/dev/null 2>&1; then
    echo "uv を次のコマンドでインストールし、ターミナルを開き直してから再実行してください。"
    echo "  curl -LsSf https://astral.sh/uv/install.sh | sh"
    echo "（curl が無い場合は https://docs.astral.sh/uv/ を参照）"
    exit 1
  fi
fi
echo "[1/4] uv: $(uv --version)"

# ---- 2. 依存の導入 -------------------------------------------------------
echo "[2/4] 依存パッケージを導入します（Pythonも必要なら自動で取得されます）"
if ! uv sync "${SYNC_ARGS[@]+"${SYNC_ARGS[@]}"}"; then
  echo
  echo "uv sync に失敗しました。次を確認してください。"
  echo "  - インターネットに接続されているか（初回はPythonとパッケージを取得します）"
  echo "  - プロジェクトのフォルダに書き込めるか"
  echo "  - 旧環境の venv が有効なままなら 'deactivate' してから再実行"
  exit 1
fi

# ---- 3. 動作確認とビルド -------------------------------------------------
echo "[3/4] PlatformIO と exp コマンドを確認します"
uv run pio --version || { echo "pio の実行に失敗しました"; exit 1; }
uv run exp --version || { echo "exp の実行に失敗しました"; exit 1; }

FAILED=()
if [ "$SKIP_BUILD" -eq 1 ]; then
  echo "ビルド確認は省略しました（--skip-build）。"
else
  echo "4環境をビルドします。初回はツールチェーンの取得に時間がかかります。"
  for env_name in "${ENVIRONMENTS[@]}"; do
    echo "  BUILD $env_name"
    if ! uv run pio run -e "$env_name"; then
      FAILED+=("$env_name")
    fi
  done
fi

# ---- 4. プラットフォームの確認 --------------------------------------------
echo "[4/4] USBシリアルの権限を確認します"
if [ "$(uname -s)" = "Linux" ]; then
  if id -nG | tr ' ' '\n' | grep -qx dialout; then
    echo "USB serial group (dialout): OK"
  else
    echo "注意: 現在のユーザーは dialout グループに入っていません。"
    echo "  sudo usermod -aG dialout \$USER   を実行し、ログインし直してください。"
  fi
fi

echo
echo "========================================"
if [ "${#FAILED[@]}" -gt 0 ]; then
  echo "セットアップは完了しましたが、次のビルドに失敗しました: ${FAILED[*]}"
  echo "README.md のトラブルシューティングを参照してください。"
  exit 1
fi
echo "セットアップが完了しました。次のコマンドで確認できます。"
echo "  uv run exp ports"
exit 0
