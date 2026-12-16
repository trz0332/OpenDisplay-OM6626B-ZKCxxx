import pathlib
p=pathlib.Path(r"D:/Seafile/da1458/HMCLOCK/weble/webApp.html")
t=p.read_text(encoding="utf-8")
# 1) filters
t=t.replace('''        device = await navigator.bluetooth.requestDevice({
          filters: [{ namePrefix: "DLG-CLOCK" }],
          optionalServices: [ 0xff00 ]
        });''','''        device = await navigator.bluetooth.requestDevice({
          filters: [{ namePrefix: "DLG-CLOCK" }, { namePrefix: "OD" }],
          optionalServices: [ 0xff00, 0x1805 ]
        });''')
# 2) service detection with CTS fallback
old='''        let service = await server.getPrimaryService(0xff00);
        let ctrlPoint = await service.getCharacteristic(0xff03);
        let adc1Value = await service.getCharacteristic(0xff02);
        longValue = await service.getCharacteristic(0xff01);

        let cur_voltage = await adc1Value.readValue();
        console.log('当前电压:', cur_voltage.getUint16(0, true) / 1000 + 'V');
        document.getElementById('current_voltage').textContent = (cur_voltage.getUint16(0, true) / 1000).toFixed(2) + ' V';

        let cur_time = await longValue.readValue();
        let year = cur_time.getUint16(0, true),
            month = cur_time.getUint8(2),
            mday = cur_time.getUint8(3),
            hour = cur_time.getUint8(4),
            minute = cur_time.getUint8(5),
            second = cur_time.getUint8(6);

		cal_minute = cur_time.getInt32(7, true);
		console.log('对时后'+cal_minute+'分钟');
		fixup_value = cur_time.getInt16(11, true),
		console.log('时钟修正值'+fixup_value);'''
new='''        window.ctsMode = false;
        window.ctsCalPpm = 0;
        try {
          let service = await server.getPrimaryService(0xff00);
          let ctrlPoint = await service.getCharacteristic(0xff03);
          let adc1Value = await service.getCharacteristic(0xff02);
          longValue = await service.getCharacteristic(0xff01);

          let cur_voltage = await adc1Value.readValue();
          console.log('当前电压:', cur_voltage.getUint16(0, true) / 1000 + 'V');
          document.getElementById('current_voltage').textContent = (cur_voltage.getUint16(0, true) / 1000).toFixed(2) + ' V';
        } catch (e) {
          /* 非 HMCLOCK 设备：标准 BLE Current Time Service (0x1805 / 0x2A2B) */
          window.ctsMode = true;
          let ctsService = await server.getPrimaryService(0x1805);
          longValue = await ctsService.getCharacteristic(0x2a2b);
          document.getElementById('current_voltage').textContent = '—';
          console.log('使用标准 CTS 时间服务');
        }

        let cur_time = await longValue.readValue();
        let year = cur_time.getUint16(0, true),
            month = cur_time.getUint8(2),
            mday = cur_time.getUint8(3),
            hour = cur_time.getUint8(4),
            minute = cur_time.getUint8(5),
            second = cur_time.getUint8(6);

        if (!window.ctsMode) {
          cal_minute = cur_time.getInt32(7, true);
          console.log('对时后'+cal_minute+'分钟');
          fixup_value = cur_time.getInt16(11, true);
          console.log('时钟修正值'+fixup_value);
        }'''
if old not in t: raise SystemExit('service block not found')
t=t.replace(old,new)
# 3) disable OTA buttons in CTS mode (after enabling them)
t=t.replace('''        document.getElementById('calibration-button').classList.remove('opacity-50', 'cursor-not-allowed');
        ''','''        document.getElementById('calibration-button').classList.remove('opacity-50', 'cursor-not-allowed');
        if (window.ctsMode) {
          /* CTS 设备只支持对时与 ppm 校准 */
          document.getElementById('upfirm-button').disabled = true;
          document.getElementById('send90-button').disabled = true;
          document.getElementById('upfirm-button').classList.add('opacity-50', 'cursor-not-allowed');
          document.getElementById('send90-button').classList.add('opacity-50', 'cursor-not-allowed');
        }
        ''',1)
p.write_text(t,encoding='utf-8')
print('patched connect')
