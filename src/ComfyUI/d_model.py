from pathlib import Path
import os,sys,hashlib,json,time
root=Path(__file__).resolve().parent
request=sys.argv[1:];sys.argv=sys.argv[:1]
src=root/'runtime'
sys.path.insert(0,str(src));os.chdir(src)
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
import torch,numpy as np
from PIL import Image
import comfy.sd as sd,comfy.utils as cu,comfy.model_management as mm,comfy.sample
from comfy_extras.nodes_minimax_h3 import _image_refs, _size_short_edge,IMAGE_REF_SHORT_EDGE,IMAGE_REF_VAE_MAX_SHORT_EDGE
import node_helpers,gc
project=root.parents[1]
weights=project/'data/models/h3'
text=project.parent/'comfyui/models/text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors'
vae_file=weights/'minimax_h3_image_vae_fp16.safetensors'
diff=weights/'minimax_h3_image_pruned_w4a8.safetensors'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def validate(path):
    expected=next(i['lfs']['sha256'] for i in json.loads((weights/'h3.json').read_text())['siblings'] if i['rfilename'].endswith('/'+path.name))
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(8*1024**2),b''):h.update(block)
    assert h.hexdigest()==expected,path
    return expected
def cleanup():
    mm.unload_all_models();gc.collect();mm.soft_empty_cache()
def vload():
    validate(vae_file)
    vae=sd.VAE(sd=cu.load_torch_file(str(vae_file)))
    vae.throw_exception_if_invalid()
    return vae
