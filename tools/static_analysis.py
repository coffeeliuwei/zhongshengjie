"""
Tree-sitter 静态分析 - 众生界项目 (tree-sitter 0.25+)
检查：裸 except / 残留 print / 超长函数 / TODO-FIXME
"""
import io
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from pathlib import Path

import tree_sitter_python as tspython
from tree_sitter import Language, Parser

PY = Language(tspython.language())
parser = Parser(PY)

PROJECT_ROOT = Path(__file__).parent.parent
SCAN_DIRS = ["core", "modules", "tools", "scripts"]

# 这些文件是命令行工具，print 是合法输出，不报告
SKIP_PRINT_FILES = {"cli.py", "build_all.py", "check_env.py", "config_helper.py"}


def walk_nodes(node):
    yield node
    for child in node.children:
        yield from walk_nodes(child)


def in_main_block(node) -> bool:
    """判断节点是否在 if __name__ == '__main__' 块内"""
    p = node.parent
    while p:
        if p.type == "if_statement":
            cond = p.child_by_field_name("condition")
            if cond and b"__name__" in (cond.text or b""):
                return True
        p = p.parent
    return False


def rel(path: Path) -> str:
    return str(path.relative_to(PROJECT_ROOT))


def analyze_file(py_file: Path) -> dict:
    result = {"bare_except": [], "print_call": [], "long_func": [], "todo_fixme": []}
    try:
        src = py_file.read_bytes()
    except Exception:
        return result

    tree = parser.parse(src)
    root = tree.root_node
    skip_print = py_file.name in SKIP_PRINT_FILES

    for node in walk_nodes(root):
        t = node.type

        # 裸 except: except_clause 没有任何 named child（异常类型）
        if t == "except_clause":
            if len(node.named_children) == 0:
                result["bare_except"].append(node.start_point[0] + 1)

        # 残留 print（跳过 CLI 文件和 __main__ 块）
        elif t == "call" and not skip_print:
            func_node = node.child_by_field_name("function")
            if (
                func_node
                and func_node.type == "identifier"
                and func_node.text == b"print"
                and not in_main_block(node)
            ):
                line = node.start_point[0] + 1
                call_text = src[node.start_byte:node.end_byte].decode("utf-8", errors="replace")[:60]
                result["print_call"].append((line, call_text))

        # 超长函数
        elif t == "function_definition":
            name_node = node.child_by_field_name("name")
            body_node = node.child_by_field_name("body")
            if name_node and body_node:
                length = body_node.end_point[0] - body_node.start_point[0]
                if length > 80:
                    result["long_func"].append(
                        (name_node.start_point[0] + 1, name_node.text.decode(), length)
                    )

        # TODO / FIXME / HACK
        elif t == "comment":
            text = node.text.decode("utf-8", errors="replace")
            if any(kw in text.upper() for kw in ("TODO", "FIXME", "HACK")):
                result["todo_fixme"].append((node.start_point[0] + 1, text[:70]))

    return result


def main():
    all_issues: dict = {
        "bare_except": [],
        "print_call": [],
        "long_func": [],
        "todo_fixme": [],
    }

    scanned = 0
    for scan_dir in SCAN_DIRS:
        scan_path = PROJECT_ROOT / scan_dir
        if not scan_path.exists():
            continue
        for py_file in sorted(scan_path.rglob("*.py")):
            if "__pycache__" in str(py_file):
                continue
            scanned += 1
            r = rel(py_file)
            result = analyze_file(py_file)
            for line in result["bare_except"]:
                all_issues["bare_except"].append((r, line))
            for line, text in result["print_call"]:
                all_issues["print_call"].append((r, line, text))
            for line, name, length in result["long_func"]:
                all_issues["long_func"].append((r, line, name, length))
            for line, text in result["todo_fixme"]:
                all_issues["todo_fixme"].append((r, line, text))

    sep = "=" * 65
    print(f"扫描文件数: {scanned}\n")

    print(sep)
    print(f"[裸 except]  共 {len(all_issues['bare_except'])} 处")
    print(sep)
    for f, l in all_issues["bare_except"]:
        print(f"  {f}:{l}")

    print()
    print(sep)
    print(f"[残留 print（排除CLI/main块）]  共 {len(all_issues['print_call'])} 处")
    print(sep)
    for f, l, t in all_issues["print_call"]:
        print(f"  {f}:{l}  {t}")

    print()
    print(sep)
    print(f"[超长函数 >80行]  共 {len(all_issues['long_func'])} 处（显示前30）")
    print(sep)
    for f, l, name, length in sorted(all_issues["long_func"], key=lambda x: -x[3])[:30]:
        print(f"  {f}:{l}  {name}()  [{length}行]")

    print()
    print(sep)
    print(f"[TODO / FIXME / HACK]  共 {len(all_issues['todo_fixme'])} 处")
    print(sep)
    for f, l, t in all_issues["todo_fixme"]:
        print(f"  {f}:{l}  {t}")


if __name__ == "__main__":
    main()
