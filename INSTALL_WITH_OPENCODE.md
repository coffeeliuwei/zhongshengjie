# 让自己的 AI 助手安装众生界


打开 OpenCode、WorkBuddy、DeepSeek Harness、Codex 或 Claude Code，选择本机文件夹（例如“文档/小说实训”），把这段话发给它。第一次使用时，允许它在这个文件夹中操作文件、运行终端。

```text
请带我从安装到验证本地技法、导入小书和复查来源。先读本机安装任务书，没有时使用 https://raw.githubusercontent.com/coffeeliuwei/zhongshengjie/master/INSTALL_WITH_OPENCODE.md ，按里面“给助手的执行步骤”使用终端完成安装、排错和验收。项目地址是 https://github.com/coffeeliuwei/zhongshengjie.git 。如果链接打不开，先找当前文件夹或老师给的项目 ZIP 里的 INSTALL_WITH_OPENCODE.md。需要我点击授权或重启时，一次告诉我一个动作；我回来后接着做。
```

## 给助手的执行步骤

实训一按[正式题目](docs/一阶段实训考核_第十三张借书证.md)第三节保存。学生本人从网上下载有权使用的书，完成清洗和检索，依次保存 docker、env、clean、query、qdrant、agent 六张本机 PNG 到 images 目录。01～04 保留环境、书源、三章命题稿和跨章复核。[05 自由创作](docs/实训一_自由创作.md)另写一部原创小说，必交，占 30 分。五份材料全部完成后打包为一个 ZIP。只摘录实际执行结果，不代填取舍，不覆盖原稿。

学生实训默认使用[上机路线](docs/实训一_48课时上机路线.md)。每步说明用途、让学生预测、执行、展示关键输出，再留一次学生复做。复做不要求重装。学生一次只处理一个检查点。完成技法查询后继续做小书实验，核对原文和命中，再回到写作。学校权限受限时标明待补环节。不要擅自触发全库构建。

配置前先备份，检查 paths 中所有外部盘符、skills_base_path、novel_sources.directories、clean_pipeline、extractor、模型路径及环境变量。练习只用自己的数据目录和仓库内 skills。确认当前项目实际读取的 Qdrant 地址。逐条等待安装命令退出，依赖安装期间 pip check 可能暂时正常，仍须实际导入并查询。

你是执行安装的人。使用自己的文件和终端工具运行命令、读取输出、修复后复测。项目下载后读取 [实训首页](docs/实训指导书_学生版.md)及第 1 至 3 次课的六步安装命令 和 AGENTS.md。学生指导书每一步末尾都有“卡住时”排错表。先用实际报错匹配该表，运行对应检查和复测；把恢复结果记录到安装进度。学生无需在不同窗口反复抄命令。

### 先诊断，再决定装什么

新电脑先执行下方第 1、2 步取得项目，再回到这里。已有项目直接在仓库根目录执行。下面均由助手操作，先看实际输出，已有环境可跳过对应安装步骤。

```powershell
$py = ./tools/classroom.ps1 python
./tools/classroom.ps1 doctor -StartDocker
```

- 启动脚本会寻找项目虚拟环境、激活的环境、Python Launcher、PATH、用户安装目录和 Conda 登记的 3.13 环境。显式指定时用 `-Python "解释器完整路径"`。找不到 Python 就先做任务书第 2 步。诊断返回非零表示仍有待处理项，按输出逐项解决。自动发现的解释器可用于诊断，不要直接给其他项目或全局 Python 安装依赖。新项目先用已发现的 3.13 执行 `& $py -m venv .venv`，再切换至 `$py = (Resolve-Path .venv/Scripts/python.exe).Path`。已有专用环境先查 pip check，按需复用。
- PowerShell 受限时直接用实际 Python 路径运行 `tools/classroom_doctor.py`。不要修改机器的执行策略。若助手终端找不到 Docker 或 WSL，核对 Program Files 下 Docker Desktop 的 resources/bin 和 Windows 的 System32，必要时只为当前进程补 PATH。检查工具不会创建容器、覆盖配置或写库。仅带 -StartDocker 时尝试启动已安装的 Docker Desktop。
- 初装发现依赖、模型或集合缺失时，按下方对应步骤处理。Git 仅在克隆时需要。若无安装权限，先完成指导书里的构思和基础草稿，记录未完成项。不要让学生重复下载、提交日志或重做已有作品。

### 安装与恢复顺序

1. **先确认你真的能操作这台电脑。** 运行 `Get-Location`、`Get-PSDrive -PSProvider FileSystem` 和 `Get-Command git,py,python,winget,docker,nvidia-smi -ErrorAction SilentlyContinue`。检查系统版本、可用空间、现有项目和安装进度。若当前是只有聊天的界面，让学生打开同一工具的本地项目模式并选择文件夹；明确说出需要启用“文件读写、终端执行”中的哪一项。
2. **取得项目并建立自己的 Python 环境。** 当前目录已有 README.md、core 和 skills 时复用；也检查学生选定目录的直接子目录。新安装先检查 Git 和 Python 3.13。Windows 有 winget 时，对缺项先用 `winget show --id Git.Git -e` 或 `winget show --id Python.Python.3.13 -e` 确认包，再用同一 ID 执行 `winget install --id 包ID -e`。无 winget 时用学生指导书的官方下载入口，帮助学生打开安装器。安装后重新定位可执行文件，必要时重开终端。执行 `git clone --depth 1 https://github.com/coffeeliuwei/zhongshengjie.git zhongshengjie`，遇同名非项目目录就用新目录。GitHub 不可达时，解压老师给的完整 ZIP 到新目录并识别真实根目录。按指导书创建或复用 .venv，后面始终使用其 Python 完整路径。此时仅验证 Python 和 pip，项目 CLI 留到第 6 步。
3. **启动 WSL 2 和 Docker。** 执行 `wsl --status`、`wsl --version` 和 `docker version`。WSL 缺失时发起安装，已有旧版则更新；涉及管理员授权和重启时按下面的断点规则处理。Docker Desktop 缺失时可先核实 winget 包 `Docker.DockerDesktop` 再安装，或打开指导书的官方安装器。启动 Docker Desktop，等引擎就绪，再检查 Server 并运行 hello-world。Docker CLI 可用但没有 Server 时查引擎、WSL 状态；镜像拉取失败时单独诊断网络或加载老师提供的镜像包。
4. **建立学生自己的数据库。** 先列出容器、端口、挂载卷和现有集合。已有个人课堂实例就启动并读回版本；全新电脑按指导书创建命名卷和 Qdrant 容器。已有实例归属不明时另建个人容器，使用独立命名卷和空闲本机端口。把实际地址贯穿后续配置、入库和查询。通过 HTTP 读到版本和集合列表才算服务就绪。
5. **安装能在本机运行的推理环境。** 先检测显卡和驱动。可用 NVIDIA 显卡按指导书选兼容 CUDA 构建，否则走 CPU 路线；驱动需要人工安装时说明 CPU 可先完成实训。用项目解释器安装 torch 和 requirements.txt，运行 pip check，并实际创建测试张量。记录 torch 版本和实际设备。GPU 安装失败时说明具体原因，若改用 CPU 要在验收单标明。
6. **装好模型并保存能跨重启使用的配置。** 检查磁盘余量和已有模型文件，优先复用有效 BGE-M3。本机没有则按指导书执行官方模型下载命令，失败可续传或使用老师的离线包。新副本必须先按学生指导书运行 tools.course_setup 预览并在确认个人空库后 --apply，勿事先手改 config.json。已有项目不得初始化，另用练习副本。核对 config.json，把 paths.project_root 改成实际仓库目录，检查 paths.techniques_dir、缓存和临时目录。数据库 host、port、url 三处一致，model.model_path 和 model.embedding.model_path 指向同一权重目录。核对 NOVEL_PROJECT_ROOT、BGE_M3_MODEL_PATH、NOVEL_MODEL_PATH，避免沿用其他项目的临时覆盖。禁止把个人配置提交到 Git。依赖和配置就绪后执行 `& $py -m core --help` 和 `& $py -m core switch-world --list`。清除安装过程中设置的临时模型路径覆盖，使用配置离线编码一句中文，确认得到 1024 维向量。导入报错时先核对运行的是否为项目解释器，再查具体缺包；路径错误时定位实际包含权重和 tokenizer.json 的目录。
7. **用真实查询收尾。** 运行 `./tools/classroom.ps1 doctor` 复查，确认实际端口与自己的容器映射一致。数据库不可达不能视为空库。只在刚刚核实的个人新空库中，用仓库附带的“课堂伏笔.md”按指导书入库；现有技法集合直接做只读检索，禁止向共享库写样例。用 HTTP 查 points_count，再用项目 CLI 查询“借书证伏笔”。新库须命中“让借书证成为伏笔”；已有库改用该库已知标题或关键词并记录命中。若只得到空列表，依次检查地址和集合、点数、模型路径及查询输出，修复后重新查询。

**第一周安装验收**　个人新库导入一条课堂技法后，能查到《让借书证成为伏笔》即可。不要把 `python -m core validate --all` 当作安装门槛。该命令还检查哲学与社会设定、完整向量库和案例来源，仅装课堂样例时这三项会失败。未导入评分标准库时，请助手直接阅读初稿并引用原句给建议，不能声称已完成数据库自动评分。无需为交作业补齐整套资料。

### 重启、换助手或网络中断时怎样继续

在学生选定的作业文件夹维护一个本机文件“众生界安装进度.md”。每通过一步、遇到阻塞或准备重启时，更新实际项目路径、虚拟环境解释器、已通过的步骤及证据、当前报错和下一步。记录路径和结果即可。恢复时先读该文件，复查上一步状态，再执行剩余步骤。需要学生帮忙时使用这个格式：“我正在装……；请你现在……；看到……后回复我‘继续’。” 学校电脑禁止安装、模型包暂缺等情况如实标为待处理，同时完成其他能独立执行的检查。

### 给学生的验收回执

最后用几行中文报告：项目在哪、下次打开哪个文件夹、Python 路径、CPU 或 GPU、模型目录和向量维数、Qdrant 地址与集合条数、查询词和实际命中标题。将同样的结果写入安装进度文件。安装结束后进入[第 4 次课](docs/实训一_04_清洗第一本书.md)，依次做清洗、两本书入库、写手比较，再进入初稿。

给助手的安装命令依次见 [第 1 次课](docs/实训一_01_认识助手和项目.md)、[第 2 次课](docs/实训一_02_启动自己的数据库.md)、[第 3 次课](docs/实训一_03_让电脑查到一条技法.md)。
