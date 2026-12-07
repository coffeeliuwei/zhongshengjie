# 用本机 AI 助手安装众生界

在 OpenCode、WorkBuddy、Codex 或 Claude Code 中打开作业文件夹，复制下面整段话。

```text
我是学生，请直接在我的电脑上完成众生界基础实训，用中文和我交流。
1. 查看当前文件夹。已有众生界仓库就复用，保留我的作业。否则在可写目录执行 git clone --depth 1 https://github.com/coffeeliuwei/zhongshengjie.git zhongshengjie 并进入新目录。同名目录已被占用就换一个新名字。网络无法访问时，帮我打开老师提供的项目 ZIP，找到同时包含 README.md、core、skills 的那一层。
2. 读仓库 AGENTS.md。检查本机 Python，优先使用 Python 3.13，创建或复用项目自己的 .venv。用其中的解释器实际执行 python -m core --help 和 python -m core switch-world --list。Windows 下可直接调用 .\.venv\Scripts\python.exe，无需激活环境。
3. 检查 skills/novel/novel-workflow/SKILL.md 是否可读。如果工具没有同名快捷命令，就直接读该文件。告诉我实际项目路径、解释器路径、退出码和列出的世界观。
4. 先完成基础练习。等我选做知识库时再配置 Docker、模型和语料。检查 config.json 里老师电脑的路径，按我电脑的实际目录配置，保留已有作业。遇到错误请就地诊断并复测。需要我操作时，一次只告诉我下一步点哪里，以及完成后会看到什么。
```

完成后继续做[第一个场景](docs/实训指导书_学生版.md)。
