# Switch：容器、资源版本与程序段

## 有效来源

按PFS0/HFS0、CNMT、NCA类型与实际加载关系确认本体、更新和DLC。卡带的update分区可为系统更新；DLC也可能只有解锁标志，正文在本体或更新，不能由包大小或文本差集推定缺失。

大型源按需seek/解密，不为文本复制整个媒体镜像。密钥和授权材料仅由用户合法提供，不记入报告、日志或公共代码。不同工具对titlekey明文/密文接口约定须单独核对；显式配置是否生效与默认配置警告分开判断。

## 包层与RomFS

PFS0的匹配entry为24字节：`offset:u64,size:u64,nameOffset:u32,reserved:u32`，字符串表位于头及全部entry后，数据基址再加字符串表长。HFS0常见entry为64字节，offset相对其数据区。先验证目录及范围，不因工具识别失败跳过校验。

RomFS内联名称按四字节对齐，常见`dirAdvance=0x18+align4(nameBytes)`、`fileAdvance=0x20+align4(nameBytes)`。元数据可在数据层尾部，截断dump可能连名称都无法列出；核对声明NCA长度、实际源长度与目录范围。

损坏或缺失外层头时，只有实际头解密、段范围和独立结构共同支持，才能恢复成员边界；魔数扫描只是候选，不能把偶然签名当完整包。

## FS与更新

标准key-area与Rights-ID方式分别处理，段号不自动等于key-area槽。按实际FS头的counter、段绝对偏移及加密类型读取；NCA头XTS与section CTR不能混用坐标。

BKTR、压缩、稀疏和IVFC是不同层，详见[BKTR](switch-bktr.md)。已证IVFC的level_count含master层时，不能额外读出不存在的level；包级摘要与具体数据层校验分别报告。

ExeFS的已证双层HierarchicalSha256头在`+0x30/+0x40`保存层区间，后者为PFS0范围；当前FS布局仍须核对。原始加密、压缩、可执行映射和可部署容器分别保留，不把分析ELF直接装入原生槽。

## NSO与原生调用

NSO0头提供text/ro/data的fileOffset、memoryOffset、解压大小、压缩长度、flags及摘要。按段标记选择LZ4或已证其他压缩器，读取压缩长度并核对摘要，再以memoryOffset落位、保留空洞。

ARM64资源引用可由ADRP与ADD组合恢复，但紧邻加载函数的调用只提供handler候选；核对参数与被调实现后再解释压缩或显示。IL2CPP元数据必须与实际NSO及CodeGenModule匹配，见[Unity](../engines/unity.md)。

## 故障定位

Invalid header、CTR错误、RomFS cache/hash失败、全零成员或空输出分别检查输入范围、配置、版本、counter、更新base及工具支持。退出0或局部明文不是完整性证明；记录失败资源和影响，不靠替换源或轮换所有路径掩盖未知原因。
