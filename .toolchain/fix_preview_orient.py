import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")

# canvases: display as device (250x122 landscape)
t=t.replace('<canvas id="orig" width="122" height="250"></canvas>','<canvas id="orig" width="250" height="122"></canvas>')
t=t.replace('<canvas id="out" width="122" height="250"></canvas>','<canvas id="out" width="250" height="122"></canvas>')
t=t.replace('#orig{max-width:180px;max-height:250px;border-radius:8px;border:1px solid var(--line)}',
            '#orig{width:250px;height:122px;border-radius:8px;border:1px solid var(--line)}')
t=t.replace('#out{width:122px;height:250px}','#out{width:250px;height:122px}')

start=t.index("function convert()")
end=t.index("/* ---------- LED ---------- */")
new='''function convert() {
  if (!img) { log('还没选图片', 'err'); return null; }
  try {
    const fit = $('fit').value;
    const rot = +$('rotate').value;

    // 1) 生成 122x250 的协议图（竖版）
    const P = document.createElement('canvas');
    P.width = W; P.height = H;
    const pctx = P.getContext('2d', { willReadFrequently: true });
    pctx.fillStyle = '#fff'; pctx.fillRect(0, 0, W, H);

    const swap = rot === 90 || rot === 270;
    const dw = swap ? H : W, dh = swap ? W : H;
    let w, h;
    if (fit === 'stretch') { w = dw; h = dh; }
    else {
      const sc = fit === 'cover' ? Math.max(dw/img.width, dh/img.height) : Math.min(dw/img.width, dh/img.height);
      w = img.width * sc; h = img.height * sc;
    }
    pctx.save();
    if (rot === 90) { pctx.translate(W, 0); pctx.rotate(Math.PI/2); }
    else if (rot === 180) { pctx.translate(W, H); pctx.rotate(Math.PI); }
    else if (rot === 270) { pctx.translate(0, H); pctx.rotate(-Math.PI/2); }
    pctx.drawImage(img, (dw-w)/2, (dh-h)/2, w, h);
    pctx.restore();

    // 2) 按“设备上的样子”显示：image(row,col) -> 屏幕(x=row, y=col)
    showAsDevice($('orig'), (x, y) => {
      const d = pctx.getImageData(y, x, 1, 1).data;   // x=row, y=col
      return [d[0], d[1], d[2]];
    });

    // 3) 量化
    const px = pctx.getImageData(0, 0, W, H);
    adjust(px.data);
    const packed = quantize(px.data, $('dither').value);

    // 4) 四色结果也按设备方向显示
    const out = $('out').getContext('2d');
    const vals = new Array(W * H);
    for (let p2 = 0; p2 < W * H; p2++) vals[p2] = (packed[p2 >> 2] >> (6 - (p2 & 3) * 2)) & 3;
    for (let row = 0; row < H; row++) {
      for (let col = 0; col < W; col++) {
        out.fillStyle = PALETTE[vals[row * W + col]].css;
        out.fillRect(row, col, 1, 1);
      }
    }

    const count = [0,0,0,0];
    for (let i = 0; i < vals.length; i++) count[vals[i]]++;
    log(`转换完成：黑 ${count[0]} 白 ${count[1]} 黄 ${count[2]} 红 ${count[3]}（共 ${W*H} 像素）`, 'ok');
    $('btnUpload').disabled = !charac;
    return packed;
  } catch (e) {
    log(`转换失败: ${e.message}`, 'err');
    return null;
  }
}

function showAsDevice(canvas, sample) {
  const g = canvas.getContext('2d');
  for (let row = 0; row < H; row++) {
    for (let col = 0; col < W; col++) {
      const rgb = sample(row, col);
      g.fillStyle = `rgb(${rgb[0]},${rgb[1]},${rgb[2]})`;
      g.fillRect(row, col, 1, 1);
    }
  }
}

'''
t=t[:start]+new+t[end:]
p.write_text(t,encoding="utf-8")
print("preview now device-oriented")
