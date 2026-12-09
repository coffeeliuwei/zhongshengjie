"""本地打包或检查一阶段作业。只读取约定的四份材料。"""
import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

FILES = ("01-构思.md", "02-初稿与建议.md", "03-我的决定.md", "04-定稿.md")


def checked(data, name):
    if not data.decode("utf-8-sig").strip():
        raise ValueError(f"{name} 为空")
    return data


def pack(folder, output):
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
        for name in FILES:
            checked(archive.read(name), name)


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
        check(args.zip)
    except (OSError, ValueError, BadZipFile) as exc:
        parser.exit(1, f"检查失败：{exc}\n")
    print(f"四份材料齐全且可读：{args.zip}")


if __name__ == "__main__":
    main()
