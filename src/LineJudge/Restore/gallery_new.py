"""Generate a local, standalone comparison viewer, using the existing PNG files."""
from html import escape
from worker import read

def generate(job):
    info=read(job/'job.json')
    size=[4*v for v in info['size']]
    selected=read(job/'selection.json')
    boxes=read(job/'candidates/input.json')['xy_square']
    stats=read(job/'stats.json')
    rows=[]
    for k,(x,y,n) in boxes.items():
        seed=selected[k]['seed']
        d='candidates/'+k
        rows.append(f'<tr><td><a href="{d}/sheet.png">{k}</a></td><td>{x}, {y} · {n}²</td>'
                    f'<td><a href="{d}/{seed}-aligned.png">{seed}</a></td>'
                    f'<td><a href="{d}/repair-weight.png">{stats["windows"][k]:,}</a></td></tr>')
    doc="""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>插画修复对照</title><style>
*{box-sizing:border-box}body{margin:0;font:15px/1.6 "Microsoft YaHei",sans-serif;color:#162b40;background:#eff3f6}
main{max-width:1260px;margin:auto;padding:18px 3%}h1{font-size:24px;margin:0;overflow-wrap:anywhere}p{margin:.4em 0 .9em}
a{color:#036d76;text-underline-offset:4px}header,nav{display:flex;align-items:center;justify-content:space-between;gap:15px;flex-wrap:wrap}
section{background:white;padding:16px;border-radius:14px;margin:14px 0}#view{overflow:auto;max-height:75vh;background:#203042;margin:10px 0;border-radius:7px}
#pair{margin:auto;position:relative;max-height:none;aspect-ratio:WIDTH/HEIGHT;width:min(100%,calc(72vh * WIDTH / HEIGHT));--cut:50%}
#pair img{width:100%;height:100%;object-fit:fill;position:absolute;inset:0;user-select:none;pointer-events:none}
#left{clip-path:inset(0 calc(100% - var(--cut)) 0 0)}
#pair:after{content:"";position:absolute;left:var(--cut);height:100%;width:2px;background:white;box-shadow:0 0 3px #183645}
input{width:100%;accent-color:#087c7d}select{font:inherit;padding:5px 9px;border:1px solid #b9c8cf;border-radius:6px}
table{width:100%;border-collapse:collapse;text-align:left}td,th{padding:8px 5px;border-bottom:1px solid #dce5eb}th{color:#476479}
</style><main><header><h1>插画修复对照</h1><nav><a href="result.png">成图 PNG</a><a href="result.psd">双层 PSD</a>
<a href="ink.png">线稿</a><a href="color.png">上色</a></nav></header>
<p>FILENAME　·　WIDTH × HEIGHT　·　4 倍</p>
<section><nav><label>左侧　<select id="from"><option value="source.png">原图</option><option value="base/merged.png">自适应底图</option>
<option value="canvas/canvas.png">双层画布</option></select></label>
<label>显示　<select id="scale"><option value="0">适应窗口</option><option value=".5">50%</option><option value="1">100%</option></select></label><strong>右侧　最终成图</strong></nav>
<div id="view"><div id="pair"><img alt="修复成图" src="result.png"><img alt="左侧参考" id="left" src="source.png"></div></div>
<input aria-label="左右对照的分界线" type="range" id="cut" min="0" max="100" step=".1" value="50">
拖动滑块调整分界线。放大后可在图内滚动查看细节。</section>
<section style="overflow:auto"><h2>自动选稿</h2><p>窗口链接打开三稿对照，种子链接打开配准稿。最后一列统计第二次回填的采用范围，点击查看窗口权重。</p>
<table><thead><tr><th>窗口</th><th>左上坐标和尺寸</th><th>种子</th><th>采用像素</th></tr></thead>
<tbody>ROWS</tbody></table><p><a href="selection.json">评分记录</a>　<a href="protected.png">保护区</a>　<a href="audit.json">核验记录</a></p></section></main>
<script>
const el=id=>document.getElementById(id);
el('cut').oninput=e=>el('pair').style.setProperty('--cut',e.target.value+'%');
el('from').onchange=e=>el('left').src=e.target.value;
el('scale').onchange=e=>el('pair').style.width=Number(e.target.value)?(WIDTH*Number(e.target.value))+'px':'';
</script></html>"""
    doc=doc.replace('WIDTH',str(size[0])).replace('HEIGHT',str(size[1]))
    (job/'index.html').write_text(doc.replace('ROWS',''.join(rows)).replace('FILENAME',escape(info['name'])),encoding='utf8')
