# 提取辅助工具

通常让 AI 按任务选用工具即可。直接运行时，从本技能根目录调用；需要参数的工具可先阅读文件头或运行其 `--help`。下面的实现只负责各自明确的格式，识别命中或成功读出字符串都不能单独证明已经提取完整剧情。

## 从哪里开始

| 任务 | 工具 | 说明 |
|---|---|---|
| 识别主要资源 | [identify.py](identify.py) | 给出签名与位置，结果是待核对的格式候选 |
| 查看局部二进制证据 | [probe.py](probe.py) | 限量输出魔数、字符串、整数、十六进制与熵；不把熵当作加密证明 |
| 保留可继续汉化的结构 | [extraction_records.py](extraction_records.py) | 核对来源字节、记录定位、姓名宏、控制码、分支和点击/页标识；阅读文本单独导出 |
| 检查阅读用原文 | [check_text.py](check_text.py) | 检查阅读导出的编码、字符台账、版式声明和显式页映射；不用于判定补丁记录中的宏是否应该删除 |
| 核对指定报告和文本 | [wrapup.py](wrapup.py) | 只检查明确传入的文件，不自动重提、修改技能、写入记忆或清理目录 |

```text
python scripts/identify.py source_resource
python scripts/extraction_records.py records.json --source-root unpacked --reading reading.txt
python scripts/extraction_records.py translated_records.json --compare-native records.json
python scripts/wrapup.py --report report.md --text reading.txt
```

`records.json` 必须由已经确认格式的适配器产生。阅读导出可显示默认姓名、合并显示软换行；后续制作补丁仍须使用保留原始身份与控制结构的记录，不能只拿阅读 TXT 写回游戏。`--compare-native` 对比原生字段、记录顺序、宏/控制码、分支及页界，只允许 `text` 和 `display_text` 的变化。

## 容器和结构读取

| 工具 | 支持条件与边界 |
|---|---|
| [iso9660.py](iso9660.py) | 2048 字节扇区、主卷描述符；核对大小端镜像。拒绝多段、交错文件，不处理 Joliet、UDF 或 CUE |
| [raw_cd.py](raw_cd.py) | 2352 字节 MODE1 / MODE2 Form1 数据扇区；拒绝音轨、Form2 和残缺扇区 |
| [pfs0.py](pfs0.py) | PFS0/HFS0 成员表和精确名字导出；不解密，不声称验证 HFS0 内部哈希 |
| [nsac.py](nsac.py) | v2、0x26 条目表及镜像名字表；拒绝尺寸或镜像不符 |
| [libp_malievita.py](libp_malievita.py) | 明文 LIBP 的 20 字节名字、两张表及 1024 字节单位；不适用于任意加密 Malie |
| [noa_unpack.py](noa_unpack.py) | 未压缩 Entis/ERISA NOA 的 DirEntryA/DirEntry6 变体 |
| [hws_dpmx.py](hws_dpmx.py) | DPMX 32 字节条目和相对数据起点；忽略项不能当作覆盖已经闭合 |
| [air_kvs_dat.py](air_kvs_dat.py) | 简化 AIR KVS/DAT raw-deflate；报告解压/原样数量，原样回退需要核对 |
| [pack_cmp.py](pack_cmp.py) | VividColor PACK 尾索引、UTF-16 名字和对应 LZSS 变体；XML 阅读视图仍需证明显示规则 |
| [evb_rpgmaker_unpack.py](evb_rpgmaker_unpack.py) | 已确认的未压缩 EVB 常规文件记录，只读出 JSON/JS，不运行程序 |
| [hunex_hlzs.py](hunex_hlzs.py) | 0x20 头、4096 字节字典、LSB flags 的 HLZS 变体；严格核对尺寸与消费量 |
| [rxdata_scripts_dump.py](rxdata_scripts_dump.py) | 通过另行安装的 rubymarshal 读取 Scripts.rxdata，再解压 Ruby 脚本；不执行 Ruby |

## 脚本与显示信息

| 工具 | 支持条件与边界 |
|---|---|
| [air_abc.py](air_abc.py) / [air_body2.py](air_body2.py) | SWF/ABC 常量池、方法体与局部反汇编；候选方法头需要结构核对，不执行 ActionScript |
| [ns_extract.py](ns_extract.py) | NScripter 明文/XOR84 阅读视图，显式 click/page/dual 与姓名策略；须保留独立的原生记录和分支依据 |
| [_lib/kag_lexer.py](_lib/kag_lexer.py) | KAG UTF-8 文本/标签与来源行列；不执行脚本，当前检查视图不展开宏体 |
| [_lib/lua52.py](_lib/lua52.py) | 固定小端 Lua 5.2 块头与完整原型闭合；其他字长、版本或数字表示拒绝 |
| [_lib/lua_literal.py](_lib/lua_literal.py) | 非执行的 Lua 字面量赋值与表；保留数组顺序，拒绝函数调用和重复键 |
| [_lib/csr.py](_lib/csr.py) | CSR1.00；调用方提供已经证明的命令宽度/字符串操作码，不含角色名表 |
| [_lib/kuv_tables.py](_lib/kuv_tables.py) | C0DEABC1/KUV 压栈调用及窄 RSON 表结构，不含游戏默认名和清洗逻辑 |
| [_lib/system_nnn.py](_lib/system_nnn.py) | SPTHEADER0 / XOR-FF / 字地址命令与串表；显示命令需对实际构建确认 |
| [_lib/gss_scr3.py](_lib/gss_scr3.py) | SCR3 六字节命令头和类型化参数；必须检查返回的错误位置 |
| [_lib/lsdarc_index.py](_lib/lsdarc_index.py) | LSDARC V.100 索引；压缩算法另行取得，不附带第三方实现 |
| [_lib/bezel_voltage.py](_lib/bezel_voltage.py) | SCNE/ASST0、BIN_、索引 scb_；Zstandard 另装，语义仍由原生显示调用确认 |
| [_lib/sgb.py](_lib/sgb.py) | SGBDAT v1/YUKAR v9 类型化事件；事件尾及资源版本为显式参数 |
| [_lib/tkl_type2.py](_lib/tkl_type2.py) | 已确认 TKL type2 字典树压缩变体，检查输入闭合与输出长度 |
| [npa_nrbf.py](npa_nrbf.py) | 非执行的 NRBF 检查器；旧解析器可能返回部分视图，需要另证完整消费，不附带 GARbro 数据库 |

## 阅读视图诊断与测试

[scan_jp.py](scan_jp.py)、[scanjp.py](scanjp.py)、[dup_probe.py](dup_probe.py) 和 [struct_probe.py](struct_probe.py) 仅用于定位候选，不能据此删句、去重或改变页界。

```text
python -B -X utf8 -m unittest discover -s scripts -p "test_*.py"
python -B -X utf8 scripts/selftest.py
```

测试使用合成结构，不会启动游戏。`test_workflow.py` 和新结构测试可通过 `VN_TEST_TMPDIR` 指定隔离目录。阅读品检的字符台账需要先结合原文核对；不能把新生成的台账当作字符正确的证明。

第三方工具不附带；范围与来源说明见 [provenance.md](provenance.md)。
