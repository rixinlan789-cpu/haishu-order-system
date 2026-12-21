let draft={},skips={},picks=[],batch=false,cart={},filter='全部';
function resetDraft(){draft={};skips={};picks=[];batch=false}
function saved(i,t){return S.days[i].orders.find(x=>x.slot===t)}
function pair(i){return draft[i]||[0,1].map(t=>saved(i,t)?.choice||'')}
function selected(){return batch?picks:[index]}
function canBook(i){return S.active&&can(S.days[i])}
function toggleBatch(){batch=!batch;if(batch)picks=S.days.map((_,i)=>i).filter(canBook);draw()}
function choose(i,t,v){if(!canBook(i))return tip('暂不可报餐');draft[i]=pair(i).slice();draft[i][t]=v;if(skips[i])delete skips[i][t];draw();if(batch)editDay(i)}
function combos(pref){
 return '<aside>'+[0,1].map(t=>{
 let ids=[...new Set(S.days.flatMap(d=>d.menu[t]?.map(x=>x.id)||[]))].sort((a,b)=>a-b);
 if(pref[t]&&!ids.includes(pref[t])&&!['credit','no'].includes(pref[t]))ids.push(pref[t]);
 return select('sel'+t,[...ids,'credit','no'].map(v=>[v,slot(t)+' · '+title(v)]),pref[t]||'1','aria-label="'+slot(t)+'"')
 }).join('')+'</aside>'
}
function fill(pref){
 if(!pref.length){tip('请先到“我的”设置常用选择');return}
 for(let i of selected()){
 if(!canBook(i))continue;
 let a=pair(i).slice();skips[i]={};
 pref.forEach((v,t)=>{if(saved(i,t)?.choice)return;
 if(['credit','no'].includes(v)||S.days[i].menu[t].some(x=>x.id===v))a[t]=v;
 else{skips[i][t]=title(v);a[t]=''}
 });draft[i]=a}
 draw();tip('已预填，确认后才提交')
}
function missing(i){let v=Object.entries(skips[i]||{});return v.length?'<div class="warn">'+v.map(([t,name])=>slot(t)+name+'缺供，已跳过').join('、')+'</div>':''}
function directionsHtml(routes){
 if(!routes?.length)return '';
 return '<div class="route">'+routes.map(([where,what],i)=>'<div><b>'+(i+1)+'</b><span>'+esc(where)+'<small>领取'+esc(what)+'</small></span></div>').join('')+'</div>'
}
function mealOptions(i){
 let d=S.days[i];if(d.state!=='开放')return card(d.state==='休息'?'今日不供餐':'暂未发布菜单','<p>请选择其他日期。</p>');
 return d.menu.map((list,t)=>{
 let v=pair(i)[t],one=t&&list.length===1,x=list.find(y=>y.id===v),cost=d.cost[t],choice=(id,txt,c='')=>btn(txt,'choose('+i+','+t+',\''+id+'\')',c+(id===v?' on':''),!canBook(i));
 let pic=list.find(y=>y.text.includes('海盐香肠蒜香面包')&&!y.image);
 return card((!batch&&!t&&canBook(i)?btn('填入常用选择','fill(S.pref)','right link'):'')+slot(t)+'<small>个人 '+yen(cost[0])+'</small>',
 (pic?'<div class="photo"><span><small>早餐搭配</small>海盐香肠蒜香面包</span></div>':'')+
 list.map(y=>one?'<p>'+photo(y.image)+dish(y)+'</p>':'<div class="optrow">'+photo(y.image)+choice(y.id,'<b>'+title(y.id)+'</b><span>'+dish(y)+(y.drink?'<small>'+esc(y.drink)+' · '+esc(d.routes[t][y.id].at(-1)[0])+'</small>':'')+'</span>','choice')+'</div>').join('')+
 '<aside>'+(one?choice(list[0].id,'正常吃'):'')+choice('no','不报餐')+choice('credit','转额度 '+yen(sum(cost)))+'</aside>'+
 directionsHtml(d.routes[t]?.[v]))
 }).join('')
}
function editDay(i){modal(md(S.days[i].date)+' · 逐日调整',mealOptions(i)+btn('完成调整','pop.close()','primary wide'))}
function chosenRows(editable){
 return selected().map(i=>{let d=S.days[i];return line('<b>'+md(S.days[i].date)+'</b>'+pair(i).map((v,t)=>{
 let orig=saved(i,t)?.choice||'',x=S.days[i].menu[t]?.find(y=>y.id===v);
 return '<small>'+slot(t)+' · '+title(v)+(x?' '+dish(x):'')+(x&&t===0?' · '+d.routes[t][v].map(z=>esc(z[0])).join(' / '):'')+(orig&&v===orig?'（保留）':orig&&orig!==v?'（修改）':'')+'</small>'
 }).join('')+missing(i),editable?btn('调整','editDay('+i+')','link'):'')}).join('')
}
function bill(){
 let fee=0,credit=0,items=[];for(let i of selected()){
 let d=S.days[i];pair(i).forEach((v,t)=>{
 let a=saved(i,t),cost=d.cost[t];if(v&&v!=='no'){fee+=v===a?.choice?a.personal:cost[0];if(v==='credit')credit+=v===a?.choice?a.personal+a.subsidy:sum(cost)}
 if(v&&v!==a?.choice)items.push({date:d.date,slot:t,rev:d.rev,version:a?.version||0,choice:v,cost})})}
 return {fee,credit,items}
}
function submitMeals(){
 let b=bill();modal('确认报餐',chosenRows(false)+'<p>所选日期个人应缴 '+yen(b.fee)+' · 对应额度 '+yen(b.credit)+'</p><small>包含保留项。各餐次截止后不能再修改，未取餐仍正常计费。</small>',()=>commitAction('book',{items:b.items},()=>{for(let i of selected()){delete draft[i];delete skips[i]}if(batch){index=picks[0];batch=false}}),'确认提交')
}
function mealPanel(){
 let d=S.days[index],b=bill(),h='<h2>'+btn(batch?'返回单日':'批量报餐','toggleBatch()','right link',!S.active)+(batch?'批量报餐':md(d.date)+' · 周'+'一二三四五六日'[index])+'</h2>'+dates();
 let body=!S.active?card('停餐中','历史报餐和商城仍可使用。'):batch?card(btn('全选可报日','picks=S.days.map((x,i)=>i).filter(canBook);draw()','link right')+'统一设置',combos(S.pref)+'<aside>'+btn('使用偏好','fill(S.pref)')+btn('填入选中日期',"fill([val('sel0'),val('sel1')])",'primary',!picks.length)+'</aside><small>只填尚未操作的餐次，已提交的选择将保留。</small>')+card('逐日核对',chosenRows(true)||'暂无可选日期'):'<section>'+ (d.locked?'已截单 · 仅可查看':d.state==='开放'?md(d.cutoff.slice(0,10))+' '+d.cutoff.slice(11,16)+' 截止 · 到时不可修改':esc(d.state))+'</section>'+missing(index)+mealOptions(index);
 return [h,body,'<div><span>个人应缴 <b>'+yen(b.fee)+'</b><small>对应额度 '+yen(b.credit)+'</small></span>'+btn(b.items.length?'提交 '+(batch?picks.length+' 天':md(d.date)):!batch&&d.locked?'已截单':'暂无变更','submitMeals()','primary',!b.items.length||!S.active)+'</div>']
}
function cartCost(){
 let items=S.products.filter(g=>cart[g.id]>0),total=sum(items.map(g=>g.price*cart[g.id])),used=Math.min(total,S.balance);
 return {items,total,used}
}
function qty(id,n){let g=S.products.find(x=>x.id===id);cart[id]=Math.max(0,Math.min(g.stock??999,(cart[id]||0)+n));draw()}
function shopPanel(){
 let b=cartCost(),cats=['全部',...new Set(S.products.map(p=>p.category))];
 return ['<h2>额度商城</h2>可用 <b class="num">'+yen(S.balance)+'</b>　待生效 '+yen(S.pending),
 '<div class="tabs">'+cats.map((c,i)=>btn(esc(c),'category('+i+')',filter===c?'on':'')).join('')+'</div>'+
 (S.products.filter(g=>filter==='全部'||g.category===filter).map(g=>card(photo(g.image)+esc(g.name),'<small>'+esc(g.description)+' '+esc(g.pickup)+'</small>'+line('<b>'+yen(g.price)+'</b> · '+(g.stock===null?'不限量':'余 '+g.stock),btn('−','qty('+g.id+',-1)')+' '+(cart[g.id]||0)+' '+btn('＋','qty('+g.id+',1)')))).join('')||card('暂无商品',''))+card('我的兑换订单',orderRows(false)),
 '<div><span>合计 <b>'+yen(b.total)+'</b><small>抵扣 '+yen(b.used)+' · 自付 '+yen(b.total-b.used)+'</small></span>'+btn('兑换','checkout()','primary',!b.total)+'</div>']
}
function category(i){filter=['全部',...new Set(S.products.map(p=>p.category))][i];draw()}
function checkout(){
 let {items,total,used}=cartCost();modal('确认兑换',items.map(g=>line(esc(g.name)+' × '+cart[g.id],yen(g.price*cart[g.id]))).join('')+'<p>抵扣 '+yen(used)+'，自付 '+yen(total-used)+'，剩余 '+yen(S.balance-used)+'</p><small>提交后需联系管理员取消。过期额度不返还。</small>',()=>commitAction('buy',{total,used,cart:Object.fromEntries(items.map(g=>[g.id,cart[g.id]]))},()=>cart={}))
}
function orderRows(admin){
 return S.orders.map(o=>'<div class="entry"><b>#'+o.id+' '+esc(o.person)+'</b>　<span class="tag">'+o.status+'</span><p>'+o.lines.map(x=>esc(x.name)+' × '+x.n).join('、')+'</p><small>总额 '+yen(o.total)+' · 抵扣 '+yen(o.used)+' · 差额 '+yen(o.extra)+(o.refund?' · 已退 '+yen(o.refund):'')+'</small><p>'+esc(o.note)+'</p>'+
 (!admin&&o.status==='待确认收款'?'<p>'+esc(S.config.payment)+photo(S.config.qr)+'</p>':'')+
 (admin&&!['已取消','已取货'].includes(o.status)?'<aside>'+(o.status==='待通知'?'<label><input type="checkbox" class="tiny" name="send" value="'+o.id+'">通知取货</label>':btn(o.status==='已通知'?'确认取货':'确认收款','orderAction('+o.id+',false)','primary'))+btn('取消订单','orderAction('+o.id+',true)')+'</aside>':'')+'</div>').join('')||'暂无兑换记录'
}
function minePanel(){
 return ['<h2>'+esc(S.name)+' · '+esc(S.dept)+'</h2>'+picker(),card('常用选择',combos(S.pref)+btn('保存偏好',"commitAction('pref',{choices:[val('sel0'),val('sel1')]})",'wide'))+
 card(btn('全部已读',"commitAction('read',{})",'link right')+'站内消息',S.notices.map(n=>'<p>'+(n.seen?'':'● ')+esc(n.message)+'</p>').join('')||'暂无通知')+
 card('月度应缴 '+yen(sum(S.history.map(a=>a.personal))),S.history.map(a=>line(md(a.date)+' '+slot(a.slot)+' · '+(a.choice?title(a.choice):'已取消')+(Number(a.choice)>0?directionsHtml(a.snapshot.route):''),yen(a.personal))).join('')||'暂无记录')+
 card('额度流水',S.ledger.map(e=>line(esc(e.kind)+' '+esc(e.note),yen(e.value))).join('')||'本月无变动')+card('兑换记录',orderRows(false))+card('账号',btn('退出登录','logout()','wide')),'']
}


