import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/墨水屏价签.html")
t=p.read_text(encoding="utf-8")

t=t.replace('<meta charset="utf-8">','<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n<meta name="theme-color" content="#0f1115">')

old_css_start=t.index("<style>")
old_css_end=t.index("</style>")+len("</style>")
new_css='''<style>
  :root{--bg:#0f1115;--card:#171a21;--line:#2a2f3a;--fg:#e8ecf1;--dim:#98a2b3;--acc:#4f8cff}
  *{box-sizing:border-box}
  html{-webkit-text-size-adjust:100%}
  body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.6 "Segoe UI",system-ui,sans-serif;overflow-x:hidden}
  main{max-width:1000px;margin:0 auto;padding:22px 16px calc(60px + env(safe-area-inset-bottom))}
  h1{font-size:19px;margin:0 0 4px}
  .sub{color:var(--dim);font-size:13px;margin-bottom:16px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:14px}
  .row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
  button{background:var(--acc);color:#fff;border:0;border-radius:8px;padding:9px 14px;cursor:pointer;font-size:14px;
         min-height:40px;touch-action:manipulation}
  button.sec{background:#2a3140}
  button:disabled{opacity:.45;cursor:not-allowed}
  select,input[type=file]{background:#0d1015;color:var(--fg);border:1px solid var(--line);border-radius:8px;padding:6px 8px;
         max-width:100%;font-size:16px}
  input[type=range]{width:100%}
  canvas{background:#fff;border-radius:8px;display:block;image-rendering:pixelated;max-width:100%}
  #orig{width:250px;height:auto;border-radius:8px;border:1px solid var(--line)}
  #out{width:250px;height:auto}
  #log{background:#0b0e13;border:1px solid var(--line);border-radius:8px;padding:10px;height:160px;overflow:auto;
       font:12px/1.5 ui-monospace,Consolas,monospace;color:#c3ccd8;white-space:pre-wrap;overflow-wrap:anywhere}
  .bar{height:8px;background:#222836;border-radius:99px;overflow:hidden;margin-top:8px}
  .bar>i{display:block;height:100%;width:0;background:var(--acc);transition:width .15s}
  .tag{font-size:12px;color:var(--dim)}
  .ok{color:#43d17a}.err{color:#ff6b6b}

  /* 手机 / 窄屏 */
  @media (max-width: 700px){
    main{padding:14px 10px calc(40px + env(safe-area-inset-bottom))}
    h1{font-size:17px}
    .sub{font-size:12px;margin-bottom:12px}
    .card{padding:12px;border-radius:10px;margin-bottom:10px}
    .row{gap:8px}
    button{padding:10px 12px;flex:1 1 auto}
    button.sec{flex:1 1 auto}
    .grid{grid-template-columns:1fr 1fr;gap:8px}
    #orig,#out{width:100%;max-width:340px}
    #log{height:130px;font-size:11px}
    textarea{font-size:16px !important}
  }
  @media (max-width: 420px){
    .grid{grid-template-columns:1fr}
  }
</style>'''
t=t[:old_css_start]+new_css+t[old_css_end:]

# textarea: make it full width on mobile via inline style already has flex; ensure wrap
t=t.replace('style="flex:1;min-width:280px;background:#0d1015;color:#e8ecf1;border:1px solid #2a2f3a;border-radius:8px;padding:8px"',
            'style="flex:1 1 100%;min-width:0;width:100%;background:#0d1015;color:#e8ecf1;border:1px solid #2a2f3a;border-radius:8px;padding:8px"')
p.write_text(t,encoding="utf-8")
print("responsive css applied")
