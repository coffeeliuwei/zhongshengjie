"""Guard the eight-session student route and offline cleaning fallback."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def test_student_route():
    home = DOCS / "实训指导书_学生版.md"
    contents = home.read_text(encoding="utf8")
    lessons = sorted(DOCS.glob("实训一_0*.md"))
    assert len(lessons) == 8
    for i, page in enumerate(lessons):
        assert page.name in contents
        body = page.read_text(encoding="utf8")
        assert home.name in body and "~~~mermaid" in body
        assert body.count("~~~") % 2 == body.count("```") % 2 == 0
        if i < 7:
            assert lessons[i + 1].name in body.splitlines()[-1]
        for ref in re.findall(r"\]\(([^)]+)\)", body):
            if "://" not in ref:
                assert (DOCS / ref.split("#")[0]).exists(), (page, ref)


def test_offline_preview_without_setup(tmp_path, monkeypatch):
    from tools import preview_books
    source = tmp_path / "sample.txt"
    data = (DOCS / "安装样例/真实书摘/红楼.txt").read_bytes()
    source.write_bytes(data)
    monkeypatch.setattr(preview_books, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["preview_books", str(source)])
    preview_books.main()
    assert (tmp_path / ".classroom-books/preview/clean/sample.txt").stat().st_size
    assert source.read_bytes() == data
    assert not (tmp_path / ".course").exists()


def test_dialogue_route_and_images():
    for page in DOCS.glob("实训一_0*.md"):
        body = page.read_text(encoding="utf8")
        turns = [int(n) for n in re.findall(r"^### 对话 (\d+)", body, re.M)]
        assert len(turns) >= 5 and turns == list(range(1, len(turns)+1)), page
        for anchor in ("why", "do", "try"):
            assert f'<a id="{anchor}"></a>' in body
        for image in re.findall(r"!\[[^\]]*\]\((images/[^)]+)\)", body):
            assert (DOCS / image).read_bytes().startswith(b"\x89PNG")


def test_course_preview_blocks_stale_selection(tmp_path, monkeypatch, capsys):
    import json
    import pytest
    from types import SimpleNamespace
    q = pytest.importorskip("qdrant_client")
    from tools import course_choices as tool

    url = "http://127.0.0.1:19331"
    folder = tmp_path / ".course"
    (folder / "books").mkdir(parents=True)
    (folder / "library").mkdir()
    (folder / "library/instance.json").write_text(
        json.dumps(dict(url=url, collection="book_lab_" + "a"*32)), encoding="utf8")
    path = folder / "books/甲.txt"
    path.write_text("第一次试读", encoding="utf8")
    monkeypatch.setattr(tool, "ROOT", tmp_path)
    monkeypatch.setattr(tool, "get_qdrant_url", lambda: url)
    monkeypatch.setattr(q, "QdrantClient", lambda **kw: SimpleNamespace(
        collection_exists=lambda name: True, close=lambda: None))
    calls = []

    def route(action, data, cmd):
        calls.append(action)
        return SimpleNamespace(message="甲", success=True, data={"candidates_count": 1})

    monkeypatch.setattr(tool, "IntentRouter", lambda: SimpleNamespace(route=route))
    monkeypatch.setattr(sys, "argv", ["choices", str(path), "--preview"])
    tool.main()
    token = re.search(r"预览标识 (\w+)", capsys.readouterr().out)[1]
    monkeypatch.setattr(sys, "argv", ["choices", str(path), "--select", "1", "--token", token])
    path.write_text("替换了文件", encoding="utf8")
    with pytest.raises(SystemExit):
        tool.main()
    assert "confirm_technique" not in calls
    path.write_text("第一次试读", encoding="utf8")
    tool.main()
    assert calls.count("confirm_technique") == 1
