"""Author-facing prose checks. Count chapter coverage, never edit manuscripts."""
import re
from collections import defaultdict

ACTIONS = {
    "抹平纸角": r"(?:抹平|压平|捋平|抚平|摁平|压了两遍|压了两下)",
    "手指动作": r"(?:拇指|指腹|指尖|指节|手指)",
    "停顿": r"(?:顿了顿|顿了一下|停了停|停了半|停了一|沉默了|没说话)",
    "视线": r"(?:垂下眼|移开视线|抬[了起]?眼|低下头|抬头看)",
    "呼吸": r"(?:吸了口气|吸了一口气|深吸|呼出一口气|松了口气|屏住呼吸)",
}
GUIDE = """把人物底线写成选择。同一压力第二次出现，让角色做出与上次不同但有诱因的决定，让别人承担或拒绝后果。每五章至少有一处关系真正改变。
标志动作只在开篇、意义转折或结尾有意呼应；手势换同义词仍是重复。不必每场写手、停顿、眼神或雨声。换用拒绝、让出时间、承担损失、打断流程、求助或留白来表现人物。别机械轮换清单。
让人物声音能分辨。用职业、欲望、隐瞒与听者的关系决定人物注意什么、避开什么。情绪落在对方下一步的行动里。给场景不同速度，让物件和声音改变行动；删掉解释寓意的末句。不要堆表格、收据、程序复述。每五章回看重复写法和结尾，保留有变化的呼应。"""


def _distinct(ranked, limit):
    """Avoid spending all reminder slots on overlapping slices of one sentence."""
    kept = []
    for phrase, ns in ranked:
        if any(any(phrase[:k] == old[-k:] or phrase[-k:] == old[:k]
                   for k in range(4, 8)) for old, _ in kept):
            continue
        kept.append((phrase, ns))
        if len(kept) == limit:
            break
    return kept


def scan(chapters):
    categories = defaultdict(list)
    phrases = defaultdict(set)
    i = 0
    for i, text in enumerate(chapters, 1):
        for label, pattern in ACTIONS.items():
            if re.search(pattern, text):
                categories[label].append(i)
        for run in re.findall(r"[一-鿿]{8,}", text):
            for j in range(len(run)-7):
                phrases[run[j:j+8]].add(i)
    ranked = sorted(((s, sorted(ns)) for s, ns in phrases.items() if len(ns) >= 3),
                    key=lambda pair: (-len(pair[1]), pair[0]))
    recent = [(s, [n for n in ns if n > i-5]) for s, ns in ranked if ns[-3] > i-5]
    recent.sort(key=lambda pair: -len(pair[1]))
    return {"覆盖": dict(categories), "复现八字串": len(ranked),
            "待回读": _distinct(ranked, 12), "近五章复现": _distinct(recent, 3)}


def advice(chapters, report=None):
    if report is None:
        report = scan(chapters)
    lines = [GUIDE]
    for name, ns in report["覆盖"].items():
        if len(ns) >= 3:
            lines.append(f"{name}已见于{len(ns)}章，最近在第{ns[-1]}章。后文检查有没有重复承担同一功能。")
    recent = report.get("近五章复现", [])
    for phrase, ns in recent:
        lines.append(f"最近五章里「{phrase}」出现在第{'、'.join(map(str, ns))}章。核对这些动作或陈设有没有改变情节，避免换个道具重复同一场面。")
    picks = _distinct(recent + report["待回读"], 5)
    for phrase, ns in picks[len(recent):]:
        lines.append(f"原文片段「{phrase}」见于{len(ns)}章，核对是否必要。")
    return "\n".join(lines)
