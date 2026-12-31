// The survey contains no floor at impassable seams and outside Hyrule.
// Extend the rim only for normal estimation and a continuous camera datum.
// Keep the original coverage separate for drawing, labels and hit testing.
function prepareDepths(raw,values){
 const W=1200,H=1000,n=raw.length
 const coverage=new Uint8Array(n),queue=new Int32Array(n)
 let tail=0
 values.fill(NaN)
 for(let i=0;i<n;i++)if(raw[i]!==-32768){
  if(raw[i]<-6000||raw[i]>-480)throw Error('Depths elevation')
  coverage[i]=255;values[i]=raw[i]/4;queue[tail++]=i
 }
 if(tail<500000||tail>800000)throw Error('Depths coverage')
 // Work only on surveyed heights. An extrapolated sample must never
 // turn an isolated edge outlier into an apparently supported ridge.
 trimDepthNeedles(values,coverage)
 const measured=tail
 function extend(i,z){
  if(Number.isNaN(values[i])){queue[tail++]=i;values[i]=z}
 }
 for(let head=0;head<tail;head++){
  const i=queue[head],z=values[i]
  if(i%W)extend(i-1,z)
  if(i%W<W-1)extend(i+1,z)
  if(i>=W)extend(i-W,z)
  if(i<n-W)extend(i+W,z)
 }
 const hidden=values.slice(),neighbours=[-W-1,-W,-W+1,-1,1,W-1,W,W+1]
 // The last column on either side of an open cut is often a ledge.
 // Follow it along its tangent instead of projecting individual tips into
 // the unsurveyed area. Never connect opposite banks at different levels.
 const edgeCells=[]
 for(let k=0;k<measured;k++){
  const t=queue[k]
  if(t<2*W||t>=n-2*W||t%W<2||t%W>=W-2)continue
  if(!coverage[t-W]||!coverage[t+W]||!coverage[t-1]||!coverage[t+1])edgeCells.push(t)
 }
 for(const t of edgeCells){
  const h=values[t]
  let sum=h,weight=1
  for(let j=-2;j<=2;j++)for(let i=-2;i<=2;i++){
   const p=t+j*W+i
   if(!coverage[p]||coverage[p-1]&&coverage[p+1]&&coverage[p-W]&&coverage[p+W])continue
   const w=Math.max(0,1-Math.abs(values[p]-h)/90)/(1+.18*(i*i+j*j))
   sum+=w*values[p];weight+=w
  }
  hidden[t]=sum/weight
 }
 for(const t of edgeCells)values[t]=hidden[t]
 // Continue this profile one cell past the drawable lip for normals.
 let count=0
 for(let k=measured;k<tail;k++){
  const t=queue[k]
  if(t<W||t>=n-W||t%W===0||t%W===W-1)continue
  if(coverage[t-1]||coverage[t+1]||coverage[t-W]||coverage[t+W])queue[count++]=t
 }
 for(let pass=0;pass<4;pass++){
  const src=pass%2?hidden:values,dst=pass%2?values:hidden
  for(let k=0;k<count;k++){
   const t=queue[k]
   let z=0,w=0
   for(const d of neighbours){
    const i=t+d,weight=coverage[i]?1:.15
    z+=src[i]*weight;w+=weight
   }
   dst[t]=z/w
  }
 }
 // Two small box passes give the camera a triangular kernel. Keep its
 // smoothed elevations separate from the geometry and point picking.
 const smooth=new Float32Array(n),tmp=new Float32Array(queue.buffer)
 function blur(src,dst,width,height,dx,dy){
  for(let j=0;j<height;j++){
   let i=j*dy,sum=3*src[i]+src[i+dx]+src[i+2*dx]
   for(let x=0;x<width;x++,i+=dx){
    dst[i]=sum*.2
    sum+=src[i+Math.min(3,width-1-x)*dx]-src[i-Math.min(2,x)*dx]
   }
  }
 }
 for(const source of [values,smooth]){
  blur(source,tmp,W,H,1,W)
  blur(tmp,smooth,H,W,W,1)
 }
 function sample(data,x,y){
  const u=clamp((x+5995)/10,0,W-1),v=clamp((4995-y)/10,0,H-1)
  const i=Math.min(W-2,Math.floor(u)),j=Math.min(H-2,Math.floor(v)),a=u-i,b=v-j,t=j*W+i
  return (1-b)*((1-a)*data[t]+a*data[t+1])+b*((1-a)*data[t+W]+a*data[t+W+1])
 }
 return {coverage,valid:(x,y)=>sample(coverage,x,y)>=64,cameraHeight:(x,y)=>sample(smooth,x,y)}
}


// A pair of adjacent cells can both report an overhead object rather
// than the floor. Only accept a replacement supported on all sides.
function trimDepthNeedles(values,coverage){
 const nearby=[-1201,-1200,-1199,-1,1,1199,1200,1201],fix=[]
 for(let y=100;y<900;y++)for(let i=y*1200+100;i<y*1200+1100;i++){
  const z=values[i]
  if(!coverage[i])continue
  const left=z-values[i-1],right=z-values[i+1]
  if(Math.abs(left)<35&&Math.abs(right)<35)continue
  const sign=left>=35||right>=35?1:-1
  let total=0,count=0,lo=Infinity,hi=-Infinity,gaps=0
  for(const d of nearby){
   const v=values[i+d]
   if(!coverage[i+d]){gaps++;continue}
   if(sign*(z-v)<35)continue
   total+=v;count++;lo=Math.min(lo,v);hi=Math.max(hi,v)
  }
  // Where a low outlier borders an unmapped cut, test the whole
  // measured half-ring. Do not pull down the opposite lip of a chasm.
  if(count>=7&&hi-lo<60||count>=5&&count+gaps===8&&hi-lo<32&&lo-z>120)
   fix.push(i,total/count)
 }
 for(let i=0;i<fix.length;i+=2)values[fix[i]]=fix[i+1]

 // Catch small, flat-topped blocks hundreds of metres above a continuous
 // floor (notably the overhead slab at the Lanayru mine). A shaft edge,
 // a ridge or a feature with even one unmeasured neighbour is ineligible.
 const group=[],seen=new Set()
 for(let y=100;y<900;y++)for(let i=y*1200+100;i<y*1200+1100;i++){
  if(!coverage[i]||!coverage[i-1]||!coverage[i-1200]||
    values[i]-Math.max(values[i-1],values[i-1200])<180)continue
  group.length=0;seen.clear();group.push(i);seen.add(i)
  let lo=Infinity,hi=-Infinity,sum=0,num=0,ok=true
  for(let j=0;j<group.length&&ok;j++)for(const d of nearby){
   const p=group[j]+d,h=values[p]
   if(!coverage[p]){ok=false;break}
   if(Math.abs(h-values[i])<25){
    if(!seen.has(p)){group.push(p);seen.add(p)}
    if(group.length>12){ok=false;break}
   }else if(values[i]-h>180){
    lo=Math.min(lo,h);hi=Math.max(hi,h);sum+=h;num++
   }else{ok=false;break}
  }
  if(!ok||!num||hi-lo>=30)continue
  const x=group.map(t=>t%1200),y=group.map(t=>Math.floor(t/1200))
  const dx=Math.max(...x)-Math.min(...x),dy=Math.max(...y)-Math.min(...y)
  if(dx>=1&&dx<=3&&dy>=1&&dy<=3)for(const t of group)values[t]=sum/num
 }
}

// The floor survey stops at impassable rock. Derive an open cut at the rim
// of each such region. Narrow interior islands become capped pillars. The
// exterior, large solid interiors and deep shaft cutouts stay open.
function rockRims(field){
 const {values,coverage,cameraHeight}=field,W=1200
 // Off-axis ledges must have the same width as axis-aligned ones. A
 // cardinal-only search left holes and square notches in diagonal walls.
 const offsets=[]
 for(let dy=-5;dy<=5;dy++)for(let dx=-5;dx<=5;dx++){
  const r=Math.hypot(dx,dy)
  if(r>0&&r<=5)offsets.push([dx+dy*W,r])
 }
 offsets.sort((a,b)=>a[1]-b[1])
 const solid=new Uint8Array(values.length),queue=new Int32Array(values.length)
 let total=0
 for(let j=100;j<900;j++)for(let i=100;i<1100;i++){
  const t=j*W+i
  if(coverage[t]||solid[t])continue
  let count=1,outer=false,x0=i,x1=i,y0=j,y1=j
  solid[t]=1;queue[0]=t
  function take(q){
   if(!coverage[q]&&!solid[q]){solid[q]=1;queue[count++]=q}
  }
  for(let a=0;a<count;a++){
   const p=queue[a],x=p%W,y=Math.floor(p/W)
   x0=Math.min(x,x0);x1=Math.max(x,x1);y0=Math.min(y,y0);y1=Math.max(y,y1)
   if(x===100||x===1099||y===100||y===899){outer=true;continue}
   take(p-1);take(p+1);take(p-W);take(p+W)
  }
  if(outer||count<3)continue
  const pillar=x1-x0<15&&y1-y0<15&&count>=5
  for(let a=0;a<count;a++){
   const p=queue[a],x=p%W,y=Math.floor(p/W)
   if(x>545&&x<600&&y>365&&y<450)continue
   let reach=0
   for(const pair of offsets)if(coverage[p+pair[0]]===255){reach=pair[1];break}
   if(!pillar&&!reach)continue
   const z=cameraHeight(x*10-5995,4995-y*10)
   const ridge=Math.sin(x*.71-y*.58)*5+Math.sin(x*.18+y*.12)*9
   const height=pillar?Math.min(157,48+5*Math.sqrt(count)+10*(reach||6)):22+Math.min(39,reach*15)
   coverage[p]=118
   values[p]=Math.min(-135,z+height+ridge)
   total++
  }
 }
 // Round only the reconstructed cap. Keep all measured floor heights
 // and the original cutouts, including those under Hyrule Castle.
 const cap=values.slice(),steps=[-W-1,-W,-W+1,-1,1,W-1,W,W+1]
 for(let p=0;p<coverage.length;p++)if(coverage[p]===118){
  let z=cap[p]*4,w=4
  for(const d of steps)if(coverage[p+d]===118){z+=cap[p+d];w++}
  values[p]=z/w
 }
 field.rims=total
}

// Close views add bounded midpoints on the GPU. No second height texture
// or denser download is needed. depthSample() uses the same construction
// for the pointer, labels, live positions and building contact tests.
const depthVertices=`
 out vec2 depthSlope;
 uniform bool refineDepth;
 vec2 offset=vec2(0.);
 float depthAt(ivec2 p){
   vec2 local=vec2(p)+offset;
   ivec2 limit=textureSize(samples,0)-1;
   if(all(greaterThanEqual(local,vec2(0.)))&&all(lessThanEqual(local,vec2(limit)))){
     if(refineDepth)return textureLod(samples,(local+.5)/vec2(limit+1),0.).r;
     return texelFetch(samples,p,0).r;
   }
   // Continue slope and shadow rays onto the neighbouring coarse
   // triangle instead of clamping them to the moving window.
   vec2 uv=(corner-5.)*.1+local/float(subdivision);
   ivec2 i=ivec2(floor(uv));
   vec2 f=fract(uv);
   float e=texelFetch(heights,i+ivec2(1,0),0).r;
   float s=texelFetch(heights,i+ivec2(0,1),0).r;
   if(f.x+f.y<=1.)return (1.-f.x-f.y)*texelFetch(heights,i,0).r+f.x*e+f.y*s;
   return (f.x+f.y-1.)*texelFetch(heights,i+1,0).r+(1.-f.y)*e+(1.-f.x)*s;
 }
 float depthMid(ivec2 p,ivec2 d){
   ivec2 limit=textureSize(samples,0)-1;
   float a=texelFetch(samples,clamp(p-d,ivec2(0),limit),0).r;
   float b=texelFetch(samples,p,0).r,c=texelFetch(samples,p+d,0).r;
   float e=texelFetch(samples,clamp(p+2*d,ivec2(0),limit),0).r;
   return clamp((9.*(b+c)-a-e)/16.,min(b,c),max(b,c));
 }
 float depthVertex(ivec2 p){
   ivec2 d=ivec2(offset*2.);
   if(all(equal(d,ivec2(0))))return texelFetch(samples,p,0).r;
   // Match the coarse exterior exactly at the boundary, including
   // every extra vertex between the two original edge endpoints.
   ivec2 limit=textureSize(samples,0)-1;
   if((d.x==0&&(p.x==0||p.x==limit.x))||(d.y==0&&(p.y==0||p.y==limit.y)))
     return .5*(texelFetch(samples,p,0).r+texelFetch(samples,p+d,0).r);
   float z=depthMid(p,d);
   if(d.x==1&&d.y==1)z=.5*(z+depthMid(p+ivec2(1,0),ivec2(-1,1)));
   return z;
 }
`

// Retain the map's contours, gloom and water. On near-vertical faces
// switch to striated basalt, lit independently of surface time and weather.
const depthFragment=`
 uniform highp sampler2D coverage;
 uniform float brightness;
 in vec2 depthSlope;
 void main(){
   vec2 uv=mapUV/vec2(12000.,10000.);
   float mask=texture(coverage,uv).r;
   vec3 p=vec3(mapUV,altitude);
   // Interpolate the surface gradient, not each triangle's face normal.
   // This keeps the dark rock boundary continuous along diagonal ridges.
   vec3 n=normalize(vec3(depthSlope,1.));
   float side=1.-smoothstep(.23,.71,abs(n.z));
   vec3 c=paper();
   float wall=1.-smoothstep(.47,.95,mask);
   float cliff=mix(grade,side,.35+.65*side);
   float key=dot(n,normalize(vec3(-.68,-.48,.73)));
   // Anchor the fine rock grain in world space so a steep face does not
   // stretch the map texture. Filter narrow mineral seams at a distance.
   float detail=1.-smoothstep(.45,2.8,max(length(dFdx(p)),length(dFdy(p))));
   float grit=grain(p*.15)+.45*grain(p*.54);
   float bed=p.z+grain(p/27.)*9.+grit*.82;
   float strata=grain(vec3(p.xy*.036,bed*.19));
   float ledge=grain(vec3(p.xy*.096,bed*.62));
   float fissure=1.-smoothstep(.01,.083,abs(ledge+.38*strata));
   vec3 rock=mix(vec3(.112,.122,.161),vec3(.25,.315,.353),.5+strata+.3*grit);
   rock*=1.+detail*(.35*ledge-.17*fissure+.12*grain(p*1.8));
   if(mask<.25)discard;
   float gloom=smoothstep(.05,.28,c.r-c.g)*smoothstep(.16,.48,abs(n.z));
   // Warm lava, cold mineral pools and purple gloom stay distinct from rock.
   float lava=smoothstep(.10,.32,c.r-c.g)*(1.-smoothstep(.10,.30,c.b-c.g));
   float pool=smoothstep(.04,.13,c.g-c.r)*(1.-smoothstep(.01,.12,c.b-c.g));
   vec3 floorInk=mix(c,c*vec3(1.22,1.21,.78)+vec3(.058,.029,0.)*strata,lava);
   floorInk=mix(floorInk,c*vec3(.75,1.14,1.23),pool);
   vec3 ink=mix(floorInk,rock,cliff*(1.-.37*gloom));
   ink=mix(ink,rock*vec3(.86,.79,.92)*(.87+side*.38),wall);
   float shade=mix(.87*light+.17,.89+.50*key,.48*cliff);
   vec3 albedo=ink*vec3(.89,.95,1.01)+vec3(.023,.033,.049);
   vec3 result=albedo*shade*brightness;
   // Lose light at the unsurveyed boundary, without a vertical curtain.
   vec2 d=vec2(22./12000.,22./10000.);
   float rim=.25*(texture(coverage,uv+d).r+texture(coverage,uv-d).r+
                    texture(coverage,uv+vec2(d.x,-d.y)).r+texture(coverage,uv+vec2(-d.x,d.y)).r);
   result*=mix(.42,1.,smoothstep(.25,.54,mask))*(.62+.38*rim);
   color=vec4(result,1.);
 }`

function depthControls(options,saveOptions){
 const messages={
  folder:'所选目录中没有地底地形，请选择游戏目录或 romfs 文件夹。',
  missing:'未找到地底地形，请选择本机游戏目录。',
  disk:'无法写入地底缓存，请检查目录权限和可用空间。',
  incompatible:'地底地形数据不完整，请检查游戏目录。'
 }
 let status={}
 function message(){
  if(status.ready&&!status.saved)return '地底地形仅供本次使用，请检查缓存目录权限和可用空间。'
  return messages[status.issue]||messages.incompatible
 }
 function mount(el){
  el.insertAdjacentHTML('beforeend','<label class="depthLight"><span>地底亮度</span><output></output><input type="range" min="60" max="150" step="5"></label>')
  const slider=el.querySelector('.depthLight input')
  function reflect(){
   for(const control of all('.depthLight')){
    control.querySelector('input').value=options.brightness
    control.querySelector('output').value=options.brightness+'%'
   }
  }
  slider.oninput=()=>{options.brightness=+slider.value;reflect();paint()}
  slider.onchange=saveOptions
  reflect()
 }
 return {mount,async open(){status=await request('/depths',{action:'open'});return status},message}
}
