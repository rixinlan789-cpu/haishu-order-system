'use strict';
const $=id=>document.getElementById(id), app=$('app'),pop=$('pop'),esc=x=>String(x??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';'),btn=(text,act,c='',dis=false)=>'<button type="button" class="'+c+'" onclick="'+act+'" '+(dis?'disabled':'')+'>'+text+'</button>',card=(head,body)=>'<article><h3>'+head+'</h3>'+body+'</article>',line=(l,r)=>'<div class="row"><div>'+l+'</div><div>'+r+'</div></div>',yen=n=>'¥'+(n/100).toFixed(2).replace(/\.00$/,''),sum=a=>a.reduce((x,y)=>x+y,0),clone=structuredClone,
add=(date,n)=>new Date(Date.parse(date)+86400000*n).toISOString().slice(0,10),monday=d=>add(d,-((new Date(d).getUTCDay()+6)%7)),md=d=>+d.slice(5,7)+'月'+(+d.slice(-2))+'日',slot=t=>['早餐','午餐'][t],title=v=>({'':'未操作',credit:'转额度',no:'不报餐'}[v]||'套餐'+v),dish=x=>esc([x.drink,x.text].filter(Boolean).join(' · ')),opt=(v,t,s)=>'<option value="'+esc(v)+'" '+(s==v?'selected':'')+'>'+esc(t)+'</option>',select=(id,values,v,extra='')=>'<select id="'+id+'" '+extra+'>'+values.map(x=>Array.isArray(x)?opt(x[0],x[1],v):opt(x,x,v)).join('')+'</select>',photo=name=>name?'<img class="thumb" onclick="zoom(this)" src="/photos/'+encodeURIComponent(name)+'" alt="查看图片">':'',fields=(...ls)=>ls.map(a=>field(...a)).join('');
let S,boot,week,month,index=0,page=0,busy=false,timer,delta=0;
function tip(t){clearTimeout(timer);$('toast').textContent=t;timer=setTimeout(()=>$('toast').textContent='',3400)}
function modal(t,h,fn,button='确认'){
 pop.innerHTML=btn('关闭','pop.close()','right link')+'<h3>'+t+'</h3>'+h+(fn?'<p><button id="ok" class="primary wide">'+button+'</button></p>':'');
 if(fn)$('ok').onclick=()=>Promise.resolve().then(fn).catch(e=>alert(e.message));
 if(!pop.open)pop.showModal();pop.scrollTop=0
}
function zoom(im){let z=document.createElement('dialog');z.innerHTML='<img style="width:100%" src="'+esc(im.src)+'"><button onclick="this.parentNode.close()">关闭</button>';document.body.append(z);z.onclose=()=>z.remove();z.showModal()}
async function api(path,b){
 let headers={'X-CSRFToken':document.cookie.split('; ').find(x=>x.startsWith(document.body.dataset.pilot?'hs_pilot_csrf=':location.port==='8878'?'hs_roster_csrf=':'hs_csrf='))?.split('=')[1]||''};
 if(b&&!(b instanceof FormData))headers['Content-Type']='application/json';
 let res=await fetch('/api/'+path,b?{method:'POST',headers,body:b instanceof FormData?b:JSON.stringify(b)}:{cache:'no-store'});
 if(res.status===401){location.reload();throw Error('登录已失效')}
 let r=await res.json().catch(()=>({error:'请刷新后重试'}));if(!res.ok)throw Error(r.error||'操作失败');return r
}
async function refresh(first=false){
 S=await api('state?week='+week+'&month='+month);delta=Date.parse(S.time)-Date.now();
 if(first&&S.role==='admin'){index=S.days.findIndex(d=>d.date===add(S.today,1));if(index<0)index=0}else if(first){index=S.days.findIndex(can);if(index<0){week=add(week,7);S=await api('state?week='+week+'&month='+month);index=Math.max(0,S.days.findIndex(can))}}
 draw()
}
async function commitAction(key,data,after=()=>{}){
 if(busy)return;busy=true;
 try{let r=await api(key,{...data,acting:S.acting,revision:S.config.revision,token:requestToken()});pop.close();after(r);if(key==='password'){location.reload();return}await refresh();tip(r.message||'已保存')}
 catch(e){alert(e.message)}finally{busy=false}
}
async function signIn(admin){try{await api('login',{role:admin?'admin':'staff',name:val('account'),password:$('pwd').value,remember:$('remember')?.checked});await refresh(true)}catch(e){$('err').textContent=e.message}}
async function submitRequest(e){
 e.preventDefault();if(busy)return;busy=true;
 try{
 let b=Object.fromEntries(['org','dept','agent','contact','visit','applied','category','cause','escort','venue','which','diners','hotel','stay'].map(k=>[k,val(k)]));
 b.visitors=[...document.querySelectorAll('.visitor')].map(row=>[...row.querySelectorAll('input,select')].map(x=>x.value.trim()));
 let r=await api('request',{...b,token:requestToken()});
 app.innerHTML=card('申请已提交','<p>'+esc(r.message)+'</p><p>请保留编号，等待管理员联系。</p>'+btn('返回登录','loginDemo()','wide'));scrollTo(0,0)
 }catch(e){alert(e.message)}finally{busy=false}
}
function unsaved(){return Object.keys(draft).length||Object.keys(edits).length}
async function logout(){if(unsaved()&&!confirm('放弃未保存的编辑并退出？'))return;await api('logout',{});location.reload()}
const can=d=>!d.locked&&Date.parse(d.cutoff)>Date.now()+delta&&d.state==='开放';
function dates(admin=false){
 return '<div class="row">'+btn('‹ 上周','moveWeek(-7)','link')+'<b>'+week+' 起</b>'+btn('下周 ›','moveWeek(7)','link')+'</div><nav>'+S.days.map((d,i)=>btn('周'+'一二三四五六日'[i]+'<b>'+Number(d.date.slice(-2))+'</b><small>'+(!can(d)?d.locked?'已截单':d.state:admin?edits[i]?'待保存':d.state:batch&&picks.includes(i)?'已选':draft[i]?'待提交':d.orders.some(x=>x.choice)?'已提交':'未报')+'</small>','pickDay('+i+')',((!admin&&batch)?picks.includes(i):index===i)?'on':'',!admin&&batch&&!can(d))).join('')+'</nav>'
}
function pickDay(i){if(S.role==='staff'&&batch){if(picks.includes(i)){picks=picks.filter(x=>x!==i);delete draft[i];delete skips[i]}else picks.push(i);picks.sort()}else index=i;draw()}
async function moveWeek(n){if(unsaved()&&!confirm('切周将丢弃未保存编辑，继续？'))return;edits={};resetDraft();week=add(week,n);index=0;await refresh()}
async function changeMonth(m){if(!m)return;month=m;await refresh()}
const picker=()=>'<label>查询月份<input type="month" value="'+month+'" onchange="changeMonth(this.value)"></label>';
function go(i){page=i;draw();scrollTo(0,0)}
function draw(){
 let admin=S.role==='admin';app.className=admin?'admin':page===0?'meal':'';
 let header='<header>'+btn('退出登录','logout()','right')+'<img src="/web/mark.svg" alt="海树"><strong>按时吃饭</strong>'+ (location.port==='8878'?' <small>通讯录版</small>':'')+'';
 if(admin){if(S.tabs&&!S.tabs.includes(page))page=S.tabs[0];app.innerHTML=header+'<h2>综合管理首页</h2>'+esc(S.name)+' · '+btn('刷新数据','reloadData()','link')+btn('改密码','changePassword()','link')+'</header>'+(S.ops&&!S.ops.ok?'<article role="alert" class="warn">定时任务或备份异常，请查看系统管理与运行日志。</article>':'')+adminPanel();return}
 let [h,b,f]=[mealPanel,shopPanel,minePanel][page]();
 app.innerHTML=header+h+'</header>'+b+'<footer>'+f+'<summary>'+['报餐','额度商城','我的'+(S.notices.some(n=>!n.seen)?' •':'')].map((s,i)=>btn(s,'go('+i+')',page===i?'sel':'')).join('')+'</summary></footer>'
}
async function reloadData(){if(unsaved()&&!confirm('刷新将丢弃未保存修改，继续？'))return;edits={};resetDraft();await refresh()}
async function copyText(t){try{await navigator.clipboard.writeText(t);tip('已复制，请手动转发')}catch{modal('长按或选择复制','<textarea>'+esc(t)+'</textarea>')}}



function requestToken(){
 if(crypto.randomUUID)return crypto.randomUUID();
 return Array.from(crypto.getRandomValues(new Uint8Array(20)),b=>b.toString(16).padStart(2,'0')).join('')
}

