import pytest

from tools.story_review import review
from tools.story_state import project


def setup_case(root):
    (root / "1.md").write_text("车票交给小林。", encoding="utf8")
    (root / "2.md").write_text("车票交给杜远。", encoding="utf8")
    one = dict(章=1, 文件="1.md", 类别="持有", 对象="车票", 值="小林", 原句="交给小林", 可见角色=["小林"])
    two = dict(one, 章=2, 文件="2.md", 原句="交给杜远", 从="小林", 值="杜远", 可见角色=["杜远"])
    return [one, two], [dict(对象="车票", 疑点=["车票丢了"], 核对词=["杜远"])]


def test_history_is_ordered_and_avoids_hidden_predecessors(tmp_path):
    events, _ = setup_case(tmp_path)
    assert [r["值"] for r in project(tmp_path, events, 3, history=["车票"])] == ["小林", "杜远"]
    rows = project(tmp_path, events, 3, "杜远", history=["车票"])
    assert len(rows) == 1 and "小林" not in str(rows)
    assert not project(tmp_path, events, 2, "杜远", history=["车票"])
    events[1]["来源摘要"] = rows[0]["来源摘要"]
    (tmp_path / "2.md").write_text("并没有交给杜远。", encoding="utf8")
    with pytest.raises(ValueError, match="来源版本"):
        project(tmp_path, events, 3, history=["车票"])


def test_draft_and_evidence_must_match(tmp_path):
    events, rules = setup_case(tmp_path)
    draft = "天亮。车票丢了。"
    run = lambda text, changes=None: review(tmp_path, events, 3, text, rules, changes)
    proposal = dict(run(draft), 修改=[dict(原文="车票丢了", 改文="车票在杜远手上")])
    assert run(draft, proposal)["候选"] == "天亮。车票在杜远手上。"
    assert "候选" not in run(draft + "冷。", proposal)
    (tmp_path / "1.md").write_text("昨天车票交给小林。", encoding="utf8")
    assert "候选" not in run(draft, proposal)


@pytest.mark.parametrize("bad", [
    [], [None], [dict(原文="下雨", 改文="杜远")],
    [dict(原文="车票丢了", 改文="杜远")],
    [dict(原文="听说车票丢了", 改文="车票丢了，杜远在找")],
    [dict(原文="听说车票丢了", 改文="在杜远手中"), dict(原文="车票丢了。", 改文="在杜远手中。")],
])
def test_bad_edits_do_not_return_partial_text(tmp_path, bad):
    events, rules = setup_case(tmp_path)
    args = (tmp_path, events, 3, "听说车票丢了。下雨，车票丢了！", rules)
    record = review(*args)
    assert len(record["疑点"]) == 2
    assert "候选" not in review(*args, dict(record, 修改=bad))


def test_deadline_without_prespecified_bad_number(tmp_path):
    events, _ = setup_case(tmp_path)
    rule = dict(对象="车票", 日程=dict(今天=6, 事件日=7, 线索=["停航"]),
                核对词=["明天"], 保留=["早班照旧"])
    draft = "十二天后下雨。早班照旧，十二天后停航。"
    args = tmp_path, events, 3, draft, [rule]
    record = review(*args)
    assert [v["词"] for v in record["疑点"]] == ["十二天后"]
    proposal = dict(record, 修改=[dict(原文="十二天后", 改文="明天")])
    assert "候选" not in review(*args, proposal)  # 两处十二天后，不能盲改
    proposal["修改"] = [dict(原文="十二天后停航", 改文="明天停航")]
    assert review(*args, proposal)["候选"].endswith("明天停航。")
    proposal["修改"] = [dict(原文="早班照旧，十二天后", 改文="明天")]
    assert "候选" not in review(*args, proposal)
    assert not review(tmp_path, events, 3, "早班照旧，1天后停航。", [rule])["疑点"]
