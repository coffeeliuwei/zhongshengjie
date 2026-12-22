"""Replay an author's chapter notes against local manuscripts. Never writes state."""
import argparse
import hashlib
from copy import deepcopy
import json
from pathlib import Path


def replay(folder, chapters, before=None, final=False, *, snapshots=None):
    """Optional caller-owned, in-memory snapshots. Validate every source before reuse."""
    if not isinstance(chapters, list) or not chapters:
        raise ValueError("请提供按章排序的非空数组")
    state = {"性格": {}, "持有": {}, "位置": {}, "知情": {}, "待回收": {}}
    errors, warnings, resolved = [], [], set()
    previous = 0
    aliases = {}
    expired = set()
    pending = []
    digest = hashlib.sha256()
    resume = 0
    if before is not None and (type(before) is not int or before < 1):
        raise ValueError("目标章号须为正整数")
    for chapter in chapters:
        number = chapter["章"]
        if type(number) is not int or number <= previous:
            raise ValueError("章号须为严格递增的正整数")
        if before is not None and number >= before:
            break
        previous = number
        path = (folder / chapter["文件"]).resolve()
        if folder.resolve() not in path.parents or path.suffix.lower() not in {".txt", ".md"}:
            raise ValueError("只读取记录目录内的 Markdown 或 TXT")
        text = path.read_text(encoding="utf-8-sig")
        stamp = None
        if snapshots is not None:
            digest.update(json.dumps([chapter, text], ensure_ascii=False, sort_keys=True).encode())
            stamp = digest.hexdigest()
        pending.append((chapter,text,stamp))
        if snapshots is not None and number in snapshots and snapshots[number][0] == stamp:
            resume = len(pending)
    previous = 0
    if resume:
        previous = pending[resume-1][0]["章"]
        state,errors,warnings,resolved,aliases,expired = deepcopy(snapshots[previous][1])
    for chapter,text,stamp in pending[resume:]:
        number = chapter["章"]
        if number != previous + 1:
            warnings.append(f"第{previous + 1}至{number - 1}章未提供，不能认定连续")
        previous = number
        if not chapter["事件"]:
            warnings.append(f"第{number}章没有登记事件")
        offset = -1
        for i, event in enumerate(chapter["事件"], 1):
            tag = f"第{number}章第{i}项"
            quote, kind, key, value = (event[k] for k in ("原句", "动作", "对象", "值"))
            if not all(isinstance(x, str) and x.strip() for x in (quote, kind, key, value)):
                raise ValueError(tag + "字段不能为空")
            if text.count(quote) != 1 or text.index(quote) < offset:
                errors.append(tag + "原句缺失、重复或逆序")
                continue
            offset = text.index(quote)
            record = {"值": value, "章": number, "原句": quote}
            if kind == "别名":
                in_use = any(key in state.get(k, {}) for k in ("位置", "性格", "知情", "承诺"))
                holds_item = any(item["值"] == key for item in state["持有"].values())
                if (key == value or key in aliases or value in aliases
                        or key in aliases.values() or in_use or holds_item):
                    errors.append(tag + "别名已占用或指向另一个别名")
                else:
                    aliases[key] = value
                continue
            if kind in ("谎称", "倒叙"):
                continue  # explicit non-canonical narration
            if kind in ("持有","使用","交接"):
                value = aliases.get(value,value)
            elif kind not in ("埋设", "回收", "首次", "追溯"):
                key = aliases.get(key,key)
            record["值"] = value
            if kind in ("性格", "持有", "位置", "转变", "交接", "移动", "表现", "使用", "在场"):
                field = {"转变":"性格","交接":"持有","移动":"位置",
                         "表现":"性格","使用":"持有","在场":"位置"}.get(kind, kind)
                old = state[field].get(key)
                update = kind in ("转变", "交接", "移动")
                source = event.get("从")
                if field == "持有":
                    source = aliases.get(source,source)
                if kind == field:
                    if old:
                        errors.append(tag + f"{key}已在第{old['章']}章登记，不能覆盖")
                    else:
                        state[field][key] = record
                elif not old or old["值"] != (source if update else value):
                    prior = f"第{old['章']}章为{old['值']}" if old else "此前未登记"
                    errors.append(tag + f"{key}的{field}冲突，{prior}")
                elif update:
                    if kind == "转变":
                        cause = event.get("诱因")
                        if (not isinstance(cause, str) or not cause.strip()
                                or text.count(cause) != 1 or text.index(cause) >= offset):
                            errors.append(tag + "性格改变缺少本章在先的触发原句")
                            continue
                        record["诱因"] = cause
                    state[field][key] = record
            elif kind in ("首次", "追溯"):
                # Keep the story time separate from the chapter in which it is revealed.
                prior = state.get("首次", {}).get(key)
                if kind == "首次" and not prior:
                    state.setdefault("首次", {})[key] = record
                elif not prior:
                    warnings.append(tag + f"{key}缺少首次时间记录")
                elif prior["值"] != value:
                    errors.append(tag + f"{key}首次时间冲突，第{prior['章']}章为{prior['值']}")
            elif kind == "承诺":
                state.setdefault("承诺", {}).setdefault(key, {}).setdefault(value, record)
            elif kind == "追认承诺":
                if value not in state.get("承诺", {}).get(key, {}):
                    warnings.append(tag + f"未找到{key}承诺{value}的在先依据，请查原文或确认是否虚张声势")
            elif kind == "获知":
                state["知情"].setdefault(key, {}).setdefault(value, record)
            elif kind == "遗忘":
                if not state["知情"].get(key, {}).pop(value, None):
                    errors.append(tag + f"{key}此前未获知{value}")
            elif kind == "推测":
                if value not in state["知情"].get(key, {}):
                    warnings.append(tag + f"{key}只能推测{value}，不能按已知事实叙述")
            elif kind == "引用":
                if value not in state["知情"].get(key, {}):
                    errors.append(tag + f"{key}尚未获知{value}")
            elif kind == "埋设":
                if key in state["待回收"] or key in resolved:
                    errors.append(tag + f"重复埋设{key}")
                else:
                    if "期限" in event:
                        due = event["期限"]
                        if type(due) is not int or due < number:
                            raise ValueError(tag + "期限必须是不早于本章的章号")
                        record["期限"] = due
                    state["待回收"][key] = record
            elif kind == "回收":
                if key not in state["待回收"]:
                    errors.append(tag + f"{key}未埋设或已回收")
                else:
                    del state["待回收"][key]
                    resolved.add(key)
            else:
                raise ValueError(tag + "未知动作 " + kind)
        for clue, item in state["待回收"].items():
            if clue not in expired and item.get("期限",number+1) <= number:
                warnings.append(f"第{number}章结束，{clue}已到回收期限")
                expired.add(clue)
        if snapshots is not None and number % 5 == 0:
            snapshots[number] = stamp, deepcopy((state,errors,warnings,resolved,aliases,expired))
    if aliases:
        state["别名"] = aliases
    if before is not None and previous != before - 1:
        warnings.append(f"目标第{before}章，最后一份记录是第{previous}章")
    if final:
        errors.extend(f"{key}从第{item['章']}章起未回收"
                      for key,item in state["待回收"].items())
    return {"截至": previous, "状态": state, "冲突": errors, "复查": warnings}


def compare(old_notes, new_notes):
    """Compare independent versions without writing into either manuscript."""
    cache = {}
    def run(path):
        rows = json.loads(path.read_text(encoding="utf-8-sig"))
        return replay(path.parent, rows, snapshots=cache, final=True), {r["章"] for r in rows}

    old, _ = run(old_notes)
    original = cache.copy()
    new, present = run(new_notes)
    last = max((n for n, saved in original.items()
                if n in present and saved is cache.get(n)), default=0)
    report = {"复用至": last}
    for key in ("冲突", "复查"):
        report["新增" + key] = [x for x in new[key] if x not in old[key]]
        report["消除" + key] = [x for x in old[key] if x not in new[key]]
        report["仍有" + key] = [x for x in new[key] if x in old[key]]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("notes", type=Path)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--before", type=int)
    options.add_argument("--final", action="store_true")
    options.add_argument("--compare", type=Path, metavar="新版记录")
    args = parser.parse_args()
    if args.compare:
        changes = compare(args.notes, args.compare)
        print(json.dumps(changes, ensure_ascii=False, indent=2))
        raise SystemExit(int(any(v for k,v in changes.items() if k.startswith(("新增","仍有")))))
    result = replay(args.notes.parent, json.loads(args.notes.read_text(encoding="utf-8-sig")),
                    args.before, args.final)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(1 if result["冲突"] or result["复查"] else 0)
