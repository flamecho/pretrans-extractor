# 工具与依赖获取

只安装当前格式需要的依赖，记录实际版本。仓库不附带第三方工具、包源码、字体、游戏数据、固件、密钥或账户凭据。

## Python与可选包

使用 [Python 3.11+](https://www.python.org/downloads/)。文本、结构化记录和ZIP基础检查主要使用标准库；其他功能按入口的参数及导入要求选择。

| 需要 | 官方来源 |
|---|---|
| 图像与字形检查 | [Pillow](https://pypi.org/project/Pillow/)、[fontTools](https://pypi.org/project/fonttools/)、[NumPy](https://pypi.org/project/numpy/) |
| Unity资源 | [UnityPy](https://github.com/K0lb3/UnityPy)、[texture2ddecoder](https://pypi.org/project/texture2ddecoder/) |
| 原生反汇编与ELF结构 | [Capstone](https://www.capstone-engine.org/)、[pyelftools](https://github.com/eliben/pyelftools) |
| 加密原语（仅在合法提供输入参数时） | [PyCryptodome](https://www.pycryptodome.org/) |
| Ruby Marshal数据（可选） | [rubymarshal](https://pypi.org/project/rubymarshal/) |
| 常见压缩 | [lz4](https://pypi.org/project/lz4/)、[zstandard](https://pypi.org/project/zstandard/) |
| 独立ISO检查 | [pycdlib](https://pypi.org/project/pycdlib/) |

可用独立虚拟环境，例如`python -m venv .venv`，再使用该环境的Python按需执行`python -m pip install 包名`。不要把安装出的依赖目录复制进公开仓库。

## 原生工具

| 用途 | 获取方式 |
|---|---|
| 归档/安装包检查 | [7-Zip](https://www.7-zip.org/)、[QuickBMS](https://aluigi.altervista.org/quickbms.htm)，格式脚本从对应作者取得 |
| 原生程序分析 | [Ghidra](https://github.com/NationalSecurityAgency/ghidra/releases)、[rizin](https://github.com/rizinorg/rizin/releases) |
| 托管程序集 | [ILSpy](https://github.com/icsharpcode/ILSpy/releases)、[dnSpyEx](https://github.com/dnSpyEx/dnSpy/releases) |
| PSB资源 | [FreeMote](https://github.com/UlyssesWu/FreeMote/releases) |
| CHD及光盘镜像 | [MAME/chdman](https://www.mamedev.org/)、[pycdlib](https://pypi.org/project/pycdlib/) |
| 特殊视觉小说资源参考 | [GARbro](https://github.com/morkt/GARbro)，确认实现完整度与许可，不直接移植来源不明代码 |
| 可选JS解析工具运行环境 | [Node.js](https://nodejs.org/)，对应包从作者的官方仓库或npm页面获取 |
| 可选发布前敏感信息检查 | [Gitleaks](https://github.com/gitleaks/gitleaks/releases) |

主机加密资源需要另行合法提供可用材料及适配工具。平台工具按其作者发布渠道获取，任何解密成功都仍须校验版本、结构和范围；不在技能中存放密钥或个别游戏解密常量。平台及引擎细节从[索引](engines/index.md)按需阅读。

随附读取器的已审来源、未随附实现及获取方式见[工具来源](../scripts/provenance.md)。如CPK、完整AdvHD、LiveMaker、RealLive或WOLF需要外部实现，先按该说明取得适配工具，不从历史私有缓存复制。
