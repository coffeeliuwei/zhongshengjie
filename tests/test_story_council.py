import pytest
from tools.story_council import exchange, audit
from tools.story_state import project


def test_council_independent_and_complete():
    p = [f"思路{i}" for i in range(5)]
    c = [f"质询P{(i+1)%5}，接纳建议{i}" for i in range(5)]
    prompts = {**exchange("问题"), **exchange("问题", p), **exchange("问题", p, c)}
    tasks = {k: dict(会话=k, 输入=v, 输出=result)
             for (k,v),result in zip(prompts.items(), p+c+["采纳C3"])}
    assert audit(tasks)["会话数"] == 11
    for k, field, bad in [("C0", "会话", "P0"), ("C1", "输出", "没有回应"),
                           ("D0", "输入", "没收到提案"), ("P2", "输出", "")]:
        with pytest.raises(ValueError):
            audit({**tasks,k:{**tasks[k],field:bad}})
    with pytest.raises(ValueError):
        exchange("问题", p[:4])


def test_state_stale_handoff_and_limited_view(tmp_path):
    (tmp_path/"1.md").write_text("她拿了铜牌。",encoding="utf8")
    (tmp_path/"2.md").write_text("他接过铜牌。",encoding="utf8")
    one = dict(章=1, 文件="1.md", 类别="持有", 对象="铜牌", 值="青", 原句="她拿了铜牌", 可见角色=["青"])
    two = dict(章=2, 文件="2.md", 类别="持有", 对象="铜牌", 从="青", 值="淮", 原句="他接过铜牌")
    assert project(tmp_path,[one,two],2,"青")[0]["值"] == "青"
    assert project(tmp_path,[one,two],3,"青") == []
    assert project(tmp_path,[one,two],3)[0]["值"] == "淮"
    assert not project(tmp_path,[dict(one, 文件="missing.md")],1)
    with pytest.raises(ValueError):
        project(tmp_path,[one,dict(two,从="别人")],3)
    (tmp_path/"1.md").write_text("前文已改",encoding="utf8")
    with pytest.raises(ValueError):
        project(tmp_path,[one,two],3)


@pytest.mark.parametrize("field",["人物","世界","关系"])
def test_change_requires_prior_cause(tmp_path, field):
    (tmp_path/"1.md").write_text("停航前。公告贴出。停航后。",encoding="utf8")
    a = dict(章=1, 文件="1.md", 类别=field, 对象="状态", 值="旧", 原句="停航前")
    b = dict(a, 从="旧", 值="新", 原句="停航后")
    with pytest.raises(ValueError):
        project(tmp_path,[a,b],2)
    assert project(tmp_path,[a,dict(b,诱因="公告贴出")],2)[0]["值"]=="新"


def test_original_reading_requires_exact_evidence(tmp_path):
    from tools.story_state import check_recall
    (tmp_path/"1.md").write_text("录音中报潮位一点二五。", encoding="utf-8")
    event = dict(章=1, 文件="1.md", 类别="原始记录", 对象="首次潮位", 值="一点二五",
                 原句="录音中报潮位一点二五。", 可见角色=["沈青"])
    state = project(tmp_path, [event], 12, "沈青")
    assert check_recall(state, ["首次潮位"], "潮位二点四七。")
    assert not check_recall(state, ["首次潮位"], "潮位一点二五。")
    assert not check_recall(state, [], "这一章没有提到潮位")
    hidden = project(tmp_path, [event], 12, "陈主任")
    assert "一点二五" not in str(check_recall(hidden, ["首次潮位"], ""))
    with pytest.raises(ValueError):
        project(tmp_path, [dict(event, 值="二点四七")], 12)
    with pytest.raises(ValueError):
        project(tmp_path, [event, dict(event, 从="一点二五")], 12)


def test_one_off_events_use_only_confirmed_past(tmp_path):
    from tools.story_state import check_plan
    (tmp_path/"27.md").write_text("末班船昨日解缆。", encoding="utf8")
    e = dict(章=27, 文件="27.md", 类别="一次事件", 对象="末班船开航",
             值="已开航", 原句="末班船昨日解缆")
    assert not check_plan(project(tmp_path, [e], 27), ["末班船开航"])
    state = project(tmp_path, [e], 29)
    assert "第27章" in check_plan(state, ["末班船开航"])[0]
    assert not check_plan(state, ["渡口关灯"])
    with pytest.raises(ValueError, match="已在"):
        project(tmp_path, [e, dict(e, 从="已开航")], 29)
