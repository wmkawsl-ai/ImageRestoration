"""PSD v1. Bottom RGB color layer and top RGBA line art in normal mode + full composite."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'StrokeStudy'))
from common import load,rgb,np,dump,sha
from PIL import Image
from pytoshop import core,codecs,enums,image_data,layers,tagged_block
import re
class Packet:
    runs=re.compile(rb'(.)\1{3,127}',re.S)
    @staticmethod
    def encode(row):
        buf=bytearray();p=0;b=bytes(row)
        def literal(i,end):
            while i<end:
                hi=min(end,i+128);buf.append(hi-i-1);buf.extend(b[i:hi]);i=hi
        for m in Packet.runs.finditer(b):
            literal(p,m.start())
            buf.append(257-len(m[0]));buf.append(b[m.start()]);p=m.end()
        literal(p,len(b))
        if len(buf)%2:buf.append(128)
        return bytes(buf)
    @staticmethod
    def decode(data,h,w,bpp,version):
        assert bpp==1 and version==1
        return Image.frombytes('L',(w,h),data[h*2:],'packbits','L').tobytes()
codecs.packbits=Packet
def export(R,stem):
    path=R/(stem+'.psd')
    layersrc=[('Color','上色',rgb(R/'color.png')[:,:,::-1]),('Ink','线稿',load(R/'ink.png')[:,:,[2,1,0,3]])]
    out=rgb(R/(stem+'.png'))[:,:,::-1]
    h,w=out.shape[:2]
    comp=enums.Compression.rle
    rec=[]
    for ascii_name,title,src in layersrc:
        channels={i:layers.ChannelImageData(image=np.ascontiguousarray(src[:,:,i]),compression=comp) for i in ([0,1,2] if src.shape[-1]==3 else [-1,0,1,2])}
        rec.append(layers.LayerRecord(name=ascii_name,bottom=h,right=w,channels=channels,blocks=[tagged_block.UnicodeLayerName(name=title)]))
    psd=core.PsdFile(height=h,width=w,num_channels=3,layer_and_mask_info=layers.LayerAndMaskInfo(layer_info=layers.LayerInfo(layer_records=rec)),
                     image_data=image_data.ImageData(channels=np.ascontiguousarray(out.transpose(2,0,1)),compression=comp))
    with path.open('wb') as f:psd.write(f)
    print('written',path.stat().st_size,flush=True)
    with path.open('rb') as f:
        psd=core.PsdFile.read(f)
        records=psd.layer_and_mask_info.layer_info.layer_records
        assert len(records)==2
        for (alias,title,src),rec in zip(layersrc,records):
            assert rec.name==alias and rec.opacity==255 and rec.visible
            assert rec.blend_mode==enums.BlendMode.normal
            assert len(rec.channels)==src.shape[2]
            for i,c in rec.channels.items():
                assert np.array_equal(c.image,src[:,:,i]),(alias,i)
            print(alias,len(rec.channels),'planes checked',flush=True)
        assert np.array_equal(psd.image_data.channels,out.transpose(2,0,1))
    with Image.open(path) as test:
        assert np.array_equal(np.asarray(test),out)
        print('Pillow composite verified')
    dump(R/'psd.json',dict(sha256=sha(path),bytes=path.stat().st_size,layer_names=['上色','线稿'],planes_equal=7,composite_equal=True))
if __name__=='__main__':
    from settings import R
    export(R,'Daniya-Paint09')
