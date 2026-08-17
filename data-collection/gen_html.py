#!/usr/bin/env python3
# Convert final-plan.md to a self-contained HTML report with mermaid rendering.
import pathlib

BASE = pathlib.Path("/Users/white/workspace/note/data-collection")
md = (BASE / "final-plan.md").read_text(encoding="utf-8")

TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>企业内部数据补录平台 · 最终方案</title>
<script src="https://cdn.jsdelivr.net/npm/marked@12/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
<style>
  :root { --fg:#1f2328; --muted:#6a737d; --border:#d0d7de; --bg-code:#f6f8fa; --accent:#185FA5; }
  * { box-sizing: border-box; }
  body { font-family: -apple-system, "PingFang SC", "Microsoft YaHei", "Helvetica Neue", sans-serif;
         color: var(--fg); line-height: 1.75; margin: 0; background: #fff; }
  .container { max-width: 960px; margin: 0 auto; padding: 48px 32px 96px; }
  h1 { font-size: 28px; border-bottom: 2px solid var(--border); padding-bottom: 12px; }
  h2 { font-size: 22px; margin-top: 48px; border-left: 4px solid var(--accent); padding-left: 12px; }
  h3 { font-size: 17px; margin-top: 32px; }
  h4 { font-size: 15px; }
  table { border-collapse: collapse; width: 100%; margin: 16px 0; font-size: 14px; }
  th, td { border: 1px solid var(--border); padding: 8px 12px; text-align: left; vertical-align: top; }
  th { background: var(--bg-code); font-weight: 600; }
  tr:nth-child(even) td { background: #fafbfc; }
  code { background: var(--bg-code); border-radius: 4px; padding: 2px 6px; font-size: 13px;
         font-family: "SF Mono", Menlo, Consolas, monospace; }
  pre { background: var(--bg-code); border: 1px solid var(--border); border-radius: 8px;
        padding: 16px; overflow-x: auto; font-size: 13px; line-height: 1.5; }
  pre code { background: none; padding: 0; }
  blockquote { border-left: 4px solid var(--border); margin: 16px 0; padding: 4px 16px; color: var(--muted); }
  hr { border: none; border-top: 1px solid var(--border); margin: 40px 0; }
  .mermaid { background: #fff; border: 1px solid var(--border); border-radius: 8px;
             padding: 20px; margin: 16px 0; text-align: center; overflow-x: auto; }
  ul, ol { padding-left: 24px; }
  li { margin: 4px 0; }
  .toc { background: var(--bg-code); border: 1px solid var(--border); border-radius: 8px; padding: 16px 24px; font-size: 14px; }
  .toc a { color: var(--accent); text-decoration: none; }
  @media print { .container { max-width: none; } }
</style>
</head>
<body>
<div class="container" id="app">加载中…（图表渲染需要联网加载 jsDelivr CDN）</div>
<script id="md" type="text/markdown">
__MARKDOWN__
</script>
<script>
  const md = document.getElementById('md').textContent;
  const renderer = new marked.Renderer();
  const origCode = renderer.code.bind(renderer);
  renderer.code = function(code, lang) {
    if (lang === 'mermaid') return '<div class="mermaid">' + code + '</div>';
    return origCode(code, lang);
  };
  document.getElementById('app').innerHTML = marked.parse(md, { renderer });
  mermaid.initialize({ startOnLoad: false, theme: 'default', securityLevel: 'loose',
                       flowchart: { htmlLabels: true }, themeVariables: { fontSize: '14px' } });
  mermaid.run({ querySelector: '.mermaid' });
</script>
</body>
</html>
"""

html = TEMPLATE.replace("__MARKDOWN__", md)
(BASE / "final-plan.html").write_text(html, encoding="utf-8")
print("OK", (BASE / "final-plan.html").stat().st_size, "bytes")
