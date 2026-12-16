
    // 系统时间更新
    function updateSystemTime() {
      const now = new Date();
      const timeString = now.toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit'
      });
      const dateString = now.toLocaleDateString('zh-CN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit'
      });
      document.getElementById('system_time').textContent = `${dateString} ${timeString}`;
    }
    
    // 初始化更新系统时间并设置定时器
    updateSystemTime();
    setInterval(updateSystemTime, 1000);
    
    // 日志系统
    const logWindow = document.getElementById('log-window');
    const clearLogBtn = document.getElementById('clear-log-btn');
    
    // 自定义日志函数
    function log(message, type = 'info') {
      const timestamp = new Date().toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit'
      });
      
      const logLine = document.createElement('div');
      logLine.className = 'log-entry mb-1 border-b border-gray-800 pb-1';
      
      let typeIcon = '';
      let typeColor = '';
      
      switch(type) {
        case 'success':
          typeIcon = '<span class="text-green-400 mr-1"><i class="fa fa-check-circle"></i></span>';
          typeColor = 'text-green-300';
          break;
        case 'error':
          typeIcon = '<span class="text-red-400 mr-1"><i class="fa fa-exclamation-circle"></i></span>';
          typeColor = 'text-red-300';
          break;
        case 'warning':
          typeIcon = '<span class="text-yellow-400 mr-1"><i class="fa fa-exclamation-triangle"></i></span>';
          typeColor = 'text-yellow-300';
          break;
        case 'info':
        default:
          typeIcon = '<span class="text-blue-400 mr-1"><i class="fa fa-info-circle"></i></span>';
          typeColor = 'text-gray-300';
      }
      
      logLine.innerHTML = `<span class="text-gray-500 mr-2">[${timestamp}]</span>${typeIcon}<span class="${typeColor}">${message}</span>`;
      logWindow.appendChild(logLine);
      logWindow.scrollTop = logWindow.scrollHeight;
    }
    
    // 替换console.log
    const originalLog = console.log;
    console.log = function (...args) {
      originalLog(...args);
      log(args.join(" "));
    };
    
    // 清空日志
    clearLogBtn.addEventListener('click', () => {
      logWindow.innerHTML = '<div class="text-gray-400 log-entry">日志已清空</div>';
    });

    // 核心功能代码
    var connected = false;
    var device = null;
    var longValue = null;
    var deviceTimeInterval = null; // 设备时间更新定时器
    var deviceTimeBase = null;     // 设备时间基准值
    
    // 格式化时间显示
    function formatTime(year, month, mday, hour, min, sec) {
      month += 1;
      return `${year}-${month.toString().padStart(2, '0')}-${mday.toString().padStart(2, '0')} ${hour.toString().padStart(2, '0')}:${min.toString().padStart(2, '0')}:${sec.toString().padStart(2, '0')}`;
    }
    
    // 更新设备时间显示
    function updateDeviceTime() {
      if (!deviceTimeBase) return;
      
      // 获取基准时间
      let { year, month, mday, hour, minute, second } = deviceTimeBase;
      
      // 计算从基准时间开始经过的秒数
      const now = new Date();
      const elapsedSeconds = Math.floor((now - deviceTimeBase.timestamp) / 1000);
      
      // 更新时间
      let totalSeconds = second + elapsedSeconds;
      second = totalSeconds % 60;
      let totalMinutes = minute + Math.floor(totalSeconds / 60);
      minute = totalMinutes % 60;
      let totalHours = hour + Math.floor(totalMinutes / 60);
      hour = totalHours % 24;
      // 此处忽略天数变化，因为设备时间通常不会长时间运行
      
      // 更新显示
      document.getElementById('current_time').textContent = formatTime(year, month, mday, hour, minute, second);
    }

    function onClick() {
      if(connected) disconnect();
      else connectToDevice();
    }

    // 连接设备
    async function connectToDevice() {
      try {
        // 更新按钮状态
        const connectButton = document.getElementById('connect-button');
        connectButton.disabled = true;
        connectButton.innerHTML = '<i class="fa fa-spinner fa-spin"></i> 连接中...';
        
        console.log('请求设备...');
        device = await navigator.bluetooth.requestDevice({
          filters: [{ namePrefix: "DLG-CLOCK" }, { namePrefix: "OD" }],
          optionalServices: [ 0xff00, 0x1805 ]
        });
        console.log('设备名称:', device.name);
        document.getElementById('device_name').textContent = device.name;
        device.ongattserverdisconnected = onDisconnect;

        let server = await device.gatt.connect();
        console.log('设备已连接');

        window.ctsMode = false;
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
        }

        // 保存设备时间基准值和当前时间戳
        deviceTimeBase = {
          year, month, mday, hour, minute, second,
          timestamp: new Date()
        };
        
        // 立即更新设备时间显示
        updateDeviceTime();
        
        // 设置定时器每秒更新一次设备时间
        if (deviceTimeInterval) clearInterval(deviceTimeInterval);
        deviceTimeInterval = setInterval(updateDeviceTime, 1000);

        let now = new Date();
        document.getElementById('system_time').textContent = formatTime(
          now.getFullYear(), now.getMonth(), now.getDate(),
          now.getHours(), now.getMinutes(), now.getSeconds()
        );

        connected = true;
        document.getElementById('setime-button').disabled = false;
        document.getElementById('upfirm-button').disabled = false;
        document.getElementById('send90-button').disabled = false;
        document.getElementById('calibration-button').disabled = false;
        document.getElementById('setime-button').classList.remove('opacity-50', 'cursor-not-allowed');
        document.getElementById('upfirm-button').classList.remove('opacity-50', 'cursor-not-allowed');
        document.getElementById('send90-button').classList.remove('opacity-50', 'cursor-not-allowed');
        document.getElementById('calibration-button').classList.remove('opacity-50', 'cursor-not-allowed');
        if (window.ctsMode) {
          /* CTS 设备只支持对时与 ppm 校准 */
          document.getElementById('upfirm-button').disabled = true;
          document.getElementById('send90-button').disabled = true;
          document.getElementById('upfirm-button').classList.add('opacity-50', 'cursor-not-allowed');
          document.getElementById('send90-button').classList.add('opacity-50', 'cursor-not-allowed');
        }
        
        connectButton.innerHTML = '<i class="fa fa-disconnect"></i> 断开连接';
        connectButton.disabled = false;
      } catch (error) {
        console.log('连接失败:', error);
        disconnect();
      }
    }

    // 对时功能
    async function onSetTime() {
      const setimeButton = document.getElementById('setime-button');
      setimeButton.disabled = true;
      setimeButton.innerHTML = '<i class="fa fa-spinner fa-spin"></i> 同步中...';
      
      try {
        // 等待整秒时间
        while(true){
          const tm_ms = Date.now();
          if((tm_ms%1000)==0)
            break;
		}

        let now = new Date();
        let year = now.getFullYear(),
            month = now.getMonth(),
            mday = now.getDate(),
            wday = now.getDay(),
            hour = now.getHours(),
            minute = now.getMinutes(),
            second = now.getSeconds();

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
        }

        let locale_str = now.toLocaleDateString('zh-CN-u-ca-chinese',{month:'numeric',day:'numeric'});
        let l_month = locale_str.startsWith('闰') ? 128 : 0;
        if (l_month) locale_str = locale_str.slice(1);
        let [l_month_num, l_day] = locale_str.split('-').map(Number);
        l_month += l_month_num;
        let l_year = parseInt(now.toLocaleDateString('zh-CN-u-ca-chinese',{year:'numeric'}));
        console.log('农历年:', l_year, '月:', l_month, '日:', l_day);

        let buf = new Uint8Array(12);
        buf.set([0x91, year % 256, Math.floor(year / 256), month, mday, hour, minute, second, wday, l_year - 2020, l_month - 1, l_day]);
        await longValue.writeValue(buf);

        // 更新设备时间基准值
        deviceTimeBase = {
          year, month: month, mday, hour, minute, second,
          timestamp: new Date()
        };
        
        // 立即更新设备时间显示
        updateDeviceTime();
        
        console.log('同步时间成功!');
      } catch (error) {
        console.log('同步时间失败:', error);
      } finally {
        setimeButton.innerHTML = '<i class="fa fa-clock-o"></i> 同步时间';
        setimeButton.disabled = false;
      }
    }

    // 文件读取辅助函数
    function readFileAsArrayBuffer(file) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsArrayBuffer(file);
      });
    }

    // 固件标识查找
    function find_patten(target, patten) {
      for (let i = 0; i <= target.length - patten.length; i++) {
        let match = true;
        for (let j = 0; j < patten.length; j++) {
          if (target[i + j] !== patten[j]) {
            match = false;
            break;
          }
        }
        if (match) return i;
      }
      return -1;
    }
    
    // 发送命令
    async function onSend90() {
      const send90Button = document.getElementById('send90-button');
      send90Button.disabled = true;
      send90Button.innerHTML = '<i class="fa fa-spinner fa-spin"></i> 发送中...';
      
      try {
        let buf = new Uint8Array([0x90]);  // 构造单字节命令
        await longValue.writeValue(buf);
        console.log('已发送切换命令');
      } catch (err) {
        console.log('发送失败:', err);
      } finally {
        send90Button.innerHTML = '<i class="fa fa-send"></i> 发送命令';
        send90Button.disabled = false;
      }
    }
    
    // 固件升级
    async function onUpdate() {
      const upfirmButton = document.getElementById('upfirm-button');
      upfirmButton.disabled = true;
      upfirmButton.innerHTML = '<i class="fa fa-spinner fa-spin"></i> 升级中...';
      
      document.getElementById('progress-container').classList.remove('hidden');
      
      let firm_buf, firm_size;

      try {
        console.log('准备打开文件');
        const [handle] = await window.showOpenFilePicker({
          types: [{ description: 'Firm files', accept: { 'text/plain': ['.bin'] } }]
        });
        const file = await handle.getFile();
        let abuf = await readFileAsArrayBuffer(file);
        firm_buf = new Uint8Array(abuf);
        firm_size = file.size;
      } catch (err) {
        console.log('文件读取失败:', err);
        upfirmButton.innerHTML = '<i class="fa fa-refresh"></i> 固件升级';
        upfirmButton.disabled = false;
        document.getElementById('progress-container').classList.add('hidden');
        return;
      }

      let firm_magic = new Uint8Array([0x79, 0x13, 0xa5, 0xf9, 0x86, 0xec, 0x5a, 0x06]);
      let pos = find_patten(firm_buf, firm_magic);
      if (pos == -1) {
        console.log('无效固件: 未找到版本号!');
        upfirmButton.innerHTML = '<i class="fa fa-refresh"></i> 固件升级';
        upfirmButton.disabled = false;
        document.getElementById('progress-container').classList.add('hidden');
        return;
      }

      let firm_ver = firm_buf[pos + 9] * 256 + firm_buf[pos + 8];
      let firm_crc = CRC32.buf(firm_buf);
      console.log('固件版本:', firm_ver, '大小:', firm_size, 'CRC:', (firm_crc >>> 0).toString(16));

      let buf = new Uint8Array(136);
      let view = new DataView(buf.buffer);
      buf[0] = 0xa0;
      view.setUint16(2, firm_size, true);
      await longValue.writeValue(buf);

      let sent = 0;
      const totalSize = firm_size + 64;
      const progressBar = document.getElementById('update_progress_bar');
      const progressText = document.getElementById('update_progress_text');
      
      try {
        for (let i = 0; i < totalSize; i += 256) {
          buf.fill(0xff);
          if (i === 0) {
            view.setUint32(8, 0x00aa5170, true);
            view.setUint32(12, firm_size, true);
            view.setUint32(16, firm_crc, true);
            view.setUint32(36, 0xa50f0000 + firm_ver, true);
            buf[40] = 0;
            buf[0] = 0xa2;
            buf.set(firm_buf.slice(sent, sent + 64), 72);
            await longValue.writeValue(buf);
            sent += 64;
          } else {
            buf[0] = 0xa2;
            buf.set(firm_buf.slice(sent, sent + 128), 8);
            await longValue.writeValue(buf);
            sent += 128;
          }
          buf[0] = 0xa3;
          buf.set(firm_buf.slice(sent, sent + 128), 8);
          await longValue.writeValue(buf);
          sent += 128;

          // 更新进度条
          const progress = Math.min(Math.round(100 * sent / totalSize), 100);
          progressBar.style.width = `${progress}%`;
          progressText.textContent = `${progress}%`;
          document.getElementById('update_progress').textContent = `升级进度: ${progress}%`;
        }

        buf[0] = 0xa4;
        buf.fill(0, 1, 4);
        await longValue.writeValue(buf);
        console.log('升级完成');
      } catch (error) {
        console.log('升级结束，蓝牙已断开');
      } finally {
        upfirmButton.innerHTML = '<i class="fa fa-refresh"></i> 固件升级';
        upfirmButton.disabled = false;
        document.getElementById('progress-container').classList.add('hidden');
      }
    }

	async function onCalibration() {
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
      }
		document.getElementById('calibration-button').disabled = true;

		var minute, second, last_minute, cal_minute;

		cur_time = await longValue.readValue();
		last_minute = cur_time.getUint8(5);
		cal_minute = cur_time.getInt32(7, true);
		console.log('对时后'+cal_minute+'分钟');

        console.log('等待分钟跳变......');
        while(true) {
          cur_time = await longValue.readValue();
          minute = cur_time.getUint8(5);
            if(minute != last_minute)
              break;
                last_minute = minute;
        }
        second = cur_time.getUint8(6);

        var today = new Date();
        var sys_minute = today.getMinutes();
        var sys_second = today.getSeconds();
        console.log('设备时间: '+minute+'分'+second+'秒');
        console.log('系统时间: '+sys_minute+'分'+sys_second+'秒');

		if(cal_minute==-1){
			console.log('请先对时!');
		}else if(cal_minute<2880){
			console.log('对时与校准间隔太短(小于两天)!');
		}else{

			if(minute>sys_minute){
				if(minute-sys_minute>50)
					sys_minute += 60;
			}else{
				if(sys_minute-minute>50)
					minute += 60;
			}

			var diff = (minute*60+second)-(sys_minute*60+sys_second);
			console.log('时间差: '+diff+'秒');

			var buf = new Uint8Array(4);
			buf[0] = 0x92;
			buf[1] = diff%256;
			buf[2] = diff/256;
			buf[3] = 0x00;
			await longValue.writeValue(buf);

			console.log('校准完成');
		}
		document.getElementById('calibration-button').disabled = false;
	}

    // 断开连接
    function disconnect() {
      const connectButton = document.getElementById('connect-button');
      connectButton.disabled = true;
      connectButton.innerHTML = '<i class="fa fa-spinner fa-spin"></i> 断开中...';
      
      document.getElementById('setime-button').disabled = true;
      document.getElementById('send90-button').disabled = true;
      document.getElementById('upfirm-button').disabled = true;
      document.getElementById('calibration-button').disabled = true; 
      document.getElementById('setime-button').classList.add('opacity-50', 'cursor-not-allowed');
      document.getElementById('upfirm-button').classList.add('opacity-50', 'cursor-not-allowed');
      document.getElementById('send90-button').classList.add('opacity-50', 'cursor-not-allowed');
      document.getElementById('calibration-button').classList.add('opacity-50', 'cursor-not-allowed');

      // 清除设备时间更新定时器
      if (deviceTimeInterval) {
        clearInterval(deviceTimeInterval);
        deviceTimeInterval = null;
      }
      deviceTimeBase = null;

      if (device && device.gatt.connected) {
        device.gatt.disconnect();
      }
      onDisconnect();
    }

    // 断开回调
    function onDisconnect() {
      device = null;
      connected = false;
      
      document.getElementById('device_name').textContent = "未连接";
      document.getElementById('current_voltage').textContent = "--.- V";
      document.getElementById('current_time').textContent = "--:--:--";

      const connectButton = document.getElementById('connect-button');
      connectButton.innerHTML = '<i class="fa fa-bluetooth"></i> 连接设备';
      connectButton.disabled = false;
      
      console.log('设备已断开连接');
    }

    // 事件绑定
    document.getElementById('connect-button').addEventListener('click', onClick);
    document.getElementById('setime-button').addEventListener('click', onSetTime);
    document.getElementById('upfirm-button').addEventListener('click', onUpdate);
    document.getElementById('send90-button').addEventListener('click', onSend90);
    document.getElementById('calibration-button').addEventListener('click', onCalibration);
  