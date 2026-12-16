import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")

# ---- text: honour the panel's horizontal mirror ----
t=t.replace("        const s = (x2 * LW + y2) * 4;      // 横版: lx=y2, ly=x2 -> index=ly*LW+lx",
            "        const s = (x2 * LW + (249 - y2)) * 4;   // 固件把 row 映射到 x=249-row")

# ---- convert(): single getImageData, mirrored screen mapping, fast preview ----
start=t.index("function convert()")
end=t.index("/* ---------- BLE ---------- */")
new='''function convert() {
  if (!img) { log('还没选图片', 'err'); return null; }
  try {
    const fit = $('fit').value;
    const rot = +$('rotate').value;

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

    const px = pctx.getImageData(0, 0, W, H);
    adjust(px.data);
    const packed = quantize(px.data, $('dither').value);

    // 原图预览：设备上 x = 249 - row, y = col
    const od = pctx.createImageData(250, 122);
    for (let row = 0; row < H; row++) {
      const sx = 249 - row;
      for (let col = 0; col < W; col++) {
        const s = (row * W + col) * 4;
        const d = (col * 250 + sx) * 4;
        od.data[d] = px.data[s]; od.data[d+1] = px.data[s+1];
        od.data[d+2] = px.data[s+2]; od.data[d+3] = 255;
      }
    }
    $('orig').getContext('2d').putImageData(od, 0, 0);

    // 四色预览（同样镜像映射），一次 putImageData，不再逐像素 fillRect
    const outC = $('out');
    const octx = outC.getContext('2d');
    const oi = octx.createImageData(250, 122);
    const count = [0, 0, 0, 0];
    for (let row = 0; row < H; row++) {
      const sx = 249 - row;
      for (let col = 0; col < W; col++) {
        const p2 = row * W + col;
        const v = (packed[p2 >> 2] >> (6 - (p2 & 3) * 2)) & 3;
        count[v]++;
        const rgb = PALETTE[v].rgb;
        const d = (col * 250 + sx) * 4;
        oi.data[d] = rgb[0]; oi.data[d+1] = rgb[1]; oi.data[d+2] = rgb[2]; oi.data[d+3] = 255;
      }
    }
    octx.putImageData(oi, 0, 0);

    log(`转换完成：黑 ${count[0]} 白 ${count[1]} 黄 ${count[2]} 红 ${count[3]}（共 ${W*H} 像素）`, 'ok');
    $('btnUpload').disabled = !charac;
    return packed;
  } catch (e) {
    log(`转换失败: ${e.message}`, 'err');
    return null;
  }
}

'''
t=t[:start]+new+t[end:]
p.write_text(t,encoding="utf-8")
print("convert optimized + mirrored")
