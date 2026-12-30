let state,view='work',filter=0,query='',editing,focusJob,previous,exportItem,token
let watching=null,busy=false,toastTimer,noteTimer,dirty=false,polling=false
const dialog=$('dialog'),app=$('app')
const api=async (name,args={})=>{
 const p={task:state?.id,revision:state?.revision,...args}
 const r=await window.pywebview.api.command(name,p)
 if(!r.ok)throw Error(r.message)
 return r.data
}
const generate=(action,params)=>api(action,{...params,consent:true,
 op:Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('')})
function toast(msg){
 clearTimeout(toastTimer)
 $('toast').textContent=msg
 toastTimer=setTimeout(()=>$('toast').textContent='',3600)
}
function error(e){
 const message=e.message||'操作未完成，请重试'
 const box=$('error')
 if(dialog.open&&box){box.textContent=message;box.scrollIntoView({block:'nearest'})}
 else toast(message)
}

const cache=new Map()
const observer=new IntersectionObserver(entries=>{
 for(const row of entries)if(row.isIntersecting){
   const el=row.target
   observer.unobserve(el)
   const key=el.dataset.file+('large' in el.dataset?':l':':s')
   if(cache.has(key)){el.src=cache.get(key);continue}
   api('preview',{file:el.dataset.file,large:'large' in el.dataset}).then(url=>{
     if(cache.size>95)cache.delete(cache.keys().next().value)
     cache.set(key,url)
     el.src=url
   }).catch(()=>el.parentElement?.classList.add('missing'))
 }
})
function photos(root){root.querySelectorAll('img[data-file]').forEach(el=>observer.observe(el))}
function render(){
 const valid=new Set(chosenGroups().map(g=>g.id))
 for(const id of checkedItems)if(!valid.has(id))checkedItems.delete(id)
 const old=$('table')?.scrollTop||0
 const warning=state.paused?`<div class="alertbox between">已暂停新提交。请核对剩余任务和设置，再决定是否继续。${link('outputs','查看队列')}</div>`:
 state.jobs.some(j=>['unknown','failed','download_failed'].includes(j.state))&&!galleryMode()?`<div class="alertbox between">有生成记录需要处理。${link('outputs','查看结果')}</div>`:''
 observer.disconnect()
 app.innerHTML=header()+warning+(galleryMode()?gallery():workbench())+'</main>'
 syncChecks()
 if($('table'))$('table').scrollTop=old
 photos(app)
 if(dialog.open)photos(dialog)
}
function close(){
 dialog.close()
 dialog.innerHTML=''
 watching=null
}
function modal(title,body,footer='',width=490){
 watching=null
 dialog.style.width=`min(94vw,${width}px)`
 dialog.innerHTML=`<div class="dhead between"><h2>${title}</h2>${closeButton()}</div><div class="dbody">${body}</div><div role="alert" class="error" id="error"></div>${footer?`<div class="dfoot">${footer}</div>`:''}`
 if(!dialog.open)dialog.showModal()
 dialog.scrollTop=0
 photos(dialog)
}
function resetView(){
 checkedItems.clear()
 view='work';filter=0;query='';cache.clear()
}
async function refresh(){
 state=await api('state')
 render()
}
async function done(msg){
 close()
 await refresh()
 if(msg)toast(msg)
}
async function storeNote(){
 clearTimeout(noteTimer)
 if(!dirty||!$('note'))return
 const common=$('note').value
 await api('update',{fields:{common}})
 state.common=common
 state.revision++
 dirty=$('note')?.value!==common
}
async function watch(jid){
 await refresh()
 const j=job(jid)
 if(!j)return close()
 if(active(j)){
   modal(types[j.kind]+' · '+esc(j.snapshot.name),`<div class="blank">${icon('LoaderCircle',30,'spin')}${state.paused&&j.state==='queued'?'队列已暂停，请前往生成结果继续。':labels[j.state]}<small>关闭窗口后仍会保留任务，可在生成结果中查看。</small></div>`,btn('outputs','查看生成结果'))
   watching=jid
 }else if(!j.available)modal('生成记录',jobActions(j),btn('outputs','查看生成结果'))
 else if(j.kind==='sample')showSample(j)
 else compare(j.item,j.id)
}
async function poll(){
 if(busy||polling||!state||!state.jobs.some(active))return
 polling=true
 try{
   const next=await api('state')
   if(busy||next.id!==state.id||next.revision!==state.revision)return
   if(JSON.stringify(next.jobs)!==JSON.stringify(state.jobs)||next.paused!==state.paused){
     state=next
     if(galleryMode()||(!dirty&&document.activeElement!==$('note')&&document.activeElement!==$('q')))render()
     if(watching&&!active(job(watching)))await watch(watching)
   }
 }catch(e){error(e)}finally{polling=false}
}
async function handle(a,id,extra){
 if(a==='unzoom')return $('zoom').close()
 if(a==='close')return close()
 if(a==='zoom'){
   const url=await api('preview',{file:id,full:true})
   const j=job(id)
   const buttons=j?.available&&state.selected[j.item]===id?btn('redo:'+j.item,'重做','RefreshCw')+primary('export:'+j.item,'保存单张','Download'):''
   $('zoom').style.width='min(94vw,1100px)'
   $('zoom').innerHTML=`<div class="dhead between"><h2>${esc(j?.snapshot.name||'放大查看')}</h2>${closeButton('unzoom')}</div><img class="big" alt="图片预览" src="${url}"><div class="dfoot">${buttons}${btn('unzoom','返回')}</div>`
   return $('zoom').showModal()
 }
 if($('zoom').open)$('zoom').close()
 switch(a){
 case 'back':case 'outputs':
   view=a==='outputs'?'gallery':'work';window.scrollTo(0,0);return done()
 case 'history': {
   const list=await api('history')
   return modal('历史任务',`<div class="stack">${list.map(t=>`<div class="history row"><div class="grow"><b>${esc(t.title)}</b><br><small>${esc(t.updated)} · ${t.count} 张成品${t.waiting?' · 等待 '+t.waiting:''}</small></div>${link('clone:'+t.id,'复用设置')}${btn('open:'+t.id,'打开')}</div>`).join('')}</div>`,newTaskButton(),630)
 }
 case 'new':case 'open':case 'clone':
   await api(a,{id});resetView();return done()
 case 'rename':
   modal('修改任务名称',`<input id="titleIn" value="${esc(state.title)}" maxlength="100">`,foot('saveTitle'));return $('titleIn').select()
 case 'saveTitle':await api('update',{fields:{title:$('titleIn').value.trim()}});return done()
 case 'prefs':return settings()
 case 'guide':case 'balance':case 'recharge':return api('settings.'+a)
 case 'folderSettings':$('folder').textContent=await api('settings.folder');return
 case 'skip':await api('settings.skip');return done()
 case 'probe':{
   const key=$('key').value
   const status=$('status')
   $('error').textContent=''
   status.textContent='正在查询模型列表…'
   try{
     status.textContent=await api('settings.test',{key})
   }catch(e){
     status.textContent='测试未完成'
     throw e
   }
   return
 }
 case 'saveSettings':
   await api('settings.save',{key:$('key').value});return done('设置已保存')
 case 'clearKey':return modal('清除本机密钥','已提交的任务可能无法继续查询，已有素材和成品会保留。',foot('confirmClear','确认清除'))
 case 'confirmClear':await api('settings.clear');return done('已清除密钥')
 case 'style':await api('update',{fields:{mode:+id}});return done()
 case 'model':case 'size':await api('update',{fields:{[a]:$(a).value}});return done()
 case 'explain':return modal('还原程度',modes.map((m,i)=>`<p class="soft"><b>${m}</b>　${descriptions[i]}</p>`).join('<br>')+'<p class="help">生成后请检查产品形状、包装、商标与文字。</p>')
 case 'template':{
   const file=await api('template')
   if(file)toast('已保存 '+file+'，请替换表内示例行')
   return
 }
 case 'photos':return modal('上传产品图',`<div class="col"><p>图片文件名用作产品名，支持 JPG、PNG 和 WebP，每张不超过 10 MB。也可拖入文件夹。</p>
 <small>仅处理本地副本，校正图片方向、去除元数据，原文件保持不变。</small>${primary('images','选择图片 · 可多选','ImagePlus')}${btn('folder','选择整个文件夹','Images')}</div>`)
 case 'images':case 'reference':case 'folder':case 'replace':{
   if(await api(a,{id})){filter=0;query='';await done('已导入，原文件保持不变')}
   return
 }
 case 'sheet': {
   const p=await api('sheet')
   if(!p)return
   token=p.token
   return modal('核对 Excel',`<div class="col"><div class="soft"><b>${esc(p.filename)}</b><p>${esc(p.sheet)} · ${p.count} 行</p></div>
   <p>新增 ${p.added} 行，变化 ${p.changed} 行，移除 ${p.removed} 行。</p>
   ${state.filename||p.edited?`<div class="alertbox">确认后将替换旧表，影响 ${p.edited} 条手工修正或补填。图片保留，可撤销。</div>`:'请确认已替换模板中的示例行。'}</div>`,foot('apply',state.filename?'确认替换':'确认导入'))
 }
 case 'apply':await api('apply',{token});filter=0;query='';return done('已导入文案')
 case 'clear':case 'filter':filter=+id||0;query='';render();$('table').scrollTop=0;return
 case 'edit':case 'single':return edit(group(id),extra)
 case 'saveEdit':{
   const chosen=group($('pick')?.value)
   await api('edit',{image:editing.im?.id||chosen?.images[0]?.id,row:editing.r?.id||chosen?.rows[0]?.id,
                    name:$('ename').value,copy:$('ecopy').value,note:$('extra').value})
   filter=0;query='';return done('已保存修改')
 }
 case 'exclude':await api('exclude',{id});return done('已从任务排除，可撤销')
 case 'undo':await api('undo');filter=0;query='';return done('已撤销上次素材修改')
 case 'trial':return trial(id)
 case 'clearChecks':checkedItems.clear();updateChecks();return
 case 'batchEditor':return batchEditor()
 case 'discardBatch':return showSample(focusJob,true)
 case 'saveBatch':return saveBatchPrompts()
 case 'sample':case 'propose':return submitEditor()
 case 'sampleView':return showSample(job(id))
 case 'approve':{
   await generate('approve',{id:focusJob.id,items:chosenGroups().map(g=>g.id),overrides:batchPrompts})
   checkedItems.clear()
   view='gallery';return done('样图已采用')
 }
 case 'pause':case 'resume':case 'cancelNow':
   await api(a==='cancelNow'?'cancel':a);return done()
 case 'cancel':return modal('取消剩余任务','只取消尚未提交的请求，已提交的会继续取回。',foot('cancelNow','取消剩余'))
 case 'reconcile':await api('reconcile',{id});view='gallery';return done('正在查询原任务')
 case 'retry':{
   const j=job(id)
   if(!state.configured)return settings()
   const details=await api('retry.details',{id})
   return modal('确认重新生成 · '+esc(j.snapshot.name),`<div class="stack">${pre(details)}
    <div class="alertbox">${j.state==='failed'?'将重试上次请求。':'请先在百炼核对原任务。重新生成可能重复提交，产生额外用量。'}${privacy}</div>
    <small>${esc(j.created)} UTC · ${esc(j.remote||j.request||'未取得编号')}</small></div>`,foot('retryNow:'+id,'已核对，重新生成 1 张'))
 }
 case 'retryNow':await generate('retry',{id,confirmed:true});return done()
 case 'redo':case 'regenerate':return startEditor(a,id)
 case 'which':return switchEditor($('which').value,'fresh')
 case 'source':return switchEditor(editor.id,id)
 case 'defaultText':
   if(customText()!==null)editor.last.set(promptKey(),customText())
   return showText()
 case 'customText':return showText(customText()??editor.last.get(promptKey())??'')
 case 'fillText':return showText(editor.info.text)
 case 'quick':return quickText(+id)
 case 'reuse':return showText(job(id).snapshot.custom??job(id).snapshot.redo)
 case 'versions':return versions(id)
 case 'compare':return compare(id,extra)
 case 'revise':return startEditor('redo',focusJob.item,[],focusJob.snapshot)
 case 'accept':
   await api('choose',{id:focusJob.item,version:focusJob.id,current:previous});return done('已采用 '+versionLabel(focusJob))
 case 'export':return exportForm(id)
 case 'exportNow':{
   const r=await api('export',{id:exportItem,allowStale:!!$('allowStale')?.checked})
   return modal('已导出 '+r.saved.length+' 张',`<div class="stack"><div class="soft">${esc(r.folder)}</div>${pre(r.saved.join('\n'))}${r.failed.length?`<div class="alertbox">未导出 ${r.failed.length} 项${pre(r.failed.join('\n'))}</div>`:''}</div>`,btn('close','完成'))
 }
 }
}
async function execute(action){
 if(busy)return
 busy=true
 document.body.classList.add('busy')
 try{
   await storeNote()
   await handle(...action.split(':'))
 }catch(e){error(e)}
 finally{document.body.classList.remove('busy');busy=false}
}
document.addEventListener('click',e=>{
 const el=e.target.closest('[data-a]')
 if(el&&!el.disabled)execute(el.dataset.a)
})
document.addEventListener('input',e=>{
 if(e.target.id==='q'){
   query=e.target.value;$('table').innerHTML=tableBody();$('table').scrollTop=0;syncChecks();photos($('table'))
 }else if(e.target.id==='note'){
   dirty=true;clearTimeout(noteTimer)
   noteTimer=setTimeout(()=>execute('saveNote'),350)
 }
})
function updateChecks(){
 syncChecks()
 $('batchActions').innerHTML=batchActions()
}
document.addEventListener('change',e=>{
 const el=e.target
 if(el.id==='checkAll'||el.dataset.item){
   const ids=el.id==='checkAll'?visibleGroups().filter(g=>!g.errors.length).map(g=>g.id):[el.dataset.item]
   for(const id of ids)el.checked?checkedItems.add(id):checkedItems.delete(id)
   return updateChecks()
 }
 if(['size','model','which'].includes(el.id))execute(el.id)
 if(el.id==='oneModel')editor.model=el.value
 if(el.id==='pick'){
   const g=group(el.value)
   const im=editing.im||g?.images[0], r=editing.r||g?.rows[0]
   $('ename').value=im?.name||editing.g.name
   $('ecopy').value=r?.copy||''
   $('extra').value=r?.note||''
   $('candidate').innerHTML=g?`<div class="soft row">${thumb(im)}${pre(r?.copy)}</div>`:''
   photos($('candidate'))
 }
})
dialog.addEventListener('cancel',e=>{e.preventDefault();if(!busy)close()})
document.addEventListener('dragover',e=>{e.preventDefault();if(!dialog.open)document.body.classList.add('drag')})
document.addEventListener('dragleave',()=>document.body.classList.remove('drag'))
document.addEventListener('drop',e=>{
 e.preventDefault();document.body.classList.remove('drag')
 if(dialog.open||busy||galleryMode())return toast('请先返回工作台再拖入产品图')
 window.chrome.webview.postMessageWithAdditionalObjects('FilesDropped',e.dataTransfer.files)
})
window.filesImported=async message=>{filter=0;query='';await refresh();toast(message)}
window.addEventListener('pywebviewready',async()=>{
 try{
   await refresh()
   if(state.first)settings()
   else if(state.paused||state.jobs.some(j=>j.state==='unknown'))modal('上次任务尚未结束','已暂停未提交的产品。请先核对进度和原任务，再决定是否继续。',btn('close','稍后处理')+primary('outputs','查看结果'))
   setInterval(poll,1100)
 }catch(e){error(e)}
},{once:true})
