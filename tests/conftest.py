# -*- coding: utf-8 -*-
"""Pytest 夹具：隔离业务库，保证 CR-巴拿马-15 静置闸用例可独立跑。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


@pytest.fixture()
def coffroast_env(tmp_path, monkeypatch):
    """每次用例独立 SQLite，避免静置/再检账册串库。"""
    monkeypatch.setenv("COFFROAST_DATA", str(tmp_path))
    monkeypatch.setenv("LAB_FRONTEND", str(ROOT / "frontend"))
    import db

    db.DATA = tmp_path
    db.DB_PATH = tmp_path / "coffroast.sqlite3"
    from db import ensure_db

    ensure_db()
    yield tmp_path
