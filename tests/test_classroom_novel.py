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
            (folder/f"{n}.md").write_text(f"第{n}次找手套。" + "她没有下车。"*300, encoding="utf8")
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

def test_agent_replies_across_sessions(tmp_path, monkeypatch):
    monkeypatch.setattr(novel, "verified_book", lambda folder: BOOK)
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("不能等终端输入"))
    folder = tmp_path / ".course" / "novel"
    def reply(**fields):
        novel.run(tmp_path, answers=fields)

    for start in range(1, 31, 5):
        initial = dict(书名="工具箱", 构思="违规借用", 技法="用动作代替解释") if start == 1 else {}
        reply(从章=start, 目标="核查钥匙", 写手="剑尘", 回查词="钥匙", **initial)
        assert novel.load(folder / "接力.json")["章"] == start
        for n in range(start, start+5):
            packet = novel.scene(folder, n, "钥匙")
            assert packet["章"] == n and packet["截止"] == start+4
            assert packet["技能"] == "novelist-jianchen"
            assert all(r["章"] < n for r in packet["近期"] + packet["命中"])
            (folder / f"{n:02}.md").write_text(
                f"钥匙第{n}次交接。"+chr(0x5000+n)*1500, encoding="utf8")
        reply(确认到=start+4, 决定="保留交接")
        with pytest.raises(ValueError, match="确认章号"):
            reply(确认到=start+4, 决定="重复")
    reply(项目使用="第3章对第26章", 取舍="保留交接", 原句="钥匙第3次交接。")
    assert not relay_notes((folder / "05-自由创作.md").read_text("utf8"), BOOK)


def test_long_course_entry_in_all_clients():
    root = novel.ROOT
    for client in (".agents", ".workbuddy", ".codebuddy"):
        entry = root / client / "skills/zhongshengjie-novel-workflow/SKILL.md"
        text = entry.read_text(encoding="utf-8-sig")
        assert "skills/novel/course-long.md" in text
        assert "独立短篇和 05" not in text
    protocol = (root / "skills/novel/course-long.md").read_text(encoding="utf8")
    for flag in ("--status", "--scene", "--reply", "--source", "--recheck"):
        assert flag in protocol


def test_last_batch_reports_exact_shortfall(tmp_path):
    folder = tmp_path / ".course" / "novel"
    folder.mkdir(parents=True)
    novel.save(folder / "进度.json", dict(书名="测试", 起章=1, 末章=30, 确认=[],
                                     任务=dict(截止=30, 命中=[])))
    for n in range(1, 31):
        size = 1431 if n == 21 else 1503
        (folder / f"{n:02}.md").write_text(f"{n:02}" + "风" * (size-2), encoding="utf8")
    with pytest.raises(ValueError, match="第21章正文 1431 字，还差 69 字"):
        novel.run(tmp_path, answers=dict(确认到=30, 决定="测试"))
    assert not novel.load(folder / "进度.json")["确认"]

def test_export_without_live_database(tmp_path):
    folder = tmp_path / ".course" / "novel"
    folder.mkdir(parents=True)
    library = folder.parent / "library"
    library.mkdir()
    novel.save(library / "instance.json", dict(collection="book_lab_" + "a"*32))
    novel.save(library / "personal.json", dict(环境=dict(练习库="a"*12), 自选书=BOOK))
    rows = []
    for n in range(1, 31):
        body = f"她走过第{n}扇门，" + "雨落在手背上。" * 250
        (folder / f"{n:02}.md").write_text(body, encoding="utf8")
        rows.append(dict(章=n, 决定="保留雨声", 回查=[]))
    rows[-1]["回查"] = [dict(章=1, 原句="她走过第1扇门")]
    data = dict(书名="门", 构思="回家", 章节=rows, 项目使用="核对", 取舍="删对白",
                原句="雨落在手背上。", 技法="物件")
    novel.save(folder / "记录.json", data)
    path = novel.export(tmp_path)
    text = path.read_text("utf8")
    assert not relay_notes(text, BOOK)
    packed = text + "\n\n![自由创作中的助手建议](images/agent.png)\n"
    assert not relay_notes(packed.replace("\n", "\r\n"), BOOK)
    assert relay_notes(packed + "篡改", BOOK)
    assert relay_notes(text.replace("第4扇门", "第四扇门"), BOOK)
    (folder / "记录.json").rename(folder / "本书记录.json")
    assert novel.export(tmp_path) != path
    novel.save(folder / "记录.json", data)
    with pytest.raises(ValueError, match="两份"):
        novel.export(tmp_path)
    (folder / "记录.json").unlink()
    (folder / "本书记录.json").rename(folder / "记录.json")
    rows[-1]["回查"][0]["章"] = 30
    novel.save(folder / "记录.json", data)
    with pytest.raises(ValueError, match="回查"):
        novel.export(tmp_path)
    with pytest.raises(ValueError):
        novel.local(tmp_path, "../elsewhere")


def test_partial_book_readback(tmp_path):
    folder = tmp_path / ".course" / "novel"
    folder.mkdir(parents=True)
    (folder / "01.md").write_text("湿片还在绳上。", encoding="utf8")
    (folder / "02.md").write_text("他拿来一只相机。", encoding="utf8")
    data = dict(章节=[dict(章=1, 决定="保留", 回查=[]),
                    dict(章=2, 决定="换新卷", 回查=[dict(章=1, 原句="湿片还在绳上。")])])
    assert len(novel.read_chapters(tmp_path, data)[1]) == 2
    (folder / "01.md").write_text("底片丢了。", encoding="utf8")
    with pytest.raises(ValueError, match="回查"):
        novel.read_chapters(tmp_path, data)
