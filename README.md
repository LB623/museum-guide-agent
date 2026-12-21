# 中国国家博物馆多模态智能导览

这是一个在笔记本上运行的非官方课程设计。游客可以上传实拍识别文物，在图片上框选细节追问，按时间和兴趣安排讲解，沿知识图谱看相关藏品，比较两至三件文物，最后保存一张个人纪念卡。

[需求文档](docs/中国国家博物馆多模态智能导览需求文档.md) · [国博版验收记录](docs/国博版验收记录.md) · [第一阶段修复验收](docs/第一阶段修复验收.md) · [识图评测](docs/国博识图评测.md) · [图录与图片署名](data/nmc/README.md)

## Windows 队员首次运行

1. 克隆仓库，或下载 ZIP 并完整解压。推荐使用 64 位 Python 3.12 和 Node.js 22.12 以上的 22.x 版本，安装 Python 时勾选加入 PATH。
2. 双击 [安装环境.cmd](安装环境.cmd)，首次安装需要联网。看到“安装完成”再关闭窗口。拉取新版后若网页仍显示旧内容，重新运行此脚本构建前端。
3. 双击 [启动精简导览.cmd](启动精简导览.cmd) 或 [启动导览.cmd](启动导览.cmd)。保留命令行窗口，浏览器未自动打开时访问 [本机导览](http://127.0.0.1:8765/)。先打开四羊方尊档案即可检查本地功能。
4. 需要识图和在线讲解时，按下方说明在自己的电脑上配置模型、停止服务并更新索引。另一台电脑保存的加密密钥不能直接复用。

队员之间只共享仓库文件。每台电脑单独安装依赖，不要复制 `.venv`、`frontend/node_modules`、`runtime` 或 `.env`。从旧版本升级时保留本机配置即可。

## 在这台电脑上打开

如果服务已经启动，直接访问 [本机导览](http://127.0.0.1:8765/)。[状态页](http://127.0.0.1:8765/api/status) 返回馆名、模式、条目数、模型配置和索引状态。没有启动时，在项目根目录运行以下命令。两种启动方式共用默认端口，切换前请在原窗口按 Ctrl+C 停止。

| 模式 | 本地收录范围 | macOS 或 Linux | Windows |
| --- | --- | --- | --- |
| 完整 | 12 件、19 张参考图、48 段摘录 | `.venv/bin/python scripts/launcher.py start` | [启动导览.cmd](启动导览.cmd) |
| 精简 | 8 件、14 张参考图、36 段摘录 | `.venv/bin/python scripts/launcher.py start --demo` | [启动精简导览.cmd](启动精简导览.cmd) |

精简版包含四羊方尊、大盂鼎、后母戊鼎、妇好鸮尊、人面鱼纹彩陶盆、玉龙、击鼓说唱俑、三彩釉陶载乐骆驼。完整版另有妇好三联甗、栾书缶、鹰形陶鼎、鹳鱼石斧图彩绘陶缸。这里的“完整”指本项目核准的全部样本。

## 一次答辩演示

1. 点「本次参观」。有旧足迹时先确认「开始新参观」，收藏不受影响。在「帮我规划」中输入“十分钟看青铜器”，把首站设为四羊方尊。检查时间和推荐理由，确认计划后关闭计划窗口。
2. 在「拍照识宝」选第一张[实拍示例](data/nmc/eval/siyang-example.jpg)，点击「开始识别」。如有候选，请核对馆别。打开四羊方尊后，点「圈选提问」，在近侧羊头上拖出一个框。问“只看到两只，为什么叫四羊？”。
3. 展开「查阅依据」查看国博原文。用「换个讲法」依次改为儿童、专业，点版本按钮可看原答。已提交过的问题不因改讲再计数。另可切到第一张馆藏图查看卷角羊头和肩部盘龙两个看点。
4. 点「已看完」，调整为“只剩五分钟”，确认新计划。回到档案，加入对比。从「探索关联」点青铜器，找到并打开大盂鼎档案。将它也加入对比，点「查看对比」及「只看差异」，核对不同来源的高度说明。
5. 不再打开其他文物。在「本次参观」生成纪念卡，预期为 2 件、2 个时期、1 个问题。导出 1080 × 1440 的 PNG。若另向对比讲解员主动提问，成功回答也计入提问次数。

纪念卡上的统计、称号和推荐由本机程序生成。点击「润色回顾文字」只改变回顾文案。若模型返回未核实的名称、重复别名或额外统计，页面会[保留本地文案](docs/验收/纪念文字回退.png)，仍可保存图片。

另外三张实拍样例分别是国博妇好鸮尊、河南博物院藏成对器和日用白瓷杯。两件鸮尊外观接近，需结合展签判断。遇到其他馆藏，可以拒选，候选预览不会计入足迹。支持单张 JPG、PNG 或 WebP，最大 10 MB，短边至少 64 像素，最多 3200 万像素。识图仅用于导览。

## 从源码安装

本次开发环境为 Python 3.12.13、Node.js 22.23.1、Chrome。macOS 和 Linux 可在项目根目录执行以下命令。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python scripts/launcher.py start --demo --no-browser
```

馆藏图文随项目提供。无密钥、未建索引或外网断开时，本地服务仍能提供图录、收藏、馆方摘录、手动规划、图谱、对比表和纪念卡导出。外部原文链接需要联网。没有实时展柜数据，计划只分配讲解时长。

### 模型与建库

| 服务 | 后端配置 | 使用场景 |
| --- | --- | --- |
| 阿里云百炼 | `DASHSCOPE_API_KEY`，默认 `qwen3-vl-embedding`，2560 维 | 建立图片和段落索引、以图检索、问答证据排序 |
| DeepSeek | `DEEPSEEK_API_KEY`，默认 `deepseek-flash` | 结合图文回答、改讲、对比问答、解析复杂偏好、可选的纪念文字润色 |

在后端环境变量或本机 `.env` 中填写配置，变量名见 [.env.example](.env.example)。更改后重启服务。Windows 还可进入[模型设置](http://127.0.0.1:8765/#/settings)测试和保存，当前账户使用 DPAPI 加密的本机值优先。测试连接会发一条简短请求。移除本机值后，若有环境配置会重新生效。请勿分享密钥、`.env` 或 `runtime/`。

配置百炼后，先停服，再按需要对每个模式分别建库。Windows 使用 `.\更新索引.cmd --demo` 或 `.\更新索引.cmd`。其他平台使用下面两条命令。建库和在线模型功能可能产生 API 费用。

```sh
.venv/bin/python scripts/launcher.py index --demo
.venv/bin/python scripts/launcher.py index
```

同一国博版本下，相同内容、模型与维数的馆藏向量可复用。程序会核对索引内容，出现中断可再次运行。服务重启后，状态页中 `images` 和 `passages` 均为 `true` 表示该模式两类索引可用。`configured` 只表示读到了配置。可用「测试连接」检查云端连通性，再试拍一件文物。

## 知识库与数据流

- **资料**　[国博清单](data/nmc/catalog.json)是档案来源。每件文物有独立编号、正式名与别名、时期、门类、造型、用途、规格、图片、摘要、出处和必要的资料差异说明。启动时核对馆别与图片校验值，按 `demo` 标志选取条目。SQLAlchemy 将快照写入 SQLite。两套运行目录分别是 `runtime/nmc-v1/demo/` 与 `runtime/nmc-v1/full/`。
- **检索**　Qdrant 的 `artifact_images` 保存各个角度的参考图向量，按文物编号聚合最高余弦相似度。识图返回直接匹配、需确认或未匹配。问答只使用本件资料。超过三段时可用 `artifact_passages` 按本件编号排序，保留完整短摘，排序服务不可用时回到档案顺序。
- **对话**　前端将校正方向后的区域换算成相对坐标。后端核对图片归属，从当前图片裁剪。单件和对比使用独立会话，换讲法复用同一问题及其证据，引用从实际档案生成。改选对比对象会清除旧分析。
- **图谱和计划**　图谱使用档案字段和人工核对的关系，节点可切到等价列表。排程只使用当前馆藏，过滤已看完、已跳过的文物。复杂自然语言只用于提取条件，实际时长与候选由程序检查。
- **参观记录**　收藏保存在浏览器本机，标签页内保存本轮藏品编号、偏好、路线和统计。收藏键与旧馆隔离。关闭档案时请求删除会话，闲置约 30 分钟后失效。纪念卡在浏览器绘制，默认仅含文字和装饰。
- **历史资料**　[原河南博物院版](data/README.md)与[历史记录](docs/验收记录.md)保留供回溯。国博运行时不回退到旧图录或旧索引。评测中单独列出的老照片仅用于样例和测试。

### 接口速查

| 入口 | 功能 |
| --- | --- |
| `GET /api/status`、`GET /api/artifacts`、`GET /api/artifacts/{id}` | 状态、按 `q` / `dynasty` / `category` 搜索、档案详情 |
| `GET /api/examples`、`POST /api/recognitions`、`POST /api/recognitions/{id}/confirm` | 公开样例、单张图片识别、候选确认 |
| `POST /api/visits`、`POST /api/comparisons`、`DELETE /api/visits/{id}` | 启动单件或对比会话、结束会话 |
| `POST /api/chat` | SSE 流式讲解，可传 `style`、`region`、`rewrite_of` |
| `POST /api/tour-intent`、`POST /api/souvenir` | 解析规划条件，可选的纪念文字润色 |

### 资料处理与隐私

识图会把照片发往百炼。讲解时将问题、相关上下文、馆藏资料及所需的照片、选区发往 DeepSeek，启用检索排序时会向百炼发送问题及必要上文。复杂导览偏好可能发往 DeepSeek。仅在点击润色时才会向模型提供前三件藏品的介绍。照片和原始对话不会写入浏览器持久存储。请勿上传含人脸或个人信息的照片。图片各自的出处、作者与许可见档案和图录。

## 开发和验证

后端为 FastAPI，前端为 Vue 3、Pinia、TypeScript 和 Tailwind CSS。生产服务托管 `frontend/dist`，同一套本地 Qdrant 目录同时只运行一个进程。开发时可保留 8765 上的后端，另开终端运行 `npm --prefix frontend run dev`。

```sh
.venv/bin/python scripts/collect_catalog.py
.venv/bin/python scripts/nmc_cases.py
.venv/bin/python -m pytest -q
npm --prefix frontend run build
GUIDE_TEST_BROWSER=chrome npm --prefix frontend run test:e2e
```

上述自动化测试使用隔离数据，不调用真实模型。Playwright 使用独立的 18765 端口。Windows PowerShell 可先运行 `$env:GUIDE_TEST_BROWSER='msedge'`，再运行 `npm.cmd --prefix frontend run test:e2e`。[Windows 自动验收](.github/workflows/windows.yml)还会在含中文和空格的目录运行安装、启动和本机密钥存取测试。图片恢复和原文核对见[资料说明](data/nmc/README.md)。真实识图评测需停服，按[评测说明](docs/国博识图评测.md)执行。
