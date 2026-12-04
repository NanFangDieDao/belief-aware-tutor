"""算法包：研究点二定版（fieldguard，只读）、逐轮适配层（adapters）、研究点一体检与复盘（beliefscope，待实现）。

定版代码以 `from llm import chat` 调用接口客户端、以 `import units` 读取单元视图。
`setup_paths()` 把适配模块目录（shim、vendor）放到导入路径最前面，使这两个名字解析到本包内的实现。
本包不依赖 Web 框架与 ORM（DOC-03 5.1）。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHIM = os.path.join(HERE, 'shim')
VENDOR = os.path.join(HERE, 'vendor')


def setup_paths():
    for p in (VENDOR, SHIM):
        if p not in sys.path:
            sys.path.insert(0, p)


setup_paths()

# 以顶层模块名导入（与定版代码看到的是同一个模块对象），再从本包导出，供系统代码使用。
import llm as llm_shim
import llm_ref
import units

__all__ = ['llm_ref', 'llm_shim', 'setup_paths', 'units']
