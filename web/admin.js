let edits={},whole=false,period=0,selection='',importFile,preview;
const dNow=()=>S.days[index], dayData=i=>edits[i]||S.days[i], dayEdit=i=>edits[i]??=clone(S.days[i]),idOf=(a,id)=>a.find(x=>x.id===id);
function adminPanel(){
 let pending=S.requests.filter(r=>r.status==='待处理').length;
 let tabs=['概览','菜单','接待申请'+(pending?' · '+pending:''),'客餐','人员','商城','月结','设置','报餐记录','系统管理'];
 return '<div class="tabs">'+(S.tabs||[0,8,1,2,3,4,5,6,7]).map(i=>btn(tabs[i],'go('+i+')',page===i?'on':'')).join('')+'</div>'+([0,3].includes(page)?'<article><aside>'+btn('今天','quick(0)',dNow().date===S.today?'on':'')+btn('明天','quick(1)',dNow().date===add(S.today,1)?'on':'')+'</aside>'+dates(true)+'</article>':'')+[overview,editor,inbox,guestPanel,staffPanel,products,finance,config,recordPanel,operationsPanel][page]()
}
function count(d,t){return sum(d.kitchen.rows.filter(r=>r[0]===t).map(r=>r[2]+r[3]))}
function kitchenText(){
 let d=dNow(),k=d.kitchen;return ['海树实业 · '+d.date,d.locked?'已截单 · 最终备餐':'预览 · 尚未截单',...[0,1].flatMap(t=>[slot(t)+' '+count(d,t)+' 份（含客餐 '+sum(k.rows.filter(r=>r[0]===t).map(r=>r[3]))+' 份）',...k.rows.filter(r=>r[0]===t).map(r=>'套餐'+r[1]+'  '+(r[2]+r[3])+' 份')]),...drinkText(d,true).split('\n'),'','职工领餐分配（已含在上方，客餐另交接）',...(k.distribution||[]).map(([t,site,code,part,n])=>site+' · '+slot(t)+code+' '+part+' × '+n)].join('\n')
}
function imageOut(){
 let lines=kitchenText().split('\n'),c=document.createElement('canvas');c.width=820;c.height=lines.length*66+60;let ctx=c.getContext('2d');ctx.fillStyle='#fff8ee';ctx.fillRect(0,0,c.width,c.height);lines.forEach((l,i)=>{ctx.fillStyle=i?'#39271d':'#bd410c';ctx.font=(i?'32':'bold 40')+'px Microsoft YaHei';ctx.fillText(l,36,65+i*66,748)});let a=document.createElement('a');a.download=dNow().date+'备餐.png';a.href=c.toDataURL();a.click()
}
function persons(t,k){
 let d=dNow();return S.roster.filter(s=>{let v=d.orders.find(o=>o.staff===s.id&&o.slot==t)?.choice;return k==='eat'?Number(v)>0:k==='empty'?s.active&&(!v||v==='no'):k===v})
}
function listPeople(t,k){
 let a=persons(t,k);modal(slot(t)+' · '+a.length+' 人',select('filter',['所有部门',...new Set(a.map(x=>x.dept))],'所有部门','onchange="filterPeople()"')+a.map(s=>'<p data-dept="'+esc(s.dept)+'">'+esc(s.dept)+' · '+esc(s.name)+staffRoute(s,t)+'</p>').join(''))
}
function staffRoute(s,t){let a=dNow().orders.find(o=>o.staff===s.id&&o.slot===t);return a&&Number(a.choice)>0?directionsHtml(a.snapshot.route):''}
function filterPeople(){for(let p of pop.querySelectorAll('[data-dept]'))p.hidden=val('filter')!=='所有部门'&&val('filter')!==p.dataset.dept}
function overview(){
 let d=dNow(),a=S.summary;
 const tag=(t,k,l)=>btn(l+' '+persons(t,k).length,'listPeople('+t+',\''+k+'\')');
 return drinkPanel(d)+'<div class="panels">'+card(md(d.date)+' · '+d.state,d.state==='开放'?'<pre>'+esc(kitchenText())+'</pre><aside>'+btn('复制通知','copyText(kitchenText())')+btn('下载图片','imageOut()','primary')+'</aside>'+(S.tabs.includes(3)?btn('查看客餐与追加单','go(3)','link wide'):''):(S.tabs.includes(1)?btn('编辑菜单','go(1)'):'当日未供餐'))+
 card('按餐次查看名单',d.state==='开放'?[0,1].map(t=>'<p>'+slot(t)+'</p><aside>'+tag(t,'eat','正常吃')+tag(t,'credit','转额度')+tag(t,'empty','未报餐')+'</aside><aside>'+d.menu[t].map(x=>tag(t,x.id,title(x.id))).join('')+'</aside>').join(''):'未开放')+
 (S.tabs.includes(5)&&S.tabs.includes(3)?card('待处理','<div class="grid">'+['待确认收款','待通知','已通知'].map(t=>btn(t+'<b>'+S.orders.filter(o=>o.status===t).length+'</b>','go(5)')).join('')+btn('待核实加餐<b>'+S.pending.length+'</b>','go(3)')+'</div>'):'')+(S.tabs.includes(6)?summaryCard():'')+'</div>'
}
function summaryCard(){let a=S.summary;return card(month+' · '+(S.versions.length?'已结账':'统计中'),line('行政应转',yen(a.personal))+Object.entries(a.companies).map(([n,v])=>line(esc(n),yen(v))).join('')+line('实业应收','<b>'+yen(a.all)+'</b>')+'<small>含客餐 '+yen(sum(Object.values(a.guest)))+'，结账后以归档版本为准。</small>')}
function updateMenu(i,t,j,k,v){dayEdit(i).menu[t][j][k]=v;dirty()}
function dirty(){$('dirty').textContent=Object.keys(edits).length+' 天待保存'}
function addSet(i){let list=dayEdit(i).menu[period];list.push({id:String(Math.max(...list.map(x=>+x.id),...S.days[i].menu[period].map(x=>+x.id))+1),drink:'',text:'',image:''});draw()}
function removeSet(i,j){
 let d=dayEdit(i),list=d.menu[period],id=list[j].id,n=d.orders.filter(x=>x.slot===period&&x.choice===id).length;
 if(list.length===1||n&&!confirm('保存后将取消 '+n+' 份预约，继续？'))return;
 list.splice(j,1);draw()
}
function dayBlock(i){
 let d=dayData(i),t=period,list=d.menu[t];
 return '<div class="entry"><div class="entrytop"><b>'+md(d.date)+' 周'+'一二三四五六日'[i]+'</b>'+(d.locked?'已截单 · 只读':select('state'+i,['开放','未发布','休息'],d.state,'onchange="dayEdit('+i+').state=this.value;draw()"'))+'</div>'+
 (d.state==='休息'?'<small>当日不供餐</small>':d.locked?list.map(x=>'<small>'+title(x.id)+'　'+dish(x)+'</small>').join(''):list.map((x,j)=>{
 let key=[i,t,j].join(',');
 return '<div class="dish"><label>'+title(x.id)+'</label><input aria-label="'+md(d.date)+slot(t)+title(x.id)+'" placeholder="填写菜品" value="'+esc(x.text)+'" oninput="updateMenu('+key+',\'text\',this.value)">'+(select('drink'+i+'-'+j,[['','无饮品'],'牛奶','美式咖啡','咖啡'],x.drink,'onchange="updateMenu('+key+',\'drink\',this.value)"'))+btn('删除','removeSet('+i+','+j+')','remove',list.length===1)+'</div><div class="upload">'+photo(x.image)+'<label>上传配图<input type="file" accept="image/*" onchange="uploadDish(this,'+key+')"></label>'+(x.image?btn('移除图片','updateMenu('+key+',\'image\',\'\');draw()','link'):'')+'</div>'
 }).join('')+'<div class="row">'+btn('＋ 新增'+slot(t)+'套餐','addSet('+i+')','link')+btn('复制其他日','copyDay('+i+')')+'</div>')+'</div>'
}
async function uploadFile(f){let b=new FormData();b.append('file',f.files[0]);return (await api('image',b)).image}
async function uploadDish(f,i,t,j){let x=dayEdit(i).menu[t][j];x.image=await uploadFile(f);draw()}
function copyDay(i){modal('复制当前餐次',select('srcDay',S.days.map((d,j)=>[j,md(d.date)]).filter(x=>x[0]!==i),-1),()=>{dayEdit(i).menu[period]=clone(dayData(+val('srcDay')).menu[period]);pop.close();draw()})}
async function lastWeek(){
 let prev=await api('state?week='+add(week,-7)+'&month='+month);
 if(!confirm('用上周已发布的菜单覆盖本周未锁定日期的编辑内容？不会复制订单。'))return;
 prev.days.forEach((d,i)=>{if(!S.days[i].locked&&d.state==='开放'){let m=dayEdit(i);m.menu=clone(d.menu);if(m.state!=='开放')m.state='未发布'}});whole=true;draw()
}
function copyMenu(){
 let rows=(whole?S.days:[dNow()]).filter(d=>d.state==='开放').map(d=>[d.date,...d.menu.flatMap((l,t)=>l.map(x=>slot(t)+title(x.id)+' '+[x.drink,x.text].filter(Boolean).join('、')))].join('\n'));
 if(!rows.length)return tip('尚无已发布菜单');copyText(rows.join('\n\n')+'\n请于前一日 '+S.config.cutoff+' 前报餐。')
}
function saveMenu(){
 let days=Object.values(edits);if(!days.length)return tip('暂无修改');
 let n=sum(days.map(d=>d.orders.filter(a=>a.choice&&a.choice!=='no'&&(d.state!=='开放'||a.choice!=='credit'&&!d.menu[a.slot].some(x=>x.id===a.choice))).length));
 if(!confirm('保存 '+days.length+' 天的菜单，预计取消 '+n+' 份预约。确认？'))return;
 const needs=[];
 const payload=days.map(({date,state,menu,rev,guests})=>{
  const guestSites={};
  for(const g of guests){
   const item=idOf(menu[g.slot],g.code);
   if(item&&!g.drink_site&&(item.drink||item.text.split(/[、,，+·\n]+/).some(x=>['咖啡','美式咖啡','牛奶'].includes(x.trim())))){
    needs.push({g,date,guestSites})
   }
  }
  return {date,state,menu,rev,guestSites}
 });
 function submitMenus(){
  for(const {g,guestSites} of needs){
   const site=val('menuGuest'+g.id);
   if(!site)return alert('请为客餐 #'+g.id+' 选择领取点');
   guestSites[g.id]=site
  }
  return commitAction('saveMenu',{days:payload},()=>edits={})
 }
 if(!needs.length)return submitMenus();
 modal('新增饮品 · 指定客餐领取点',needs.map(({g,date})=>'<label>'+md(date)+slot(g.slot)+' · 客餐 #'+g.id+' '+esc(g.host||'')+' '+g.qty+' 份'+select('menuGuest'+g.id,[['','请选择领取点'],S.config.cafe,S.config.tea],'')+'</label>').join(''),submitMenus,'确认保存')
}
function editor(){
 return '<article class="planner">'+line('<b>菜单录入</b>','<div class="switch">'+btn('单日','whole=false;draw()',whole?'':'on')+btn('整周录入','whole=true;draw()',whole?'on':'')+'</div>')+dates(true)+'<aside>'+[0,1].map(t=>btn(slot(t),'period='+t+';draw()',period===t?'on':'')).join('')+'</aside><aside>'+btn('复制上周','lastWeek()')+btn('复制群通知','copyMenu()')+btn('下载菜单图','menuPicture()')+'</aside>'+
 (whole?S.days.map((d,i)=>dayBlock(i)).join(''):dayBlock(index))+'<div class="menubar"><small id="dirty">'+Object.keys(edits).length+' 天待保存</small>'+btn('撤销','edits={};draw()')+btn('保存全部修改','saveMenu()','primary')+'</div></article>'
}
function inbox(){
 return card('接待申请',S.requests.map(r=>line('<b>'+esc(r.info.org)+'</b>　'+r.status+'<small>JD-'+r.id+' '+r.info.visit+' '+esc(r.info.dept)+' · '+r.info.visitors.length+' 位来宾</small>',btn('查看申请','detail('+r.id+')'))).join('')||'暂无申请')
}
function detail(id){
 let r=idOf(S.requests,id),a=r.info;
 modal('接待申请 JD-'+id,'<p>'+esc(a.org)+' · '+esc(a.dept)+'<br>'+esc(a.agent)+'　'+esc(a.contact)+'</p><p>'+a.visit+' '+a.category+' · '+esc(a.cause)+'</p>'+a.visitors.map(v=>'<small>'+esc(v.join('　'))+'</small>').join('')+'<p>陪同 '+esc(a.escort)+'<br>'+a.which+' '+a.diners+' 人 · '+esc(a.venue)+'<br>住宿 '+esc(a.hotel||'否')+'</p><p>'+r.status+' '+esc(r.decision)+'</p><a href="/api/approval?id='+id+'">下载 Excel 审批表（可打印签批）</a>'+
 (r.status==='待处理'?field('decision','线下审批单号或说明')+'<aside>'+btn('未通过','decision('+id+',false)')+btn('登记已获批','decision('+id+',true)','primary')+'</aside>':r.status==='已获批'&&['早餐','午餐'].includes(a.which)?btn('转客餐报备','fromRequest('+id+')','primary wide'):''))
}
function decision(id,yes){if(confirm('已核实线下审批结果？'))commitAction('approve',{id,yes,note:val('decision')})}
async function fromRequest(id){
 let r=idOf(S.requests,id);if(unsaved())return alert('请先保存菜单');
 week=monday(r.info.visit);index=S.days.findIndex(d=>d.date===r.info.visit);if(index<0)index=(new Date(r.info.visit).getUTCDay()+6)%7;
 page=3;pop.close();await refresh();guestForm(id)
}
function guestForm(id){
 let a=id?idOf(S.requests,id).info:null,d=dNow();
 if(d.state!=='开放'||d.date<S.today)return alert('请先核对供餐日、菜单和日期');
 let options=d.menu.flatMap((l,t)=>l.filter(x=>!a||a.which===slot(t)).map(x=>[t+'-'+x.id,slot(t)+title(x.id)+' '+x.text]));
 modal(md(d.date)+(d.locked?' · 临时加餐':' · 客餐登记'),'<p>'+(id?'接待申请 JD-'+id:'客户工作餐')+'</p>'+select('mealcode',options,options[0][0],'onchange="suggestPrice()"')+'<div id="drinkSlot"></div>'+field('qty','人数',a?.diners||1,'type="number"')+field('price','单价（元）','')+field('payer','承担单位','','list="companies"')+'<datalist id="companies">'+orgs.map(x=>opt(x,x)).join('')+'</datalist>'+field('host','接待人 / 部门',a?a.org+' · '+a.dept:'')+field('why','事由',a?.cause||'')+'<small>'+(d.locked?'追加单需单独通知并核实后厨同意，不改原单。':'计入该日备餐和公司费用。')+'</small>',()=>{
 let [t,code]=val('mealcode').split('-');return commitAction('guest',{request:id,date:d.date,slot:+t,code,drink_site:$('guestSite')?val('guestSite'):'',qty:val('qty'),price:val('price'),company:val('payer'),host:val('host'),reason:val('why')})
 },d.locked?'提交加餐申请':'确认报备');suggestPrice()
}
function suggestPrice(){
 let [t,id]=val('mealcode').split('-'),d=dNow(),item=d.menu[t].find(x=>x.id===id);
 $('price').value=sum(d.cost[t])/100;
 $('drinkSlot').innerHTML=item.drink?'<label>'+esc(item.drink)+'领取点'+select('guestSite',[['','请选择领取点'],S.config.cafe,S.config.tea],'')+'</label>':''
}
function guestPanel(){
 let d=dNow(),g=d.guests;
 return card(btn(d.locked?'＋ 临时加餐':'＋ 客户工作餐','guestForm()','right link',d.date<S.today||d.state!=='开放')+md(d.date)+' · 客餐',[0,1].map(t=>line(slot(t),'原单 '+count(d,t)+' 份　另加 '+sum(g.filter(x=>x.slot===t&&x.status==='已确认').map(x=>x.qty))+' 份')).join('')+'<p>本周以外也可切周查看。待确认加餐共 '+S.pending.length+' 单</p>')+card('当日记录',g.map(x=>line('<b>'+slot(x.slot)+title(x.code)+' × '+x.qty+'　'+x.status+'</b><small>'+esc(x.company)+' · '+esc(x.host)+' · '+yen(x.price*x.qty)+'<br>'+esc(x.reason)+(x.drink_site?' · 饮品领取 '+esc(x.drink_site):'')+'</small>',(x.late&&x.status!=='未接单'?btn('复制加餐单','extraText('+x.id+')','link'):'')+(x.status==='待确认'?btn('后厨已同意','resolve('+x.id+',true)')+btn('无法加餐','resolve('+x.id+',false)'):''))).join('')||'暂无登记')
}
function resolve(id,yes){if(confirm('已核实后厨反馈？'))commitAction('resolve',{id,yes})}
function extraText(id){let d=dNow(),g=idOf(d.guests,id);copyText(d.date+' 临时加餐 #'+id+' '+slot(g.slot)+title(g.code)+' '+g.qty+' 份。'+(g.drink_site?'饮品领取：'+g.drink_site+'。':'')+(g.status==='待确认'?'请确认能否加餐，暂不备餐。':'已确认，仅新增上述数量。'))}


function staffPanel(){return card(btn('＋ 新增职工','editStaff()','right link')+'通讯录 · '+S.roster.length+' 人','<input id="filterName" placeholder="按姓名或部门筛选" oninput="filterRows(this.value)">'+btn('Excel 导入预览','directory()','wide')+S.roster.map(s=>'<div data-person="'+esc(s.name+s.dept)+'">'+line('<b>'+esc(s.name)+'</b>　'+esc(s.dept)+(s.active?'':' · 停餐')+'<small>'+esc(s.company)+' · 可用 '+yen(s.balance)+'</small>',btn('编辑','editStaff('+s.id+')')+(S.roles.includes('root')?btn('额度','adjust('+s.id+')','link'):'')+btn('退出所有设备','signOutStaff('+s.id+')','link')+btn('代报','proxyMeal('+s.id+')','link',!s.active))+'</div>').join(''))}
function filterRows(v){for(let el of document.querySelectorAll('[data-person]'))el.hidden=!el.dataset.person.includes(v)}
function editStaff(id){
 let a=id?idOf(S.roster,id):{active:true};modal('职工档案',field('staffName','姓名',a.name)+field('dept','部门',a.dept)+field('phone',id?'更新手机号，留空保留原号':'手机号（多个用空格分隔）')+select('payer',[['','按部门默认'],...orgs.slice(0,2)],a.payer)+select('active',[['on','正常'],['off','停餐']],a.active?'on':'off')+field('remark','备注',a.remark),()=>{
 if(val('active')==='off'&&a.active&&!confirm('停餐将取消所有未截单预约，继续？'))return
 return commitAction('staff',{id,name:val('staffName'),dept:val('dept'),phone:val('phone'),payer:val('payer'),active:val('active')==='on',remark:val('remark')})})
}
async function adjust(id){let s=idOf(S.roster,id),q=await api('entries?id='+id+'&month='+month);
 modal(esc(s.name)+' · '+month, '<small>当月可用 '+yen(s.balance)+'，调账仅作用于当前月。</small>'+select('direction',['增加','减少'],'增加')+field('value','金额（元）')+field('note','纠错原因')+q.rows.map(e=>line(e.kind,yen(e.value))).join(''),()=>commitAction('adjust',{id,minus:val('direction')==='减少',value:val('value'),note:val('note')}),'登记纠错')
}
function proxyMeal(id){
 let s=idOf(S.roster,id),d=dNow();if(!can(d))return alert('请在概览先选可报日期');let order=t=>d.orders.find(x=>x.slot===t&&x.staff===id);
 modal(esc(s.name)+' · '+md(d.date),[0,1].map(t=>'<label>'+slot(t)+select('proxy'+t,[['','不变'],...d.menu[t].map(x=>[x.id,x.text+' '+x.drink]),['credit','转额度'],['no','不报餐']],order(t)?.choice||'')+'</label>').join('')+field('reason','代办原因'),()=>{
 if(!val('reason'))return alert('填写代办原因');return commitAction('book',{staff:id,reason:val('reason'),items:[0,1].map(t=>({date:d.date,slot:t,choice:val('proxy'+t),version:order(t)?.version||0,rev:d.rev,cost:d.cost[t]})).filter(x=>x.choice)})})
}
function directory(){modal('导入通讯录','<input type="file" accept=".xls,.xlsx" onchange="importFile=this.files[0];previewDir(-1)"><div id="rows"></div>')}
async function previewDir(i){
 let form=new FormData();form.append('file',importFile);form.append('index',i);$('rows').textContent='正在解析…';
 try{preview=await api('preview',form);$('rows').innerHTML=select('sheets',preview.sheets.map((s,k)=>[k,s.name+(s.hidden?'（隐藏）':'')]),preview.index,'onchange="previewDir(+this.value)"')+
 (preview.error?esc(preview.error):'<p>'+preview.rows.length+' 行，异常和已有记录跳过</p>'+btn('导入无异常新增人员','commitAction(\'import\',{batch:preview.batch,fix:Object.fromEntries([...document.querySelectorAll(\'[data-fix]\')].map(x=>[x.dataset.fix,x.value.trim()]))})','primary wide')+preview.rows.map(r=>line(r.row+' '+esc(r.name)+' '+esc(r.dept),(r.error==='姓名或部门为空'&&r.name&&!r.dept?'<input data-fix="'+r.row+'" placeholder="补填部门或跳过">':esc(r.error||r.mode)))).join(''))}catch(e){$('rows').textContent=e.message}
}
function products(){
 return '<div class="panels">'+card(btn('新增商品','product()','link right')+'商品管理',S.products.map(p=>line(photo(p.image)+esc(p.name)+' · '+yen(p.price)+'<small>库存 '+(p.stock??'不限')+(p.active?'':' · 下架')+'</small>',btn('编辑','product('+p.id+')'))).join(''))+card(btn('批量通知','notify()','link right')+'兑换订单',orderRows(true))+'</div>'
}
function imgInput(name){return '<div id="pv">'+photo(name)+'</div><input type="hidden" id="img" value="'+esc(name)+'"><input type="file" accept="image/*" onchange="setImage(this)">'+btn('移除配图',"$('img').value='';$('pv').innerHTML=''","link")}
async function setImage(f){$('ok').disabled=true;try{let name=await uploadFile(f);$('img').value=name;$('pv').innerHTML=photo(name)}finally{$('ok').disabled=false}}
function product(id){
 let g=id?idOf(S.products,id):{category:'海树商城',active:true};
 modal('商品资料',fields(['name','名称',g.name],['cat','分类',g.category],['price','单价',g.price/100||''],['stock','库存（空为不限）',g.stock??''],['intro','规格及说明',g.description],['pickup','取货备注',g.pickup])+select('state',['上架','下架'],g.active?'上架':'下架')+imgInput(g.image),()=>commitAction('product',{id,name:val('name'),category:val('cat'),price:val('price'),stock:val('stock'),description:val('intro'),pickup:val('pickup'),active:val('state')==='上架',image:val('img')}))
}
function orderAction(id,cancel){
 let o=idOf(S.orders,id),op=cancel?'取消':o.status==='待确认收款'?'收款':'取货';
 modal('订单 #'+id+' · '+op, cancel?field('note','取消原因')+(o.extra?select('refund',o.paid?['已线下退款']:['核实未收款','已线下退款'],''):''):'<p>'+(op==='取货'?'确认已领取？此操作不可撤销。':'确认实际已收差额 '+yen(o.extra)+'？')+'</p>',()=>commitAction('order',{ids:[id],op,note:cancel?val('note'):'',refunded:cancel&&!!o.extra&&val('refund')==='已线下退款'}))
}
function notify(){let ids=[...document.querySelectorAll('[name=send]:checked')].map(x=>+x.value);if(!ids.length)return tip('请先勾选待通知订单');modal('批量通知 '+ids.length+' 单',field('note','时间、地点与备注'),()=>commitAction('order',{ids,op:'通知',note:val('note')}))}
function finance(){
 let versions=S.versions,v=versions.length;
 return card('月度结算',picker()+'<a href="/api/report?month='+month+'">下载当前数据预览 Excel</a><p>'+((S.roles.includes('root')||S.roles.includes('finance'))?btn(v?'更正付款归属':'确认结账','settle()','primary',month>=S.today.slice(0,7)):'只读核对')+'</p><small>月末结束后可归档。更正只改变归档版本，实时预览仍反映原订单。</small>')+summaryCard()+card('逐人核对 · '+S.charges.length+' 人',S.charges.map(r=>line(esc(r.name)+' · '+esc(r.dept)+'<small>早餐 '+r.b+' 次 · 午餐 '+r.l+' 次</small>','个人 '+yen(r.personal)+'<small>公司 '+yen(r.subsidy)+'</small>')).join('')||'无有效餐次')+card('正式版本',versions.map(c=>line('V'+c.version+' · '+esc(c.reason)+'<small>'+esc(c.actor)+' · '+new Date(c.at).toLocaleString()+'</small>','<a href="/api/report?id='+c.id+'">下载归档</a>')).join('')||'暂无归档')
}
function settle(){let version=S.versions.length;
 modal(version?'更正归属':'确认结账',version?select('staff',S.roster.map(s=>[s.id,s.name+' · '+s.dept]))+select('company',orgs.slice(0,2))+field('reason','此职工当月全部费用改归上述公司，填写原因'):'<p>确认已核对 '+month+' 的预览与应收总额？</p>',()=>commitAction('close',{month,version,...(version?{staff:val('staff'),company:val('company'),reason:val('reason')}:{})}))
}
function config(){let c=S.config;return card('供餐规则',field('cut','未来截单时间',c.cutoff,'type="time"')+select('we',['周末休息','周末默认可开餐'],c.weekend?'周末默认可开餐':'周末休息')+'<p class="note">按饮品和团队分配，不看套餐编号、付款公司。无饮品的餐到饭堂领取。</p>'+field('cafe','弘泰 · 牛奶、咖啡（含饮品早餐整份领）',c.cafe)+field('tea','海树团队 · 牛奶、咖啡',c.tea)+field('dine','饭堂 · 海树团队主食、无饮品餐及午餐',c.dining)+field('pay','扫码补差说明',c.payment)+'收款码'+imgInput(c.qr)+btn('保存配置','saveConfig()','primary wide'))+
 card(btn('新增价格','priceForm()','right link')+'价格（早个人 / 早单位 / 午个人 / 午单位）',S.prices.map(p=>line(p.since,p.cents.flat().map(yen).join(' / '))).join(''))+card('修改管理员密码',fields(['old','原密码','','type="password"'],['pw','新密码（至少 12 位）','','type="password"'])+btn('更新密码',"commitAction('password',{old:val('old'),password:val('pw')})"))+card('最近操作',S.logs.map(l=>line(esc(l.actor)+' · '+esc(l.action)+'<small>'+new Date(l.at).toLocaleString()+'</small>',btn('详情','audit('+l.id+')'))).join(''))}
function saveConfig(){commitAction('config',{cutoff:val('cut'),weekend:val('we')==='周末默认可开餐',cafe:val('cafe'),tea:val('tea'),dining:val('dine'),payment:val('pay'),qr:val('img')})}
function priceForm(){modal('未来生效价格',field('since','生效日','','type="date"')+['早餐个人','早餐公司','午餐个人','午餐公司'].map((t,i)=>field('p'+i,t)).join(''),()=>commitAction('price',{since:val('since'),values:[0,1,2,3].map(i=>val('p'+i))}))}
async function audit(id){let a=await api('audit?id='+id);modal('操作详情','<pre>'+esc(JSON.stringify(a.row,null,2))+'</pre>')}



async function quick(offset){
 if(unsaved()&&!confirm('跳转前将丢弃未保存菜单，是否继续？'))return
 edits={};let d=add(S.today,offset);index=(new Date(d).getUTCDay()+6)%7;week=monday(d);await refresh()
}
function drinkText(d,base=false){
 let rows=d.beverages.sites.map(x=>[x.site,x.coffee-(base?x.extraCoffee:0),x.milk-(base?x.extraMilk:0)]);
 return [(base?'原单饮品':'饮品领用汇总')+' · 咖啡 '+sum(rows.map(r=>r[1]))+' 杯，牛奶 '+sum(rows.map(r=>r[2]))+' 份',...rows.map(([n,c,m])=>n+'：咖啡 '+c+' 杯，牛奶 '+m+' 份')].join('\n')
}
function drinkPanel(d){
 let sites=d.beverages.sites,c=sum(sites.map(x=>x.coffee)),m=sum(sites.map(x=>x.milk)),extra=sum(sites.map(x=>x.extraCoffee+x.extraMilk));
 let rows=[...sites,{site:'合计',coffee:c,milk:m}];
 return '<article class="drinks"><div class="row"><div><h3>'+md(d.date)+' · 饮品领取统计</h3><small>'+(d.state==='开放'?(d.locked?'已截单':'实时预览'):'当日'+d.state)+' · 按报餐统计应领数</small></div>'+btn('复制分点统计','copyText(dNow().date+"\\n"+drinkText(dNow()))'.replaceAll('"',"'"),'link')+'</div>'+
 '<table><thead><tr><th>领取地点</th><th>咖啡（杯）</th><th>牛奶（份）</th><th>合计</th></tr></thead><tbody>'+rows.map((x,i)=>'<tr><th>'+esc(x.site)+'</th>'+['coffee','milk','all'].map((k,t)=>'<td>'+btn(t==2?x.coffee+x.milk:x[k],'drinkList('+i+','+t+')','link')+'</td>').join('')+'</tr>').join('')+'</tbody></table><small>点数字看名单 · 含已确认追加 '+extra+' 份，未确认不计入。后厨原单与追加单分开发送。</small></article>'
}
function drinkList(i,t){
 let b=dNow().beverages,site=b.sites[i]?.site;
 let matches=b.lines.filter(x=>(!site||x.site===site)&&(t===2||(t===1)===(x.drink==='牛奶')));
 modal(esc(site||'全部领取点')+' · '+['咖啡','牛奶','全部饮品'][t],matches.map(x=>line(esc(x.person)+' · '+esc(x.dept)+'<small>'+slot(x.slot)+title(x.code)+' · '+esc(x.site)+(x.late?' · 追加':'')+'</small>',esc(x.drink)+' × '+x.qty)).join('')||'该项暂无订单')
}
function menuPicture(){
 const ds=(whole?S.days:[dNow()]).filter(d=>d.state==='开放');
 if(!ds.length)return tip('暂无已发布菜单');
 let c=document.createElement('canvas');c.width=980;let ctx=c.getContext('2d');
 let lines=[];
 function wrap(txt,style){
 ctx.font=style?'bold 35px Microsoft YaHei':'30px Microsoft YaHei';let l='';
 for(let ch of txt){if(ctx.measureText(l+ch).width>870){lines.push([l,style]);l=''}l+=ch}lines.push([l,style])
 }
 wrap('海树实业    按时吃饭',1);
 for(let d of ds){wrap(d.date+'  周'+'一二三四五六日'[S.days.indexOf(d)],1);d.menu.forEach((items,t)=>items.forEach(x=>wrap(slot(t)+title(x.id)+'    '+[x.drink,x.text].filter(Boolean).join('、'),0)))}
 wrap('请于用餐前一日 '+S.config.cutoff+' 前提交。',0);
 c.height=lines.length*62+90;ctx.fillStyle='#fff9f0';ctx.fillRect(0,0,c.width,c.height);
 lines.forEach(([l,style],i)=>{ctx.fillStyle=style?'#ac3907':'#41281c';ctx.font=style?'bold 35px Microsoft YaHei':'30px Microsoft YaHei';ctx.fillText(l,50,80+i*62)});
 let a=document.createElement('a');a.href=c.toDataURL();a.download=ds[0].date+'菜单.png';a.click()
}


let recordQuery={name:'',dept:'',meal:'',status:'eat'};
async function recordDate(d){
 if(!d||!/^\d{4}-\d{2}-\d{2}$/.test(d))return;
 if(unsaved()&&!confirm('跳转前将丢弃未保存菜单，是否继续？')){draw();return}
 edits={};week=monday(d);index=(new Date(d).getUTCDay()+6)%7;await refresh()
}
function recordPanel(){
 const d=dNow(),q=recordQuery;
 const depts=[...new Set([...S.roster.map(x=>x.dept),...d.orders.map(o=>o.snapshot.dept),q.dept].filter(Boolean))].sort((a,b)=>a.localeCompare(b,'zh'));
 return '<article class="records"><div class="row"><h3>人员报餐记录</h3><input aria-label="用餐日期" type="date" value="'+d.date+'" onchange="recordDate(this.value)"></div>'+
 '<aside class="recDays">'+btn('‹ 前一天','recordDate(add(dNow().date,-1))')+btn('今天','quick(0)',d.date===S.today?'on':'')+btn('明天','quick(1)',d.date===add(S.today,1)?'on':'')+btn('后一天 ›','recordDate(add(dNow().date,1))')+'</aside><div class="recordFilters"><input id="recName" type="search" aria-label="搜索姓名" placeholder="搜索姓名" value="'+esc(q.name)+'" oninput="filterRecords()">'+
 select('recDept',[['','全部部门'],...depts],q.dept,'aria-label="部门" onchange="filterRecords()"')+
 select('recMeal',[['','早午餐'],['0','早餐'],['1','午餐']],q.meal,'aria-label="餐次" onchange="filterRecords()"')+
 select('recStatus',[['eat','已报餐'],['credit','转额度'],['no','主动不报餐'],['all','全部选择']],q.status,'aria-label="报餐状态" onchange="filterRecords()"')+
 '</div><div id="recList">'+recordRows()+'</div></article>'
}
function filterRecords(){
 recordQuery={name:$('recName').value,dept:val('recDept'),meal:val('recMeal'),status:val('recStatus')};
 $('recList').innerHTML=recordRows()
}
function recordRows(){
 const d=dNow(),q=recordQuery,people=new Map(),counts=[0,0];
 for(const o of d.orders){
  const s=o.snapshot;
  if(!o.choice||!s.name.includes(q.name.trim())||(q.dept&&s.dept!==q.dept))continue;
  if(q.meal!==''&&String(o.slot)!==q.meal)continue;
  if(!people.has(o.staff))people.set(o.staff,{id:o.staff,name:s.name,dept:s.dept,meals:[]});
  people.get(o.staff).meals[o.slot]=o
 }
 const rows=[...people.values()].filter(p=>p.meals.some(o=>q.status==='all'||(q.status==='eat'?Number(o.choice)>0:o.choice===q.status))).sort((a,b)=>a.name.localeCompare(b.name,'zh'));
 const slots=q.meal===''?[0,1]:[Number(q.meal)];
 function cell(o,t){
  let detail='<span>未选择</span>';
  if(o){
   const served=Number(o.choice)>0;
   if(served)counts[t]++;
   detail='<strong class="'+(served?'served':'')+'">'+esc(title(o.choice))+'</strong>';
   if(served&&o.snapshot.set)detail+=' '+dish(o.snapshot.set);
   if(served&&o.snapshot.route?.length)detail+='<small>领取 · '+o.snapshot.route.map(r=>esc(r[0])).join(' / ')+'</small>'
  }
  return '<div><b class="recSlot">'+slot(t)+'</b><div>'+detail+'</div></div>'
 }
 const grid=rows.map(p=>'<div class="recRow"><div><b>'+esc(p.name)+'</b><small>'+esc(p.dept)+'</small></div>'+slots.map(t=>cell(p.meals[t],t)).join('')+'</div>').join('');
 return '<div class="row"><b>'+rows.length+' 人　'+slots.map(t=>slot(t)+' '+counts[t]+' 份').join(' · ')+'</b>'+btn('重置筛选',"recordQuery={name:'',dept:'',meal:'',status:'eat'};draw()",'link')+'</div>'+
 '<small>'+esc(d.state==='开放'?(d.locked?'已截单':'截单前可变更'):d.state)+' · 仅统计所列职工的报餐份数，不含客餐、转额度。</small>'+
 (grid?'<div class="recGrid '+(slots.length===1?'single':'')+'"><div class="recRow recHead"><div>职工 / 部门</div>'+slots.map(t=>'<div>'+slot(t)+'</div>').join('')+'</div>'+grid+'</div>':'<p class="recEmpty">'+(d.orders.some(o=>o.choice)?'没有符合筛选条件的记录':'当天暂无职工报餐记录')+'</p>')
}


const roleNames={root:'超级管理员',office:'行政',kitchen:'食堂',shop:'商城',finance:'财务'};
function changePassword(){
 modal('修改密码',fields(['old','原密码','','type="password"'],['pw','新密码（至少 12 位，含数字和字母）','','type="password"']),()=>commitAction('password',{old:val('old'),password:val('pw')}))
}
function signOutStaff(id){
 if(confirm('让 '+idOf(S.roster,id).name+' 在所有设备上退出登录？'))commitAction('revokeSessions',{id})
}
function operationsPanel(){
 const o=S.ops;
 return '<div class="panels">'+card('运行状态',line('定时任务',o.ok?'正常':'请检查')+line('上次执行',esc(o.stamp||'等待启动'))+line('数据库',esc(o.db))+(o.error?'<p class="warn">'+esc(o.error)+'</p>':'')+line('职工登录','姓名和手机号后四位')+btn('刷新状态','reloadData()','link'))+
 card('加密备份',line('最近备份',esc(o.last||'等待首次备份'))+line('已保留',o.count+' 份')+'<small>每日自动备份，保留 30 天。结账归档单独保存。</small>'+btn(o.queued?'备份已排队':'立即备份',"commitAction('backup',{})",'primary wide',o.queued))+
 card(btn('新增账号','accountForm()','right link')+'管理员与权限',S.accounts.map(a=>line(esc(a.name)+(a.enabled?'':' · 已停用')+'<small>'+a.roles.map(r=>roleNames[r]).join('、')+'</small>',a.name===S.name?'当前账号':btn('管理','accountForm('+a.id+')'))).join(''))+
 card('最近登录记录',S.events.map(e=>line(esc(e.result)+' · '+esc(e.actor)+'<small>来源标识 '+esc(e.source)+'</small>',new Date(e.at).toLocaleString())).join('')||'暂无记录')+'</div>'
}
function accountForm(id){
 const a=id?idOf(S.accounts,id):{roles:[],enabled:true};
 modal('管理员权限',field('adminName','登录账号',a.name||'',id?'disabled':'')+field('newPass',id?'重设密码（留空保留）':'初始密码（至少 12 位数字和字母）','','type="password" autocomplete="new-password"')+Object.entries(roleNames).map(([k,t])=>'<label><input type="checkbox" style="width:auto" name="grant" value="'+k+'" '+(a.roles.includes(k)?'checked':'')+'> '+t+'</label>').join('')+select('enabled',['启用','停用'],a.enabled?'启用':'停用'),()=>commitAction('account',{id,name:val('adminName'),password:$('newPass').value,enabled:val('enabled')==='启用',roles:Array.from(document.querySelectorAll('[name=grant]:checked'),x=>x.value)}))
}

