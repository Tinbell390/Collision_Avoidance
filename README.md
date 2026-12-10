# CollisionAvoidance

車車間通信（ESP-NOW）を用いた衝突回避実験の実験環境です。操作はすべてターミナルで行います。
VSCode などのエディタや拡張機能は必須ではありません。

## 必要なもの

- PC（Windows または Linux）
- Seeed XIAO ESP32C3 と、データ通信に対応した USB ケーブル
- インターネット接続（初回のセットアップ時のみ。Python・パッケージ・ツールチェーンを取得します）
- [uv](https://docs.astral.sh/uv/)（未導入ならセットアップスクリプトが案内します。管理者権限は不要です）

Python は uv が必要なバージョン（3.12）を自動で取得します。事前に Python を入れる必要はありません。

## 初回セットアップ

プロジェクトのフォルダでターミナルを開き、次を実行します。

### Windows

```bat
setup.bat
```

### Linux

```bash
chmod +x setup.sh
./setup.sh
```

スクリプトは次の順に行います。

1. uv の確認（無ければインストールを案内）
2. `uv sync`（Python と依存パッケージの導入）
3. `pio` と `exp` コマンドの確認
4. 4環境（`test` / `espnow` / `vehicle` / `monitor`）のビルド（初回は時間がかかります）

オプション:

| オプション | 内容 |
|---|---|
| `--skip-build` | ビルド確認を省略する |
| `--dev` | 教員・開発者向け。pytest などの開発用パッケージも導入する |

完了したら、マイコンを接続して確認します。

```bash
uv run exp ports
```

## 基本操作

すべて `uv run` を付けて実行します（仮想環境を有効にする必要はありません）。

### マイコンへの書き込み

```bash
uv run pio run -e <環境名> -t upload
```

| 環境名 | 用途 | 実験 |
|---|---|---|
| `test` | シリアル通信の確認 | 実験0 |
| `espnow` | ESP-NOW通信の確認 | 実験1 |
| `vehicle` | 実験車両側マイコン | 実験2・3 |
| `monitor` | モニタ用マイコン | 実験2・3 |

ビルドのみなら `-t upload` を外します。マイコンを複数接続している場合は
`--upload-port COM3`（Linux は `/dev/ttyACM0`）でポートを指定します。

### 実験用コマンド

| コマンド | 内容 |
|---|---|
| `uv run exp ports` | シリアルポートの一覧と推奨判定（ポートは開きません） |
| `uv run exp shell test` | 実験0：`hello` で MAC アドレスを確認 |
| `uv run exp shell espnow` | 実験1：`hello` / `addpeer` / `ping` / `datareq` |
| `uv run exp shell tune` | 実験2：`speed` / `gain` / `run`（`start`・`finish`） |
| `uv run exp shell collide` | 実験3：`run --collision`（衝突）/ `run`（回避） |
| `uv run exp analyze 2 <CSV>` | 保存済みログの解析（実験2） |
| `uv run exp analyze 3 <CSV0> <CSV1>` | 保存済みログの解析（実験3） |
| `uv run exp console` | 入力した行をそのままマイコンへ送る（デバッグ用） |

- ポートは自動で選ばれます。複数候補がある場合は番号で選びます。`--port COM3` でも指定できます。
- シェルの中では `help` で使えるコマンドを表示、`quit` で終了します。
- 実験2・3では、`run` と入力すると走行モードになります。**何を入力しても（空の Enter でも）スタート、
  次の入力でフィニッシュ**します。緊急停止はこの2回目の入力です（開始から0.5秒は誤入力を無視します）。
- ログは `log/`、解析結果（`report.md` と図）は `output/<時刻>/` に保存されます。

終了コード: 0 正常 / 1 実行エラー / 2 引数の誤り / 3 ポート接続失敗・通信断 /
4 ファームウェア照合失敗（WHOAMI）・タイムアウト / 5 データ受信・保存失敗

## トラブルシューティング

### `VIRTUAL_ENV ... does not match the project environment path` と表示される

旧環境の venv が有効なままです。`deactivate` を実行する（またはターミナルを開き直す）と消えます。
動作には影響しません。

### Python 関連のエラーが出る

プロジェクト内の `.venv` を削除して、セットアップをもう一度実行します。

```bash
rm -rf .venv       # Windows: rmdir /s /q .venv
uv sync
```

### ビルドに失敗する

PlatformIO の Espressif 32 を一度削除して、再ビルドします（再ビルド時に自動で再インストールされます）。

```bash
uv run pio pkg uninstall --global --platform platformio/espressif32
uv run pio run -e test
```

それでも直らない場合は `uv run pio system info` で `.platformio` の場所を確認し、
`packages/toolchain-riscv32-esp` と `platforms/espressif32` を手動で削除してから再ビルドしてください。

### アップロード時に `the port doesn't exist` と出る

一度ケーブルを抜き、マイコンの BOOT ボタンを押し込んだ状態でケーブルを再接続します。

### マイコンが認識されない / `exp ports` に何も出ない

- 充電専用ではなく、**データ通信に対応した** USB ケーブルを使う
- 別の USB ポートに挿す
- Linux では `dialout` グループが必要です。

  ```bash
  sudo usermod -aG dialout $USER
  ```

  追加したあとは、**ログインし直す**（再起動する）まで反映されません。

### 接続時に `Wrong firmware` / `No WHOAMI response` と出る

コマンドに対応したファームウェアが書き込まれていません。表示された名前の環境を書き込んでください
（`exp shell test` は `test`、`exp shell espnow` は `espnow`、`exp shell tune` / `collide` は `monitor`）。

### 初回ビルドが進まない

初回は Espressif 32 のダウンロードが必要です。ネットワークが遅い場合は時間がかかります。
複数台を同時にセットアップする授業では、事前に `setup` を実行してキャッシュを用意しておくと安全です。

## 開発者向け

```bash
uv sync --group dev        # pytest などを導入
uv run pytest              # 実機なしのテスト
python docs/build.py       # 実験書の付録（ファイル構造・プログラム）を再生成
python docs/distribute.py  # 学生配布用フォルダを作成（事前に docs/実験書.pdf が必要）
```
