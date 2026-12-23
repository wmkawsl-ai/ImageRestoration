---
name: paint10-restore
description: 用本地 ImageRestoration 工程修复模糊插画，复用或生成 H3 候选，逐笔审稿后在干净底图回填，交付 PNG、双层 PSD 与交互对照。用于按 Paint10 修新图、重审自动稿、续跑、检查过度补线。
---

# Paint10 插画修复

先读 [LineJudge 项目索引](../../docs/LineJudge/README.md)。以下命令在本文件所在目录的上两级 ImageRestoration 根目录用 PowerShell 7 运行。先确认用户指的是原图、已跑的任务、标注截图还是定稿。只讨论方案时不出图。

**用户要求修图时，默认由当前 Codex 看图决定每一笔，然后程序回填并复审。** 分清任务入口。

| 请求 | 处理 |
|---|---|
| 新图、按 Paint10 修图、复用 H3、重审自动稿 | 使用下方通用流程。即使已有自动成图，仍从该图的 `base/merged.png` 和干净双层开始。 |
| 明确只要自动版、检查旧自动任务 | 按[自动新图流程](../../docs/新图修复.md)运行 `Restore` 或只读 `CheckRun`。自动回填后看图不能替代逐笔决定。 |
| 查看或核验已发布的通用稿 | `.\Run.ps1 -Action CheckPaint10 -OutputDirectory $work`，交付其中 `final` 下的文件。 |

## 1. 准备候选，不自动回填

先看[通用流程与审稿格式](../../docs/LineJudge/Paint10通用.md)。确定本次独立的 `$work`，建议用 `runs/<图名>-Paint10`，已有版本另取新名。不要往旧任务目录写入试稿。对已有审稿任务，从相应阶段继续，保留当前决定。

优先复用用户指定或与原图 SHA-256 一致的任务。核对原图与 `job.json` 的 `source_sha256`、画面和底图。以下两条只选一条。复用请求只传 `-CandidateJob`，文件缺失或不符时先排查缓存来源，不静默重新采样。

```powershell
.\Run.ps1 -Action PreparePaint10 -CandidateJob $job -OutputDirectory $work
.\Run.ps1 -Action PreparePaint10 -InputImage $src -OutputDirectory $work
```

第一条只读已配准的候选。第二条为新图生成同级 `<工作目录>-sources`，到分割后停止。原图需为静态、不透明 JPG 或 PNG，单边 32 至 7500，总像素至多 5,625,000。保留原件。同图采样中断且审稿目录尚未创建时，在第二条加 `-Resume`。已有完成的候选应走第一条。

## 2. Codex 在回填前审稿

- 实际查看原图、四倍底图、每窗 `evidence/<窗口>.jpg` 和相关配准候选，必要时按原倍率看交叉点、笔尖及亮部。参考对应候选的差异图、线稿与支持度。多稿一致仍可能是同一偏差。
- 对照 `review-input.json` 的 `inputs.boxes`，按**四倍底图全局坐标**编辑工作目录的 `decisions.txt`。保留绑定行，将每个窗口的 pending 改为具体观察。逐条写 ID、动作、窗口、种子、宽度、强度、路径点和理由。每笔可选不同稿，不复用其他图的坐标和审稿决定。
- 选择 `copy` 局部线色、`tip` 三次贝塞尔收笔、`lift` 去除已被替代的残影。用 `skip` 舍弃某条提议，`lock` 在所有重叠窗口中保护路径。未授权处默认不改。无合适笔画的窗口写明具体舍弃项。
- 保留视线、眼睑开合、瞳孔形状、泪光、嘴形和表情符号。根据画面区分发丝与睫毛、金属反光与轮廓、断线与留白，检查遮挡和孔洞。不按固定密度、文件大小或修改量决定质量。

## 3. 试填、复审、导出

执行 `.\Run.ps1 -Action TrialPaint10 -OutputDirectory $work`。查看 `trial/result.png` 的整图与重点细节，核对 `trial/trial.json` 的笔画生效数与无效项。留意双线、接缝、脸部变形和不应出现的新细节。需要调整时改决定再试填，每次从干净底图开始。

仅在看过该轮试填后，使用该轮打印的 `trialHash` 作为 `$seenHash`，把实际观察写入 `$note`。这一步由 Codex 复审，用户未要求中途确认时无需逐笔询问。发布只写本次工作目录，用户确认定稿属于单独决定。

```powershell
.\Run.ps1 -Action PublishPaint10 -OutputDirectory $work -TrialHash $seenHash -ReviewNote $note
.\Run.ps1 -Action CheckPaint10 -OutputDirectory $work
```

核验通过后交付 `final/result.png`、`final/result.psd` 和 `final/index.html`，可嵌入 `final/preview.png`。说明复用或新采样、实际审稿与模型推断范围。核验失败时保留证据并查明原因，不能把自动稿当作逐笔稿。新实验或架构变化在项目索引“续做记录”注明实际状态、核验、证据和下一步。
