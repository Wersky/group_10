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
│   ├── matching/            # 成员二：映射表、指标表、相关性图
│   └── evaluation/          # 成员三：时间/类别对比图、误差分析
├── docs/
│   ├── 三人小组项目分工.md
│   └── 成员一交付说明.md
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

# 成员一：清洗 → 复现
python src/preprocess.py        # 输出 data/processed/{channels,charts}.csv
python src/reproduction.py      # 输出 results/reproduction/*.png + comparison.json

# 成员二、三的脚本就位后追加于此
```

复现作者基线（可选，用于核验）：

```bash
cd data/raw && node applications_parser.js > ../../results/reproduction/author_baseline_output.txt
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
| `seq_in_channel` | int | 频道内序号（从 1 起） |
| `chart_type` | str | line / spline / status / map / column / …；解析失败为空 |
| `field_hint` | str | 从图表 URL 的 `yaxis` 参数提取的字段名线索 |
| `chart_url` | str | 原始图表链接 |

> ⚠️ **`chart_type` 为空（1,519 张）与 `unknown`（1,139 张）含义不同**：前者是本项目未能从 URL 解析出类型，后者是作者判定的不可分类图表（自定义插件或破损）。混用会高估「未分类」比例，详见 `results/reproduction/误差与口径说明.md` §3.3。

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

## 七、复现限制

1. 全部结果基于作者静态快照，未重新爬取，频道当前状态可能与快照时不同。
2. 应用类别由作者**人工标注**，标注过程不可复现，本项目直接复用并继承其主观性。
3. 论文关于 Facebook 点赞、论坛讨论、地理位置（图 3）的结论未复现——静态数据中相关字段不完整，需额外抓取。
4. 图表类型在 `chart_type.json` 与频道链接之间按频道内序号对齐，两者数量不一致时可能错位。

---

## 八、参考

- 论文：<https://github.com/lab11/thingspeak-scraper>（数据与脚本）
- ThingSpeak 平台：<https://thingspeak.com>
- 选题指南与分工：`docs/三人小组项目分工.md`
