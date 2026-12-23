import { createRequire } from 'module'
const require = createRequire('/home/user/belief-aware-tutor/frontend/package.json')
const { chromium } = require('playwright')
const creds = JSON.parse(require('fs').readFileSync('/tmp/bat-r6/demo.json','utf8')).credentials
const B='http://127.0.0.1:8765'
const b = await chromium.launch()
for (const [role, who, path] of [['student', creds.student[0], '/learn'], ['teacher', creds.teacher[0], '/teach'], ['teacher', creds.teacher[0], '/teach/lectures'], ['teacher', creds.teacher[0], '/teach/settings']]) {
  const p = await b.newPage({ viewport: { width: 1440, height: 900 } })
  const reqs = []
  p.on('response', r => { if (r.url().includes('/api/') && r.status() === 401) reqs.push(r.request().method() + ' ' + r.url().replace(B, '')) })
  await p.goto(B + '/login')
  await p.fill('input >> nth=0', who.login_name); await p.fill('input >> nth=1', who.invite_code)
  await p.keyboard.press('Enter'); await p.waitForTimeout(2500)
  await p.goto(B + path); await p.waitForTimeout(2500)
  await p.screenshot({path:'/tmp/r6/pre-'+role+'.png'}); await p.locator('button[aria-haspopup="menu"]').last().click(); await p.waitForTimeout(400)
  await p.click('text=退出登录'); await p.waitForTimeout(2500)
  const toast = await p.locator('text=登录已过期').count()
  console.log(role, path, '->', p.url().replace(B,''), 'toast', toast, '401s', JSON.stringify(reqs))
  if (toast) await p.screenshot({ path: `/tmp/r6/logout-${role}${path.replace(/\//g,'_')}.png` })
  await p.close()
}
await b.close()
