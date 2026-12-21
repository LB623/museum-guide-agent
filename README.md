# 国博拾珍

非官方课程设计。在中国国家博物馆 40 件（套）文物中按文字或照片检索，查看 207 个部位的实物图和讲解，围绕当前文物继续提问。未配置云模型也能浏览、识别和查阅资料。

[完整验收表](outputs/中国国家博物馆藏品明细.xlsx) · [馆藏数据](data/catalog.json) · [编目与图片说明](data/README.md) · [验收记录](docs/验收记录.md)

## Windows 启动

1. 下载或克隆完整仓库，保留 data/nmc 中的 247 张实物图与校验清单。首次使用需安装 Python 3.12 及以上版本和 Node.js 22.12 及以上版本，再双击 **安装环境.cmd**。已安装依赖时可跳过。
2. 双击 **启动导览.cmd** 打开 [本机导览](http://127.0.0.1:8765/)。第一次启动或图片变更后会自动提取本地 SIFT 特征，启动过程不调用付费 API。保留运行窗口，按 Ctrl+C 停止。也可双击 **启动精简导览.cmd** 只使用前 8 件，两种模式各自建库，切换前需停止原服务。
3. 在馆藏图录输入“司母戊鼎”，选择商、青铜，进入档案。切换“柱足兽面与弦纹”，点“在原图中定位”。对于独立拍摄的特写，点“查看原图”可核对馆方图片。
4. 选择“拍照识宝”，可用自备照片、页面样例，或直接选择[后母戊鼎的立耳照片](data/nmc/nmc-247255-01.jpg)。匹配后自动打开对应文物或部位，可试问“这处细节有什么特点？”“这件文物用了什么工艺？”。无法确定时请补拍带有相邻纹饰和器物边缘的清晰画面。

![国博拾珍馆藏图录](docs/国博首页.jpg)

![局部识别与连续追问](docs/局部导览.jpg)

## 参观和讲解

- 进入「本次参观」可以按时间、主题和首站规划行程。这里按讲解时长安排次序，未提供展柜实时导航。
- 在档案中切换结构特写，也可以圈选参考图或拍摄图的局部再提问。可切换讲解风格、探索关联图谱、对比两至三件藏品，最后按本次参观足迹导出纪念卡。
- 配置 DeepSeek 后，复杂偏好解析、讲解、改讲、对比问答和可选的纪念文字润色会用到在线服务，可能产生费用。圈选时会发送对应图片及圈选区域。请勿上传含隐私的信息。

## 在设置中计算 Qwen 图像向量

1. 在导览右上角进入 **设置 → Qwen**，填写并保存[阿里云百炼北京地域的 API Key](https://help.aliyun.com/zh/model-studio/get-api-key)。保存本身不调用 API。点击“测试连接”会发送一次短文本请求。
2. 点击 **计算图像向量**。完整库首次向百炼发送 40 张整体图、207 张部位图，每张各生成一条向量。默认使用 [qwen3-vl-embedding](https://help.aliyun.com/zh/model-studio/multimodal-embedding-api-reference)，每条 2560 维。图片会移除元数据并缩放到长边最多 1280 像素。此按钮只计算图片，不发送讲解文字。
3. 进度达到 **247 / 247 张 · 已就绪** 后可以直接识图。可以离开设置页，保持服务运行即可。失败或停止服务后可继续计算，重复点击不会重复启动任务。已保存且内容、模型和维度一致的向量会复用。启动时加载本机 Qdrant，其他电脑需用各自的密钥计算。
4. 有密钥且图像向量已就绪时，每次点击“开始识别”都会将处理后的照片（包括图录样例）发送给百炼，查询相似的整体和部位。未建库、未配置或向量请求出错时使用本机特征匹配。
5. 保存 Qwen 密钥后，即使尚未建库，遇到难以区分的文物也会将照片和馆藏参考图、特征资料一起发给百炼 **Qwen3-VL-Plus** 自动比对。建库、向量检索、视觉比对和测试连接均可能产生[调用费用](https://help.aliyun.com/zh/model-studio/model-pricing)。请勿上传含隐私的照片。

![Qwen 图像向量计算完成](docs/Qwen图像向量.jpg)

## 识别和讲解

- 网页采用 Vue、Pinia、Vite。FastAPI 只在本机提供服务。SQLite 档案由 data/catalog.json 导入，主表关联整体图、资料段和部位。每个部位保留专属图片、标签、讲解、网页、原图和裁剪框。浏览器收藏使用单独的国博存储键。
- 整体图和局部图都参与本地检索。OpenCV 用 SIFT 描述子、FLANN 近邻和 RANSAC 几何一致性判断匹配。将同源局部投回原图，按中心和覆盖范围选择部位。分辨不出部位时只展示文物。照片支持 JPG、PNG、WebP 静态图，大小不超过 10 MB，短边至少 64 像素，总像素不超过 3200 万。
- Qwen 检索以每件文物得分最高的图作为代表。若同件的多个部位分数接近，会尝试以本地几何关系核对位置。先前的 DINOv2 仅保留用于复现历史评测，网页不加载该模型。
- 匹配明确时直接打开档案。文物难以区分时，系统把最多 3 件候选的整体图、命中的局部图和特征资料放在同一次视觉比对请求中。模型只能选取其中一件或放弃判断。只认出文物时打开整件，确认部位时直接显示局部讲解。没有可靠候选、无法调用模型消除歧义或模型无法判断时，提示补拍或重试，不要求访客选择，也不创建导览会话。
- 本地追问根据当前文物与选中部位查找已整理的字段和说明。它能答资料范围内的常见问题，不能自动推断未记载的寓意、价格和真伪。会话空闲约 30 分钟失效，最多保留 48 个会话，上传图片只在会话内存中使用。
- **云服务可选**。原有密钥设置会保留。若配置 DeepSeek，提问会发送当前问题、必要的对话历史、文物资料及本次识别照片。如需额外建立文本向量，请停服后运行“更新索引.cmd”，该命令把待处理的图片和文字发送给百炼，可能产生费用。文本库就绪后可用于问答资料排序。完全本地使用时请保持两项密钥未配置。密钥从 Windows 当前用户的加密存储或后端环境变量读取，见 [.env.example](.env.example)。请勿分发 .env、runtime 或用户凭据。

## 维护与复验

在项目根目录打开 PowerShell。以下示例只更新离线索引，不调用付费接口。

```powershell
.venv\Scripts\python scripts\collect_catalog.py
.venv\Scripts\python -m backend.index --local-only
.venv\Scripts\python -m backend.evaluate local
.venv\Scripts\python -m pytest -q
.venv\Scripts\python scripts\launcher.py start --no-browser
```

- 使用命令行维护时先关闭服务。完整模式生成 runtime/nmc/catalog.db、features.npz 和 qdrant 目录。精简版在 runtime/nmc/demo 下。仅用 Qwen 建图片库也可执行 `.venv\Scripts\python -m backend.index --images-only`，与设置页按钮等效。变换自测会写入 runtime/nmc/local.json，不能用它估算展厅实拍准确率。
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
| GET /api/status | museum、count、part_count、photo_count 和本机识图状态 local。images 与 passages 表示 Qwen 图像、文字向量是否完整，semantic 表示 Qwen 识图是否已配置并就绪 |
| GET /api/index/images | 查询图像库的 status、total、completed、pending、message、ready |
| POST /api/index/images | 设置页发起或继续计算图像向量。需携带 X-Requested-With 为 guide 或使用 application/json，不接受自定义图片路径 |
| GET /api/artifacts | q 多个关键词用空格隔开，可叠加 dynasty、category、material |
| GET /api/artifacts/{key} | 整件、部位、资料与来源 |
| POST /api/recognitions | multipart 的 file，allow_cloud=false 禁用云端识图。matched 返回会话 id 和唯一匹配项，part 可为空。unmatched 返回空列表和空 id。engine 表示初检方式，adjudicated 表示是否尝试过视觉比对 |
| POST /api/visits | 从档案进入时以 artifact_id 和可选 part_id 创建会话 |
| POST /api/comparisons | 对比两至三件不同的藏品 |
| POST /api/tour-intent、POST /api/souvenir | 解析偏好、润色纪念文字 |
| POST /api/chat | 提交 id、artifact_id、question。chat_mode 默认为 local（仅本机），deepseek 允许在线讲解，deepseek_with_search 还允许百炼文本检索。首轮提问后会话模式固定，切换时请刷新页面并重新打开档案或识别照片。省略 part_id 保留焦点，传 null 回到整件，可选 style、region、rewrite_of，返回 SSE |
| DELETE /api/visits/{token} | 释放该会话 |

当前版本沿用 40 件版图录和本地数据目录。上游的[第一版国博资料与实拍署名](data/nmc/README.md)、[规划与对比需求](docs/中国国家博物馆多模态智能导览需求文档.md)和[原版验收记录](docs/国博版验收记录.md)保留供对照。旧版 12 件图录的资料校验和恢复工具为 scripts/check_commons.py 与 scripts/restore_commons.py。独立实拍清单仍可运行 scripts/nmc_cases.py 核验。

原版报告和资料清单封存在 docs/legacy，旧图片与旧评测样本留在原路径，仅保留明确标为演示的实拍可供识别测试，不作为识图参考库。
