import pathlib
p=pathlib.Path(r"D:/Seafile/da1458/HMCLOCK/weble/webApp.html")
t=p.read_text(encoding='utf-8')
anchor='''            second = now.getSeconds();'''
add='''            second = now.getSeconds();

        if (window.ctsMode) {
          /* 标准 CTS 对时：10 字节结构，月份 1-12 */
          let buf = new Uint8Array(10);
          buf[0] = year & 0xff;
          buf[1] = (year >> 8) & 0xff;
          buf[2] = month + 1;
          buf[3] = mday;
          buf[4] = hour;
          buf[5] = minute;
          buf[6] = second;
          buf[7] = wday;
          buf[8] = 0;
          buf[9] = 0;
          await longValue.writeValue(buf);
          deviceTimeBase = { year, month, mday, hour, minute, second, timestamp: new Date() };
          updateDeviceTime();
          console.log('CTS 对时成功');
          return;
        }'''
if anchor not in t: raise SystemExit('settime anchor missing')
t=t.replace(anchor,add,1)
cal='async function onCalibration() {'
cal_add='''async function onCalibration() {
      if (window.ctsMode) {
        /* CTS 设备：写 2 字节有符号 ppm 到 0x2A2B */
        let input = prompt('输入晶振校准 ppm（每天快 N 秒 ≈ N/86.4 ppm，快则填负数）', '0');
        if (input !== null) {
          let v = parseInt(input, 10) | 0;
          let buf = new Uint8Array(2);
          buf[0] = v & 0xff;
          buf[1] = (v >> 8) & 0xff;
          await longValue.writeValue(buf);
          console.log('已写入校准 ppm:', v);
        }
        return;
      }'''
if cal not in t: raise SystemExit('calibration anchor missing')
t=t.replace(cal,cal_add,1)
p.write_text(t,encoding='utf-8')
print('patched settime + calibration')
