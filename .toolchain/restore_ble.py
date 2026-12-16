import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")
anchor="/* ---------- LED ---------- */"
assert anchor in t
ble='''/* ---------- BLE ---------- */
function onNotify(e) {
  const v = new Uint8Array(e.target.value.buffer);
  if (waiters.length) waiters.shift()(v); else q.push(v);
}
function waitNotify(ms = 5000) {
  if (q.length) return Promise.resolve(q.shift());
  return new Promise((res, rej) => {
    const t = setTimeout(() => rej(new Error('等待设备响应超时')), ms);
    waiters.push(v => { clearTimeout(t); res(v); });
  });
}
function fr(cmd, data) {
  const o = new Uint8Array(2 + (data ? data.length : 0));
  o[0] = cmd >> 8; o[1] = cmd & 0xff;
  if (data) o.set(data, 2);
  return o;
}
async function wr(payload) { await charac.writeValueWithResponse(new Uint8Array(payload)); }

async function connect() {
  try {
    device = await navigator.bluetooth.requestDevice({
      filters: [{ namePrefix: 'OD' }], optionalServices: [SERVICE],
    });
    device.addEventListener('gattserverdisconnected', () => {
      log('设备已断开', 'err'); $('dev').textContent = '未连接';
      $('btnUpload').disabled = true; $('btnVersion').disabled = true;
      for (const b of ['btnLedSolid','btnLedBlink','btnLedOff','btnText']) $(b).disabled = true;
    });
    server = await device.gatt.connect();
    const svc = await server.getPrimaryService(SERVICE);
    charac = await svc.getCharacteristic(CHAR);
    await charac.startNotifications();
    charac.addEventListener('characteristicvaluechanged', onNotify);
    $('dev').textContent = device.name || device.id;
    $('btnVersion').disabled = false;
    $('btnUpload').disabled = !img;
    for (const b of ['btnLedSolid','btnLedBlink','btnLedOff','btnText']) $(b).disabled = false;
    log(`已连接 ${device.name || device.id}`, 'ok');
  } catch (e) { log(`连接失败: ${e.message}`, 'err'); }
}

async function version() {
  try {
    q = []; waiters = [];
    await wr(fr(CMD_VERSION));
    const v = await waitNotify(3000);
    const sha = String.fromCharCode(...v.slice(5, 5 + v[4]));
    log(`固件 ${v[2]}.${v[3]}.${v[5 + v[4]] || 0} build ${sha}`, 'ok');
  } catch (e) { log(`读版本失败: ${e.message}`, 'err'); }
}

async function upload() {
  const data = convert();
  if (!data) return;
  if (!charac) { log('还没连接设备', 'err'); return; }
  $('btnUpload').disabled = true; prog(0); $('status').textContent = '发送中…';
  try {
    q = []; waiters = [];
    await wr(fr(CMD_START));
    const a = await waitNotify(3000);
    if (a[0] !== RESP_ACK) throw new Error(`START 拒绝 0x${hex2(a[0])}`);
    let sent = 0, blocks = 0;
    while (sent < data.length) {
      const n = Math.min(CHUNK, data.length - sent);
      await wr(fr(CMD_DATA, data.subarray(sent, sent + n)));
      sent += n; blocks++; prog(sent / data.length);
      const r = await waitNotify(5000);
      if (r[0] !== RESP_ACK) throw new Error(`DATA ${blocks} 拒绝 0x${hex2(r[0])}`);
    }
    log(`已发送 ${blocks} 块 / ${sent} 字节`);
    await wr(fr(CMD_END, new Uint8Array([0])));
    $('status').textContent = '刷新中…';
    const end = Date.now() + 90000;
    let done = null;
    while (Date.now() < end) {
      const n = await waitNotify(end - Date.now());
      if (n[0] === 0 && n[1] === CMD_END) continue;
      done = n; break;
    }
    if (done && done[0] === 0 && done[1] === REFRESH_OK) { log('刷新成功', 'ok'); $('status').textContent = '完成'; prog(1); }
    else throw new Error(done ? `刷新返回 ${hexs(done)}` : '刷新超时');
  } catch (e) { log(`上传失败: ${e.message}`, 'err'); $('status').textContent = '失败'; }
  finally { $('btnUpload').disabled = false; }
}

$('file').addEventListener('change', () => {
  const f = $('file').files[0];
  if (!f) return;
  const url = URL.createObjectURL(f);
  const im = new Image();
  im.onload = () => {
    img = im;
    log(`已载入 ${f.name} (${im.naturalWidth}×${im.naturalHeight})`);
    $('btnConvert').disabled = false;
    convert();
  };
  im.onerror = () => log('图片解码失败（换 png/jpg 试试）', 'err');
  im.src = url;
});

''' + anchor
t=t.replace(anchor, ble, 1)
# ensure connect binding exists
if "$('btnConnect').addEventListener('click', connect);" not in t:
    t=t.replace("$('btnVersion').addEventListener('click', version);",
                "$('btnConnect').addEventListener('click', connect);\n$('btnVersion').addEventListener('click', version);",1)
p.write_text(t,encoding="utf-8")
print("BLE block restored")
