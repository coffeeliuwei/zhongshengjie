#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试审核维度在Evaluator中的集成

验证：
1. 新增禁止项能否被检索
2. 动态加载器是否工作
3. 实际审核流程能否使用新增维度
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, VectorParams, Distance
from unittest.mock import patch
from core.evaluation_criteria_loader import EvaluationCriteriaLoader


def add_rule(db, number, phrase):
    db.upsert("evaluation_criteria_v1", [PointStruct(
        id=number, vector=[1.0], payload={
            "dimension_type": "prohibition", "name": "测试" + str(number), "pattern": phrase
        })])


def make_loader(db):
    with patch("qdrant_client.QdrantClient", return_value=db):
        return EvaluationCriteriaLoader()


def sample_db():
    db = QdrantClient(":memory:")
    db.create_collection("evaluation_criteria_v1",
                         vectors_config=VectorParams(size=1, distance=Distance.COSINE))
    for i, phrase in enumerate(("眼中闪过", "嘴角勾起", "然后")):
        add_rule(db, i, phrase)
    return db


def test_loader_integration():
    db = sample_db()
    try:
        loader = make_loader(db)
        assert loader.load()["prohibition"] == 3
        matches = loader.detect_prohibitions("她眼中闪过一丝冷意，嘴角勾起一抹冷笑。然后她轻轻跃起。")
        assert len(matches) == 3
        assert loader.format_prohibition_report(matches)
    finally:
        db.close()


def test_new_prohibition_workflow():
    db = sample_db()
    try:
        text = "这是一个测试假表达。"
        assert not make_loader(db).detect_prohibitions(text)
        add_rule(db, 3, "测试假表达")
        assert len(make_loader(db).detect_prohibitions(text)) == 1
    finally:
        db.close()


if __name__ == "__main__":
    test_loader_integration()
    test_new_prohibition_workflow()
