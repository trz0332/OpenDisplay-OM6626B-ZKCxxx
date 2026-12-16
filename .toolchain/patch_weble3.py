import pathlib
p=pathlib.Path(r"D:/Seafile/da1458/HMCLOCK/weble/webApp.html")
t=p.read_text(encoding='utf-8')
anchor='''        if (!window.ctsMode) {
          cal_minute = cur_time.getInt32(7, true);'''
add='''        if (window.ctsMode) month -= 1;   /* CTS 月份 1-12，界面内部用 0-11 */

        if (!window.ctsMode) {
          cal_minute = cur_time.getInt32(7, true);'''
if anchor not in t: raise SystemExit('anchor missing')
t=t.replace(anchor,add,1)
p.write_text(t,encoding='utf-8')
print('month fixed')
