"""Offline checks using a disposable classroom tree."""
from pathlib import Path
import shutil
import subprocess
import pytest
from tools.check_skills import ROOT, check


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "课堂项目"
    for folder in ("skills/novel", ".agents/skills", ".codebuddy/skills", ".workbuddy/skills"):
        for src in (ROOT / folder).glob("*/SKILL.md"):
            dst = root / src.relative_to(ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    for route in ("skills/novel/short-story.md", "skills/novel/course-long.md",
                  "skills/novel/novel-workflow/阶段参考.md"):
        shutil.copyfile(ROOT / route, root / route)
    return root


def test_missing_route(project):
    (project / "skills/novel/short-story.md").unlink()
    assert check(project) == 1


def test_download(project):
    assert check(project) == 0


@pytest.mark.parametrize("folder", [".codebuddy/skills", ".workbuddy/skills"])
def test_zip_missing(project, folder):
    target = next((project / folder).glob("*/SKILL.md"))
    target.unlink()
    assert check(project, repair=True) == 1
    assert not target.exists()


def test_broken_link(project):
    target = next((project / ".agents/skills").glob("*/SKILL.md"))
    text = target.read_text(encoding="utf8").replace("../../../", "../../")
    target.write_text(text, encoding="utf8")
    assert check(project, repair=True) == 1
    assert target.read_text(encoding="utf8") == text


@pytest.mark.skipif(not shutil.which("git"), reason="Git unavailable")
def test_repair_preserves_existing(project):
    def git(*args):
        subprocess.run(["git", *args], cwd=project, check=True)
    git("init")
    git("add", "-f", ".")
    git("-c", "user.name=Lab", "-c", "user.email=lab@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-m", "fixture")
    first, second, *_ = (project / ".agents/skills").glob("*/SKILL.md")
    first.unlink()
    with second.open("a", encoding="utf8") as f:
        f.write("课堂笔记")
    assert check(project, repair=True) == 0
    assert first.is_file()
    assert second.read_text(encoding="utf8").endswith("课堂笔记")
