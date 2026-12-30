let editor, batchPrompts, skipBatch
const privacy = '请确认有权将所示图片和提示词提交至阿里云百炼。生成会消耗模型用量。'
const shortcuts = ['放大标题','文字上移','背景更亮']
const promptKey = () => editor.id+':'+editor.source
const customText = () => $('instruction')?.value ?? null
function rememberPrompt(){
 const key=promptKey()
 if(customText()!==null)editor.drafts.set(key,customText())
 else editor.drafts.delete(key)
}
function trial(id){
 const items=good()
 if(items.length)return startEditor('sample',items.find(g=>g.id===id)?.id||items[0].id,items)
}
function batchEditor(){
 skipBatch=!!$('skipIssues')?.checked
 const items=good().filter(g=>g.id!==focusJob.item)
 return startEditor('batch',items[0].id,items)
}
function saveBatchPrompts(){
 rememberPrompt()
 const next={}
 for(const g of editor.items){
   const text=editor.drafts.get(g.id+':fresh')
   if(text===undefined)continue
   if(!text.trim())throw Error('请填写「'+g.name+'」的自定义提示词，或切回默认提示词')
   next[g.id]=text
 }
 batchPrompts=next
 showSample(focusJob,true)
}
async function startEditor(kind,id,items=[],previousSnap=null){
 const current=['redo','regenerate'].includes(kind)?adopted(id):null
 const drafts=new Map()
 if(kind==='batch')for(const [key,value] of Object.entries(batchPrompts))drafts.set(key+':fresh',value)
 const source=previousSnap?.source||'fresh'
 const text=previousSnap?.custom??previousSnap?.redo
 if(text)drafts.set(id+':'+source,text)
 editor={kind,id,items,current,drafts,last:new Map(),source,model:previousSnap?.model||current?.snapshot.model||state.model}
 await drawEditor()
}
function editorArgs(){
 const {id,current,source,model,kind}=editor
 return current?{id,current:current.id,source,model,update:kind==='regenerate'}:{id}
}
async function drawEditor(){
 const {kind,id,items,current,source}=editor
 const info=await api('prompt.preview',editorArgs())
 editor.info=info
 const batch=kind==='batch', sample=kind==='sample', redo=kind==='redo'
 const title=batch?'核对剩余产品提示词':sample?'试生成样图':(redo?'重做 · ':'按最新素材更新 · ')+esc(current.snapshot.name)
 const chooser=items.length?`<label class="row">${batch?'剩余产品':'试生成产品'}<select class="frame" id="which">${items.map(g=>option(g.id,g.name+(editor.drafts.has(g.id+':fresh')?' · 自定义':''),id)).join('')}</select></label>`:''
 const sourceMenu=redo?`<div class="segments pairs">${['重新生成','局部调整'].map((v,i)=>btn('source:'+['fresh','local'][i],v,'',source===['fresh','local'][i]?'chosen':'')).join('')}</div>`:''
 const footer=batch?btn('discardBatch','取消修改')+primary('saveBatch','保存并返回样图','Check'):
   btn('close','取消')+(!state.configured?primary('prefs','设置密钥'):sample?primary('sample','试生成 1 张','Sparkles'):primary('propose','生成新版本','Sparkles'))
 const images=info.images.map(img=>`<div><h3>${esc(img.label)}${img.id===current?.id?' '+versionLabel(current):''}</h3>${photo(img.id)}</div>`).join('')
 modal(title,`<div class="stack composer">
 <div class="between wrap">${chooser||sourceMenu||'<b>使用最新素材</b>'}
 <div class="row">${current?modelMenu('oneModel',info.model):`<b>${modelLabel(info.model)}</b>`}<small>${esc(info.size.replace('*',' × '))}</small></div></div>
 <div class="compose-grid"><div>
 <div class="inputs ${source}">${images}</div>
 <p class="help">${source==='local'?'只发送当前成品，保留未调整的部分。':redo?'仅发送该版本的参考图和产品原图，不带入旧成品。':batch?'逐项切换产品可查看或修改提示词。':'自定义提示词仅用于这张样图。'}</p>
 </div><div id="promptArea"></div></div>
 <div class="tip">${icon('Info')}${batch?'保存后返回确认样图，采用样图时才会提交剩余产品。':privacy}</div></div>`,footer,892)
 showText(editor.drafts.get(promptKey()))
}
function showText(text){
 const custom=text!==undefined
 const old=state.jobs.find(j=>j.item===editor.id&&(j.snapshot.source||'fresh')===editor.source&&(j.snapshot.custom||j.snapshot.redo))
 $('promptArea').innerHTML=`<div class="stack">
 <div class="segments pairs">${btn('defaultText','默认提示词','',custom?'':'chosen')}${btn('customText','自定义提示词','',custom?'chosen':'')}</div>
 ${custom?`<div class="between wrap"><small>仅发送框内原文，${editor.source==='local'?'请说明要修改的部分。':'请写全上图文案。'}</small>${link('fillText','填入默认内容')}</div>
 <textarea id="instruction" aria-label="完整提示词" placeholder="粘贴或输入完整提示词，画序不会追加任何文字。"></textarea>`:
 `<small>将发送以下完整提示词</small><div class="soft prompt-text">${pre(editor.info.text)}</div>`}
 <div class="buttons">${custom&&old?link('reuse:'+old.id,'填入上次输入'):''}
 ${editor.current?`<div class="shortcuts">${shortcuts.map((v,i)=>btn('quick:'+i,'＋ '+v,'','shortcut')).join('')}</div>`:''}</div>
 </div>`
 if(custom){
   $('instruction').value=text
   $('instruction').focus()
 }
}
async function switchEditor(id,source){
 rememberPrompt()
 const old=editor
 editor={...editor,id,source}
 try{await drawEditor()}catch(e){
   editor=old
   if($('which'))$('which').value=old.id
   throw e
 }
}
function quickText(i){
 const text=customText()
 const instruction=shortcuts[i]+'。'
 showText(instruction+(text===null?'\n'+editor.info.text:text?'\n'+text:''))
}
async function submitEditor(){
 const custom=customText()
 if(custom!==null&&!custom.trim())throw Error('请填写完整的自定义提示词，或切回默认提示词')
 return watch(await generate(editor.kind,{...editorArgs(),custom}))
}
function promptRecord(j){
 return `<details class="record"><summary>查看实际提示词和输入图片 · ${modelLabel(j.snapshot.model)}</summary><div data-record="${j.id}"></div></details>`
}
document.addEventListener('toggle',async e=>{
 const el=e.target
 if(!el.matches('details.record[open]'))return
 const target=el.querySelector('[data-record]')
 if(target.hasChildNodes())return
 try{
   const info=await api('prompt.history',{id:target.dataset.record})
   target.innerHTML=`<div class="buttons">${info.images.map(img=>`<div class="row">${photo(img.id,true)}${esc(img.label)}</div>`).join('')}</div>${pre(info.text)}`
   photos(target)
 }catch(e){error(e)}
},true)
