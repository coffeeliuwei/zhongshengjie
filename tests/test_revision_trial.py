import pytest
from tools.revision_trial import choose, diagnose, patch


def test_no_lookup(tmp_path):
    for k in ["直修", "保留"]:
        assert diagnose("甲乙", "乙", k, [], tmp_path)["route"] == k
    assert diagnose("甲甲", "甲", "人物", ["父亲"], tmp_path)["route"] == "保留"


def test_literal():
    assert patch("甲乙", "甲", "丙", 2, 2) == "丙乙"
    for old,new in [("甲","甲"), ("丁","乙"), ("乙",""), ("甲","一二三")]:
        with pytest.raises(ValueError):
            patch("甲乙", old, new, 2, 2)


def test_gate():
    d = {"玄一":"新稿", "墨言":"另稿"}
    good = {"玄一":[85,True],"墨言":[84,True],"原稿":[82,True]}
    assert choose("旧", d, [good, good]) == "新稿"
    for other in [{},dict(good,玄一=[85,False]),dict(good,原稿=[84,True]),
                  dict(good,墨言=[86,True]),dict(good,玄一=[84,True])]:
        assert choose("旧",d,[good,other]) == "旧"
    assert choose("旧",d,[good]) == "旧"


def test_duplicate_and_missing(tmp_path):
    d = {"玄一":"相同稿", "墨言":"相同稿"}
    ok = {"玄一":[85,True],"墨言":[84,True],"原稿":[80,True]}
    assert choose("旧",d,[ok,ok]) == "相同稿"
    assert choose("旧",d,[ok,dict(ok,墨言=[81,True])]) == "旧"
    assert diagnose("甲乙", "甲", "人物", ["父亲"], tmp_path/"missing")["route"] == "保留"
    assert not (tmp_path/"missing").exists()


def test_rollback_does_not_certify_bad_original():
    from tools.revision_trial import review
    failed = {"原稿":[72,False], "墨言":[80,False]}
    result = review("旧", {"墨言":"新"}, [failed,failed])
    assert result["text"] == "旧"
    assert result["needs_review"]
