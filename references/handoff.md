# 提取到汉化补丁的交接契约

阅读文本是派生视图；补丁编辑基于原生记录。交接至少绑定以下信息，已有解析器可使用等价字段，不要求为了字段名重写成熟实现。

| 信息 | 要求 |
|---|---|
| 来源身份 | 原始文件/成员、版本、摘要及已证有效加载关系；共享报告可用相对路径 |
| 稳定选择器 | 成员+记录偏移/对象ID+字段路径+出现序号，不能只用TXT行号或可能重复的消息ID |
| 原始身份 | 字节范围及摘要或可靠原始字段；不能用decode后重编码冒充源字节 |
| 类型 | 正文、选项、名札、系统、资源键、控制、空项、未决等 |
| 文本与控制 | 原生文本、按顺序的控制/宏、编码、长度、分支/语音/资源引用 |
| 显示关系 | 窗口、提交、追加、软换行、等待、清屏、页界与条件；证据和未知值分开 |
| 派生关系 | 阅读冠名、默认名展开、注音处理、页合并等变换及关联记录 |
| 覆盖 | 收录、排除及未决源选择器、理由与影响范围 |

## 顺序

1. 解析时保留原始字段和结构；对未知内容保留来源及失败类型。
2. 在派生视图恢复姓名、点击及阅读行，不覆盖原记录。
3. 翻译匹配按稳定选择器关联原生字段，原文归一化只用于候选，保留原始文字及上下文。
4. 译文定稿后再安排软换行；原生宏、分支、语音和真实页界不被TXT整理移动。
5. 写回前验证选择器仍指向相同版本及字段；生成封包后重新解析并对比控制/宏/边界。

## 三个常见误用

- 默认名展开只方便阅读/测量，不能写死玩家可改名的槽。
- 同页整页合并行是检索辅助，不能连同原段再次回填，造成重复文字。
- 显示文案也可能供跳转或存档查找；选项标签、目标、存储值须沿消费者分离，不能全局替换。

需要直接检查菜单和系统时使用补丁准备范围，不能被阅读模式的UI排除项截断。无需翻译时交付提取结果即可，不因存在交接指南自动扩展为补丁任务。

## 随附工具的交接格式

[extraction_records.py](../scripts/extraction_records.py)验证`pretrans-extraction/1`顶层对象。必需字段为`schema`、`source_sha256`、`parser_id`、`scope`、`source_members`和`records`；`source_members`以相对成员路径为键，值包含`bytes/sha256`。顶层`source_sha256`是适配器对外部源文件或资源集合身份的声明，工具只检查其格式，不定义或重新计算资源集合的摘要算法；集合组成及其摘要计算方法须由适配器记录。`scope`是非空类型数组，允许`dialogue/narration/choice/name/glossary/ui/control`，不是自由格式范围描述。

每个record包含`id/source_member/offset/end/raw_sha256/kind/raw_text/text/tokens/controls/branches/page_id/click_id`。`tokens`是有序`{kind:text|macro|control,value}`数组；不适用的page/click字段为null。`display_text`只供阅读投影，`raw_bytes_hex`可用于明确原始片段；额外原生identity字段允许保留。`id`必须唯一；`source_member/offset/end/field_path/occurrence`也必须唯一，不能仅换一个id重复收录同一源字段。可选`field_path`默认为空字符串，`occurrence`默认为0；只有确有不同字段或不同原生出现位置时才区分它们。

需要“点击段行＋整页合并行”时，在顶层另加有序`reading_rows`，保留原生`records`不重复。每行包含唯一`id`、`kind`、`text`和按原生顺序的`record_ids`：

- `segment`：同一明确page和click内的阅读行；
- `page`：同一page的派生合并行，另有`segment_ids`引用前面至少两条不同click的segment，展开后的record顺序必须一致；
- `standalone`：单个选项、名札或其他独立可见记录的阅读行。

例如先给两次点击分别声明`segment-a/segment-b`，再给合并行声明`segment_ids:["segment-a","segment-b"]`；合并行的`record_ids`为两段来源的顺序展开。所有可见记录必须被映射覆盖，control-only记录不得成为阅读正文。`text`须由已验证的适配器提供单行投影，工具不会凭字数推断页界、展开姓名或判断合并语义。省略`reading_rows`时仍可导出每个record已有的单行`display_text/text`，但不会自动产生整页合并行。

`--source-root`实际重新检查的是原成员的长度/SHA256及记录区间的SHA256，不会重新核算顶层源集合身份；`--reading`只导出显式阅读视图，不产生写回数据，也不推断页界。schema验证不能代替对适配器的显示语义、控制分类和完整性验证。

[格式样例](../templates/extraction-record.json)使用合成的ASCII `SAMPLE`，仅说明字段；实际项目必须用真实成员、源摘要、范围及解析版本替换，不将样例当作提取结果。

`--compare-native`对照修改前后交接记录，只允许record内的`text/display_text`及顶层派生`reading_rows`变化；原生identity、额外字段、原始文本/字节、控制、宏、分支与页/点击字段必须一致。`controls`摘要须与token流中的control值按序一致。该检查只证明交接记录的受限变化，最终游戏资源仍需独立回读。阅读导出和解包器拒绝覆盖既有文件；重复运行时使用新的输出路径或由使用者核实旧产物后另行清理。

## 仅改软换行时的额外检查

`--compare-native` 允许修改译文和阅读投影，只核对原生身份与结构；它不证明译文正文没有变化。
只调整软换行时，还须按已经确认的软换行标记比较修改前后的扁平正文，
普通空格、姓名宏、控制码、分支及真实翻页不能随意删除。
同时冻结`reading_rows`的行身份、kind、来源record_ids、segment_ids及顺序；
这些派生映射在`--compare-native`中允许变化，不能把该选项当作排版专项验证。
完整阅读输出可以另外保存有来源映射的派生行，不得把整页合并行伪装成新增原生记录回写。
