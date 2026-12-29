// Shared by the desktop WebView and the paired, read-only phone map.
const weatherArt=(()=>{
 const names={
  clear:['晴朗','Clear','晴れ'],cloudy:['多云','Cloudy','くもり'],
  rain:['下雨','Rain','雨'],heavyRain:['大雨','Heavy rain','大雨'],
  snow:['降雪','Snow','雪'],heavySnow:['大雪','Heavy snow','大雪'],
  thunder:['雷暴','Thunderstorm','雷'],thunderRain:['雷雨','Thundershowers','雷雨'],
  sunShower:['太阳雨','Sun shower','天気雨'],caveRain:['洞内降雨','Cave rain','洞窟の雨'],
  blizzard:['暴风雪','Blizzard','吹雪']
 }
 const states={live:['实时','Live','同期中'],preview:['预览','Preview','プレビュー'],
  held:['上次','Last','前回'],paused:['暂停','Paused','一時停止'],
  example:['示例','Sample','サンプル'],offline:['离线','Offline','オフライン']}
 const text=(dict,key,locale)=>dict[key]?.[locale==='ja'?2:locale==='en'?1:0]||''
 const clock=m=>m==null?'':String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')
 const night=m=>m!=null&&(m<300||m>=1140)
 const cloud='M7 20a4.7 4.7 0 0 1-.2-9.4A7 7 0 0 1 20 9a5.6 5.6 0 1 1 2 11Z'
 const sun='M16 2v4m0 20v4M2 16h4m20 0h4M6 6l3 3m14 14 3 3M6 26l3-3M23 9l3-3M16 9a7 7 0 1 0 .01 0Z'
 const moon='M25 21A12 12 0 0 1 11 5a12 12 0 1 0 14 16ZM22 3v8m-4-4h8'
 const drops='M10 24l-2 4m9-4-2 4m9-4-2 4'
 const snow='M10 23v7m-3-5 6 3m0-3-6 3m15-5v7m-3-5 6 3m0-3-6 3'
 const bolt='M17 13l-6 10h5l-2 8 8-12h-6l2-6'
 function icon(kind,m){
  const path=(d,opt='')=>'<path d="'+d+'" '+opt+'/>'
  const base=night(m)?moon:sun
  let body
  if(!kind)body=path('M16 3a13 13 0 1 0 .01 0ZM16 8v8l5 3')
  else if(kind==='clear')body=path(base)
  else{
   const thunder=kind==='thunder'||kind==='thunderRain'
   const snowy=['snow','heavySnow','blizzard'].includes(kind)
   body=(kind==='sunShower'?path(sun,'transform="translate(14 -2) scale(.57)"'):'')+
    path(cloud,'transform="translate(1 '+(kind==='cloudy'?3:0)+')"')
   if(thunder)body+=path(bolt,'fill="currentColor" stroke-width=".7"')
   if(snowy)body+=path(snow)
   if(['rain','heavyRain','caveRain','sunShower'].includes(kind))body+=path(drops)
   if(kind==='heavyRain')body+=path('M12 17l-2 4m9-4-2 4m9-4-2 4')
   if(kind==='heavySnow'||kind==='blizzard')body+=path('M16 21v5m-2-2h4')
   if(kind==='blizzard')body+=path('M1 12h16M4 16h20')
   if(kind==='thunderRain')body+=path('M7 24l-2 4m20-4-2 4')
   if(kind==='caveRain')body+=path('M2 27V14a14 14 0 0 1 28 0v13')
  }
  return '<svg class="weatherGlyph" aria-hidden="true" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.9">'+body+'</svg>'
 }
 function badge(r,locale){
  const key=r.source==='preview'?'preview':r.status==='paused'?'paused':
    r.source==='held'&&r.status==='offline'?'offline':r.source
  return text(states,key,locale)
 }
 function strip(r,locale){
  return icon(r.weather,r.minute)+(r.minute!=null?'<b>'+clock(r.minute)+'</b>':'')+
    (r.weather?'<span>'+text(names,r.weather,locale)+'</span>':'')+
    '<small>'+badge(r,locale)+'</small>'
 }
 return {clock,icon,night,badge,strip,keys:Object.keys(names),label:(key,locale)=>text(names,key,locale)}
})()
