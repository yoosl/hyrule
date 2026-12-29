// Management lives in Settings. A missing optional catalog must leave the
// independently generated base map usable, even during a rebuild.
async function loadDepthDetails(){
 try{
  const state=await request('/depth-detail',{action:'status'})
  const version=state.version
  if(!version)return null
  const res=await fetch('/terrain/under/'+version+'/catalog',{headers:auth})
  if(!res.ok)throw Error('Depths catalog')
  const catalog=await res.json()
  if(!Array.isArray(catalog)||catalog.length!==3||
     !catalog.every(a=>Array.isArray(a)&&a.length&&a.length<=2000)||
     !catalog[2].every(a=>Array.isArray(a)&&a.length===5&&a.slice(0,4).every(Number.isFinite)&&a[3]>0&&a[3]<128))
   throw Error('Depths catalog')
  return {version,catalog}
 }catch{
  notify('部分地底细节无法读取，已保留基础地图。')
  return null
 }
}
