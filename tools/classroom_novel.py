"""Interactive classroom entry: one local novel, five chapters per author review."""
import argparse
import json
import re
import uuid
from pathlib import Path

from tools.chapter_recall import WRITERS
from tools.chapter_relay import prepare, digest
from tools.story_voice import advice
from tools.classroom_zip import original_chapter_notes

ROOT = Path(__file__).resolve().parents[1]


def verified_book(folder):
    from tools.book_lab import get_qdrant_url, verify_personal
    from qdrant_client import QdrantClient
    conf = load(folder / "instance.json")
    url, name = conf["url"], conf["collection"]
    if (not re.fullmatch("http://127[.]0[.]0[.]1:[0-9]+", url)
            or url != get_qdrant_url().rstrip("/")
            or not re.fullmatch("book_lab_[0-9a-f]{32}", name)):
        raise ValueError("请回第5次课核对个人练习库和端口，不要改用其他库")
    client = QdrantClient(url=url, timeout=15)
    try:
        verify_personal(client, name, folder)
    finally:
        client.close()
    return load(folder / "personal.json")["自选书"]


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, data):
    tmp = path.with_name(uuid.uuid4().hex + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path)


def ask(label):
    value = input(label + " > ").strip()
    if not value or len(value) > 250 or "##" in value:
        raise ValueError("请用一行自己的话回答，最多250字，不填章标题")
    return value


def chapter(folder, n):
    path = folder / f"{n:02}.md"
    if path.resolve().parent != folder.resolve() or path.is_symlink():
        raise ValueError("正文只能放在这本书的文件夹内")
    text = path.read_text(encoding="utf-8-sig").strip()
    if not re.search(r"\w", text) or re.search(r"(?m)^\s*#|</?tool_call", text):
        raise ValueError(f"{path.name} 请只放本章正文，不加标题或工具输出")
    return text


def handoff(folder, state, bodies, goal, writer, term):
    first = state["起章"]
    n = first + len(bodies)
    # Chapter relay uses relative indices for a continuous excerpt.
    rows = [dict(章=i+1, 文件=f"{first+i:02}.md") for i in range(len(bodies))]
    packet = prepare(folder, rows, len(rows)+1, writer, goal, terms=[term])
    for group in ("近期", "命中", "新旧核对"):
        for row in packet[group]:
            row["章"] += first-1
    packet.update(章=n, 截止=min(n+4, state["末章"]), 书名=state["书名"],
                  我的构思=state["构思"], 技法取舍=state["技法"], 回查词=term,
                  前次决定=[r["决定"] for r in state["确认"]], 表达提示=advice(bodies),
                  操作="读 novel-workflow 和指定写手技能。先提两案，等作者选定。逐章写纯正文，每章审核后再继续，不擅自确认。")
    return packet


def emit(state, bodies, usage, choice, quote):
    if quote not in "\n".join(bodies):
        raise ValueError("作品原句须从正文中逐字复制")
    start = state["起章"]
    story = "# " + state["书名"] + "\n\n" + "\n\n".join(
        f"## 第{n}章\n\n{body}" for n, body in enumerate(bodies, start))
    notes = original_chapter_notes(story)
    if notes or len(re.sub(r"[\W_]", "", "".join(bodies))) < 1500:
        raise ValueError("；".join(notes) or "正文合计还不到1500字")
    if not any(row["回查"] for row in state["确认"]):
        raise ValueError("缺少旧章命中，先回查贯穿全书的线索")
    book = state["书源"]
    lines = [story, "## 创作记录", "我的构思：" + state["构思"], "项目使用：" + usage,
             "我的取舍：" + choice, "作品原句：" + quote, "## 本机接力",
             f"练习库：{book['练习库']}｜版本：{book['版本']}｜段号：{book['段号']}",
             "技法取舍：" + state["技法"]]
    for row in state["确认"]:
        lines.append(f"第{row['起']}至{row['止']}章｜{row['写手']}｜回查{row['回查']}｜"
                     f"{row['回查词']}｜{row['摘要']}｜{row['决定']}")
    return "\n\n".join(lines)+"\n"


def run(root, rewind=False):
    folder = root / ".course" / "novel"
    for path in (folder.parent, folder):
        if path.resolve().parent != path.parent or path.is_symlink():
            raise ValueError("请用项目内独立的 .course/novel 目录")
    file = folder / "进度.json"
    if not file.exists():
        if folder.exists() and any(folder.iterdir()):
            raise ValueError("已有文件却没有进度，先核实所在副本，不覆盖")
        book = verified_book(folder.parent / "library")
        print("本机检索回读", book["问题"], "第", book["段号"], "段", book["命中"])
        first = int(input("从第几章开始？新书直接回车 > ").strip() or "1")
        count = int(input("本次连续写多少章？回车选30 > ").strip() or "30")
        if first < 1 or count < 30:
            raise ValueError("章号从1起，至少连续30章")
        state = dict(书名=ask("书名"), 起章=first, 末章=first+count-1, 确认=[],
                     构思=ask("谁遇到了什么难题，结局想往哪走"),
                     技法=ask("从自选书命中学到什么，采用或放弃的理由"),
                     书源={k:book[k] for k in ("练习库", "版本", "段号")})
        folder.mkdir(parents=True, exist_ok=True)
        save(file, state)
    state = load(file)
    records = state["确认"]
    if rewind:
        n = int(ask("从哪一章所在批次重查？只撤销该批及以后确认，保留正文"))
        if n < state["起章"] or n > state["末章"]:
            raise ValueError("超出本书范围")
        state["确认"] = records = [r for r in records if r["止"] < n]
        state.pop("任务", None)
        save(file, state)
    bodies = []
    for r in records:
        group = [chapter(folder, n) for n in range(r["起"], r["止"]+1)]
        if digest("\n\n".join(group))[:16] != r["摘要"]:
            raise ValueError(f"第{r['起']}章起的正文有变化，运行时加 --recheck 从该批重查")
        bodies.extend(group)
    start = state["起章"] + len(bodies)
    if start <= state["末章"] and "任务" in state:
        packet = state["任务"]
        stop = packet["截止"]
        missing = [n for n in range(start, stop+1) if not (folder / f"{n:02}.md").exists()]
        if missing:
            save(folder / "接力.json", packet)
            print(f"本批第{start}至{stop}章，缺第{missing[0]}章。让助手读取 .course/novel/接力.json 接着做。")
            return
        group = [chapter(folder, n) for n in range(start, stop+1)]
        if len(set(bodies+group)) != len(bodies+group):
            raise ValueError("发现重复章，请先对照内容")
        print(f"《{state['书名']}》第{start}至{stop}章，末句附近：", group[-1][-90:])
        print("前文命中", [(r["章"], r["原文"][:60]) for r in packet["命中"]])
        if stop == state["末章"]:
            temp = "\n".join(f"## 第{i}章\n{b}" for i,b in enumerate(bodies+group,state["起章"]))
            if original_chapter_notes(temp) or len(re.sub(r"[\W_]", "", "".join(bodies+group))) < 1500:
                raise ValueError("先检查重复章、空章和1500字总量")
        decision = ask("读过这批后，请写你采纳或拒绝哪条建议、理由和下一步后果")
        records.append(dict(起=start, 止=stop, 写手=packet["写手"], 决定=decision,
                            回查词=packet["回查词"], 回查=packet["命中"][0]["章"] if packet["命中"] else 0,
                            摘要=digest("\n\n".join(group))[:16]))
        del state["任务"]
        save(file, state)
        bodies.extend(group)
        start = stop+1
    if start > state["末章"]:
        output = emit(state, bodies, ask("哪两章、什么原句、怎么处理"), ask("一次具体取舍及理由"),
                      ask("从正文复制体现决定的一句话"))
        path = folder / "05-自由创作.md"
        if path.exists():
            path = folder / ("05-自由创作-" + uuid.uuid4().hex[:8] + ".md")
        with path.open("x", encoding="utf8") as out:
            out.write(output)
        print("导出完成，核对后复制到作业目录并使用规定的05文件名：", path)
        return
    goal = ask(f"从第{start}章开始，这批要解决什么冲突")
    writer = input("本批主笔 苍澜、剑尘、墨言、玄一、云溪，回车选墨言 > ").strip() or "墨言"
    if writer not in WRITERS:
        raise ValueError("请从五位写手中选择")
    term = ask("输入一个反复出现的人名或物品名，第二批起从旧章查")
    if "｜" in term or len(term) > 24:
        raise ValueError("用24字以内的人名或物品名，不要加分隔符")
    packet = handoff(folder, state, bodies, goal, writer, term)
    if bodies and not packet["命中"]:
        print("没有命中。换一个较早章节中出现的原词，最近两章不算旧章。")
        if packet["截止"] == state["末章"] and not any(r["回查"] for r in records):
            raise ValueError("再次运行，换词回查，不会丢失已确认正文")
    state["任务"] = packet
    save(file, state)
    save(folder / "接力.json", packet)
    print(f"《{state['书名']}》第{start}至{packet['截止']}章，主笔{writer}，技能", packet["技能"])
    print("旧章命中", [(h["章"], h["原文"][:60]) for h in packet["命中"]])
    print("已生成 .course/novel/接力.json。请把任务交给助手，读完本批后再运行同一命令。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--recheck", action="store_true")
    args = parser.parse_args()
    try:
        run(ROOT, args.recheck)
    except (OSError, ValueError, KeyError, EOFError) as exc:
        parser.exit(1, f"未完成：{exc}。检查第5课个人库、进度和正文文件，再运行同一命令。\n")
