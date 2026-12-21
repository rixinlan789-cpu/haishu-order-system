const {chromium}=require("playwright"),assert=require("node:assert"),fs=require('fs');
const env=Object.fromEntries(fs.readFileSync('private/browserdata/local.env','utf8').trim().split(/\r?\n/).map(x=>x.split('=')));
(async()=>{
 const b=await chromium.launch({channel:"msedge"}), errors=[];
 try{
 const url='http://127.0.0.1:8879/';
 async function session(width){
  let p=await b.newPage({viewport:{width,height:845},hasTouch:true,isMobile:true});
  p.on('pageerror',e=>errors.push(e.message));p.setDefaultTimeout(6000);
  await p.goto(url);await p.locator('.identity').first().waitFor();return p
 }
 const click=(p,t)=>p.getByRole("button",{name:t,exact:true}).first().click();
 async function admin(account,pw,width){
  const p=await session(width);await p.getByText('管理员登录').click();
  await p.fill('#account',account);await p.fill('#pwd',pw);await click(p,'登录并进入管理后台');
  await p.locator('.tabs').waitFor();return p
 }
 const a=await admin(env.ADMIN1,env.PASS1,1140);
 await click(a,'系统管理');await a.getByText('运行状态',{exact:true}).waitFor();
 await a.screenshot({path:'qa/operations.png'});
 await click(a,'立即备份');await a.getByText('备份已排队',{exact:true}).waitFor();
 await click(a,'新增账号');await a.fill('#adminName','厨房验收');await a.fill('#newPass','LocalOnly97531');
 await a.check('input[value="kitchen"]');await click(a,'确认');await a.getByText('厨房验收',{exact:false}).first().waitFor();
 const k=await admin('厨房验收','LocalOnly97531',390);
 assert.deepEqual(await k.locator('.tabs button').allTextContents(),['概览','报餐记录','菜单']);
 await click(k,'菜单');await k.getByText('整周录入',{exact:true}).waitFor();
 const hr=await admin(env.ADMIN2,env.PASS2,390);
 assert.equal(await hr.locator('.tabs').getByText('系统管理').count(),0);
 await click(hr,'人员');assert.equal(await hr.getByText('设备',{exact:true}).count(),0);
 const s=await session(390);await s.getByText('职工登录').click();await s.fill('#account','林小满');await s.fill('#pwd','1234');await s.check('#remember');
 await s.screenshot({path:'qa/device-login.png',fullPage:true});
 assert.equal(await s.locator('#activation').count(),0);await click(s,'登录并进入报餐页');await s.locator('footer').waitFor();
 await click(s,'退出登录');await s.getByText('职工登录').click();await s.fill('#pwd','1234');await click(s,'登录并进入报餐页');await s.locator('footer').waitFor();
 for(const p of [s,hr,a,k]){
  for(const width of [320,390,768,915]){
   await p.setViewportSize({width,height:width>800?390:830});
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+width)
  }
 }
 assert.deepEqual(errors,[]);console.log("Name and last four digits, repeat login, role navigation, backup queue, layout OK");
 }finally{await b.close()}
})().catch(e=>{console.error(e.message.slice(0,340));process.exit(1)})

