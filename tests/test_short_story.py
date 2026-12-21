import pytest
from tools.short_story import check, main


def test_continuity():
    notes = [{"原句":"取卡", "分钟":1, "交接":"卡|柜台|甲", "获知":"甲|到期"},
             {"原句":"还卡", "分钟":2, "交接":"卡|甲|乙", "使用信息":"甲|到期", "旧句":"交卡"}]
    assert check("取卡还卡", notes, "交卡") == []
    notes[1].update(分钟=0, 交接="卡|乙|甲", 使用信息="乙|到期")
    assert len(check("取卡还卡", notes)) == 4


@pytest.mark.parametrize("notes", [[], {}, [None], [{"分钟": True,"原句":"甲"}],
                                    [{"原句":"甲","交接":"卡|甲"}], [{"原句":"甲","获知":"甲"}]])
def test_bad_input(notes):
    with pytest.raises(ValueError):
        check("甲", notes)


def test_quotes():
    assert len(check("甲甲乙丙", [{"原句":s} for s in "甲丙乙丁"])) == 3


def test_excludes_record(tmp_path, monkeypatch):
    story = tmp_path / "05.md"
    story.write_text("甲\n## 创作记录\n乙", encoding="utf8")
    notes = tmp_path / "事件.json"
    notes.write_text('[{"原句":"乙"}]', encoding="utf8")
    monkeypatch.setattr("sys.argv", ["check", str(story), str(notes)])
    assert main() == 1
