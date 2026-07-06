"""HTML 渲染器：结构化 JSON -> 单文件 .html

两种模式：
- document: 文档/报告排版
- slides:   键盘/点击翻页的幻灯片（纯内联 CSS/JS，零 CDN 依赖，内网可用）

安全：所有 LLM 产出的文本一律 html.escape 后再插入模板，模板本身是服务端常量，
LLM 无法注入任何标签/脚本 —— 满足 XSS 面收敛的审查要求。
"""
import html

from ..schema import DocumentContent, Section

CSS_COMMON = """
:root{--navy:#1E2761;--ice:#CADCFC;--muted:#5A637A;--light:#F2F5FC}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Segoe UI','Microsoft YaHei','PingFang SC',sans-serif;color:#212121}
.stats{display:flex;gap:16px;margin:18px 0;flex-wrap:wrap}
.stat{background:var(--light);border-radius:10px;padding:18px 22px;text-align:center;flex:1;min-width:140px}
.stat .v{font-size:34px;font-weight:700;color:var(--navy)}
.stat .l{font-size:13px;color:var(--muted);margin-top:4px}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:14px}
th{background:var(--navy);color:#fff;text-align:left;padding:9px 12px}
td{padding:8px 12px;border-bottom:1px solid #e3e7f0}
tr:nth-child(even) td{background:var(--light)}
ul{padding-left:22px;margin:10px 0}li{margin:7px 0;line-height:1.55}
p{line-height:1.7;margin:9px 0}
"""


def _e(s: str) -> str:
    return html.escape(s, quote=True)


def _section_body(sec: Section) -> str:
    parts = []
    if sec.stats:
        cells = "".join(
            f'<div class="stat"><div class="v">{_e(s.value)}</div><div class="l">{_e(s.label)}</div></div>'
            for s in sec.stats[:4]
        )
        parts.append(f'<div class="stats">{cells}</div>')
    parts += [f"<p>{_e(p)}</p>" for p in sec.paragraphs]
    if sec.bullets:
        parts.append("<ul>" + "".join(f"<li>{_e(b)}</li>" for b in sec.bullets) + "</ul>")
    if sec.table and sec.table.headers:
        thead = "".join(f"<th>{_e(h)}</th>" for h in sec.table.headers)
        tbody = "".join(
            "<tr>" + "".join(f"<td>{_e(str(c))}</td>" for c in row) + "</tr>"
            for row in sec.table.rows
        )
        parts.append(f"<table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>")
    return "\n".join(parts)


def render_document(content: DocumentContent, out_path: str) -> str:
    secs = "\n".join(
        f"<section><h2>{_e(s.heading)}</h2>{_section_body(s)}</section>"
        for s in content.sections
    )
    doc = f"""<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(content.title)}</title>
<style>{CSS_COMMON}
body{{max-width:860px;margin:0 auto;padding:48px 28px}}
h1{{color:var(--navy);font-size:32px;margin-bottom:6px}}
.sub{{color:var(--muted);font-size:15px;margin-bottom:26px;padding-bottom:18px;border-bottom:2px solid var(--navy)}}
h2{{color:var(--navy);font-size:21px;margin:30px 0 8px}}
</style></head><body>
<h1>{_e(content.title)}</h1>
<div class="sub">{_e(content.subtitle)}{(" · " + _e(content.author)) if content.author else ""}</div>
{secs}
</body></html>"""
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(doc)
    return out_path


def render_slides(content: DocumentContent, out_path: str) -> str:
    slides = [
        f'<div class="slide title-slide"><div><h1>{_e(content.title)}</h1>'
        f'<p class="sub">{_e(content.subtitle)}</p>'
        + (f'<p class="author">{_e(content.author)}</p>' if content.author else "")
        + "</div></div>"
    ]
    for s in content.sections:
        slides.append(
            f'<div class="slide"><h2>{_e(s.heading)}</h2><div class="body">{_section_body(s)}</div></div>'
        )
    slides.append('<div class="slide title-slide"><div><h1>Thank You</h1></div></div>')
    n = len(slides)
    doc = f"""<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(content.title)}</title>
<style>{CSS_COMMON}
html,body{{height:100%;overflow:hidden;background:#0e1130}}
.slide{{display:none;width:100vw;height:100vh;padding:6vh 8vw;background:#fff;flex-direction:column}}
.slide.active{{display:flex}}
.slide h2{{color:var(--navy);font-size:clamp(24px,3.4vw,40px);margin-bottom:24px}}
.slide .body{{font-size:clamp(15px,1.6vw,20px);overflow:auto}}
.title-slide{{background:var(--navy);color:#fff;justify-content:center}}
.title-slide h1{{font-size:clamp(30px,4.5vw,54px)}}
.title-slide .sub{{color:var(--ice);font-size:clamp(15px,1.8vw,22px);margin-top:14px}}
.title-slide .author{{color:var(--ice);font-size:14px;margin-top:34px}}
#nav{{position:fixed;bottom:16px;right:22px;color:var(--muted);font-size:13px;user-select:none;z-index:9}}
#nav b{{cursor:pointer;padding:4px 10px;background:var(--light);border-radius:6px;margin-left:6px}}
</style></head><body>
{"".join(slides)}
<div id="nav"><span id="pg"></span><b onclick="go(-1)">‹</b><b onclick="go(1)">›</b></div>
<script>
var i=0,N={n},S=document.querySelectorAll('.slide');
function show(){{S.forEach(function(s,k){{s.classList.toggle('active',k===i)}});
document.getElementById('pg').textContent=(i+1)+' / '+N;}}
function go(d){{i=Math.min(N-1,Math.max(0,i+d));show();}}
document.addEventListener('keydown',function(e){{
if(e.key==='ArrowRight'||e.key===' '||e.key==='PageDown')go(1);
if(e.key==='ArrowLeft'||e.key==='PageUp')go(-1);}});
show();
</script></body></html>"""
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(doc)
    return out_path
