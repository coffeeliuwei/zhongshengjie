"""Read-only current state from author-approved evidence in a single book."""
import argparse
import hashlib
import json
from pathlib import Path

FIELDS = ("世界", "时间", "人物", "知情", "地点", "关系", "持有", "伏笔", "原始记录", "一次事件")


def project(root, events, before, view=None, *, history=None):
    root = Path(root).resolve(strict=True)
    if type(before) is not int or before < 1 or (view is not None and not view.strip()):
        raise ValueError("目标章或视角有误")
    if history is not None and (not isinstance(history, list) or not history
                                or any(not isinstance(k, str) or not k.strip() for k in history)):
        raise ValueError("历史查询须提供对象名列表")
    timeline = []
    state = {}
    previous = 0
    sources = {}
    offsets = {}
    for e in events:
        n = e["章"]
        if type(n) is not int or n < 1 or n < previous:
            raise ValueError("事件须按章排列")
        previous = n
        if n >= before:
            continue
        field, key, value, quote = (e[k] for k in ("类别", "对象", "值", "原句"))
        if field not in FIELDS or not all(isinstance(s, str) and s.strip() for s in (key, value, quote)):
            raise ValueError(f"第{n}章事件字段有误")
        viewers = e.get("可见角色", [])
        if not isinstance(viewers, list) or any(not isinstance(a, str) or not a.strip() for a in viewers):
            raise ValueError("可见角色须为姓名数组")
        path = (root / e["文件"]).resolve(strict=True)
        if root not in path.parents or path.suffix.lower() not in {".md", ".txt"}:
            raise ValueError("只读本书正文")
        if n not in sources:
            raw = path.read_bytes()
            sources[n] = path, raw.decode("utf-8-sig"), hashlib.sha256(raw).hexdigest()
        saved, text, fingerprint = sources[n]
        if "来源摘要" in e and e["来源摘要"] != fingerprint:
            raise ValueError(f"第{n}章来源版本已变，请重新核对记忆")
        if path != saved or text.count(quote) != 1 or text.index(quote) < offsets.get(n, 0):
            raise ValueError(f"第{n}章原句缺失、重复、逆序或来源不一致")
        offsets[n] = text.index(quote)
        slot = (field, key)
        prior = state.get(slot)
        if field == "一次事件" and prior:
            raise ValueError(f"第{n}章{key}已在第{prior['章']}章发生")
        if field == "原始记录" and (prior or value not in quote):
            raise ValueError(f"第{n}章{key}须照录唯一原始读数，不可覆盖")
        if (prior and prior["值"] != e.get("从")) or (not prior and "从" in e):
            raise ValueError(f"第{n}章{key}的旧状态与记录不符")
        if prior and field in ("世界", "人物", "关系") and value != prior["值"]:
            cause = e.get("诱因")
            if (not isinstance(cause, str) or not cause.strip() or text.count(cause) != 1
                    or text.index(cause) >= offsets[n]):
                raise ValueError(f"第{n}章改变{key}缺少在先诱因")
        state[slot] = e
        if history and key in history and (view is None or view in viewers):
            timeline.append(dict(章=n, 类别=field, 对象=key, 值=value, 原句=quote,
                                 来源摘要=fingerprint))
    if history:
        return timeline
    return [dict(章=e["章"], 类别=f, 对象=k, 值=e["值"], 原句=e["原句"])
            for (f,k),e in state.items() if view is None or view in e.get("可见角色", [])]


def check_plan(state, names):
    """Compare author-named one-off actions against confirmed history."""
    done = {e["对象"]: e for e in state if e["类别"] == "一次事件"}
    return [f"{name}已于第{done[name]['章']}章记录，请核对是否为回忆：{done[name]['原句']}"
            for name in dict.fromkeys(names) if name in done]


def check_recall(state, names, draft):
    """Flag missing exact words only when an author explicitly asks for a reprise."""
    by_name = {e["对象"]: e for e in state if e["类别"] == "原始记录"}
    notes = []
    for name in dict.fromkeys(names):
        if name not in by_name:
            notes.append(f"{name}无可用原始记录，不能凭空补写")
        elif by_name[name]["值"] not in draft:
            e = by_name[name]
            notes.append(f"{name}未逐字复现，请核对第{e['章']}章：{e['原句']}")
    return notes


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("events", type=Path)
    parser.add_argument("before", type=int)
    parser.add_argument("--view")
    parser.add_argument("--history", nargs="+")
    parser.add_argument("--draft", type=Path)
    parser.add_argument("--repeat", nargs="+")
    parser.add_argument("--plan-once", nargs="+")
    a = parser.parse_args()
    if a.history and (a.plan_once or a.repeat or a.draft):
        parser.error("历史回放和当前状态检查须分开运行")
    if a.plan_once and (a.view or a.draft or a.repeat):
        parser.error("--plan-once 仅供主笔写前核对，请和角色视角、复述检查分开使用")
    state = project(a.events.parent, json.loads(a.events.read_text(encoding="utf-8-sig")),
                    a.before, a.view, history=a.history)
    if bool(a.draft) != bool(a.repeat):
        parser.error("--draft 和 --repeat 要一起用")
    result = check_plan(state, a.plan_once) if a.plan_once else state
    if a.draft:
        src = a.draft.resolve(strict=True)
        if a.events.resolve().parent not in src.parents or src.suffix.lower() not in {".md", ".txt"}:
            parser.error("候选必须是本书目录内的正文")
        result = check_recall(state, a.repeat, src.read_text(encoding="utf-8-sig"))
    print(json.dumps(result, ensure_ascii=False, indent=2))
