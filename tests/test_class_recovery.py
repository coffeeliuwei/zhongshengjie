from pathlib import Path
from unittest.mock import Mock

import pytest

from core.conversation.checkpoint_manager import CheckpointManager


def test_checkpoint_history(tmp_path):
    m = CheckpointManager("course", tmp_path)
    first = Path(m.save_checkpoint(3, 4, 1))
    last = Path(m.save_checkpoint(3, 4, 2))
    assert first != last and m.load_latest_checkpoint(3).scene_index == 2
    last.write_text("{")
    assert "旧记录" in m.get_resume_description(3)
    assert m.load_latest_checkpoint(3).scene_index == 1
    first.write_text('{"chapter":4,"phase":4}')
    assert m.load_latest_checkpoint(3) is None
    assert "停止" in m.get_resume_description(3)
    assert m.clear_chapter_checkpoints(3) == 2


def test_interrupted_save(tmp_path, monkeypatch):
    m = CheckpointManager("course", tmp_path)
    old = Path(m.save_checkpoint(1, 3))
    monkeypatch.setattr("core.conversation.checkpoint_manager.os.replace",
                        Mock(side_effect=OSError))
    with pytest.raises(OSError):
        m.save_checkpoint(1, 4)
    assert list(m.checkpoint_dir.iterdir()) == [old]


def test_reindex_saved_conversation(tmp_path):
    from core.conversation.technique_extractor import TechniqueCandidate, TechniqueExtractor
    from modules.knowledge_base.hybrid_sync_manager import HybridSyncManager
    import numpy as np
    source = "证件上少了一个孔。\n## 一、原文标题"
    t = TechniqueExtractor(tmp_path)
    t.pending_technique = TechniqueCandidate("借书证上的孔", "叙事维度", ["孔"], ["悬念"], source)
    t._sync_to_vectorstore = Mock(return_value=False)
    t.confirm_and_save()
    m = HybridSyncManager.__new__(HybridSyncManager)
    m.techniques_dir = tmp_path
    m._create_hybrid_collection = Mock(return_value=True)
    m._encode_batch = Mock(return_value=dict(lexical_weights=[{1: 1.0}],
        dense_vecs=np.ones((1, 2)), colbert_vecs=np.ones((1, 1, 2))))
    points = {}
    m._upload_points = lambda key, batch: points.update({p.id: p for p in batch})
    m._get_client = lambda: Mock(retrieve=lambda key, ids, **kw: [points[i] for i in ids])
    assert m.sync_techniques() == m.sync_techniques() == 1
    point, = points.values()
    assert point.payload["dimension"] == "叙事维度"
    assert point.payload["content"] == source
    assert point.payload["elements"] == ["孔"]
    assert point.payload["applicable_scenes"] == ["悬念"]
    assert m.save_candidate(point.payload) and len(points) == 1
    for title in ["一、完整标题", "二、示例：完整标题"]:
        assert m._extract_technique_sections("## " + title + "\n正文")[0]["name"] == "完整标题"

def test_course_target(tmp_path, monkeypatch):
    import json
    from modules.knowledge_base import hybrid_sync_manager as module
    monkeypatch.setattr(module, "__file__", str(tmp_path / "modules/kb/manager.py"))
    (tmp_path / ".course").mkdir()
    (tmp_path / ".course/original.json").write_text("{}")
    url = "http://127.0.0.1:16512"
    (tmp_path / "config.json").write_text(json.dumps({
        "database": {"qdrant_port": 16512, "qdrant_url": url},
        "model": {"model_path": str(tmp_path)}}))
    m = module.HybridSyncManager.__new__(module.HybridSyncManager)
    m.project_dir = tmp_path
    m._model_path = tmp_path
    m.use_docker = True
    m.docker_url = url
    m._check_course_target()
    m.docker_url = "http://127.0.0.1:6333"
    with pytest.raises(ValueError):
        m._check_course_target()
    m.docker_url = url
    m._model_path = tmp_path / "missing"
    with pytest.raises(ValueError):
        m._check_course_target()
