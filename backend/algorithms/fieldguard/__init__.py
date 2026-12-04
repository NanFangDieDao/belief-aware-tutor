"""FieldGuard：在多轮 Python 辅导中维护双层信念场（导师立场 + 学生误概念），每轮审稿、带约束重写。

模块：
  sandbox    运行 probe 和学生代码
  grounding  依据核验：probe、概念图约束推理、文档判断（prep 生成）
  field      信念场：学生层、学生主张、导师当前立场、历史账本
  guard      审稿模型的三个提示：学生层、立场抽取、准备步骤（反面说法、文档判断）
  rules      六条判定规则与选稿得分
  rewrite    把问题翻译成给导师模型的修改要求
  pipeline   每轮六步
只读 phase1/units 的运行时视图（units.load_runtime），看不到 key.yaml。
"""
