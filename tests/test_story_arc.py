import pytest
from tools.story_arc import brief


def fixture(root):
    rows = []
    for n, text in enumerate(["小乔收好车票。", "车票寄到了。", "第三章", "结局"], 1):
        (root / f"{n}.md").write_text(text, encoding="utf8")
        rows.append(dict(章=n, 文件=f"{n}.md"))
    plan = dict(性格="怕欠人情，抢先买票", 章节=[dict(压力="没钱补票", 时限="今晚")] * 4,
                伏笔=[dict(词="车票", 起=1, 收=4, 回响=[3])])
    return rows, plan


def test_arc_reads_only_prior_text_and_marks_candidates(tmp_path):
    rows, plan = fixture(tmp_path)
    (tmp_path/"4.md").unlink()
    assert not brief(tmp_path, rows, plan, 1)["前文候选"]
    assert not brief(tmp_path, rows, plan, 2)["待核"]
    assert "别提前" in brief(tmp_path, rows, plan, 3)["待核"][0]
    result = brief(tmp_path, rows, plan, 4)
    assert [h["章"] for h in result["前文候选"]] == [1, 2]
    assert "兑现" in result["待核"][0]
    (tmp_path/"1.md").write_text("已改稿", encoding="utf8")
    assert "找不到" in brief(tmp_path, rows, plan, 4)["待核"][0]


def test_arc_invalid_data(tmp_path):
    rows, plan = fixture(tmp_path)
    with pytest.raises(ValueError):
        brief(tmp_path, rows + rows, plan, 3)
    with pytest.raises(ValueError):
        brief(tmp_path, rows[1:], plan, 4)
    rows[0]["文件"] = str(tmp_path.parent)
    with pytest.raises(ValueError):
        brief(tmp_path, rows, plan, 4)
    plan["伏笔"][0]["收"] = 1
    with pytest.raises(ValueError):
        brief(tmp_path, rows, plan, 1)


def test_arc_respects_restricted_sources(tmp_path):
    rows, plan = fixture(tmp_path)
    rows[1]["可见角色"] = ["小乔"]
    assert [x["章"] for x in brief(tmp_path, rows, plan, 4)["前文候选"]] == [1]
    rows[0]["可见角色"] = []
    with pytest.raises(ValueError, match="缺少"):
        brief(tmp_path, rows, plan, 4)


def test_precise_anchor_survives_later_mentions(tmp_path):
    rows, plan = fixture(tmp_path)
    p = tmp_path / "1.md"
    p.write_text("下雨就还我。" + "走" * 120 + "车票入袋。", encoding="utf8")
    plan["伏笔"][0]["原句"] = "下雨就还我。"
    result = brief(tmp_path, rows, plan, 4)
    assert result["前文候选"][0]["起"] == 0
    p.write_text("下雨就还我。" * 2, encoding="utf8")
    assert "不唯一" in brief(tmp_path, rows, plan, 4)["待核"][0]


def test_story_day_is_relative_to_deadline(tmp_path):
    rows, plan = fixture(tmp_path)
    plan["日程"] = dict(各章日序=[1, 6, 7, 8], 截止日=7, 事件="停航")
    for n, expected in enumerate(["还有6天", "还有1天", "就在今天", "已过1天"], 1):
        assert expected in brief(tmp_path, rows, plan, n)["主笔提示"][-1]
    plan["日程"]["各章日序"][1] = 8
    with pytest.raises(ValueError):
        brief(tmp_path, rows, plan, 3)
