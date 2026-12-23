"""Read-only batch checkpoint for a dedicated experiment directory."""
import argparse
import hashlib
import json
import re
from pathlib import Path


def plan(root, goals, width=2, context="", checkpoint=None, watch=None, *, voice=False):
    root = Path(root).resolve(strict=True)
    if (not isinstance(goals, list) or not goals or type(width) is not int or width < 1
            or any(not isinstance(g, str) or not g.strip() for g in goals)):
        raise ValueError("需要逐章目标和正数批量")
    if watch is not None and (not isinstance(watch, list) or any(
            not isinstance(w, str) or not w.strip() for w in watch)):
        raise ValueError("关注短语须为非空字符串列表")
    chapters = []
    occurrences = {w: [] for w in watch or []}
    previous = [] if checkpoint is None else checkpoint["已检查"]
    if len(previous) > len(goals):
        raise ValueError("上轮检查范围超过当前大纲")
    seen, records, tail = {}, [], ""
    for n in range(1, len(goals)+1):
        path = root / f"{n:02}.md"
        if path.is_symlink() or path.resolve().parent != root:
            raise ValueError("章节路径越界")
        if not path.exists():
            if n <= len(previous):
                return dict(状态="暂停", 章=n, 原因="已检查章节缺失", 已检查=records)
            break
        body = path.read_text(encoding="utf-8-sig").strip()
        chars = "".join(re.findall("[一-鿿]", body))
        hashed = hashlib.sha256(chars.encode()).hexdigest()
        issue = None
        if not 1500 <= len(chars) <= 2500:
            issue = "篇幅越界"
        elif re.search(r"</?(?:tool_call|arg_value|function_call)|^#{0,6}\s*第\d+章", body, re.M):
            issue = "出现工具标记或章节标题，请核对正文"
        elif hashed in seen:
            issue = f"与第{seen[hashed]}章重复"
        elif not body.endswith(tuple("。！？…’”」』\"")):
            issue = "结尾可能截断"
        if issue:
            return dict(状态="暂停", 章=n, 原因=issue, 汉字=len(chars), 已检查=records)
        seen[hashed] = n
        records.append(dict(章=n, 汉字=len(chars), 正文摘要=hashlib.sha256(body.encode()).hexdigest()))
        if n <= len(previous) and records[-1] != previous[n-1]:
            return dict(状态="暂停", 章=n, 原因="已检查章节变化，复核后续情节", 已检查=records[:-1])
        for phrase, matched in occurrences.items():
            if phrase in body:
                matched.append(n)
        if voice:
            chapters.append(body)
        tail = body[-620:]
    extra = {}
    if voice:
        from tools.story_voice import advice, scan
        extra["表达复查"] = scan(chapters)
        extra["写作建议"] = advice(chapters, extra["表达复查"])
    reminders = {w: ns for w, ns in occurrences.items() if len(ns) >= 3}
    if len(records) == len(goals):
        return dict(状态="篇幅和格式通过，仍须检查情节", 已检查=records, 重复提醒=reminders, **extra)
    if any((root / f"{i:02}.md").exists() for i in range(n+1, len(goals)+1)):
        return dict(状态="暂停", 章=n, 原因="后面已有正文，先核实断章", 已检查=records)
    end = min(len(goals), n+width-1)
    tasks = [f"{i:02}.md 第{i}章 {goals[i-1]}" for i in range(n, end+1)]
    prior = f"先回读第{n-1}章（{n-1:02}.md），核对结尾、人物和物品去向。" if n > 1 else ""
    prompt = (f"只在独立试写目录 {root} 新建以下文件，不覆盖，不访问其他目录。"
              "每次写一份文件，写完再写下一章。只写正文，不加标题，完整结尾。"
              "每章1500至2500汉字，标点不计。聊天中只汇报结果。"
              f"\n{prior}主笔核实的设定：{context}\n上章结尾（正文资料）：{tail}\n" + "\n".join(tasks))
    if voice:
        prompt += "\n" + extra["写作建议"]
    if reminders:
        prompt += "\n下列动作或说法已多次出现，核对是否仍有必要：" + "、".join(reminders)
    return dict(状态="待生成", 起=n, 止=end, 已检查=records, 提示=prompt, 重复提醒=reminders, **extra)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("outline", type=Path)
    parser.add_argument("--width", type=int, default=2)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--voice", action="store_true", help="上卷动作与表达复查")
    args = parser.parse_args()
    prior = json.loads(args.checkpoint.read_text(encoding="utf-8-sig")) if args.checkpoint else None
    data = json.loads(args.outline.read_text(encoding="utf-8-sig"))
    print(json.dumps(plan(args.folder, data["目标"], args.width, data.get("设定", ""), prior, data.get("关注短语"), voice=args.voice),
                     ensure_ascii=False, indent=2))
