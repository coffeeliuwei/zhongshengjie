"""
项目骨架生成器 - 众生界 (tree-sitter 0.25+)
输出: docs/PROJECT_SKELETON.md
覆盖: core/ modules/ tools/ scripts/ config/ .vectorstore/ .novel-extractor/
"""
import io
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import tree_sitter_python as tspython
from tree_sitter import Language, Parser

PY = Language(tspython.language())
parser = Parser(PY)

PROJECT_ROOT = Path(__file__).parent.parent
OUT_FILE = PROJECT_ROOT / "docs" / "PROJECT_SKELETON.md"

SCAN_DIRS = [
    "core",
    "modules",
    "tools",
    "scripts",
    "config",
    ".vectorstore",
    ".novel-extractor",
]


def get_docstring(node, src: bytes) -> str:
    """提取函数/类的第一个字符串作为 docstring"""
    body = node.child_by_field_name("body")
    if not body:
        return ""
    for child in body.children:
        if child.type == "expression_statement":
            for sub in child.children:
                if sub.type == "string":
                    raw = src[sub.start_byte:sub.end_byte].decode("utf-8", errors="replace")
                    # 去掉引号，取第一行
                    text = raw.strip('"""').strip("'''").strip('"').strip("'").strip()
                    first_line = text.splitlines()[0].strip() if text else ""
                    return first_line[:80]
    return ""


def get_params(func_node, src: bytes) -> str:
    params_node = func_node.child_by_field_name("parameters")
    if not params_node:
        return "()"
    return src[params_node.start_byte:params_node.end_byte].decode("utf-8", errors="replace")


def get_return_annotation(func_node, src: bytes) -> str:
    ret = func_node.child_by_field_name("return_type")
    if ret:
        return " -> " + src[ret.start_byte:ret.end_byte].decode("utf-8", errors="replace").lstrip("->").strip()
    return ""


def analyze_file(py_file: Path) -> dict:
    """提取文件的模块信息：docstring、imports、类、顶层函数"""
    result = {"docstring": "", "imports": [], "classes": [], "functions": []}
    try:
        src = py_file.read_bytes()
    except Exception:
        return result

    tree = parser.parse(src)
    root = tree.root_node

    for i, child in enumerate(root.children):
        t = child.type

        # 模块 docstring（第一个表达式字符串）
        if i == 0 and t == "expression_statement":
            for sub in child.children:
                if sub.type == "string":
                    raw = src[sub.start_byte:sub.end_byte].decode("utf-8", errors="replace")
                    text = raw.strip('"""').strip("'''").strip('"').strip("'").strip()
                    result["docstring"] = text.splitlines()[0].strip()[:100]

        # import
        elif t in ("import_statement", "import_from_statement"):
            line = src[child.start_byte:child.end_byte].decode("utf-8", errors="replace").strip()
            if len(line) < 120:
                result["imports"].append(line)

        # 顶层类
        elif t == "class_definition":
            name_node = child.child_by_field_name("name")
            if not name_node:
                continue
            class_name = name_node.text.decode()
            doc = get_docstring(child, src)

            # 基类
            args_node = child.child_by_field_name("superclasses")
            bases = ""
            if args_node:
                bases = src[args_node.start_byte:args_node.end_byte].decode("utf-8", errors="replace")

            methods = []
            body = child.child_by_field_name("body")
            if body:
                for mchild in body.children:
                    if mchild.type == "function_definition":
                        mname_node = mchild.child_by_field_name("name")
                        if not mname_node:
                            continue
                        mname = mname_node.text.decode()
                        params = get_params(mchild, src)
                        ret = get_return_annotation(mchild, src)
                        mdoc = get_docstring(mchild, src)
                        methods.append({
                            "name": mname,
                            "params": params,
                            "return": ret,
                            "doc": mdoc,
                        })

            result["classes"].append({
                "name": class_name,
                "bases": bases,
                "doc": doc,
                "methods": methods,
            })

        # 顶层函数
        elif t == "function_definition":
            name_node = child.child_by_field_name("name")
            if not name_node:
                continue
            fname = name_node.text.decode()
            params = get_params(child, src)
            ret = get_return_annotation(child, src)
            doc = get_docstring(child, src)
            result["functions"].append({
                "name": fname,
                "params": params,
                "return": ret,
                "doc": doc,
            })

    return result


def format_file_section(rel_path: str, info: dict) -> str:
    lines = []
    lines.append(f"\n### `{rel_path}`")
    if info["docstring"]:
        lines.append(f"> {info['docstring']}")

    for cls in info["classes"]:
        bases = f"({cls['bases']})" if cls["bases"] else ""
        lines.append(f"\n**class {cls['name']}{bases}**")
        if cls["doc"]:
            lines.append(f"  _{cls['doc']}_")
        for m in cls["methods"]:
            doc_str = f"  # {m['doc']}" if m["doc"] else ""
            lines.append(f"  - `{m['name']}{m['params']}{m['return']}`{doc_str}")

    for fn in info["functions"]:
        doc_str = f"  # {fn['doc']}" if fn["doc"] else ""
        lines.append(f"\n- `def {fn['name']}{fn['params']}{fn['return']}`{doc_str}")

    return "\n".join(lines)


def main():
    now = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M")
    sections = []
    total_files = 0
    total_classes = 0
    total_functions = 0

    for scan_dir in SCAN_DIRS:
        scan_path = PROJECT_ROOT / scan_dir
        if not scan_path.exists():
            continue

        dir_files = sorted(scan_path.rglob("*.py"))
        dir_files = [f for f in dir_files if "__pycache__" not in str(f)]
        if not dir_files:
            continue

        dir_section = [f"\n## `{scan_dir}/`\n"]

        for py_file in dir_files:
            rel = str(py_file.relative_to(PROJECT_ROOT)).replace("\\", "/")
            info = analyze_file(py_file)

            has_content = info["classes"] or info["functions"]
            if not has_content:
                continue

            total_files += 1
            total_classes += len(info["classes"])
            total_functions += len(info["functions"])
            dir_section.append(format_file_section(rel, info))

        sections.append("\n".join(dir_section))

    header = f"""# 众生界项目骨架

> **自动生成** | {now} (Asia/Shanghai)
> **用途**: 供 AI 快速认知项目结构，不含实现细节
> **覆盖**: {total_files} 个文件 / {total_classes} 个类 / {total_functions} 个函数
> **更新**: git pre-commit hook 自动触发（.py 变更时重新生成）

---

## 目录索引

| 目录 | 职责 |
|------|------|
| `core/` | 核心业务：对话路由、检索、配置、生命周期 |
| `modules/` | 功能模块：知识库、验证、可视化、迁移 |
| `tools/` | CLI 工具：构建/同步/分析/提炼 |
| `scripts/` | 定时/批量脚本 |
| `config/` | 维度配置 |
| `.vectorstore/` | 向量库运维工具 |
| `.novel-extractor/` | 外部小说提炼引擎 |

---
"""

    out = header + "\n".join(sections)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(out, encoding="utf-8")
    print(f"生成完成: {OUT_FILE}")
    print(f"覆盖: {total_files} 文件 / {total_classes} 类 / {total_functions} 函数")


if __name__ == "__main__":
    main()
