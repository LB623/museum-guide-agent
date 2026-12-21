# 国博导览的馆藏资料与照片（第一版）

此处保留最初的 12 件记录、实拍照片及署名。现行 40 件图录与 247 张参考图请见[新版资料说明](../README.md)。下文的参考图校验清单现为 [commons.sha256](commons.sha256)，原版校验和恢复命令分别改用 scripts/check_commons.py 和 scripts/restore_commons.py。

这份非官方课设以中国国家博物馆的馆藏档案和专题文章为文字依据。收录范围取决于本地清单，实际展陈请查馆方安排。馆藏实拍由不同摄影者在 Wikimedia Commons 发布，拍摄角度、灯光和展柜会随展览变化。

| 版本 | 藏品 | 参考图 | 馆方短摘 | 来源页 |
| --- | ---: | ---: | ---: | ---: |
| 精简版 | 8 件 | 14 张 | 36 段 | 12 页 |
| 完整版 | 12 件 | 19 张 | 48 段 | 16 页 |

精简版包括四羊方尊、大盂鼎、后母戊鼎、妇好鸮尊、人面鱼纹彩陶盆、红山文化玉龙、击鼓说唱俑、三彩釉陶载乐骆驼。完整版再加妇好三联甗、栾书缶、鹰形陶鼎和鹳鱼石斧图彩绘陶缸。

## 如何查证

[馆藏清单](catalog.json)用 `demo` 标记精简范围，`id` 是本项目的内部编号。正式名称采用国博页面标题，常用名和旧称记在 `aliases`。每条 `passages` 保留馆方原文短摘、标题和链接。导览摘要、造型、用途、看点与标签由项目整理，资料没有载明的用途单独注明。国博网页正文和摄影作品分别注明来源，照片的开放许可仅适用于相应照片。

| 藏品 | 导览时应注意的区别 |
| --- | --- |
| 四羊方尊 | [馆藏档案](https://www.chnmuseum.cn/zp/zpml/kgfjp/202108/t20210806_250991.shtml)记高 58.6 厘米、重 34.6 千克，[百年国博导览](https://www.chnmuseum.cn/portals/0/web/zt/100n/guobao_content-8.html?id=30)记器身高 58.3 厘米、重近 34.5 公斤。肩部四角各有一只卷角羊，一张照片可能只看清两只。 |
| 大盂鼎 | [馆藏档案](https://www.chnmuseum.cn/zp/zpml/csp/202008/t20200826_247375.shtml)与[大盂鼎专题](https://www.chnmuseum.cn/portals/0/web/zt/202106dayuding/)记通高 101.9 厘米，[百年国博导览](https://www.chnmuseum.cn/portals/0/web/zt/100n/guobao_content-1.html?id=23)记高 102 厘米。两处写法并列，不据此算精确高度差。出土地按馆藏档案的郿县礼村，导览另记岐山县。 |
| 妇好鸮尊 | [馆藏档案](https://www.chnmuseum.cn/zp/zpml/kgfjp/202107/t20210728_250872.shtml)记同墓出土两件。国博这件高 45.9 厘米，重 16.7 千克。三张参考照片均摄于国博，取正面、侧后方和盖顶细节。仅凭照片难以区分成对器，需结合展签和收藏单位。 |
| 红山文化玉龙、鹰形陶鼎、人面鱼纹彩陶盆 | 摄影者图注的年代、口径偶与馆方记录不同。按国博档案，[玉龙](https://www.chnmuseum.cn/zp/zpml/kgfjp/202107/t20210722_250793.shtml)出土于 1971 年，[鹰形陶鼎](https://www.chnmuseum.cn/zp/zpml/kgfjp/202008/t20200824_247248.shtml)出土于 1958 年，[彩陶盆](https://www.chnmuseum.cn/zp/zpml/kgfjp/202008/t20200824_247218.shtml)口径 39.8 厘米。 |
| 载乐骆驼 | [馆藏档案](https://www.chnmuseum.cn/zp/zpml/kgfjp/202008/t20200824_247230.shtml)和[国博专题](https://www.chnmuseum.cn/portals/0/web/zt/nmcinthesky/wwlist.html)记录的这件出自鲜于庭诲墓，驼背上四人围坐、一人起舞。要区分器物实际人数和特定照片里看得到的人数。 |

## 照片用途与授权

- 参考图用于馆藏展示、识图建库及圈选问答。独立实拍用于演示和评测，不加入图像索引。照片可以按各自许可进行复制和处理，使用云端识别或问答时相应图像可能被缩放、压缩、裁剪后发给模型。项目的纪念卡默认不嵌入实拍。游客自己上传的照片不适用下表许可。
- `credit` 和 `license` 记录作者、所选许可及其链接。原始说明页见参考图的 `source` 或独立实拍的 `url`。本目录文件直接取自 `download` 标明的地址，仅在本地重命名。27 张使用 Wikimedia 生成的等比例缩略图，另 3 张使用原始文件。链接指向的照片与本地文件若发生版本差异，以校验清单核对。
- 保留作品名、来源、摄影者、许可链接和修改说明。涉及 [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/deed.zh-hans) 的照片须遵守署名条款。分发 [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/deed.zh-hans) 或 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.zh-hans) 照片的改编作品时，也应按相同或兼容许可共享。项目也为 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/deed.zh-hans) 照片保留来源，便于查证。详情见 [Commons 站外复用说明](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia)。

### 参考图

| 本地照片 | Commons 作品名与出处 | 署名与许可 |
| --- | --- | --- |
| [nmc-siyang.jpg](images/nmc-siyang.jpg) | [Late Shang Bronze Zun (9830306164).jpg](https://commons.wikimedia.org/wiki/File:Late_Shang_Bronze_Zun_%289830306164%29.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [nmc-siyang-2.jpg](images/nmc-siyang-2.jpg) | [Late Shang Bronze Zun (9830303454).jpg](https://commons.wikimedia.org/wiki/File:Late_Shang_Bronze_Zun_%289830303454%29.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [nmc-siyang-3.jpg](images/nmc-siyang-3.jpg) | [Late Shang Bronze Zun (9830324505).jpg](https://commons.wikimedia.org/wiki/File:Late_Shang_Bronze_Zun_%289830324505%29.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [nmc-dayu.jpg](images/nmc-dayu.jpg) | [Yu Bronze Ding of Western Zhou Dynasty.jpg](https://commons.wikimedia.org/wiki/File:Yu_Bronze_Ding_of_Western_Zhou_Dynasty.jpg) | Charlie fong · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [nmc-houmuwu.jpg](images/nmc-houmuwu.jpg) | [HouMuWuDingFullView.jpg](https://commons.wikimedia.org/wiki/File:HouMuWuDingFullView.jpg) | Mlogic · [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |
| [nmc-owl.jpg](images/nmc-owl.jpg) | [Shang Bronze Owl Zun.jpg](https://commons.wikimedia.org/wiki/File:Shang_Bronze_Owl_Zun.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [nmc-owl-2.jpg](images/nmc-owl-2.jpg) | [Shang Bronze Owl Zun - side view.jpg](https://commons.wikimedia.org/wiki/File:Shang_Bronze_Owl_Zun_-_side_view.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [nmc-owl-3.jpg](images/nmc-owl-3.jpg) | [Shang Bronze Owl Zun (9829696614).jpg](https://commons.wikimedia.org/wiki/File:Shang_Bronze_Owl_Zun_%289829696614%29.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [nmc-basin.jpg](images/nmc-basin.jpg) | [National Museum of China 2014.02.01 14-56-24.jpg](https://commons.wikimedia.org/wiki/File:National_Museum_of_China_2014.02.01_14-56-24.jpg) | Zhangzhugang · [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |
| [nmc-basin-2.jpg](images/nmc-basin-2.jpg) | [Banpo basin with human face and fish designs.JPG](https://commons.wikimedia.org/wiki/File:Banpo_basin_with_human_face_and_fish_designs.JPG) | Prof. Gary Lee Todd · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [nmc-dragon.jpg](images/nmc-dragon.jpg) | [Neolithic jade dragon, Hongshan Culture, Inner Mongolia, 1971.jpg](https://commons.wikimedia.org/wiki/File:Neolithic_jade_dragon,_Hongshan_Culture,_Inner_Mongolia,_1971.jpg) | Prof. Gary Lee Todd · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [nmc-drum.jpg](images/nmc-drum.jpg) | [20251026 Pottery Story-teller Beating a Drum 01.jpg](https://commons.wikimedia.org/wiki/File:20251026_Pottery_Story-teller_Beating_a_Drum_01.jpg) | Windmemories · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [nmc-drum-2.jpg](images/nmc-drum-2.jpg) | [20251026 Pottery Story-teller Beating a Drum 02.jpg](https://commons.wikimedia.org/wiki/File:20251026_Pottery_Story-teller_Beating_a_Drum_02.jpg) | Windmemories · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [nmc-camel.jpg](images/nmc-camel.jpg) | [20251026 Sancai-glazed Pottery Musician on Camelback.jpg](https://commons.wikimedia.org/wiki/File:20251026_Sancai-glazed_Pottery_Musician_on_Camelback.jpg) | Windmemories · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [nmc-yan.jpg](images/nmc-yan.jpg) | [20251026 "Fu Hao" Triple Bronze Yan.jpg](https://commons.wikimedia.org/wiki/File:20251026_%22Fu_Hao%22_Triple_Bronze_Yan.jpg) | Windmemories · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [nmc-fou.jpg](images/nmc-fou.jpg) | [20251026 "Luan Shu" Bronze Fou.jpg](https://commons.wikimedia.org/wiki/File:20251026_%22Luan_Shu%22_Bronze_Fou.jpg) | Windmemories · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [nmc-fou-2.jpg](images/nmc-fou-2.jpg) | [Warring States Bronze Fou (9831627495).jpg](https://commons.wikimedia.org/wiki/File:Warring_States_Bronze_Fou_%289831627495%29.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [nmc-eagle.jpg](images/nmc-eagle.jpg) | [Neolithic eagle-shaped pottery ding.jpg](https://commons.wikimedia.org/wiki/File:Neolithic_eagle-shaped_pottery_ding.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [nmc-stork.jpg](images/nmc-stork.jpg) | [鹳鱼石斧图彩绘陶缸08765.jpg](https://commons.wikimedia.org/wiki/File:%E9%B9%B3%E9%B1%BC%E7%9F%B3%E6%96%A7%E5%9B%BE%E5%BD%A9%E7%BB%98%E9%99%B6%E7%BC%B808765.jpg) | Augusthaiho · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |

### 独立实拍

[新增照片清单](eval/photos.json)包括 11 张独立照片。[评测清单](eval/cases.json)还引用旧评测目录中的照片，逐张登记预期对象和分组。评测以当前版本的入库范围判断候选。

- `siyang-example.jpg` 是 2012 年的正面演示照，参考图是 2011 年的不同拍摄。演示照不用于盲测。
- `siyang-2008.jpg` 的摄影者注明为国博藏品，拍摄场地为中国科技馆的展览。这张照片单列为待核实样本。
- 旧评测中的 `nmc-owl.jpg` 和 `henan-owl-2021.jpg` 用于检查相似器处理，均不参与国博建库。旧 `nmc-ding.jpg` 的具体器物仍需核实。

| 本地照片 | Commons 作品名与出处 | 署名与许可 |
| --- | --- | --- |
| [siyang-example.jpg](eval/siyang-example.jpg) | [Late Shang Bronze Zun.jpg](https://commons.wikimedia.org/wiki/File:Late_Shang_Bronze_Zun.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [siyang-2008.jpg](eval/siyang-2008.jpg) | [Square zun with four sheep 01.jpg](https://commons.wikimedia.org/wiki/File:Square_zun_with_four_sheep_01.jpg) | Smartneddy · [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |
| [dayu-2011.jpg](eval/dayu-2011.jpg) | [Western Zhou bronze ding.jpg](https://commons.wikimedia.org/wiki/File:Western_Zhou_bronze_ding.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [houmuwu-2025.jpg](eval/houmuwu-2025.jpg) | [20251026 Hou Mu Wu Ding 02.jpg](https://commons.wikimedia.org/wiki/File:20251026_Hou_Mu_Wu_Ding_02.jpg) | Windmemories · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [basin-2025.jpg](eval/basin-2025.jpg) | [20251026 Painted Pottery Basin with Human Face and Fish Design.jpg](https://commons.wikimedia.org/wiki/File:20251026_Painted_Pottery_Basin_with_Human_Face_and_Fish_Design.jpg) | Windmemories · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [dragon-2016.jpg](eval/dragon-2016.jpg) | [Jade Dragon from Hongshan Culture.jpg](https://commons.wikimedia.org/wiki/File:Jade_Dragon_from_Hongshan_Culture.jpg) | Shujianyang · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [drum-2016.jpg](eval/drum-2016.jpg) | [Ceramic figure of a story-teller.jpg](https://commons.wikimedia.org/wiki/File:Ceramic_figure_of_a_story-teller.jpg) | Shujianyang · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [camel-2011.jpg](eval/camel-2011.jpg) | [Polychrome glazed tomb figurine of a troupe of musicians on a camel, NMC.jpg](https://commons.wikimedia.org/wiki/File:Polychrome_glazed_tomb_figurine_of_a_troupe_of_musicians_on_a_camel,_NMC.jpg) | Siyuwj · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| [yan-2011.jpg](eval/yan-2011.jpg) | [Shang Bronze Triple Yan.jpg](https://commons.wikimedia.org/wiki/File:Shang_Bronze_Triple_Yan.jpg) | Gary Todd · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) |
| [eagle-front.jpg](eval/eagle-front.jpg) | [-5000 -3000 Eagle-shaped Pottery Ding National Museum of China anagoria.jpg](https://commons.wikimedia.org/wiki/File:-5000_-3000_Eagle-shaped_Pottery_Ding_National_Museum_of_China_anagoria.jpg) | Anagoria · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |
| [stork-2012.jpg](eval/stork-2012.jpg) | [彩绘鹳鱼石斧图陶缸.JPG](https://commons.wikimedia.org/wiki/File:%E5%BD%A9%E7%BB%98%E9%B9%B3%E9%B1%BC%E7%9F%B3%E6%96%A7%E5%9B%BE%E9%99%B6%E7%BC%B8.JPG) | Acstar · [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |

## 校验与恢复

在项目根目录激活虚拟环境后运行以下命令。第一条检查馆藏字段、来源、实拍文件、解码、哈希值与重复项，第二条核对评测分组。

```sh
python scripts/check_commons.py
python scripts/nmc_cases.py
```

校对原文可在第一条命令后加 `--pages 目录`。该目录应包含所有 16 个国博页面的 UTF-8 快照，各文件按 URL 最后一段命名，忽略查询参数。以斜杠结尾的大盂鼎专题保存为 `202106dayuding`。本项目只附短摘，网页快照不随项目分发。

若本地图片缺失，可将两条命令中的 `--download` 分别换成 `--from-dir 参考图备份目录` 和 `--from-dir 独立实拍备份目录` 做离线恢复。联网恢复时按 [参考图校验清单](commons.sha256)和[实拍校验清单](eval/SHA256SUMS)核对内容，已有文件若不一致会保留原件并报错。

```sh
python scripts/restore_commons.py --download
python scripts/restore_commons.py --eval --download
```
