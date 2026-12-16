import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")
t=t.replace('''      <button id="btnVersion" class="sec" disabled>固件版本</button>''','''      <button id="btnVersion" class="sec" disabled>固件版本</button>
      <button id="btnSync" class="sec" disabled>同步时间</button>
      <button id="btnCal" class="sec" disabled>显示日历</button>
      <button id="btnImg" class="sec" disabled>图片模式</button>''')
anchor="$('btnVersion').addEventListener('click', version);"
add='''$('btnVersion').addEventListener('click', version);
$('btnSync').addEventListener('click', syncTime);
$('btnCal').addEventListener('click', () => { syncTime(); setMode(1); });
$('btnImg').addEventListener('click', () => setMode(0));'''
assert anchor in t
t=t.replace(anchor, add, 1)
js='''async function syncTime() {
  if (!charac) { log('还没连接设备', 'err'); return; }
  const d = new Date();
  const buf = new Uint8Array(10);
  buf[0] = d.getFullYear() & 0xff; buf[1] = (d.getFullYear() >> 8) & 0xff;
  buf[2] = d.getMonth() + 1; buf[3] = d.getDate();
  buf[4] = d.getHours(); buf[5] = d.getMinutes(); buf[6] = d.getSeconds();
  buf[7] = d.getDay(); buf[8] = 0; buf[9] = 0;
  try {
    q = []; waiters = [];
    await wr(fr(0x00A0, buf));
    const r = await waitNotify(3000);
    if (r[0] !== 0) throw new Error(`拒绝 0x${hex2(r[0])}`);
    log(`时间已同步：${d.toLocaleString()}`, 'ok');
  } catch (e) { log(`对时失败: ${e.message}`, 'err'); }
}

async function setMode(mode) {
  if (!charac) { log('还没连接设备', 'err'); return; }
  try {
    q = []; waiters = [];
    await wr(fr(0x00A2, new Uint8Array([mode])));
    const r = await waitNotify(3000);
    if (r[0] !== 0) throw new Error(`拒绝 0x${hex2(r[0])}`);
    log(mode ? '已切换到日历（设备约 15 秒刷完）' : '已切换到图片模式', 'ok');
  } catch (e) { log(`切换失败: ${e.message}`, 'err'); }
}

'''
anchor2="/* ---------- LED ---------- */"
t=t.replace(anchor2, js+anchor2, 1)
t=t.replace('''    for (const b of ['btnLedSolid','btnLedBlink','btnLedOff','btnText']) $(b).disabled = false;''','''    for (const b of ['btnLedSolid','btnLedBlink','btnLedOff','btnText','btnSync','btnCal','btnImg']) $(b).disabled = false;''')
p.write_text(t,encoding="utf-8")
print("web time/mode added")
