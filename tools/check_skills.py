"""Offline classroom check. Only restore missing tracked files on explicit request."""
import argparse
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("novel-workflow novel-inspiration-ingest novelist-technique-search "
         "novelist-shared novelist-connoisseur novelist-evaluator novelist-canglan "
         "novelist-xuanyi novelist-moyan novelist-jianchen novelist-yunxi").split()


def check(root, repair=False):
    missing = []
    invalid = []
    entries = {}
    for folder in ("skills/novel", ".agents/skills", ".codebuddy/skills", ".workbuddy/skills"):
        count = 0
        for name in NAMES:
            original = folder == "skills/novel"
            key = name if original else "zhongshengjie-" + name
            path = root / folder / key / "SKILL.md"
            rel = path.relative_to(root).as_posix()
            if path.resolve() != path:
                invalid.append(rel)
                continue
            if not path.exists():
                missing.append(rel)
                continue
            try:
                data = path.read_text(encoding="utf-8-sig").strip()
            except (OSError, UnicodeError):
                invalid.append(rel)
                continue
            header = data.split("---", 2)
            if not data or (not original and (
                    len(header) != 3 or header[0] or
                    "name: " + key not in header[1].splitlines() or
                    "description:" not in header[1] or
                    f"(../../../skills/novel/{name}/SKILL.md)" not in header[2])):
                invalid.append(rel)
                continue
            if not original and entries.setdefault(name, header[1]) != header[1]:
                invalid.append(rel + " 与其他客户端的技能名称或描述不一致")
                continue
            count += 1
        print(f"{folder:20} {count:2}/11")
    for route, marker in (
        ("skills/novel/short-story.md", "## 复核"),
        ("skills/novel/course-long.md", "--export"),
        ("skills/novel/novel-workflow/阶段参考.md", "阶段细节参考"),
    ):
        try:
            if marker not in (root / route).read_text(encoding="utf-8-sig"):
                invalid.append(route)
        except FileNotFoundError:
            missing.append(route)
        except (OSError, UnicodeError):
            invalid.append(route)
    for item in invalid:
        print("请检查内容或链接（不会覆盖）", item)
    for item in missing:
        print("缺少", item)
    if not missing and not invalid:
        print("文件检查通过。请在助手里继续检查技能调用和独立任务。")
        return 0
    if missing and repair and (root / ".git").exists():
        try:
            for item in missing:
                data = subprocess.check_output(["git", "show", "HEAD:" + item], cwd=root)
                target = root / item
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    stream.write(data)
                print("已从本地 Git 提交补回", item)
        except (OSError, subprocess.CalledProcessError):
            print("未能补齐，请从同版本完整项目中复制缺少的文件。")
            return 1
        return check(root)
    if missing:
        print("Git 下载可加 --repair 补缺。ZIP 下载请重新完整解压到新文件夹。")
    return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repair", action="store_true", help="仅从当前 Git 提交补回缺失文件")
    raise SystemExit(check(ROOT, parser.parse_args().repair))
