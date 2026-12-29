// The map's axes are east, up, south. A single world-space direction
// drives the terrain normals, ridge occlusion and the building shadow pass.
// Only explicit game samples and manual previews set the clock.
function mapLight(reading,options){
 const held=reading.source==='held'&&['paused','loading','shrine','interior','disconnected'].includes(reading.status)
 const use=options.lighting&&(reading.source==='live'||reading.source==='preview'||held)
 const minute=use&&Number.isInteger(reading.minute)?reading.minute:null
 if(minute===null)return {key:'fixed',slope:[.72,.48],tone:[0,0,0,.37]}
 const amount=options.strength/100
 const angle=(minute-360)*Math.PI/720
 const altitude=Math.sin(angle)
 function smooth(lo,hi){
  const t=Math.min(1,Math.max(0,(altitude-lo)/(hi-lo)))
  return t*t*(3-2*t)
 }
 // At the horizon limit the projected length of a shadow. A silver
 // fill moves through the north overnight, continuous across midnight.
 const height=.39+.83*altitude*altitude
 const night=1-smooth(-.42,.10)
 const warm=smooth(-.34,.01)*(1-smooth(.055,.57))
 // Reducing intensity must not reverse the shadow at sunrise.
 const reach=(.62+.38*amount)/height
 const slope=[-reach*Math.cos(angle),-.48*reach*altitude]
 const shade=.22+amount*(.15+.045*warm-.19*night)
 return {key:minute+'@'+options.strength,slope,tone:[amount,night*amount,warm*amount,shade]}
}

// A bounded transition between two real samples. Do not tick a second
// clock, animate while paused, or spin the GPU while the 2D map is open.
function makeLightCycle(){
 let last=mapLight({},{}),target=last,from=null,start=0,duration=0,serial=0,step=0,steps=0
 function value(now){
  if(!from)return target
  const t=Math.max(0,(now-start)/duration)
  if(t>=1){from=null;return last=target}
  // Limit shadow atlas rebuilds for small five-minute HUD ticks.
  const tick=Math.floor(t*steps)
  if(tick===step)return last
  step=tick
  const u=tick/steps,q=u*u*(3-2*u)
  const mix=k=>from[k].map((v,i)=>v+q*(target[k][i]-v))
  return last={key:'fade'+(++serial),slope:mix('slope'),tone:mix('tone')}
 }
 function change(next,now,ms){
  if(target.key===next.key)return false
  from=ms>0?value(now):null
  step=0
  steps=from&&Math.hypot(from.slope[0]-next.slope[0],from.slope[1]-next.slope[1])<.085?4:12
  start=now;duration=ms;target=next
  if(!from)last=next
  return true
 }
 function settle(){from=null;last=target}
 return {change,value,settle,get moving(){return !!from},get key(){return target.key}}
}

// x and z displacement per metre above the shadow atlas datum.
// tone: effect strength, moonlight, twilight, shadow opacity.
const lightUniforms=`
 uniform vec2 castSlope;
 uniform vec4 tone;
 vec3 lightDir(){return normalize(vec3(-castSlope.x,1.,-castSlope.y));}
`
function bindMapLight(gl,prog){
 const slope=gl.getUniformLocation(prog,'castSlope'),tone=gl.getUniformLocation(prog,'tone')
 return light=>{
  gl.uniform2fv(slope,light.slope)
  gl.uniform4fv(tone,light.tone)
 }
}

// Work on shaded surfaces only. Text, markers and routes are drawn by the
// separate overlay. Keep chroma in deep shadows and preserve water contrast.
const lightPalette=`
 vec3 skyTint(vec3 c,float direct){
   float dusk=tone.z,night=tone.y;
   float luma=dot(c,vec3(.23,.66,.11));
   float facing=clamp(.12+.88*direct,0.,1.);
   float west=smoothstep(-.5,.5,castSlope.x);
   vec3 ambient=c*vec3(.78,.72,.95)+mix(vec3(.057,.070,.11),vec3(.080,.043,.085),west);
   vec3 amber=c*mix(vec3(1.24,1.06,.81),vec3(1.35,.93,.64),west)+vec3(.105,.045,.008);
   vec3 lit=mix(ambient,amber,facing);
   vec3 silver=luma*vec3(.43,.65,.93)+(c-luma)*vec3(.31,.42,.40);
   silver+=vec3(.014,.044,.094)+facing*vec3(.013,.028,.055);
   return mix(mix(c,lit,dusk),silver,night);
 }
`
