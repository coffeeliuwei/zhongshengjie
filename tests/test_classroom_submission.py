from zipfile import ZipFile

import pytest

from tools import classroom_zip as z
from tools import classroom_doctor as doctor


def sample():
    parts = ["背面的字，先放一条线索，最后付出代价做了决定。\n环境验证：检查了端口\n架构解释：写手参考命中段落",
             "## 第一章\n" + "门响了三次。" * 30 + "\n## 第二章\n他没见过她。\n## 第三章\n他没有归还。" + "\n## 鉴赏建议\n门响了三次。建议删去第二次。\n## 使用记录\n写手：助手\n入库对照：尚未完成\n检索：未执行",
             "初稿原句：门响了三次。\n我的决定：保留\n理由：这是约定\n排错复测：检查地址后复查\n改进设计：显示来源\n第一章证据：她收起了证件。\n第二章证据：他发现了折痕。\n第三章证据：她把证放回去了。\n跨章复核：核对证件位置",
             "# 定稿\n## 第一章\n" + "她收起了证件。" * 170 +
             "\n## 第二章\n" + "他发现了折痕。" * 170 +
             "\n## 第三章\n" + "她把证放回去了。" * 150,
             "# 海边的灯塔\n" + "".join(f"## 第{i}章 海风\n第{i}次值班。" + "守塔人推开了门。" * 250 + "\n" for i in range(1, 31)) +
             "\n## 创作记录\n我的构思：最后一班船\n项目使用：写手比较\n我的取舍：保留动作\n作品原句：守塔人推开了门。"]
    return {n: t.encode("utf8") for n, t in zip(z.FILES, parts)}


def test_round_trip(tmp_path):
    dest = tmp_path / "样例.zip"
    for name, data in sample().items():
        (tmp_path / name).write_bytes(data)
    z.pack(tmp_path, dest)
    assert z.check(dest) == []
    before = dest.read_bytes()
    (tmp_path / z.FILES[0]).write_text(" ", encoding="utf8")
    with pytest.raises(ValueError):
        z.pack(tmp_path, dest)
    assert dest.read_bytes() == before
    with ZipFile(dest, "a") as archive:
        archive.writestr("extra", "x")
    with pytest.raises(ValueError):
        z.check(dest)


def test_review_mismatches():
    data = sample()
    data[z.FILES[3]] = data[z.FILES[1]].split("## 鉴赏建议".encode())[0]
    data[z.FILES[2]] = "初稿原句：找不到".encode()
    notes = " ".join(z.review(data))
    assert all(word in notes for word in ("相同", "理由", "逐字", "篇幅"))
    data[z.FILES[1]] = b"test"
    assert any("检索" in n for n in z.review(data))


def test_doctor_without_docker(monkeypatch, tmp_path):
    monkeypatch.setattr(doctor, "engine_ready", lambda: False)
    issues = doctor.diagnose(tmp_path)
    assert "Docker Linux 引擎" in issues and "配置或数据库" in issues

def test_technical_notes_are_scoped_and_advisory(tmp_path):
    data = sample()
    data[z.FILES[0]] = data[z.FILES[0]].replace("环境验证：检查了端口".encode(), b"")
    data[z.FILES[1]] = "入库对照：在正文中\n".encode() + data[z.FILES[1]].replace(
        "入库对照：尚未完成".encode(), "入库对照：  ".encode())
    data[z.FILES[2]] = data[z.FILES[2]].split("改进设计".encode())[0]
    for name, content in data.items():
        (tmp_path / name).write_bytes(content)
    out = tmp_path / "模拟.zip"
    z.pack(tmp_path, out)
    notes = z.check(out)
    for number, field in (("01", "环境验证"), ("02", "入库对照"), ("03", "改进设计")):
        assert any(note.startswith(number) and field in note for note in notes)


def test_personal_roundtrip(tmp_path, monkeypatch):
    import json
    data = sample()
    data[z.FILES[1]] += "\n书源：公版作品第六回\n下载页面：https://example.org/book\n清洗对照：保留短句".encode()
    data[z.FILES[2]] += "\n借鉴判断：保留动作\n定稿对应句：她把证放回去了。".encode()
    for name, body in data.items():
        (tmp_path / name).write_bytes(body)
    dest = tmp_path / "个人.zip"
    z.pack(tmp_path, dest, tmp_path)
    assert z.check(dest, evidence=True)
    receipt = {label: dict.fromkeys(keys, "实测") for label, keys in z.FIELDS.items()}
    receipt["环境"].update(主机端口=16512, Docker映射="16512→6333", 练习库="123456abcdef", 向量维数=1024)
    receipt["自选书"].update(练习库="123456abcdef", 原字数=15000, 清洗字数=13000, 合格段数=35,
                         去重段数=34, 本批原有=12, 新增=0, 回读=12, 段号=5, 相似度=0.6)
    (tmp_path / "instance.json").write_text(json.dumps({
        "collection": "book_lab_" + "0"*20 + "123456abcdef", "url": "http://127.0.0.1:16512"}))
    record = tmp_path / "personal.json"
    record.write_text(json.dumps(receipt))
    z.pack(tmp_path, dest, tmp_path)
    assert "docker.png" in str(z.check(dest, evidence=True))
    for label, image in zip(z.SHOTS, ["docker-container.png", "docker-get.png", "docker-wsl.png", "q-list.png", "q-one.png", "q-empty.png"]):
        (tmp_path / (label + ".png")).write_bytes((z.ROOT / "docs/images/实训一" / image).read_bytes())
    z.pack(tmp_path, dest, tmp_path)
    assert "指导书原图" in str(z.check(dest, evidence=True))
    monkeypatch.setattr(z, "ROOT", tmp_path)
    assert any("本机接力" in note for note in z.check(dest, evidence=True))
    import hashlib
    target = tmp_path / z.FILES[4]
    trace = "\n## 本机接力\n练习库：123456abcdef｜版本：实测｜段号：5\n"
    for first in range(1, 31, 5):
        bodies = [f"第{i}次值班。" + "守塔人推开了门。" * 250 for i in range(first, first+5)]
        stamp = hashlib.sha256("\n\n".join(bodies).encode()).hexdigest()[:16]
        trace += f"第{first}至{first+4}章｜云溪｜回查{int(first > 1)}｜守塔人｜{stamp}｜留住值班记录\n"
    target.write_text(target.read_text(encoding="utf8")+trace, encoding="utf8")
    z.pack(tmp_path, dest, tmp_path)
    assert not z.check(dest, evidence=True)
    with ZipFile(dest) as archive:
        assert set(archive.namelist()) == set(z.FILES) | z.PICTURES
        for key, (idx, _) in z.SHOTS.items():
            assert f"](images/{key}.png)".encode() in archive.read(z.FILES[idx])
            assert archive.read(f"images/{key}.png") == (tmp_path / f"{key}.png").read_bytes()
    assert (tmp_path / z.FILES[0]).read_bytes() == data[z.FILES[0]]
    receipt["自选书"]["新增"] = 9
    record.write_text(json.dumps(receipt))
    z.pack(tmp_path, dest, tmp_path)
    assert "回读" in str(z.check(dest, evidence=True))
    receipt["环境"]["练习库"] = "000000000000"
    record.write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        z.pack(tmp_path, dest, tmp_path)


def test_docker_scoped_summary(monkeypatch):
    from tools.book_lab import docker_facts
    import subprocess
    from types import SimpleNamespace
    def run(cmd, **kwargs):
        return SimpleNamespace(stdout={"version": "28.1.0", "ps":
            "abcde1234567 127.0.0.1:16512->6333/tcp", "inspect": "volume"}[cmd[1]])
    monkeypatch.setattr(subprocess, "run", run)
    facts = docker_facts(16512, "one")
    assert facts["数据挂载"] == "volume" and "abcde1234567" not in str(facts)
    assert facts["容器摘要"] != docker_facts(16512, "two")["容器摘要"]
    assert docker_facts(6333, "one")["Docker映射"] == "未核实"

def test_chapter_cross_checks():
    data = sample()
    data[z.FILES[2]] = data[z.FILES[2]].replace("她收起了证件。".encode(), "他发现了折痕。".encode())
    assert any("第一章证据" in note for note in z.review(data))
    data[z.FILES[3]] = data[z.FILES[3]].replace("## 第二章".encode(), "## 第三章".encode())
    assert any("按顺序" in note for note in z.review(data))

def test_free_story_required(tmp_path):
    data = sample()
    path = tmp_path / "旧版.zip"
    with ZipFile(path, "w") as archive:
        for name in z.FILES[:-1]:
            archive.writestr(name, data[name])
            (tmp_path / name).write_bytes(data[name])
    before = path.read_bytes()
    with pytest.raises(ValueError, match="05-自由创作"):
        z.check(path)
    with pytest.raises(ValueError, match="05-自由创作"):
        z.pack(tmp_path, path)
    assert path.read_bytes() == before
    data[z.FILES[4]] = data[z.FILES[3]]
    notes = " ".join(z.review(data))
    assert "重合" in notes and "创作记录" in notes and "作品原句" in notes

def test_real_folder_links_and_duplicates(tmp_path):
    for n, content in sample().items():
        (tmp_path / n).write_bytes(content)
    folder = tmp_path / "images"
    folder.mkdir()
    image = (z.ROOT / "docs/images/实训一/docker-container.png").read_bytes()
    for name in ("docker.png", "query.png"):
        (folder / name).write_bytes(image)
    out = tmp_path / "test.zip"
    z.pack(tmp_path, out)
    assert "完全相同" in str(z.check(out, evidence=True))
    with ZipFile(out) as archive:
        data = {n: archive.read(n) for n in archive.namelist()}
    data[z.FILES[1]] = data[z.FILES[1]].replace(b"images/query.png", b"missing.png")
    assert "缺少相对图片链接" in str(z.picture_notes(data))


def test_verify_personal_reads_live_version(tmp_path):
    from tools.book_lab import verify_personal, point_id
    from types import SimpleNamespace
    from unittest.mock import Mock
    import json
    version = "a" * 64
    name = "book_lab_" + "1" * 32
    (tmp_path / (version + ".json")).write_text("{}")
    stats = dict(版本=version[:16], 练习库=name[-12:], 段号=1, 命中="实际内容", 问题="查找", 相似度=0.55)
    (tmp_path / "personal.json").write_text(json.dumps({"自选书": stats}))
    db = Mock()
    row = SimpleNamespace(id=point_id(version, 0), payload=dict(source="书", segment=1,
                          version=version, text="实际内容"))
    db.retrieve.return_value = [row]
    verify_personal(db, name, tmp_path)
    db.retrieve.assert_called_once_with(name, ids=[row.id], with_payload=True, with_vectors=False)
    row.payload["text"] = "其他内容"
    with pytest.raises(ValueError, match="不一致"):
        verify_personal(db, name, tmp_path)


def test_free_chapters():
    def story(n):
        return ''.join(f'## 第{i}章\n第{i}天的故事。' + '海'*1500 + '\n' for i in range(1, n+1))
    assert z.original_chapter_notes(story(29))
    assert not z.original_chapter_notes(story(30).replace('第30章', '第三十章'))
    assert not z.original_chapter_notes(story(31))
    assert z.original_chapter_notes(story(30).replace('第12章', '第13章'))
    assert z.original_chapter_notes(story(30).replace('第20天的故事。' + '海'*1500, ''))
    assert z.original_chapter_notes(story(30).replace('第20天的故事。', '第21天的故事。'))


def test_free_length_is_per_chapter():
    def story(size):
        return "".join(f"## 第{i}章 长标题\n" + chr(0x4e00+i)*(size if i == 12 else 1600)
                       + "，。 \n" for i in range(1, 31))
    assert not z.original_chapter_notes(story(1500))
    assert z.original_chapter_notes(story(1499)) == [
        "05 第12章正文 1499 字，还差 1 字，每章至少 1500 字"]
