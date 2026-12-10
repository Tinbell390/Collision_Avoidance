@echo off
rem 実験環境のセットアップ（Windows）
rem   setup.bat               uv の確認 - 依存の導入 - 4環境のビルド確認
rem   setup.bat --skip-build  ビルド確認を省略する
rem   setup.bat --dev         教員・開発者向け（pytest なども導入する）
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set SKIP_BUILD=0
set SYNC_ARGS=
:parse
if "%~1"=="" goto parsed
if /i "%~1"=="--skip-build" ( set SKIP_BUILD=1 & shift & goto parse )
if /i "%~1"=="--dev" ( set "SYNC_ARGS=--group dev" & shift & goto parse )
echo 不明なオプション: %~1
exit /b 2
:parsed

echo ========================================
echo  CollisionAvoidance setup
echo ========================================

rem ---- 1. uv の確認 -------------------------------------------------------
rem インストール直後はPATHに反映されていないことがあるため、既定の場所も探す
where uv >nul 2>nul
if errorlevel 1 if exist "%USERPROFILE%\.local\bin\uv.exe" set "PATH=%USERPROFILE%\.local\bin;%PATH%"

where uv >nul 2>nul
if errorlevel 1 (
  echo [1/4] uv が見つかりません。
  set /p ANSWER="uv をインストールしますか？（管理者権限は不要です）[y/N] "
  if /i "!ANSWER!"=="y" (
    powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    set "PATH=%USERPROFILE%\.local\bin;%PATH%"
  )
)
where uv >nul 2>nul
if errorlevel 1 (
  echo uv を次のコマンドでインストールし、ターミナルを開き直してから再実行してください。
  echo   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  echo （または: winget install --id=astral-sh.uv -e）
  exit /b 1
)
for /f "delims=" %%v in ('uv --version') do echo [1/4] uv: %%v

rem ---- 2. 依存の導入 ------------------------------------------------------
echo [2/4] 依存パッケージを導入します（Pythonも必要なら自動で取得されます）
uv sync %SYNC_ARGS%
if errorlevel 1 (
  echo.
  echo uv sync に失敗しました。次を確認してください。
  echo   - インターネットに接続されているか（初回はPythonとパッケージを取得します）
  echo   - プロジェクトのフォルダに書き込めるか
  echo   - 旧環境の venv が有効なままなら deactivate してから再実行
  exit /b 1
)

rem ---- 3. 動作確認とビルド ------------------------------------------------
echo [3/4] PlatformIO と exp コマンドを確認します
uv run pio --version
if errorlevel 1 ( echo pio の実行に失敗しました & exit /b 1 )
uv run exp --version
if errorlevel 1 ( echo exp の実行に失敗しました & exit /b 1 )

set FAILED=
if "%SKIP_BUILD%"=="1" (
  echo ビルド確認は省略しました（--skip-build）。
) else (
  echo 4環境をビルドします。初回はツールチェーンの取得に時間がかかります。
  for %%e in (test espnow vehicle monitor) do (
    echo   BUILD %%e
    uv run pio run -e %%e
    if errorlevel 1 set "FAILED=!FAILED! %%e"
  )
)

echo [4/4] USBシリアルは uv run exp ports で確認できます。

echo.
echo ========================================
if defined FAILED (
  echo セットアップは完了しましたが、次のビルドに失敗しました:!FAILED!
  echo README.md のトラブルシューティングを参照してください。
  exit /b 1
)
echo セットアップが完了しました。次のコマンドで確認できます。
echo   uv run exp ports
exit /b 0
