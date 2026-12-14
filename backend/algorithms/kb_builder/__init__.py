"""讲义构建（DOC-04 3.8，ADR-018）：章节切分、知识点构建（kb-1.0）、验证、准备步骤（prep-1.0）、示例讲义与运行时快照。

本包不依赖 Web 框架与 ORM：模型调用与代码运行由调用方以函数传入。
"""
BUILD_VERSION = 'kb-2.1'
PREP_VERSION = 'prep-1.0'
BUILDER_VERSION = f'{BUILD_VERSION}/{PREP_VERSION}'
