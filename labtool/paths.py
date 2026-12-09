"""プロジェクト内の場所。editable インストール（uv sync）前提で、labtool/ の1つ上をルートとする。"""
from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = PROJECT_ROOT / "log"
TOOL_DIR = PROJECT_ROOT / "tool"
EXP2_ANALYSIS = TOOL_DIR / "exp2_analysis.py"
EXP3_ANALYSIS = TOOL_DIR / "exp3_analysis.py"