# 检查附带工具

从仓库根目录运行，不需要游戏文件：

```text
python -B -X utf8 tools/validate_public.py
python -B -X utf8 -m unittest discover -s scripts -p "test_*.py"
python -B -X utf8 scripts/selftest.py
```

测试使用合成结构，检查来源字节、记录身份、控制码、页映射与格式拒绝路径。
需要隔离目录时可设置 `VN_TEST_TMPDIR`。测试通过只证明用例覆盖的契约，
不能证明某个游戏完整提取、原生写回兼容或运行画面正确。

工具入口及依赖见[索引](../scripts/index.md)和[获取方式](dependencies.md)。
