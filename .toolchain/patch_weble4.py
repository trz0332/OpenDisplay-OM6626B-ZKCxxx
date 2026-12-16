import pathlib
p=pathlib.Path(r"D:/Seafile/da1458/HMCLOCK/weble/webApp.html")
t=p.read_text(encoding='utf-8')
old='''        let cur_time = await longValue.readValue();
        let year = cur_time.getUint16(0, true),
            month = cur_time.getUint8(2),
            mday = cur_time.getUint8(3),
            hour = cur_time.getUint8(4),
            minute = cur_time.getUint8(5),
            second = cur_time.getUint8(6);

        if (window.ctsMode) month -= 1;   /* CTS 月份 1-12，界面内部用 0-11 */'''
new='''        let cur_time = await longValue.readValue();
        let year, month, mday, hour, minute, second;
        if (window.ctsMode && cur_time.byteLength < 10) {
          /* 我们的固件未把时间同步到可读属性，先用本机时间做显示基准 */
          let now0 = new Date();
          year = now0.getFullYear();
          month = now0.getMonth();
          mday = now0.getDate();
          hour = now0.getHours();
          minute = now0.getMinutes();
          second = now0.getSeconds();
          window.ctsNoRead = true;
        } else {
          year = cur_time.getUint16(0, true);
          month = cur_time.getUint8(2);
          mday = cur_time.getUint8(3);
          hour = cur_time.getUint8(4);
          minute = cur_time.getUint8(5);
          second = cur_time.getUint8(6);
          if (window.ctsMode) month -= 1;   /* CTS 月份 1-12，界面内部用 0-11 */
        }'''
if old not in t: raise SystemExit('parse block not found')
t=t.replace(old,new,1)
p.write_text(t,encoding='utf-8')
print('short-read guard added')
