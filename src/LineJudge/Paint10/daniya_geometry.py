import numpy as np

def track(line,n):
    s=np.linspace(0,1,max(32,int(line['length']*1.4)))
    nodes=np.array(line['nodes'])
    index=np.clip(np.searchsorted(nodes,s,side='right')-1,0,len(nodes)-2)
    r=(s-nodes[index])/(nodes[index+1]-nodes[index])
    weights=np.stack([(1-r)**3,3*r*(1-r)**2,3*r*r*(1-r),r**3],1)
    xy=np.einsum('ik,ikj->ij',weights,np.array(line['bezier'])[index])
    return (xy+.5)*n/1024-.5
