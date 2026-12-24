"""本地打包或检查一阶段作业。打包时可附加本机实验摘要。"""
import argparse
import hashlib
import struct
import zlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

FILES = ("01-构思.md", "02-初稿与建议.md", "03-我的决定.md", "04-定稿.md", "05-自由创作.md")


def checked(data, name):
    if not data.decode("utf-8-sig").strip():
        raise ValueError(f"{name} 为空")
    return data


def chapters(text):
    """仅按独立二级章标题分段，避免把正文中的章名算作标题。"""
    parts = re.split(r"(?m)^##[ \t]+第([一二三四五六七八九十\d]+)章[^\n]*$", text)
    if parts[1::2] != list("一二三"):
        return []
    return [part.strip() for part in parts[2::2]]


def original_chapter_notes(story):
    """Check the one free-writing manuscript, without changing the three-chapter assignment."""
    parts = re.split(r"(?m)^##[ \t]+第[ \t]*([0-9一二三四五六七八九十百零〇两]+)[ \t]*章[^\n]*$", story)
    def number(label):
        if label.isascii():
            return int(label) if len(label) <= 6 else -1
        if "十" in label and label.count("十") == 1:
            a, b = label.split("十")
            if len(a) <= 1 and len(b) <= 1:
                return (number(a) if a else 1) * 10 + (number(b) if b else 0)
        if len(label) == 1 and label in "一二三四五六七八九":
            return "一二三四五六七八九".index(label) + 1
        return -1

    ids = [number(label) for label in parts[1::2]]
    bodies = [re.sub(r"(?m)^#+.*$|[\W_]", "", part) for part in parts[2::2]]
    notes = []
    for label, body in zip(parts[1::2], bodies):
        if len(body) < 1500:
            notes.append(f"05 第{label}章正文 {len(body)} 字，还差 {1500-len(body)} 字，每章至少 1500 字")
    valid = len(set(body for body in bodies if body))
    if valid < 30:
        notes.append(f"05 自由创作至少 30 章，目前只有 {valid} 章非空且不重复的正文")
    if ids and (ids[0] < 1 or ids != list(range(ids[0], ids[0] + len(ids)))):
        notes.append("05 章号须连续递增，不跳章或重复，建议使用 ## 第1章 标题")
    if len(ids) != valid:
        notes.append("05 有空章或正文完全重复的章节，请核对")
    return notes


def review(contents):
    """正文和跨版本的可复核提示，不用机器代替教师判断。"""
    idea, draft, decision, final, original = [contents[name].decode("utf-8-sig").strip()
                                    for name in FILES]
    idea = idea.partition("## 本机实测 · 环境")[0]
    notes = []
    body = draft.split("## 鉴赏建议", 1)[0].split("## 使用记录", 1)[0]
    def clean(t):
        return re.sub(r"(?m)^#+.*$|[\W_]", "", t)

    if len(clean(idea)) < 15:
        notes.append("01 请核对证背面的话、线索、选择与代价")
    if len(clean(body)) < 100:
        notes.append("02 请保留完整初稿")
    advice = draft.partition("## 鉴赏建议")[2].partition("## 使用记录")[0]
    if len(clean(advice)) < 8:
        notes.append("02 请保留针对初稿原句的具体建议")
    initial, finished = chapters(body), chapters(final)
    if not initial or not all(clean(part) for part in initial):
        notes.append("02 鉴赏建议前请按顺序保留三章初稿，每章用 ## 第一章 这样的标题")
    count = sum(len(clean(part)) for part in finished) if finished else len(clean(final))
    if not 3000 <= count <= 4500:
        notes.append(f"04 正文约 {count} 字，目标 3000～4500 字，请核对篇幅")
    if not finished:
        notes.append("04 请按顺序使用 ## 第一章、## 第二章、## 第三章")
    else:
        for n, part in zip("一二三", finished):
            if len(clean(part)) < 800:
                notes.append(f"04 第{n}章不足 800 字，请检查是否只交了提纲")
            label = f"第{n}章证据"
            found = re.search(r"(?m)^" + label + r"[：:][ \t]*(.+)$", decision)
            excerpt = found[1].strip() if found else ""
            if not excerpt or excerpt not in part:
                notes.append(f"03 的{label}需要逐字出现在 04 第{n}章正文")
        if len({clean(part) for part in finished}) != 3:
            notes.append("04 有重复章节，请核对版本")
    if not re.search(r"(?m)^跨章复核[：:][ \t]*\S", decision):
        notes.append("03 请说明跨章复核时发现的问题和处理依据")
    if len({clean(t) for t in (idea, body, decision, final)}) < 4:
        notes.append("有两份材料的正文相同，请核对是否误用定稿覆盖了初稿")
    if "## 鉴赏建议" not in draft or "## 使用记录" not in draft:
        notes.append("02 请核对鉴赏建议、实际写手和检索情况")
    records = draft.partition("## 使用记录")[2]
    for label, section, fields in (
        ("01", idea, ("环境验证", "架构解释")),
        ("02", records, ("写手", "入库对照", "检索")),
        ("03", decision, ("排错复测", "改进设计")),
    ):
        missing = [field for field in fields if not re.search(
            r"(?m)^[ \t]*(?:[-*] )?" + field + r"[：:][^\S\n]*\S", section)]
        if missing:
            notes.append(label + " 请核对分行记录：" + "、".join(missing))
    line = re.search(r"(?m)^初稿原句[：:][^\S\n]*(.+)$", decision)
    quote = line[1].strip().strip("“”") if line else ""
    if not quote or quote not in body:
        notes.append("03 请核对初稿原句是否逐字出现在 02 初稿中")
    if not all(re.search(r"(?m)^" + key + r"[：:][^\S\n]*\S", decision)
               for key in ("我的决定", "理由")):
        notes.append("03 请核对修改决定和理由")
    if any(mark in decision for mark in ("[原句]", "[概括建议]", "[接受")):
        notes.append("03 还有未换掉的示例文字")
    story, marker, log = original.partition("## 创作记录")
    if not re.search(r"(?m)^# [^\s#]", story):
        notes.append("05 请用 # 自己的书名 写出作品标题")
    notes.extend(original_chapter_notes(story))
    if clean(story) and (clean(story) in clean(final) or clean(story) in clean(body)):
        notes.append("05 与命题稿正文重合，请提交另一部原创小说")
    for key in ("我的构思", "项目使用", "我的取舍"):
        if not marker or not re.search(r"(?m)^" + key + r"[：:][ \t]*\S", log):
            notes.append("05 创作记录缺少" + key)
    quote = re.search(r"(?m)^作品原句[：:][ \t]*(.+)$", log)
    if not quote or not quote[1].strip() or quote[1].strip() not in story:
        notes.append("05 的作品原句应逐字出现在自由创作正文里")
    return notes


ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / ".course/library"
FIELDS = {
    "环境": "系统 Python Docker引擎 主机端口 Docker映射 数据挂载 容器摘要 Qdrant客户端 Qdrant服务端 向量维数 练习库".split(),
    "自选书": "练习库 原稿摘要 清洗摘要 原字数 清洗字数 合格段数 去重段数 版本 本批原有 新增 回读 问题 段号 相似度 命中".split(),
}


def attach(contents, receipt):
    for filename, (section, keys) in zip(FILES, FIELDS.items()):
        record = receipt.get(section)
        if not isinstance(record, dict) or set(record) != set(keys):
            raise ValueError("实验摘要字段不符，请重跑自选书实验")
        text = contents[filename].decode("utf-8-sig")
        heading = "## 本机实测 · " + section
        if heading in text:
            raise ValueError("原稿已有实测块，请使用未附加摘要的作业原稿")
        lines = [heading]
        for key in keys:
            value = str(record[key])
            if not value.isprintable() or len(value) > 100:
                raise ValueError("实测值格式不符，请检查 " + key)
            lines.append(f"- {key}：{value}")
        contents[filename] = (text.rstrip() + "\n\n" + "\n".join(lines) + "\n").encode()


SHOTS = {"docker": (0, "Docker 容器与端口"), "env": (0, "依赖和模型编码"),
         "clean": (1, "自选书清洗"), "qdrant": (1, "Qdrant 回读"),
         "query": (1, "实际查询与命中"), "agent": (4, "自由创作中的助手建议")}
PICTURES = {f"images/{key}.png" for key in SHOTS}
MAX_PACKAGE = 20 * 1024 * 1024
LIMIT = 2 * 1024 * 1024


def png_ok(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) > LIMIT:
        return False
    pos = 8
    image = False
    while pos + 12 <= len(data):
        size = int.from_bytes(data[pos:pos+4], "big")
        tag = data[pos+4:pos+8]
        end = pos + size + 12
        if end > len(data) or zlib.crc32(data[pos+4:end-4]) != int.from_bytes(data[end-4:end], "big"):
            return False
        if pos == 8:
            if tag != b"IHDR" or size != 13:
                return False
            w, h = struct.unpack(">II", data[16:24])
            if not (w and h and w * h <= 25000000):
                return False
        if tag == b"IDAT" and size:
            image = True
        if tag == b"IEND":
            return image and end == len(data) and not size
        pos = end
    return False


def attach_pictures(contents, folder):
    for label, (index, caption) in SHOTS.items():
        rel = f"images/{label}.png"
        path = folder / rel
        if not path.is_file():
            path = folder / (label + ".png")  # 兼容最初放在 MD 旁的两张图
        if not path.is_file():
            continue
        if (path.resolve().parent not in {folder.resolve(), folder.resolve() / "images"}
                or path.is_symlink() or path.stat().st_size > LIMIT or not png_ok(data := path.read_bytes())):
            raise ValueError(f"{path.name} 请重新截为 2 MiB 以内的 PNG 局部图")
        contents[rel] = data
        name = FILES[index]
        if not re.search(rb"!\[[^\]\n]*\]\(" + re.escape(rel.encode()) + rb"\)", contents[name]):
            contents[name] += f"\n\n![{caption}]({rel})\n".encode()


def picture_notes(contents):
    notes = []
    seen = {}
    for label, (index, caption) in SHOTS.items():
        rel = f"images/{label}.png"
        data = contents.get(rel, b"")
        if not png_ok(data):
            notes.append(f"{index + 1:02d} 缺少有效的 {label}.png 本机截图（{caption}）")
            continue
        if not re.search(r"!\[[^\]\n]*\]\(" + re.escape(rel) + r"\)", contents[FILES[index]].decode("utf-8-sig")):
            notes.append(f"{FILES[index]} 缺少相对图片链接 {rel}")
        if data in seen:
            notes.append(f"{seen[data]} 和 {rel} 完全相同，请核对截图")
        seen[data] = rel
    examples = ROOT / "docs/images/实训一"
    sizes = {len(image) for image in seen}
    for file in examples.glob("*.png"):
        if file.stat().st_size in sizes and file.read_bytes() in seen:
            notes.append("发现指导书原图，请截取自己电脑上的运行结果")
            break
    return notes


def chapter_log_notes(chapters, rows, *, final=True):
    if not isinstance(rows, list) or len(rows) != len(chapters) or (final and len(rows) < 30):
        return ["05 逐章记录与正文数量不符或不足30章"]
    prior = {}
    hit = False
    for (number, body), row in zip(chapters, rows):
        if (not isinstance(row, dict) or type(row.get("章")) is not int
                or row["章"] != number or number != chapters[0][0]+len(prior)
                or not isinstance(row.get("决定"), str) or not row["决定"].strip()
                or not isinstance(row.get("回查"), list)
                or row.get("摘要") != hashlib.sha256(body.encode()).hexdigest()[:16]):
            return [f"05 第{number}章正文、章号或作者决定与记录不符"]
        for ref in row["回查"]:
            if (not isinstance(ref, dict) or type(ref.get("章")) is not int
                    or not isinstance(ref.get("原句"), str) or not ref["原句"].strip()
                    or ref["原句"] not in prior.get(ref["章"], "")):
                return [f"05 第{number}章回查不是前文原句"]
            hit = True
        prior[number] = body
    return [] if hit or not final else ["05 缺少前文回查原句"]


def relay_notes(original, book):
    story, _, log = original.replace("\r\n", "\n").partition("## 创作记录")
    header = f"练习库：{book['练习库']}｜版本：{book['版本']}｜段号：{book['段号']}"
    trace = log.partition("## 本机接力")[2]
    if not trace:
        return ["05 缺本机接力，请让助手从本书记录导出"]
    if header not in trace.splitlines():
        return ["05 的练习库、版本或命中段与02不一致，核对开书时的自选书"]
    pieces = re.split(r"(?m)^## 第([0-9]{1,6})章[^\n]*$", story)
    chapters = [(int(n), body.strip()) for n, body in zip(pieces[1::2], pieces[2::2])]
    if "逐章记录 v2" in trace.splitlines():
        try:
            # The packer appends a Markdown image after the JSON array.
            payload = trace.split("\n逐章记录 v2\n", 1)[1].lstrip()
            rows, end = json.JSONDecoder().raw_decode(payload)
            tail = payload[end:].strip()
            if tail and not re.fullmatch(r"!\[[^\]\n]*\]\(images/agent\.png\)", tail):
                return ["05 逐章记录后有无法识别的内容"]
        except (IndexError, ValueError, RecursionError):
            return ["05 逐章记录无法读取"]
        return chapter_log_notes(chapters, rows)
    checks = re.findall(r"(?m)^第([0-9]{1,6})至([0-9]{1,6})章｜(苍澜|剑尘|墨言|玄一|云溪)｜回查([0-9]{1,6})｜([^｜\n]{1,24})｜([0-9a-f]{16})｜([^\n]+)$", trace)
    if len(chapters) < 30 or len(checks) != (len(chapters)+4)//5:
        return ["05 分批确认记录不完整，请用工作流复查后重新导出"]
    hit = False
    for i, (first, last, writer, old, word, stamp, choice) in enumerate(checks):
        group = chapters[5*i:5*i+5]
        text = "\n\n".join(body for n, body in group)
        if ((int(first), int(last)) != (group[0][0], group[-1][0]) or not choice.strip()
                or hashlib.sha256(text.encode()).hexdigest()[:16] != stamp):
            return [f"05 第{group[0][0]}章起的正文与本人确认不一致，请在工作目录修改后用 --recheck 重查"]
        if int(old):
            if not chapters[0][0] <= int(old) < int(first)-2:
                return ["05 回查章号越界，请核对本书前文"]
            if word not in dict(chapters).get(int(old), ""):
                return ["05 回查词与被引用的旧章不一致，检查前文是否改动"]
            hit = True
    return [] if hit else ["05 尚未回查旧章，请重新选择贯穿故事的物品或人物"]


def evidence_notes(contents):
    idea, draft, decision, final, original = (contents[n].decode("utf-8-sig") for n in FILES)
    records = []
    for section, text in (("环境", idea), ("自选书", draft.partition("## 使用记录")[2])):
        block = text.partition("## 本机实测 · " + section)[2]
        fields = dict(re.findall(r"^- (\S+?)：([^\n]+)$", block, re.M))
        if not all(fields.get(k, "").strip() for k in FIELDS[section]):
            return ["未找到完整本机实验摘要，请按第 5 次课完成自选书实验后重新打包"]
        records.append(fields)
    env, book = records
    notes = []
    if env["练习库"] != book["练习库"] or not re.fullmatch("[0-9a-f]{12}", env["练习库"]):
        notes.append("01 和 02 的练习库标识需要核对")
    if "未核实" in env.values():
        notes.append("Docker 信息未核实，请在 01 说明实际检查结果或受阻位置")
    elif env["Docker映射"] != env["主机端口"] + "→6333":
        notes.append("Docker 端口与数据库配置不一致")
    try:
        total, unique, old, added, count, segment = (
            int(book[key]) for key in ("合格段数", "去重段数", "本批原有", "新增", "回读", "段号"))
        if not (int(env["向量维数"]) == 1024 and int(book["原字数"]) > 0
                and int(book["清洗字数"]) > 0 and total >= unique >= 1
                and 0 <= old <= count == old + added == min(unique, 12)
                and 1 <= segment <= count and -1.001 <= float(book["相似度"]) <= 1.001):
            notes.append("请核对维数、段数、回读和命中结果")
    except ValueError:
        notes.append("实测数字无法读取")
    if not re.search(r"(?m)^下载页面[：:][ \t]*https?://[^\s]+", draft.partition("## 使用记录")[2]):
        notes.append("02 请写自己实际下载的电子书公开页面网址")
    for field in ("书源", "清洗对照"):
        if not re.search(r"(?m)^" + field + r"[：:][ \t]*\S", draft.partition("## 使用记录")[2]):
            notes.append("02 使用记录缺少" + field)
    line = re.search(r"(?m)^定稿对应句[：:][ \t]*(.+)$", decision)
    quote = line[1].strip().strip("“”") if line else ""
    if not quote or quote not in final:
        notes.append("03 的定稿对应句需要逐字出现在 04")
    if not re.search(r"(?m)^借鉴判断[：:][ \t]*\S", decision):
        notes.append("03 请说明为什么采用或放弃自选书的命中内容")
    notes.extend(relay_notes(original, book))
    return notes


def pack(folder, output, library=None):
    if output.suffix.lower() != ".zip":
        raise ValueError("请使用 .zip 文件名，保留原始材料")
    if not (folder / FILES[-1]).is_file():
        raise ValueError("缺少必交的 05-自由创作.md。已有四份请保留，完成独立作品后再打包。")
    contents = {name: checked((folder / name).read_bytes(), name) for name in FILES}
    if library and (library / "personal.json").is_file():
        receipt = json.loads((library / "personal.json").read_text(encoding="utf8"))
        conf = json.loads((library / "instance.json").read_text(encoding="utf8"))
        if not isinstance(receipt, dict) or not isinstance(conf, dict):
            raise ValueError("请核对练习库和实测摘要")
        attach(contents, receipt)
        env = receipt["环境"]
        if (conf.get("collection", "")[-12:] != env["练习库"]
                or conf.get("url") != f"http://127.0.0.1:{env['主机端口']}"):
            raise ValueError("实测摘要与当前练习库不同，请重新做自选实验")
    attach_pictures(contents, folder)
    if sum(map(len, contents.values())) > MAX_PACKAGE:
        raise ValueError("含图材料超过 20 MiB，请缩小截图范围")
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        temporary = Path(tmp.name)
    try:
        with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            for name, data in contents.items():
                archive.writestr(name, data)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)


def check(path, evidence=False):
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) == sorted(FILES[:-1]):
            raise ValueError("这是旧版四文件练习包，请保留原稿，补齐必交的 05-自由创作.md 后重新打包")
        entries = archive.namelist()
        if len(entries) != len(set(entries)) or set(entries) - PICTURES - {"images/"} != set(FILES):
            raise ValueError("根目录只放五份指定材料，images 只放约定的 PNG 截图")
        if sum(info.file_size for info in archive.infolist()) > MAX_PACKAGE:
            raise ValueError("全部材料超过 20 MiB，请缩小截图范围")
        contents = {name: checked(archive.read(name), name) for name in FILES}
        for name in PICTURES.intersection(entries):
            data = archive.read(name)
            if not png_ok(data):
                raise ValueError(f"截图无效或超过 2 MiB：{name}")
            contents[name] = data
        return review(contents) + (picture_notes(contents) + evidence_notes(contents) if evidence else [])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    create = commands.add_parser("pack")
    create.add_argument("folder", type=Path)
    create.add_argument("zip", type=Path)
    commands.add_parser("check").add_argument("zip", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "pack":
            pack(args.folder, args.zip, LIBRARY)
        notes = check(args.zip, evidence=True)
    except (OSError, ValueError, BadZipFile, RuntimeError) as exc:
        parser.exit(1, f"检查失败：{exc}\n")
    print("只检查材料与实验记录的一致性，不证明本人操作。早期 ZIP 可继续完善，最后只交更新版。")
    with ZipFile(args.zip) as archive:
        count = len(PICTURES.intersection(archive.namelist()))
    print(f"五份文字材料可读，过程截图 {count}/{len(SHOTS)}：{args.zip.resolve()}")
    if count != len(SHOTS):
        print("当前为练习版。请补齐本人截图再打包，不能用讲义图或同学的截图代替。")
    for note in notes:
        print("交前复核：" + note)
    if not notes:
        print("自动抽查未发现明显问题，请本人确认定稿落实了决定。")


if __name__ == "__main__":
    main()
