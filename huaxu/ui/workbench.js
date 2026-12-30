const $ = id => document.getElementById(id)
const esc = s => String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const icon = (name,n=17,extra='') => `<svg aria-hidden="true" class="${extra}" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${icons[name]}</svg>`
const btn = (action,label,ic='',cls='btn',disabled=false) => `<button type="button" data-a="${action}" class="${cls}" ${disabled?'disabled':''}>${ic?icon(ic):''}${label}</button>`
const link = (a,label,ic='') => btn(a,label,ic,'link')
const primary = (a,label,ic='',disabled=false) => btn(a,label,ic,'btn primary',disabled)
const newTaskButton = () => primary('new','新建任务','Plus')
const closeButton = (action='close') => `<button aria-label="关闭" class="square" data-a="${action}">${icon('X',20)}</button>`
const foot = (a,label='保存') => btn('close','取消')+primary(a,label)
const field = (label,html) => `<label class="field">${label}${html}</label>`
const pre = text => `<div class="pre">${esc(text)}</div>`
const modes = ['高度还原','智能适配','创意发挥']
const descriptions = ['尽量保留参考图的构图、配色和排版。','保留参考图风格，根据产品调整配色与布局。','借鉴参考图的氛围，尝试全新的构图。']
const option = (value,label,selected) => `<option value="${value}" ${value===selected?'selected':''}>${esc(label)}</option>`
const checkedItems = new Set()
const chosenGroups = () => state.groups.filter(g=>!g.errors.length && checkedItems.has(g.id))
const issues = () => state.groups.filter(g=>g.errors.length)
const group = id => state.groups.find(g=>g.id===id)
const job = id => state.jobs.find(j=>j.id===id)
const adopted = id => job(state.selected[id])
const completed = () => Object.values(state.selected).filter(id=>job(id)?.available).length
const active = j => ['queued','submitting','remote_pending','downloading'].includes(j.state)
const labels = {queued:'等待中',submitting:'正在提交',remote_pending:'生成中',downloading:'正在下载',succeeded:'已完成',failed:'失败',canceled:'已取消',unknown:'结果待核对',download_failed:'保存失败'}
const types = {sample:'样图',batch:'批量生成',update:'按最新素材更新',redo:'重做'}
const galleryMode = () => view==='gallery'
const photo = (fid,small=false) => fid?
  `<button aria-label="放大查看" data-a="zoom:${fid}" class="art ${small?'photo':''}"><img alt="" data-file="${fid}" ${small?'':'data-large'}>${small?'':`<i class="zoom">${icon('Expand',16)}</i>`}</button>`:
  `<div class="miss">${icon('ImageOff',20)}</div>`
const thumb = im => photo(!im?.errors.length && im?.file,true)

function header(){
 return `<header class="nav"><div class="navin"><div class="brand row">${$('logo').innerHTML}画序<b>AI 批量排版</b></div>
 <div class="switch">${btn('back','单页工作台','PanelsTopLeft',galleryMode()?'':'current')}${btn('outputs','生成结果 '+completed(),'Images',galleryMode()?'current':'')}</div>
 <div class="row tools">${btn('history','历史任务','History','')}<span class="divider"></span>${btn('prefs','设置','Settings','')}</div></div></header>
 <main><div class="between task"><div class="row name"><h1>${esc(state.title)}</h1><button aria-label="修改任务名" class="square" data-a="rename">${icon('PencilLine',16)}</button></div>
 <div class="row"><small class="quiet">${state.configured?esc(state.status):'未配置密钥'}</small>${newTaskButton()}</div></div>`
}

const modelLabel = model => model.endsWith('-pro')?'千问图像 2.1 Pro':'千问图像 2.1 Turbo'
const modelMenu = (id,value) => `<select class="frame" id="${id}" aria-label="生成模型">${['qwen-image-2.1-turbo','qwen-image-2.1-pro'].map(m=>option(m,modelLabel(m),value)).join('')}</select>`
function config(){
 const ref = state.ref
 const frames = [['','跟随参考图'],['960*1280','竖版 3∶4'],['1024*1024','方形 1∶1'],['1280*720','横版 16∶9'],['720*1280','竖版 9∶16']]
 return `<aside class="panel config">
 <header class="between"><h2>${icon('LayoutTemplate',19)}参考图</h2>${ref?btn('reference','更换图片','Replace','text'):''}</header>
 ${ref?photo(ref.file):btn('reference',`${icon('ImagePlus',29)}<b>上传参考图</b><small>用一张海报确定整批风格</small>`,'','art pick')}
 <div class="setting"><h3>还原程度 ${btn('explain',icon('CircleHelp',15),'','hint')}</h3>
 <div class="segments">${modes.map((m,i)=>btn('style:'+i,m,'',i===state.mode?'chosen':'')).join('')}</div><p class="help">${descriptions[state.mode]}</p></div>
 <div class="setting framebox row"><h3>生成模型</h3>${modelMenu('model',state.model)}</div>
 <div class="setting framebox row"><h3>输出画幅</h3><select class="frame" id="size" aria-label="输出画幅">${frames.map(([v,label])=>option(v,label+((v||(!state.size&&state.sizeText))?` · ${(v||state.sizeText).replace('*',' × ')}`:''),state.size)).join('')}</select></div>
 <div class="setting"><h3>公共补充要求<small>选填</small></h3><div class="note"><textarea id="note" aria-label="公共补充要求" placeholder="例如，保留瓶身标识，整体明亮自然">${esc(state.common)}</textarea></div></div></aside>`
}

const visibleGroups = () => state.groups.filter(g=>(!filter||filter===(g.errors.length?2:1)) && g.name.includes(query.trim()))
function syncChecks(){
 const all=$('checkAll')
 if(!all)return
 const rows=$('table').querySelectorAll('[data-item]:enabled')
 let count=0
 for(const box of rows){
   box.checked=checkedItems.has(box.dataset.item)
   if(box.checked)count++
   box.closest('tr').classList.toggle('checked',box.checked)
 }
 all.disabled=!rows.length
 all.checked=!!rows.length && count===rows.length
 all.indeterminate=count>0 && count<rows.length
}
function tableBody(){
 const list = visibleGroups()
 if(!state.groups.length)return `<div class="blank"><div class="symbol">${icon('Layers3',31)}</div><p>添加产品图和 Excel 文案</p><span>图片文件名与产品名称相同时，画序会自动匹配。<br>可以直接把图片或文件夹拖到这里。</span>${link('template','下载 Excel 模板','FileDown')}</div>`
 if(!list.length)return `<div class="blank">${icon('Search',30)}没有符合条件的产品${link('clear','查看全部')}</div>`
 return `<table><colgroup>${[31,23,16,19,11].map(n=>`<col style="width:${n}%">`).join('')}</colgroup><thead><tr>
 <th><div class="row"><label class="check-all" title="全选或取消当前列表中的已匹配产品"><input type="checkbox" id="checkAll">全选</label>产品名称</div></th>
 ${['排版文案','补充要求','匹配状态','操作'].map(t=>`<th>${t}</th>`).join('')}</tr></thead><tbody>`+
 list.map(g=>{
   const bad = g.errors.length, im=g.images[0], r=g.rows[0]
   const info=[im?.original,r?.line?`第 ${r.line} 行`:r?'手填':''].filter(Boolean).join(' · ')
   return `<tr class="${bad?'warn':''}"><td><div class="prod row"><input type="checkbox" data-item="${g.id}" aria-label="选择${esc(g.name)}" ${bad?'disabled title="请先修正匹配问题"':''}>${thumb(im)}
   <div data-a="edit:${g.id}" class="grow"><b title="${esc(g.name)}">${esc(g.name||'未命名')}</b><small class="elide" title="${esc(info)}">${esc(info)}</small></div></div></td>
   <td data-a="edit:${g.id}"><div class="clip" title="${esc(r?.copy)}">${esc(r?.copy||'—')}</div></td>
   <td><div class="clip" title="${esc(r?.note)}">${esc(r?.note||'—')}</div></td>
   <td><span class="tag ${bad?'alert':''}" title="${esc(g.errors.join('、'))}">${icon(bad?'TriangleAlert':'CircleCheck',14)}${bad?esc(g.errors[0]):'已匹配'}</span></td>
   <td>${btn('edit:'+g.id,bad?'修正':'编辑','','link '+(bad?'fix':''))}</td></tr>`
 }).join('')+'</tbody></table>'
}

function workbench(){
 const n=issues().length
 return `<div class="workspace desktop">${config()}<section class="panel match">
 <header class="between intro"><h2>${icon('Layers3',20)}素材匹配</h2><div class="row">${btn('template','下载模板','FileDown','text')}${btn('photos','上传产品图','ImagePlus')}${btn('sheet','导入 Excel','FileSpreadsheet','btn file')}</div></header>
 <div class="meta between"><span>${state.imageCount} 张产品图　${state.filename?esc(state.filename+' · '+state.sheet):'未导入 Excel'} · ${state.rowCount} 行</span>${state.undo?btn('undo','撤销素材修改','RotateCcw','text'):''}</div>
 <div class="filters between"><div class="tabline">${['全部','已匹配','待处理'].map((k,i)=>btn('filter:'+i,`${k}<em class="${i===2&&n?'alert':''}">${[state.groups.length,state.ready,n][i]}</em>`,'',filter===i?'on':'')).join('')}</div>
 <label class="search row">${icon('Search',16)}<input aria-label="搜索产品名称" id="q" type="search" placeholder="搜索产品名称" value="${esc(query)}"></label></div>
 <div id="table" class="gridwrap">${tableBody()}</div>
 <footer id="batchActions" class="between actions">${batchActions()}</footer></section></div>`
}

function batchActions(){
 const n=issues().length, count=checkedItems.size
 const reason=!state.ref?'请上传参考图':!state.sizeText?'请选择可用画幅':!state.ready?'至少匹配 1 组素材':!count?'请勾选要生成的产品':!state.configured?'试生成前请设置密钥':''
 const sample=state.jobs.find(j=>j.kind==='sample'&&checkedItems.has(j.item)&&!j.approved&&j.available&&!j.stale)
 const pending=state.jobs.find(j=>j.kind==='sample'&&active(j))
 return `<div><div class="row total"><span aria-live="polite">已选 <b>${count}</b> / ${state.ready} 组</span>${count?link('clearChecks','清空选择'):''}${n?`<span class="warning">${n} 项待处理</span>`:''}</div>
 ${reason?`<div class="help">${reason}</div>`:''}</div>
 <div class="row controls wrap">${n?btn('filter:2','查看异常'):''}${sample?link('sampleView:'+sample.id,'查看样图'):''}
 ${pending?btn('outputs','查看进度','Clock3','btn primary large'):btn('trial','试生成样图','Sparkles','btn primary large',!state.ref||!count||!state.sizeText)}</div>`
}

function settings(){
 modal('设置',`<div class="col"><div class="soft"><b>阿里云百炼 · 北京</b><p>首次使用请创建北京地域的 API Key。密钥由当前 Windows 账户加密保存。</p>
 <div class="buttons console-links">${link('guide','获取 API Key')}${link('balance','查看余额')}${link('recharge','充值')}</div></div>
 ${field('API Key',`<input id="key" type="password" autocomplete="off" placeholder="${state.configured?'已保存，留空保持原密钥':'粘贴你的 API Key'}">`)}
 <div class="between"><span id="status">${esc(state.status)}</span>${btn('probe','测试连接')}</div><small>测试只查询模型列表，不生成图片。连接正常仍需具备生图权限。</small>
 <div class="between"><h3>默认导出目录</h3>${link('folderSettings','更换目录')}</div><div id="folder" class="soft">${esc(state.folder)}</div></div>`,
 (state.configured?link('clearKey','清除密钥'):'')+'<span class="grow"></span>'+btn('skip',state.first?'先整理素材':'关闭')+primary('saveSettings','保存'))
}

function edit(g,source){
 const conflict=g.images.length>1||g.rows.length>1
 if(conflict&&!source){
   modal('核对同名素材',`<div class="stack"><div class="alertbox">${esc(g.errors.join(' · '))}。请将多余记录改名或从任务排除。</div>`+
   [...g.images,...g.rows].map(v=>`<div class="history row">${v.file?thumb(v):icon('FileSpreadsheet')}<div class="grow">${esc(v.original||`第 ${v.line} 行`)}${pre(v.copy)}</div>${link(`single:${g.id}:${v.id}`,'编辑')}${link('exclude:'+v.id,'排除')}</div>`).join('')+'</div>')
   return
 }
 const im=source?g.images.find(a=>a.id===source):g.images[0], r=source?g.rows.find(a=>a.id===source):g.rows[0]
 const choices = conflict||im&&r?[]:issues().filter(q=>q!==g && (im?!q.images.length&&q.rows.length===1:!q.rows.length&&q.images.length===1))
 editing={g,im,r}
 modal(g.errors.length?'修正素材匹配':'编辑产品素材',`<div class="col">
 <div class="soft row">${im?thumb(im):icon('FileSpreadsheet',25)}<div class="grow">${esc(im?.original||g.name)}<br><small>${r?.line?esc(state.sheet)+` · 第 ${r.line} 行`:''}</small></div>
 ${im?link('replace:'+im.id,'替换图片'):link('images','补充图片')}</div>
 ${g.errors.length?`<div class="alertbox">${esc(g.errors.join(' · '))}</div>`:''}
 ${choices.length?field('关联未匹配的'+(im?'文案':'图片'),`<select id="pick">${option('','请选择','')}${choices.map(q=>option(q.id,`${q.name} · ${q.images[0]?.original||`第 ${q.rows[0].line} 行 · ${q.rows[0].copy}`}`)).join('')}</select><div id="candidate"></div>`):''}
 ${field('产品名称',`<input id="ename" value="${esc(g.name)}">`)}
 ${field('排版文案',`<textarea id="ecopy" rows="3" placeholder="只填写海报上要出现的文字">${esc(r?.copy)}</textarea>`)}
 ${field('补充要求 · 选填',`<textarea id="extra" rows="2">${esc(r?.note)}</textarea>`)}
 <div class="buttons">${im?link('exclude:'+im.id,'排除图片'):''}${r?link('exclude:'+r.id,'排除文案'):''}<small>仅修改当前任务，原文件保持不变。</small></div></div>`,foot('saveEdit','保存修改'),530)
}
