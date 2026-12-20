# 真实电子书清洗练习

两份 UTF-8 文件均从第一回起取 15000 个字符，保留原来的繁体、断行、分隔线和标点。末尾因取样可能截断。仅含古典小说正文，未加入模拟广告或私人书库材料。

- [红楼.txt](红楼.txt) 取自曹雪芹《紅樓夢》[电子文本 24264](https://www.gutenberg.org/ebooks/24264)。
- [西游.txt](西游.txt) 取自吴承恩《西遊記》[电子文本 23962](https://www.gutenberg.org/ebooks/23962)。

**先不入库，看看程序删了什么。** 在项目根目录用已安装依赖的项目解释器运行下面命令。清洗结果写到 .classroom-books/preview，不需要启动数据库。原书不会改动。

~~~powershell
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py -m tools.preview_books
~~~

打开 .classroom-books/preview/clean 里的同名文件，对照章名、对白和硬换行。试着解释为什么保留率很高，仍有可能把关键的一句话删掉。然后回到[上机步骤](../../实训一_04_清洗第一本书.md)，用自己的实例查原文。课堂用书不放进作业 ZIP。
