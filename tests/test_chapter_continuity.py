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
