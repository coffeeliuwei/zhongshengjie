"""Read-only continuity checks against an author's event notes. No model or DB."""
import argparse
import json
import re
from pathlib import Path


def check(story, events, draft=None):
    if not isinstance(events, list) or not events:
        raise ValueError("请提供非空事件数组")
    errors = []
    owners = {}
    known = set()
    last_time = -1
    last_pos = -1
    for i, event in enumerate(events, 1):
        if not isinstance(event, dict) or not event:
            raise ValueError(f"第{i}项应是事件对象")
        extra = set(event) - {"原句", "分钟", "交接", "获知", "使用信息", "旧句"}
        if extra or any(not isinstance(v, str) or not v.strip()
                        for k, v in event.items() if k != "分钟"):
            raise ValueError(f"第{i}项字段错误 {sorted(extra)}")
        label = f"第{i}项 "
        quote = event.get("原句")
        if not quote or story.count(quote) != 1:
            errors.append(label + "原句未找到或不唯一，请补足上下文")
            continue
        pos = story.index(quote)
        if pos <= last_pos:
            errors.append(label + "事件与正文顺序不符或重复")
        last_pos = pos
        if "旧句" in event and (draft is None or event["旧句"] not in draft):
            errors.append(label + "未在初稿找到旧句")
        if "分钟" in event:
            minute = event["分钟"]
            if type(minute) is not int or minute < 0:
                raise ValueError(label + "分钟须为从故事起点算起的非负整数")
            if minute < last_time:
                errors.append(label + "时间倒退，检查是否为倒叙")
            last_time = minute
        if "交接" in event:
            fields = [s.strip() for s in event["交接"].split("|")]
            if len(fields) != 3 or not all(fields):
                raise ValueError(label + "交接格式为 物品|交出者|接收者")
            item, before, after = fields
            if item in owners and owners[item] != before:
                errors.append(label + f"{item}上次在{owners[item]}手里，缺少到{before}的交接")
            owners[item] = after
        for field in ("使用信息", "获知"):
            if field not in event:
                continue
            key = tuple(s.strip() for s in event[field].split("|"))
            if len(key) != 2 or not all(key):
                raise ValueError(label + field + "格式为 人物|事实")
            if field == "获知":
                known.add(key)
            elif key not in known:
                errors.append(label + f"{key[0]}此前如何得知{key[1]}？")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("story", type=Path)
    parser.add_argument("events", type=Path)
    parser.add_argument("--draft", type=Path)
    args = parser.parse_args()
    try:
        text = args.story.read_text(encoding="utf-8-sig")
        body = re.split(r"(?m)^##\s*创作记录[ \t]*$", text, maxsplit=1)[0]
        events = json.loads(args.events.read_text(encoding="utf-8-sig"))
        draft = args.draft.read_text(encoding="utf-8-sig") if args.draft else None
        errors = check(body, events, draft)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    for error in errors:
        print(error)
    print(f"核对 {len(events)} 条记录，{len(errors)} 处待复查。未登记的情节和文学效果需人工复读。")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
