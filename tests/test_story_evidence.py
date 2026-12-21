import json
from types import SimpleNamespace
import pytest
from tools.story_evidence import build, find
from modules.knowledge_base.hybrid_search_manager import HybridSearchManager


def test_examples(tmp_path):
    src = tmp_path / "来源.json"
    db = tmp_path / "临时.db"
    pair = "父亲沉默地低头。" * 10
    src.write_text(json.dumps([{"_novel_id":"a","examples":["不相关"*30, pair, pair]},
                               {"_novel_id":"b","examples":["www.example.com"*20]}]), "utf8")
    build(src, db)
    with pytest.raises(FileExistsError):
        build(src, db)
    assert not find(db, ["父亲","低头"], True)
    assert find(db, ["父亲","低头"]) == [("a",1,2,None,2,pair)]
    assert not find(db, ["父亲","钥匙"])


def test_cross_scale():
    def point(text,score):
        return SimpleNamespace(payload={"content":text},score=score)
    groups = [("a",[point("first",30),point("second",20)]),
              ("b",[point("another",0.8),point("first",0.7)])]
    hits = list(HybridSearchManager._alternate_sources(groups,0.3,5))
    assert [c for c,_ in hits] == ["a","b","a"]
