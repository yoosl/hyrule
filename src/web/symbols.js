'use strict'
// Shared by the desktop map and the phone canvas. Only the desktop has local textures.
const MapSymbols=(()=>{
 const native=JSON.parse(document.getElementById('nativeIcons')?.textContent||'{}')
 const gold='#ffda72',ivory='#fff6d2',blue='#7de4ff',green='#c4eb90',red='#ff997d',mint='#96efd6',violet='#e0b6ff'
 const definitions=new Map(),cache=new Map()
 // Filled silhouettes with cutouts remain legible at sidebar size.
 const shape=(key,color,d)=>definitions.set(key,{color,d})
 const sign=(key,d)=>shape(key,ivory,'M7 2H25Q30 2 30 7V25Q30 30 25 30H7Q2 30 2 25V7Q2 2 7 2Z '+d)
 shape('shrine',blue,'M16 1 31 16 22 25V29L19 31V20Q16 16 13 20V31L10 29V25L1 16ZM5 16 10 21 13 12Q16 6 19 12L22 21 27 16 16 5Z')
 shape('root',blue,'M16 1 31 16 24 23 21 22 27 16 16 5 5 16 11 22 8 23 1 16ZM16 10Q6 19 16 22Q26 19 16 10ZM3 30Q16 14 29 30H24L19 26 21 31H11L13 26 8 30Z')
 shape('tower',blue,'M16 1 31 16 16 31 1 16ZM5 16 14 25V14L11 12 10 9H22L21 12 18 14V25L27 16 16 5Z')
 shape('cave',ivory,'M3 28V16C3 -1 29 -1 29 16V28H20V18C20 12 12 12 12 18V28Z')
 shape('well',ivory,'M2 11C2 2 30 2 30 11V21C30 29 2 29 2 21ZM6 11C6 15 26 15 26 11S6 7 6 11Z')
 shape('chasm',red,'M16 1 19 9 27 4 24 13 31 16 24 19 28 28 18 24 15 31 12 24 3 28 8 19 1 15 9 12 5 3 13 9ZM11 15 16 22 22 14Z')
 shape('frog',blue,'M2 10 6 4 12 6 16 10 20 6 26 4 30 10 27 15 30 23 24 21 21 27H11L8 21 2 23 5 15ZM7 9V13H11V9ZM21 9V13H25V9ZM9 17Q16 26 23 17Z')
 shape('korok',gold,'M15 2C15 11 29 9 29 20C29 33 3 33 3 20Q3 12 15 2ZM13 12Q4 22 14 23Q26 24 21 18Q14 19 13 12Z')
 shape('carry',gold,'M11 3C11 10 21 9 21 17C21 27 2 27 2 17Q2 13 11 3ZM10 12Q4 20 12 19Q18 17 10 12ZM15 29V26L22 20Q25 16 19 18V15Q30 12 29 20L23 25H30V29Z')
 shape('friend',gold,'M1 26 11 8 7 4 10 2 16 7 22 2 25 4 21 8 31 26H22L16 16 10 26ZM12 30 16 23 20 30Z')
 sign('stable','M5 10 8 6 11 10 16 6 21 10 24 6 27 10 23 16 19 26H13L9 16ZM12 12V15H15V12ZM17 12V15H20V12ZM14 20V23H18V20Z')
 sign('town','M6 14 16 6 26 14V25H19V17H13V25H6Z')
 sign('shop','M10 6H22L20 10Q30 14 22 26H10Q2 14 12 10Z')
 sign('inn','M17 5C3 6 3 26 17 26Q25 25 26 17C14 23 9 11 17 5Z')
 sign('dye','M12 5H20V9H12ZM11 11H21V24Q16 28 11 24Z')
 sign('jewel','M16 5 21 10 16 15 11 10ZM9 11C-1 30 33 30 23 11L20 14C27 26 5 26 12 14Z')
 const shirt='M3 10 11 5Q16 13 21 5L29 10 26 17 22 15V27H10V15L6 17Z'
 sign('armor',shirt)
 shape('base',ivory,shirt)
 shape('zgw',mint,shirt+' M16 12 20 17 16 23 12 17Z')
 shape('important',gold,'M16 1 20 10 30 12 23 19 25 29 16 24 7 29 9 19 2 12 12 10Z')
 shape('sign',ivory,'M13 3H18V6H28V20H18V30H13V20H3V6H13ZM7 10V13H24V10Z')
 shape('npc',ivory,'M16 2A6 6 0 1 1 15.99 2ZM7 17Q16 10 25 17L22 30H10Z')
 shape('lynel',red,'M2 2 10 9 16 6 22 9 30 2 28 13 24 15 28 24 21 22 16 31 11 22 4 24 8 15 4 13ZM8 12 14 14V18L10 17ZM24 12 18 14V18L22 17ZM13 21 16 25 19 21Z')
 shape('gleeok',red,'M1 8 9 13 8 18 14 22 14 14 10 10 11 2 16 5 21 2 22 10 18 14 18 22 24 18 23 13 31 8 30 20 19 27 16 31 13 27 2 20ZM14 8 16 11 18 8Z')
 shape('talus',red,'M13 2H21L24 8H12ZM7 10H25L28 18 22 27H10L4 18ZM1 21 6 23 8 30H1ZM31 21 26 23 24 30H31ZM12 15V19H20V15Z')
 shape('hinox',red,'M4 8 10 10 16 2 22 10 28 8 26 23 21 29H11L6 23ZM6 16Q16 5 26 16Q16 27 6 16ZM13 16A3 3 0 1 0 19 16A3 3 0 1 0 13 16Z')
 shape('frox',red,'M3 10 10 8 16 2 22 8 29 10 31 25 23 30H9L1 25ZM13 8V12H19V8ZM5 23Q16 7 27 23L21 21 19 26 16 21 13 26 11 21Z')
 shape('flux',red,'M11 2H21V11H11ZM1 13H9V21H1ZM11 13H21V21H11ZM23 13H31V21H23ZM6 23H14V30H6ZM18 23H26V30H18Z')
 shape('molduga',red,'M2 20Q15 15 8 3Q21 5 24 20ZM1 24Q9 20 16 24Q24 28 31 23V28Q24 32 16 28Q9 24 1 29Z')
 shape('gloom',red,'M5 17 1 10 4 8 10 14 7 4 11 3 14 12 15 1H19L18 12 23 3 26 5 23 15 29 10 31 14 23 24 22 30H10L9 24ZM9 19Q16 11 23 19Q16 27 9 19ZM14 19A2 2 0 1 0 18 19A2 2 0 1 0 14 19Z')
 shape('wizard',red,'M16 1 23 14 30 17 22 20 27 29 16 26 5 29 10 20 2 17 9 14ZM10 15 16 21 22 15Z')
 shape('boss',red,'M3 11 10 3H22L29 11V22L23 24V29H9V24L3 22ZM7 11 14 14 12 19H8ZM25 11 18 14 20 19H24ZM14 24 16 20 18 24Z')
 shape('chest',gold,'M2 13Q2 5 9 5H23Q30 5 30 13V16H20V13H12V16H2ZM3 19H13V23H19V19H29L27 27H5Z')
 shape('inside',blue,'M16 1 31 16 16 31 1 16ZM8 12V21H24V12ZM14 14H18V18H14Z')
 shape('zgwbox',mint,'M2 14Q2 6 9 6H23Q30 6 30 14V15H20V18H29L27 27H5L3 18H12V15H2ZM13 10H19V16H17V22H15V16H13Z')
 shape('ore',ivory,'M16 2 29 12 22 30H10L3 12ZM16 7 12 15 16 26 20 15Z')
 shape('rare',violet,'M15 1 19 11 30 16 19 20 15 31 11 20 1 16 11 11ZM15 11 12 16 15 21 18 16ZM25 1 27 4 30 6 27 7 25 10 23 7 20 6 23 4Z')
 shape('bomb',gold,'M4 2 13 6 16 1 19 6 28 2 22 11Q28 14 27 22C24 33 8 33 5 22Q4 14 10 11ZM10 17 14 13 19 15 14 17 11 21Z')
 shape('smoke',ivory,'M10 30 13 21Q2 24 2 16Q0 9 8 8Q16 -4 24 8Q34 11 29 19Q26 23 19 21L22 30ZM8 14H12V18H8ZM17 8H21V12H17Z')
 shape('confuse',violet,'M16 30 13 20Q0 19 4 5L11 10 16 1 21 10 28 5Q32 19 19 20L22 25ZM11 13 16 18 21 13Z')
 shape('light',mint,'M16 1Q2 15 16 22Q30 15 16 1ZM2 15Q12 16 16 26Q20 16 30 15Q28 28 16 30Q4 28 2 15Z')
 shape('herb',green,'M4 29 8 22Q2 4 29 3Q28 30 11 25L7 31ZM10 23 24 8 13 15Z')
 shape('fruit',red,'M16 10Q17 1 27 3Q24 10 16 10ZM14 10 10 3 14 2 17 10ZM16 13C31 3 34 26 21 30L16 28 11 30C-2 26 1 3 16 13ZM8 17V22L12 16Z')
 shape('mushroom',gold,'M2 18C0 -1 32 -1 30 18ZM12 21H20L22 29H10ZM8 11V15H12V11ZM17 7V11H21V7Z')
 shape('animal',ivory,'M7 24Q16 6 25 24Q28 32 16 28Q4 32 7 24ZM2 10Q8 7 9 17Q3 22 2 10ZM9 3Q15 0 15 12Q9 16 9 3ZM23 3Q17 0 17 12Q23 16 23 3ZM30 10Q24 7 23 17Q29 22 30 10Z')
 shape('fish',blue,'M2 16Q10 2 23 13L30 7V25L23 19Q10 30 2 16ZM8 13V17H12V13Z')
 shape('bug',green,'M16 14Q2 -1 2 11L7 19Q4 25 9 28L16 22 23 28Q28 25 25 19L30 11Q30 -1 16 14ZM10 1 16 6 22 1 16 12Z')
 shape('tablet',ivory,'M5 3H27V29H5ZM10 8V11H22V8ZM10 14V17H22V14ZM10 20V23H17V20Z')
 shape('tear',gold,'M16 1C15 10 5 11 5 20C5 34 27 34 27 20Q27 14 16 1ZM17 11Q26 21 18 26Q21 20 17 11Z')
 shape('memory',violet,'M1 16Q16 -3 31 16Q16 35 1 16ZM9 16A7 7 0 1 0 23 16A7 7 0 1 0 9 16ZM12 16 16 11 20 16 16 21Z')
 shape('device',blue,'M3 20C-2 -4 34 -4 29 20H20V17H12V20ZM6 23H26L22 29H10Z')
 shape('quest',gold,'M16 1 31 16 16 31 1 16ZM14 8 15 18H17L18 8ZM14 20V24H18V20Z')
 shape('pin',gold,'M16 31 5 19V7L11 1H21L27 7V19ZM10 9V18H22V9ZM14 12H18V15H14Z')
 shape('star',gold,definitions.get('important').d)
 shape('weapon',ivory,'M4 3 12 5 23 18 26 15 29 18 25 22 31 28 28 31 22 25 18 29 15 26 18 23 5 12Z')
 const shops={ShopInn:'inn',ShopArmor:'armor',ShopDye:'dye',ShopJewelry:'jewel'}
 function kind(id,info=''){
  if(id==='shop')return shops[info.match(/Shop[A-Za-z]+/)?.[0]]||'shop'
  return definitions.has(id)?id:'pin'
 }
 function gear(method){
  return ({'特制宝箱':'zgwbox','宝箱':'chest','商店':'armor','对话':'npc','柯尔天兑换':'frog','魔人像兑换':'important'})[method]||'quest'
 }
 function source(id){
  if(native[id])return native[id]
  if(!cache.has(id)){
   const {color,d}=definitions.get(id)||definitions.get('pin')
   const svg='<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="-1 -1 34 34"><path fill-rule="evenodd" fill="'+color+'" stroke="#102229" stroke-width="2.8" stroke-linejoin="round" paint-order="stroke" d="'+d+'"/></svg>'
   cache.set(id,'data:image/svg+xml,'+encodeURIComponent(svg))
  }
  return cache.get(id)
 }
 function glyph(id){
  id=kind(id)
  return '<img class="mapGlyph" data-glyph="'+id+'" alt="" draggable="false" src="'+source(id)+'">'
 }
 function stamp(icon){return glyph(({gem:'ore',leaf:'herb',swords:'weapon',house:'town'})[icon]||icon)}
 return {kind,gear,source,glyph,stamp,nativeCount:Object.keys(native).length}
})()
