"""Configure a fresh, disposable checkout only. No writes to an existing database."""
import argparse
import json
import os
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", required=True, type=int)
    ap.add_argument("--model", required=True, type=Path)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    if not 1024 <= a.port <= 65535:
        ap.error("检查映射端口")
    url = f"http://127.0.0.1:{a.port}"
    data = ROOT / ".course"
    path = ROOT / "config.json"
    raw = path.read_bytes()
    cfg = json.loads(raw.decode("utf-8-sig"))
    model = a.model.resolve()
    if not model.is_dir() or not (model / "tokenizer.json").is_file() or not any(
            (model / n).is_file() for n in ("model.safetensors", "pytorch_model.bin")):
        ap.error("请先找到完整 BGE-M3 模型目录，核对 tokenizer.json 和模型权重")
    print("项目", ROOT, "模型", model, "练习目录", data, "数据库", url)
    for k, expected in [("QDRANT_URL", url), ("NOVEL_PROJECT_ROOT", ROOT),
                        ("BGE_M3_MODEL_PATH", model), ("NOVEL_MODEL_PATH", model)]:
        v = os.getenv(k)
        if v and (v.rstrip("/") != url if k == "QDRANT_URL" else Path(v).resolve() != expected):
            ap.error(k + " 与练习目标不一致，请核对当前终端")
    if data.exists() or path.is_symlink():
        ap.error("仅用于首次配置。已有练习请运行 doctor")
    with build_opener(ProxyHandler({})).open(url + "/collections", timeout=5) as response:
        if json.load(response)["result"]["collections"]:
            ap.error("不是新空库，未修改配置")
    if not a.apply:
        print("预览通过，确认个人空库后添加 --apply")
        return
    if (ROOT / ".git").exists():
        import subprocess
        if subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "config.json"], cwd=ROOT).returncode:
            ap.error("已有自定义配置，停止。请在新副本中操作")
    data.mkdir()
    (data / "original.json").write_bytes(raw)
    paths = cfg["paths"]
    paths.update(project_root=ROOT.as_posix(), skills_base_path=(ROOT / "skills").as_posix())
    for key in ("cache_dir", "case_library_dir", "temp_dir", "mobi_temp_dir", "judicial_cases_dir"):
        paths[key] = (data / key).as_posix()
    cfg["database"].update(qdrant_url=url, qdrant_port=a.port, qdrant_host="127.0.0.1")
    cfg["model"]["model_path"] = cfg["model"]["embedding"]["model_path"] = model.as_posix()
    cfg["model"]["hf_cache_dir"] = (data / "hf").as_posix()
    cfg["novel_sources"]["directories"] = [(data / "books").as_posix()]
    cfg["clean_pipeline"]["clean_dir"] = (data / "clean").as_posix()
    cfg["extractor"]["output_dir"] = (data / "extract").as_posix()
    (data / "books").mkdir()
    tmp = data / "new.json"
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf8")
    tmp.replace(path)
    print("已配置新副本。原配置在 .course/original.json，勿提交配置或本机资料。")


if __name__ == "__main__":
    main()
