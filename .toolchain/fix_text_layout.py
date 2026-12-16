import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")

# add orientation select next to align select
t=t.replace('''      <label class="tag">对齐
        <select id="txtAlign">''','''      <label class="tag">方向
        <select id="txtOrient">
          <option value="land">横排（屏幕正立）</option>
          <option value="port">竖排</option>
        </select>
      </label>
      <label class="tag">对齐
        <select id="txtAlign">''')

start=t.index("function makeTextImage()")
end=t.index("/* ---------- 事件 ---------- */")
new='''function makeTextImage() {
  const text = $('txtInput').value;
  if (!text.trim()) { log('先输入文字', 'err'); return; }
  const size0 = +$('txtSize').value;
  const bold = $('txtBold').checked ? 'bold ' : '';
  const family = $('txtFont').value;
  const color = $('txtColor').value;
  const align = $('txtAlign').value;
  const land = $('txtOrient').value === 'land';

  // 屏幕正立：先在 250x122 的横版画布排版，再转置成 122x250 的协议图
  const LW = 250, LH = 122;
  const cw = land ? LW : W, ch = land ? LH : H;

  const tmp = document.createElement('canvas');
  tmp.width = cw; tmp.height = ch;
  const g = tmp.getContext('2d');
  g.fillStyle = '#ffffff';
  g.fillRect(0, 0, cw, ch);

  const maxW = cw - 6;
  let size = size0;
  let lines;
  // 自适应字号 + 自动换行（中文按字断行，英文按空格优先）
  for (;;) {
    g.font = `${bold}${size}px ${family}`;
    lines = [];
    for (const para of text.split('\\n')) {
      let line = '';
      const tokens = para.match(/[A-Za-z0-9]+|./gu) || [];
      for (const tk of tokens) {
        const test = line + tk;
        if (line && g.measureText(test).width > maxW) { lines.push(line); line = tk; }
        else line = test;
      }
      lines.push(line);
    }
    const widest = Math.max(...lines.map(l => g.measureText(l).width));
    const totalH = lines.length * Math.round(size * 1.25);
    if ((widest <= maxW && totalH <= ch - 4) || size <= 8) break;
    size -= 1;
  }

  const lh = Math.round(size * 1.25);
  const x = align === 'left' ? 3 : align === 'right' ? cw - 3 : cw / 2;
  let y = ch / 2 - (lines.length - 1) * lh / 2;
  g.fillStyle = color;
  g.textBaseline = 'middle';
  g.textAlign = align;
  for (const line of lines) { g.fillText(line, x, y); y += lh; }

  if (land) {
    // 转置：横版 (x,y) -> 协议图 (row=x, col=y)
    const src = g.getImageData(0, 0, LW, LH).data;
    const outC = document.createElement('canvas');
    outC.width = W; outC.height = H;
    const octx = outC.getContext('2d');
    const imgData = octx.createImageData(W, H);
    for (let y2 = 0; y2 < H; y2++) {
      for (let x2 = 0; x2 < W; x2++) {
        const s = (y2 * LW + x2) * 4;      // 横版：x=y2, y=x2
        const d = (x2 * W + y2) * 4;       // 竖版：row=y2, col=x2
        imgData.data[d] = src[s];
        imgData.data[d + 1] = src[s + 1];
        imgData.data[d + 2] = src[s + 2];
        imgData.data[d + 3] = 255;
      }
    }
    octx.putImageData(imgData, 0, 0);
    img = outC;
    $('rotate').value = '0';               // 已按屏幕方向排好，别再旋转
  } else {
    img = tmp;
  }

  log(`文字图片已生成（${lines.length} 行，字号 ${size}${land ? '，横排' : '，竖排'}）`);
  $('btnConvert').disabled = false;
  convert();
}

'''
t=t[:start]+new+t[end:]
p.write_text(t,encoding="utf-8")
print("text layout rewritten")
