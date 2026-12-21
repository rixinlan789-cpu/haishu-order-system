window.addEventListener('unhandledrejection',e=>{tip(e.reason?.message||'连接失败，请重试')});
(async()=>{
 boot=await api('boot');week=monday(add(boot.today,1));month=boot.today.slice(0,7);
 if(boot.signed)await refresh(true);else loginDemo()
})()

