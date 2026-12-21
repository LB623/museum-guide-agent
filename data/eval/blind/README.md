# 独立盲测照片

本组检验只用馆方参考图建库时，能否从展柜照片找回同一件藏品。按[馆藏清单](../../catalog.json)选取八件没有补充展厅参考照、且未出现在原调参和测试集中的藏品，每件一张。三彩童子荷叶枕、克黄升鼎各有一张馆方参考图，另六件各有两至三张。

[清单](cases.json) 中的 `file` 相对本目录，`split` 固定为 `blind`。照片和预期名称按来源、题注和可见细节确定，选片时未调用识别模型。不得用本组建库或调参。若根据本组结果改变图库、模型或判定门槛，应重新取样验证。本组只有库内正例，不用于估算库外误认率。七张出自同一位摄影者，覆盖不同访客、拍摄设备和拍摄环境的能力有限。

## 核对依据

每张照片的比对要点见清单的 `description` 字段。以下三件需特别说明。

- **克黄升鼎**。馆方记载同墓两件形制相同。将[展柜实拍](kehuang-ding.jpg)与[馆方单张参考图](https://www.chnmus.net/webfile/images/attachement/jpg/site2/20121213/2c4138aa3db6123369f201.jpg)放大对照，正面中央扉棱下有轮廓相同的不规则小孔，其左侧垂鳞纹中有一处相同的浅色缺损。后口沿内壁中间偏右的锈斑和画面左侧蹄足的深色斑痕也逐一对应。结合摄影者所标墓号、藏馆与展品名称，按同一件计入。仅凭外形相似仍应请访客确认。
- **青铜神兽**。徐家岭九号墓出土一对。对照[馆方说明](https://www.chnmus.net/ch/collection/appraise/details.html?id=512152998740582525)，[照片](bronze-beast.jpg)有河南博物院这一件的后腿上方镂空方形插座，龙首扭向与馆方图相符。
- **贾湖遗址刻符龟甲**。照片拍摄于 2023 年 7 月成都，题注明确河南博物院藏。实物上方开口、刻符及边缘缺损与展品一致。[成都博物馆的换展公告](https://www.cdmuseum.com/xinwen/202309/3330.html)也证实河南博物院这件刻符龟甲在当年 9 月才撤展，随后由河南省文物考古研究院的两件龟甲替换。

## 图片署名与许可

八张照片均来自 Wikimedia Commons，由各摄影者按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 授权。保存原始 JPEG，仅调整本地文件名。[校验清单](SHA256SUMS) 记录每个文件的 SHA-256。分享照片时请保留作者、许可及来源链接，有改动时注明改动，改编作品按本许可或兼容许可分享。该许可只适用于下表所列实拍。

| 馆方档案 | 馆方参考图数 | 本地照片 | 作者 | 原作品与来源 |
|---|---:|---|---|---|
| [三彩童子荷叶枕](https://www.chnmus.net/ch/collection/appraise/details.html?id=512152168316833460) | 1 | [lotus-pillow.jpg](lotus-pillow.jpg) | Windmemories | [20260515 Tri-Color Glazed Pottery Pillow in Shape of Child.jpg](https://commons.wikimedia.org/wiki/File:20260515_Tri-Color_Glazed_Pottery_Pillow_in_Shape_of_Child.jpg) |
| [克黄升鼎](https://www.chnmus.net/ch/collection/appraise/details.html?id=512159584300600709) | 1 | [kehuang-ding.jpg](kehuang-ding.jpg) | Windmemories | [20260515 "Ke Huang" Sheng-Ding.jpg](https://commons.wikimedia.org/wiki/File:20260515_%22Ke_Huang%22_Sheng-Ding.jpg) |
| [三彩童子傀儡戏枕](https://www.chnmus.net/ch/collection/appraise/details.html?id=512154080706073584) | 3 | [puppet-pillow.jpg](puppet-pillow.jpg) | Windmemories | [20260515 Tri-Color Glazed Pottery Pillow Portraying the Scene of Three Kids Playing the Marionette.jpg](https://commons.wikimedia.org/wiki/File:20260515_Tri-Color_Glazed_Pottery_Pillow_Portraying_the_Scene_of_Three_Kids_Playing_the_Marionette.jpg) |
| [盘龙石砚](https://www.chnmus.net/ch/collection/appraise/details.html?id=512152254556429368) | 2 | [dragon-inkstone.jpg](dragon-inkstone.jpg) | Windmemories | [20260520 Inkstone Engraved with the Openwork Design of Dragons.jpg](https://commons.wikimedia.org/wiki/File:20260520_Inkstone_Engraved_with_the_Openwork_Design_of_Dragons.jpg) |
| [提梁银罐](https://www.chnmus.net/ch/collection/appraise/details.html?id=512151922555323315) | 3 | [silver-pot.jpg](silver-pot.jpg) | Windmemories | [20260520 Silver Loop-Handled Jar.jpg](https://commons.wikimedia.org/wiki/File:20260520_Silver_Loop-Handled_Jar.jpg) |
| [贾湖遗址刻符龟甲](https://www.chnmus.net/ch/collection/appraise/details.html?id=512158961319772606) | 2 | [jiahu-shell.jpg](jiahu-shell.jpg) | Kcx36 | [河南舞阳贾湖遗址-刻符龟甲-裴李岗文化-河南博物院.jpg](https://commons.wikimedia.org/wiki/File:%E6%B2%B3%E5%8D%97%E8%88%9E%E9%98%B3%E8%B4%BE%E6%B9%96%E9%81%97%E5%9D%80-%E5%88%BB%E7%AC%A6%E9%BE%9F%E7%94%B2-%E8%A3%B4%E6%9D%8E%E5%B2%97%E6%96%87%E5%8C%96-%E6%B2%B3%E5%8D%97%E5%8D%9A%E7%89%A9%E9%99%A2.jpg) |
| [十一面六臂观音造像](https://www.chnmus.net/ch/collection/appraise/details.html?id=512158569064693395) | 2 | [eleven-faces.jpg](eleven-faces.jpg) | Windmemories | [20260515 Stone Sculpture of Eleven-Faced Avalokitesvara.jpg](https://commons.wikimedia.org/wiki/File:20260515_Stone_Sculpture_of_Eleven-Faced_Avalokitesvara.jpg) |
| [青铜神兽](https://www.chnmus.net/ch/collection/appraise/details.html?id=512152998740582525) | 2 | [bronze-beast.jpg](bronze-beast.jpg) | Windmemories | [20260515 Bronze Mythical Beast.jpg](https://commons.wikimedia.org/wiki/File:20260515_Bronze_Mythical_Beast.jpg) |
