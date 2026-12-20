"""课堂轻量检查，仅用标准库，不下载模型、不写配置、不修改数据库。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from importlib.util import find_spec
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]


def engine_ready():
    try:
        proc = subprocess.run(["docker", "info", "--format", "{{.OSType}}"],
                              timeout=6, capture_output=True)
        return proc.returncode == 0 and proc.stdout.strip() == b"linux"
    except (OSError, subprocess.TimeoutExpired):
        return False


def diagnose(root=ROOT):
    issues = []
    if not shutil.which("rg"):
        print("提示 当前终端没找到 rg。若 OpenCode 报 ripgrep execution failed，"
              "让助手检查客户端自带的 rg.exe 并只在本终端补 PATH，重启客户端后试一次 skill。"
              "也可以直接读项目 SKILL.md，记录为手动加载。")

    def report(name, ok, action):
        print(("通过 " if ok else "待处理 ") + name + ("" if ok else "，" + action))
        if not ok:
            issues.append(name)

    print("解释器", sys.executable, sys.version.split()[0], "项目", root)
    report("Python 3.13", sys.version_info[:2] == (3, 13), "为完整工作流选择 3.13")
    for file in ("skills/novel/novel-workflow/SKILL.md", "tools/classroom_zip.py",
                 "docs/安装样例/02-剧情维度/课堂伏笔.md"):
        report(file, (root / file).is_file(), "确认项目完整并打开正确的目录")
    print("Git 可用" if shutil.which("git") else "未找到 Git，使用项目 ZIP 可略过")
    missing = [n for n in ("torch", "sentence_transformers", "FlagEmbedding", "qdrant_client")
               if find_spec(n) is None]
    report("推理依赖", not missing, "按学生指导书第 4 步补齐 " + ", ".join(missing))
    report("Docker Linux 引擎", engine_ready(),
           "启动 Docker Desktop，等待就绪后复测，检查 WSL 和 Linux 容器模式")
    try:
        cfg = json.loads((root / "config.json").read_text(encoding="utf-8-sig"))
        paths, db, model = cfg["paths"], cfg["database"], cfg["model"]
        report("项目目录", Path(paths["project_root"]).resolve() == root.resolve(),
               "备份后将 paths.project_root 设为实际项目目录")
        path = (os.getenv("BGE_M3_MODEL_PATH") or os.getenv("NOVEL_MODEL_PATH")
                or model.get("model_path") or model["embedding"].get("model_path"))
        m = Path(path or "")
        ready = all((m / name).is_file() for name in
                    ("config.json", "tokenizer.json", "sparse_linear.pt", "colbert_linear.pt"))
        ready &= any((m / n).is_file() and (m / n).stat().st_size > 100000000
                     for n in ("pytorch_model.bin", "model.safetensors"))
        report("模型文件", ready, "按学生指导书第 5 步补齐权重和分词文件，检查环境变量覆盖")
        host, port = db["qdrant_host"], int(db["qdrant_port"])
        url = f"http://{host}:{port}"
        if os.getenv("QDRANT_URL", url).rstrip("/") != url:
            report("地址覆盖", False, "当前终端 QDRANT_URL 与配置不同，暂不访问")
            return issues
        if host not in ("127.0.0.1", "localhost") or db["qdrant_url"].rstrip("/") != url:
            report("本机地址", False, "核对 database 的主机、端口和 URL，暂不访问")
            return issues
        http = build_opener(ProxyHandler({}))

        def read(route):
            with http.open(url + route, timeout=4) as response:
                return json.load(response)["result"]

        names = {item["name"] for item in read("/collections")["collections"]}
        key = db["collections"]["writing_techniques"]
        if key in names and key.isidentifier():
            count = read("/collections/" + key)["points_count"]
            report(f"{url} 技法条数 {count}", count > 0, "检查上次入库结果，不要重建已有库")
        else:
            report("技法集合", False, "核实归属，仅在自己的全新空库执行样例入库")
    except (OSError, KeyError, ValueError, TypeError) as error:
        report("配置或数据库", False, type(error).__name__ + "，核对配置、容器和本机端口")
    print("最终验收还需运行项目检索并读到真实标题。基础创作和打包可单独进行。")
    return issues


if __name__ == "__main__":
    sys.exit(int(not engine_ready()) if "--engine-only" in sys.argv else int(bool(diagnose())))
