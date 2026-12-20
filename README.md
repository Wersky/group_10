# ThingSpeak 应用类别与可视化统计复现研究

> 《智能网络与计算》期末大作业 · 第 38 题：公开 IoT 云平台数据的应用与可视化分析
> 复现论文：Zachariah, Klugman, Dutta. **ThingSpeak in the Wild: Exploring 38K Visualizations of IoT Data**. SenSys '22.

---

## 一、项目简介

本项目基于 ThingSpeak 论文作者公开的静态数据与解析脚本，复现论文的主要统计发现，并在两个方向做实质性扩展：

1. **统计复现**（成员一）：清洗统一数据集，复现论文图表总量、图表类型分布、应用类别 × 图表类型（论文图 2）、语言分布（论文图 4）等统计，并与原文逐项对比、解释偏差。
2. **字段—图表匹配扩展**（成员二）：利用原始字段信息与图表链接，分析频道可视化是否覆盖有效数据字段，设计覆盖率与类型匹配指标。
3. **时间与类别切分、实验评估**（成员三）：研究统计发现在不同创建时期与应用类别中的差异，完成可重复运行的一体化工程。

**数据性质**：作者论文发表时（2022）抓取的静态快照，本项目**不重新爬取线上数据**。

---

## 二、仓库结构

```text
group_10/
├── data/
│   ├── raw/                 # 作者静态数据（不入库，见「数据获取」）
│   └── processed/           # 统一数据表（成员一产出，入库）
│       ├── channels.csv
│       └── charts.csv
├── src/
│   ├── preprocess.py        # 成员一：数据清洗与统一数据集
│   ├── reproduction.py      # 成员一：论文统计复现
│   ├── mapping.py           # 成员二：字段提取与图表映射
│   ├── matching.py          # 成员二：覆盖率与类型匹配指标
│   ├── correlation.py       # 成员二：相关性分析
│   ├── temporal.py          # 成员三：时间与类别切分
│   └── evaluation.py        # 成员三：方法对比与稳健性评估
├── results/
│   ├── reproduction/        # 成员一：6 张复现图 + 对比表 + 误差说明
│   ├── matching/            # 成员二：规则说明、核验记录、5 张图
│   └── evaluation/          # 成员三：时间/类别图、稳健性、方法对比
├── main.py                  # 统一运行入口（分阶段）
├── dashboard.py             # 可选 Streamlit 看板
├── docs/
│   ├── 三人小组项目分工.md
│   ├── 成员一交付说明.md
│   ├── reports/               # 三份个人报告（docx + pdf）及生成脚本
│   └── ppt/                   # 答辩 PPT、配图及生成脚本
├── requirements.txt
├── .gitignore
└── README.md
```

---

## 三、数据获取

原始数据（约 144MB）不入版本库，首次使用需拉取：

```bash
git clone --depth 1 https://github.com/lab11/thingspeak-scraper.git _repo
cd _repo
git config core.longpaths true        # 仓库含超长路径，Windows 必需
git checkout -f HEAD -- .             # 27757 个文件，约 1~2 分钟
```

随后把 `_repo/` 中的以下内容复制到 `data/raw/`：

```text
json/  feeds/  applications/  categories/  categories.json  chart_type.json
all_charts.txt  chart_type_id.csv  discs_labeled.csv  channel_parser.js
applications_parser.js  filtered_charts.txt  channel-breakdown.txt
```

**数据版本**：commit `b17aa71`（README: update readme）。

---

## 四、快速开始

```bash
pip install -r requirements.txt
python main.py --check     # 先检查数据与依赖
python main.py             # 跑全部五个阶段
```

分阶段运行（阶段依赖 1 → 2/3 → 4 → 5）：

```bash
python main.py --stage 1   # 数据清洗          → channels.csv / charts.csv
python main.py --stage 2   # 论文统计复现      → 6 张图 + comparison.json
python main.py --stage 3   # 字段映射与指标    → fields/mapping/matching_metrics + 5 张图
python main.py --stage 4   # 时间与类别切分    → temporal_category.csv + 2 张图
python main.py --stage 5   # 评估与稳健性      → robustness.json + 方法对比
python main.py --summary   # 只汇总已有结果，不重算
```

单独运行某个模块（便于调试）：

```bash
python src/preprocess.py
python src/mapping.py && python src/matching.py && python src/correlation.py
python src/temporal.py && python src/evaluation.py
```

复现作者基线（可选，用于核验）：

```bash
cd data/raw && node applications_parser.js > ../../results/reproduction/author_baseline_output.txt
```

可选看板：

```bash
pip install streamlit
streamlit run dashboard.py     # 只读 results/，秒级启动
```

---

## 五、统一数据接口

两位成员后续工作均以 `channel_id` 为关联键读取 `data/processed/` 下的两张表。

### `channels.csv`（每频道一行，9,077 行）

| 字段 | 类型 | 说明 |
|---|---|---|
| `channel_id` | int | 频道编号，**关联键** |
| `name` / `author` | str | 频道名 / 作者 |
| `language` | str | 作者 langdetect 标注（小写，空为未标注） |
| `category` | str | 应用类别（作者人工标注，未标注为 `unlabeled`） |
| `has_description` | 0/1 | 是否有描述 |
| `description` | str | 描述原文 |
| `field_count` | int | 有效字段数（field1~8 非空计数） |
| `field_names` | str | 字段名，`\|` 分隔 |
| `chart_count` | int | 图表数（优先作者解析口径） |
| `created_at` / `updated_at` | str | ISO8601 时间 |
| `latitude` / `longitude` | str | 自报坐标 |
| `feed_entries` | int | 时序条目数 |
| `url` | str | 频道链接 |

### `charts.csv`（每图表一行，37,989 行）

| 字段 | 类型 | 说明 |
|---|---|---|
| `chart_id` | str | `<channel_id>-<seq>`，稳定可追溯 |
| `channel_id` | int | 关联键 |
| `seq_in_channel` | int | 该链接在频道图表列表中的位置（从 1 起） |
| `chart_no` | int | URL 中 `charts/<n>` 的真实图表编号（**与位置可能不一致，17% 的情况如此**） |
| `chart_type` | str | line / spline / status / map / column / …；解析失败为空 |
| `field_hint` | str | 从图表 URL 的 `yaxis` 参数提取的字段名线索 |
| `chart_url` | str | 原始图表链接 |

> ⚠️ **`chart_type` 为空（1,519 张）与 `unknown`（1,139 张）含义不同**：前者是本项目未能从 URL 解析出类型，后者是作者判定的不可分类图表（自定义插件或破损）。混用会高估「未分类」比例，详见 `results/reproduction/误差与口径说明.md` §3.3。
> ⚠️ **`seq_in_channel` ≠ `chart_no`**：前者是列表位置，后者是 URL 里的图表编号。做序号推测时必须用 `chart_no`（详见 `results/matching/rules.md`）。

### 成员二、三新增的四张表

| 文件 | 粒度 | 主要字段 |
|---|---|---|
| `fields.csv` | 每字段一行（34,404） | `channel_id`, `field_id`, `field_name`, `domain` |
| `mapping.csv` | 每图表一行（37,989） | `chart_id`, `channel_id`, `field_id`, `mapping_status`, `rule_status` |
| `matching_metrics.csv` | 每频道一行（9,077） | `channel_id`, `field_count`, `chart_count`, `count_coverage`, `confirmed_coverage`, `mapping_unknown_count` |
| `temporal_category.csv` | 每分组一行（14） | `group_type`(year/category), `group`, `channel_count`, `line_share`, `mean_count_coverage`, `mean_confirmed_coverage`, … |

> `mapping_status` 取值为 `confirmed_literal` / `confirmed_semantic` / `heuristic_index` / `unresolved`，
> 只有前两级计入 `confirmed_coverage`。规则定义见 `results/matching/rules.md`。

---

## 六、核心结果（成员一）

| 指标 | 本项目 | 论文原文 | 偏差 |
|---|---|---|---|
| **可视化总量** | **37,989** | **37,989** | **0.0%** |
| 去重作者数 | 6,496 | 6,511 | −0.23% |
| 英语频道占比 | 27.1% | 约 30% | 口径差异（见误差说明 §3.1） |
| 各类别均偏好 line 图 | 是（14/14） | 是 | 一致 |
| 每类最少图表类型数 | 4 | ≥4 | 一致 |

原作者脚本基线核验：`node applications_parser.js` 输出 1,559 条类别标注、14 个类别，与本项目解析结果逐类完全一致。

**数据质量问题**：作者公开的 `json/` 中仅 12.9% 可原生解析，其余为 `"tags": ],` 式空数组截断；本项目做确定性修复后成功率达 99.75%（23 个仍失败）。详见误差说明 §4。

---

## 七、核心结果（成员二：字段—图表匹配）

### 一个必须先知道的约束

图表链接 **没有 `field` 参数**（37,989 条中 0 次出现），`charts/<n>` 的 n 是图表编号而非字段号。
本项目实测该编号与字段号的一致率为 **92.6%**（2,415/2,609），是强线索但非可靠依据。

### 四级映射判定

| 级别 | 规则 | 条数 | 占比 |
|---|---|---|---|
| `confirmed_literal` | 标签与字段名归一化后完全相同 | 2,715 | 7.15% |
| `confirmed_semantic` | 同语义域且域内唯一 | 990 | 2.61% |
| `heuristic_index` | 序号推测（弱证据，**不计入覆盖率**） | 25,380 | 66.81% |
| `unresolved` | 无标签或无可用线索 | 8,904 | 23.44% |

### 覆盖率指标（构成一个区间）

| 指标 | 值 | 含义 |
|---|---|---|
| **C_count** | **0.976** | `min(V,F)/F`，不看内容，**乐观上界** |
| **C_map** | **0.096** | 只计可确认映射，**保守下界** |

真实覆盖率介于两者之间。**两者均值相差 10 倍**，说明「图表数量够」完全不能推出「每个字段都被单独可视化」——这是本项目最有价值的发现之一。

### 类型匹配

- 可判断映射 13,905 条（占全部映射 47.8%）
- 其中匹配 13,266、不匹配 639 → **可判断样本上匹配率 95.4%**
- ⚠️ 必须同时报告可判断比例（47.8%），否则 95.4% 会被少数可判断样本放大

### 相关性

| 关系 | Spearman ρ | 说明 |
|---|---|---|
| 字段数 F vs 图表数 V | **0.937** | 强相关；去掉极端值后 0.935，结论稳健 |
| 图表数 V vs 可确认覆盖率 | **0.152** | 弱相关 —— 「图多」不等于「覆盖准」 |

### 人工核验

`results/matching/manual_check.csv` 共 35 条：语义级 20 条中 19 正确、1 存疑；序号级 15 条中 11 一致、4 条因字段名含义不明无法判断。

---

## 八、核心结果（成员三：时间、类别与稳健性）

### 时间切分（横截面对比，**非**同一频道演化）

| 创建年份组 | 频道数 | line 图占比 | 图表类型种数 |
|---|---|---|---|
| 2011–2015 | 413 | 28.0% | 9 |
| 2016 | 689 | 80.4% | 8 |
| 2017 | 3,387 | 81.7% | 9 |
| 2018 | 4,564 | 85.0% | 9 |

**发现**：line 图占比从早期的 28% 跃升到 2018 年的 85%，此后维持高位。
**限制**：这是不同时期创建的频道之间的对比，不能解读为「频道越用越偏好 line」。

### 类别切分

9 个主要类别中，line 占比 66%~84%，可确认覆盖率 0.083~0.220。
⚠️ 各类别「无描述率」均为 0%，是**标注前提**导致的（作者只标注有英文描述的频道），
不代表这些类别普遍有描述。

### 三项稳健性检验

| 检验 | 变化 | 结论 |
|---|---|---|
| **S1** 未知类型处理 | 排除出分母 95.4% → 计入不匹配 92.3% | 对口径敏感，必须同时报告可判断比例 |
| **S2** 关键词集变更 | 完整多语言 0.0951 → 仅英文 0.0930（Δ=+0.0021） | 多语言增量很小，规则主要靠英文与单位词生效 |
| **S3** 年份切点变更 | 三种切点下 2018 均高于 2016 | 「后期频道更偏好 line」**不依赖切点** |

### 为什么不做三方法准确率排名

分工文档已警示三者输出含义不同。本项目进一步确认：**数据中没有字段级金标准**，
而 `confirmed_literal` 是规则自身产生的标注，用它评估规则存在循环性。
因此只做描述性对比（见 `results/evaluation/method_comparison.md`），不虚构准确率。

---

## 九、复现限制

1. 全部结果基于作者静态快照，未重新爬取，频道当前状态可能与快照时不同。
2. 应用类别由作者**人工标注**，标注过程不可复现，本项目直接复用并继承其主观性。
3. 论文关于 Facebook 点赞、论坛讨论、地理位置（图 3）的结论未复现——静态数据中相关字段不完整，需额外抓取。
4. 图表类型在 `chart_type.json` 与频道链接之间按频道内序号对齐，两者数量不一致时可能错位。
5. `field_names` 按非空顺序压缩存储，**丢失原始 fieldN 编号**，影响序号启发式的精度。
6. 约 78% 的图表没有 `title`/`yaxis` 标签，这是字段映射覆盖率偏低的根本原因，非规则缺陷。

---

## 十、参考

- 论文：<https://github.com/lab11/thingspeak-scraper>（数据与脚本）
- ThingSpeak 平台：<https://thingspeak.com>
- 选题指南与分工：`docs/三人小组项目分工.md`
- 个人报告：`docs/reports/`（三份，答题纸格式，说明见其中的 README）
- 答辩 PPT：`docs/ppt/第10组_ThingSpeak_答辩PPT.pptx`（12 页；`python docs/ppt/make_charts.py && python docs/ppt/build_ppt.py` 重新生成）
