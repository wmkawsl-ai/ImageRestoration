# GPU setup and automatic restoration

[简体中文](../新图修复.md) · **English** · [Project home](../../README.en.md)

Try the [CPU quick start](../../README.en.md#quick-start) first to check the compiler and layer export. The steps below add H3 redraws. The sampler uses ComfyUI's Python API directly, so you can leave the web server off.

## Install the runtime

Use PowerShell 7 from the repository root. The [Python selector](../../src/python.ps1) checks `$env:IMAGE_RESTORATION_PYTHON` first, followed by `.venv` in the repository, the neighboring `../comfyui/venv`, and finally Python on your path. Set the environment variable to the absolute path of a Python executable if you need to override the default.

1. Install Git and a CUDA-compatible build of PyTorch and torchvision in the selected environment. The original experiments used Python 3.10.11, PyTorch 2.9.1+cu130, and torchvision 0.24.1+cu130.
2. Install [ComfyUI](https://github.com/Comfy-Org/ComfyUI) and [Segment Anything](https://github.com/facebookresearch/segment-anything) with the commands below. The recorded ComfyUI revision matters because the sampler imports internal functions from `comfy_extras/nodes_minimax_h3.py`.

```powershell
git clone https://github.com/Comfy-Org/ComfyUI.git src/ComfyUI/runtime
git -C src/ComfyUI/runtime checkout 3c786618c44d24ee483cc5a5ca9f943e10a8ee3a
$py = & .\src\python.ps1
& $py -m pip install -r requirements.txt -r src/ComfyUI/runtime/requirements.txt
& $py -m pip install git+https://github.com/facebookresearch/segment-anything.git
```

## Place the model files

The sampler runs offline. Download the first three files from [Comfy-Org/MiniMax-H3-Image](https://huggingface.co/Comfy-Org/MiniMax-H3-Image) and the ViT-B checkpoint from [SAM](https://github.com/facebookresearch/segment-anything#model-checkpoints). Paths are relative to the repository root. The `../comfyui` directory sits beside this repository, while `src/ComfyUI/runtime` holds the code inside the repository.

| Component | Expected file |
|---|---|
| H3 W4A8 | `data/models/h3/minimax_h3_image_pruned_w4a8.safetensors` |
| VAE | `data/models/h3/minimax_h3_image_vae_fp16.safetensors` |
| Qwen3-VL | `../comfyui/models/text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors` |
| SAM ViT-B | `../comfyui/models/sams/sam_vit_b_01ec64.pth` |
| Pilot15, included | `data/models/line/chosen.pt` |

The first three files total about 41 GB on disk. The loader checks their SHA-256 digests against the [model manifest](../../data/models/h3/h3.json). GPU memory use varies with offloading and image size. Review the [MiniMax H3 license](https://huggingface.co/MiniMaxAI/MiniMax-H3-Image/blob/main/LICENSE) and the terms of the other dependencies.

## Pilot15

The [network](../../src/LineJudge/line_model/net.py) combines a grayscale thumbnail with local patches to estimate ink density. [Inference](../../src/LineJudge/line_model/predict.py) blends overlapping predictions. Reflections, fine hair, and deliberate gaps can confuse the model. Use the map as a guide when reviewing the redraws.

The included [MIT-licensed checkpoint](../../data/models/line/chosen.pt) stores the `InkNet` parameters under `net`. The loader uses `weights_only=True`. The training images and dataset manifest are excluded.

To verify the file, run `Get-FileHash .\data\models\line\chosen.pt -Algorithm SHA256` and compare its output with the expected digest.

```text
60677f1e04782b2ff33e70ce2d57d22ec7a21cb88b519c26109f5a0469636400
```

## Restore an image

Choose a new job directory. For input limits, see the [quick start](../../README.en.md#quick-start).

```powershell
$src = 'D:\Art\example.jpg'
$job = '.\runs\example'
.\Run.ps1 -Action Restore -InputImage $src -OutputDirectory $job
.\Run.ps1 -Action CheckRun -OutputDirectory $job
```

Open `index.html` in the job folder to compare the input and result. The export files are `result.png` and `result.psd`. To resume after an interruption, use the same source file and job directory.

```powershell
.\Run.ps1 -Action Restore -InputImage $src -OutputDirectory $job -Resume
```

Only resume trusted local jobs. Keep the intermediate files, registration data, and manifests together so the checks can run again. You can reuse the job for [stroke review in Paint10](paint10.md).
