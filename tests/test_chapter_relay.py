import pytest
from tools.chapter_recall import WRITERS, plan, recall
from tools.chapter_relay import prepare, verify


def make(root, *texts):
    rows = []
    for n, text in enumerate(texts, 1):
        path = root / f"{n}.md"
        path.write_text(text, encoding="utf8")
        rows.append({"章": n, "文件": path.name})
    return rows


@pytest.mark.parametrize("name", WRITERS)
def test_writer_budget_and_past_only(tmp_path, name):
    rows = make(tmp_path, "椅背有刻痕", "周迟拿走了铜钥匙", "末班车", "他没走")
    rows.append({"章": 5, "文件": "../future.md"})
    packet = prepare(tmp_path, rows, 5, name, "他用铜钥匙开柜，回忆椅背")
    assert [r["章"] for r in packet["近期"]] == [3, 4]
    assert {r["章"] for r in packet["命中"]} == {1, 2}
    assert packet["技能"] == "novelist-" + WRITERS[name][0]
    assert not prepare(tmp_path, rows, 5, name, "空镜")["命中"]
    assert not prepare(tmp_path, rows, 5, name, "椅背", search=False)["命中"]
    assert not prepare(tmp_path, rows, 5, name, "椅背", excerpt_budget=2)["命中"]


def test_location_and_changed_text(tmp_path):
    rows = make(tmp_path, "雨"*90+"钥匙"+"风"*120)
    hit, = recall(tmp_path, rows, 4, "剑尘", ["钥匙"])
    path = tmp_path/"1.md"
    assert path.read_text(encoding="utf8")[hit["起"]:hit["止"]] == hit["原文"]
    path.write_text("已改写", encoding="utf8")
    assert not recall(tmp_path, rows, 4, "剑尘", ["钥匙"])


def test_explicit_custom_query_and_limits(tmp_path):
    rows = make(tmp_path, *["有玉玺"]*8)
    result = prepare(tmp_path, rows, 9, "苍澜", "登基", terms=["玉玺"], recent_budget=4)
    assert len(result["命中"]) == 3
    assert all(r["已截断"] for r in result["近期"])
    assert all(r["章"] < 7 for r in result["命中"])


def test_reject_outside_and_missing(tmp_path):
    rows = make(tmp_path, "甲", "乙", "丙")
    rows[0]["文件"] = "../unrelated.md"
    with pytest.raises((ValueError, FileNotFoundError)):
        prepare(tmp_path, rows, 4, "苍澜", "开柜")
    with pytest.raises(ValueError):
        prepare(tmp_path, rows[:1], 4, "墨言", "开柜")
    with pytest.raises(ValueError):
        prepare(tmp_path, rows[1:]*2, 4, "剑尘", "开柜")


def test_external_session_audit():
    tasks = []
    for n, writer in enumerate(WRITERS, 1):
        tasks.append(dict(章=n, 写手=writer, 会话=str(n),
                          输入=writer + "".join(t["输出"] for t in tasks), 输出=f"第{n}稿"))
    tasks[-1]["命中"] = [dict(章=1, 起=0, 止=3, 原文="第1稿")]
    assert verify(tasks)["交接"] == 4
    for field, bad in [("会话","1"), ("输入","云溪"), ("命中",[dict(章=3, 原文="第3稿")]),
                       ("命中",[dict(章=1, 起=0, 止=3, 原文="第2稿")])]:
        with pytest.raises(ValueError):
            verify(tasks[:-1] + [{**tasks[-1],field:bad}])


def test_view_excludes_old_and_recent_secrets_before_read(tmp_path):
    rows = make(tmp_path, "司机是父亲", "玉玺藏在门外", "仍有秘密", "木椅")
    rows[0]["可见角色"] = ["周迟"]
    rows[1].update(可见角色=["林桥"], 事件=[{"对象":"玉玺"}])
    rows[2]["文件"] = "禁止读取.md"
    rows[3]["可见角色"] = ["林桥"]
    packet = prepare(tmp_path, rows, 5, "墨言", "司机和玉玺", view="林桥")
    assert packet["隔离章"] == [1, 3]
    assert [h["章"] for h in packet["命中"]] == [2]
    assert [h["章"] for h in packet["近期"]] == [4]
    assert "父亲" not in str(packet)
    assert not prepare(tmp_path, rows, 5, "墨言", "司机", view="陌生人")["近期"]


def test_crlf_keeps_source_offsets():
    rows = [dict(章=i, 写手="苍澜", 输出=f"原文{i}\r\n", 输入="苍澜 原文1 原文2 原文3", 会话=str(i))
            for i in range(1, 5)]
    rows[3]["命中"] = [dict(章=1, 起=0, 止=5, 原文="原文1\r\n")]
    assert verify(rows)["交接"] == 3


def test_local_vocabulary_and_no_future_leak(tmp_path):
    rows = make(tmp_path, "密令写在玉玺上", "他进城", "他出城", "密令")
    rows[0]["事件"] = [{"对象": "玉玺"}]
    rows[3]["事件"] = [{"对象": "密令"}]
    x = prepare(tmp_path, rows, 4, "玄一", "查清玉玺上的密令")
    assert x["检索词"] == ["玉玺"]
    assert [h["章"] for h in x["命中"]] == [1]


def test_no_search_cannot_leak_restricted_recent(tmp_path):
    rows = make(tmp_path, "保密", "普通交接")
    rows[0]["可见角色"] = ["周迟"]
    x = prepare(tmp_path, rows, 3, "墨言", "交接", search=False)
    assert [h["章"] for h in x["近期"]] == [2]
    assert x["隔离章"] == [1]


def test_newer_mentions_and_restrictions(tmp_path):
    rows = make(tmp_path, "铜钥匙挂在门上。", "后来下雨。", "他把铜钥匙放进内袋。")
    x = prepare(tmp_path, rows, 4, "剑尘", "钥匙在哪")
    assert x["新旧核对"][0]["原句"] == "他把铜钥匙放进内袋。"
    rows[0]["可见角色"] = ["周迟"]
    assert not recall(tmp_path, rows, 4, "剑尘", ["钥匙"])
    assert recall(tmp_path, rows, 4, "剑尘", ["钥匙"], view="周迟")


def test_old_station_profile_is_opt_in(tmp_path):
    import json
    from pathlib import Path
    profile = json.loads((Path(__file__).resolve().parents[1] / "docs/安装样例/旧站检索.json").read_text(encoding="utf8"))
    rows = make(tmp_path, "三短一长", "回家", "下雨")
    assert not prepare(tmp_path, rows, 4, "玄一", "回想椅背")["命中"]
    assert prepare(tmp_path, rows, 4, "玄一", "回想椅背", profile=profile)["命中"][0]["章"] == 1
