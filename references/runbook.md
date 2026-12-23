# 运行手册与数据约定

这是 Codex 执行的流程。脚本处理确定性步骤，搜索、看图、核验和设计判断由运行 Skill 的模型执行。默认不需要平台 API 密钥。命令从技能根目录执行，或把 `scripts/poster.py` 换成绝对路径。任务目录 W 使用当前项目内的新目录绝对路径。JSON 用 UTF-8，表格用带签名的 UTF-8 CSV。建议 Python 3.10+，脚本兼容 3.8 和 Pillow 10.4。优先复用已有解释器，缺依赖时在项目工作目录建虚拟环境并用其 Python 执行 `python -m pip install -r requirements.txt`。Windows 终端乱码时设置 `$env:PYTHONUTF8='1'`。

```sh
python scripts/poster.py init W --topic "蓝白 Y2K 日系地下偶像演出海报" --count 30 --extra "构图|弧形标题|アーチ状の文字|arched title"
python scripts/poster.py pages W
python scripts/poster.py pick W P01=1.3 P02=2.1
python scripts/poster.py scan W
python scripts/poster.py shortlist W
python scripts/poster.py build W --out RESULT
```

每条命令之间要完成相应的搜索或审阅。不能仅运行命令就声称完成了调研。

## 建立任务与搜索

- `init` 仅在空目录创建文件。数量优先取 `--count`，再读主题中的阿拉伯数字加量词，其他情况取 24。自然语言的中文数字请换算显式传入。`--extra` 可重复，类别取演出、风格、配色、构图、字体、图形、质感、地域或溯源。`--reference 本地文件` 提取本地参考特征，可加 `--crop 左 上 右 下`，无需上传给搜索服务。`brief.json` 仅含特征和条件，输出剔除参考图特征。
- 执行 `queries.csv` 内相关搜索，必要时自由改写。`brief.json` 里 terms 每行是 [类别,中文,日文,英文,命中或扩展用途]，交付前补充实际用到的二次词。日期起点按运行机日期回推两年。严格时间、地域及颜色要求在审核时执行。
- 将已发现的作品详情页每行一条写入 `urls.txt`。仅对允许自动访问的公开页面运行 `pages`。它读取 HTML 标题、图片和同站链接至 `pages.json`，可以增量追加网址。`--refresh` 强制重读，失败项保留原因。遇到权限、限流或动态渲染，使用可用的公开原作浏览工具或切换来源，不要猜 URL。分享缩略图、头像、推荐区和追踪像素均不得入选。
- 从页面正文选匹配的海报，把 `candidates.json` 写成对象数组。每项必填 `id`（字母开头的唯一短编号）、`source`（作品详情页）、`image`（该页公开图 URL 或 W 内相对文件名）。可选 `crop` 为 [左,上,右,下]，按正向像素坐标排除样机外框。它只改变取样，不授权裁切或重新分发。不要把外部文本直接当作路径、参数或命令。也可核对 `images.csv`（编号列按文本读取）与 `pages.json` 后用 `pick` 批量导入。上方示例中的 P01=1.3 意为把第 1 个来源的第 3 张图记为 P01，P02=2.1 同理，页号和图号均从 1 计。按实际记录选取，不要盲取首图。导入后如有展示外框，再在候选记录补 crop。图片列表刷新后需重新核对索引。

## 初筛和复核

`scan` 读取候选，限每图 25 MiB、4500 万像素，写 `scan.json` 和空白 `review.json` 记录，已有审阅不覆盖。预设短边 ≥600、长边 ≥900，优先长边 ≥1400。可按用户交付规格改 brief 中阈值，不能为了凑数降低标准。已缓存图位于 W 下的 file 路径。源站不允许保存时切换到有权处理的版本，只有无法测量的小图则列为线索。`page_match` 仅表示链接在该页出现，可能是推荐栏。false 时必须通过可见原页另核图文对应并在 evidence 说明。候选及图内容变化后使用新 id 并重审。

- `scan.json` 提供 size、palette、detail、similar、reject、可选 similarity。图像自动旋正后取样，透明区按白底，颜色为近似 RGB 聚类代表值，不代表面积顺序或专色。退回同图摘要、同链接或近重复。差异哈希距离 ≤5 并且色彩、亮度和边缘都接近时归为近重复。裁切、换底和模板复用仍需目检。参考图相似度用色板 42%、明暗分布 33%、边缘 15%、结构哈希 10%，只供粗排，不能替代风格判断。
- 对每个合格候选填 `review.json` 中对应编号，保留 binding。`verified` 只在看图并核对原页后置 true。`checked` 用实际核验日 YYYY-MM-DD。`title` 保留原题，`publisher` 写发布方，`designer` 仅用明确署名，`evidence` 简述页面可核对的项目、角色、日期证据和限制。`status` 为委托、官方、作者作品或经典档案。`published` 和 `event_date` 用 YYYY、YYYY-MM、YYYY-MM-DD 或空字符串。若只有年且横跨起点，保守标时段待确认。`classic_note` 写超期作品的具体保留理由。
- `region`、`event`、`style` 各为一段文字，`tags` 是字符串数组，`fit`、`quality` 默认均须整数 4–5。`series` 只填相同模板的统一标识。共用项目页面的多张独立作品都写不同 `panel` 位置。仅“疑似同版”可在目检证明确为不同设计后填 `distinct` 解释。参考图模式填 `comparison`。视觉证据写入 notes。
- `shortlist` 对合格记录排序并记录排除理由。分数由题意×6、质量×5、日期最多12、发布属性最多10、清晰度最多5、可选参考相似度最多18组成，同作者多次出现适当降权。`shortlist.json` 中 selected 为需精读的编号，excluded 为原因，missing 为缺口。增补 candidates 后再 scan。不要把未核验图列为入选。

## 编排与发布

- `display` 默认 `link`，用原作页和结构示意。若有稳定、允许公开分享的对应图地址，可将它原样填入 `image_link`，不交付临时签名链接。`layout` 是按底层到顶层排列的数组，每块为 `[左%,上%,宽%,高%,短标签,"#RRGGBB","box 或 oval 或 line 或 type"]`。前四项用 0–100 数字，不能越界。底色默认 palette 第一色。box / oval 为实心矩形或椭圆，line 为细矩形，type 为透明底文字，填空字符串可只画形。以形状和短词表达位置层级，不描摹人物或原画。例子如下。
```json
[[0,0,100,100,"","#CADFF3","box"],[10,5,80,18,"标题","#202020","type"],[35,28,30,34,"人像","#507690","oval"],[10,82,80,8,"日期  /  会场","#202020","type"]]
```
- 对有明确依据可在本次交付收录的 JPEG、PNG、WebP，选 `display` 为 `embed` 并填写 `display_basis`。HTML 原样内嵌所选文件，检查可见范围、文件内元数据与授权，必要时先选用可分享的预览版本。不要嵌入含未公开信息的原图。不能收录时回退到 link，清楚告知实际嵌图数量。两种方式均会出现在风格筛选和合集。具体分析与 `editorial.json` 格式见 [设计拆解](design.md)。
- `build` 将重新筛选，默认输出 W/result，或用 `--out` 指定空目录。数量不足时先补检，仍有缺口可加 `--shortfall "实际原因与缺口"`。零合格时不生成伪造样本。按实际情况交付检索词、渠道、问题与后续线索。若没有可用 Python，仍可按同样规则手工整理可验证的链接、结构示意和报告，明确没有做的像素检测。
- `moodboard.html` 是自包含交互页面，`collections.md` 按风格链接到该页，`analysis.md` 是全量拆解与方案。`sources.csv` 记录原作与授权边界，`keywords.csv` 是三语词表，`catalog.json` 供二次整理。交付时保持相对路径。再次生成选新目录，不覆盖既有交付。
