"""Create evidence boards only, independent of the reconstruction and the verification crops."""
from settings import *
from PIL import Image,ImageFont,ImageDraw
import numpy as np
from pathlib import Path
G=R/'views';G.mkdir(exist_ok=True)
def font(n,b=True):
    return ImageFont.truetype('C:/Windows/Fonts/msyh'+('bd' if b else '')+'.ttc',n)
regions={
    'key':('钥匙',(1490,3500,1875,4082)),
    'ribbon':('蝴蝶结',(1170,4440,2668,5350)),
    'links':('整条金属链',(1730,4900,2206,6400)),
    'eyes':('双眼',(835,1770,2740,2550)),
    'left':('画面左眼',(897,1860,1670,2276)),
    'right':('画面右眼',(1980,2094,2694,2558)),
    'hair':('两侧发丝',(275,510,3015,1890)),
    'face':('面部',(238,318,3274,3180)),
    'all':('全图',(0,0,3544,7680))}
def resize(im,w):
    return im.resize((w,round(w*im.height/im.width)),Image.Resampling.LANCZOS)
def label(b,x,y,t,s=19,c='#213449',bold=True):
    ImageDraw.Draw(b).text((x,y),t,font=font(s,bold),fill=c)
def draw():
    a,b=Image.open(Q/'canvas.png'),Image.open(R/'Daniya-Paint09.png')
    nt=Image.open(R/'density.png');v=Image.open(R/'votes.png')
    for k,(name,box) in regions.items():
        p=a.crop(box);q=b.crop(box);m=nt.crop(box);z=v.crop(box)
        w=min(p.width,1570 if k!='all' else 1100)
        p,q,m,z=[resize(x,w) for x in [p,q,m,z]]
        mask=Image.composite(Image.new('RGB',p.size,'#007c69'),p,m.point(lambda x:0 if x==0 else 58+int(.55*x)))
        proposed=Image.composite(Image.new('RGB',p.size,'#cb3927'),p,z.point(lambda x:int(.68*x)))
        for key,im in [('before',p),('after',q),('area',mask),('detect',proposed)]:im.save(G/(k+'-'+key+'.png'))
        if k=='all':mask.save(R/'boundary.png')
    green='#077469'
    bg='#f6f5f0'
    p=Image.new('RGB',(1244,1170),bg)
    label(p,24,17,'DANIYA    /    PAINT 09',17,green)
    label(p,22,48,'从挂扣到齿尖，从睫毛到瞳孔',29)
    for i,pic in enumerate([a,b]):
        x=22+608*i
        label(p,x,106,['Paint07   底稿','Paint09   自动定界 · 线稿与上色'][i],23,green if i else '#213449')
        p.paste(resize(pic.crop((1954,2110,2704,2520)),590),(x,149))
        p.paste(resize(pic.crop((1496,3525,1856,4078)),410),(x,485))
        p.paste(resize(pic.crop((1810,5036,2136,6250)),168),(x+422,485))
    label(p,22,1127,'相同位置与比例。钥匙齿形、链环反光及新增睫毛均为重绘推断。',17,'#4e606d',False)
    p.save(R/'focus.png')
    cols=648
    keys=['eyes','hair','ribbon']
    h=sum(resize(a.crop(regions[k][1]),cols).height+14 for k in keys)+195
    p=Image.new('RGB',(1358,h),bg)
    label(p,23,12,'DANIYA    /    PAINT 09',17,green)
    label(p,22,48,'双眼、发束与格纹留白',29)
    for i,pic in enumerate([a,b]):
        x=22+665*i
        label(p,x,97,['Paint07','Paint09'][i],22,green if i else '#213449')
        y=140
        for k in keys:
            obj=resize(pic.crop(regions[k][1]),cols);p.paste(obj,(x,y));y+=obj.height+14
    label(p,22,y+2,'左右均取自完整成图。审稿页可单独查看初筛和采用范围。',17,'#4e606d',False)
    p.save(R/'summary.png')
    save(R/'crops.json',regions)
if __name__=='__main__':draw()
