# ImageRestoration

**简体中文** · [English](README.en.md)

插画高清修复工具，支持四倍放大、线稿与上色分层、候选重绘和逐笔审稿。适合想保留原画神态、细线和留白的插画修复实验。

**当前定版 · [Paint14 跨窗光影校正](docs/LineJudge/Paint14.md)**

当同一物体的阴影跨过拼接缝突然断开时，可在已核验的 Paint13 上单独校正上色层。审稿人选定表面，程序识别边界，原线稿保持不变。

**[从一张图开始](#先试四倍底图) · [完整模型配置](docs/新图修复.md) · [逐笔审稿](docs/LineJudge/Paint10通用.md) · [Paint13 设计](docs/LineJudge/README.md)**

## 选择流程

| 目标 | 入口 | 需要准备 |
|---|---|---|
| 先看线条和底色 | `Base` | Windows、PowerShell 7、Python、MSVC。无需 GPU 或模型 |
| 一张图直接导出四倍 PNG、双层 PSD 和对照页 | `RestoreCPU` | 同上，导出 V8.1 的线稿和上色 |
| 自动修复并导出双层 PSD | `Restore` | 另需 CUDA、ComfyUI、MiniMax H3、Qwen3-VL、SAM 及仓库自带的 Pilot15 |
| 逐笔选择要补、要去掉和要保护的线条 | `PreparePaint10` 至 `CheckPaint10` | 可复用完整候选任务，需看图填写审稿决定 |
| 保留彩稿的光影和笔触，纠正遗漏或多画的局部 | [Paint13 通用审稿](docs/LineJudge/README.md#新图审稿) | 复用同图候选或在配置好的 GPU 环境从原图生成。由 Codex 或审稿人逐窗判断 |
| 校正拼接或局部回填留下的色带 | [Paint14](docs/LineJudge/Paint14.md) | 复用已核验的 Paint13，按物体选点并复审，无需再次重绘 |

## 先试四倍底图

在 Windows 上准备 PowerShell 7、Python 3.10 和 Visual Studio 2022 Community 的 C++ 桌面开发工具。以下命令在仓库根目录执行。将 `D:\Art\example.jpg` 换成自己的图片路径，输出目录请使用新名称。

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\Run.ps1 -Action RestoreCPU -InputImage 'D:\Art\example.jpg' -OutputDirectory .\runs\demo
.\Run.ps1 -Action CheckCPU -OutputDirectory .\runs\demo
```

打开 `runs/demo/final/index.html` 比较原图与四倍成图。同目录有 `result.png`、`result.psd`、透明线稿 `ink.png` 和上色层 `color.png`。若只想生成底图，用 `Base` 查看 `base/merged.png`。底图模块使用 C++ 提取笔触，沿局部结构恢复笔压，再用 Python 处理小断口和孤立噪点。

输入应为单帧、不透明的 JPG 或 PNG。每边 32 至 7500 像素，总像素数不超过 5,625,000。建议先用小图测试，放大四倍后像素总数会变成 16 倍。

## 用 Codex 从一张图开始

在本仓库打开 Codex，附上原图，要求「按 `skills/paint10-restore/SKILL.md` 修到成图，保留神态和留白」。[技能](skills/paint10-restore/SKILL.md)沿用原名称。默认优先复用哈希匹配的本地候选，其次生成新候选，完成 Paint13 彩稿审稿后检查光影，有需要时进入 Paint14。两者均不可用时会提示并导出 CPU 版。

```powershell
.\skills\paint10-restore\scripts\Start-Restoration.ps1 -InputImage 'D:\Art\example.jpg'
```

只运行脚本时，Paint13 和 Paint10 会停在审稿前。Codex 在会话里看图、填写决定、试填和复审，再调用程序导出并核验。也可自行[填写审稿决定](docs/LineJudge/README.md#新图审稿)。用 `-Mode Paint14` 先做彩稿审稿再检查色带，`-Mode Paint13` 仅做彩稿审稿，`-Mode Paint10` 逐笔回填，`-Mode Restore` 全自动 GPU 修复，`-Mode CPU` 全自动 CPU 修复。审稿模式可用 `-Fresh` 强制重新采样。

## 重绘与审稿

```mermaid
flowchart TD
  A[原图] --> B[四倍底图和线色分层]
  B --> C[分窗与 H3 多次重绘]
  C --> D[Pilot15 提线与双向几何配准]
  D --> E[差异分析与 SAM 分割]
  E --> F[自动选稿]
  E --> G[逐笔审稿和局部保护]
  E --> K[Paint13 逐窗选稿与彩稿拼接]
  K --> L[局部纠偏与视觉复审]
  L --> M[核验 Paint13 与跨窗光影]
  M -->|发现色带| N[Paint14 选区校色和复审]
  M -->|无需调整| I
  N --> I
  B --> H[线色回填]
  F --> H
  G --> H
  H --> I[图层合成与核验]
  I --> J[PNG · PSD · 本地对照页]
```

Paint10 以底图为主，重绘提供候选。Paint13 先拼接所选彩稿，再纠正模型多画或漏掉的局部。对眼睛、饰品和几何图案，建议将结果缩回原尺寸看一次，再放大检查接缝。模型补出的形状可能与原作有差异。

[可选的 Codex 审稿技能](skills/paint10-restore/SKILL.md)说明如何看图和记录决定。项目脚本不会自行请求 Codex 服务。

## 验证安装

```powershell
.\.venv\Scripts\python.exe -B tests/smoke.py
.\.venv\Scripts\python.exe -B tests/paint14.py
.\.venv\Scripts\python.exe -B src/LineJudge/Paint10/general/test_review.py
```

第一组使用数值样本验证接缝和双层 PSD。第二组验证 Paint14 校色与选区边界。第三组验证决定表和跨窗保护。可选的缓存任务测试需要设置 `PAINT10_TEST_JOB`。

## 许可证

本项目自有源码、文档和 [Pilot15 提线权重](data/models/line/chosen.pt)采用 [MIT 许可证](LICENSE)。[模型说明与校验值](docs/新图修复.md#pilot15-提线模型)列出了权重用途和限制。

仓库不含原画、训练集、生成图片、历史任务缓存、第三方模型权重或 ComfyUI 运行时。外部依赖各自遵循其上游许可证。
