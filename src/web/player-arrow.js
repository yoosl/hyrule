// The contact point is projected by relief.screenPoint. Project the small
// faceted mesh in screen units so it stays legible at every terrain zoom.
const drawPlayerArrow=(()=>{
 const canvas=$('playerArrow'),ctx=canvas.getContext('2d')
 // Right, forward, height. A raised keel, swept wings and a bronze skirt.
 const rim=[[0,25,0],[-16,-15,0],[0,-8,0],[16,-15,0]]
 const vertices=[...rim,...rim.map(([x,y])=>[x,y,-5]),[0,-2,7]]
 const faces=[[0,1,8],[1,2,8],[2,3,8],[3,0,8]]
 for(let i=0;i<4;i++)faces.push([i,i+4,4+(i+1)%4,(i+1)%4])
 let last=''
 function path(vertices){
  ctx.beginPath()
  for(const [x,y] of vertices)ctx.lineTo(x,y)
  ctx.closePath()
 }
 function stroke(color,width){
  ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke()
 }
 function fill(color){ctx.fillStyle=color;ctx.fill()}
 return function(heading,pitch){
  const dpr=clamp(window.devicePixelRatio||1,1,3),key=[heading,pitch,dpr].join('/')
  if(last===key)return
  last=key
  const width=Math.round(80*dpr),height=Math.round(88*dpr)
  if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height}
  ctx.setTransform(width/80,0,0,height/88,width/2,50*height/88)
  ctx.clearRect(-40,-50,80,88)
  ctx.lineJoin=ctx.lineCap='round'
  const rad=Math.PI/180,angle=heading*rad
  const up=Math.sin(pitch*rad),tilt=Math.cos(pitch*rad)
  // At grazing angles tip the arrow slightly toward the viewer so the
  // nose and the tail stay distinct. The contact ring stays on the ground.
  const faceUp=Math.max(.56,up),faceTilt=Math.sqrt(1-faceUp*faceUp)
  const lift=20+12*(faceUp-up)
  // Preserve the projected ground bearing even when the mesh tips up.
  const bearing=Math.atan2(Math.sin(angle)*faceUp,Math.cos(angle)*up)
  const c=Math.cos(bearing),s=Math.sin(bearing)
  const project=([u,v,z])=>{
   const x=c*u+s*v,north=c*v-s*u
   return [x,-north*faceUp-z*faceTilt-lift*tilt,z*faceUp-north*faceTilt]
  }
  // Ground ring and plumb line distinguish the player's exact position
  // from the floating arrow, especially when looking across a steep slope.
  ctx.beginPath();ctx.ellipse(0,0,21,21*up,0,0,Math.PI*2)
  fill('#19231fb0');stroke('#17201b',4);stroke('#ffe584',1.8)
  if(tilt>.05){
   ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(0,-lift*tilt)
   stroke('#382505',4);stroke('#ffe683',2)
   ctx.beginPath();ctx.arc(0,0,3,0,Math.PI*2);fill('#fffde3');stroke('#a5630d',1)
  }
  const points=vertices.map(project),visible=[]
  for(const [i,face] of faces.entries()){
   const poly=face.map(j=>points[j]),[a,b,d]=poly
   if((b[0]-a[0])*(d[1]-a[1])>=(d[0]-a[0])*(b[1]-a[1]))continue
   visible.push({poly,i,depth:poly.reduce((sum,p)=>sum+p[2],0)/poly.length})
  }
  // Outline the combined silhouette first, then shade each visible facet.
  for(const {poly} of visible){path(poly);stroke('#2d210b',4)}
  const sun=c*.86-s*.5
  const colors=['hsl(49 100% '+(74+13*sun)+'%)','#ffcb34','#efa214',
   'hsl(43 100% '+(64-11*sun)+'%)','#ba7012','#814215','#9b5010','#a55b09']
  for(const {poly,i} of visible.sort((a,b)=>a.depth-b.depth)){
   path(poly);fill(colors[i]);stroke(i<4?'#ffdf67':'#663609',.85)
   if(i===0||i===3){
    ctx.beginPath();ctx.moveTo(poly[0][0],poly[0][1]);ctx.lineTo(poly[1][0],poly[1][1])
    stroke('#fffac2',1.2)
   }
  }
 }
})()
