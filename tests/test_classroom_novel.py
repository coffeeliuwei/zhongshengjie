import pytest

from tools import classroom_novel as novel
from tools.classroom_zip import relay_notes
from tools.story_voice import scan, advice

BOOK = dict(练习库="a"*12, 版本="b"*16, 段号=3, 问题="怎样留线索", 命中="把手套挂在门边", 相似度=0.7)


def test_memory_collection(monkeypatch, tmp_path):
    q = pytest.importorskip("qdrant_client")
    from tools import book_lab
    client = q.QdrantClient(":memory:")
    name = "book_lab_" + "a"*32
    version = "b"*64
    url = "http://127.0.0.1:16333"
    client.create_collection(name, vectors_config=q.models.VectorParams(size=4, distance=q.models.Distance.COSINE))
    client.upsert(name, [q.models.PointStruct(id=book_lab.point_id(version, 2), vector=[1., 0., 0., 0.],
                  payload=dict(version=version, segment=3, source="练习书", text=BOOK["命中"]))])
    novel.save(tmp_path / "personal.json", dict(自选书=BOOK))
    novel.save(tmp_path / "instance.json", dict(collection=name, url=url))
    novel.save(tmp_path / (version + ".json"), {})
    monkeypatch.setattr(book_lab, "get_qdrant_url", lambda: url)
    monkeypatch.setattr(q, "QdrantClient", lambda **kwargs: client)
    assert novel.verified_book(tmp_path) == BOOK


def answer(monkeypatch, *values):
    replies = iter(values)
    monkeypatch.setattr("builtins.input", lambda prompt: next(replies))


def test_student_workflow_resume_export_recheck(tmp_path, monkeypatch):
    monkeypatch.setattr(novel, "verified_book", lambda folder: BOOK)
    folder = tmp_path / ".course" / "novel"
    answer(monkeypatch, "41", "", "蓝线", "她要找回手套", "只用动作", "丢了手套", "", "手套")
    novel.run(tmp_path)
    packet = folder / "接力.json"
    novel.run(tmp_path)
    assert novel.load(packet)["章"] == 41
    for i in range(6):
        batch = novel.load(packet)
        if i:
            assert batch["命中"] and batch["命中"][0]["章"] >= 41
        for n in range(batch["章"], batch["截止"]+1):
            (folder/f"{n}.md").write_text(f"第{n}次找手套。" + "她没有下车。"*12, encoding="utf8")
        if i < 5:
            answer(monkeypatch, "保留手套，因为她害怕", "还给谁", "墨言", "手套")
        else:
            answer(monkeypatch, "换司机来开口", "对照41和70", "留住动作", "她没有下车。")
        novel.run(tmp_path)
    out = folder/"05-自由创作.md"
    body = out.read_text(encoding="utf8")
    assert not relay_notes(body, BOOK)
    assert relay_notes(body.replace("第45次", "第99次"), BOOK)
    assert relay_notes(body, dict(BOOK, 段号=2))
    (folder/"46.md").write_text("旧稿已经改过", encoding="utf8")
    with pytest.raises(ValueError, match="变化"):
        novel.run(tmp_path)
    answer(monkeypatch, "46", "重查", "玄一", "手套")
    novel.run(tmp_path, True)
    assert novel.load(packet)["章"] == 46
    assert out.read_text(encoding="utf8") == body


def test_voice_counts_chapters():
    chapters = ["她把票根压了两遍，压了两遍。她没有再去看那个门房。"]*3
    report = scan(chapters)
    assert report["覆盖"]["抹平纸角"] == [1, 2, 3]
    assert report["复现八字串"] and "3章" in advice(chapters)
