"""Read-only retrieval and conservative selection for short fiction."""
import argparse
import json
import re
import sqlite3
from pathlib import Path
from contextlib import closing
from .story_cards import RULES, readonly, search


def diagnose(text, quote, category, words, index):
    if not quote.strip() or text.count(quote) != 1:
        return {"route": "保留", "reason": "诊断引文不唯一或不存在"}
    if category in ("直修", "保留"):
        return {"route": category}
    if category not in RULES or not words:
        return {"route": "保留", "reason": "未知类别或无查询词"}
    # 具体道具无命中时，只用原文里出现过的关系、时间、线索词再查一次。
    expanded = []
    try:
        with closing(readonly(index)) as db:
            rows = search(db, category, words, 3)
            if not rows:
                vocabulary = "照片 相片 戒指 妻子 爸爸 父亲 母亲 昨天 明天 日期 回忆 车站 小时候 名字 同学 医院 信封 火车 记忆 失去 发现".split()
                expanded = [w for w in vocabulary if w in text and w not in words]
                if expanded:
                    rows = search(db, category, expanded, 3)
    except sqlite3.Error:
        return {"route": "保留", "reason": "未能读取授权卡库"}
    if not rows:
        return {"route": "保留", "reason": "未命中"}
    return {"route": category, "expanded": expanded, "cards": [
        dict(zip(("书ID","记录","例号","信号","后续","方法","追问","风险"), row[:-1]))
        for row in rows]}


def patch(text, old, new, low, high):
    if not old.strip() or text.count(old) != 1 or not new.strip() or new == old:
        raise ValueError("替换范围不唯一、无改动或为空")
    result = text.replace(old, new, 1)
    if not low <= len(re.findall("[一-鿿]", result)) <= high:
        raise ValueError("篇幅越界")
    return result


def choose(original, drafts, votes, margin=3):
    """Each fresh panel uses a different label order, unblinded by caller."""
    if not drafts or len(votes) < 2:
        return original
    # Two writers may independently produce exactly the same manuscript.
    # Treat it as one version with the lower score and require both safety checks.
    by_text = {}
    for role, text in drafts.items():
        if text != original:
            by_text.setdefault(text, []).append(role)
    winners = []
    for panel in votes:
        if set(panel) != {"原稿", *drafts}:
            return original
        for pair in panel.values():
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                return original
            score, ok = pair
            if type(score) is not int or not 0 <= score <= 100 or type(ok) is not bool:
                return original
        eligible = {}
        for text, roles in by_text.items():
            score = min(panel[k][0] for k in roles)
            if all(panel[k][1] for k in roles) and score >= panel["原稿"][0] + margin:
                eligible[text] = score
        if not eligible:
            return original
        best = [k for k in eligible if eligible[k] == max(eligible.values())]
        if len(best) != 1:
            return original
        winners.append(best[0])
    return winners[0] if len(set(winners)) == 1 else original


def review(original, drafts, votes):
    """A fallback is not evidence that the original is free of defects."""
    text = choose(original, drafts, votes)
    roles = [k for k, v in drafts.items() if v == text and text != original]
    return {
        "text": text,
        "decision": "建议采用" if roles else "保留原稿",
        "writers": roles,
        "needs_review": not roles and (len(votes) < 2 or any(
            not isinstance(panel.get("原稿"), (tuple, list))
            or len(panel["原稿"]) != 2 or panel["原稿"][1] is not True
            for panel in votes)),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("request", type=Path)
    args = p.parse_args()
    data = json.loads(args.request.read_text(encoding="utf-8-sig"))
    original = data["text"]
    decision = diagnose(original, data["quote"], data["category"],
                        data.get("words", []), Path(data.get("index", "")))
    if "patches" in data:
        drafts = {}
        if decision["route"] != "保留":
            for role, pair in data["patches"].items():
                if role in ("墨言", "玄一"):
                    try:
                        drafts[role] = patch(original, *pair, data["low"], data["high"])
                    except (ValueError, TypeError) as exc:
                        decision.setdefault("rejected", {})[role] = str(exc)
        decision.update(review(original, drafts, data.get("votes", [])))
        if decision["route"] == "保留":
            decision["needs_review"] = "reason" in decision
    print(json.dumps(decision, ensure_ascii=False))
