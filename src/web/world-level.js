// World level uses the same read-only snapshot as the map. No independent poller.
window.levelUI=(()=>{
 const t=(zh,en,ja)=>languageUI.locale==='en'?en:languageUI.locale==='ja'?ja:zh
 const fmt=n=>n.toLocaleString('en-US',{maximumFractionDigits:1})
 const title=()=>t('世界等级','World level','ワールドレベル')
 const rank='<svg aria-hidden="true" class="ico" viewBox="0 0 24 24"><path d="M12 2l3 4-3 4-3-4zM3 8v7l9 6 9-6V8l-9 6zM6 13l6 4 6-4"/></svg>'
 const openBtn=$('levelOpen')
 let options={show:true,position:null},snapshot='',badge='',view='overview'
 let rulesOpen=false,returnScroll=0
 try{options=prefs(null,'/world-level')}catch{}
 const filter={q:'',status:'all',sort:'score',group:'all'}
 const expanded=new Set()
 const data=()=>isLinked()&&!sync.error&&sync.last?sync.level:null
 const available=()=>data()?.state==='ready'
 const saveOptions=changes=>{
  try{options=prefs({...options,...changes},'/world-level');return true}
  catch{notify(t('无法保存世界等级设置','Could not save world level settings','ワールドレベルの設定を保存できませんでした'));return false}
 }
 function remember(pos){saveOptions({position:pos?[Math.round(pos.x),Math.round(pos.y)]:null})}
 function settings(){
  const box=$('levelOptions')
  if(!box)return
  box.innerHTML='<div class="trackOptions"><button id="levelToggle" aria-pressed="'+options.show+'"><span>'+
   t('在侧边栏显示世界等级','Show world level in the sidebar','サイドバーにワールドレベルを表示')+
   '<small>'+t('根据当前存档估算怪物升阶和装备加成。','Estimate enemy upgrades and gear bonuses from the current save.','現在のセーブデータから敵のランクと装備の追加効果を予測します。')+
   '</small></span><i></i></button></div><button class="border" id="levelFromSettings">'+rank+title()+ico('right')+'</button>'
  $('levelToggle').onclick=e=>{
   if(saveOptions({show:!options.show})){
    e.currentTarget.setAttribute('aria-pressed',String(options.show))
    update()
   }
  }
  $('levelFromSettings').onclick=open
 }
 function update(){
  const d=data(),ready=available()
  const label=title(),score=ready?fmt(d.total):'—'
  openBtn.hidden=!options.show
  if(badge!==label+score){
   badge=label+score
   openBtn.innerHTML=rank+'<span>'+label+'</span><b>'+score+'</b>'
   openBtn.title=label+' · '+score
   openBtn.setAttribute('aria-label',openBtn.title)
  }
  if(!$('modal').open||!$('worldLevel'))return
  const key=JSON.stringify([languageUI.locale,sync.mode,sync.error,sync.last?.id,sync.last?.ms,sync.last?.source,d])
  if(snapshot===key)return
  snapshot=key
  render(true)
 }
 function open(){
  view='overview';snapshot='';expanded.clear()
  rulesOpen=false;returnScroll=0
  Object.assign(filter,{q:'',status:'all',sort:'score',group:'all'})
  closePop()
  showModal(title(),'<section id="worldLevel" translate="no"></section>')
  $('dialogTitle').insertAdjacentHTML('afterbegin',rank)
  $('dialogBody').scrollTop=0
  update()
  if(options.position)floatingPanels.restore($('modal'),...options.position)
 }
 openBtn.onclick=open
 function identity(id){
  if(id==='MiasmaSwarm')return {label:t('瘴气之手','Gloom Hands','瘴気魔'),id:null}
  let name=id.replace(/_Underground$/,'').replace('Bokoblin_Armor_','Bokoblin_')
              .replace('Lynel_Boss_','Lynel_').replace(/Lynel_Boss$/,'Lynel_Junior')
  const x=handbook.entry(name)
  if(!x)return {label:t('未收录','Unknown','未登録'),id:null}
  const extra=id.endsWith('_Underground')?t('地底','Depths','地底'):
   id.includes('_Armor_')||id.includes('Lynel_Boss')?t('铠甲','Armored','鎧'):
   x.pristine?t('无锈','Pristine','新品'):''
  return {label:t(x.zh,x.en,x.ja)+(extra?' · '+extra:''),id:x.id,terms:[id,x.zh,x.en,x.ja].join(' ')}
 }
 function portrait(item){
  return '<span class="wlPic">'+(item.id?'<img alt="" src="/guide/'+esc(item.id)+'.webp">':ico('radar'))+'</span>'
 }
 const nextText=n=>n?t('还差 '+fmt(n)+' 分',fmt(n)+' to go','あと '+fmt(n)+' pt'):t('全部达成','All reached','すべて達成')
 function gauge(d){
  const fraction=Math.min(1,d.total/d.limit),arc=fraction*100
  return '<div class="wlDial"><svg aria-hidden="true" viewBox="0 0 160 160" fill="none">'+
   '<g transform="rotate(-90 80 80)"><circle cx="80" cy="80" r="77" stroke="var(--rune-edge)" stroke-width=".8"/>'+
   '<circle cx="80" cy="80" r="70" stroke="var(--rune-dim)" stroke-width="6"/>'+
   '<circle cx="80" cy="80" r="70" stroke="var(--jade)" stroke-width="6" pathLength="100" stroke-dasharray="'+arc+' 100"/>'+
   '<circle cx="80" cy="80" r="61" stroke="var(--rune-edge)" stroke-width="3" stroke-dasharray="1 5" pathLength="360"/>'+
   '<path d="M150 74l6 6-6 6-6-6Z" transform="rotate('+fraction*360+' 80 80)" fill="var(--gold)" stroke="var(--bg)" stroke-width="1.5"/></g></svg>'+
   '<span>'+rank+t('世界积分','World XP','世界ポイント')+'<strong id="wlScore"'+(fmt(d.total).length>7?' class="wlWide"':'')+'>'+fmt(d.total)+'</strong></span></div>'
 }
 function entry(row){
  const [from,to,plus]=row,item=identity(to)
  const trait=plus===2?t('黄色加成','Yellow bonus','黄の追加効果'):t('白色 / 蓝色加成','White / blue bonus','白・青の追加効果')
  return '<div class="wlUpgrade">'+portrait(item)+'<span><b>'+esc(item.label)+'</b><small class="'+(plus===2?'wlGold':'')+'">'+
   (plus?trait:t('由「'+esc(identity(from).label)+'」升阶','From '+esc(identity(from).label),esc(identity(from).label)+' から昇格'))+'</small></span></div>'
 }
 function milestone(m){
  const category={gear:t('装备','Gear','装備'),enemy:t('怪物','Enemies','敵'),horn:t('附加犄角','Fused horns','付いている角')}[m.kind]
  const rows=m.entries,rest=rows.slice(2)
  return '<section class="wlGate'+(m.remaining?'':' done')+'" data-kind="'+m.kind+'">'+
   '<div class="wlCost"><span>'+category+' · '+fmt(m.gate)+'</span><b>'+(m.remaining?'':'✓ ')+nextText(m.remaining)+'</b></div>'+
   '<div class="wlExamples">'+rows.slice(0,2).map(entry).join('')+(rest.length?
    '<details id="wlMore-'+m.kind+'"><summary>'+t('另有 '+rest.length+' 项',rest.length+' more','ほか '+rest.length+' 件')+'</summary><div>'+rest.map(entry).join('')+'</div></details>':'')+'</div></section>'
 }
 const progress=d=>d.total>=d.limit?100:Math.min(99.9,Math.round(d.total/d.limit*1000)/10)
 function overview(d){
  const complete=d.total>=d.limit
  return '<div class="wlHero">'+gauge(d)+'<div class="wlStats"><div class="wlSplit">'+
   '<span>'+t('击杀积分','Defeat XP','討伐ポイント')+'<b>'+fmt(d.base)+'</b></span>'+
   '<span>'+t('技巧加分','Skill XP','技巧ボーナス')+'<b>'+fmt(d.bonus)+'</b></span></div>'+
   '<div class="wlProgress"><span>'+t('升阶进度','Scaling progress','ランク進行度')+'</span><strong>'+progress(d)+'%</strong></div>'+
   '<small>'+t('最后一道门槛为 '+fmt(d.limit)+' 分','Final threshold at '+fmt(d.limit)+' XP','最終条件は '+fmt(d.limit)+' pt')+
   (complete?t('，积分仍可增长',' · XP can still increase','。達成後も加算されます'):'')+'</small></div></div>'+
   '<div class="wlHeading"><h3>'+t(complete?'已达最高门槛':'下一项解锁',complete?'Final thresholds reached':'Next unlocks',complete?'最終条件を達成':'次の解放')+'</h3><i></i></div>'+
   d.milestones.map(milestone).join('')+
   '<p class="wlNote">'+t('仅影响支持升阶的怪物和装备。现有背包物品不会随积分改变。','Only eligible spawns scale. Equipment already in your inventory stays the same.','対象の敵と装備が出現するときに適用されます。ポーチの中の装備は変化しません。')+'</p>'
 }
 const score=r=>r.base+r.bonus
 const counted=r=>Math.min(r.kills,r.cap)
 const limit=r=>r.once?Math.max(1,counted(r)):r.cap
 const left=r=>(limit(r)-counted(r))*r.points
 const state=r=>r.once&&r.kills?'once':!r.kills?'new':left(r)?'more':r.bonus<r.base?'skill':'full'
 const family=r=>r.once||r.boss||r.id.startsWith('Enemy_DungeonBoss_')?'boss':
  /^Enemy_(Golem|Giant|Drake|Zonau_BlockMaster|PhantomGanon|Mogurudo|Sandworm)/.test(r.id)?'field':'other'
 const skillNames=()=>[t('完美防御','Perfect guards','ガードジャスト'),t('完美闪避','Perfect dodges','回避ジャスト'),
    t('爆头','Headshots','ヘッドショット'),t('无伤击败','No damage','ノーダメージ討伐')]
 function breakdown(r){
  const skills=skillNames()
  const raw=r.raw>r.bonus?t('（达到上限）',' (capped)','（上限）'):''
  return '<div class="wlBreak"><div>'+skills.map((name,i)=>'<span>'+name+'<b>'+fmt(r.skills[i])+'</b></span>').join('')+'</div>'+
    '<small>'+t('计分击杀 '+counted(r)+' × '+r.points+' 分','Credited defeats '+counted(r)+' × '+r.points+' XP','加算対象 '+counted(r)+' × '+r.points+' pt')+
    '　·　'+t('技巧加权 ','Weighted skills ','技巧の加重値 ')+fmt(r.raw)+' → +'+fmt(r.bonus)+raw+'</small>'+
    '<small>'+t('完美防御、完美闪避各计一次击杀分，爆头、无伤击败各计一半。技巧加分不超过该怪物的击杀积分。','Guards and dodges earn full points. Headshots and no-damage wins earn half. Skill XP cannot exceed defeat XP for this enemy.','ガードと回避は討伐と同じ点数、ヘッドショットと無傷は半分。この敵の討伐ポイントが上限です。')+'</small>'+
    (r.boss?'<small>'+t('该首领的技巧加分按 10% 计算。','This boss awards 10% of normal skill XP.','このボスの技巧ボーナスは通常の10%です。')+'</small>':'')+
    (r.once?'<small>'+t('一次性遭遇，无法反复挑战。','One-time encounter.','一度だけ戦える敵です。')+'</small>':'')+'</div>'
 }
 function row(r,item){
  const remaining=t('还可获 '+fmt(left(r))+' 击杀分',fmt(left(r))+' defeat XP left','残り討伐ポイント '+fmt(left(r)))
  const labels={new:t('未击败','Unbeaten','未討伐'),once:t('一次性','One-time','一度限り'),full:t('已满','Maxed','上限'),
   skill:t('击杀已满','Defeat cap','討伐上限'),more:t('可累积','In progress','加算可能')}
  return '<details class="wlEnemy" data-actor="'+esc(r.id)+'"'+(expanded.has(r.id)?' open':'')+'><summary class="wlCols">'+
   '<span class="wlName">'+portrait(item)+'<span><b>'+esc(item.label)+'</b><small>'+(filter.sort==='left'?remaining:labels[state(r)]+' · '+t('每次 '+r.points,r.points+' each','1体 '+r.points))+'</small></span></span>'+
   '<span>'+fmt(r.kills)+'<small>'+counted(r)+' / '+limit(r)+'</small></span>'+
   '<span>'+fmt(r.base)+'<small>+'+fmt(r.bonus)+'</small></span><strong>'+fmt(score(r))+'</strong>'+ico('right')+'</summary>'+breakdown(r)+'</details>'
 }
 function select(key,aria,items){
  return '<select id="wl'+key+'" aria-label="'+aria+'">'+Object.entries(items).map(([k,v])=>'<option value="'+k+'"'+(k===filter[key]?' selected':'')+'>'+v+'</option>').join('')+'</select>'
 }
 function detailPanel(){
  const search=t('搜索怪物','Search enemies','敵を検索')
  return '<div class="wlFilters"><label>'+ico('search')+'<input id="wlSearch" autocomplete="off" type="search" placeholder="'+search+'" aria-label="'+search+'" value="'+esc(filter.q)+'"></label>'+
   select('group',t('类型','Type','分類'),{all:t('所有类型','All types','全種類'),boss:t('剧情首领与再战','Bosses & rematches','ボスと再戦'),field:t('野外首领','Field bosses','フィールドボス'),other:t('其他怪物','Other enemies','ほかの敵')})+
   select('status',t('状态','Status','状態'),{all:t('所有状态','All states','全状態'),earned:t('已获得积分','Scored','獲得済み'),left:t('击杀可加分','Defeat XP left','討伐加算可能'),new:t('未击败','Unbeaten','未討伐'),full:t('击杀已满','Defeat cap','討伐上限')})+
   select('sort',t('排序','Sort by','並べ替え'),{score:t('总分最高','Most XP','合計順'),left:t('剩余击杀分','Defeat XP left','残り討伐ポイント'),kills:t('击杀最多','Most defeats','討伐数順'),points:t('单次最高','XP per defeat','単体ポイント順')})+
   '</div><div class="wlCols wlColumns"><span id="wlFound"></span><span>'+t('击杀 / 计分','Kills / cap','討伐 / 加算')+'</span><span>'+t('基础 / 技巧','Base / skill','基本 / 技巧')+'</span><span>'+t('合计','Total','合計')+'</span></div><div id="wlRows"></div>'
 }
 function showRows(){
  const d=data(),needle=norm(filter.q)
  const rows=d.rows.map(r=>[r,identity(r.id)]).filter(([r,x])=>
   (filter.group==='all'||family(r)===filter.group)&&
   (filter.status==='all'||({earned:score(r)>0,left:left(r)>0,new:!r.kills,full:!left(r)})[filter.status])&&
   (!needle||norm(x.label+' '+(x.terms||r.id)).includes(needle)))
  const weight={score,left,kills:r=>r.kills,points:r=>r.points}[filter.sort]
  rows.sort(([a],[b])=>weight(b)-weight(a)||score(b)-score(a)||b.kills-a.kills)
  $('wlFound').textContent=t('怪物','Enemies','敵')+' · '+rows.length+' / '+d.rows.length
  $('wlRows').innerHTML=rows.map(([r,x])=>row(r,x)).join('')||'<p class="wlNone">'+t('没有匹配的怪物','No matching enemies','該当する敵がいません')+'</p>'
  all('.wlEnemy',$('wlRows')).forEach(el=>el.ontoggle=()=>{
   if(!el.isConnected)return
   if(el.open)expanded.add(el.dataset.actor)
   else expanded.delete(el.dataset.actor)
  })
 }
 function details(){
  const reset=()=>{showRows();$('wlBody').scrollTop=0}
  $('wlSearch').oninput=e=>{filter.q=e.target.value;reset()}
  for(const k of ['status','group','sort'])$('wl'+k).onchange=e=>{filter[k]=e.target.value;reset()}
  showRows()
 }
 function example(d){
  // Use the expanded enemy when possible. Otherwise show the largest contribution.
  const shown=all('#wlRows .wlEnemy[open]').map(row=>row.dataset.actor)
  const id=[...expanded].reverse().find(key=>shown.includes(key))||shown[0]
  const r=d&&(d.rows.find(row=>row.id===id)||d.rows.reduce((a,b)=>score(b)>score(a)?b:a))
  if(!r||(!id&&!d.total))return '<div class="wlExample">'+t(
   '假设一种怪物每次值 10 分，计分击杀 2 次、爆头 1 次，就能获得 20 + 5 = 25 分。',
   'For example, two credited defeats worth 10 XP each and one headshot give 20 + 5 = 25 XP.',
   '計算例　1体10 pt の敵を加算対象として2体倒し、ヘッドショットを1回決めると、20 + 5 = 25 pt です。')+'</div>'
  const item=identity(r.id),skills=skillNames()
  const actions=r.skills.map((n,i)=>n?skills[i]+' × '+fmt(n):'').filter(Boolean).join(t('、',', ','、'))
  const base=counted(r)+' × '+fmt(r.points)+' = '+fmt(r.base)
  // Mirror the four weights in world_level.calculate for the expression only.
  // The credited amounts and caps always come from the saved snapshot.
  const terms=r.skills.map((n,i)=>n?fmt(n)+(i<2?'':' × 0.5'):'').filter(Boolean)
  const factor=terms.length>1?'('+terms.join(' + ')+')':terms[0]
  const raw=actions?factor+' × '+fmt(r.points)+(r.boss?' × 10%':'')+' = '+fmt(r.raw):'0'
  const credit=r.raw>r.bonus?' → '+fmt(r.bonus)+t('（达到上限）',' (capped)','（上限）'):''
  return '<div class="wlExample"><div class="wlExampleTitle">'+portrait(item)+'<b>'+esc(item.label)+'</b>'+
   '<strong>'+fmt(r.base)+' + '+fmt(r.bonus)+' = '+fmt(score(r))+'</strong></div>'+
   '<div>'+t('计分击杀','Credited defeats','加算対象')+'　'+base+'</div>'+
   '<div>'+t('技巧记录','Skill events','技巧の記録')+'　'+(actions||t('无','None','なし'))+'</div>'+
   '<div>'+t('技巧加分','Skill XP','技巧ボーナス')+'　'+raw+credit+'</div></div>'
 }
 function rules(d){
  const term=(label,value)=>'<span>'+label+(d?'<b>'+fmt(value)+'</b>':'')+'</span>'
  const last=d?fmt(d.limit):t('最后一道门槛','the final threshold','最終条件のポイント')
  return '<div class="wlFormula">'+term(t('击杀积分','Defeat XP','討伐ポイント'),d?.base)+'<i>+</i>'+
   term(t('技巧加分','Skill XP','技巧ボーナス'),d?.bonus)+'<i>=</i>'+
   term(t('世界积分','World XP','世界ポイント'),d?.total)+'</div>'+
   '<div class="wlRule"><h3>'+t('击杀积分','Defeat XP','討伐ポイント')+'</h3><p>'+t(
    '先用计分击杀次数乘以单次分值，再把各类怪物的得分相加。每种怪物都有自己的次数上限，超出的击杀不再增加击杀积分。',
    'For each enemy type, multiply credited defeats by XP per defeat. Defeats beyond its limit earn no more defeat XP. Add the results across all types.',
    '敵の種類ごとに、加算対象の討伐数に1体あたりの点数を掛けて合計します。各種類の上限を超えた討伐は加算されません。')+'</p></div>'+
   '<div class="wlRule"><h3>'+t('技巧加分','Skill XP','技巧ボーナス')+'</h3><p>'+t(
    '每次完美防御或完美闪避可获得一次击杀的分数，爆头和无伤击败各得一半。部分首领只计上述技巧分的 10%。每种怪物的技巧加分最多等于它的击杀积分。',
    'Each perfect guard or dodge earns one defeat’s worth of XP. Headshots and no-damage wins earn half. Some bosses award 10% of these amounts. Skill XP is capped at defeat XP for each enemy type.',
    'ガードジャストと回避ジャストは1回につき討伐1体分、ヘッドショットと無傷での討伐はその半分です。一部のボスではさらに10%になります。敵の種類ごとに討伐ポイントが上限です。')+'</p></div>'+
   example(d)+
   '<div class="wlRule"><h3>'+t('升阶进度','Scaling progress','ランク進行度')+(d?'<b>'+progress(d)+'%</b>':'')+'</h3><p>'+t(
    '世界积分除以'+(d?'最后一道门槛 '+last+' 分':last)+'，换算为百分比。进度达到 100% 后，积分仍能继续增加。',
    'Divide world XP by '+last+' to get the percentage. Progress stops at 100%, but XP can keep growing.',
    '世界ポイントを'+last+'で割り、百分率で表示します。100%になってもポイントは増え続けます。')+'</p></div>'
 }
 function footer(){
  return '<section id="wlRules" tabindex="0" aria-label="'+t('积分计算规则','Scoring rules','ポイントの計算方法')+'" hidden></section>'+
   '<div class="wlFoot"><button type="button" id="wlHow" aria-controls="wlRules" aria-expanded="false"></button>'+
   '<span>'+ico('lock')+t('根据所选存档估算 · 游戏 1.4.3 规则','Selected save estimate · Game 1.4.3 rules','保存時のデータから推定 · ゲーム 1.4.3 基準')+'</span></div>'
 }
 function showRules(show,restore=false){
  const body=$('wlBody'),panel=$('wlRules'),button=$('wlHow')
  if(show&&!restore)returnScroll=body.scrollTop
  rulesOpen=show
  body.hidden=show;panel.hidden=!show
  panel.innerHTML=show?rules(available()?data():null):''
  button.setAttribute('aria-expanded',String(show))
  button.innerHTML=show?ico('left')+t('返回上一页','Go back','戻る'):ico('help')+t('怎么计算的','How is it calculated?','計算方法')
  for(const tab of all('#worldLevel [data-wl]'))tab.setAttribute('aria-pressed',String(!show&&view===tab.dataset.wl))
  if(!restore){
   if(show)panel.scrollTop=0
   else body.scrollTop=returnScroll
   const target=show?panel:button
   target.focus({preventScroll:true})
  }
 }
 $('modal').addEventListener('cancel',e=>{
  if(!rulesOpen||!$('wlRules'))return
  e.preventDefault()
  showRules(false)
 })
 function empty(){
  const error=!isLinked()?t('连接游戏存档后即可查看世界积分。','Connect a save to see world XP.','セーブデータを連携するとポイントを確認できます。'):
   sync.error?languageUI.text(messages[sync.error]||messages.failed):
   !data()?t('等待读取存档','Waiting for a save','セーブデータを待っています'):
   t('当前存档的计分记录不完整，暂时无法估算。','This save has incomplete or invalid scoring data.','必要な記録が不足しているため算出できません。')
  return '<div class="wlEmpty">'+rank+'<b>'+esc(error)+'</b><button class="border" id="wlConnect">'+ico('save')+t('存档联动设置','Save settings','セーブ連携の設定')+'</button></div>'
 }
 function render(keep=false){
  const el=$('worldLevel'),d=data(),s=sync.last
  const current=rulesOpen?'wlRules':'wlBody'
  const scroll=keep?$(current)?.scrollTop||0:0,focused=keep?document.activeElement:null
  const field=focused&&el.contains(focused)&&focused.id,caret=field==='wlSearch'?[focused.selectionStart,focused.selectionEnd]:null
  const opened=keep?all('.wlExamples details[open]',el).map(x=>x.id):[]
  const tabs=[['overview',t('等级总览','Overview','概要')],['details',t('积分明细','XP details','ポイント内訳')]]
  const ready=available()
  const toolbar=ready?'<div class="wlToolbar"><div class="wlTabs">'+tabs.map(([id,label])=>'<button id="wl-'+id+'" data-wl="'+id+'">'+label+'</button>').join('')+
   '</div><button class="wlSource" id="wlSource" title="'+t('切换存档','Switch save','セーブを切り替え')+'">'+ico('save')+'<span>'+esc(languageUI.text(slotName(s)))+' · '+saveTime(s.ms)+'</span>'+ico('right')+'</button></div>':''
  el.innerHTML=toolbar+'<div id="wlBody" tabindex="0">'+(!ready?empty():view==='overview'?overview(d):detailPanel())+'</div>'+footer()
  $('wlHow').onclick=()=>showRules(!rulesOpen)
  $(ready?'wlSource':'wlConnect').onclick=()=>showSettings('save')
  for(const b of all('[data-wl]',el))b.onclick=()=>{
   const key=b.dataset.wl
   if(view===key){
    if(rulesOpen)showRules(false)
   }else{
    rulesOpen=false;view=key;render()
   }
   $('wl-'+key).focus({preventScroll:true})
  }
  if(ready&&view==='details')details()
  for(const id of opened)if($(id))$(id).open=true
  showRules(rulesOpen,true)
  $(current).scrollTop=scroll
  if(field&&$(field)){
   $(field).focus({preventScroll:true})
   if(caret)$(field).setSelectionRange(...caret)
  }
 }
 function refresh(){update();settings()}
 update()
 return {open,update,settings,refresh,remember}
})()
