import pytest
from tools.chapter_continuity import replay


def chapter(root, n, *entries):
    f = root / f"{n}.md"
    f.write_text("。".join(e[0] for e in entries), encoding="utf8")
    return {"章":n,"文件":f.name,"事件":[dict(原句=q,动作=k,对象=a,值=v,**(opt[0] if opt else {}))
                                          for q,k,a,v,*opt in entries]}


def test_no_future(tmp_path):
    c = chapter(tmp_path,1,("甲读过名单","获知","甲","名单"))
    late = {"章":2,"文件":"missing.md"}
    assert replay(tmp_path,[c,late],before=2)["截至"] == 1
    d = chapter(tmp_path,2,("乙报出名单","引用","乙","名单"))
    assert len(replay(tmp_path,[c,d])["冲突"]) == 1


@pytest.mark.parametrize("initial,change,action",[
    ("性格","转变","表现"), ("持有","交接","使用"), ("位置","移动","在场")])
def test_change(tmp_path,initial,change,action):
    c = chapter(tmp_path,1,("此前","%s"%initial,"对象","旧"))
    d = chapter(tmp_path,2,("出现代价","获知","主角","风险"),
                ("终于改变",change,"对象","新",{"从":"旧","诱因":"出现代价"}),
                ("现在",action,"对象","新"))
    assert not replay(tmp_path,[c,d])["冲突"]
    del d["事件"][1]["诱因" if initial=="性格" else "从"]
    assert len(replay(tmp_path,[c,d])["冲突"]) == 2


def test_setup_and_payoff(tmp_path):
    c = chapter(tmp_path,1,("发现","埋设","印记","半月"))
    assert not replay(tmp_path,[c])["冲突"]
    assert replay(tmp_path,[c],final=True)["冲突"]
    d = chapter(tmp_path,2,("解释","回收","印记","印泥"))
    assert not replay(tmp_path,[c,d],final=True)["冲突"]
    (tmp_path/"1.md").write_text("改了",encoding="utf8")
    assert len(replay(tmp_path,[c,d])["冲突"]) == 2
    with pytest.raises(ValueError):
        replay(tmp_path,[dict(c, 文件="../other.txt")])


def test_speculation_is_not_knowledge(tmp_path):
    c = chapter(tmp_path,1,("猜测","推测","甲","司机身份"),("断言","引用","甲","司机身份"))
    result = replay(tmp_path,[c],before=3)
    assert len(result["复查"]) == 2
    assert len(result["冲突"]) == 1
    assert not result["状态"]["知情"]


def test_hundred_chapters_and_revisions(tmp_path):
    events = {
        1: ("甲获得钥匙","持有","钥匙","甲"),
        2: ("甲也叫老甲","别名","老甲","甲"),
        3: ("林桥不代签","性格","林桥","拒绝代签"),
        4: ("林桥发现暗号","埋设","暗号","三短一长",{"期限":90}),
        6: ("老甲交给乙","交接","钥匙","乙",{"从":"老甲"}),
        9: ("乙开柜","使用","钥匙","乙"),
        11: ("甲了解真相","获知","甲","真相"),
        12: ("乙假称知道真相","谎称","乙","真相"),
        19: ("乙又用钥匙","使用","钥匙","乙"),
        22: ("旧事闪回","倒叙","甲","钥匙"),
        29: ("老甲复述真相","引用","老甲","真相"),
        30: ("乙锁上门","使用","钥匙","乙"),
        40: ("老甲失忆","遗忘","老甲","真相"),
        50: ("甲重新获知","获知","甲","真相"),
        60: ("甲再说真相","引用","甲","真相"),
        89: ("揭开暗号","回收","暗号","联络方式"),
        100: ("乙归档","使用","钥匙","乙"),
    }
    rows = [chapter(tmp_path,n,events.get(n,(f"第{n}日拒签","表现","林桥","拒绝代签")))
            for n in range(1,101)]
    snapshots = {}
    for n in (30,100):
        baseline = replay(tmp_path,rows[:n],snapshots=snapshots,final=n==100)
        assert not baseline["冲突"] and not baseline["复查"]
        assert len(snapshots)==n//5
        assert baseline==replay(tmp_path,rows[:n],final=n==100)
    assert "真相" not in replay(tmp_path,rows,before=45,snapshots=snapshots)["状态"]["知情"]["甲"]
    assert "乙" not in baseline["状态"]["知情"]
    first = snapshots[5]
    changed = chapter(tmp_path,6,("老甲交给丙","交接","钥匙","丙",{"从":"老甲"}))
    rows[5] = changed
    after = replay(tmp_path,rows,snapshots=snapshots)
    assert after == replay(tmp_path,rows)
    assert snapshots[5] is first
    assert [x.split("章")[0] for x in after["冲突"]] == ["第9","第19","第30","第100"]
    (tmp_path/"6.md").write_text("该交接已取消",encoding="utf8")
    assert replay(tmp_path,rows,snapshots=snapshots)["冲突"][0].startswith("第6章")


def test_clue_due(tmp_path):
    c = chapter(tmp_path,1,("发现","埋设","印记","半月",{"期限":2}))
    d = chapter(tmp_path,2,("未解","谎称","甲","印记"))
    assert len(replay(tmp_path,[c,d])["复查"]) == 1
    assert not replay(tmp_path,[c,d],before=2)["复查"]


def test_compare_rebuilds_after_changing_source(tmp_path):
    import json
    from tools.chapter_continuity import compare
    paths = []
    for version in ("first","changed"):
        root = tmp_path / version
        root.mkdir()
        rows = [chapter(root,1,("持有钥匙","持有","钥匙","甲"))]
        for i in range(2,11):
            rows.append(chapter(root,i,("甲开柜","使用","钥匙","甲")))
        if version == "changed":
            (root/"6.md").write_text("乙开柜",encoding="utf8")
        f = root/"记录.json"
        f.write_text(json.dumps(rows), encoding="utf8")
        paths.append(f)
    diff = compare(*paths)
    assert diff["复用至"] == 5
    assert len(diff["新增冲突"]) == 1
    assert diff["新增冲突"][0].startswith("第6章")
    assert compare(*reversed(paths))["消除冲突"] == diff["新增冲突"]

def test_compare_missing_snapshot_chapter(tmp_path):
    import json
    from tools.chapter_continuity import compare
    rows = [chapter(tmp_path,i,("旧事","倒叙","甲","旧事")) for i in range(1,12)]
    a,b = tmp_path/"a.json",tmp_path/"b.json"
    a.write_text(json.dumps(rows),encoding="utf8")
    b.write_text(json.dumps(rows[:9]+rows[10:]),encoding="utf8")
    result = compare(a,b)
    assert result["复用至"] == 5
    assert "第10至10章" in result["新增复查"][0]


def test_promise_must_match_original_scope(tmp_path):
    rows = [
        chapter(tmp_path, 1, ("小周就是周迟", "别名", "小周", "周迟")),
        chapter(tmp_path, 2, ("我替你保管到早班", "承诺", "小周", "保管到早班")),
        chapter(tmp_path, 3, ("你说过保管到早班", "追认承诺", "周迟", "保管到早班")),
        chapter(tmp_path, 4, ("你答应过封站就还", "追认承诺", "小周", "封站归还")),
    ]
    result = replay(tmp_path, rows)
    assert not result["冲突"]
    assert len(result["复查"]) == 1
    assert "未找到周迟承诺封站归还" in result["复查"][0]
    assert "封站归还" not in result["状态"]["承诺"]["周迟"]


def test_story_time_is_not_chapter_order(tmp_path):
    rows = [
        chapter(tmp_path, 1, ("守站二十六年才发现", "首次", "林桥发现刻痕", "停运前夜")),
        chapter(tmp_path, 2, ("当晚发现的", "追溯", "林桥发现刻痕", "停运前夜")),
        chapter(tmp_path, 3, ("上班头一天就发现", "追溯", "林桥发现刻痕", "到岗首日")),
        chapter(tmp_path, 4, ("那年第一次听见", "追溯", "林桥听暗号", "童年")),
    ]
    result = replay(tmp_path, rows)
    assert len(result["冲突"]) == len(result["复查"]) == 1
    assert "第3章" in result["冲突"][0]
    assert "第4章" in result["复查"][0]
    assert result["状态"]["首次"]["林桥发现刻痕"]["值"] == "停运前夜"
