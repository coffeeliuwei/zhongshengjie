from zipfile import ZipFile

import pytest

from tools import classroom_zip as z
from tools import classroom_doctor as doctor


def sample():
    parts = ["背面的字，先放一条线索，最后付出代价做了决定。",
             "门响了三次。" * 30 + "\n## 鉴赏建议\n门响了三次。建议删去第二次。\n## 使用记录\n写手：助手，检索：未执行",
             "初稿原句：门响了三次。\n我的决定：保留\n理由：这是约定",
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
