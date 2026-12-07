"""
导出项目所有 Python 文件的语法树 (tree-sitter 0.25+)
输出到 docs/syntax_trees/<相对路径>.txt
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
OUT_DIR = PROJECT_ROOT / "docs" / "syntax_trees"


def node_to_text(node, src: bytes, indent: int = 0) -> str:
    """递归生成语法树文本"""
    prefix = "  " * indent
    start = f"{node.start_point[0]+1}:{node.start_point[1]}"
    end = f"{node.end_point[0]+1}:{node.end_point[1]}"

    if not node.is_named:
        # 匿名节点（标点、关键字）用引号表示
        text = node.text.decode("utf-8", errors="replace")
        return f'{prefix}"{text}"  [{start}-{end}]\n'

    # 命名节点
    line = f"{prefix}({node.type}  [{start}-{end}]"

    if node.child_count == 0:
        # 叶节点，内联显示文本
        text = node.text.decode("utf-8", errors="replace")
        return f'{line}  "{text}")\n'

    # 有子节点，递归展开
    children_text = ""
    for child in node.children:
        children_text += node_to_text(child, src, indent + 1)
    return f"{line}\n{children_text}{prefix})\n"


def dump_file(py_file: Path, out_file: Path):
    try:
        src = py_file.read_bytes()
    except Exception as e:
        out_file.write_text(f"读取失败: {e}\n", encoding="utf-8")
        return

    tree = parser.parse(src)
    root = tree.root_node

    out_file.parent.mkdir(parents=True, exist_ok=True)
    with out_file.open("w", encoding="utf-8") as f:
        f.write(f"# 源文件: {py_file.relative_to(PROJECT_ROOT)}\n")
        f.write(f"# 节点总数: {root.descendant_count}\n\n")
        f.write(node_to_text(root, src))


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    total = 0
    for scan_dir in SCAN_DIRS:
        scan_path = PROJECT_ROOT / scan_dir
        if not scan_path.exists():
            continue
        for py_file in sorted(scan_path.rglob("*.py")):
            if "__pycache__" in str(py_file):
                continue
            rel = py_file.relative_to(PROJECT_ROOT)
            out_file = OUT_DIR / (str(rel).replace("\\", "/").replace("/", "__") + ".txt")
            dump_file(py_file, out_file)
            total += 1
            print(f"[{total}] {rel}")

    print(f"\n完成：{total} 个文件 → {OUT_DIR}")


if __name__ == "__main__":
    main()
