import { createRequire } from 'module'
const require = createRequire('/home/user/belief-aware-tutor/frontend/package.json')
const { chromium } = require('playwright')
const creds = JSON.parse(require('fs').readFileSync('/tmp/bat-r6/demo.json','utf8')).credentials
const B='http://127.0.0.1:8765', OUT='/mnt/project-files/review/round6/'
const b = await chromium.launch()
async function login(who){ const p = await b.newPage({ viewport:{width:1440,height:900}}); await p.goto(B+'/login'); await p.fill('input >> nth=0', who.login_name); await p.fill('input >> nth=1', who.invite_code); await p.keyboard.press('Enter'); await p.waitForTimeout(2500); return p }
const s = await login(creds.student[2])
for (const [n,u] of [['s-chat-new','/learn'],['s-progress','/learn/progress']]) { await s.goto(B+u); await s.waitForTimeout(2000); await s.screenshot({path:OUT+n+'.png', fullPage:true}) }
const t = await login(creds.teacher[0])
for (const [n,u] of [['t-insights','/teach'],['t-lectures','/teach/lectures'],['t-conversations','/teach/conversations'],['t-students','/teach/students'],['t-course','/teach/settings'],['t-models','/teach/settings/models'],['t-people','/teach/settings/people'],['t-export','/teach/settings/export']]) { await t.goto(B+u); await t.waitForTimeout(2000); await t.screenshot({path:OUT+n+'.png', fullPage:true}) }
await t.goto(B+'/teach/lectures'); await t.waitForTimeout(1500); await t.locator('a[href*="/teach/lectures/"]').first().click(); await t.waitForTimeout(2000); await t.screenshot({path:OUT+'t-lecture.png', fullPage:true})
await b.close()
