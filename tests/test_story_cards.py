import sqlite3
import json
from contextlib import closing
import pytest
import numpy as np
from tools.story_cards import build, candidates, normalized, readonly, rerank, search
from tools.story_evidence import build as ingest


def test_signals():
    assert not list(candidates("握着他的手，一直沉默"))
    assert not list(candidates("沉默"+"风"*100+"低头"))
    assert normalized("（图）目录（图）") == ""
    assert normalized("他&#13;走了") == "他 走了"


def test_private_snapshot(tmp_path):
    source = tmp_path/"sample.json"
    db, target = tmp_path/"examples", tmp_path/"cards"
    source.write_text(json.dumps([{"_novel_id":"a","examples":["父亲沉默了，低头收好报纸。"*6]}]))
    ingest(source, db)
    build(db, target)
    with pytest.raises(FileExistsError):
        build(db, target)
    with closing(readonly(target)) as conn:
        assert search(conn,"人物",["父亲"])[0][:5] == ("a",1,1,"沉默","低头")
        assert not search(conn,"人物",["老师"])
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("DELETE FROM cards")


def test_rank():
    class Encoder:
        def encode(self,texts,**kwargs):
            return np.array([[int(t=="b"),int(t!="b")] for t in texts])
    assert rerank([("a",),("b",)],"b",Encoder())[0] == ("b",)
