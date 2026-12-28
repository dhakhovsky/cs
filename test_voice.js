// Run with node --test test_voice.js. No credentials or media devices needed.
const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const elements={}
const sandbox={
  document:{getElementById:id=>elements[id]??={textContent:''},addEventListener(){}},
  window:{addEventListener(){}},location:{hash:'#demo'},performance,clearInterval,
  posts:[],fetch:async(path,params)=>{sandbox.posts.push([path,JSON.parse(params.body)]);return {ok:true}},
  sent:[], mic:{enabled:false}, stopped:false
}
const run=code=>vm.runInNewContext(code,sandbox)
run(fs.readFileSync(__dirname+'/voice.html','utf8').split('<script>')[1].split('</script>')[0])
run(`live={practice:new Practice(),track:mic,pc:{close(){}},dc:{readyState:'open',
  send:s=>sent.push(JSON.parse(s))},abort:{abort(){}},mic:{getTracks:()=>[{stop(){stopped=true}}]}}
const emit=(type,p={})=>receive(live,{type,...p})
const tick=(t,hits)=>update(live,{active:true,sample:{end_ms:t,attempt_ms:hits,paired_samples:8,
  turning_with_one_strafe:10,forward_samples:1,samples:12,both_samples:0,controls:[],jpeg:'YWJj'}})
const watch=n=>emit('response.done',{response:{status:'completed',output:[{
  type:'function_call',name:'watch_attempts',arguments:JSON.stringify({count:n}),call_id:'id'}]}})
`)
const count=type=>sandbox.sent.filter(e=>e.type===type).length
test('conversation, silent observation, comparison, interruption and disconnect',()=>{
  run("tick(1000,[]);emit('input_audio_buffer.speech_started');emit('input_audio_buffer.committed')")
  assert.equal(sandbox.mic.enabled,true)
  assert.equal(count('response.create'),1)
  assert.ok(sandbox.sent.some(e=>e.item?.content?.[0]?.type==='input_image'))
  run('watch(2);tick(2000,[1100,1120,1180]);tick(3000,[])')
  assert.equal(count('response.create'),1)
  run('tick(4000,[3100,3120])')
  assert.equal(count('response.create'),2)
  assert.equal(run('live.practice.history.length'),1)
  run("watch(1);emit('input_audio_buffer.speech_started');tick(5000,[4550])")
  assert.equal(count('response.create'),2)
  run("emit('input_audio_buffer.committed')")
  assert.equal(count('response.create'),3)
  assert.equal(run('live.practice.history.length'),2)
  run('share(live,false)')
  assert.equal(sandbox.mic.enabled,false)
  assert.equal(count('response.cancel'),1)
  assert.equal(run('live.practice.rows.length'),0)
  run('stop()')
  assert.equal(sandbox.stopped,true)
})
test('drill timeout and bounded recent samples',()=>{
  run('const practice=new Practice();practice.begin(5);for(let i=0;i<44;i++)practice.ingest({attempt_ms:[]})')
  assert.equal(run('practice.ingest({attempt_ms:[]}).timed_out'),true)
  assert.equal(run('practice.rows.length'),30)
  assert.equal(run('practice.watch'),null)
})
test('demo mode counts completed sampled jumps instead of wheel bursts',()=>{
  run('const drill=new Practice();drill.ingest({physics:{hops:[]}});drill.begin(2)')
  assert.equal(run('drill.ingest({physics:{hops:[]},attempt_ms:[0,500,1000]})'),undefined)
  assert.equal(run('drill.ingest({physics:{hops:[{delta:4},{delta:2}]},attempt_ms:[]}).source'),'sampled demo hops')
})
test('both speaker transcripts and the pinned HUD are retained for their intended use',()=>{
  run(`live={active:true};emit('input_audio_buffer.speech_started',{item_id:'q'})
    emit('conversation.item.input_audio_transcription.completed',{item_id:'q',transcript:'What is sync?'})
    emit('response.output_audio_transcript.done',{item_id:'a',transcript:'It depends on the plugin.'})`)
  assert.deepEqual(sandbox.posts.slice(-3).map(p=>p[1].role),['start','You','Copilot'])
  run("const hud=new Practice();hud.ingest({pinned:'YWJj',controls:[],attempt_ms:[]})")
  assert.equal(run("hud.context('HUD').at(-1).type"),'input_image')
  assert.equal(run("hud.context('HUD').length"),1)
})
test('possible speed cap persists after the rolling input window expires',()=>{
  run("const cap=new Practice();cap.ingest({physics:{possible_penalties:[{before:310,after:240,loss:70}]}});cap.rows=[]")
  assert.match(run("cap.context('why')[0].text"),/"session_caps":{"count":1,"last":{"before":310/)
})
