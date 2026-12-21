# 独立实拍图与对照样本

`cases.json` 列出的照片只用于识别验收，不能导入图库。建库应读取上级 `catalog.json` 列出的参考图。子目录 [supplement](supplement/README.md) 存放另选的独立参考实拍及其授权记录。这里的文件来自 Wikimedia Commons 各照片的原始文件链接，保留原图内容，仅改变本地文件名。原作者、作品标题、来源和所选许可见下表。图像许可仅适用于本表列出的图片。

除本页 20 张调参和测试照外，另有 [8 张独立盲测照](blind/README.md) 和[对应清单](blind/cases.json)。三组都不进入参考库，盲测组用于补查没有展厅参考照的藏品。

## 如何复核

完整库建库并停服后，在项目根目录运行 `python -m backend.evaluate test` 或 `python -m backend.evaluate blind`。每张结果都会更新 `runtime/full-分组名.json`。首次向量化可能产生百炼费用，再次运行会复用已成功的向量。

`planned` 是本组预期张数，`total` 是已处理张数。每次云端故障保留文件名、错误码和耗时，计入 `errors`，其余计入 `success`。故障不计入未匹配或识别指标的分母。各指标分母见 `denominators`，分母为零时该指标不可评估。按已核实的成功库内样本统计首选命中、直接命中、要求确认等结果，见 `groups`。其中单参考图是子集，不与另外两组相加。

- 在项目根目录运行 `.venv\Scripts\python.exe data\eval\verify.py`。该检查不联网，核对文件校验值、解码、分组和馆藏名称，比较灰度缩略图，辅助排查与参考图或其他样本重复的照片。拍摄角度、展柜反光和背景另经人工对照。该检查无法排除所有裁剪、重拍或修图情况。
- `cases.json` 中的 `calibration` 组包含 3 张库内图、3 张库外图和 1 张待核图。只用这组已确认的样本设定匹配门槛。`test` 组包含 8 张库内图、4 张库外图和 1 张待核图。使用测试结果继续调整门槛时，重新采集独立样本再评估泛化效果。
- `expected` 为空代表馆藏目录外，`risk` 为真代表特别容易与库内物件混淆的外馆实物。国博的妇好鸮尊、杜岭一号鼎都属于此列。候选待确认、自动确认、无匹配、云服务失败应分别计数。即使首位候选正确，相似度也不等于准确率。
- 两组对同一展品使用不同拍摄日期、不同摄影者的照片。临展不改变展品归属。例如 [国博“吉金铸史”巡展](https://www.chnmuseum.cn/zx/gbxw/202604/t20260409_278915.shtml) 在河南博物院开幕，[国博鸮尊](https://www.chnmuseum.cn/zp/zpml/kgfjp/202107/t20210728_250872.shtml) 依然是库外样本。杜岭方鼎依 [一号鼎](https://commons.wikimedia.org/wiki/Category:Duling_Fangding_No._1) 与 [二号鼎](https://commons.wikimedia.org/wiki/Category:Duling_Fangding_No._2) 的分类和展出馆区分。
- 样本真值依据摄影者题注、拍摄地点和目录类别判断。壁画以场馆展陈画面为准。此小样本集用于演示特定场景，没有覆盖全馆、所有展陈条件或所有近似器形。测试集没有故宫藏莲鹤方壶，不能据此报告两壶区分能力。

## 两张骨笛照片为什么单列

[河南博物院镇院之宝页面](https://www.chnmus.net/ch/collection/treasure/details.html?id=508164979145447651) 将骨笛标为出自 M282 号墓，主图可见几处缀合孔。馆方的[《舞阳贾湖骨笛》](https://www.chnmus.net/ch/collection/appraise/details.html?id=512152053903974657) 和 [Zhang 等发表于 Antiquity 的论文图 1](https://www.cambridge.org/core/services/aop-cambridge-core/content/view/B3F09EEC1AFB5D16C96C0DF8301BC877/S0003598X00113432a.pdf/the-early-development-of-music-analysis-of-the-jiahu-bone-flutes.pdf#page=5) 区分了同墓两支笛。M282 之 20 的第七音孔旁有小孔，M282 之 21 曾断裂并经缀合。两张展柜照片可见第七孔旁的小孔，但缺少能核实器号的展签证据。保留 `expected` 作为展品名称提示，`uncertain` 为真时单列结果，不纳入同一件文物识别的命中率或库外误认率。

## 署名与使用条件

再次分享照片时请保留作者、来源、原作品名和许可链接，有修改时标注改动。CC BY-SA 照片的改编作品按对应版本或兼容许可分享，CC0 照片也保留来源方便追查。各许可的具体条款见表内链接。

| 分组 | 本地文件 | 预期 | 署名 | 原作品及来源 | 许可 |
|---|---|---|---|---|---|
| 调参 | [henan-pot-2009.jpg](henan-pot-2009.jpg) | 莲鹤方壶 | Greg kf | [河南博物院藏莲鹤方壶.jpg](https://commons.wikimedia.org/wiki/File:%E6%B2%B3%E5%8D%97%E5%8D%9A%E7%89%A9%E9%99%A2%E8%97%8F%E8%8E%B2%E9%B9%A4%E6%96%B9%E5%A3%B6.jpg) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |
| 调参 | [henan-owl-2008.jpg](henan-owl-2008.jpg) | 妇好鸮尊 | Greg kf | [Fuhao Owl-shaped bronze Zun.jpg](https://commons.wikimedia.org/wiki/File:Fuhao_Owl-shaped_bronze_Zun.jpg) | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |
| 调参 | [henan-flute-2025.jpg](henan-flute-2025.jpg) | 贾湖骨笛（待核） | Yumeto | [20250527 Bone flute in the Henan Museum.jpg](https://commons.wikimedia.org/wiki/File:20250527_Bone_flute_in_the_Henan_Museum.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 调参 | [cam-bell.jpg](cam-bell.jpg) | 库外 | Furius | [Bronze bell, Eastern Zhou, Wangcheng site, Luoyang, Henan.jpg](https://commons.wikimedia.org/wiki/File:Bronze_bell,_Eastern_Zhou,_Wangcheng_site,_Luoyang,_Henan.jpg) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| 测试 | [pot-01.jpg](pot-01.jpg) | 莲鹤方壶 | Windmemories | [20260408 Rectangular Pot with Lotus Petal Cover and Crane Decoration 01.jpg](https://commons.wikimedia.org/wiki/File:20260408_Rectangular_Pot_with_Lotus_Petal_Cover_and_Crane_Decoration_01.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 测试 | [henan-owl-2021.jpg](henan-owl-2021.jpg) | 妇好鸮尊 | Windmemories | [20210220 Bronze owl-shaped Zun with inscriptions of Fu Hao, Henan Museum.jpg](https://commons.wikimedia.org/wiki/File:20210220_Bronze_owl-shaped_Zun_with_inscriptions_of_Fu_Hao,_Henan_Museum.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 测试 | [henan-flute-2026.jpg](henan-flute-2026.jpg) | 贾湖骨笛（待核） | Windmemories | [20260520 Bone flute from Jiahu.jpg](https://commons.wikimedia.org/wiki/File:20260520_Bone_flute_from_Jiahu.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 测试 | [nmc-owl.jpg](nmc-owl.jpg) | 库外 | Windmemories | [20260408 Bronze Owl-Shaped Zun with Inscriptions of Fu Hao, National Museum of China.jpg](https://commons.wikimedia.org/wiki/File:20260408_Bronze_Owl-Shaped_Zun_with_Inscriptions_of_Fu_Hao,_National_Museum_of_China.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 测试 | [cam-owl.jpg](cam-owl.jpg) | 库外 | Furius | [Owl-shaped bronze you (wine vessel), Shang dynasty, Dasikong site, Anyang, Henan.jpg](https://commons.wikimedia.org/wiki/File:Owl-shaped_bronze_you_(wine_vessel),_Shang_dynasty,_Dasikong_site,_Anyang,_Henan.jpg) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| 调参 | [henan-jin-todd.jpg](henan-jin-todd.jpg) | 云纹铜禁 | Gary Todd | [Spring & Autumn Bronze Jin.jpg](https://commons.wikimedia.org/wiki/File:Spring_&_Autumn_Bronze_Jin.jpg) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| 调参 | [white-cup.jpg](white-cup.jpg) | 库外 | Saif Selim | [White Ceramic Cup (28217866307).jpg](https://commons.wikimedia.org/wiki/File:White_Ceramic_Cup_(28217866307).jpg) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| 调参 | [met-cup.jpg](met-cup.jpg) | 库外 | 大都会艺术博物馆 | [Coffee Cup - MET 39.18.3.jpg](https://commons.wikimedia.org/wiki/File:Coffee_Cup_-_MET_39.18.3.jpg) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| 测试 | [henan-jin-2026.jpg](henan-jin-2026.jpg) | 云纹铜禁 | Windmemories | [20260515 Bronze Jin with Cloud Design.jpg](https://commons.wikimedia.org/wiki/File:20260515_Bronze_Jin_with_Cloud_Design.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 测试 | [henan-sword.jpg](henan-sword.jpg) | 玉柄铁剑 | Windmemories | [20260520 Iron Sword with Jade Handle.jpg](https://commons.wikimedia.org/wiki/File:20260520_Iron_Sword_with_Jade_Handle.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 测试 | [henan-vase.jpg](henan-vase.jpg) | 汝窑天蓝釉刻花鹅颈瓶 | Windmemories | [20210220 Sky blue glazed porcelain vase, Ru Kiln, Henan Museum.jpg](https://commons.wikimedia.org/wiki/File:20210220_Sky_blue_glazed_porcelain_vase,_Ru_Kiln,_Henan_Museum.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 测试 | [henan-gold.jpg](henan-gold.jpg) | 武则天金简 | Windmemories | [20260520 Wu Zetian Gold Strip.jpg](https://commons.wikimedia.org/wiki/File:20260520_Wu_Zetian_Gold_Strip.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 测试 | [henan-ding.jpg](henan-ding.jpg) | 杜岭方鼎 | Windmemories | [20260520 Nipple-Nailed Square Ding with Beast Face Patterns 01.jpg](https://commons.wikimedia.org/wiki/File:20260520_Nipple-Nailed_Square_Ding_with_Beast_Face_Patterns_01.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| 测试 | [henan-mural.jpg](henan-mural.jpg) | 四神云气图壁画 | Gary Todd | [Four Deities in Clouds, Western Han Tomb Mural Painting.jpg](https://commons.wikimedia.org/wiki/File:Four_Deities_in_Clouds,_Western_Han_Tomb_Mural_Painting.jpg) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| 测试 | [nmc-ding.jpg](nmc-ding.jpg) | 库外 | Gary Todd | [Shang Bronze Ding (9830203045).jpg](https://commons.wikimedia.org/wiki/File:Shang_Bronze_Ding_(9830203045).jpg) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| 测试 | [ningxia-horse.jpg](ningxia-horse.jpg) | 库外 | Windmemories | [20260520 Small Stone Horse.jpg](https://commons.wikimedia.org/wiki/File:20260520_Small_Stone_Horse.jpg) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
