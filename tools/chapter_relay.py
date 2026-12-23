"""Prepare independent writing tasks and verify their external handoffs, locally."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from tools.chapter_recall import WRITERS, plan, recall, visible


def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def latest_mentions(recent, hits, query):
    """Surface newer evidence for repeated terms, without asserting it is true."""
    past = {word for h in hits for word in h["命中"]}
    found = []
    for row in reversed(recent):
        for sentence in reversed(re.split(r"(?<=[。！？])|\n", row["正文"])):
            matched = [w for w in query if w in past and w in sentence]
            if not matched:
                continue
            past.difference_update(matched)
            if len(sentence) > 180:
                pos = sentence.index(matched[0])
                sentence = sentence[max(0, pos-65):pos+110]
            found.append(dict(章=row["章"], 词=matched, 原句=sentence.strip()))
            if len(found) == 3:
                return found
    return found


def prepare(root, chapters, number, writer, scene, *, search=True, terms=None,
            recent_budget=2400, excerpt_budget=480, view=None, profile=None):
    """Return data for one writer. No model calls, database access, or writes."""
    root = Path(root).resolve(strict=True)
    if writer not in WRITERS or type(number) is not int or number < 1:
        raise ValueError("请指定写手和正整数章号")
    if not scene.strip() or type(recent_budget) is not int or recent_budget < 2:
        raise ValueError("场景不能为空，近期正文预算至少为 2")
    rows = {}
    for row in chapters:
        i = row["章"]
        if type(i) is not int or i < 1 or i in rows:
            raise ValueError("重复或无效章号")
        rows[i] = row
    if view is not None and (not isinstance(view, str) or not view.strip()):
        raise ValueError("视角不能为空")
    allowed = {i: row for i, row in rows.items() if i < number and visible(row, view)}
    recent = []
    for i in range(max(1, number - 2), number):
        if i not in rows:
            raise ValueError(f"缺少第{i}章交接")
        if i not in allowed:
            continue
        path = (root / rows[i]["文件"]).resolve(strict=True)
        if root not in path.parents or path.suffix.lower() not in {".txt", ".md"}:
            raise ValueError("近期正文不在本书目录内")
        source = path.read_text(encoding="utf-8-sig").strip()
        if not source:
            raise ValueError(f"第{i}章正文为空")
        tail = source[-(recent_budget // min(2, number - 1)):]
        recent.append(dict(章=i, 正文=tail, 已截断=tail != source, 指纹=digest(source)))
    query = (plan(writer, scene, profile) if terms is None else terms) if search and number > 3 else []
    if search and terms is None and number > 3:
        # Use the author's own vocabulary, without importing any future values.
        local = []
        for i, row in allowed.items():
            for event in row.get("事件", []):
                for field in ("对象", "值"):
                    word = event.get(field)
                    if isinstance(word, str) and 2 <= len(word) <= 24 and word in scene:
                        local.append(word)
        query = list(dict.fromkeys(local + query))[:12]
    hits = recall(root, list(allowed.values()), number, writer, query, excerpt_budget, view=view, profile=profile)
    role, duty, _ = WRITERS[writer]
    return dict(章=number, 视角=view, 隔离章=sorted(i for i in rows if i < number and i not in allowed),
                写手=writer, 技能="novelist-" + role, 职责=duty, 场景=scene,
                近期=recent, 检索词=query, 命中=hits, 新旧核对=latest_mentions(recent, hits, query))


def verify(tasks):
    """Audit exported client tasks in order. Does not attest to the client's identity."""
    def normal(text):
        return text.replace("\r\n", "\n").replace("\r", "\n").strip()

    sessions = set()
    previous = []
    writers = set()
    for n, task in enumerate(tasks, 1):
        sid, writer = task["会话"], task["写手"]
        prompt, output = task["输入"], task["输出"]
        if (task["章"] != n or writer not in WRITERS or not sid.strip()
                or sid in sessions or not output.strip() or writer not in prompt):
            raise ValueError(f"第{n}章任务、写手或独立会话记录有误")
        for source in previous[-2:]:
            if normal(source) not in normal(prompt):
                raise ValueError(f"第{n}章缺少前文交接")
        for hit in task.get("命中", []):
            i = hit["章"]
            if not 1 <= i < n - 2 or not normal(hit["原文"]) or normal(hit["原文"]) not in normal(prompt):
                raise ValueError(f"第{n}章引用越界或未传给写手")
            source = previous[i-1]
            start, stop = hit["起"], hit["止"]
            if type(start) is not int or type(stop) is not int or not 0 <= start < stop <= len(source):
                raise ValueError(f"第{n}章引文坐标无效")
            if normal(source[start:stop]) != normal(hit["原文"]):
                raise ValueError(f"第{n}章引文和来源不一致")
        sessions.add(sid)
        writers.add(writer)
        previous.append(output)
    return dict(独立会话=len(sessions), 写手=sorted(writers), 交接=max(0, len(sessions)-1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    new = sub.add_parser("prepare")
    new.add_argument("notes", type=Path)
    new.add_argument("number", type=int)
    new.add_argument("writer", choices=WRITERS)
    new.add_argument("scene")
    new.add_argument("--profile", type=Path)
    new.add_argument("--view")
    new.add_argument("--arc", type=Path, help="主笔用的人物与伏笔计划")
    new.add_argument("--state", type=Path)
    new.add_argument("--history", nargs="+")
    new.add_argument("--terms", nargs="+")
    new.add_argument("--no-search", action="store_true")
    sub.add_parser("verify").add_argument("tasks", type=Path)
    args = parser.parse_args()
    if args.action == "verify":
        result = verify(json.loads(args.tasks.read_text(encoding="utf-8-sig")))
    else:
        result = prepare(args.notes.parent, json.loads(args.notes.read_text(encoding="utf-8-sig")),
                         args.number, args.writer, args.scene, terms=args.terms,
                         search=not args.no_search, view=args.view,
                         profile=json.loads(args.profile.read_text(encoding="utf-8-sig")) if args.profile else None)
        if args.arc:
            from tools.story_arc import brief
            if args.view or args.no_search:
                parser.error("主笔回查前文时不能指定限知角色或关闭检索")
            if args.arc.resolve().parent != args.notes.resolve().parent:
                parser.error("人物计划须和章节记录放在同一目录")
            result["主笔专用"] = brief(
                args.notes.parent, json.loads(args.notes.read_text(encoding="utf-8-sig")),
                json.loads(args.arc.read_text(encoding="utf-8-sig")), args.number)
        if args.history and not args.state:
            parser.error("--history 需要 --state")
        if args.state:
            from tools.story_state import project
            if args.state.resolve().parent != args.notes.resolve().parent:
                parser.error("状态记录要和本书的章节记录放在同一目录")
            events = json.loads(args.state.read_text(encoding="utf-8-sig"))
            result["已核状态"] = project(args.notes.parent, events, args.number, args.view)
            if args.history:
                result["变化经过"] = project(args.notes.parent, events, args.number,
                                             args.view, history=args.history)
    print(json.dumps(result, ensure_ascii=False, indent=2))
