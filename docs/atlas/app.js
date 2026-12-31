const $=id=>document.getElementById(id), F=DB.files, keys=Object.keys(F), colors=['#66cef8','#68e5ca','#c4a2ff','#f4b77e','#80aaff','#f3a6c8','#b0c488','#a8b4c6']
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const name=k=>F[k].path.split('/').pop(), color=k=>'style="--c:'+colors[F[k].group]+'"', active=b=>b?'active':''
const btn=(attr,val,label,cls='')=>'<button data-'+attr+'="'+esc(val)+'" class="'+cls+'">'+label+'</button>'
const lineBtn=(k,n)=>btn('line',k+':'+n,'L'+n,'ln')
let matches=[],index=0,opened
function jump(n){
 const pre=$('code')
 pre.querySelector('.current')?.classList.remove('current')
 const row=pre.children[n-1]
 if(row){row.classList.add('current');pre.scrollTop=row.offsetTop-pre.offsetTop-pre.clientHeight*.3}
 $('hits').textContent=$('find').value?(matches.length?index+1:0)+' / '+matches.length:''
}
function show(k,n){
 opened=k
 $('path').textContent=F[k].path
 $('find').value=''
 matches=[]
 $('code').innerHTML=F[k].lines.map((s,i)=>'<div><span>'+ (i+1)+'</span>'+esc(s).replace(/(#.*$)|\b(def|class|if|elif|else|from|import|as|return|try|except|finally|for|in|with|raise|async|await|yield|while|True|False|None)\b/g,(m,c)=>c?'<i>'+m+'</i>':'<b>'+m+'</b>')+'</div>').join('')
 $('source').showModal()
 $('code').scrollLeft=0
 jump(n)
}
$('find').oninput=e=>{
 const q=e.target.value.toLowerCase()
 matches=[];index=0
 F[opened].lines.forEach((s,i)=>{
 const hit=!!q&&s.toLowerCase().includes(q)
 $('code').children[i].classList.toggle('hit',hit)
 if(hit)matches.push(i+1)
 })
 jump(matches[0])
}
function move(d){if(matches.length){index=(index+d+matches.length)%matches.length;jump(matches[index])}}
$('next').onclick=()=>move(1)
$('prev').onclick=()=>move(-1)
$('find').onkeydown=e=>{if(e.key==='Enter')move(e.shiftKey?-1:1)}
$('close').onclick=()=>$('source').close()

// Each stage names the data it passes on and the alternative paths through the app.
const stages=[
 ['Listen','Speech and text meet in the dashboard','At startup, Siri loads its settings and restores the selected conversation. The dashboard can then accept a typed message, a wake phrase or a keyboard shortcut. Only speech goes through audio processing.',
 '“Hey Siri, open YouTube” becomes the text “open YouTube”.',
 [['Windows session','startup store','Start one instance|Load settings and open SQLite'],
 ['Microphone','voice speaker tiny_asr','Detect the wake phrase and capture audio|Reduce playback echo and optionally verify the speaker|Decode multilingual speech when enabled'],
 ['Manual input','keypad main','Wake Siri with Shift + Numpad 2|Accept typed text or a HEARD event']],
 'Text and listening epoch → Dashboard.submit()'],
 ['Queue','The interface passes work to a background thread','The dashboard checks that a voice command belongs to the current listening session. It puts the request, previous window and chat context on a queue. A separate worker takes the job and calls the agent, leaving the window free to redraw.',
 'The worker passes “open YouTube” to Agent.run().',
 [['Qt interface','main voice_orb','Queue the job and receive progress events|Show listening and task state'],
 ['Worker thread','agent waiting','Own the request and check for cancellation|Keep long operations interruptible']],
 'Job queue → Agent.run(text)'],
 ['Route','The agent chooses a direct action, an answer or a plan','The agent first checks pending choices and recent context. A known command can go straight to a tool. A question can go to the model for an answer. For a more complex action, the model can propose several tool calls.',
 'The direct rule recognizes YouTube and creates an open_site step. This route skips model generation.',
 [['Known command','agent supervisor specialists conversation','Match command rules and saved workflows|Delegate validated steps|Check results and handle corrections|Resolve supported follow-up questions'],
 ['Answer or plan','brain reply_language','Build a reply or a structured tool plan|Match Telugu script or Romanized Telugu'],
 ['Model access','model_chain brain','Try configured Gemini and Groq keys when enabled|In Auto, fall back to local llama.cpp over loopback HTTP']],
 'Proposed steps → Agent.validate()'],
 ['Act','Validated steps reach the right handler','For the normal tool path, the agent checks each name and argument list, then applies execution settings. If approval is required, a callback sends the question to the dashboard and waits for a decision. Each handler returns its result to the agent.',
 'open_site passes the URL to Browser.personal(). In regular Opera GX, the launcher checks for an existing tab before opening a URL.',
 [['Browser and tabs','browser websites gx gx_tabs close_tabs composer','Choose regular Opera GX or isolated Playwright|Resolve a name to a site|Launch or focus Opera GX|Search for a reusable tab|Disambiguate and close a specific tab|Locate and verify the ChatGPT input'],
 ['Windows and vision','installed_apps browser_windows desktop inputs input_policy perception workflows','Launch or focus installed apps|Choose a matching window|Inspect controls and operate Windows|Send mouse and keyboard input|Decide when to ask for approval|Read pixels or OCR and verify a click|Run multi-step actions and check results'],
 ['Data and plugins','library live_info google_schedule google_link integrations server','Index and retrieve local documents|Interpret time and weather data|Read calendar events for a day|Authorize and refresh Google access|Send HTTP requests or start an MCP session|Serve system status over MCP stdio']],
 'Result and progress → Qt event bus'],
 ['Reply','The dashboard displays, speaks and remembers','The agent reports progress and a final state. While a model is generating text, draft and speech events can arrive before the final response. The dashboard saves completed or reviewable exchanges and can listen for a follow-up.',
 'The browser returns the outcome. Siri displays the result and can speak it when speech is enabled.',
 [['Screen','main chat_render','Handle DRAFT and final status events|Format headings, code and paragraphs'],
 ['Speech','voice local_speech','Queue phrases and speak English with Windows SAPI|Synthesize supported non-English phrases'],
 ['Next turn','chats store','Protect turns and restore chat context|Keep settings, memory, feedback and audit records']],
 'Next request ↺ Dashboard.submit()']
]
const icons=['M4 10V14M8 5V19M12 2V22M16 7V17M20 10V14','M4 5H20V19H4ZM4 10H20M4 15H20','M5 20V14Q5 6 13 6H20M16 2L20 6L16 10M5 14H20M16 10L20 14L16 18','M4 3L20 13L13 14L10 21Z','M3 4H21V17H11L5 21V17H3ZM8 9H16M8 13H13']
const stageColors=['#bba3ff','#72caff','#69e6cc','#ffbd81','#f3a6ca']
const chip=k=>btn('file',k,esc(name(k)),'filename')
function card([title,ids,roles]){
 return '<div class="card"><h3>'+title+'</h3>'+ids.split(' ').map((k,i)=>'<div class="item" '+color(k)+'>'+chip(k)+'<span>'+esc(roles?roles.split('|')[i]:F[k].desc)+'</span></div>').join('')+'</div>'
}
$('rev').textContent='Siri architecture   /   '+keys.length+' Python files   /   Local snapshot '+DB.rev
$('overview').innerHTML=stages.map(([title],i)=>'<a href="#stage'+i+'" style="--c:'+stageColors[i]+'"><svg viewBox="0 0 24 24"><path d="'+icons[i]+'"/></svg><span>0'+(i+1)+'</span>'+title+'</a>').join('')
$('story').innerHTML=stages.map(([title,heading,desc,example,cards,payload],i)=>
 '<section id="stage'+i+'" class="stage" style="--c:'+stageColors[i]+'"><div class="num">0'+(i+1)+'</div><div class="eyebrow">'+title+'</div><h2>'+heading+'</h2><p>'+desc+'</p><div class="example"><b>Open YouTube</b>'+example+'</div><div class="cards">'+cards.map(card).join('')+'</div><div class="handoff">'+payload+'</div></section>').join('')
$('setup').innerHTML='<div class="cards">'+[
 ['Installation','installer/build installer/provision install_tinyasr','Bundle app sources and build the Windows installer|Set up private Python, packages and models|Download and verify TinyASR assets'],
 ['Configuration','enroll plugins_ui model_keys_ui','Create an optional speaker profile|Connect Google and edit plugin settings|Configure protected provider keys']
 ].map(card).join('')+'</div>'
const checks=keys.filter(k=>F[k].group===7)
$('tests').innerHTML='<h3>Verification scripts · '+checks.length+'</h3><div class="testlist">'+checks.map(k=>'<div>'+chip(k)+'<p>'+esc(F[k].desc)+'</p></div>').join('')+'</div>'
$('traces').innerHTML=DB.flows.map(f=>'<details><summary>'+esc(f.title)+'<span>'+esc(f.subtitle)+'</span></summary><ol>'+f.steps.map(([k,n,fn,body])=>'<li>'+chip(k)+' <code>'+esc(fn)+'</code> '+lineBtn(k,n)+'<p>'+esc(body)+'</p></li>').join('')+'</ol></details>').join('')
$('toolintro').textContent=DB.tools.length+' entries connect a tool name to a handler. Tap a name to see its binding in agent.py.'
$('tools').innerHTML=DB.tools.map(([t,k,h,n,target])=>'<div title="'+esc(h)+'">'+btn('line','agent:'+n,t,'ln')+' → '+chip(k)+'</div>').join('')
function inspect(k){
 const f=F[k]
 $('file').textContent=f.path+' · '+f.lines.length+' lines'
 const links=[true,false].map(incoming=>{
 const groups=new Map()
 for(const [a,b,type,n,label] of DB.edges){
 if((incoming?b:a)!==k)continue
 const peer=incoming?a:b
 if(!groups.has(peer))groups.set(peer,[])
 groups.get(peer).push('<div class="evidence">'+lineBtn(a,n)+' <em>'+type+'</em> '+esc(label)+'</div>')
 }
 return '<h3>'+(incoming?'Incoming from':'Outgoing to')+' · '+groups.size+'</h3>'+([...groups].map(([peer,rows])=>'<details><summary>'+esc(name(peer))+' <span>'+rows.length+' references</span></summary>'+chip(peer)+rows.join('')+'</details>').join('')||'<p>No project links found.</p>')
 }).join('')
 $('body').innerHTML='<h2>'+esc(f.title)+'</h2><p>'+esc(f.desc)+'</p>'+btn('line',k+':1','View source ↗','primary')+'<details><summary>Classes and functions · '+f.defs.length+'</summary>'+f.defs.map(([s,n])=>btn('line',k+':'+n,esc(s)+' · L'+n,'symbol')).join('')+'</details><details><summary>External imports</summary><p>'+esc(f.external.join(', ')||'None')+'</p></details>'+links
 if(!$('detail').open)$('detail').showModal()
 $('body').scrollTop=0
}
$('dismiss').onclick=()=>$('detail').close()
$('query').oninput=()=>{
 const q=$('query').value.toLowerCase().trim()
 $('results').hidden=!q
 $('results').innerHTML=keys.filter(k=>(F[k].path+' '+F[k].title+' '+F[k].defs.map(d=>d[0]).join(' ')).toLowerCase().includes(q)).map(k=>btn('file',k,esc(F[k].path)+' · '+esc(F[k].title),'symbol')).join('')||'No matching files'
}
$('query').onfocus=$('query').oninput
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&$('source').open){e.preventDefault();$('source').close();return}
 if(e.key==='Escape')$('results').hidden=true
 if(e.ctrlKey&&e.key.toLowerCase()==='k'&&!$('detail').open){e.preventDefault();($('source').open?$('find'):$('query')).select()}
 if(e.key==='Enter'&&e.target===$('query')){e.preventDefault();$('results').querySelector('button')?.click()}
})
document.addEventListener('click',e=>{
 if(e.target!==$('query'))$('results').hidden=true
 const el=e.target.closest('button')
 if(!el)return
 const d=el.dataset
 if(d.line){const [k,n]=d.line.split(':');show(k,+n)}
 if(d.file)inspect(d.file)
})
