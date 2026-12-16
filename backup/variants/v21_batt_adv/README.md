# V21 — 电池电压 + 广播修复（2026-12-11，已刷入真机）

在 V20（电池电压）基础上修掉"广播只有开机时搜得到"的问题。

## V21 改了什么

### 1. 广播：固定 0.5 s，不再切间隔

**症状**：开机能找到设备，过一会儿再也搜不到。

**定位方法**（关键）：用 `bleak` 抓广播包看**相邻包间隔**，而不是"扫到没扫到"。
Windows 扫描占空比很低（0.5 s 广播 60 s 只收到 20–35 个包），漏听是常态。

| 状态 | 实测 |
|---|---|
| 开机快广播（0.5 s） | 60 s 收到 23–34 包 |
| 120 s 后切 5 s 间隔（旧代码） | 每 **40.0 s** 一个包（gaps 40.0/40.0/40.0） |
| 固定 0.5 s（本版） | 300 s 收到 134 包，中位间隔 2.0 s，最长 11.1 s |

根因：那次"窗口到期 → 改间隔 → stop → 100 ms 后 start"把控制器搞成
"栈里在广播、空中几乎不发"的静默状态，且不自愈。

修复（`src/ble.c`）：

- 间隔固定 `ADV_INTV = 800`（0.5 s），删掉快/慢切换与整段 stop/start；
- `adv_params` 只在 start 前赋值（栈持有该指针）；
- 只在确认没在广播时 start；
- 保留 60 s 兜底重发一次 start（能把静默状态救回来，`od_adv_tries` 长期只有 1–2 次）。

**代价**：0.5 s 广播平均约 20 µA，CR2032（220 mAh）仍是一年量级。

**两个别再踩的坑**：

- 间隔值 `1000` 实测 0.625 s（0.625 ms/单位，正常），但 `8000` 实测 **40 s**（= 8000 × 5 ms），
  长间隔这条路上还有单位/上限问题。想用慢间隔必须先空中抓包确认。
- 栈**不是每次 start 都报 `STARTED`**（`adv_up` 常为 0 而空中在发包）。别把"没收到 STARTED"
  当成"没在广播"，否则会重复 start，正好踩进静默状态。

### 2. 电池电压（沿用 V20）

Pin30/GPIO12（ADC06 直连 VCC）采样，万用表重新锚定：**3.292 V ↔ code 12632**（0.2606 mV/码）。
5 分钟一次 + 连接后 2 s 补采，双通道交叉校验，合理窗口外报"未知"。

三个读法：广播 MSD（10 mV 单位）、厂商命令 `0x00A4`、SWD 全局变量。

## 产物

`i2c0/opendisplay-zkc21b-nae4.bin`，**172,280 B**（应用区 312 KB）。

```bat
python D:\Seafile\OM6626B\flash_win.py --image-dir D:\Seafile\OM6626B\backup\variants\v21_batt_adv\i2c0 --write --reset
```

## 复测（以后改 BLE 必做）

```bat
rem 数包 + 看间隔（5 分钟）
python D:\Seafile\OM6626B\.work\scan_300.py
rem 连上去读电压，同时验证断开后广播能恢复
python D:\Seafile\OM6626B\.toolchain\ble_batt.py
rem SWD 状态
python D:\Seafile\OM6626B\.toolchain\swd_read.py globals --elf <elf>
```

## 实测记录

| 项目 | 结果 |
|---|---|
| 广播 t=30–90 s | 34 包 |
| 广播 t=180–240 s | 22 包 |
| 广播 t=0–300 s（连续） | 134 包，中位 2.0 s，最长 11.1 s |
| 连接/断开后 | 广播恢复，60 s 16 包 |
| 电池（BLE `0x00A4`） | 3294 mV，code 12640，两路一致，flags `0x0b` |
| 电池（SWD） | 3294 mV，与 BLE 一致 |

## 回退

```bat
python D:\Seafile\OM6626B\flash_win.py --image-dir D:\Seafile\OM6626B\backup\variants\v19_sleep_adv\i2c0 --write --reset
```
