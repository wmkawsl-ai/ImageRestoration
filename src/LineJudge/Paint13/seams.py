"""Minimum-cost seams shared by the multi-window study and the general workflow."""
import cv2 as cv
import numpy as np


def find_cut(a,b,center):
    """Minimum-cost connected path in a common overlap, computed at H3 scale."""
    h,w=a.shape[:2]
    x=np.arange(w,dtype='f')
    delta=cv.absdiff(a[:,:,:3],b[:,:,:3]).astype('f').mean(2)
    cost=cv.GaussianBlur(delta,(9,9),1.65)
    for t in (a,b):
        y=cv.cvtColor(t,cv.COLOR_BGRA2GRAY)
        grad=cv.morphologyEx(y,cv.MORPH_GRADIENT,np.ones((3,3),np.uint8))
        cost+=.18*grad
    dist=abs(x-center*w)
    cost+=.036*dist+np.maximum(0,dist-.24*w)*.35
    cost[:, :17]=cost[:, -17:]=1e7
    prev=cost[0].copy()
    links=np.zeros((h,w),np.int8)
    for i in range(1,h):
        border=np.pad(prev,1,constant_values=1e9)
        paths=np.stack((border[:-2]+1,border[1:-1],border[2:]+1))
        links[i]=paths.argmin(0)-1
        prev=cost[i]+paths.min(0)
    p=np.empty(h,np.int32)
    p[-1]=prev.argmin()
    for i in range(h-1,0,-1):
        p[i-1]=p[i]+links[i,p[i]]
    if p.min() <= 14 or p.max() >= w-14:
        raise ValueError('Cut too close to tile edge')
    return p
