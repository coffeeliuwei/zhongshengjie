"""本地打包或检查一阶段作业。只读取约定的四份材料。"""
import argparse
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

FILES = ("01-构思.md", "02-初稿与建议.md", "03-我的决定.md", "04-定稿.md")


def checked(data, name):
    if not data.decode("utf-8-sig").strip():
        raise ValueError(f"{name} 为空")
    return data


def review(contents):
    """正文和跨版本的可复核提示，不用机器代替教师判断。"""
    idea, draft, decision, final = [contents[name].decode("utf-8-sig").strip()
                                    for name in FILES]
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
    count = len(clean(final))
    if not 1500 <= count <= 3000:
        notes.append(f"04 正文约 {count} 字，目标 1500～3000 字，请核对篇幅")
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
    return notes


def pack(folder, output):
    if output.suffix.lower() != ".zip":
        raise ValueError("请使用 .zip 文件名，保留原始材料")
    contents = {name: checked((folder / name).read_bytes(), name) for name in FILES}
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        temporary = Path(tmp.name)
    try:
        with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            for name, data in contents.items():
                archive.writestr(name, data)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)


def check(path):
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != sorted(FILES):
            raise ValueError("压缩包根目录应有以下四份材料：" + "、".join(FILES))
        if sum(info.file_size for info in archive.infolist()) > 8 * 1024 * 1024:
            raise ValueError("四份纯文字超过 8 MiB，请检查是否误装其他内容")
        return review({name: checked(archive.read(name), name) for name in FILES})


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
            pack(args.folder, args.zip)
        notes = check(args.zip)
    except (OSError, ValueError, BadZipFile, RuntimeError) as exc:
        parser.exit(1, f"检查失败：{exc}\n")
    print("仅检查材料，未验证环境、入库或本人操作。请参加课堂核验，按老师开放时间提交。")
    print(f"四份材料齐全且可读：{args.zip.resolve()}")
    for note in notes:
        print("交前复核：" + note)
    if not notes:
        print("自动抽查未发现明显问题，请本人确认定稿落实了决定。")


if __name__ == "__main__":
    main()
