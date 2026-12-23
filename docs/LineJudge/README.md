# LineJudge 源码导览

**简体中文** · [English](../en/architecture.md)

当前定版为 [Paint14 跨窗光影校正](Paint14.md)。保留 Paint13 线稿，在已确认的失真区域内校正色带。

新图可以从 [四倍底图和自动模式](../新图修复.md)、[Paint13 彩稿审稿](#新图审稿) 或 [Paint10 逐笔审稿](Paint10通用.md) 开始。原画、个人图库和任务目录未随仓库发布。

| 模块 | 可以查看的实现 |
|---|---|
| [StrokeStudy](../../src/StrokeStudy/) | 从笔触提取、笔压校正、亮暗分离到线色双层 |
| [Restore](../../src/LineJudge/Restore/) | 输入核验、分窗、模型采样、提线、分割和自动回填 |
| [Paint09](../../src/LineJudge/Paint09/) | 受损判断、SAM 候选和双层 PSD 导出。历史重放命令 `Verify` 与 `Replay` 需要完整案例目录 |
| [Paint10](../../src/LineJudge/Paint10/general/) | 逐笔采用、移除和保护，复审后导出并独立重放 |
| [Paint11](../../src/LineJudge/Paint11/) 与 [Paint12](../../src/LineJudge/Paint12/) | 冻结线稿后分别实验逐块审色和按物体判断光影 |
| [Paint13](../../src/LineJudge/Paint13/) | 保留重绘稿的整体光影和笔触，纠正局部误画 |
| [Paint14](../../src/LineJudge/Paint14/) | [标记连通表面、比较宽尺度和多尺度校色、复审导出](Paint14.md) |

## 新图审稿

[通用入口](../../src/LineJudge/Paint13/general.py)读取当前任务的窗口、种子和校验值，支持一张原图从零采样。配置好[重绘环境](../新图修复.md)后在项目根目录执行。

```powershell
$work = '.\runs\example-p13'
.\Run.ps1 -Action PreparePaint13 -InputImage 'D:\Art\example.jpg' -OutputDirectory $work
```

已有完整的同图候选时，将 `-InputImage ...` 换成 `-CandidateJob <原任务目录>`。新采样会保存在同级 `<工作目录>-sources`。从 `review-input.json` 定位原图、底图和窗口，查看 `evidence/` 与各窗的配准稿。由 Codex 或审稿人按[格式说明](../../skills/paint10-restore/references/paint13.md)完成 `review.json`。每个窗口都需要记录观察，主窗可选 H3 或底图。先试填，检查整图与细节，按需要修改决定并重新试填。

```powershell
.\Run.ps1 -Action TrialPaint13 -OutputDirectory $work
```

看过最后一轮的 `trial/result.png`、`stitched.png` 和 `changes.png` 后，把该轮输出的 `trialHash` 和具体复审意见分别赋给 `$seenHash`、`$note`。

```powershell
.\Run.ps1 -Action PublishPaint13 -OutputDirectory $work -TrialHash $seenHash -ReviewNote $note
.\Run.ps1 -Action CheckPaint13 -OutputDirectory $work
```

导出在 `final/`。保留任务和候选目录以供重放与对照。程序会检查文件、决定、试填哈希、图层和 PSD，画面判断由审稿人负责。自动 GPU 版和 CPU 版跳过审稿。

## Paint13 设计

```mermaid
flowchart TD
  A[原图及底图] --> R[逐窗对照与选稿]
  H[配准后的 H3 彩稿] --> R
  R --> S[计算重叠带的低差异接缝]
  S --> P[完整彩稿]
  A --> C[局部审稿决定]
  H --> C
  P --> C
  C --> M[限定区域纠偏]
  M --> D[试填并分离线稿和上色]
  D --> V[Codex 或审稿人复查神态、留白、光影与接缝]
  V -->|修订决定| C
  V -->|通过| E[按已审哈希重放并导出]
  E --> T[核验合成像素及 PSD 七通道]
  T --> Q{是否有失真的色带}
  Q -->|无需调整| Z[保留 Paint13]
  Q -->|确认失真| A14[Paint14 冻结线稿并按物体校色]
  A14 --> B14[视觉复审和独立重放]
```

[双窗实验](../../src/LineJudge/Paint13/restore.py)保留一张主稿，用第二张稿补齐画幅。[多窗实验](../../src/LineJudge/Paint13/daniya.py)将五行两列的彩稿拼成全图，用其他窗口或原底图校正有证据的局部。

1. 看全图再看细节。眼睛特写即使更清楚，也可能加重睫毛、改变瞳色。判断时同时观察眼型、视线和画师留白。
2. 在两幅彩稿的重叠带计算色差和边缘强度。`find_cut` 通过动态规划选一条连续路径，`stitch` 在接缝附近混合。四倍图复用相同接缝，避免重复缩放整图。
3. 审稿人记录每处修改的来源、路径、羽化宽度和理由。[通用合成程序](../../src/LineJudge/Paint13/composition.py)的 `correct` 以拼接稿为基准，验证保护框和局部纠偏区域外没有变化。
4. 先确定彩色结果，再计算线稿层与上色层。用逐像素重合成和 PSD 通道检查验证导出。核验不能判定钥匙齿等模糊细节是否与原作完全相同。

这两组实验分别依赖专用坐标、历史缓存和输入指纹。新图需要独立选稿、配准及审稿，无法直接套用原案例的决定。可以运行 [smoke.py](../../tests/smoke.py) 单独验证接缝与分层导出。
