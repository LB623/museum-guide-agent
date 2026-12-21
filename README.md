# 博物馆多模态导览智能体

项目目标是让参观者上传文物照片，识别文物、查看图文介绍，并根据文物知识库继续提问。

## 河南博物院 · 多模态智能导览

单馆课程设计。收录 38 件藏品、79 张参考图、90 段可追溯原文，关联 42 个馆方页面。28 件有多角度或局部图。页面可按名称、朝代和门类查找，支持收藏、放大图片、单张照片识别、相似候选确认、带照片的多轮讲解与来源查阅。本站为非官方教学项目。

## 从仓库首次启动

在 Windows 上安装 Python 3.12 至 3.14 和 Node.js 22.12+，双击 [安装环境.cmd](安装环境.cmd) 安装依赖并构建前端。

### 精简导览 · 直接体验

双击 [启动精简导览.cmd](启动精简导览.cmd)。不需要馆方原图或 API Key，即可浏览 8 件藏品、12 张有署名的展厅实拍、馆方摘录和设置页。在终端中也可用 `.\.venv\Scripts\python.exe scripts/launcher.py start --demo --no-browser`，再打开 [本机导览页](http://127.0.0.1:8765/)。

精简库只采用 [补充实拍清单](data/eval/supplement/images.json) 中的参考图。配置 DeepSeek 即可在档案页提问。需要识图时，配置百炼密钥、停服、在项目根目录运行 `.\更新索引.cmd --demo`，完成后重新启动精简导览。两种模式共用本机密钥，精简版的数据库及索引仅写入 `runtime/demo/`。切换模式前须先停止旧服务。

macOS 或 Linux 用户可在根目录创建并激活 Python 虚拟环境，然后运行以下命令。非 Windows 系统可通过后端环境变量配置密钥。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python scripts/launcher.py start --demo --no-browser
```

### 完整导览 · 38 件藏品

1. 准备本地馆方图片。仓库包含馆藏清单、来源、文件校验值和另行授权的 40 张实拍图，其中 12 张用作参考，28 张仅供评测。67 张馆方原图需按[资料使用说明](data/README.md)自行准备。在项目目录执行下列命令之一。已有图片优先从本机导入，具备相应使用许可且需从官网获取时才使用联网方式。

   ```powershell
   .\.venv\Scripts\python.exe scripts/restore_images.py --from-dir "D:\已授权素材\images"
   # 或从清单中的河南博物院网址恢复
   .\.venv\Scripts\python.exe scripts/restore_images.py --download
   ```

   恢复程序会验证文件摘要、跳过已有正确文件并保留同名冲突文件。恢复失败时请检查来源变动和网络，再次运行可续传。可用 `.\.venv\Scripts\python.exe scripts/collect_catalog.py` 检查结果。
2. 双击 [启动导览.cmd](启动导览.cmd)，可直接浏览本地档案。要启用识图，在设置页配置百炼密钥，按 Ctrl+C 停止服务，再运行 [更新索引.cmd](更新索引.cmd)。首次完整建库需调用百炼处理 79 张图片与 90 段文字，可能产生费用。完成后重新启动。

## 已安装的日常启动

精简版双击 [启动精简导览.cmd](启动精简导览.cmd)，完整版双击 [启动导览.cmd](启动导览.cmd)。启动后访问 [本机导览页](http://127.0.0.1:8765/)，保留服务窗口。再次启动同一版本会复用已有服务。切换版本前，请在服务窗口按 Ctrl+C 停止。完成首次构建和建库后，正常启动不需要 npm、重新安装或再次建库。

[模型设置截图](docs/模型设置.jpg) · [实测记录及局限](docs/验收记录.md)

## 配置模型密钥

打开右上角的[设置](http://127.0.0.1:8765/#/settings)，两项可分别操作。

| 页面 | 使用的 API Key | 用途 |
| --- | --- | --- |
| DeepSeek | [DeepSeek 开放平台](https://platform.deepseek.com/api_keys) | 结合实拍图、馆方资料和对话上下文生成讲解 |
| Qwen | [阿里云百炼](https://help.aliyun.com/zh/model-studio/get-api-key)的北京地域 API Key | 图片识别、文本检索和建立馆藏向量索引 |

先输入 API Key 并点击“测试连接”，确认可用后点击该项“保存密钥”。测试会发送简短文字，可能产生少量 API 费用。输入框为空时测试当前配置，填入新值时仅测试本次输入，不会自动保存。保存本身不联网，下一次调用直接生效，正常更换密钥不需要重建索引。

页面只显示配置来源。新值由本机后端使用 [Windows DPAPI](https://learn.microsoft.com/zh-cn/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) 在当前用户范围内加密，分别保存至 runtime/keys 下。不要将该目录随项目分享。换电脑或 Windows 账户后请重新输入。此项目按单机自用设计，能操作本机导览页面的人可以使用、替换或移除本机配置。

密钥优先顺序为设置页保存的本机值、系统环境变量、根目录 .env。点击“移除”并确认只会删除对应的本机值，已有环境变量或 .env 会重新生效。要彻底停用某服务，还需清除相应的环境配置并重启。移除本机配置不会在服务商处注销密钥。

## 三分钟现场演示（完整导览）

1. 在图录中选“唐”和“陶器”，打开彩绘勾首马，切换视角、放大图片、收藏。返回“我的收藏”可查看保存在当前浏览器的记录。
2. 点“识图导览”，从左至右第一张是展柜实拍。选中后点“开始识别”，核对莲鹤方壶及出土地点，点击“确认”。先问“壶顶是什么鸟？”，再问“它为什么像是单脚站着？” 展开“查阅依据”，对比照片遮挡与馆方记载，点击下方链接可打开馆方原文。
3. “换图”后选择第二张云纹铜禁，展示直接匹配。第三张是中国国家博物馆藏妇好鸮尊，可能出现多个相近候选，应核对展签并选择换图。第四张为宁夏博物馆小石马，可演示未匹配。四张照片都和访客文件使用同一个接口，点击识别才调用百炼。
4. 搜索“骨笛”，打开档案后问“这支骨笛有多长？” 对照规格栏和正文，演示对冲突资料的处理。
5. 现场也可选择自己的单张 JPG、PNG 或 WebP，限制为 10 MB 以内，短边至少 64 像素，总像素不超过 3200 万。让主体尽量完整、背景简洁，避开展柜反光。相似器物需结合展签判断，无法从照片确定归属时请勿随意确认。

断网时仍可打开本地页面，查找藏品并阅读图文与原文摘录。外部出处、识别和自由问答需要联网。服务返回的连接、权限、额度和索引错误会独立显示。建议答辩前访问 [状态页](http://127.0.0.1:8765/api/status) 核对 `images` 和 `passages`，再各试一次识别、追问。`configured` 只表示已读到配置。

## 首次安装或换电脑

- 使用 Windows、Python 3.12 至 3.14、Node.js 22.12+。本机验证使用 Python 3.14.2 和 Node.js 25.2.1。复制源码和 data 目录，不要搬运另一台机器的 .venv 或 node_modules。双击 [安装环境.cmd](安装环境.cmd) 创建环境并构建网页。
- 推荐先启动网页，在设置页填写密钥。也可在后端配置系统环境变量 `DASHSCOPE_API_KEY`、`DEEPSEEK_API_KEY`，或复制 [.env.example](.env.example) 到根目录 .env 后在本机填写。修改环境变量或 .env 后需要重启服务。请勿向聊天或源码提交密钥。
- 首次建库、资料变动或切换模型时，请先停止服务，在项目根目录打开 PowerShell。精简版运行 `.\更新索引.cmd --demo`，完整版运行 `.\更新索引.cmd`。脚本只提交新增和变更的内容，按云服务实际用量计费。中断后可以继续。
- 精简版的数据目录为 `runtime/demo/`，完整版为 `runtime/`。各自的 `qdrant/` 存放索引，`catalog.db` 由本地清单导入。完全停止服务后才可拷贝整个索引目录。
- 在没有密钥或未建库的机器上，可以直接启动精简导览。仅有百炼密钥且已建库时可识图。仅有 DeepSeek 密钥也可以从图录打开档案自由问答。

## 开发与测试

在项目根目录用 PowerShell 运行，开发时前后端各开一个终端。已经启动演示服务时，只需运行 Vite。

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
npm.cmd --prefix frontend run dev
```

Vite 将接口和本地图片代理到 8765。生产构建使用 `npm.cmd --prefix frontend run build`。前端用 Vue 3、Pinia、TypeScript、Tailwind CSS、Vite。后端为 FastAPI 模块化单体，托管 frontend/dist。只启动一个工作进程，避免同时打开 Qdrant 本地目录。

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/collect_catalog.py
.\.venv\Scripts\python.exe data/eval/verify.py
```

上述测试不调用外部模型。尚未恢复馆方图片时，pytest 会跳过完整图库测试，后两项素材校验请在恢复后运行。浏览器回归使用隔离的精简服务和临时数据库。生产构建后，在已安装 Chrome 的机器上按以下方式运行。也可在 frontend 目录执行 `npx playwright install chromium`，使用默认 Chromium 时无需设置 GUIDE_TEST_BROWSER。

```powershell
$env:GUIDE_TEST_BROWSER='chrome'
npm.cmd --prefix frontend run test:e2e
```

在完整库建库并停服后可使用以下命令复测，缺少向量时会产生百炼调用费用。测试图的向量仅缓存在 runtime/eval，未写入馆藏集合。若要重新测量完整云端耗时，先将该缓存目录改名留存。

```powershell
.\.venv\Scripts\python.exe -m backend.evaluate calibration
.\.venv\Scripts\python.exe -m backend.evaluate test
.\.venv\Scripts\python.exe -m backend.evaluate blind
```

## 数据流与接口

| 模块 | 实现与职责 |
| --- | --- |
| 档案 | backend/catalog.py 由 SQLAlchemy 维护 SQLite 藏品、图片和段落。馆方清单与明确列出的补充实拍共同生成快照。 |
| 图文向量 | backend/cloud.py 请求百炼原生多模态独立向量接口，模型 qwen3-vl-embedding。每张图或一段文字单独请求，校验维度、有限值及非零。 |
| 检索 | backend/index.py 为每条参考资料保存模型、维数、内容摘要和来源。artifact_images 按图查询，取同一藏品的最高余弦相似度。问答使用本件全部短摘录。超过三段且文本索引可用时，artifact_passages 按藏品编号过滤，将最相关的三段排在前面。向量服务故障时沿用档案顺序。 |
| 识别 | POST /api/recognitions 接受 file，返回 matched、confirm 或 unmatched。POST /api/recognitions/{id}/confirm 只允许选择本次的候选。 |
| 浏览 | GET /api/artifacts 支持 q、dynasty、category。GET /api/artifacts/{id} 返回完整档案。GET /api/examples 只列公开样例。 |
| 对话 | 直接打开档案后首次发问通过 POST /api/visits 建立会话。POST /api/chat 核验会话与藏品编号，检索后调用 deepseek-flash，以 SSE 返回 delta、done 或 error。来源由后端从实际资料生成。 |
| 隔离 | 照片在后端缩放、去除元数据，作为 JPEG 临时留在会话内存。每次切换藏品或换图都新建会话，保留最近六轮完整问答。关闭时请求删除，闲置约 30 分钟自动过期。 |

## 资料与隐私

识图将照片发送至阿里云百炼。提问时将选定照片、问答上下文、当前问题和本件档案资料发送给 DeepSeek。启用段落排序时，问题及必要的上文也会发往百炼。服务不把访客照片写入馆藏。不要上传含人脸或个人信息的照片。云服务数据处理遵循相应服务条款。

馆方图文按本地课设整理，未取得公开分发馆图的授权。公开部署或分发带图版本前需另行确认权利和使用条件。独立照片保留署名和许可，详见[馆方出处与资料差异](data/README.md)、[补充参考图](data/eval/supplement/README.md)、[实拍测试集](data/eval/README.md)。图库与本项目均不代表馆方官方服务。
