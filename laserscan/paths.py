"""Thư mục dữ liệu (config, recipe, log): nằm ngay trong thư mục chương trình.

Thư mục chương trình = thư mục chứa run_gui.py (thư mục cha của gói laserscan).
Có thể đổi bằng biến môi trường LASERSCAN_HOME nếu cần.
"""
from __future__ import annotations

import os
from pathlib import Path


def data_dir() -> Path:
    env = os.environ.get("LASERSCAN_HOME")
    base = Path(env) if env else Path(__file__).resolve().parents[1]
    base.mkdir(parents=True, exist_ok=True)
    return base


def config_path() -> Path:
    return data_dir() / "config.json"


def last_recipe_path() -> Path:
    return data_dir() / "last_recipe.json"


def recipes_dir() -> Path:
    p = data_dir() / "recipes"; p.mkdir(exist_ok=True); return p


def runs_dir() -> Path:
    p = data_dir() / "runs"; p.mkdir(exist_ok=True); return p
