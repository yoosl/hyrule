"""Replace alpha-card foliage with deterministic volumes for a texture-free map."""
from functools import lru_cache
import numpy as np
from scipy.spatial import ConvexHull


@lru_cache(maxsize=2)
def hull(detailed):
    # Rounded, uneven clusters. Smooth normals keep the highlights continuous.
    n=22 if detailed else 11
    t=np.arange(n)
    z=1-2*(t+.5)/n
    r=np.sqrt(1-z*z)
    a=t*2.39996323
    p=np.column_stack((r*np.sin(a),z,r*np.cos(a)))
    faces=ConvexHull(p).simplices.copy()
    v=p[faces]
    rev=(np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0])*v[:,0]).sum(axis=1)<0
    faces[rev]=faces[rev,::-1]
    return p,faces


def foliage(data,near):
    # Card vertices describe the crown's actual silhouette, including gaps
    # between branches. Hanging leaves use smaller vertical clusters.
    pts=data['xyz']
    rng=np.random.default_rng(1907+len(pts))
    centre=pts.mean(axis=1)
    low=pts[:,:,1].max()<78
    step=(3.1 if low else 10.3)*(1 if near else 1.55)
    anchors=np.concatenate((centre,pts.reshape(-1,3))) if low or near else centre
    cells=np.floor(anchors/step).astype('i4')
    _,inv=np.unique(cells,axis=0,return_inverse=True)
    inv=inv.ravel()
    roots=np.array([np.bincount(inv,v)/np.bincount(inv) for v in anchors.T]).T
    roots+=rng.uniform(-.11,.11,roots.shape)*step
    extent=np.array([.64,.83,.60] if low else [1.01,.76,.98])
    outer=step*extent*rng.uniform(.66,1.07,roots.shape)
    if near:
        # Smaller tufts break up the outline of each larger mass.
        offset=rng.standard_normal(roots.shape)
        offset[:,1]+=.56
        offset/=np.maximum(.01,np.linalg.norm(offset,axis=1,keepdims=True))
        roots=np.vstack((roots,roots+offset*outer*.98))
        outer=np.vstack((outer,outer*rng.uniform(.33,.60,outer.shape)))
    directions,faces=hull(near)
    unit=directions[None,:,:]*rng.uniform(.82,1.17,(len(roots),len(directions),1))
    pos=roots[:,None,:]+unit*outer[:,None,:]
    normals=unit/outer[:,None,:]
    normals/=np.linalg.norm(normals,axis=2,keepdims=True)
    shade=np.clip(.44+.32*unit[:,:,1]+.20*rng.random((len(roots),1))+(pos[:,:,1]-100)*.0015,.12,1)
    verts=np.empty((len(roots),len(directions)),data.dtype)
    verts['xyz']=pos
    verts['norm']=np.rint(normals*127)
    verts['light']=np.rint(shade*255)
    return verts[:,faces].reshape(-1,3)
