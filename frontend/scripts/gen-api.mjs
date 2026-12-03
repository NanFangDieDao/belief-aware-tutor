// 由后端 OpenAPI 描述生成 TypeScript 类型（DOC-04 6.2）：调用后端导出描述，再用 openapi-typescript 生成 src/api/schema.d.ts
import { execFileSync } from 'node:child_process'
import { writeFileSync } from 'node:fs'
import openapiTS, { astToString } from 'openapi-typescript'

const py = process.env.PYTHON || 'python3'
const json = execFileSync(py, ['-c', 'import json; from app.main import create_app; from app.core.settings import Settings; ' +
  'import tempfile; d=tempfile.mkdtemp(); ' +
  'print(json.dumps(create_app(Settings(data_dir=d, log_dir="-")).openapi(), ensure_ascii=False))'],
  { cwd: new URL('../../backend/', import.meta.url), encoding: 'utf-8', maxBuffer: 32 << 20 })
const ast = await openapiTS(JSON.parse(json))
writeFileSync(new URL('../src/api/schema.d.ts', import.meta.url),
  '// 由 scripts/gen-api.mjs 生成，请勿手改。\n' + astToString(ast))
console.log('src/api/schema.d.ts 已生成')
