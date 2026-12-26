'use strict';
const $=id=>document.getElementById(id);
const node=(tag,text)=>Object.assign(document.createElement(tag),{textContent:text});
const state={id:'',attachment:'',folder:'',action:'',pickForChat:false,busy:false};
const supported=/\.(pdf|docx?|txt|md|png|jpe?g|webp)$/i;
function notice(text){$('notice').textContent=text;}
async function api(url,data){
  const options=data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Nexa-Request':'workspace'},body:JSON.stringify(data)};
  const res=await fetch(url,options),value=await res.json();
  if(!res.ok)throw Error(value.error||'Request failed.');
  return value;
}
function bind(id,fn){$(id).onclick=async e=>{try{await fn(e);}catch(err){notice(err.message);}};}
function button(text,fn){const b=node('button',text);b.onclick=async()=>{try{await fn();}catch(e){notice(e.message);}};return b;}
function view(files){
  $('chatview').hidden=files;$('fileview').hidden=!files;$('crumb').textContent=files?'File workspace':'Assistant';
  $('gochat').classList.toggle('active',!files);$('gofiles').classList.toggle('active',files);
}
function sourceText(row,i){return '['+(i+1)+'] '+row.label+'\n'+row.text;}
function message(role,text,mode='',sources=[]){
  const box=node('article','');box.className='msg '+role;box.append(node('small',role==='user'?'You':'Nexa · '+mode),node('p',text));
  if(sources.length){const detail=node('details','');detail.append(node('summary','Sources ('+sources.length+')'));sources.forEach((s,i)=>detail.append(node('p',sourceText(s,i))));box.append(detail);}
  if(role==='assistant'&&window.speechSynthesis){box.append(button('Read aloud',()=>{speechSynthesis.cancel();const u=new SpeechSynthesisUtterance(text);u.lang='en-US';u.onend=u.onerror=()=>{$('silence').hidden=true;};$('silence').hidden=false;speechSynthesis.speak(u);}));}
  $('thread').append(box);return box;
}
async function sidebar(){
  const rows=await api('/api/chats');$('chats').replaceChildren();
  rows.forEach(r=>{const b=button(r.title,()=>openChat(r.id));b.classList.toggle('current',r.id===state.id);$('chats').append(b);});
  return rows;
}
async function openChat(id){
  if(state.busy)return;
  const r=await api('/api/chat?id='+encodeURIComponent(id));state.id=id;localStorage.setItem('nexa-chat',id);
  state.attachment=r.chat.attachment;showContext();view(false);$('thread').replaceChildren();$('welcome').hidden=!!r.turns.length;
  for(const turn of r.turns){message('user',turn.question);message('assistant',turn.answer,turn.mode,turn.sources);}
  $('scroll').scrollTop=$('scroll').scrollHeight;await sidebar();
}
function showContext(){
  $('context').hidden=!state.attachment;$('att').textContent=state.attachment;$('page').value='';
  $('pagelabel').hidden=!state.attachment.toLowerCase().endsWith('.pdf');
}
async function attach(path){
  await api('/api/attach',{id:state.id,name:path});state.attachment=path;showContext();view(false);$('draft').focus();notice(path?'Attached '+path:'Attachment removed.');
}
let warmedModel='';
function warmSelected(){
  const model=$('models').value;
  if(!$('status').classList.contains('online')||model===warmedModel)return;
  warmedModel=model;
  api('/api/warm',{model}).catch(()=>{if(warmedModel===model)warmedModel='';});
}
async function health(){
  const status=await api('/api/status');const ready=status.online&&status.models.length>0;
  $('status').textContent=ready?'● Model ready':status.online?'○ Install a model':'○ Ollama offline';$('status').classList.toggle('online',!!ready);
  $('health').textContent=ready?'Connected to Ollama on this computer.':status.online?'Ollama is running. Download a model, then check the connection.':'Start Ollama on this computer. Document extracts and file tools are available now.';
  const list=$('models'),saved=localStorage.getItem('nexa-model');list.replaceChildren();
  for(const name of status.models.length?status.models:['gemma3:4b'])list.add(new Option(name,name));
  list.value=status.models.includes(saved)?saved:status.models.includes('gemma3:4b')?'gemma3:4b':list.options[0].value;
  if(ready)warmSelected();
}
async function files(folder=state.folder){
  const list=await api('/api/files?folder='+encodeURIComponent(folder));state.folder=folder;view(true);
  $('path').textContent='Workspace'+(folder?' / '+folder:'');$('up').disabled=!folder;$('files').replaceChildren();
  for(const row of list){
    const line=node('div','');line.className='row';const name=node('div',row.name);name.className='filename';
    name.append(node('small',row.folder?'Folder':Math.ceil(row.size/1024)+' KB'));line.append(name);
    if(row.folder)line.append(button('Open',()=>files(row.path)));
    else{
      if(supported.test(row.path))line.append(button('Ask Nexa',()=>attach(row.path)));
      for(const op of ['copy','move'])line.append(button(op==='copy'?'Copy':'Move',()=>action(op,row.path)));
    }
    $('files').append(line);
  }
  if(!list.length)$('files').append(node('p','This folder is empty.'));
}
function action(op,name='',destination=''){
  state.action=op;$('actiontitle').textContent={folder:'Create folder',file:'Create a text file',copy:'Copy file',move:'Move file'}[op];
  $('name').value=name||((state.folder?state.folder+'/':''));$('dest').value=destination;$('content').value='';
  const needsDest=op==='copy'||op==='move';$('destlabel').hidden=!needsDest;$('dest').required=needsDest;$('contentlabel').hidden=op!=='file';
  $('actions').showModal();$('name').focus();
}
$('actionform').onsubmit=async e=>{
  e.preventDefault();const b=e.submitter||document.querySelector('#actionform .primary');b.disabled=true;
  try{
    const res=await api('/api/act',{action:state.action,name:$('name').value,destination:$('dest').value,content:$('content').value});
    $('actions').close();await files();notice('Done · '+res.path);
  }catch(err){$('formerror').textContent=err.message;}finally{b.disabled=false;}
};
function pick(type,forChat){state.pickForChat=forChat;$('picker').accept=type;$('picker').value='';$('picker').click();}
$('picker').onchange=async()=>{
  const file=$('picker').files[0];if(!file)return;
  try{
    if(file.size>20*1024*1024)throw Error('Choose a file under 20 MiB.');
    const folder=state.pickForChat?'':state.folder;
    const res=await fetch('/api/upload?'+new URLSearchParams({name:file.name,folder}),{method:'POST',headers:{'X-Nexa-Request':'workspace'},body:file});
    const result=await res.json();if(!res.ok)throw Error(result.error);
    if(state.pickForChat)await attach(result.path);else{await files();notice('Imported '+result.path);}
  }catch(e){notice(e.message);}
};
async function streamedAnswer(data,onText){
  const response=await fetch('/api/ask/stream',{method:'POST',headers:{'Content-Type':'application/json','X-Nexa-Request':'workspace'},body:JSON.stringify(data)});
  if(!response.ok)throw Error((await response.json()).error||'Request failed.');
  const reader=response.body.getReader(),decoder=new TextDecoder();
  let buffer='';
  try{
    while(true){
      const {value,done}=await reader.read();
      buffer+=decoder.decode(value,{stream:!done});
      const lines=buffer.split('\n');buffer=lines.pop();
      for(const line of lines){
        if(!line.trim())continue;
        const event=JSON.parse(line);
        if(event.error)throw Error(event.error);
        if(event.text)onText(event.text);
        if(event.result)return event.result;
      }
      if(done)throw Error('Connection ended before the answer was complete. Please retry.');
    }
  }finally{reader.releaseLock();}
}
$('ask').onsubmit=async e=>{
  e.preventDefault();if(state.busy)return;
  const q=$('draft').value.trim();if(!q)return;
  const wasEmpty=!$('thread').children.length;
  $('welcome').hidden=true;
  const question=message('user',q),pending=node('article','');
  pending.className='msg';const body=node('p','');
  pending.append(node('small','Nexa'),body);$('thread').append(pending);
  $('draft').readOnly=true;state.busy=true;$('send').disabled=true;
  document.body.classList.add('waiting');$('send').textContent='Working…';notice('Preparing your answer…');
  const scroll=$('scroll');scroll.scrollTop=scroll.scrollHeight;
  try{
    const data={q,id:state.id,model:$('models').value||'gemma3:4b',page:$('pagelabel').hidden?'':$('page').value};
    const r=await streamedAnswer(data,text=>{
      const atBottom=scroll.scrollHeight-scroll.scrollTop-scroll.clientHeight<72;
      body.append(document.createTextNode(text));notice('');
      if(atBottom)scroll.scrollTop=scroll.scrollHeight;
    });
    pending.remove();
    if(r.proposal){
      question.remove();$('welcome').hidden=!wasEmpty;notice('Review the file action.');
      action(r.proposal.action,r.proposal.name,r.proposal.destination);
    }else{
      message('assistant',r.answer,r.mode,r.sources);await sidebar();notice('');
    }
    $('draft').value='';
  }catch(err){
    pending.remove();question.remove();$('welcome').hidden=!wasEmpty;notice(err.message);
  }finally{
    state.busy=false;$('draft').readOnly=false;$('send').disabled=false;
    document.body.classList.remove('waiting');$('send').textContent='Send ↗';$('draft').focus();
  }
};
$('draft').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('ask').requestSubmit();}};
bind('gochat',()=>openChat(state.id));bind('gofiles',()=>files());
bind('new',async()=>{if(!state.busy)await openChat((await api('/api/new',{})).id);});
bind('up',()=>files(state.folder.split('/').slice(0,-1).join('/')));
bind('folderbtn',()=>action('folder'));bind('filebtn',()=>action('file'));bind('upload',()=>pick('',false));
bind('trychat',()=>{$('draft').value='How does a Transformer understand context?';$('draft').focus();});
bind('trydoc',()=>pick('.pdf,.doc,.docx,.txt,.md',true));bind('tryimg',()=>pick('image/png,image/jpeg,image/webp',true));
bind('clip',()=>pick('.pdf,.doc,.docx,.txt,.md,.png,.jpg,.jpeg,.webp',true));bind('detach',()=>attach(''));
for(const id of ['status','settings'])bind(id,async()=>{$('modeldlg').showModal();await health();});
bind('refresh',health);$('models').onchange=()=>{localStorage.setItem('nexa-model',$('models').value);warmSelected();};
document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close());
$('actions').onclose=()=>{$('formerror').textContent='';};
bind('silence',()=>{speechSynthesis.cancel();$('silence').hidden=true;});
const Rec=window.SpeechRecognition||window.webkitSpeechRecognition;
if(!Rec){$('mic').disabled=true;$('mic').title='Dictation unavailable in this browser';}
else{const r=new Rec();r.lang='en-US';r.onresult=e=>{$('draft').value=($('draft').value+' '+e.results[0][0].transcript).trim();notice('Review your transcript, then send.');};r.onerror=e=>notice('Dictation: '+e.error);r.onend=()=>{$('mic').disabled=false;};bind('mic',()=>{r.start();$('mic').disabled=true;notice('Listening. Browser speech services may process audio online.');});}
(async()=>{try{const rows=await sidebar();const saved=localStorage.getItem('nexa-chat');await openChat(rows.some(r=>r.id===saved)?saved:rows[0].id);await health();}catch(e){notice(e.message);}})();
