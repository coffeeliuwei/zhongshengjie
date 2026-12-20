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
