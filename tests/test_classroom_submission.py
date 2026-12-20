from zipfile import ZipFile

import pytest

from tools import classroom_zip as z
from tools import classroom_doctor as doctor


def sample():
    parts = ["背面的字，先放一条线索，最后付出代价做了决定。\n环境验证：检查了端口\n架构解释：写手参考命中段落",
             "门响了三次。" * 30 + "\n## 鉴赏建议\n门响了三次。建议删去第二次。\n## 使用记录\n写手：助手\n入库对照：尚未完成\n检索：未执行",
             "初稿原句：门响了三次。\n我的决定：保留\n理由：这是约定\n排错复测：检查地址后复查\n改进设计：显示来源",
             "# 定稿\n" + "她把证放回去了。" * 230]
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
    data[z.FILES[3]] = data[z.FILES[1]].split(b"##")[0]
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
