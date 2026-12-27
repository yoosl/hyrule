// Localize presentation only. Chinese material keys, gear IDs and filter values stay canonical.
const languageUI=(()=>{
 const load=id=>{const node=document.getElementById(id),data=JSON.parse(node.textContent);node.remove();return data}
 const appNames=load('appNames')
 const dictionary=Object.assign(Object.create(null),load('englishNames'),load('englishUI'),load('englishHistory'))
 const han=/[\u4e00-\u9fff]/
 const phrase=/[一-鿿]+(?:[，。；？！：「」]+[一-鿿]+)*/g
 const word=/[一-鿿]+/g
 const punctuation={'，':', ','。':'. ','、':', ','：':': ','！':'! ','？':'? ','（':' (','）':')','「':'“','」':'”','；':'. ','　':' '}
 function lookup(token){
  if(dictionary[token])return dictionary[token]
  if(token.startsWith('对应地表的'))return 'Surface counterpart: '+lookup(token.slice(5))
  if(token.endsWith('神庙内'))return 'Inside '+lookup(token.slice(0,-1))
  if(token.startsWith('收藏')&&dictionary[token.slice(2)])return 'Favorite '+dictionary[token.slice(2)]
  if(token==='未完成')return 'Incomplete'
  if(token==='已完成')return 'Completed'
  // Some display strings concatenate a verb or a number with a translated noun.
  for(let i=token.length-1;i>0;i--){
   const left=dictionary[token.slice(0,i)],right=dictionary[token.slice(i)]
   if(left&&right)return left+' '+right
  }
  return token
 }
 function english(input){
  const original=String(input??'')
  if(!han.test(original))return original
  if(dictionary[original])return dictionary[original]
  if(original.startsWith('跟随')&&original.endsWith('的最新存档'))return 'Latest save for '+english(original.slice(2,-5))
  if(/^[a-z]:[\\/]/i.test(original))return original
  let value=original.replace(/([0-9A-Za-z])(?=[一-鿿])|([一-鿿])(?=[A-Za-z0-9])/g,'$& ')
  value=value.replace(phrase,token=>dictionary[token]||token.replace(word,lookup))
  return value.replace(/[，。、：！？（）「」；　]/g,c=>punctuation[c]).replace(/ {2,}/g,' ').trimEnd()+(original.endsWith(' ')?' ':'')
 }
 let locale='zh-CN'
 const saved=new WeakMap()
 const attrs=['title','aria-label','placeholder','alt']
 const ignore='script,style,textarea[readonly],[translate=no],.userPin,.pinText,#savedFeed option[value^="folder:"]'
 function apply(node,attr=''){
  const before=attr?node.getAttribute(attr):node.data
  if(!before)return
  const values=saved.get(node)
  const last=values?.[attr]
  const source=last&&last.display===before?last.source:before
  if(!han.test(source))return
  const display=locale==='en'?english(source):source
  if(before===display)return
  if(!values)saved.set(node,Object.create(null))
  saved.get(node)[attr]={source,display}
  if(attr)node.setAttribute(attr,display)
  else node.data=display
 }
 function visit(node){
  if(node.nodeType===3){if(han.test(node.data)||saved.has(node))apply(node);return}
  if(node.nodeType!==1||node.matches(ignore))return
  for(const attr of attrs)if(node.hasAttribute(attr))apply(node,attr)
  for(let child=node.firstChild;child;child=child.nextSibling)visit(child)
 }
 const observer=new MutationObserver(records=>{
  for(const record of records){
   const target=record.target
   if(!target.isConnected||(target.nodeType===3?target.parentElement:target)?.closest(ignore))continue
   if(record.type==='attributes')apply(target,record.attributeName)
   else if(record.type==='characterData')apply(target)
   else for(const n of record.addedNodes)if(n.isConnected)visit(n)
  }
 })
 function use(lang){
  observer.disconnect()
  locale=lang==='en'?'en':'zh-CN'
  document.documentElement.lang=locale
  const version=document.querySelector('title[data-version]')?.dataset.version
  if(version)document.title=appNames[locale]+' '+version
  for(const node of document.querySelectorAll('[data-app-name]'))node.textContent=appNames[locale]
  visit(document.body)
  if(locale==='en')observer.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:attrs})
 }
 return {use,english,refresh:visit,get brand(){return appNames[locale]},get locale(){return locale},text:value=>locale==='en'?english(value):value}
})()
