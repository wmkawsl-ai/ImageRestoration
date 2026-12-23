# Paint14 跨窗光影复审

使用核验通过的 Paint13 工作目录 `$work`，同级保留原任务、候选和审稿材料。若用户提供原图，先核对 SHA-256 与 `$work/final/audit.json` 中的 `source`。检查流程见[跨窗光影检查](paint13.md#跨窗光影检查)。只有看到原图和 V8.1 不支持的色阶断点，才进入校色。若整个物体的轮廓、线条、留白有误，先修订上游审稿。

## 准备

```powershell
$next = "$work-Paint14"
.\Run.ps1 -Action PreparePaint14 -Paint13Directory $work -OutputDirectory $next
```

用新目录。编辑生成的 `areas.json`，保留程序写入的 `paint13` 和 `trialHash`。将每个物体的记录加入 `areas` 数组。以下是格式示例，所有位置按本图重选。

```json
{
  "name": "袖口外侧",
  "seed": [44,45],
  "search": [0,0,112,96],
  "view": [22,16,90,80],
  "check": [35,30,65,60],
  "point": [50,46,"x"]
}
```

使用**原图像素**。从四倍图取点时先除以 4。矩形写为左、上、右、下，右下不含。

- `name` 唯一。`seed` 是 V8.1 平滑区域中的一点，避开暗线和高光边界。`search` 要包住完整物体并留出间隙。触边时先排查选区泄漏，必要时扩大搜索框。物体之间的实际遮罩不能重叠。
- `view` 用于展示过渡两端。`check` 只限定复查打分范围。`point` 位于检查框内，离图像边界至少 6 像素。竖向色带沿 x 测，横向沿 y 测。
- 顶层 `preserve` 追加要锁定的矩形，例如 `[[30,24,37,37]]`。原保护框始终有效。校色可能覆盖整块连通表面，务必复核实际遮罩。

## 试填和签发

```powershell
.\Run.ps1 -Action TrialPaint14 -OutputDirectory $next
```

查看 `trial/compare.png`，从左到右是 V8.1、Paint13、只校正大范围偏色、多尺度校色。对照 `trial/mask.png`、`trial/result.png` 和原图，复查完整物体、边界、高光、手绘渐变和其余画面。优先保留原作真实变化。若遮罩越界或笔触受损，调整后重试或保留 Paint13。只在选定最后一列 C 时导出 Paint14。

用本轮实际看过的 `trial/audit.json` 中的 `trialHash` 赋给 `$seen14`，将真实观察赋给 `$note14`。不要沿用 Paint13 的哈希。

```powershell
.\Run.ps1 -Action PublishPaint14 -OutputDirectory $next -TrialHash $seen14 -ReviewNote $note14
.\Run.ps1 -Action CheckPaint14 -OutputDirectory $next
```

复查 `$next/final/index.html` 后交付同目录的 PNG、PSD 与对照页。已有定稿时只读执行 CheckPaint14，另开同级目录再试其他选区。
