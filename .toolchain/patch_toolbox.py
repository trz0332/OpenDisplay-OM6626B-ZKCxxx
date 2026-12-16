import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/toolbox/index.html")
t=p.read_text(encoding="utf-8")
old='''function waitNotify(timeoutMs = 5000) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('等待设备响应超时')), timeoutMs);
    notifyWaiters.push((v) => { clearTimeout(timer); resolve(v); });
  });
}'''
new='''function waitNotify(timeoutMs = 5000) {
  if (notifyQueue.length) return Promise.resolve(notifyQueue.shift());
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('等待设备响应超时')), timeoutMs);
    notifyWaiters.push((v) => { clearTimeout(timer); resolve(v); });
  });
}'''
assert old in t
t=t.replace(old,new,1)
old2='''    await write(frame(CMD_DIRECT_WRITE_END, new Uint8Array([0])));
    log('END 已发送，等待面板刷新（约 15 秒）...');
    const done = await waitNotify(90000);
    if (done[0] === RESP_ACK && done[1] === RESP_DIRECT_WRITE_REFRESH_SUCCESS) {'''
new2='''    await write(frame(CMD_DIRECT_WRITE_END, new Uint8Array([0])));
    log('END 已发送，等待面板刷新（约 15 秒）...');
    let done = null;
    const deadline = Date.now() + 90000;
    while (Date.now() < deadline) {
      const n = await waitNotify(deadline - Date.now());
      if (n[0] === RESP_ACK && n[1] === CMD_DIRECT_WRITE_END) { log('END ACK'); continue; }
      done = n;
      break;
    }
    if (done && done[0] === RESP_ACK && done[1] === RESP_DIRECT_WRITE_REFRESH_SUCCESS) {'''
assert old2 in t
t=t.replace(old2,new2,1)
t=t.replace('''    } else {
      log(`刷新返回: ${Array.from(done).map(b => b.toString(16).padStart(2, '0')).join(' ')}`, 'err');
    }''','''    } else if (done) {
      log(`刷新返回: ${Array.from(done).map(b => b.toString(16).padStart(2, '0')).join(' ')}`, 'err');
    } else {
      log('刷新超时', 'err');
    }''',1)
p.write_text(t,encoding="utf-8")
print("patched")
