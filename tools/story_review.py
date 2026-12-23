"""Review a local candidate without modifying the manuscript or memory."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from tools.story_state import project


def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def day_count(label):
    if label.isdecimal():
        return int(label)
    digits = "零一二三四五六七八九"
    label = label.replace("两", "二")
    if label in digits:
        return digits.index(label)
    if label.count("十") == 1:
        left, right = label.split("十")
        if (not left or left in digits) and (not right or right in digits):
            return (digits.index(left) if left else 1)*10 + (digits.index(right) if right else 0)
    return None


def conflicts(text, rule):
    spans = set()
    for term in rule.get("疑点", []):
        for match in re.finditer(re.escape(term), text):
            spans.add((match.start(), term))
    clock = rule.get("日程")
    if clock is not None:
        now, day, cues = clock["今天"], clock["事件日"], clock["线索"]
        if (type(now) is not int or type(day) is not int or min(now, day) < 1
                or not isinstance(cues, list) or not cues
                or any(not isinstance(c, str) or not c.strip() for c in cues)):
            raise ValueError("日程需要正整数日序和事件线索")
        for line in re.finditer(r"[^。！？；\n]+", text):
            sentence = line.group()
            if not any(cue in sentence for cue in cues):
                continue
            for m in re.finditer(r"([0-9零一二两三四五六七八九十]+)天([前后])", sentence):
                count = day_count(m[1])
                if count is not None and now + (count if m[2] == "后" else -count) != day:
                    spans.add((line.start()+m.start(), m[0]))
    return sorted(spans)


def check(text, rules):
    findings = []
    for rule in rules:
        for at, term in conflicts(text, rule):
            findings.append(dict(对象=rule["对象"], 起=at, 词=term,
                                 上下文=text[max(0, at-32):at+len(term)+32]))
    return findings


def review(root, events, number, text, rules, proposal=None):
    if not rules or not text.strip():
        raise ValueError("缺少正文或规则")
    if proposal is not None and not isinstance(proposal, dict):
        raise ValueError("候选格式应为对象")
    for r in rules:
        for key in ("疑点", "核对词"):
            if key == "疑点" and key not in r and "日程" in r:
                continue
            if not isinstance(r[key], list) or not r[key] or any(
                    not isinstance(t, str) or not t.strip() for t in r[key]):
                raise ValueError("须提供非空疑点与核对词")
        protected = r.get("保留", [])
        if not isinstance(protected, list) or any(
                not isinstance(term, str) or not term.strip() or term not in text for term in protected):
            raise ValueError("保留短语须存在于原稿")
    names = [r["对象"] for r in rules]
    past = project(root, events, number, history=names)
    if set(names) != {e["对象"] for e in past} or len(names) != len(set(names)):
        raise ValueError("对象重复或缺少可回放的前文")
    before = check(text, rules)
    fingerprint = digest(json.dumps([number, past, rules], sort_keys=True, ensure_ascii=False))
    result = dict(原稿摘要=digest(text), 依据摘要=fingerprint, 历史=past, 疑点=before, 状态="待核" if before else "未命中")
    if proposal is None:
        return result
    result["状态"] = "保留原稿"
    if proposal.get("原稿摘要") != digest(text) or not before:
        return dict(result, 原因="原稿已变或无需修改")
    if proposal.get("依据摘要") != fingerprint:
        return dict(result, 原因="历史或规则已变化，重新审稿")
    if not isinstance(proposal.get("修改"), list):
        return dict(result, 原因="需要修改列表")
    changes = []
    for edit in proposal["修改"]:
        if not isinstance(edit, dict):
            return dict(result, 原因="修改项须为对象")
        old, new = edit.get("原文"), edit.get("改文")
        if (not all(isinstance(s, str) and s.strip() and len(s) <= 180
                    and "\n" not in s and "\r" not in s for s in [old, new])
                or text.count(old) != 1 or old == new):
            return dict(result, 原因="改动越界、定位不唯一或没有变化")
        start = text.index(old)
        stop = start + len(old)
        targets = {h["对象"] for h in before if start <= h["起"] and h["起"]+len(h["词"]) <= stop}
        if not targets or any(not any(w in new for w in r["核对词"])
                              for r in rules if r["对象"] in targets):
            return dict(result, 原因="超出疑点范围或缺少修正依据")
        changes.append((start, stop, new))
    candidate = text
    bound = len(text)
    for start, stop, replacement in sorted(changes, reverse=True):
        if stop > bound:
            return dict(result, 原因="改动重叠")
        candidate = candidate[:start] + replacement + candidate[stop:]
        bound = start
    if any(candidate.count(w) != text.count(w) for rule in rules for w in rule.get("保留", [])):
        return dict(result, 原因="受保护的原文发生变化")
    if check(candidate, rules):
        return dict(result, 原因="仍有疑点，整批撤回")
    return dict(result, 状态="候选待作者复核", 候选=candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case", type=Path)
    parser.add_argument("--proposal", type=Path)
    a = parser.parse_args()
    base = a.case.resolve().parent
    data = json.loads(a.case.read_text(encoding="utf-8-sig"))
    draft = (base / data["文件"]).resolve(strict=True)
    if base not in draft.parents or draft.suffix.lower() not in (".md", ".txt"):
        parser.error("只读本书正文")
    edits = json.loads(a.proposal.read_text(encoding="utf-8-sig")) if a.proposal else None
    print(json.dumps(review(base, data["历史"], data["章"], draft.read_text(encoding="utf-8-sig"),
                            data["规则"], edits), ensure_ascii=False, indent=2))
