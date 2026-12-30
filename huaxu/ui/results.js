const summary = s => `<div class="soft"><b>${esc(s.name)} · ${modes[s.mode]} · ${esc(s.size.replace('*',' × '))}</b>${pre(s.copy)}<small>${esc([s.common,s.note].filter(Boolean).join(' · ')||'无补充要求')}</small></div>`
const versionLabel = j => 'V'+j.seq
function showSample(j,keep=false){
 if(!keep){batchPrompts={};skipBatch=false}
 const rest = good().filter(g=>g.id!==j.item)
 const skipped = issues().map(g=>g.name||'未命名')
 const snap=j.snapshot
 focusJob=j
 modal('确认样图',`<div class="samplebody"><div class="two"><div><h3>原参考图</h3>${photo(snap.reference)}</div><div><h3 class="hero">${icon('Sparkles')}样图预览</h3>${photo(j.id)}</div></div>
 <div class="row">${photo(snap.product,true)}<div class="grow">${snap.custom?`<b>${esc(snap.name)} · 自定义提示词</b>`:summary(snap)}${promptRecord(j)}</div></div>
 <div class="between">${link('trial:'+j.item,'换产品或重新试生成','RefreshCw')}<small>请逐字核对中文、包装与标识</small></div>
 ${j.stale?'<div class="alertbox">素材或设置已改变，请重新试生成。</div>':
 `<div class="soft scroll">样图计入成品。${rest.length?`另提交 ${rest.length} 张，使用 ${modelLabel(state.model)}，每张使用参考图及对应产品原图。样图的自定义提示词不会套用到其他产品。<br>${esc(rest.map(g=>g.name+(g.id in batchPrompts?'（自定义）':'')).join('、'))}<br>${link('batchEditor','逐张查看或修改提示词','PencilLine')}`:'无需再次提交。'}</div>
 ${skipped.length?`<div class="alertbox">跳过 ${skipped.length} 项　${esc(skipped.join('、'))}<br><label><input type="checkbox" id="skipIssues" ${skipBatch?'checked':''}> 仅生成已匹配产品</label></div>`:''}`}</div>`,
 btn('close',skipped.length?'返回修正':'返回核对')+primary('approve',rest.length?`采用样图，生成剩余 ${rest.length} 张`:'采用并保存','Check',j.stale),775)
}

function jobActions(j){
 if(!j)return ''
 const retry=!j.successor&&['failed','unknown','download_failed'].includes(j.state)
 const reconcile=j.remote&&['unknown','download_failed'].includes(j.state)
 return `<div class="stack"><div class="buttons"><span class="tag ${retry?'alert':''}">${types[j.kind]} · ${labels[j.state]}</span>
 ${reconcile?link('reconcile:'+j.id,j.state==='download_failed'?'重新下载':'查询原任务'):''}
 ${retry?link('retry:'+j.id,j.state==='failed'?'重试':'核对后重新生成'):''}</div>
 ${j.error?`<small>${esc(j.error)}</small>`:''}
 ${retry?`<small>${esc(j.created)} UTC · ${esc(j.remote||j.request||'未取得编号')}</small>`:''}</div>`
}

function gallery(){
 const latest = new Map()
 for(const j of state.jobs){
   if(j.kind==='sample'&&!j.approved&&j.state==='succeeded')continue
   if(!latest.has(j.item))latest.set(j.item,j)
 }
 const samples = state.jobs.filter(j=>j.kind==='sample'&&!j.approved&&j.available)
 const pending=state.jobs.filter(j=>j.state==='queued').length
 const total = Object.values(state.progress).reduce((a,b)=>a+b,0)
 const controls=(pending||state.paused?btn(state.paused?'resume':'pause',state.paused?'继续':'暂停',state.paused?'Play':'Pause'):'')+
 (pending?btn('cancel','取消剩余'):'')
 const cards = Array.from(new Set([...Object.keys(state.selected),...latest.keys()])).map(id=>{
   const current=adopted(id), last=latest.get(id)||current
   const candidate=last.id!==current?.id && last.available && last.seq>(current?.seq||0)
   const v=current||last
   return `<div class="card">${current?.available?photo(current.id):`<div class="art waiting">${icon(active(last)?'LoaderCircle':'ImageOff',24,active(last)?'spin':'')}${current?'本地文件缺失':labels[last.state]}</div>`}
    <div class="between caption"><h3 title="${esc(v.snapshot.name)}" class="elide">${esc(v.snapshot.name)}</h3>
    ${current?`<div class="row">${btn('versions:'+id,versionLabel(current),'History','vlink')}${link('redo:'+id,'重做','RefreshCw')}</div>`:''}</div>
    ${current?.stale?`<div class="buttons"><span class="tag alert">待更新</span>${link('regenerate:'+id,'按最新素材更新')}</div>`:''}
    ${candidate&&current?link(`compare:${id}:${last.id}`,'对比候选版本 '+versionLabel(last)):''}
    ${!last.available?jobActions(last):''}
    ${current&&!current.available&&current.id!==last.id?jobActions(current):''}
   </div>`
 }).join('')
 return `<section class="panel results"><div class="widebody">
 <div class="between"><h2>${icon('Images',20)}生成结果 <small>已保存 ${completed()} 张</small></h2>
 <div class="row result-actions">${controls}${btn('back','返回素材','ArrowLeft')}${primary('export','导出 '+completed()+' 张','Download',!completed())}</div></div>
 ${total?`<div class="progress"><div style="width:${100*state.progress['已完成']/total}%"></div></div><div class="summary">${Object.entries(state.progress).map(([k,n])=>`<span>${k} <b>${n}</b></span>`).join('')}</div>`:''}
 ${state.skipped.length?`<div class="alertbox">本批已跳过　${esc(state.skipped.join('、'))}</div>`:''}
 ${samples.length?`<div class="soft buttons">未采用的样图 ${samples.map(j=>link('sampleView:'+j.id,esc(j.snapshot.name)+(j.stale?' · 已过期':' · 查看'))).join('')}</div>`:''}
 ${cards?`<div class="tip">${icon('Info')}点击图片放大核对，重做后可对比版本。导出只包含已采用的成品。</div><div class="gallery">${cards}</div>`:
 `<div class="blank">${icon('Images',34)}${samples.length?'采用样图后即可在这里查看成品':'还没有成品，先回到工作台试生成一张样图。'}${link('back','返回工作台')}</div>`}</div></section>`
}

function compare(id,jid){
 const current=adopted(id), v=job(jid)
 if(!current||!v)return
 focusJob=v
 previous=current.id
 const history=v.seq<current.seq
 modal('对比版本 · '+esc(v.snapshot.name),`<div class="two comparison"><div><h3>当前版本 ${versionLabel(current)}</h3>${photo(current.id)}</div>
 <div><h3 class="hero">${history?'历史版本':'候选版本'} ${versionLabel(v)}</h3>${photo(v.id)}</div></div>
 <div class="soft revision-copy"><b>${types[v.kind]} · ${esc(v.created)} UTC</b>${promptRecord(v)}</div>`,
 (v.kind==='redo'?link('revise','修改提示词','PencilLine'):'')+'<span class="grow"></span>'+btn('close','保留当前版本')+primary('accept',history?'恢复此版本':'采用新版本','Check'),780)
}

function versions(id){
 const current=adopted(id)
 modal('版本记录 · '+esc(current.snapshot.name),`<div class="stack">${state.jobs.filter(j=>j.item===id&&j.seq&&(j.kind!=='sample'||j.approved)).map(j=>`<div class="history row">${photo(j.id,true)}
 <div class="grow"><b>${versionLabel(j)} · ${types[j.kind]}</b>${promptRecord(j)}<small>${esc(j.created)} UTC</small></div>
 ${!j.available?link('reconcile:'+j.id,'补下载'):j.id===current.id?'<span class="tag">当前版本</span>':link(`compare:${id}:${j.id}`,'对比')}</div>`).join('')}</div>`,btn('close','关闭'),550)
}

function exportForm(id){
 exportItem=id
 const outdated=Object.entries(state.selected).filter(([i,j])=>(!id||id===i)&&job(j)?.stale)
 modal('导出成品',`<div class="col"><p>每个产品保存一个已采用版本，遇到重名会自动加序号。</p>
 <div class="soft" id="folder">${esc(state.folder)}</div>${link('folderSettings','更换导出目录')}
 ${outdated.length?`<div class="alertbox">待更新　${esc(outdated.map(([,j])=>job(j).snapshot.name).join('、'))}<br><label><input type="checkbox" id="allowStale"> 一并导出这些旧版</label></div>`:''}</div>`,foot('exportNow','确认导出'))
}
