// Exercise the real settings handler without launching another desktop window.
const { readFileSync } = require('node:fs')
const vm = require('node:vm')
const assert = require('node:assert/strict')
const { test } = require('node:test')

test('connecting ends on error and retry clears the stale error', async () => {
  const nodes = {
    dialog:{open:true,addEventListener(){}}, zoom:{open:false}, key:{value:''},
    error:{textContent:'',scrollIntoView(){}}, status:{textContent:'已保存，尚未验证'}
  }
  let response = {ok:false,message:'无法读取已保存的密钥'}
  const scope = {
    clearTimeout,
    $: id=>nodes[id],
    IntersectionObserver: class {},
    document:{addEventListener(){},body:{classList:{add(){},remove(){}}}},
    window:{addEventListener(){}, pywebview:{api:{command:async name=>{
      assert.equal(name,'settings.test')
      return response
    }}}}
  }
  vm.runInNewContext(readFileSync('huaxu/ui/app.js','utf8'),scope)
  await scope.execute('probe')
  assert.doesNotMatch(nodes.status.textContent,/正在查询/)
  assert.match(nodes.error.textContent,/密钥/)
  response={ok:true,data:'连接正常'}
  await scope.execute('probe')
  assert.equal(nodes.error.textContent,'')
  assert.equal(nodes.status.textContent,'连接正常')
})
