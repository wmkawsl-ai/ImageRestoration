# ImageRestoration

**简体中文** · [English](README.en.md)

插画高清修复工具，支持四倍放大、线稿与上色分层、候选重绘和逐笔审稿。适合想保留原画神态、细线和留白的插画修复实验。

**[从一张图开始](#先试四倍底图) · [完整模型配置](docs/新图修复.md) · [逐笔审稿](docs/LineJudge/Paint10通用.md) · [Paint13 设计](docs/LineJudge/README.md)**

## 选择流程

| 目标 | 入口 | 需要准备 |
|---|---|---|
| 先看线条和底色 | `Base` | Windows、PowerShell 7、Python、MSVC。无需 GPU 或模型 |
| 自动修复并导出双层 PSD | `Restore` | 另需 CUDA、ComfyUI、MiniMax H3、Qwen3-VL、SAM 及仓库自带的 Pilot15 |
| 逐笔选择要补、要去掉和要保护的线条 | `PreparePaint10` 至 `CheckPaint10` | 可复用完整候选任务，需看图填写审稿决定 |
| 研究彩稿拼接与局部纠偏 | [Paint13 源码](src/LineJudge/Paint13/) | 提供两个案例的实现，逐图重放依赖未公开的候选、原图和审稿记录 |

## 先试四倍底图

在 Windows 上准备 PowerShell 7、Python 3.10 和 Visual Studio 2022 Community 的 C++ 桌面开发工具。以下命令在仓库根目录执行。将 `D:\Art\example.jpg` 换成自己的图片路径，输出目录请使用新名称。

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\Run.ps1 -Action Base -InputImage 'D:\Art\example.jpg' -OutputDirectory .\runs\demo
```

打开 `runs/demo/base/merged.png` 查看四倍图。`ink.png` 是带透明度的线稿，`color.png` 是上色层。底图模块使用 C++ 提取笔触，沿局部结构恢复笔压，再用 Python 处理小断口和孤立噪点。

输入应为单帧、不透明的 JPG 或 PNG。每边 32 至 7500 像素，总像素数不超过 5,625,000。建议先用小图测试，放大四倍后像素总数会变成 16 倍。

## 重绘与审稿

```mermaid
flowchart TD
  A[原图] --> B[四倍底图和线色分层]
  B --> C[分窗与 H3 多次重绘]
  C --> D[Pilot15 提线与双向几何配准]
  D --> E[差异分析与 SAM 分割]
  E --> F[自动选稿]
  E --> G[逐笔审稿和局部保护]
  B --> H[线色回填]
  F --> H
  G --> H
  H --> I[图层合成与核验]
  I --> J[PNG · PSD · 本地对照页]
```

Paint10 以底图为主，重绘提供候选。Paint13 实验先选择整幅彩稿，再纠正模型多画或漏掉的局部。对眼睛、饰品和几何图案，建议将结果缩回原尺寸看一次，再放大检查接缝。模型补出的形状可能与原作有差异。

[可选的 Codex 审稿技能](skills/paint10-restore/SKILL.md)说明如何看图和记录决定。项目脚本不会自行请求 Codex 服务。

## 验证安装

```powershell
.\.venv\Scripts\python.exe -B tests/smoke.py
.\.venv\Scripts\python.exe -B src/LineJudge/Paint10/general/test_review.py
```

第一组使用数值样本验证接缝和双层 PSD。第二组验证决定表和跨窗保护。可选的缓存任务测试需要设置 `PAINT10_TEST_JOB`。

## 许可证

本项目自有源码、文档和 [Pilot15 提线权重](data/models/line/chosen.pt)采用 [MIT 许可证](LICENSE)。[模型说明与校验值](docs/新图修复.md#pilot15-提线模型)列出了权重用途和限制。

仓库不含原画、训练集、生成图片、历史任务缓存、第三方模型权重或 ComfyUI 运行时。外部依赖各自遵循其上游许可证。
