# 用本机 AI 助手安装众生界

在 OpenCode、WorkBuddy、Codex 或 Claude Code 中打开作业文件夹，复制下面整段话。

```text
我是学生，请直接在我的电脑上完成众生界基础实训，用中文和我交流。
1. 查看当前文件夹。已有众生界仓库就复用，保留我的作业。否则在可写目录执行 git clone --depth 1 https://github.com/coffeeliuwei/zhongshengjie.git zhongshengjie 并进入新目录。同名目录已被占用就换一个新名字。网络无法访问时，帮我打开老师提供的项目 ZIP，找到同时包含 README.md、core、skills 的那一层。
2. 读仓库 AGENTS.md。检查本机 Python，优先使用 Python 3.13，创建或复用项目自己的 .venv。用其中的解释器实际执行 python -m core --help 和 python -m core switch-world --list。Windows 下可直接调用 .\.venv\Scripts\python.exe，无需激活环境。
3. 检查 skills/novel/novel-workflow/SKILL.md 是否可读。如果工具没有同名快捷命令，就直接读该文件。告诉我实际项目路径、解释器路径、退出码和列出的世界观。
4. 继续执行 docs/实训指导书_学生版.md 的“完整安装：从一台 Windows 电脑到第一次本地检索”第 1–6 节。先检查 Windows、磁盘、WSL、Docker、显卡和现有数据库，再安装缺项。使用本机虚拟环境，按 CPU 或 NVIDIA 分支安装 PyTorch，下载或接入离线 BGE-M3，改成本机路径。只向自己的新空库写课堂样例，已有库直接读。逐步执行并复测，直到返回一条真实技法；列出实际设备、模型路径、数据库地址、条数和命中标题。遇到管理员授权、重启或必须领取的离线文件时，告诉我下一步怎么做，恢复后从该步继续。
```

完成后继续做[第一个场景](docs/实训指导书_学生版.md)。
