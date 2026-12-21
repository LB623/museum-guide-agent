> 本目录是河南博物院版本的历史存档。以下说明沿用旧版相对路径，现行资料请见 [国博编目说明](../../data/README.md)。

# 馆藏资料与使用范围

本地课设收录河南博物院 **38 件**藏品，含 **67 张**实物参考图、**90 段**馆方短摘和 **42 个**可核查的来源页面。22 件有多个视角或局部图，16 件只有一张参考图。这里的数量表示本项目的样本范围。

## 来源与使用范围

图片与引文来自河南博物院网站。首批 11 件包括[镇院之宝](https://www.chnmus.net/ch/collection/treasure/index.html)九件、[彩绘勾首马](https://www.chnmus.net/ch/collection/appraise/details.html?id=512153114913538257)和[清光绪粉彩荷花吸杯](https://www.chnmus.net/ch/collection/appraise/details.html?id=512151919874416878)。其余从[文物品鉴](https://www.chnmus.net/ch/collection/appraise/index.html)中按收藏单位筛选。页面和图片链接均保存于 [catalog.json](catalog.json)。

河南博物院网站页脚保留版权。[馆方 IP 授权说明](https://www.chnmus.net/ch/cultural/ip/index.html)对文创 IP 与图库另有明确的授权要求。本项目没有取得公开传播、再许可或商业使用授权，也未发现这些馆藏图片统一适用的开放许可。仅供在本机进行课程研究和核验，请保留来源。公开发布网站、向他人分发带图数据集或进行其他使用前，应核实对应权利及云端处理条件并取得所需许可，或换用获准素材。采集范围没有包含文创图库。项目与馆方无合作或隶属关系。

## 资料选取

- 先看馆方名片、出土信息和明确的入藏记录，再依据标题、图注与正文选择实物图。文章中的对比器、示意图、拓片和出土现场照不作为识别样本。河南博物院网站也介绍外馆藏品，例如[妇好墓玉龙](https://www.chnmus.net/ch/collection/appraise/details.html?id=512153463809554777)名片标明收藏单位为中国社会科学院考古研究所，本项目已排除。
- 手工编写的 `summary` 用于导览，`passages[].text` 保存原文短摘，`title` 和 `url` 标明出处。保留馆方写法，短摘未必是完整句子。类别与朝代经过归并，具体分期见 `period`。馆方未在名片中给出出土地时直接注明。内部 `id` 仅用于本系统关联。
- `images[].file` 相对本目录，`source` 是馆方图片链接，`caption` 为视角或细节说明。每个参考视角单独入库，检索时再按藏品合并。同一张照片的缩略图和原图不重复入库。上传测试照片另见 [eval](eval/README.md)，独立于建库清单。模型向量化需要向云端发送参考图片及摘录。

## 现场讲解需留意的差异

| 藏品 | 资料核对 |
| --- | --- |
| 莲鹤方壶 | [镇院之宝](https://www.chnmus.net/ch/collection/treasure/details.html?id=508162565626657246)说明莲瓣遮住一足，鹤实为双足站立。该页记重 64.28 公斤，[馆方活动页](https://www.chnmus.net/ch/service/activity/details.html?id=7098107919337525248)记 64.25 千克。两壶分藏河南博物院和故宫博物院。 |
| 妇好鸮尊 | [文物品鉴](https://www.chnmus.net/ch/collection/appraise/details.html?id=512159573394606792)记本馆一件高 46.3 厘米、重 16 千克，国博一件高 45.9 厘米、重 16.7 千克，外形极接近。 |
| 贾湖骨笛 | [镇院之宝](https://www.chnmus.net/ch/collection/treasure/details.html?id=508164979145447651)规格栏和正文分别为 23.6 与 23.1 厘米。[文物品鉴](https://www.chnmus.net/ch/collection/appraise/details.html?id=512152053903974657)还记载 M282 出土两支骨笛。请核对器号与展签。 |
| 云纹铜禁 | [镇院之宝](https://www.chnmus.net/ch/collection/treasure/details.html?id=508168229516397923)规格栏记重 94.2 千克，简介写 95 千克，[品鉴页](https://www.chnmus.net/ch/collection/appraise/details.html?id=512157367198812627)另记 95.5 千克。器身长和通长也应分开看。 |
| 玉柄铁剑 | [镇院之宝](https://www.chnmus.net/ch/collection/treasure/details.html?id=508167711638793656)规格栏通长 34.2 厘米，正文记 37 厘米。 |
| 青铜神兽 | [文物品鉴](https://www.chnmus.net/ch/collection/appraise/details.html?id=512152998740582525)说明同墓另一件藏河南省文物考古研究院。本馆藏有后腿方形插座，未引用对比器图片。 |

资料存在差异时，`dimensions` 保留规格栏或名片值，`warning` 提示其他记法。仅凭相似照片无法保证鉴定到同一件实物，尤其应核对收藏单位、细节和展签。

## 本地校验与补录

在项目根目录执行以下命令，检查档案字段、ID、来源域名、文件路径、哈希、可解码性、重复和遗漏。

```powershell
.venv\Scripts\python.exe scripts/collect_catalog.py
```

如已保存获准使用的馆方网页快照，按网址参数 `id` 命名为 `<id>.html`，统一存成 UTF-8。带 `--pages 快照目录` 可从本地 HTML 提取文字与图片引用，核查每条短摘和图片路径是否仍在对应页面中。该模式需齐备所有来源页。日常运行和默认校验均无需网页快照。

补录时先核实归属、授权、视角和文字，保留原有编号和图片顺序，维护 `catalog.json` 及图片清单 `SHA256SUMS`。摘要与鉴别提醒须人工审核。校验通过后重新运行增量建库，再启动服务。
