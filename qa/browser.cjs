const {chromium}=require('playwright'),fs=require('fs'),assert=require('node:assert');
const env=Object.fromEntries(fs.readFileSync('private/browserdata/local.env','utf8').trim().split(/\r?\n/).map(x=>x.split('=')));
const url='http://127.0.0.1:8877/';
(async()=>{
const b=await chromium.launch({channel:'msedge'});let errors=[];
async function session(width){
 const p=await b.newPage({viewport:{width,height:890}});p.setDefaultTimeout(4400);
 p.on('pageerror',e=>{errors.push(e.message);console.log('error',e.message)});
 p.on('dialog',async d=>{console.log(d.type(),d.message());await d.accept()});
 p.on('response',async r=>{if(r.status()>=400)console.log(r.status(),r.url(),(await r.text()).slice(0,160))});
 await p.goto(url);await p.waitForSelector('.identity');
 return p
}
const click=(p,t)=>p.getByRole('button',{name:t,exact:true}).first().click();
const shot=async(p,name)=>{await p.evaluate(()=>document.querySelector('output').textContent='');await p.screenshot({path:'qa/'+name+'.png'})};
async function done(p,fn){await Promise.all([p.waitForResponse(r=>r.url().includes('/api/state?')),fn()]);await p.waitForTimeout(160)}
try{
let p=await session(390);await shot(p,'login');await p.getByText('职工登录').click();await p.fill('#pwd','1234');await done(p,()=>click(p,'登录并进入报餐页'));
await click(p,'我的');await done(p,()=>click(p,'保存偏好'));await click(p,'报餐');let dt=await p.evaluate(()=>S.days[index].date);console.log('booking',dt);await click(p,'填入常用选择');await shot(p,'meal');await p.locator('footer .primary').click();await done(p,()=>click(p,'确认提交'));
await click(p,'批量报餐');await click(p,'填入选中日期');await shot(p,'bulk');await p.locator('footer .primary').click();await done(p,()=>click(p,'确认提交'));
await click(p,'额度商城');await click(p,'＋');await click(p,'兑换');await done(p,()=>click(p,'确认'));await shot(p,'shop');
let v=await session(390);await v.getByText('接待申请').click();for(let [k,x] of Object.entries({org:'集团演示单位',dept:'综合办',agent:'经办人甲',contact:'00000000000',visit:dt,cause:'模拟来访交流'}))await v.fill('#'+k,x);
let inputs=v.locator('.visitor input');await inputs.nth(0).fill('示例来宾');await inputs.nth(1).fill('交流单位');await click(v,'提交给管理员');await v.getByText('申请已提交',{exact:true}).waitFor();
let a=await session(1240);await a.getByText('管理员登录').click();await a.fill('#account',env.ADMIN1);await a.fill('#pwd',env.PASS1);await done(a,()=>click(a,'登录并进入管理后台'));await a.evaluate(d=>{week=monday(d);index=(new Date(d).getUTCDay()+6)%7;return refresh()},dt);await shot(a,'overview');
assert(await a.getByText('钦禧茶馆',{exact:true}).count()>0);
await a.locator('.drinks tbody button').first().click(); await click(a,'关闭');
await done(a,()=>click(a,'今天'));assert(await a.evaluate(()=>dNow().date===S.today));await done(a,()=>click(a,'明天'));
await a.evaluate(d=>{week=monday(d);index=(new Date(d).getUTCDay()+6)%7;return refresh()},dt);
let h=await session(390);await h.getByText('职工登录').click();await h.fill('#account','陆宁');await h.fill('#pwd','2001');await done(h,()=>click(h,'登录并进入报餐页'));await h.locator('button.choice').first().click();assert(await h.locator('.route').first().innerText().then(s=>s.includes('开投大厦海树咖啡')));await shot(h,'hongtai');
assert(await a.evaluate(()=>S.days[index].orders.some(o=>o.staff===1)));
await click(a,'报餐记录');
await a.fill('#recName','林小满');
assert.equal(await a.locator('.recRow:not(.recHead)').count(),1);
assert(await a.locator('#recList').innerText().then(t=>t.includes('套餐')));
await a.selectOption('#recMeal','0');
assert(!await a.locator('#recList').innerText().then(t=>t.includes('午餐')));
await a.fill('#recName','无匹配姓名');await a.locator('.recEmpty').waitFor();
await click(a,'重置筛选');await shot(a,'records');
await a.setViewportSize({width:390,height:860});await shot(a,'records-mobile');
await a.setViewportSize({width:1240,height:890});
await a.selectOption('#recStatus','credit');
assert(await a.evaluate(()=>document.querySelectorAll('.recRow:not(.recHead)').length===new Set(dNow().orders.filter(o=>o.choice==='credit').map(o=>o.staff)).size));
await done(a,()=>a.getByLabel('用餐日期').fill(new Date(Date.parse(dt)-604800000).toISOString().slice(0,10)));
assert(await a.evaluate(d=>dNow().date===add(d,-7),dt));
await done(a,()=>a.getByLabel('用餐日期').fill(dt));
await click(a,'菜单');await click(a,'整周录入');await click(a,'午餐');await shot(a,'weekly');await a.getByRole('button',{name:/接待申请/}).first().click();await click(a,'查看申请');await shot(a,'application');
let [file]=await Promise.all([a.waitForEvent('download'),a.getByText('下载 Excel 审批表（可打印签批）').click()]);await file.saveAs('qa/approval.xlsx');
await a.fill('#decision','模拟纸质审批已通过');await done(a,()=>click(a,'登记已获批'));await click(a,'查看申请');await click(a,'转客餐报备');await a.fill('#payer','集团演示单位');await done(a,()=>click(a,'确认报备'));
await click(a,'菜单');await click(a,'单日');await click(a,'午餐');
const selected=await a.evaluate(()=>index);
await a.selectOption('#drink'+selected+'-0','牛奶');await click(a,'保存全部修改');
await a.locator('select[id^=menuGuest]').first().waitFor();
for(const box of await a.locator('select[id^=menuGuest]').all())await box.selectOption('钦禧茶馆');
await done(a,()=>click(a,'确认保存'));
assert(await a.evaluate(()=>dNow().beverages.lines.some(x=>x.slot===1&&x.site==='钦禧茶馆'&&x.drink==='牛奶'&&x.person.startsWith('客餐'))));
await click(a,'概览');await shot(a,'guest-drink');
await click(a,'商城');if(await a.getByText('确认收款').count()){await click(a,'确认收款');await done(a,()=>click(a,'确认'))}
await a.check('input[name=send]');await click(a,'批量通知');await a.fill('#note','一楼取货');await done(a,()=>click(a,'确认'));
await p.reload();await p.getByText('额度商城',{exact:true}).click();await p.getByText('一楼取货',{exact:true}).first().waitFor();
await click(a,'月结');let [dl]=await Promise.all([a.waitForEvent('download'),a.getByText('下载当前数据预览 Excel').click()]);await dl.saveAs('qa/report.xlsx');await shot(a,'finance');
for(let width of [320,390,768]){for(let page of [p,a]){await page.setViewportSize({width,height:820});for(let i=0;i<(page===a?10:3);i++){await page.evaluate(j=>go(j),i);if(!await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))errors.push('Overflow '+width+' '+(page===a?'admin':'staff')+i)}}}
console.log(errors);assert(!errors.length);console.log('Browser OK')
}finally{await b.close()}})().catch(e=>{console.error(e);process.exit(1)})


