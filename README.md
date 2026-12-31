# 国博拾珍

非官方课程设计。在中国国家博物馆 40 件（套）文物中按文字或照片检索，查看 207 个部位的实物图和讲解，围绕当前文物继续提问。未配置云模型也能浏览、识别和查阅资料。

[完整验收表](outputs/中国国家博物馆藏品明细.xlsx) · [馆藏数据](data/catalog.json) · [编目与图片说明](data/README.md) · [验收记录](docs/验收记录.md)

## Windows 启动

1. 下载或克隆完整仓库，保留 data/nmc 中的 247 张实物图与校验清单。首次使用需安装 Python 3.12 及以上版本和 Node.js 22.12 及以上版本，再双击 **安装环境.cmd**。已安装依赖时可跳过。
2. 双击 **启动导览.cmd** 打开 [本机导览](http://127.0.0.1:8765/)。第一次启动或图片变更后会自动提取本地 SIFT 特征，启动过程不调用付费 API。保留运行窗口，按 Ctrl+C 停止。也可双击 **启动精简导览.cmd** 只使用前 8 件，两种模式各自建库，切换前需停止原服务。
3. 在馆藏图录输入“司母戊鼎”，选择商、青铜，进入档案。切换“柱足兽面与弦纹”，点“在原图中定位”。对于独立拍摄的特写，点“查看原图”可核对馆方图片。
4. 选择“拍照识宝”，可用自备照片、页面样例，或直接选择[后母戊鼎的立耳照片](data/nmc/nmc-247255-01.jpg)。匹配明确时自动打开对应文物或部位。出现候选时，核对展签和参考图后可确认文物、确认部位或只看整件。拿不准时选“都不是 / 无法判断”，换一张带有相邻纹饰和器物边缘的照片。

### 可选的本机跨角度比对

基础识图适合图录原图、截图和局部特写。要识别不同角度的展厅实拍，建议在项目根目录运行一次下方命令，再重启导览。在“使用指南”中可查看本机是否已启用跨角度比对。

```powershell
.venv\Scripts\python -m backend.semantic
```

macOS 对应命令为 `.venv/bin/python -m backend.semantic`。该命令下载约 23 MB 的 DINOv2 模型，校验 SHA-256 后保存到 `runtime/models/dinov2-small.onnx`。启动服务不会自动下载模型。模型缺失或校验失败时仍可进行基础识图。跨角度比对在本机运行，首次启用时会计算馆藏特征，启动耗时会增加。

![国博拾珍馆藏图录](docs/国博首页.jpg)

![局部识别与连续追问](docs/局部导览.jpg)

## 参观和讲解

- 进入「本次参观」可以按时间、主题和首站规划行程。可说明已看过哪些文物、还剩几分钟，确认预览后才替换原计划。查看另一件档案后，可问“它和刚才那件有什么区别”，核对对象后进入对比。这里按讲解时长安排次序，未提供展柜实时导航。
- 在档案中切换结构特写，也可以圈选参考图或拍摄图的局部再提问。可切换讲解风格、探索关联图谱、对比两至三件藏品，最后按本次参观足迹导出纪念卡。
- 选择「英文」后可以直接用中文提问。若讲解正文仍是中文，系统会额外调用一次 DeepSeek 翻译正文，不重复发送照片和对话历史。讲解时可点停止，整轮生成限时 60 秒。失败后「重试」使用原部位与原选框，底部发送使用当前所选内容，均可先切换风格。「重试改讲」也使用当前选择的风格。
- 点回答下方的「换个讲法」可展开风格选项，按 Esc 收起。同一条提问中，选回已有风格会直接显示该版回答和出处，无需再次调用模型。
- 配置 DeepSeek 后，复杂偏好解析、讲解、改讲、对比问答和可选的纪念文字润色会用到在线服务，可能产生费用。圈选时会发送对应图片及圈选区域。请勿上传含隐私的信息。

## 在设置中计算 Qwen 图像向量

1. 在导览右上角进入 **设置 → Qwen**，填写并保存[阿里云百炼北京地域的 API Key](https://help.aliyun.com/zh/model-studio/get-api-key)。保存本身不调用 API。点击“测试连接”会发送一次短文本请求。
2. 点击 **计算图像向量**。完整库首次向百炼发送 40 张整体图、207 张部位图，每张各生成一条向量。默认使用 [qwen3-vl-embedding](https://help.aliyun.com/zh/model-studio/multimodal-embedding-api-reference)，每条 2560 维。图片会移除元数据并缩放到长边最多 1280 像素。此按钮只计算图片，不发送讲解文字。
3. 进度达到 **247 / 247 张 · 已就绪** 后可以直接识图。可以离开设置页，保持服务运行即可。失败或停止服务后可继续计算，重复点击不会重复启动任务。已保存且内容、模型和维度一致的向量会复用。启动时加载本机 Qdrant，其他电脑需用各自的密钥计算。
4. 勾选「本次仅本机」可关闭当前识图和单件问答的云服务。未勾选且有密钥、图像向量已就绪时，点击“开始识别”都会将处理后的照片（包括图录样例）发送给百炼，查询相似的整体和部位。未建库、未配置或向量请求出错时使用本机特征匹配。
5. 允许在线识图并保存 Qwen 密钥后，即使尚未建库，遇到难以区分的文物也会将照片和馆藏参考图、特征资料一起发给百炼 **Qwen3-VL-Plus** 自动比对。建库、向量检索、视觉比对和测试连接均可能产生[调用费用](https://help.aliyun.com/zh/model-studio/model-pricing)。请勿上传含隐私的照片。

![Qwen 图像向量计算完成](docs/Qwen图像向量.jpg)

## 识别和讲解

- 网页采用 Vue、Pinia、Vite。FastAPI 只在本机提供服务。SQLite 档案由 data/catalog.json 导入，主表关联整体图、资料段和部位。每个部位保留专属图片、标签、讲解、网页、原图和裁剪框。浏览器收藏使用单独的国博存储键。
- 整体图和局部图都参与本地检索。OpenCV 用 SIFT 描述子、FLANN 近邻和 RANSAC 几何一致性判断匹配。将同源局部四角投回原图，按中心、覆盖面积与四边形交并比选择部位。分辨不出部位时只展示文物。照片支持 JPG、PNG、WebP 静态图，大小不超过 10 MB，短边至少 64 像素，总像素不超过 3200 万。
- Qwen 检索以每件文物得分最高的图作为代表。若同件的多个部位分数接近，会尝试以本地几何关系核对位置。向量检索缺少可靠候选时，回到本机复查。基础识图找不到匹配时，若已启用 DINOv2，还会尝试跨角度比对。
- 难以区分时，已启用的云端视觉模型可在最多 3 件候选中选择一件或放弃判断。若模型明确放弃判断或检索没有候选，提示补拍。若有候选但比对失败或未开启云服务，保留候选供访客核对。对易混淆的妇好鸮尊、人面鱼纹彩陶盆、玉龙，以及仅由 DINOv2 找到或未过 Qwen 向量直达门槛的候选，即使视觉模型推荐也需人工确认。
- 候选待确认期间不能追问，拒选不会记录足迹。只有成功打开档案才记录参观。确认部位后可针对该部位提问，选择“只看整件”则从整件文物开始讲解。
- 本地追问根据当前文物与选中部位查找已整理的字段和说明。它能答资料范围内的常见问题，不能自动推断未记载的寓意、价格和真伪。会话空闲约 30 分钟失效，最多保留 48 个会话，上传图片只在会话内存中使用。
- **云服务可选**。原有密钥设置会保留。在线提问会向 DeepSeek 发送当前问题、必要的对话历史与所选资料。选择「我的照片」并勾选允许使用当前实拍图，提问才会附带照片。切换图片会撤销授权。如需额外建立文本向量，请停服后运行“更新索引.cmd”，该命令把待处理的图片和文字发送给百炼，可能产生费用。短档案优先选取与问题匹配的字段、部位和来源；仅较长档案且无明确证据时才尝试已授权的向量检索。完全本地使用时请保持两项密钥未配置。密钥从 Windows 当前用户的加密存储或后端环境变量读取，见 [.env.example](.env.example)。请勿分发 .env、runtime 或用户凭据。

## 前端组件库

项目采用 [shadcn/ui](https://github.com/shadcn-ui/ui) 的 Vue 移植版 [shadcn-vue](https://www.shadcn-vue.com/docs/installation/vite)。[组件源码](frontend/src/components/ui) 随项目保存，日常安装用 `npm ci` 读取锁文件，构建时不下载组件模板。

- 页面从 `@/components/ui/button` 等目录直接导入 `Button`、`Input`、`NativeSelect`、`Badge` 和 `Spinner`。通用外观在组件内维护，亮色和深色沿用 [现有配色](frontend/src/style.css)，统一在 [ui.css](frontend/src/ui.css) 映射。
- 按钮默认不提交表单。提交时写 `type="submit"`，图标按钮用 `variant="ghost" size="icon"` 并提供可访问名称。搜索等已有外框的输入区用 `variant="inline"`。下拉框用 `v-model` 保存选择，添加或替换文物等一次性操作用 `@pick`，操作后自动复位。
- [生成配置](frontend/components.json) 固定为 New York 风格和 Neutral 基色。在 `frontend` 目录执行 `npm.cmd run ui -- view separator` 查看模板，执行 `npm.cmd run ui -- add separator` 添加组件。将 `separator` 换成所需组件名。脚本固定了 CLI 版本，但远端模板可能更新，已有定制组件应先比较差异再升级。检查并保留组件源码与锁文件变更。

## 维护与复验

在项目根目录打开 PowerShell。以下示例只更新离线索引，不调用付费接口。

```powershell
.venv\Scripts\python scripts\collect_catalog.py
.venv\Scripts\python -m backend.index --local-only
.venv\Scripts\python -m backend.evaluate local
.venv\Scripts\python -m backend.acceptance
.venv\Scripts\python -m pytest -q
.venv\Scripts\python scripts\launcher.py start --no-browser
```

- 使用命令行维护时先关闭服务。完整模式生成 runtime/nmc/catalog.db、features.npz 和 qdrant 目录。精简版在 runtime/nmc/demo 下。仅用 Qwen 建图片库也可执行 `.venv\Scripts\python -m backend.index --images-only`，与设置页按钮等效。变换自测会写入 runtime/nmc/local.json，不能用它估算展厅实拍准确率。
- `backend.acceptance` 通过实际识图和确认接口离线复测完整库，每次在 `runtime/nmc/acceptance/` 下保存独立的 JSON 报告，保留旧的 `acceptance.json`。报告分别统计原图、变换图、库内和库外实拍。direct 为正确直达数，reachable 还包含访客选对候选后成功确认的情况。待核照片只列返回状态。已标注部位允许不定位，错误部位即使仅出现在待确认候选中也会使验收失败。
- 离线报告的 `raw_rankings` 记录实际运行的各阶段前五名。缩略图误差越小越接近，SIFT 票数、几何内点数和 DINOv2 相似度越高越接近。原图和中心裁剪分开列。不同阶段的分数不能直接比较。`displayed_candidates` 是最终展示给访客的候选，`choice` 是回放时按标注模拟的选择。即使原始首名正确，也可能因证据不足而拒识。
- 21 张实拍按拍摄来源保守分组，splits 分列校准、留出、旧图录和外馆照片。旧版的 8 张校准、13 张测试结果可在 legacy_splits 中对照。留出组已被反复评测，不能当作新盲测。历史部位初标仅供诊断，同源裁剪不重复计入独立实拍。正式校准仍需补足有许可的独立角度、拍摄批次和双人复核。
- 需要恢复缺失图片时，保留清单，用 `.venv\Scripts\python scripts\restore_images.py --from-dir D:\备份\nmc` 从已备份原图重建，已有冲突文件不会被覆盖。有相应许可时可用 `--download` 请求官网原图。官网如更换文件或要求网页验证，哈希不符的文件不会写入。
- 重新导出 Excel 可在本机执行 `node scripts/export_catalog.mjs`。依赖 Codex 表格运行库的 @oai/artifact-tool、sharp、jszip 和 xml-js。其他环境可用 CODEX_NODE_MODULES 指定该套运行库所在的 node_modules 目录。脚本从 JSON 与实物图构建并回读核验，默认刷新上方链接的工作簿，另存时可追加源 JSON 路径和目标 XLSX 路径。表格生成依赖不参与网页运行。
- 浏览器回归使用隔离配置、临时数据库与真实本地识别。进入 frontend 目录执行以下命令，已安装 Chrome 时可直接使用 chrome 通道。

```powershell
npm.cmd run build
$env:GUIDE_TEST_BROWSER = 'chrome'
$env:GUIDE_TEST_FULL = '1'
npm.cmd run test:e2e
```

## API 简表

| 方法与路径 | 说明 |
| --- | --- |
| GET /api/status | museum、count、part_count、photo_count、基础识图状态 local 和本机跨角度比对状态 local_semantic。images 与 passages 表示 Qwen 图像、文字向量是否完整，semantic 表示 Qwen 识图是否已配置并就绪 |
| GET /api/index/images | 查询图像库的 status、total、completed、pending、message、ready |
| POST /api/index/images | 设置页发起或继续计算图像向量。需携带 X-Requested-With 为 guide 或使用 application/json，不接受自定义图片路径 |
| GET /api/artifacts | q 多个关键词用空格隔开，可叠加 dynasty、category、material |
| GET /api/artifacts/{key} | 整件、部位、资料与来源。measurements 保留并列高度的原标签、原值及来源 |
| GET /api/examples | preview 用于展示，选中后从 path 获取原文件。图录卡片也提供 preview 和展台用 stage，cover 继续指向原图 |
| POST /api/recognitions | multipart 的 file，allow_cloud 默认 false。旧调用方需显式传 true 才允许云端识图。matched 返回会话 id 和唯一匹配项，part 可为空。confirm 返回待确认 id 及候选列表。unmatched 返回空列表和空 id。engine 表示候选来源，adjudicated 表示是否尝试过视觉比对 |
| POST /api/recognitions/{token}/confirm | 传入候选 artifact_id 和可选 part_id，省略部位或传 null 选择整件。仅支持本次返回的文物及部位。可重复同一选择，冲突返回 409，会话过期返回 410。拒绝候选可直接删除会话 |
| POST /api/visits | 从档案进入时以 artifact_id 和可选 part_id 创建会话 |
| POST /api/comparisons | 对比两至三件不同的藏品 |
| POST /api/tour-intent、POST /api/souvenir | 解析偏好、润色纪念文字 |
| POST /api/chat | 提交 id、artifact_id、question。chat_mode 默认为 local（仅本机），deepseek 允许在线讲解，deepseek_with_search 还允许百炼文本检索。首轮提问后会话模式固定，切换时请刷新页面并重新打开档案或识别照片。省略 part_id 保留焦点，传 null 回到整件，可选 style、region、rewrite_of。use_photo 默认 false，附实拍图、圈选实拍和改讲含实拍的回答均需显式传 true。返回 SSE，只有 done 表示完整回答 |
| DELETE /api/visits/{token} | 释放该会话 |

当前版本沿用 40 件版图录和本地数据目录。上游的[第一版国博资料与实拍署名](data/nmc/README.md)、[规划与对比需求](docs/中国国家博物馆多模态智能导览需求文档.md)和[原版验收记录](docs/国博版验收记录.md)保留供对照。旧版 12 件图录的资料校验和恢复工具为 scripts/check_commons.py 与 scripts/restore_commons.py。独立实拍清单仍可运行 scripts/nmc_cases.py 核验。

原版报告和资料清单封存在 docs/legacy，旧图片与旧评测样本留在原路径，仅保留明确标为演示的实拍可供识别测试，不作为识图参考库。
