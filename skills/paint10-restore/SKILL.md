---
name: paint10-restore
description: 从一张失真、模糊或压缩的插画出发，在 ImageRestoration 中修复至四倍 PNG、双层 PSD 和对照页。用于新图修复、复用 H3 候选、Paint14 跨窗校色、Paint13 彩稿审稿、Paint10 逐笔回填、CPU 出图、续跑与核验。Use for illustration restoration from a single JPEG or PNG, including visual review and layered export.
---

# 单图插画修复

用户给出一张失真原图即可开始。由当前 Codex 完成环境检查、候选准备、看图审稿、试填、复审和交付。只讨论方案或要求等待时不启动修复。用户未要求中途确认时，自行完成审稿，避免把选稿或填写审稿表交回给用户。

## 找到原图和工程

1. 使用附件对应的原始文件。若同时有圈注截图、旧成图和原图，先核对画面和文件名，圈注只作指引。保留输入和旧输出。只接收不透明的单帧 JPG 或 PNG，单边 32 至 7500，总像素不超过 5,625,000。找不到可读取的文件时说明缺口。
2. 从技能目录向上两级找含 `Run.ps1` 和 `src/LineJudge/Paint13/general.py` 的工程。装在工程外时，使用环境变量 `IMAGE_RESTORATION_ROOT`、当前工程或其 `ImageRestoration` 子目录。技能单独安装时还需要 [ImageRestoration 仓库](https://github.com/wmkawsl-ai/ImageRestoration)。以下路径均按工程根目录，在 PowerShell 7 执行。
3. 先读 `docs/LineJudge/README.md` 和 `README.md`。新图需要 Windows、MSVC C++ 工具及项目 Python 环境。按 `docs/新图修复.md` 检查可选的 H3、ComfyUI、Qwen3-VL、Pilot15 和 SAM。不要上传用户图片或私有任务。

## 启动与分流

将 `$src` 设为本次原图的绝对路径。已有审稿目录时先读下方“续跑与交付”。新图调用 [启动脚本](scripts/Start-Restoration.ps1)，记下输出的 `Mode` 和 `Work`，将该目录设为 `$work`。根据用户意图只运行一个入口。

```powershell
$start = '.\skills\paint10-restore\scripts\Start-Restoration.ps1'
& $start -InputImage $src
```

| 需求 | 启动选项与后续操作 |
|---|---|
| 普通“修一下”、从原图到成图 | 默认优先查找同一原图 SHA-256 的候选任务，其次在配置齐备时从零采样。默认走 Paint14 流程，先完成 Paint13 彩稿审稿，然后检查跨窗光影。无候选且缺少 GPU 依赖时会明确提示并走 CPU。 |
| 指定 Paint14 或修复跨窗色带 | 新图用 `-Mode Paint14`。启动脚本先显示 `Mode=Paint13`。已有同图 Paint13 成图时直接读[校色步骤](references/paint14.md)，无需重采样。 |
| 指定 H3 或 Paint13，保留整张候选的光影 | 加 `-Mode Paint13`。指定候选加 `-CandidateJob $job`，要求重新生成加 `-Fresh`，二者互斥。 |
| 指定 Paint10、逐笔补线或只允许修改指定笔画 | 加 `-Mode Paint10`。按 `docs/LineJudge/Paint10通用.md` 在 V8.1 上逐笔审稿。 |
| 明确全自动 GPU 修复 | 加 `-Mode Restore`。脚本执行 `Restore` 和 `CheckRun`，成图在 `$work` 根目录。 |
| 只用 CPU 或禁止模型重绘 | 加 `-Mode CPU`。脚本执行 `RestoreCPU` 和 `CheckCPU`，直接导出 V8.1 分层成图。 |

对指定的模型、版本或缓存，依赖不全时报告具体原因。勿更换底稿、用旧图坐标或默默重新采样。复用仅限受信任的本地任务。新采样写入同级 `<工作目录>-sources`，原始文件不用移进项目。

## 审稿、试填和复审

**看到 Review required 后继续执行。** 读 `review-input.json`，以其中的 `job` 相对路径找到 `source.png`、`base/merged.png` 和 `candidates`。查看原图、四倍底图、所有 `evidence/<窗口>.jpg`、相关配准彩稿、线稿和变化图。先看整图神态和轮廓，再放大核对虹膜、睫毛、泪滴、嘴形、细发、饰物、遮挡和画师留白。不按固定密度或票数决定增删。

- **Paint13** 先读 [审稿格式](references/paint13.md)。在 `review.json` 里逐窗选稿，必要时回取局部。先拼接试填，再对照原图找遗漏或新增，调整接缝、保护框和纠偏路径。保护框锁定拼接稿，需恢复原底图时明确选择 `base`。
- **Paint10** 编辑 `decisions.txt`。保留绑定行，逐窗记录观察。每笔写明 ID、来源、四倍坐标、宽度、强度和理由。用 `copy` 取线色、`tip` 收笔、`lift` 去残影、`skip` 舍弃、`lock` 跨窗保护。未批准区域保持底图。
- 将 `$mode` 设为本次实际的 `Paint13` 或 `Paint10`，运行试填。检查 `trial/result.png` 整图和原倍率局部、`trial/trial.json` 及变化区域。若有变形、漏画、双线或接缝，修改决定再试填。从同一份输入起算，禁止把试填结果反复送入模型。

```powershell
.\Run.ps1 -Action "Trial$mode" -OutputDirectory $work
```

Paint13 试填后执行[跨窗光影检查](references/paint13.md#跨窗光影检查)。沿完整物体看渐变有没有中断，分别检查拼接带和局部回填的边缘。特别留意皮肤、天空、衣料等低对比区域。若原有阴影被截断，先换稿、移动接缝或从同一来源取回整段光影，再复审。保护框只能锁住已经拼好的像素。

看过最后一轮后，填写 `$seenHash` 为该轮输出的 `trialHash`，`$note` 为实际视觉观察及仍有疑问的区域。核对无误后在本地导出并独立检查。程序核验只说明文件、重放和像素一致性。不得自动签字、填占位理由或把初稿当作已核验成图。

```powershell
.\Run.ps1 -Action "Publish$mode" -OutputDirectory $work -TrialHash $seenHash -ReviewNote $note
.\Run.ps1 -Action "Check$mode" -OutputDirectory $work
```

## Paint14 跨窗校色

默认彩稿流程在 Paint13 核验通过后，结合原图、底图、试填与检查结果审视完整物体。仅当平滑色块有原图不支持的色带、硬边或截断阴影时，按[校色步骤](references/paint14.md)选择种子、锁定需原样保留的位置、核对遮罩并完成第二轮试填和审稿。Paint14 使用原图坐标。线稿、表情、形状错误应回到 Paint13 处理。用户指定仅做 Paint13、未发现问题或校色会损坏笔触时，交付已核验的 Paint13 并说明。

## 续跑与交付

- 采样中断且尚无审稿目录时，用原图和原目录执行 `.\Run.ps1 -Action "Prepare$mode" -InputImage $src -OutputDirectory $work -Resume`。已有审稿表时保留决定从试填继续。已导出时只读运行对应 Check。另做一版时新开目录复用候选。
- 打开最终预览。核验成功后交付 `final/result.png`、`final/result.psd` 和 `final/index.html` 的绝对路径，可展示 `final/preview.png`。自动 GPU 版去掉 `final/` 前缀。保留关联任务供对照页和复核使用。说明实际流程、复用情况、推断内容和局限。核验失败时保留证据并排查，不宣称成功。
- 本地项目要求记录新实验或架构变化时，更新项目索引的续做记录，区分实测与计划。
