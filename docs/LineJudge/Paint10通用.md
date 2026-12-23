# Paint10 通用逐笔审稿与双层回填

**简体中文** · [English](../en/paint10.md)

[技能说明](../../skills/paint10-restore/SKILL.md) · [安装和依赖](../新图修复.md)

## 责任与数据流

Codex 在对话中看图、判断每处取舍、绘制路径、复审试稿。程序核对输入，限制修改范围，执行混合与导出。脚本不会自行请求 Codex，也不能判断复审意见是否属实。逐笔指对提出的修改逐条决策，未提出的区域保持底稿。程序不会自动枚举画师的全部真实笔触。

```mermaid
flowchart TD
  I[新原图] --> B[V8.1 双层底图] --> H[H3 多次重绘]
  H --> P[提线、配准、投票及 SAM 分割]
  B --> S[本图候选任务]
  P --> S
  C[已有同图任务] -->|只读复用| S
  S --> E[原图、底图、每窗各稿及线色差异]
  E --> J[Codex 看图逐笔审稿]
  J --> D[带输入指纹的决定表]
  D --> T[局部线色回填与收笔]
  S -->|干净双层及指定候选| T
  T --> V[Codex 复审整图和细节]
  V -->|改决定后从底图重算| J
  V -->|本轮指纹和复审意见| A[重放、空决定对照、PSD 检查]
  A --> F[PNG、双层 PSD、审稿页和记录]
  R[已有自动稿] -.仅在对照页显示.-> F
```

[自动模式 Restore](../新图修复.md) 保留原行为。历史单图复现实验另需对应的本地素材。新流程从候选任务读取窗口、种子、分割、底图和尺寸，按本图重新审稿，不套用历史图的部位或笔画坐标。

## 1　准备材料

在 [工程根目录](../../README.md) 用 PowerShell 7 运行。复用时先比对原文件 SHA-256 与任务 `job.json` 的 `source_sha256`，并查看 `source.png`。下例使用新的输出目录，已有结果可直接到第 4 步只读检查。

```powershell
$job = '.\runs\example'
$work = '.\runs\example-review'
.\Run.ps1 -Action PreparePaint10 -CandidateJob $job -OutputDirectory $work
```

复用要求完整的本工程候选任务，包含 `job.json`、`source.png`、`base` 与 `candidates`。只读检查底图双层、采样与配准记录、候选原件及全图覆盖，并给分割等输入计算指纹。无须自动稿。缺文件时停止，用户要求复用时不重新采样。

仅在需要生成新候选时改用以下命令。传入原图路径 `$src` 和新目录 `$work`。程序在同级的 `<工作目录>-sources` 运行到分割结束，跳过自动回填。若这一步中断且审稿目录尚未创建，可对同一原图加 `-Resume`。

```powershell
.\Run.ps1 -Action PreparePaint10 -InputImage $src -OutputDirectory $work
```

[准备程序](../../src/LineJudge/Paint10/general/evidence.py) 写出 `review-input.json`、`evidence` 与待填的 `decisions.txt`。每窗 JPG 上排为底图与各配准稿，下排为底图线稿与各稿差异。青色对应增线，红色对应减线，橙色提示可能移位，蓝色和紫色分别对应变亮和变暗。差异图用于定位，审稿时还要看未叠色的配准图。支持度来自原线、候选共识、投票和 SAM，不能直接推断画师意图。

## 2　逐笔决定

保留首行 `@ <binding>`。逐窗将 `window <窗口> pending` 改为具体观察，每窗至少写一个采用、舍弃或保护决定。每笔一行，空格分隔。下方示例用于说明格式，实际坐标应以当前图片为准。

```text
# 编号 动作 窗口 种子 宽度 强度 x1,y1 x2,y2 … 理由
A01 lock tile000 81723 21 0 120,271 92,257 69,267 71,291 99,305 留住最上方慌张符号，三稿都擦掉了它
A04 copy tile000 56983 15 .81 76,680 100,602 148,502 204,406 248,318 330,206 431,100 540,35 611,9 取发顶左侧连续轮廓，避免多一束发
```

编号全表唯一。坐标为四倍底图左上角起算的全局整数像素。窗口由 `inputs.boxes` 中的 `[x0,y0,n]` 给出。若在 1024 方形配准图上看点 `(u,v)`，换成 `x = round(x0 + (u + 0.5) × n / 1024 - 0.5)`，纵向同理，并限制在窗口内。每条路径至少两个不同点。除收笔外，宽度为笔刷名义半径，范围 0.25 至窗口边长和 160 中的较小值，过渡带最远约为半径的 1.48 倍。

| 动作 | 效果 | 强度 |
|---|---|---|
| copy | 沿路径从指定稿提取配套的线和颜色，受支持度调节 | 大于 0，至多 1 |
| tip | 四个控制点定义三次贝塞尔曲线，取附近线色，按笔压收锋。名义线宽至多 40 像素 | 大于 0，至多 1 |
| lift | 减淡已被替换的旧线，用候选色补底，新线注入限制在常规量的 17% | 大于 0，至多 1 |
| skip | 只舍弃这一项，其他窗口仍可修改相同位置 | 0 |
| lock | 跨窗口保护这段路径，连同自动保护区一起优先保留 | 0 |

[回填程序](../../src/LineJudge/Paint10/general/strokes.py) 从干净上色层和线稿层分别计算。相同窗口与种子的重叠路径取最高权重，跨稿交接处渐变融合。最后才补收笔。路径允许带内的局部色面会一同改变。锁定、未授权处均保留底图。若候选改变神态，优先留住原形并缩短笔画。

## 3　试填与目视复审

```powershell
.\Run.ps1 -Action TrialPaint10 -OutputDirectory $work
```

看 `trial/result.png` 和 `trial/trial.json`。先看整张图的表情，再看眼睑、发梢、留白和交叠处。没有可见效果的采用项须修正或明确舍弃。调整决定后重复试填。每轮覆盖试稿，均从干净双层出发。只在看过本轮成图后，手动记录它的 `trialHash` 为 `$seenHash`，写实际观察为 `$note`。

```powershell
.\Run.ps1 -Action PublishPaint10 -OutputDirectory $work -TrialHash $seenHash -ReviewNote $note
.\Run.ps1 -Action CheckPaint10 -OutputDirectory $work
```

[发布与核验程序](../../src/LineJudge/Paint10/general/execution.py) 绑定输入、审稿表与试填图。旧指纹或已更改的决定不能用于发布。已有 `final` 时只能检查或另开目录。发布表示本轮通过目视复审和程序核验，是否定稿由用户决定。

## 4　核验与复查

```powershell
.\Run.ps1 -Action CheckPaint10 -OutputDirectory $work
```

检查会独立重放并比对试填和导出，空决定必须还原底图及双层，保护区及采用范围外变化均须为零。重读 PSD 的上色 RGB、线稿 RGBA 和合成图。保留候选任务、审稿目录和试填目录以便核验。对照页通过相对路径显示各候选和对照，单独复制 HTML 会失去参照图。PNG 与 PSD 可单独交付。

- 审稿输出目录下的 final/index.html 可切换原图、底图、旧自动稿，选一条记录查看路径、候选和理由。`owner.png` 用 1 起算的决定序号标记主要贡献项，0 为未改变。重叠区可有多稿参与，计数只归到一项。
- [回归测试](../../src/LineJudge/Paint10/general/test_review.py) 覆盖无效输入与跨窗保护。设置 `PAINT10_TEST_JOB` 可在临时目录测试另一组缓存、全舍弃对照和过期试稿拦截。该测试只检验执行行为，不对其他画面作视觉结论。

```powershell
$env:PAINT10_TEST_JOB = 'runs/example'
$py = & .\src\python.ps1
& $py -E -B -X utf8 .\src\LineJudge\Paint10\general\test_review.py
```
