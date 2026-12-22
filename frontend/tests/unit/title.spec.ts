import { describe, expect, it } from 'vitest'
import { numbered } from '@/utils/title'

describe('numbered（R17-03）', () => {
  it('标题自带编号', () => {
    for (const t of ['1 创建字符串', '第 1 章 字典', '第一章 绪论', '2.3 切片', '0.1.2 Python 的特点', '3、循环', '（二）函数', '一、概述', 'Ⅱ. 进阶', '12) 习题'])
      expect(numbered(t), t).toBe(true)
  })
  it('标题不带编号', () => {
    for (const t of ['创建字符串', 'Python 3 的新特性', '函数的默认参数', '', null, '2048 游戏', '第一印象'])
      expect(numbered(t), String(t)).toBe(false)
  })
})
