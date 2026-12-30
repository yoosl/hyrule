// HCR1 keeps vertical faces, overhangs and cave openings as indexed
// triangles. Ground picking uses the envelope computed by ground-builder.
// The offline builder sorts triangles into spatial runs. Bound short runs,
// then coalesce adjacent visible ones so zooming in also reduces GPU work.
function cliffRanges(vertices,indices){
 const ranges=[]
 // Reject malformed geometry that would rasterize an unbounded number
 // of cells, even when all the indices are technically valid.
 let work=0
 for(let at=0;at<indices.length;at+=3*3072){
  const end=Math.min(indices.length,at+3*3072)
  let l=Infinity,t=Infinity,lo=Infinity,r=-Infinity,b=-Infinity,hi=-Infinity
  for(let i=at;i<end;i+=3){
   const u=indices[i]*4,v=indices[i+1]*4,w=indices[i+2]*4
   if(Math.max(u,v,w)>=vertices.length)return null
   const x1=Math.min(vertices[u],vertices[v],vertices[w]),x2=Math.max(vertices[u],vertices[v],vertices[w])
   const y1=Math.min(vertices[u+1],vertices[v+1],vertices[w+1]),y2=Math.max(vertices[u+1],vertices[v+1],vertices[w+1])
   l=Math.min(l,x1);r=Math.max(r,x2);t=Math.min(t,y1);b=Math.max(b,y2)
   lo=Math.min(lo,vertices[u+2],vertices[v+2],vertices[w+2])
   hi=Math.max(hi,vertices[u+2],vertices[v+2],vertices[w+2])
   work+=(1+Math.floor((x2-x1)/20))*(1+Math.floor((y2-y1)/20))
   if(work>16000000)return null
  }
  ranges.push({at,end,x:(l+r)/64,z:(t+b)/64,h:(lo+hi)/64,rx:(r-l)/64,rz:(b-t)/64,rh:(hi-lo)/64})
 }
 return ranges
}

function cliffPage(bytes,offset,id){
 if(bytes.byteLength<offset+12)return null
 const [magic,nv,nt]=new Uint32Array(bytes,offset,3)
 if(magic!==0x31524348||nv<3||nv>750000||nt<1||nt>750000||bytes.byteLength!==offset+12+8*nv+12*nt)return null
 const vertices=new Int16Array(bytes,offset+12,4*nv),indices=new Uint32Array(bytes,offset+12+8*nv,3*nt)
 const ranges=cliffRanges(vertices,indices)
 if(!ranges)return null
 return {id,vertices,indices,ranges,x:id%30*400+5,z:Math.floor(id/30)*400+5}
}

function makeCliffFaces(gl,program){
 const enabled=gl.getUniformLocation(program,'outcrop'),origin=gl.getUniformLocation(program,'rockOrigin')
 const extent=gl.getUniformLocation(program,'rockWindow'),pages=new Map()
 function free(o){
  gl.deleteBuffer(o.buffer);gl.deleteBuffer(o.index);gl.deleteVertexArray(o.vao)
 }
 function upload(face){
  const buffer=gl.createBuffer(),index=gl.createBuffer(),vao=gl.createVertexArray()
  gl.bindVertexArray(vao)
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,face.vertices,gl.STATIC_DRAW)
  gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,4,gl.SHORT,false,8,0)
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,index);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,face.indices,gl.STATIC_DRAW)
  pages.set(face,{vao,buffer,index})
 }
 function draw(detail,cam){
  const faces=detail?.faces||[]
  for(const [face,o] of pages)if(!faces.includes(face)){free(o);pages.delete(face)}
  if(!faces.length)return
  gl.uniform1i(enabled,1)
  gl.uniform3f(extent,detail.x0+6000,detail.z0+5000,detail.size*10)
  const {a,b,c,s,gain,anchor}=cam,C=Math.abs(c),S=Math.abs(s)
  const dx=cam.width/(2*k)+1,dy=cam.height/(2*k)+1
  for(const f of faces){
   if(!pages.has(f))upload(f)
   gl.bindVertexArray(pages.get(f).vao)
   gl.uniform2f(origin,f.x,f.z)
   let start=-1
   const x=f.x-6000-cx,z=f.z-5000+cy
   for(const r of f.ranges){
    const u=x+r.x,v=z+r.z
    const onX=Math.abs(c*u+s*v)<=dx+C*r.rx+S*r.rz
    const inRim=Math.max(Math.abs(f.x+r.x-detail.x0-6000-detail.size*5)+r.rx,
                         Math.abs(f.z+r.z-detail.z0-5000-detail.size*5)+r.rz)>detail.size*5-50
    const onY=inRim||Math.abs((s*u-c*v)*a+(r.h-anchor)*b*gain)<=dy+(S*r.rx+C*r.rz)*a+r.rh*b*gain
    if(onX&&onY){
     if(start<0)start=r.at
    }else if(start>=0){
     gl.drawElements(gl.TRIANGLES,r.at-start,gl.UNSIGNED_INT,start*4)
     start=-1
    }
   }
   if(start>=0)gl.drawElements(gl.TRIANGLES,f.indices.length-start,gl.UNSIGNED_INT,start*4)
  }
  gl.bindVertexArray(null);gl.uniform1i(enabled,0)
 }
 return {draw,release(){for(const o of pages.values())free(o);pages.clear()}}
}
