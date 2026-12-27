
// This WebView uses private storage. Keep the choice with the user's local map settings.
const themePicker=$('themePanel')
;(()=>{
 const names=read('themeData')
 const root=document.documentElement,scheme=document.querySelector('meta[name=color-scheme]')
 const choices=[],hint=$('themeHint')
 const landscape='<svg class="themeSwatch" aria-hidden="true" viewBox="0 0 144 48" preserveAspectRatio="xMidYMid slice">'+
  '<path fill="var(--bg)" d="M0 0h144v48H0z"/>'+
  '<circle fill="var(--gold)" cx="106" cy="16" r="9"/>'+
  '<path fill="var(--jade)" opacity=".26" d="m0 31 19-18 17 12 13-6 15 7 19-12 26 18 18-11 17 6v21H0Z"/>'+
  '<path fill="var(--jade)" opacity=".6" d="m0 36 22-6 19-17 10 4 9-7 24 23 12-6 24 8 24-16v29H0Z"/>'+
  '<path fill="var(--jade)" d="m0 16 24 16 17-6 30 13 21-5 15 3 23-10 14 5v16H0Z"/>'+
  '<path fill="var(--bg2)" d="m0 33 28 5 30 6 27-1 36-6 23-4v15H0Z"/>'+
  '<path fill="var(--text)" d="m23 7 .8 2.2L26 10l-2.2.8L23 13l-.8-2.2L20 10l2.2-.8Z"/></svg>'
 function apply(theme,save){
  if(!Object.hasOwn(names,theme))theme='forest'
  root.dataset.theme=theme
  scheme.content=getComputedStyle(root).colorScheme
  for(const c of choices)flip(c,c.dataset.choice===theme)
  hint.textContent='当前使用'+names[theme]+' · 选择后自动保存'
  if(save){
   try{prefs({theme},'/theme');hint.textContent='已保存 · '+names[theme]}
   catch{hint.textContent='保存失败，仅本次生效'}
  }
 }
 for(const [key,name] of Object.entries(names)){
  const c=document.createElement('button')
  c.className='themeChoice'
  c.dataset.choice=key
  c.innerHTML=landscape+'<span>'+name+ico('check')+'</span>'
  c.firstElementChild.dataset.theme=key
  c.onclick=()=>apply(key,true)
  choices.push(c)
  $('themeOptions').append(c)
 }
 $('themeReset').onclick=()=>apply('forest',true)
 themePicker.addEventListener('keydown',e=>{
  if(!choices.includes(e.target)||e.altKey||e.ctrlKey||e.metaKey)return
  const columns=getComputedStyle($('themeOptions')).gridTemplateColumns.split(' ').length
  const step={ArrowLeft:-1,ArrowRight:1,ArrowUp:-columns,ArrowDown:columns}[e.key]
  if(step){
   e.preventDefault()
   choices[(choices.indexOf(e.target)+step+choices.length)%choices.length].focus()
  }
 })
 themePicker.remove()
 try{apply(prefs(null,'/theme').theme,false)}
 catch{apply('forest',false);hint.textContent='未能读取上次配色'}
})()
