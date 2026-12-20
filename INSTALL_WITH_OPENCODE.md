# 让自己的 AI 助手安装众生界

打开 OpenCode、WorkBuddy、Codex 或 Claude Code，选择本机文件夹（例如“文档/小说实训”），把这段话发给它。第一次使用时，允许它在这个文件夹中操作文件、运行终端。

```text
请直接操作我的 Windows 电脑，把众生界装到能从本机数据库查出一条技法。请先读取安装任务书 https://raw.githubusercontent.com/coffeeliuwei/zhongshengjie/master/INSTALL_WITH_OPENCODE.md ，按里面“给助手的执行步骤”使用终端完成安装、排错和验收。项目地址是 https://github.com/coffeeliuwei/zhongshengjie.git 。如果链接打不开，先找当前文件夹或老师给的项目 ZIP 里的 INSTALL_WITH_OPENCODE.md。需要我点击授权或重启时，一次告诉我一个动作；我回来后接着做。
```

## 给助手的执行步骤

你是执行安装的人。使用自己的文件和终端工具运行命令、读取输出、修复后复测。项目下载后读取 [学生指导书的六步安装命令](docs/实训指导书_学生版.md) 和 AGENTS.md。学生指导书每一步末尾都有“卡住时”排错表。先用实际报错匹配该表，运行对应检查和复测；把恢复结果记录到安装进度。学生无需在不同窗口反复抄命令。

1. **先确认你真的能操作这台电脑。** 运行 `Get-Location`、`Get-PSDrive -PSProvider FileSystem` 和 `Get-Command git,py,python,winget,docker,nvidia-smi -ErrorAction SilentlyContinue`。检查系统版本、可用空间、现有项目和安装进度。若当前是只有聊天的界面，让学生打开同一工具的本地项目模式并选择文件夹；明确说出需要启用“文件读写、终端执行”中的哪一项。
2. **取得项目并建立自己的 Python 环境。** 当前目录已有 README.md、core 和 skills 时复用；也检查学生选定目录的直接子目录。新安装先检查 Git 和 Python 3.13。Windows 有 winget 时，对缺项先用 `winget show --id Git.Git -e` 或 `winget show --id Python.Python.3.13 -e` 确认包，再用同一 ID 执行 `winget install --id 包ID -e`。无 winget 时用学生指导书的官方下载入口，帮助学生打开安装器。安装后重新定位可执行文件，必要时重开终端。执行 `git clone --depth 1 https://github.com/coffeeliuwei/zhongshengjie.git zhongshengjie`，遇同名非项目目录就用新目录。GitHub 不可达时，解压老师给的完整 ZIP 到新目录并识别真实根目录。按指导书创建或复用 .venv，后面始终使用其 Python 完整路径。实际执行 `-m core --help` 和 `-m core switch-world --list`。
3. **启动 WSL 2 和 Docker。** 执行 `wsl --status`、`wsl --version` 和 `docker version`。WSL 缺失时发起安装，已有旧版则更新；涉及管理员授权和重启时按下面的断点规则处理。Docker Desktop 缺失时可先核实 winget 包 `Docker.DockerDesktop` 再安装，或打开指导书的官方安装器。启动 Docker Desktop，等引擎就绪，再检查 Server 并运行 hello-world。Docker CLI 可用但没有 Server 时查引擎、WSL 状态；镜像拉取失败时单独诊断网络或加载老师提供的镜像包。
4. **建立学生自己的数据库。** 先列出容器、端口、挂载卷和现有集合。已有个人课堂实例就启动并读回版本；全新电脑按指导书创建命名卷和 Qdrant 容器。已有实例归属不明时另建个人容器，使用独立命名卷和空闲本机端口。把实际地址贯穿后续配置、入库和查询。通过 HTTP 读到版本和集合列表才算服务就绪。
5. **安装能在本机运行的推理环境。** 先检测显卡和驱动。可用 NVIDIA 显卡按指导书选兼容 CUDA 构建，否则走 CPU 路线；驱动需要人工安装时说明 CPU 可先完成实训。用项目解释器安装 torch 和 requirements.txt，运行 pip check，并实际创建测试张量。记录 torch 版本和实际设备。GPU 安装失败时说明具体原因，若改用 CPU 要在验收单标明。
6. **装好模型并保存能跨重启使用的配置。** 检查磁盘余量和已有模型文件，优先复用有效 BGE-M3。本机没有则按指导书执行官方模型下载命令，失败可续传或使用老师的离线包。备份已有配置，按本机目录填写 config.json，核实项目、技法、缓存、模型和数据库地址。清除安装过程中设置的临时模型路径覆盖，使用配置离线编码一句中文，确认得到 1024 维向量。导入报错时先核对运行的是否为项目解释器，再查具体缺包；路径错误时定位实际包含权重和 tokenizer.json 的目录。
7. **用真实查询收尾。** 在刚刚核实的个人新空库中，用仓库附带的“课堂伏笔.md”按指导书入库；现有技法集合直接做只读检索，同步器会重建同名集合。用 HTTP 查 points_count，再用项目 CLI 查询“借书证伏笔”。新库须命中“让借书证成为伏笔”；已有库改用该库已知标题或关键词并记录命中。若只得到空列表，依次检查地址和集合、点数、模型路径及查询输出，修复后重新查询。

### 重启、换助手或网络中断时怎样继续

在学生选定的作业文件夹维护一个本机文件“众生界安装进度.md”。每通过一步、遇到阻塞或准备重启时，更新实际项目路径、虚拟环境解释器、已通过的步骤及证据、当前报错和下一步。记录路径和结果即可。恢复时先读该文件，复查上一步状态，再执行剩余步骤。需要学生帮忙时使用这个格式：“我正在装……；请你现在……；看到……后回复我‘继续’。” 学校电脑禁止安装、模型包暂缺等情况如实标为待处理，同时完成其他能独立执行的检查。

### 给学生的验收回执

最后用几行中文报告：项目在哪、下次打开哪个文件夹、Python 路径、CPU 或 GPU、模型目录和向量维数、Qdrant 地址与集合条数、查询词和实际命中标题。将同样的结果写入安装进度文件。完成后引导学生打开[指导书中的《第十三张借书证》初稿步骤](docs/实训指导书_学生版.md#draft)，先确认学生自己的三项构思。
