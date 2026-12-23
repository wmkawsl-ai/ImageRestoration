"""RGB-free full-field ink prediction with a global thumbnail and an aligned local crop."""
from pathlib import Path
R=Path(__file__).resolve().parents[3]/'data/models/line'
N=160
G=128
import torch,math
from torch import nn
from torch.nn import functional as F
torch.set_num_threads(4)
torch.backends.cudnn.allow_tf32=True
torch.backends.cuda.matmul.allow_tf32=True
fmt=torch.channels_last
def conv(i,o,s=1):
    return nn.Sequential(nn.Conv2d(i,o,3,s,1,bias=False),nn.BatchNorm2d(o),nn.SiLU())
def block(i,o,s=1):
    return nn.Sequential(conv(i,o,s),conv(o,o))
def offsets(n,device):
    t=(torch.arange(n,device=device)+.5)/n
    return torch.stack(torch.meshgrid(t,t,indexing='xy'),-1)
def features(x):
    smooth=F.avg_pool2d(x,5,stride=1,padding=2,count_include_pad=False)
    mid=F.interpolate(F.avg_pool2d(x,8),scale_factor=8,mode='bilinear',align_corners=False)
    return torch.cat((x*2-1,(smooth-x)*13,(mid-x)*5),1)
class Survey(nn.Module):
    def __init__(self):
        super().__init__()
        self.thumbnail=nn.Sequential(conv(3,16,2),conv(16,32,2),conv(32,64,2),conv(64,64))
        self.kv=nn.Conv2d(66,128,1)
        self.q=nn.Conv2d(82,64,1)
        self.mix=conv(128,48)
        self.register_buffer('coords',offsets(16,'cpu').permute(2,0,1)[None]*2-1)
        self.register_buffer('tile',offsets(N//8,'cpu')[None])
    def forward(self,global_view,box,local,enabled):
        env=self.thumbnail(features(global_view).contiguous(memory_format=fmt))
        b=len(local)
        grid=(box[:,None,None,:2]+self.tile*box[:,None,None,2:])*2-1
        near=F.grid_sample(env.float(),grid,mode='bilinear',padding_mode='border',align_corners=False)
        def heads(x):return x.flatten(2).transpose(1,2).reshape(b,-1,4,16).transpose(1,2).contiguous()
        q=heads(self.q(torch.cat((local,grid.permute(0,3,1,2).to(local.dtype)),1)))
        k,v=self.kv(torch.cat((env,self.coords.expand(b,-1,-1,-1).to(env.dtype)),1)).chunk(2,1)
        far=F.scaled_dot_product_attention(q,heads(k),heads(v)).transpose(1,2).reshape(b,N//8,N//8,64).permute(0,3,1,2)
        fused=self.mix(torch.cat((near.to(far.dtype),far),1).contiguous(memory_format=fmt))
        if self.training:fused=fused*(torch.rand((b,1,1,1),device=local.device)>.12).to(fused.dtype)
        elif not enabled:fused=torch.zeros_like(fused)
        return fused
class InkNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.global_net=Survey()
        self.first=block(12,32)
        self.mid=block(32,48,2)
        self.deep=block(48,80,2)
        self.join=block(128,80)
        self.reach=block(80,96,2)
        self.up3=block(176,80)
        self.up2=block(128,48)
        self.up1=block(80,32)
        self.output=nn.Sequential(conv(32,32),nn.Conv2d(32,4,1),nn.PixelShuffle(2))
        self.aux=nn.Conv2d(48,1,1)
        nn.init.constant_(self.output[1].bias,-2.1)
    def forward(self,x,full,box,enabled=True):
        a=self.first(F.pixel_unshuffle(features(x),2).contiguous(memory_format=fmt))
        b=self.mid(a);c=self.deep(b)
        d=self.join(torch.cat((c,self.global_net(full,box,c,enabled)),1))+c
        def up(u,v):return torch.cat((F.interpolate(u,scale_factor=2,mode='nearest'),v),1).contiguous(memory_format=fmt)
        t=self.up3(up(self.reach(d),d));m=self.up2(up(t,b))
        return self.output(self.up1(up(m,a))).float(),self.aux(m).float()
def load(name='chosen.pt'):
    ck=torch.load(R/name,map_location='cpu',weights_only=True)
    model=InkNet()
    model.load_state_dict(ck['net'])
    return model.cuda().to(memory_format=fmt).eval(),ck
