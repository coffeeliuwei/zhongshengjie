"""Replay an author's chapter notes against local manuscripts. Never writes state."""
import argparse
import json
from pathlib import Path


def replay(folder, chapters, before=None, final=False):
    if not isinstance(chapters, list) or not chapters:
        raise ValueError("请提供按章排序的非空数组")
    state = {"性格": {}, "持有": {}, "位置": {}, "知情": {}, "待回收": {}}
    errors, warnings, resolved = [], [], set()
    previous = 0
    for chapter in chapters:
        number = chapter["章"]
        if type(number) is not int or number <= previous:
            raise ValueError("章号须为严格递增的正整数")
        if before is not None and number >= before:
            break
        if number != previous + 1:
            warnings.append(f"第{previous + 1}至{number - 1}章未提供，不能认定连续")
        previous = number
        path = (folder / chapter["文件"]).resolve()
        if folder.resolve() not in path.parents or path.suffix.lower() not in {".txt", ".md"}:
            raise ValueError("只读取记录目录内的 Markdown 或 TXT")
        text = path.read_text(encoding="utf-8-sig")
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
            if kind in ("性格", "持有", "位置", "转变", "交接", "移动", "表现", "使用", "在场"):
                field = {"转变":"性格","交接":"持有","移动":"位置",
                         "表现":"性格","使用":"持有","在场":"位置"}.get(kind, kind)
                old = state[field].get(key)
                update = kind in ("转变", "交接", "移动")
                if kind == field:
                    if old:
                        errors.append(tag + f"{key}已在第{old['章']}章登记，不能覆盖")
                    else:
                        state[field][key] = record
                elif not old or old["值"] != (event.get("从") if update else value):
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
            elif kind == "获知":
                state["知情"].setdefault(key, {}).setdefault(value, record)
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
                    state["待回收"][key] = record
            elif kind == "回收":
                if key not in state["待回收"]:
                    errors.append(tag + f"{key}未埋设或已回收")
                else:
                    del state["待回收"][key]
                    resolved.add(key)
            else:
                raise ValueError(tag + "未知动作 " + kind)
    if before is not None and previous != before - 1:
        warnings.append(f"目标第{before}章，最后一份记录是第{previous}章")
    if final:
        errors.extend(f"{key}从第{item['章']}章起未回收"
                      for key,item in state["待回收"].items())
    return {"截至": previous, "状态": state, "冲突": errors, "复查": warnings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("notes", type=Path)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--before", type=int)
    options.add_argument("--final", action="store_true")
    args = parser.parse_args()
    result = replay(args.notes.parent, json.loads(args.notes.read_text(encoding="utf-8-sig")),
                    args.before, args.final)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(1 if result["冲突"] or result["复查"] else 0)
