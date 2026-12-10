# 字段—图表映射规则说明

> 成员二交付件。本文件对应分工文档要求的「规则说明」。
> 所有规则**预先定义**后才运行，未针对结果调参。

## 一、为什么不能直接拿到字段号

ThingSpeak 图表链接格式为 `/channels/<id>/charts/<n>?title=..&yaxis=..&type=..`，
其中：

- **没有 `field` 参数**（全量 37,989 条链接中 field 参数出现 0 次）；
- `charts/<n>` 的 n 是图表在频道内的**序号**，不是字段编号。

因此字段只能从标签文本或序号启发式推断。本模块实测了两者的可靠性：

| 线索 | 覆盖率 | 说明 |
|---|---|---|
| `title` 参数 | 8,234 / 37,989 = 21.7% | 人类可读标签，多语言 |
| `yaxis` 参数 | 3,815 / 37,989 = 10.0% | 同上 |
| 序号 == 字段号 | 实测 **92.6%**（2,415/2,609） | 较可靠，但仍有 7.4% 反例，仅作弱证据 |

序号假设的验证方法：在标签能精确匹配字段名的样本上，比较 `charts/<n>` 的 n 与该字段在
`field_names` 中的位置，一致率 92.6%。这说明序号是**强线索但非可靠依据**——
仍不足以作为「可确认」映射，只能用于域内消歧或作为无标签图表的下界估计。

## 二、四级判定规则（按优先级依次尝试）

| 级别 | 规则 | 置信度 | 是否计入覆盖率 |
|---|---|---|---|
| `confirmed_literal` | **R1**：标签归一化后与某字段名完全相同 | 高 | 是 |
| `confirmed_semantic` | **R2**：标签与字段名同属一个语义域，且该域内字段唯一 | 中 | 是 |
| `heuristic_index` | **R3**：域内多候选时序号命中其一；**R4**：无标签时按序号推测 | 弱 | **否** |
| `unresolved` | 无标签、无可用域、域内严重歧义 | — | 否 |

**归一化**：URL 解码 → 转小写 → 仅保留字母、数字、汉字。
（`%20` 空格、`+` 加号、`%25` 百分号等一律去除）

## 三、语义域定义

只对「含义明确」的量建域，含义不明的**不建域**（宁可判为无法判断，也不猜）：

| 语义域 | 关键词（部分） |
|---|---|
| `temperature` | temp、temperature、therm、thermo、teplota、temperatur、temperatuur、température … |
| `humidity` | humi、humidity、humid、relhum、relhumidity、rh、vochtigheid、vlhkost … |
| `light` | light、lux、lumen、brightness、illumin、cds、ldr、licht … |
| `pressure` | press、pressure、baro、hpa、mbar、pascal、气压 |
| `power_energy` | power、energy、watt、kwh、volt、voltage、amp、current … |
| `air_quality` | co2、ppm、aqi、pm25、pm10、pm2、dust、smoke … |
| `soil` | soil、moisture、土、墒 |
| `water_level` | waterlevel、level、depth、distance、waterlevel、水位、液位 |
| `location` | lat、lon、gps、location、position、坐标、位置 |
| `discrete_state` | status、state、switch、door、motion、presence、alarm、relay … |

多语言覆盖：英文、荷兰语、捷克语、法语、德语、西班牙语、中文的常见写法。
匹配方式为子串匹配且长词优先（避免 `rh` 命中 `threshold` 这类误判）。

## 四、已知局限

1. **`field_names` 是压缩存储的**：成员一的 `channels.csv` 只保留了非空字段的名字，
   按顺序压缩，**丢失了原始 fieldN 编号**。因此 `fields.csv` 的 `field_id` 是压缩后的序号，
   与 ThingSpeak 页面上显示的 field 编号可能不一致。这会影响 R3/R4 的序号启发式。
2. **可确认覆盖率是保守下界**：无法解析的图表不等于「没有可视化该字段」，只是本文无法确认。
3. **语义域匹配不能区分同域多字段**（如 `outsidetemp` / `insidetemp` 同属 temperature），
   这类情况一律降级为弱证据或无法判断。
4. **标签语言无法可靠识别**，语义域规则依赖人工列举的多语言关键词，覆盖率受限于此。

## 五、人工核验

抽样核验记录见 `results/matching/manual_check.csv`，核验方法为逐条阅读
「图表标签 + 频道全部字段名」，判断映射是否合理。
