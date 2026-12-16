import pathlib, re
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")

# 1) expand dither <select>
t=t.replace('''        <select id="dither">
          <option value="none">无</option>
          <option value="ordered">有序 (Bayer 4x4)</option>
          <option value="fs">Floyd–Steinberg</option>
          <option value="atkinson">Atkinson</option>
        </select>''','''        <select id="dither">
          <option value="auto">自动</option>
          <option value="none">无（直接映射）</option>
          <option value="ordered">有序 Bayer 4×4</option>
          <option value="floyd-steinberg">Floyd–Steinberg</option>
          <option value="burkes">Burkes</option>
          <option value="atkinson">Atkinson</option>
          <option value="stucki">Stucki</option>
          <option value="sierra">Sierra</option>
          <option value="sierra-lite">Sierra Lite</option>
          <option value="jarvis-judice-ninke">Jarvis–Judice–Ninke</option>
          <option value="dizzy">Dizzy（伪随机）</option>
        </select>''')

# 2) replace quantize with kernel-based implementation
start=t.index("function quantize(data, ditherMode)")
end=t.index("function renderSource()")
new='''const KERNELS = {
  'floyd-steinberg': [[1,0,7/16],[-1,1,3/16],[0,1,5/16],[1,1,1/16]],
  'burkes': [[1,0,8/32],[2,0,4/32],[-2,1,2/32],[-1,1,4/32],[0,1,8/32],[1,1,4/32],[2,1,2/32]],
  'stucki': [[1,0,8/42],[2,0,4/42],[-2,1,2/42],[-1,1,4/42],[0,1,8/42],[1,1,4/42],[2,1,2/42],
             [-2,2,1/42],[-1,2,2/42],[0,2,4/42],[1,2,2/42],[2,2,1/42]],
  'sierra': [[1,0,5/32],[2,0,3/32],[-2,1,2/32],[-1,1,4/32],[0,1,5/32],[1,1,4/32],[2,1,2/32],
             [-1,2,2/32],[0,2,3/32],[1,2,2/32]],
  'sierra-lite': [[1,0,2/4],[0,1,1/4],[-1,1,1/4]],
  'jarvis-judice-ninke': [[1,0,7/48],[2,0,5/48],[-2,1,3/48],[-1,1,5/48],[0,1,7/48],[1,1,5/48],[2,1,3/48],
             [-2,2,1/48],[-1,2,3/48],[0,2,5/48],[1,2,3/48],[2,2,1/48]],
  'atkinson': [[1,0,1/8],[2,0,1/8],[-1,1,1/8],[0,1,1/8],[1,1,1/8],[0,2,1/8]],
};

function quantize(data, ditherMode) {
  const out = new Uint8Array(IMG_BYTES);
  const errBuf = new Float32Array(IMG_W * IMG_H * 3);
  const clamp = v => Math.max(0, Math.min(255, v));
  const kernel = KERNELS[ditherMode];
  const mode = ditherMode === 'auto' ? 'floyd-steinberg' : ditherMode;
  const useKernel = KERNELS[mode];
  let seed = 0x1234567;

  for (let y = 0; y < IMG_H; y++) {
    for (let x = 0; x < IMG_W; x++) {
      const p = y * IMG_W + x;
      const ei = p * 3;
      let r = data[p * 4], g = data[p * 4 + 1], b = data[p * 4 + 2];
      r = clamp(r + errBuf[ei]); g = clamp(g + errBuf[ei + 1]); b = clamp(b + errBuf[ei + 2]);

      if (mode === 'ordered') {
        const th = BAYER4[y & 3][x & 3] * 64;
        r = clamp(r + th); g = clamp(g + th); b = clamp(b + th);
      } else if (mode === 'dizzy') {
        seed = (seed * 1664525 + 1013904223) >>> 0;
        const th = ((seed >>> 16) / 65535 - 0.5) * 96;
        r = clamp(r + th); g = clamp(g + th); b = clamp(b + th);
      }

      const idx = nearest([r, g, b]);
      out[p >> 2] |= idx << (6 - (p & 3) * 2);

      if (useKernel) {
        const pr = PALETTE[idx].rgb;
        const er = r - pr[0], eg = g - pr[1], eb = b - pr[2];
        for (const [dx, dy, f] of useKernel) {
          const nx = x + dx, ny = y + dy;
          if (nx < 0 || nx >= IMG_W || ny >= IMG_H) continue;
          const j = (ny * IMG_W + nx) * 3;
          errBuf[j] += er * f; errBuf[j + 1] += eg * f; errBuf[j + 2] += eb * f;
        }
      }
    }
  }
  return out;
}

'''
t=t[:start]+new+t[end:]
p.write_text(t,encoding="utf-8")
print("dither modes expanded")
