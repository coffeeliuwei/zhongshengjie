"""Five independent proposals, cross-examination and an accountable editor decision."""
import argparse
import json
from pathlib import Path

from tools.chapter_recall import WRITERS


def clean(text):
    return "".join(text.split())


def exchange(subject, proposals=None, replies=None):
    """Create one round of prompts. The host must start each independent task."""
    if not subject.strip():
        raise ValueError("缺少待协商的具体问题")
    if proposals is None:
        return {f"P{i}": f"你是{name}，{role[1]}。{subject}。给出可验证的方案、代价及不能改变的事实。"
                for i, (name, role) in enumerate(WRITERS.items())}
    if len(proposals) != 5 or not all(p.strip() for p in proposals):
        raise ValueError("需要五份提案")
    table = "\n".join(f"P{i} {name}：{proposals[i]}" for i, name in enumerate(WRITERS))
    if replies is None:
        return {f"C{i}": f"你是{name}，此前你给了P{i}。{subject}。质询P{(i+1)%5}，"
                f"引用一处原话并指出后果。吸收别人的建议，说明你保留或修改什么。\n{table}"
                for i, name in enumerate(WRITERS)}
    if len(replies) != 5 or not all(r.strip() for r in replies):
        raise ValueError("需要五份质询")
    table += "".join(f"\nC{i}：{reply}" for i, reply in enumerate(replies))
    return {"D0": f"你是主笔。{subject}。列出采纳和驳回的编号及理由，给出待验证动作，不得将提案当成已发生的事实。\n{table}"}


def audit(tasks):
    ids = set()
    def read(key, parents):
        task = tasks[key]
        session = task["会话"].strip()
        prompt = clean(task["输入"])
        if not session or session in ids or not task["输出"].strip():
            raise ValueError(key + " 缺独立会话或输出")
        if key != "D0" and ("你是" + list(WRITERS)[int(key[1])]) not in prompt:
            raise ValueError(key + " 未说明写手")
        for parent in parents:
            if parent not in prompt or clean(tasks[parent]["输出"]) not in prompt:
                raise ValueError(key + " 未收到完整的 " + parent)
        ids.add(session)
    proposals = [f"P{i}" for i in range(5)]
    replies = [f"C{i}" for i in range(5)]
    for key in proposals:
        read(key, [])
    for i, key in enumerate(replies):
        read(key, proposals)
        target = (i+1) % 5
        text = tasks[key]["输出"]
        if f"P{target}" not in text and list(WRITERS)[target] not in text:
            raise ValueError(key + " 未回应指定写手")
    read("D0", proposals + replies)
    return {"会话数": len(ids), "主笔裁决": tasks["D0"]["输出"], "状态": "待作者核对，不写入正史"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = json.loads(args.file.read_text(encoding="utf-8-sig"))
    result = audit(data) if args.verify else exchange(data["问题"], data.get("提案"), data.get("质询"))
    print(json.dumps(result, ensure_ascii=False, indent=2))
