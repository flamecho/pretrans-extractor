# Switch：BKTR有效更新视图

BKTR保存差分及重定位关系，不是可独立读取的完整RomFS。错误提示可能还来自密钥、counter、源版本或工具支持，不能凭一句目录缓存错误断言原因。

## 视图与树表

本体与更新的虚拟视图可包含IVFC层、目录和文件表，不能只把已导出的RomFS文件目录当作完整base。一次逻辑读取可能横跨本体/更新及多个subsection，按树表边界拆分。

重定位项通常带virtual offset、physical offset和来源类型；树表范围、bucket数量、排序与虚拟终点从匹配FS头验证。base引用沿原section坐标读取，不擅自使用导出文件偏移。

## Counter与压缩

树表CTR与载荷subsection CTR分别确认。已证载荷布局在counter高半部更换generation，低半部保留完整NCA绝对块号；跨subsection必须重新初始化。不能只保留32位块号或把generation放到错误半部。

CompressionInfo与BKTR是独立层。两者并存时先合成物理视图，再按匹配IVFC数据层坐标读取压缩树与载荷。raw与LZ4 block按实际类型分派，严格使用storedBytes，不能把物理对齐填充交给解压器。

## 范围与验证

先检查更新改动的资源及加载关系，采用用户请求的有效版本；仅比较改动文件数量不能决定跳过更新。验证源身份、表范围、虚拟长度、解压长度和所需资源IVFC链。包级摘要不符但局部数据层可验证时，分别报告两种证据，不能宣称整包原始性通过。

完整容器路径见[Switch资源](switch-nca.md)，依赖见[工具获取](../dependencies.md)。
