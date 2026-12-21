import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from core.conversation.intent_router import IntentRouter
from core.conversation.technique_extractor import TechniqueExtractor, TechniqueCandidate
from modules.knowledge_base.hybrid_sync_manager import HybridSyncManager, stable_id
from tools.book_lab import point_id


def candidate(name):
    return TechniqueCandidate(name, "剧情维度", [], [], name * 100)


def test_second_candidate_and_retry(tmp_path, monkeypatch):
    r = IntentRouter()
    x = TechniqueExtractor(tmp_path)
    r._technique_extractor = x
    monkeypatch.setattr(x, "extract_from_file", lambda p: [candidate(p)])
    sync = Mock(side_effect=[False, True])
    monkeypatch.setattr(x, "_sync_to_vectorstore", sync)
    r.route("extract_technique_from_file", {"file_paths": ["甲", "乙"]}, "提炼")
    assert not r.route("confirm_technique", {}, "确认第3个").success
    assert not r.route("confirm_technique", {}, "确认第2个").success
    assert x.pending_technique.name == "乙"
    assert r.route("confirm_technique", {}, "确认第2个").success
    assert len(list(tmp_path.rglob("*.md"))) == 1
    assert sync.call_args.args[0].name == "乙"


def test_preserve_existing():
    db = Mock()
    db.get_collections.return_value.collections = [type("Entry", (), {"name": "existing"})()]
    m = HybridSyncManager()
    m._client = db
    assert m._create_hybrid_collection("existing")
    assert m._create_lite_collection("existing")
    db.delete_collection.assert_not_called()
    db.create_collection.assert_not_called()
    assert stable_id("a", "b") == stable_id("a", "b")
    assert point_id("book", 1) != point_id("book2", 1)


def test_no_fallback(monkeypatch):
    import modules.knowledge_base.hybrid_sync_manager as h
    mock = Mock(side_effect=OSError("offline"))
    monkeypatch.setattr(h, "QdrantClient", mock)
    with pytest.raises(ConnectionError):
        HybridSyncManager()._get_client()
    assert mock.call_count == 1


@pytest.mark.parametrize("pct,accepted", [(49.9, False), (50, True), (50.1, True)])
def test_retention(tmp_path, pct, accepted, monkeypatch):
    from run_clean import NovelCleanPipeline
    f = tmp_path / "story.txt"
    f.write_text("书", encoding="utf8")
    pipeline = NovelCleanPipeline(tmp_path)
    pipeline.validator.validate = Mock(return_value=Mock(is_valid=True, chinese_ratio=1, feature_count=22))
    pipeline.cleaner.clean = Mock(return_value={"is_valid": accepted, "retention_rate": pct, "text": "清洗稿"})
    pipeline.scorer.score = Mock(return_value={"score": 1})
    assert (pipeline.clean_single(f)["status"] == "accepted") == accepted


def test_only_approved(tmp_path):
    from tools.case_builder import CaseBuilder
    reader = CaseBuilder(case_library_dir=tmp_path)
    reader.converted_dir.mkdir(exist_ok=True, parents=True)
    (reader.converted_dir / "bad.txt").write_text("12345")
    original = Path("docs/安装样例/车站与阅览室.txt").read_text(encoding="utf8")
    (reader.converted_dir / "good.txt").write_text("www.example.com 广告\n\n" + original, encoding="utf8")
    books = list(reader._approved_books())
    assert books == [tmp_path / "clean/good.txt"]
    assert "example.com" not in books[0].read_text(encoding="utf8")



def test_multi_turn_with_real_patterns(tmp_path, monkeypatch):
    from core.conversation.intent_classifier import IntentClassifier
    cls = IntentClassifier()
    r = IntentRouter()
    x = TechniqueExtractor(tmp_path)
    r._technique_extractor = x
    monkeypatch.setattr(x, "extract_from_file", lambda path: [candidate(path)])
    sync = Mock(return_value=True)
    monkeypatch.setattr(x, "_sync_to_vectorstore", sync)
    for text in ("从文件甲.txt；乙.txt提炼技法", "确认第2个"):
        msg = cls.classify(text)
        assert r.route(msg.intent, msg.entities, text).success
    assert sync.call_args.args[0].name == "乙.txt"


def test_same_name_not_silently_merged(tmp_path):
    from tools.library_plan import inventory
    roots = [tmp_path / "a", tmp_path / "b"]
    for root in roots:
        root.mkdir()
        (root / "同名.txt").write_text(root.name)
    result = inventory(roots, tmp_path, tmp_path / "clean", 2)
    assert result["阶段"]["同名待核对"] == 2
    assert not result["下一批候选"]


def test_fixed_width():
    from cleaners.deep_cleaner import DeepCleaner
    out = DeepCleaner().clean(("这是一个因为电子书排版而被硬换行分成很多短行的故事，" + chr(10)) * 14)
    assert max(map(len, out["text"].splitlines())) >= 100


def test_candidate_edit_or_cancel():
    from core.conversation.intent_router import IntentRouter
    r = IntentRouter()
    r._choices = [candidate("甲"), candidate("乙")]
    r.route("modify_technique", {}, "修改第2个为剪角伏笔")
    assert [c.name for c in r._choices] == ["甲", "剪角伏笔"]
    assert r.route("confirm_technique", {}, "全部拒绝").success
    assert not r._choices
    assert not r.route("confirm_technique", {}, "确认第2个").success


def test_dialogue_and_comparison_are_not_markup():
    from cleaners.deep_cleaner import DeepCleaner
    t = "第一回\n“等等！”\n纸上写着 2 < 3。\n“别走。”\n另一张卡上写着 4 > 1。\n<p>这句话应该完整地保留在正文里。</p>"
    text = DeepCleaner().clean(t)["text"]
    for value in ("第一回", "“等等！”", "“别走。”", "2 < 3", "4 > 1", "正文里"):
        assert value in text
    assert "<p>" not in text


def test_project_skill_mirrors():
    root = Path(__file__).resolve().parents[1]
    skills = list(root.glob(".agents/skills/zhongshengjie-*/SKILL.md"))
    assert len(skills) == 11
    for source in skills:
        mirror = root / ".codebuddy/skills" / source.parent.name / "SKILL.md"
        assert source.read_text(encoding="utf8") == mirror.read_text(encoding="utf8")
        desktop = root / ".workbuddy/skills" / source.parent.name / "SKILL.md"
        assert desktop.read_text(encoding="utf8") == source.read_text(encoding="utf8")
        assert (root / "skills/novel" / source.parent.name.removeprefix("zhongshengjie-") / "SKILL.md").is_file()
