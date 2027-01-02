// Runtime and support files share a grid. Put common handoffs on adjacent ports.
const rows=[
 'install_tinyasr installer/provision installer/build model_keys_ui input_policy composer',
 'tiny_asr keypad brain model_chain inputs websites',
 'voice main agent supervisor specialists browser',
 'speaker voice_orb conversation desktop browser_windows close_tabs',
 'enroll chats google_schedule integrations installed_apps perception',
 'local_speech chat_render google_link server live_info workflows',
 'startup store plugins_ui library reply_language waiting',
 'gx gx_tabs image_tools image_ui whatsapp_desktop mobile_agent',
 'calendar_change calendar_reminders reminder_banner workspace_ui productivity work_links',
 'install_qwen3 app_builder research rag_server free_search work_files',
 'install_memory'
].map(s=>s.split(' '))
const runtimeRows=Math.ceil(rows.flat().length/6)
const divider=44+88*runtimeRows
const height=divider+80+88*Math.ceil((checks.length+1)/6)
const missing='solution', isolated='verification/job_scheduling/verify'
const positions=new Map()
function place(k,i,test){
 positions.set(k,{x:110+220*(i%6),y:(test?divider+79:67)+88*Math.floor(i/6),test})
}
rows.flat().forEach((k,i)=>place(k,i,false))
checks.forEach((k,i)=>place(k,i,true))
if(F[isolated])place(missing,checks.length,true)
if(keys.some(k=>!positions.has(k)))throw Error('Update the flowchart layout for new Python files.')
const pairs=new Map()
for(const [a,b,type] of DB.edges){
 const id=a+'|'+b
 if(!pairs.has(id))pairs.set(id,{a,b,types:new Set()})
 pairs.get(id).types.add(type)
}
const primary=new Set(['agent supervisor','supervisor specialists','installer/provision main','check_voice voice','check_speaker speaker','check_youtube perception','check_desktop desktop','enroll speaker','check_enroll enroll','check_personal browser','check_tinyasr voice','check_opera_voice voice','check_overlap voice','voice main','main agent','agent browser','browser gx','gx gx_tabs','image_ui image_tools','agent mobile_agent','agent whatsapp_desktop','agent research','research integrations','integrations rag_server','rag_server free_search','agent productivity','productivity work_files','productivity work_links','agent app_builder','agent calendar_change','main calendar_reminders','agent brain','brain model_chain','main chats','main voice_orb','agent desktop','agent conversation','agent inputs','agent google_schedule','google_schedule integrations','google_schedule google_link','integrations server','desktop perception','inputs input_policy','voice tiny_asr','voice speaker','brain reply_language','agent library','main store'])
const chosen=new Set()
for(const [id,{a,b}] of pairs)if(primary.has(a+' '+b))chosen.add(id)
for(const k of keys){
 if(k===isolated||[...chosen].some(id=>id.split('|').includes(k)))continue
 const score=({a,b,types})=>{
  const p=positions.get(a),q=positions.get(b)
  return Math.abs(p.x-q.x)+Math.abs(p.y-q.y)*1.5+(types.size===1&&types.has('import')?90:0)+(a==='store'||b==='store'?300:0)
 }
 const options=[...pairs].filter(([,e])=>e.a===k||e.b===k).sort((a,b)=>score(a[1])-score(b[1]))
 if(options.length)chosen.add(options[0][0])
}
// Route long arrows through the gutters, keeping the file labels unobstructed.
function wire(a,b){
 const {x,y}=positions.get(a),{x:u,y:v}=positions.get(b)
 if(a===b)return 'M'+(x+55)+' '+(y-27)+' v-12 h-110 v10'
 const dx=Math.sign(u-x),dy=Math.sign(v-y)
 if(!dx&&Math.abs(v-y)===88)return 'M'+x+' '+(y+27*dy)+' V'+(v-29*dy)
 if(!dy&&Math.abs(u-x)===220)return 'M'+(x+91*dx)+' '+y+' H'+(u-93*dx)
 if(!dy)return 'M'+x+' '+(y-27)+' V'+(y-44)+' H'+u+' V'+(v-29)
 if(!dx)return 'M'+(x+91)+' '+y+' H'+(x+109)+' V'+v+' H'+(u+93)
 return 'M'+(x+91*dx)+' '+y+' H'+(x+110*dx)+' V'+(v-44*dy)+' H'+u+' V'+(v-29*dy)
}
const svg=$('graph')
svg.setAttribute('viewBox','0 0 1320 '+height)
function arrow(a,b,style='base'){
 return '<path class="'+style+'" d="'+wire(a,b)+'" marker-end="url(#'+style+'Tip)"/>'
}
function node(k,{x,y,test}){
 const f=F[k],title=f?name(k):'solution.py',sub=f?(test?(k===isolated?'Standalone check':f.title):f.title):'Missing dependency'
 const text=title.length>23?11:13.5
 return '<g transform="translate('+x+' '+y+')" class="block" '+(f?'data-node="'+k+'" tabindex="0" role="button" aria-label="'+esc(f.path)+'" '+color(k):'style="--c:#ff958f"')+'><title>'+esc(f?f.path+' — '+f.desc:sub)+'</title><rect x="-91" y="-27" width="182" height="54" rx="9"/><circle cx="-79" cy="-8" r="3"/><text x="-70" y="-4" font-size="'+text+'">'+esc(title)+'</text><text class="sub" x="-78" y="15">'+esc(sub.length>26?sub.slice(0,25)+'…':sub)+'</text></g>'
}
svg.innerHTML='<defs>'+[['base','#637995'],['hot','#71f4d6'],['peer','#9bcfff']].map(([s,c])=>'<marker id="'+s+'Tip" viewBox="0 0 8 8" refX="8" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8Z" fill="'+c+'"/></marker>').join('')+'</defs>'+
 '<text class="zone" x="20" y="21">APPLICATION + SETUP   /   '+rows.flat().length+' FILES</text><path stroke="#354762" stroke-dasharray="5 6" d="M15 '+divider+'H1305"/><text class="zone" x="20" y="'+(divider+30)+'" >CHECKS   /   '+checks.length+' FILES    ·    RUN SEPARATELY</text>'+
 '<g id="baseLinks"></g><g id="neighbors"></g><g id="trail"></g><g id="blocks">'+[...positions].map(([k,p])=>node(k,p)).join('')+'</g><g id="pulse"></g>'
const blocks=new Map([...svg.querySelectorAll('[data-node]')].map(el=>[el.dataset.node,el]))
let every=false
function baseLinks(){
 $('baseLinks').innerHTML=[...pairs].filter(([id])=>every||chosen.has(id)).map(([,e])=>arrow(e.a,e.b)).join('')+(F[isolated]?arrow(isolated,missing):'')
 $('allEdges').textContent=every?'Simplify links':'Show all links'
 $('legend').firstElementChild.textContent='→ '+(every?'All mapped links':'Selected connections')
}
baseLinks()
$('allEdges').onclick=()=>{every=!every;baseLinks()}
function neighbors(k){
 $('neighbors').innerHTML=k?[...pairs.values()].filter(e=>e.a===k||e.b===k).map(e=>arrow(e.a,e.b,'peer')).join('')+(k===isolated?arrow(k,missing,'peer'):''):''
 svg.classList.toggle('hovering',!!k)
}
for(const [k,el] of blocks){
 el.onmouseenter=()=>{if(!playing)neighbors(k)}
 el.onmouseleave=()=>neighbors()
 el.onfocus=()=>{if(!playing)neighbors(k)}
 el.onblur=()=>neighbors()
 el.onclick=()=>{stopFlow();neighbors();inspect(k)}
 el.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();el.onclick()}}
}
$('chartMeta').textContent=keys.length+' files · Offline simulation. Commands animate examples only.'
const presets=['Hey Siri, open YouTube','Write a Python function and verify it','Write a Python program','Draft hello to Alex on WhatsApp','Hey Siri, what is my phone battery?','Sync Google Tasks','Research solar energy','Build a calculator app','Generate an image of the coast','Add a calendar event tomorrow at 3 pm','Will it rain today?','Open WhatsApp','Check my calendar','Type hello','Close YouTube','Find a PDF']
$('presets').innerHTML=presets.map((s,i)=>btn('demo',i,s)).join('')
// Illustrative routes mirror the major dispatch branches. Returns reverse a call.
function simulate(text){
 const t=text.trim().toLowerCase(),spoken=/^(?:hey[ ,]+)?(?:siri|nova)\b/.test(t)
 const cmd=t.replace(/^(?:hey[ ,]+)?(?:siri|nova)\b[ ,]*/,'')
 const route=[],add=(k,msg)=>route.push([k,msg])
 if(spoken){
  add('voice','The listener detects the wake phrase and captures the command.')
  add('tiny_asr','On the TinyASR path, decode the command audio.')
  add('voice','Send the transcript and listening epoch through HEARD.')
 }
 add('main',spoken?'Validate the voice session and queue the transcript.':'Queue typed text with the active conversation and previous window.')
 add('agent','Check pending selections and conversation context.')
 add('supervisor','Decompose the goal and identify specialist assignments.')
 add('agent','Apply direct rules or ask the shared model for a plan.')
 let kind='Direct request'
 const coding=/\b(python|programming|leetcode|javascript|algorithm|code)\b/.test(cmd)
 const review=coding&&/\b(verify|leetcode|constraints|check your work)\b/.test(cmd)
 if(!coding && !cmd.startsWith('close') && /^(open|launch|start|find|read|type|dictate|click|press|visit|go to|switch to|play)\b|\b(weather|rain|temperature|calendar|schedule|appointments?)\b/.test(cmd)){
  const role=/\b(weather|rain|temperature|calendar|schedule|appointments?)\b/.test(cmd)?'Information':/^(find|read)\b/.test(cmd)?'Files':/\b(youtube|github|gmail|opera|wikipedia|website|tab)\b|^play\b/.test(cmd)?'Browser':'Desktop'
  add('supervisor','Validate the steps and assign the request to '+role+'.')
  add('specialists',role+' accepts the assignment within its allowed tool set.')
  add('agent','Apply tool permissions before dispatch.')
 }
 const direct=[
  [/^(send|draft)\b.*whatsapp/,'WhatsApp Desktop',[['whatsapp_desktop','Resolve the contact in WhatsApp Desktop. Stop if the chat or input focus cannot be verified.'],['whatsapp_desktop',cmd.startsWith('draft')?'Leave the draft in the verified chat.':'Check the send request and report the result.']]],
  [/\b(phone battery|ring my phone)\b/,'Mobile control',[['mobile_agent','Discover the paired phone through TwinDesk.'],['mobile_agent','Check device permissions and request the operation through MCP.']]],
  [/^(sync google tasks|google doc |append sheet |inbox digest)/,'Productivity',[['productivity','Select the external workspace operation.'],['work_links','Check account access and call the matching service.'],['productivity','Report the sync or service result.']]],
  [/^(research |look up |latest news)/,'Research',[['research','Prepare a public query.'],['agent','Call the configured retrieval tool.'],['integrations','Dispatch to the research server.'],['rag_server','Collect relevant sources.'],['free_search','Check usage limits and try available search providers.'],['rag_server','Rank passages and retain source URLs.'],['research','Prepare an answer from available evidence.']]],
  [/^(build|create) .*\bapp\b/,'App builder',[['app_builder','Prepare a project using a template or a generated draft.'],['app_builder','Check the build, attempt repairs if needed and report the project location.']]],
  [/^(generate|draw|create) .*(image|picture|photo)/,'Image generation',[['image_tools','Prepare the prompt and run the configured image backend.'],['image_ui','Display a preview with a save option.']]],
  [/^(add|edit|delete|move) .*calendar/,'Information',[['calendar_change','Resolve the event and validate the requested change.'],['google_link','Check Calendar write access.'],['calendar_change','Apply only a validated change and report the result.']]]
 ].find(([pattern])=>pattern.test(cmd))
 if(direct){
  const [,role,hops]=direct
  kind=role+' example'
  route.splice(route.findIndex(([k])=>k==='supervisor'))
  add('agent','Match the request to a dedicated tool.')
  add('supervisor','Assign the operation to '+role+'.')
  add('specialists','Check the assigned tool set.')
  add('agent','Validate the request and apply permission checks.')
  for(const [key,message] of hops)add(key,message)
 }else if(/^(?:click |press |tap )?(?:the )?skip\b/.test(cmd)){
  add('perception','Check the visible video controls and verify the skip target.')
 }else if(/^(type|dictate)\b/.test(cmd)){
  add('inputs','Separate the literal text from the destination.')
  add('input_policy','Check the target and whether the action needs review.')
  add('inputs','If allowed, send the text and check the result.')
 }else if(/^(?:write|generate|create|build|implement|debug|code)\b/.test(cmd)&&/\b(code|python|javascript|script|program|function|class|game|algorithm|app|java|html|css)\b/.test(cmd)){
  model()
 }else if(/\b(calendar|schedule|appointments?)\b/.test(cmd)){
  add('google_schedule','Resolve the requested day and prepare a Calendar lookup.')
  add('google_link','Request a token for a connected Google account.')
  add('google_schedule','Use the token to read and format events for the selected day.')
 }else if(/\b(weather|rain|temperature|forecast)\b/.test(cmd)){
  add('live_info','Identify the location, period and forecast fields.')
  add('integrations','The HTTP callback requests weather data.')
  add('live_info','Convert weather fields into a report and explanation.')
 }else if(/^(type|dictate|press|click|move the mouse)\b/.test(cmd)){
  add('inputs','Resolve the active control or requested target.')
  add('input_policy','Check the physical action and target for approval requirements.')
  add('inputs','An allowed action sends input and checks the target where possible.')
 }else if(/\b(skip ad|skip the ad|screen|screenshot)\b/.test(cmd)){
  if(cmd.includes('skip'))add('perception','Look for the skip control and recheck it before clicking.')
  else {add('desktop','Locate the target window and capture the screen.');if(!cmd.includes('screenshot')){add('perception','Interpret the selected screen using OCR or vision.');add('desktop','Return the screen observation.')}}
 }else if(/^(find|search for|read|index)\b/.test(cmd)&&/\b(files?|pdfs?|documents?|folder|index)\b/.test(cmd)){
  add('library','Search or update the local document index.')
 }else if(/\bmcp\b/.test(cmd)){
  add('integrations','Start the configured MCP session over stdio.')
  add('server','The bundled server checks policy for system_status.')
  add('integrations','Collect system information.')
  add('server','Return the tool response through the session.')
  add('integrations','Unpack the response for the agent.')
 }else if(/^(open|launch|start|close|visit|go to|switch to|play)\b/.test(cmd)){
  const site=/\b(youtube|wikipedia|github|gmail|instagram|website|tab)\b|\.[a-z]{2,}\b/.test(cmd)
  if(cmd.startsWith('close')){
   if(site){add('close_tabs','Resolve which website tab to close.');add('gx_tabs','Look for matching Opera GX tabs.');add('close_tabs','Choose a unique match or request a selection.')}
   else add('browser_windows','Find matching windows and request a choice if necessary.')
  }else if(cmd.startsWith('play')){
   add('browser','Search for the requested media in the managed browser session.')
  }else if(site){
   add('browser','Route the web request to the personal Opera GX profile.')
   add('gx','Find Opera GX and check whether the URL can be reused.')
   add('gx_tabs','Search visible tabs for the destination.')
   add('gx','Use the matching tab or open the URL when needed.')
   add('browser','Return the browser outcome.')
  }else if(/\bopera\b/.test(cmd))add('gx','Find the installed Opera GX browser and bring it forward.')
  else {add('installed_apps','Match an installed app by name.');add('browser_windows','Scan for matching open windows.');add('installed_apps','Reuse a matching window or launch the application.')}
 }else if(/\b(date|day|today)\b/.test(cmd)&&!/\b(code|write|create)\b/.test(cmd))add('live_info','Format the requested date using the system clock.')
 else if(/\b(time|system status)\b/.test(cmd)){
  if(cmd.includes('status'))add('integrations','Read local system status.')
  else route[route.length-1][1]='The local_time handler reads the system clock directly.'
 }else{
  model()
 }
 function model(){
  kind='Example model reply · Auto fallback'
  add('supervisor','Delegate the reply to the response agent.')
  add('specialists','Choose coding or conversation based on the prompt and context.')
  if(coding){
   add('store','Look up the last coding issue category without loading old drafts.')
   add('specialists','The coding agent prepares the new request and any relevant reminder.')
  }
  add('brain','Build a reply prompt using recent turns and the request.')
  add('reply_language','Check language and writing style.')
  add('brain','Prepare the prompt and select the inference mode.')
  add('model_chain','Try configured cloud providers in Auto mode.')
  add('brain','If cloud replies are unavailable, stream a local llama.cpp answer.')
  if(coding){
   add('specialists','The reviewer checks code blocks and compiles tagged Python for syntax only.')
   if(review){
    kind='Coding and review example'
    add('brain','The reviewer uses the shared model to assess the algorithm and constraints.')
    add('specialists','In this example the reviewer flags a boundary case and requests one revision.')
    add('brain','The coding agent submits a revised solution using the same model router.')
    add('specialists','The reviewer checks the revised code structure.')
    add('brain','Review the revised algorithm once more.')
    add('specialists','In this example the revised solution passes review. No generated program runs.')
   }
   add('store','Save the latest check category without storing the draft.')
   add('specialists','Return the final draft to the supervisor.')
   add('supervisor','Hand the final answer back for delivery.')
  }
 }
 if(route.at(-1)[0]!=='agent')add('agent','Return the tool or model output through the dispatcher.')
 add('supervisor','Collect the specialist outcome and decide whether work can continue.')
 add('specialists','Check the result for missing or uncertain evidence.')
 add('supervisor','Send the reviewed result to the agent.')
 add('agent','Collect the result and send a final state to the dashboard.')
 add('main','Receive the result on the Qt event bus.')
 add('chat_render','Format the reply for display.')
 add('main','Post the message to the active conversation.')
 add('chats','Protect and save the completed exchange in SQLite.')
 add('main','Finish the turn and restore the controls.')
 if(spoken)add('voice','With speech enabled, queue the spoken response.')
 return {route,kind}
}
const viewport=$('viewport')
let route=[],kind='',stepIndex=0,playing=false,frame=0,progress=0,previous=0,zoom=1,fitAll=false
function resizeGraph(){
 const w=fitAll?Math.min(viewport.clientWidth,viewport.clientHeight*1320/height):Math.max(1080,viewport.clientWidth)*zoom
 svg.style.width=w+'px'
 svg.style.height=w*height/1320+'px'
 $('fit').textContent=fitAll?'Reset':'Fit all'
}
function reveal(k){
 const p=positions.get(k),scale=svg.clientWidth/1320,x=p.x*scale,y=p.y*scale
 if(x<viewport.scrollLeft+110*scale||x>viewport.scrollLeft+viewport.clientWidth-110*scale)viewport.scrollLeft=x-viewport.clientWidth/2
 if(y<viewport.scrollTop+35*scale||y>viewport.scrollTop+viewport.clientHeight-35*scale)viewport.scrollTop=y-viewport.clientHeight/2
}
$('less').onclick=()=>{fitAll=false;zoom=Math.max(.55,zoom-.2);resizeGraph();reveal(route[stepIndex][0])}
$('more').onclick=()=>{fitAll=false;zoom=Math.min(2.6,zoom+.2);resizeGraph();reveal(route[stepIndex][0])}
$('fit').onclick=()=>{fitAll=!fitAll;zoom=1;resizeGraph();reveal(route[stepIndex][0])}
function jumpZone(){
 const down=viewport.scrollTop<svg.clientHeight*.29
 viewport.scrollTop=down?svg.clientHeight*.53:0
}
$('jump').onclick=jumpZone
viewport.onscroll=()=>{$('jump').textContent=viewport.scrollTop<svg.clientHeight*.29?'Jump to checks ↓':'Back to app ↑'}
window.addEventListener('resize',resizeGraph)
function stopFlow(){
 cancelAnimationFrame(frame);playing=false
 $('pause').textContent=stepIndex===route.length-1?'Replay':'Play'
}
function mark(i){
 stepIndex=i;progress=0
 const [k,msg]=route[i],from=i?route[i-1][0]:null
 $('scrub').value=i
 $('explain').innerHTML='<strong>'+(i+1)+' / '+route.length+' &nbsp; '+(from?esc(name(from))+' → ':'')+esc(name(k))+'</strong><span>'+esc(msg)+'</span>'
 const visited=new Set(route.slice(0,i).map(r=>r[0]))
 for(const [key,el] of blocks){el.classList.toggle('visited',visited.has(key));el.classList.toggle('current',key===k)}
 $('trail').innerHTML=route.slice(1,i).map(([dest],j)=>arrow(route[j][0],dest,'hot')).join('')
 $('pulse').innerHTML=from?arrow(from,k,'hot')+'<circle r="10" fill="#60ffd6" opacity=".22"/><circle r="4.5" fill="#dcfff7"/>':''
 document.querySelectorAll('[data-index]').forEach((el,j)=>el.classList.toggle('current',i===j))
 $('back').disabled=i===0;$('forward').disabled=i===route.length-1
 if(!playing||!from||viewport.clientWidth>=svg.clientWidth)reveal(k)
 packet(playing?0:1)
}
function packet(q){
 const path=$('pulse').firstElementChild
 if(!path)return
 const p=path.getPointAtLength(path.getTotalLength()*q)
 if(playing&&viewport.clientWidth<svg.clientWidth){
  const x=p.x*svg.clientWidth/1320
  if(q===1)reveal(route[stepIndex][0])
  if(x<viewport.scrollLeft+20||x>viewport.scrollLeft+viewport.clientWidth-20)viewport.scrollLeft=x-viewport.clientWidth/2
 }
 for(const dot of $('pulse').querySelectorAll('circle')){dot.setAttribute('cx',p.x);dot.setAttribute('cy',p.y)}
}
function tick(now){
 if(!playing)return
 progress+=Math.min(100,now-previous)*Number($('speed').value)/1500
 previous=now
 packet(Math.min(1,progress*1.35))
 if(progress>=1){
  if(stepIndex===route.length-1){reveal(route[stepIndex][0]);stopFlow();return}
  mark(stepIndex+1)
 }
 frame=requestAnimationFrame(tick)
}
function play(){
 neighbors()
 if(stepIndex===route.length-1)mark(0)
 reveal(route[stepIndex][0])
 playing=true;previous=performance.now();$('pause').textContent='Pause'
 frame=requestAnimationFrame(tick)
}
function seek(i){stopFlow();mark(i);stopFlow()}
function prepare(text,start){
 stopFlow()
 const data=simulate(text)
 route=data.route;kind=data.kind
 $('scrub').max=route.length-1
 $('routeList').innerHTML='<b>'+kind+'</b> '+route.map(([k,msg],i)=>'<button data-index="'+i+'" title="'+esc(msg)+'">'+esc(name(k))+'</button>').join(' → ')
 $('routeList').querySelectorAll('button').forEach((b,i)=>b.onclick=()=>seek(i))
 $('presets').querySelectorAll('button').forEach(b=>b.classList.toggle('selected',b.textContent===text))
 seek(0)
 if(start)play()
}
$('command').onsubmit=e=>{e.preventDefault();if($('prompt').value.trim())prepare($('prompt').value,true)}
$('presets').onclick=e=>{if(e.target.dataset.demo){$('prompt').value=e.target.textContent;prepare($('prompt').value,true)}}
$('pause').onclick=()=>playing?stopFlow():play()
$('back').onclick=()=>seek(stepIndex-1)
$('forward').onclick=()=>seek(stepIndex+1)
$('scrub').oninput=e=>seek(+e.target.value)
$('detail').addEventListener('close',()=>neighbors())
document.addEventListener('visibilitychange',()=>{if(document.hidden)stopFlow()})
resizeGraph()
prepare($('prompt').value,false)
