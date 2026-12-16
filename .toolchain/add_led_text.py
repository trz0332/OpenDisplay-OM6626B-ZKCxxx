import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")

anchor_html = '''      <span id="dev" class="tag">未连接</span>
    </div>
  </div>'''
cards = '''      <span id="dev" class="tag">未连接</span>
    </div>
  </div>

  <div class="card">
    <div class="tag" style="margin-bottom:8px">LED（RGB，板载）</div>
    <div class="row">
      <label class="tag">R <input type="range" id="ledR" min="0" max="7" value="7"></label>
      <label class="tag">G <input type="range" id="ledG" min="0" max="7" value="0"></label>
      <label class="tag">B <input type="range" id="ledB" min="0" max="3" value="0"></label>
      <label class="tag">亮度 <input type="range" id="ledBright" min="1" max="16" value="8"></label>
      <span id="ledSwatch" style="display:inline-block;width:22px;height:22px;border-radius:6px;border:1px solid #333;background:#f00"></span>
      <button id="btnLedSolid" class="sec" disabled>常亮</button>
      <button id="btnLedBlink" class="sec" disabled>闪烁</button>
      <button id="btnLedOff" class="sec" disabled>关闭</button>
    </div>
  </div>

  <div class="card">
    <div class="tag" style="margin-bottom:8px">文字</div>
    <div class="row">
      <textarea id="txtInput" rows="3" style="flex:1;min-width:280px;background:#0d1015;color:#e8ecf1;border:1px solid #2a2f3a;border-radius:8px;padding:8px" placeholder="输入要显示的文字（支持换行）"></textarea>
    </div>
    <div class="row" style="margin-top:10px">
      <label class="tag">字体
        <select id="txtFont">
          <option value="'Microsoft YaHei',sans-serif">微软雅黑</option>
          <option value="SimHei,sans-serif">黑体</option>
          <option value="KaiTi,serif">楷体</option>
          <option value="SimSun,serif">宋体</option>
          <option value="monospace">等宽</option>
          <option value="Arial,sans-serif">Arial</option>
        </select>
      </label>
      <label class="tag">字号 <input type="range" id="txtSize" min="10" max="80" value="28"><span id="txtSizeVal">28</span></label>
      <label class="tag"><input type="checkbox" id="txtBold"> 粗体</label>
      <label class="tag">颜色
        <select id="txtColor">
          <option value="#000000">黑</option>
          <option value="#c80000">红</option>
          <option value="#ffcc00">黄</option>
        </select>
      </label>
      <label class="tag">对齐
        <select id="txtAlign">
          <option value="center">居中</option>
          <option value="left">左对齐</option>
          <option value="right">右对齐</option>
        </select>
      </label>
      <button id="btnText" disabled>生成文字图片</button>
    </div>
  </div>'''
assert anchor_html in t
t=t.replace(anchor_html, cards, 1)

anchor_js = "/* ---------- 事件 ---------- */"
led_js = '''/* ---------- LED ---------- */
function ledColorByte() {
  const r = +$('ledR').value, g = +$('ledG').value, b = +$('ledB').value;
  return ((r & 7) << 5) | ((g & 7) << 2) | (b & 3);
}
function ledSwatch() {
  const r = Math.round(+$('ledR').value / 7 * 255);
  const g = Math.round(+$('ledG').value / 7 * 255);
  const b = Math.round(+$('ledB').value / 3 * 255);
  $('ledSwatch').style.background = `rgb(${r},${g},${b})`;
}
async function ledSend(kind) {
  if (!charac) { log('还没连接设备', 'err'); return; }
  const bright = Math.max(1, Math.min(16, +$('ledBright').value));
  const color = ledColorByte();
  const pat = new Uint8Array(12);
  pat[0] = ((bright - 1) << 4);
  if (kind === 'off') {
    pat[0] = 0;
  } else if (kind === 'solid') {
    pat[0] |= 1;
    pat[1] = color; pat[2] = 0x0f;
    pat[10] = 255;
  } else {
    pat[0] |= 1;
    pat[1] = color; pat[2] = 0x51;
    pat[10] = 255;
  }
  try {
    q = []; waiters = [];
    await wr(fr(0x0073, new Uint8Array([0, ...pat])));
    const r = await waitNotify(3000);
    if (r[0] !== 0) throw new Error(`LED 拒绝 0x${hex2(r[0])}`);
    log(`LED ${kind === 'off' ? '关闭' : kind === 'solid' ? '常亮' : '闪烁'} 已发送`, 'ok');
  } catch (e) { log(`LED 失败: ${e.message}`, 'err'); }
}

/* ---------- 文字 ---------- */
function makeTextImage() {
  const text = $('txtInput').value;
  if (!text.trim()) { log('先输入文字', 'err'); return; }
  const c = document.createElement('canvas');
  c.width = W; c.height = H;
  const g = c.getContext('2d');
  g.fillStyle = '#ffffff';
  g.fillRect(0, 0, W, H);
  const size = +$('txtSize').value;
  const bold = $('txtBold').checked ? 'bold ' : '';
  g.font = `${bold}${size}px ${$('txtFont').value}`;
  g.fillStyle = $('txtColor').value;
  g.textBaseline = 'middle';
  g.textAlign = $('txtAlign').value;

  const lines = text.split('\\n');
  const lh = Math.round(size * 1.25);
  const x = $('txtAlign').value === 'left' ? 2 : $('txtAlign').value === 'right' ? W - 2 : W / 2;
  let y = H / 2 - (lines.length - 1) * lh / 2;
  for (const line of lines) { g.fillText(line, x, y); y += lh; }

  img = c;
  log(`文字图片已生成（${lines.length} 行，字号 ${size}）`);
  $('btnConvert').disabled = false;
  convert();
}

''' + anchor_js
assert anchor_js in t
t=t.replace(anchor_js, led_js, 1)

anchor_bind = "$('btnConnect').addEventListener('click', connect);"
bind = '''$('btnConnect').addEventListener('click', connect);
$('btnLedSolid').addEventListener('click', () => ledSend('solid'));
$('btnLedBlink').addEventListener('click', () => ledSend('blink'));
$('btnLedOff').addEventListener('click', () => ledSend('off'));
$('btnText').addEventListener('click', makeTextImage);
for (const id of ['ledR', 'ledG', 'ledB']) $(id).addEventListener('input', ledSwatch);
$('txtSize').addEventListener('input', () => $('txtSizeVal').textContent = $('txtSize').value);
ledSwatch();'''
assert anchor_bind in t
t=t.replace(anchor_bind, bind, 1)

t=t.replace('''    $('btnVersion').disabled = false;
    $('btnUpload').disabled = !img;''','''    $('btnVersion').disabled = false;
    $('btnUpload').disabled = !img;
    $('btnLedSolid').disabled = false;
    $('btnLedBlink').disabled = false;
    $('btnLedOff').disabled = false;
    $('btnText').disabled = false;''')
p.write_text(t,encoding="utf-8")
print("LED + text added")
