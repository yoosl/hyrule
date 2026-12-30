// Project both the ground and buildings into the same light-space. The shadow
// atlas snaps to a world grid, independent of the camera's rotation.
const sunProject=lightUniforms+`
 vec3 lightPoint(vec3 point,vec3 box){
   vec2 uv=(point.xz+castSlope*(point.y-155.)-box.xy)/box.z+.5;
   return vec3(uv,.80-point.y/1440.);
 }`
const sunShadow=sunProject+lightPalette+`
 uniform highp sampler2DShadow shadows;
 uniform vec3 shadowCenter;
 float daylight(vec3 point){
   if(shadowCenter.z<1.)return 1.;
   vec3 uv=lightPoint(point,shadowCenter);
   float extent=max(abs(uv.x-.5),abs(uv.y-.5));
   if(extent>.499)return 1.;
   uv.z-=.00040;
   float exposure=texture(shadows,uv);
   if(shadowCenter.z<1500.){
     vec2 px=.72/vec2(textureSize(shadows,0));
     exposure=.36*exposure+.16*(
       texture(shadows,uv+vec3(px,0.))+texture(shadows,uv-vec3(px,0.))+
       texture(shadows,uv+vec3(px.x,-px.y,0.))+texture(shadows,uv-vec3(px.x,-px.y,0.)));
   }
   return 1.-tone.w*(1.-exposure)*(1.-smoothstep(.43,.499,extent));
 }`
function makeArchitecture(gl,quality){
 const prog=gl.createProgram(),vao=gl.createVertexArray(),buffer=gl.createBuffer()
 const fb=gl.createFramebuffer(),stream=makeBuildingStream(gl,quality)
 let area=null,map=null,stamp='',cells=[],shadow=[0,0,0]
 const dimension=quality==='low'?512:quality==='medium'?1024:2048
 function shader(type,text){
  const s=gl.createShader(type)
  gl.shaderSource(s,'#version 300 es\nprecision highp float;\n'+text);gl.compileShader(s)
  if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s))
  gl.attachShader(prog,s);gl.deleteShader(s)
 }
 shader(gl.VERTEX_SHADER,sunProject+`
  layout(location=0) in vec4 local;
  layout(location=1) in vec4 tint;
  layout(location=2) in vec3 surfaceNormal;
  layout(location=3) in float visibility;
  uniform vec2 origin;
  uniform bool sunlight;
  uniform vec3 center,scale,shadowCenter;
  uniform vec4 rotation;
  out vec3 p,base,N;
  out float ambient;
  flat out float kind;
  void main(){
    p=local.xyz/32.+vec3(origin.x,0.,origin.y);
    base=tint.rgb;
    kind=round(tint.w*255.);
    N=surfaceNormal;
    ambient=visibility;
    if(sunlight){
      gl_Position=vec4(lightPoint(p,shadowCenter)*2.-1.,1.);
      return;
    }
    vec2 d=vec2(p.x,-p.z)-center.xy;
    float x=rotation.x*d.x-rotation.y*d.y;
    float y=rotation.y*d.x+rotation.x*d.y;
    float datum=(kind==3.||kind==12.||kind==15.)?p.y:local.w/32.;
    float up=(datum-center.z)*scale.z+p.y-datum;
    gl_Position=vec4(x*scale.x,(y*rotation.z+up*rotation.w)*scale.y,
                     (y*rotation.w-up*rotation.z)/22000.,1.);
  }`)
 shader(gl.FRAGMENT_SHADER,sunShadow+`
  in vec3 p,base,N;
  in float ambient;
  flat in float kind;
  uniform bool sunlight;
  uniform highp sampler3D stoneNoise;
  uniform vec3 viewDir;
  out vec4 outColor;
  float noiseAt(vec3 uv){return textureLod(stoneNoise,uv/64.,0.).r-.5;}
  float band(float u,float w){
    float d=abs(fract(u+.5)-.5);
    return (1.-smoothstep(0.,.06+w*.65,d))*(1.-smoothstep(.21,.95,w));
  }
  void main(){
    if(sunlight){outColor=vec4(1.);return;}
    vec3 geom=normalize(cross(dFdx(p),dFdy(p)));
    vec3 n=geom;
    if(dot(N,N)>.20){
      vec3 baked=normalize(N);
      if(dot(baked,geom)<0.)baked=-baked;
      n=normalize(mix(geom,baked,.81));
    }
    vec3 sun=lightDir();
    float diffuse=max(0.,dot(n,sun));
    float sky=clamp(.55+.45*n.y,0.,1.);
    float light=daylight(p);
    float ao=(.49+.31*sky+.36*diffuse)*(.72+.28*ambient);
    float gloss=max(0.,dot(normalize(sun+viewDir),n));
    float rim=pow(1.-clamp(dot(n,viewDir),0.,1.),3.);
    vec3 c=base*vec3(1.025,1.,.968);
    // All ornament follows the surface in world units, including rotated roofs.
    vec2 axis=length(geom.xz)>.1?normalize(geom.xz):vec2(1.,0.);
    vec2 wall=vec2(dot(p.xz,vec2(-axis.y,axis.x)),p.y);
    vec2 uv=abs(geom.y)>.85?p.xz:wall;
    vec2 width=fwidth(uv);
    float spread=length(fwidth(p));
    float grain=noiseAt(p*.52);
    float fine=1.-smoothstep(.40,1.25,spread);
    if(kind==3.||kind==12.){
      float broad=noiseAt(p*.065);
      float warp=noiseAt(p*.16);
      float stratum=noiseAt(vec3(p.xz*.06,(p.y+broad*5.+warp*2.)*.27));
      c=mix(vec3(.42,.35,.21)+.16*broad,vec3(.38,.32,.15)+.24*warp,smoothstep(.53,.95,n.y));
      if(kind==12.)c=mix(base,c,.18+.23*broad);
      c*=1.+.21*stratum+.12*grain;
    }else if(kind==15.){
      float deposit=noiseAt(p*.043)+.37*noiseAt(p*.19);
      float vein=noiseAt(vec3(p.xz*.10,p.y*.036));
      c=mix(vec3(.21,.125,.108),vec3(.52,.323,.235),clamp(deposit+.49+.18*n.y,0.,1.));
      c*=1.+.22*grain+.24*vein;
    }else if(kind==13.){
      // Individual overlapping tufts have soft normals and mottled skylight.
      float branch=noiseAt(p*.088)+.4*noiseAt(p*.27);
      float leaves=noiseAt(p*.81)+.45*noiseAt(p*1.73);
      float speckle=(1.-smoothstep(.6,2.8,spread))*smoothstep(.0,.32,leaves);
      vec3 shadowLeaf=vec3(.10,.235,.125),sunLeaf=vec3(.50,.64,.236);
      float growth=clamp(.42+.38*branch+.41*(ambient-.5)+.21*n.y+.11*speckle,0.,1.);
      c=mix(shadowLeaf,sunLeaf,growth)*(1.+.23*leaves+.07*rim);
      ao=.68+.26*sky+.23*diffuse;
      light=mix(light,1.,.34);
    }else if(kind==14.){
      float ridges=noiseAt(vec3(p.xz*.55,p.y*.08))+.32*noiseAt(vec3(p.xz*1.5,p.y*.14));
      float moss=smoothstep(.16,.73,n.y+.51*noiseAt(p*.13));
      c=mix(base,vec3(.45,.49,.19),moss*.65)*(1.+.41*ridges+.125*grain);
    }else if(kind==1.||kind==11.){
      vec2 brick=uv*vec2(.77,1.62);
      brick.x+=mod(floor(brick.y),2.)*.5;
      float line=max(band(brick.y,width.y*1.62),band(brick.x,width.x*.77));
      c*=1.+.13*grain-.19*line*fine+.065*noiseAt(vec3(floor(brick),3.))*fine;
      if(kind==11.)c+=vec3(.13,.18,.22)*(.6*rim+pow(gloss,12.));
    }else if(kind==6.||kind==9.){
      vec2 tile=wall*vec2(2.25,2.3);
      float course=band(tile.y,width.y*2.3);
      float flute=cos(tile.x*6.2832+mod(floor(tile.y),2.)*3.1416);
      c*=1.+.10*grain+fine*(kind==6.?(.065*flute-.24*course):.21*noiseAt(vec3(wall.x*5.,wall.y*.45,1.)));
      c+=vec3(.08,.068,.045)*pow(gloss,10.);
    }else if(kind==4.){
      float seams=band(uv.y*2.65,width.y*2.65);
      c*=1.+.13*grain+fine*(.17*noiseAt(vec3(uv.x*.54,uv.y*4.,2.))-.20*seams);
    }else if(kind==7.){
      c*=1.+.085*grain+.12*rim;
    }else if(kind==2.){
      c=mix(c,vec3(.32,.61,.73),.27+.31*rim)+vec3(.93,.80,.48)*pow(gloss,16.);
    }else if(kind==5.){
      c+=vec3(.32,.29,.21)*(pow(gloss,18.)+.31*rim);
    }else c*=1.+.064*grain;
    c=c*ao*light+vec3(.028,.041,.056)*(1.-sky)+vec3(.035,.052,.06)*rim;
    c=skyTint(c,diffuse*light);
    // Keep the shrine's opaque jade core unlit. Only actual window panes
    // and lamp materials receive a warm interior glow after sunset.
    if(kind==2.&&base.r>.13&&base.g<.85&&abs(n.y)<.64){
      float lit=.90+.075*noiseAt(p*.42);
      c=mix(c,vec3(1.,.71,.32)*lit,tone.y);
    }
    if(kind==8.||(kind==2.&&base.g>.85)){
      c=base*(1.02+.13*rim+tone.y*.075);
    }
    outColor=vec4(c,1.);
  }`)
 gl.linkProgram(prog)
 if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(prog))
 const lighting=bindMapLight(gl,prog)
 const uniforms=new Map()
 const loc=k=>{if(!uniforms.has(k))uniforms.set(k,gl.getUniformLocation(prog,k));return uniforms.get(k)}
 gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer)
 gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,4,gl.SHORT,false,12,0)
 gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,4,gl.UNSIGNED_BYTE,true,12,8)
 gl.bindVertexArray(null)
 gl.vertexAttrib1f(3,1)
 function depthTexture(size){
  const t=gl.createTexture()
  gl.activeTexture(gl.TEXTURE7);gl.bindTexture(gl.TEXTURE_2D,t)
  const param=(k,v)=>gl.texParameteri(gl.TEXTURE_2D,k,v)
  param(gl.TEXTURE_MIN_FILTER,gl.LINEAR);param(gl.TEXTURE_MAG_FILTER,gl.LINEAR)
  param(gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);param(gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE)
  param(gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE);param(gl.TEXTURE_COMPARE_FUNC,gl.LEQUAL)
  gl.texStorage2D(gl.TEXTURE_2D,1,gl.DEPTH_COMPONENT24,size,size)
  return t
 }
 // Keep a complete sampler during the depth pass, and avoid reserving a large
 // target on machines without regional data or when the user hides buildings.
 const empty=depthTexture(1)
 function shadowTarget(){
  if(!map)map=depthTexture(dimension)
  gl.bindFramebuffer(gl.FRAMEBUFFER,fb)
  gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,map,0)
  gl.drawBuffers([gl.NONE]);gl.readBuffer(gl.NONE)
  if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)===gl.FRAMEBUFFER_COMPLETE)return true
  gl.bindFramebuffer(gl.FRAMEBUFFER,null)
  gl.bindTexture(gl.TEXTURE_2D,empty)
  return false
 }
 function prepare(scene,terrain,cam,enabled,refresh){
  // Old three-area installations can still use their embedded triangle lists.
  const old=cityCells.length?null:scene
  if(old!==area){
   area=old
   gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer)
   gl.bufferData(gl.ARRAY_BUFFER,old?old.mesh:0,gl.STATIC_DRAW)
   gl.bindVertexArray(null)
  }
  if(refresh){
   cells=stream.plan(cam,enabled).slice()
   if(area)cells.push({key:area.id,x:area.x,z:area.z,vao,groups:area.groups,count:area.mesh.byteLength/12})
  }
  const span=k>4?480:k>1.8?896:k>.69?1536:2560
  const snap=v=>Math.round(v*8/span)*span/8
  const anchor=cam.anchor-155
  const [sx,sz]=cam.light.slope
  const box=[snap(cx+sx*anchor),snap(-cy+sz*anchor),span]
  // A change of sun direction also invalidates a stationary shadow map.
  const target=quality!=='low'&&cells.length?[...box,sx,sz,...cells.map(t=>t.key)].join():''
  if(stamp!==target){
   stamp=target
   shadow=[0,0,0]
   gl.activeTexture(gl.TEXTURE7)
   if(!target&&map){
    gl.bindTexture(gl.TEXTURE_2D,empty)
    gl.bindFramebuffer(gl.FRAMEBUFFER,fb)
    gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,null,0)
    gl.bindFramebuffer(gl.FRAMEBUFFER,null)
    gl.deleteTexture(map);map=null
   }
   if(target&&shadowTarget()){
    gl.useProgram(prog)
    lighting(cam.light)
    gl.bindTexture(gl.TEXTURE_2D,empty)
    gl.uniform1i(loc('shadows'),7);gl.uniform1i(loc('stoneNoise'),4)
    gl.viewport(0,0,dimension,dimension);gl.clear(gl.DEPTH_BUFFER_BIT)
    gl.uniform3fv(loc('shadowCenter'),box);gl.uniform1i(loc('sunlight'),1)
    gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1.2,1.)
    for(const tile of cells){
     gl.bindVertexArray(tile.vao);gl.uniform2f(loc('origin'),tile.x,tile.z)
     if(tile.element)gl.drawElements(gl.TRIANGLES,tile.count,gl.UNSIGNED_INT,0)
     else gl.drawArrays(gl.TRIANGLES,0,tile.count)
    }
    gl.disable(gl.POLYGON_OFFSET_FILL);gl.bindVertexArray(null)
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.bindTexture(gl.TEXTURE_2D,map)
    shadow=box
   }
  }
  gl.useProgram(terrain)
  gl.uniform1i(gl.getUniformLocation(terrain,'shadows'),7)
  gl.uniform3fv(gl.getUniformLocation(terrain,'shadowCenter'),shadow)
 }
 let triangles=0
 function draw(cam,terrain){
  triangles=0
  if(!cells.length)return
  gl.useProgram(prog)
  lighting(cam.light)
  gl.uniform1i(loc('sunlight'),0);gl.uniform1i(loc('shadows'),7);gl.uniform1i(loc('stoneNoise'),4)
  gl.uniform3fv(loc('shadowCenter'),shadow)
  gl.uniform4f(loc('rotation'),cam.c,cam.s,cam.a,cam.b)
  gl.uniform3f(loc('viewDir'),-cam.s*cam.b,cam.a,cam.c*cam.b)
  gl.uniform3f(loc('center'),cx,cy,cam.anchor)
  gl.uniform3f(loc('scale'),2*k/cam.width,2*k/cam.height,cam.gain)
  for(const tile of cells){
   gl.bindVertexArray(tile.vao);gl.uniform2f(loc('origin'),tile.x,tile.z)
   let start=0,count=0
   function flush(){
    if(!count)return
    if(tile.element)gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_INT,start*4)
    else gl.drawArrays(gl.TRIANGLES,start,count)
    triangles+=count/3
    count=0
   }
   for(const [first,size,x0,y0,z0,x1,y1,z1,datum] of tile.groups){
    const dx=(x0+x1)/2-cx,dy=-(z0+z1)/2-cy,r=(x1-x0+z1-z0)/2
    const u=cam.c*dx-cam.s*dy
    const v=(cam.s*dx+cam.c*dy)*cam.a+((datum-cam.anchor)*cam.gain+(y0+y1)/2-datum)*cam.b
    if(Math.abs(u)>cam.width/(2*k)+r||Math.abs(v)>cam.height/(2*k)+r*cam.a+(y1-y0)/2+(cam.gain-1)*Math.max(Math.abs(y0-datum),Math.abs(y1-datum)))continue
    if(Math.max(r,y1-y0)*k<1.16)continue
    if(count&&start+count!==first)flush()
    if(!count)start=first
    count+=size
   }
   flush()
  }
  gl.bindVertexArray(null);gl.useProgram(terrain)
 }
 function release(){
  stream.release()
  gl.deleteFramebuffer(fb);gl.deleteTexture(map);gl.deleteTexture(empty)
  gl.deleteVertexArray(vao);gl.deleteBuffer(buffer);gl.deleteProgram(prog)
 }
 return {prepare,draw,release,get loading(){return stream.busy},get revision(){return stream.revision},
  get stats(){return {...stream.stats,triangles}}}
}
