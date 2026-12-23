from tools.story_batch import plan


def test_resume_and_validate(tmp_path):
    goals = ["开篇", "重逢", "离别"]
    assert plan(tmp_path, goals)["止"] == 2
    first = tmp_path / "01.md"
    second = tmp_path / "02.md"
    second.write_text("乙"*1800+"。", encoding="utf8")
    assert "断章" in plan(tmp_path, goals)["原因"]
    for content in ["甲", "甲"*2501, "乙"*1800+"。", "甲"*1800+"<tool_call>。", "甲"*1800]:
        first.write_text(content, encoding="utf8")
        assert plan(tmp_path, goals)["状态"] == "暂停"
    first.write_text("甲"*1500+"。", encoding="utf8")
    result = plan(tmp_path, goals)
    assert result["起"] == result["止"] == 3 and "乙"*20 in result["提示"]
    (tmp_path / "03.md").write_text("丙"*2500+"。", encoding="utf8")
    assert "通过" in plan(tmp_path, goals)["状态"]


def test_checkpoint_invalidates_changed_or_missing_source(tmp_path):
    path = tmp_path / "01.md"
    path.write_text("甲"*1500+"。", encoding="utf8")
    args = tmp_path, ["初见", "再见"]
    checkpoint = plan(*args)
    path.write_text("乙"*1500+"。", encoding="utf8")
    assert "变化" in plan(*args, checkpoint=checkpoint)["原因"]
    path.unlink()
    assert "缺失" in plan(*args, checkpoint=checkpoint)["原因"]


def test_watch_counts_chapters_and_prompts_without_rejecting(tmp_path):
    for i in range(1, 4):
        (tmp_path / f"{i:02}.md").write_text("车票" * 800 + "蓝" * i + "。", encoding="utf8")
    result = plan(tmp_path, ["写"]*4, watch=["车票", "手套"])
    assert result["重复提醒"] == {"车票": [1, 2, 3]}
    assert result["起"] == 4 and "车票" in result["提示"]


def test_voice_and_watch_use_separate_lists_and_last_existing_chapter(tmp_path):
    for n in range(1, 21):
        (tmp_path / f"{n:02}.md").write_text("车票" * 760 + "指尖" + "雨" * n + "。", encoding="utf8")
    result = plan(tmp_path, ["续写"]*40, width=20, watch=["无匹配", "车票"], voice=True)
    assert result["重复提醒"] == {"车票": list(range(1, 21))}
    assert result["表达复查"]["覆盖"]["手指动作"] == list(range(1, 21))
    assert "先回读第20章（20.md）" in result["提示"]
    assert (result["起"], result["止"]) == (21, 40)


def test_recent_repetition_not_hidden_by_old_motif():
    from tools.story_voice import scan, advice
    chapters = ["她用拇指顺着折痕慢慢抹平。"] * 12 + ["两只搪瓷缸并排搁着。"] * 3 + ["走吧。", "关门。"]
    report = scan(chapters)
    assert len(report["近五章复现"]) == 1
    assert report["近五章复现"][0][1] == [13, 14, 15]
    assert "13、14、15" in advice(chapters, report)
    assert not scan(chapters + ["再见。"])["近五章复现"]
    assert not scan([])["近五章复现"]
