# OTA（BLE 固件升级）

从 **0.2.0** 起，固件改成“bootloader + 应用”两段式，应用可以从 BLE 接收新固件并
写入暂存区，重启后由 bootloader 校验、搬到应用槽并启动。**首次升级到这套布局必须用 SWD
刷一次合并镜像**；之后就可以只用 BLE OTA。

## 0. 本次 0.2.23 交付包（固件版本号集中到 od_version.h）

> **本次 0.2.23**：把固件版本号从 `od_port.h` / `od_board.h` 集中到
> `targets/om6626/src/od_version.h`，以后只改这一个文件：
> `OD_FW_MAJOR`、`OD_FW_MINOR`、`OD_FW_PATCH`。两个板型不再各自定义
> `OD_FW_PATCH`。功能与 0.2.22 相同（5 分钟采样、1064 电压修正、
> 100 mV 重绘阈值）。本次只编译，未刷目标机。

### 0.2.22（历史，修正定时器溢出）

> **本次 0.2.22**：修复 `OD_TICKS()` 的 32 位乘法溢出。
> `BATT_PERIOD_MS = 300000`、`OD_TICKS(ms) = ms * 32768 / 1000`；
> `300000 * 32768` 超过 32 位上限，折回后实际为 `1,240,466` ticks，
> 约 **37.9 秒**一次，而不是设计中的 5 分钟。这也解释了改电源后
> 10~20 秒内就能看到刷新。
>
> 现在使用 64 位中间运算，`OD_TICKS(300000)` 应得到 `9,830,400` ticks，
> 即 300 秒。该修复同时修正 `AWAKE_AFTER_BOOT_MS` 等超过约 131 秒的定时。
> 电压转换仍为 0.2.21 的 `BATT_GAIN_TRIM_PM = 1064`。
> 另保留当前工作区中 `cal_page.c` 的电池重绘阈值从 30 mV 改为 100 mV 的改动。
> 本次只编译，没有刷目标机；用户自行通过 BLE OTA。

### 0.2.21（历史，电池电压标定修正）

> **本次 0.2.21**：根据可调电源与板载显示的 5 组实测数据修正
> `BATT_GAIN_TRIM_PM`：
>
> | 电源 V | 0.2.20 显示 V |
> |---:|---:|
> | 2.50 | 2.57 |
> | 2.10 | 2.16 |
> | 2.30 | 2.37 |
> | 2.70 | 2.78 |
> | 3.00 | 3.09 |
>
> 过原点拟合显示/实际斜率约 `0.971435`，原修正 1095 乘以该斜率约等于
> `1063.7`，取整为 **1064**。按 1064 计算，五个点预计回到 2.50 / 2.10 /
> 2.30 / 2.70 / 3.00 V，误差在显示分辨率内。本次只编译，没有刷目标机；
> 用户自行通过 BLE OTA。

### 0.2.20（历史，原厂 VBAT + 首次增益修正）

> **本次 0.2.20**：保留 0.2.19 的原厂 `ADC_CH_VBAT` + CPFT 校准路径，但在转换结果上
> 加一项 `BATT_GAIN_TRIM_PM = 1095`（×1.095）的增益修正。依据是目标实测：
> TTL 3.3 V → 3.01 V、电池 2.866 V → 2.62 V，且 Pin24/VCC 到电源为直连、无串联电阻。
> 修正后目标当前读到约 `3.31 V`（修正前约 `3.03 V`）；电池 2.866 V 时预计约 2.87 V。
> 若以后确认真实芯片 VCC 确实低于电源端，把 `BATT_GAIN_TRIM_PM` 改回 1000 即可恢复
> 纯工厂 VBAT 校准。这是板级/整机增益修正，不是原厂代码原有的补偿。

### 0.2.19（历史，原厂 ADC 路径）

> **本次 0.2.19**：电池采样改为原厂 `0x418CFC` 的路径：
> `ADC_CH_VBAT`、单端、`gain = ADC_GAIN_1_3`（内部基准）、`sum_num = 2`、
> `sampling_cycles = 128`；调用 `drv_adc_read(ADC_CH_VBAT, buf, 16)`，取后 8 次平均。
> 同时按原厂启动流程从 CPFT（`0x403024`、`0x403036`、`0x403038`、`0x40303C`）
> 加载 ADC 校准（含 `gain_error_vbat`）。不加载 CPFT 时 VBAT 通道没有可用的
> 校准数据/读数；这是之前“GPIO12 raw 锚点”方案之外最关键的一步。
>
> 不再使用 GPIO12/ADC06 和 raw 锚点；`CALI_EN_VBAT` bit21 清 0（bit21=1 时
> 读到的是内部基准而不是电池）。2.13"/4.2" 的电压显示位置和 BLE MSD 上报不变。
> 目标 C7F607 已 OTA 到 **0.2.19 / build `0a562a84c65f`**；目标 MSD/画面读到约
> `3.015 V`（当时调试器/USB 可能同时供电，需电池单独供电时再复核）。

### 0.2.18（历史）

> 0.2.18 用 i2c1 的 raw 锚点（13224=3.0 V）和放宽后的 raw 窗口修正 `--.--V`，
> 但这是从 GPIO12 外部通道读 raw，不是原厂内部 VBAT 路径；0.2.19 已替换。

### 0.2.17（中间测试版，历史）

> 0.2.17 首次把 i2c1/i2c0 标定分开并放宽 raw 窗口，但当时还没有做最终的暖/冷启动
> raw 对比；0.2.18 是它的正式清理版，显示逻辑相同。

### 0.2.15（历史）

> **本次 0.2.15**：恢复电池电压采样，并在日历页显示最近一次有效读数：2.13" 右栏第 5 格、
> 4.2" 底部第 5 段（例如 `3.29V`；无有效样本时显示 `--.--V`）。采样使用 V20 实测过的
> GPIO12/ADC06 主通道，并用内部 `ADC_CH_VBAT` 做交叉校验；BLE MSD 的 10 位电压字段
> （10 mV/LSB）也同步恢复。OTA/bootloader/短帧命令与 0.2.14 相同。本次尚未做真机验证。

### 0.2.14（历史）

> **本次 0.2.14**：新增短帧 OTA 命令 `0x00B4`（BEGIN_SHORT）和 `0x00B5`（SHA_PART），
> 让 iOS 微信小程序等单包 ≤20 字节的 BLE 主机也能升级。旧的完整
> `0x00B0` BEGIN 仍保留，Android/网页不受影响。**已有 0.2.13 标签需要先用 Android 或 SWD
> 刷一次 0.2.14 合并镜像，之后 iOS 才能用短帧 OTA**；短帧不能直接升级仍然只认 38 字节
> BEGIN 的旧固件。
>
> 另外，当前源码的 2.13" 微信小程序码为 88×88，0.2.14 已把 2.13" 的分隔线和码位置上移，
> 避免码底部被 10 px 四色条纹裁掉；4.2" 布局不变。本次改动尚未做真机验证。

### 0.2.13（历史）

> **本次 0.2.13**：在 0.2.12 基础上，首页/启动页在 `BWRY` 后面以红色显示完整的 6 字节
> BLE MAC（格式如 `C4:F2:41:C7:F6:07`，2.13" 和 4.2" 都生效）。版本号 0.2.12 → **0.2.13**；
> BLE/OTA/bootloader 代码与 0.2.12 相同。目标标签如果仍是 0.2.11/0.2.12，bootloader 已修复，
> 可以直接 BLE OTA 到 0.2.13；本次改动尚未做真机验证，下面的真机记录是 0.2.11/0.2.12 的。

### 0.2.12（历史）

> **0.2.12**：在 0.2.11 基础上恢复“首页/启动页”最下面的四色条纹（黑/白/黄/红；
> 2.13 底部 10 px，二维码/小程序码上移 2 px 避免遮挡；4.2 底部 20 px 并保留刻度）。

**真机测试对象（0.2.11）**：OD-21BNE4-C7F607（2.13 寸、i2c1），版本 **0.2.11 / build
`cffd8c4bf9a7`**。从 0.2.11 用 BLE OTA 上传同一个 0.2.11 镜像，**自动重启、bootloader
安装并跳转、蓝牙重新出现**；OTA 后读到的版本仍是 0.2.11。整个测试没有断电。

### 找到的三个问题

1. **bootloader 安装成功后自己停住（0.2.10 修复）**

   旧 `ota_boot.c` 的 `main()` 把 `app_modified` 当失败标志，但 `install_staged()` 成功时
   也会把它置 1，于是**每次成功 OTA 安装后都会进入 `for (;;) __WFI()`**：暂存头已擦、
   应用槽已更新，bootloader 却不跳转。设备看起来“OTA 成功但不重启”，冷断电后才运行
   新 app。现在用 `installed = install_staged(...)` 的返回值判断，安装成功即跳转。

2. **广播间隔默认是 2 s，不是 0.5 s（0.2.10 修复）**

   `ble.c` 的 `OD_ADV_INTV_UNITS` 默认值是 `3200`（2 s），而实测稳定配置是 `800`
   （0.5 s）。2 s 广播会让网页/HA 的短扫描找不到设备。已恢复 `800`；真机 0.5 s 实测
   120 s 收到 51 个包，max gap 12.6 s。

3. **BLE 断链事件丢失后不再广播（0.2.11 修复）**

   真机上连接后再断开时，控制器偶尔不送 `OB_GAP_EVT_DISCONNECTED`；app 的
   `connection` 永久停在连接态，不再开广播，看起来像“连一次就消失”。0.2.11 增加连接
   看门狗：连接上 60 s 没有任何 GATT 活动就主动 `ob_gap_disconnect`；若 5 s 内仍没有
   断开事件，清掉本地会话并重新广播。实测断开后约 60–61 s 恢复广播（80 s 收到 10–14 个
   包）。注意：客户端如果故意保持一个空闲连接超过 60 s，会被这个看门狗断开；正常的
   上传/OTA 连续有数据，不受影响。

> 0.2.3–0.2.9 的 BLE baseband 复位、bootloader 暂停 baseband、周期 stop/start、
> 运行时 `omble_init()`/`obc_reset` 重初始化等排查不是最终根因，部分版本还会引入新问题
> （0.2.7 反复 `omble_init()` 会 hard fault；0.2.6 周期 stop/start 会让广播更稀疏）。
> 最终 0.2.11 保留 app 启动时的 baseband reset pulse、复位前 300 ms 等待、红灯诊断、
> `CMD_REBOOT` 不受面板忙限制，以及 bootloader 安装期间暂停 baseband；删除了周期
> stop/start 和运行时 BLE 重初始化。

### 真机测试记录

| 项目 | 结果 |
|---|---|
| 0.2.10 OTA 自动重启 | OTA 前 51 包/120 s；OTA 后 44 包/120 s；版本 0.2.10 |
| 0.2.10 OTA 长度/耗时 | 177,624 字节，889 块，119.0 s |
| 0.2.11 连接看门狗 | 版本查询断开后约 61 s 恢复广播；80 s 收到 10–14 包 |
| 0.2.11 OTA 长度/耗时 | 177,752 字节，889 块，120.2 s |
| 0.2.11 OTA 后 | **自动重启、无需断电**；120 s 收到 56 个包，max gap 12.6 s |
| 0.2.11 OTA 后版本 | 读取为 `0.2.11` / `cffd8c4bf9a7` |
| 当前目标标签 | OD-21BNE4-C7F607，已刷成 0.2.11（bootloader 0.2.10+ 修复版） |

### 当前测试包

| 用途 | 目录 | 构建 SHA |
|---|---|---|
| 0.2.0 修复基线（旧 0.1.x 首次迁移） | `build/ota_test/0.2.0/board21/i2c0` 或 `i2c1` | i2c0 `439b700ea43f` / i2c1 `c335b77743d5` |
| 0.2.10（已修 bootloader 跳转与 0.5 s 广播；无连接看门狗） | `build/ota_test/0.2.10/...` | 历史 |
| **0.2.23 OTA（2.13）** | `build/ota_test/0.2.23/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `74f3eac52348` / i2c1 `495d1d4955f0` |
| **0.2.23 合并镜像（2.13，必须 SWD）** | `build/ota_test/0.2.23/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.23 OTA（4.2）** | `build/ota_test/0.2.23/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `c6c434a81525` / i2c1 `016386ea2633` |
| **0.2.23 合并镜像（4.2，必须 SWD）** | `build/ota_test/0.2.23/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.22 OTA（2.13）** | `build/ota_test/0.2.22/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `92ed2781d115` / i2c1 `6672fc20d109` |
| **0.2.22 合并镜像（2.13，必须 SWD）** | `build/ota_test/0.2.22/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.22 OTA（4.2）** | `build/ota_test/0.2.22/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `50e123eed566` / i2c1 `48b355559f04` |
| **0.2.22 合并镜像（4.2，必须 SWD）** | `build/ota_test/0.2.22/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.21 OTA（2.13）** | `build/ota_test/0.2.21/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `884dea2676f5` / i2c1 `a8d563ecb412` |
| **0.2.21 合并镜像（2.13，必须 SWD）** | `build/ota_test/0.2.21/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.21 OTA（4.2）** | `build/ota_test/0.2.21/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `77106a92ec62` / i2c1 `d739d7e3869c` |
| **0.2.21 合并镜像（4.2，必须 SWD）** | `build/ota_test/0.2.21/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.20 OTA（2.13）** | `build/ota_test/0.2.20/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `03054da5df48` / i2c1 `95e380e03d26` |
| **0.2.20 合并镜像（2.13，必须 SWD）** | `build/ota_test/0.2.20/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.20 OTA（4.2）** | `build/ota_test/0.2.20/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `8ded0ef2f670` / i2c1 `2b9037f52f5d` |
| **0.2.20 合并镜像（4.2，必须 SWD）** | `build/ota_test/0.2.20/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.19 OTA（2.13）** | `build/ota_test/0.2.19/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `e58b54671350` / i2c1 `0a562a84c65f` |
| **0.2.19 合并镜像（2.13，必须 SWD）** | `build/ota_test/0.2.19/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.19 OTA（4.2）** | `build/ota_test/0.2.19/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `7aa5c9c0b9fc` / i2c1 `041abdc9fe81` |
| **0.2.19 合并镜像（4.2，必须 SWD）** | `build/ota_test/0.2.19/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.18 OTA（2.13）** | `build/ota_test/0.2.18/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `2725816ce26a` / i2c1 `5ef8b41879ca` |
| **0.2.18 合并镜像（2.13，必须 SWD）** | `build/ota_test/0.2.18/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.18 OTA（4.2）** | `build/ota_test/0.2.18/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `737ad499d353` / i2c1 `21bb389cbd68` |
| **0.2.18 合并镜像（4.2，必须 SWD）** | `build/ota_test/0.2.18/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.17 OTA（2.13，中间测试版）** | `build/ota_test/0.2.17/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `40ce4395d616` / i2c1 `a3d3cd3642f4` |
| **0.2.17 合并镜像（2.13，中间测试版）** | `build/ota_test/0.2.17/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.17 OTA（4.2，中间测试版）** | `build/ota_test/0.2.17/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `6c09cae4ad45` / i2c1 `a9c035d744aa` |
| **0.2.17 合并镜像（4.2，中间测试版）** | `build/ota_test/0.2.17/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.16 OTA（2.13）** | `build/ota_test/0.2.16/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `eaa4fb892ea8` / i2c1 `bc857c99e718` |
| **0.2.16 合并镜像（2.13，必须 SWD）** | `build/ota_test/0.2.16/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.16 OTA（4.2）** | `build/ota_test/0.2.16/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `453ad9a710fe` / i2c1 `fd9c5f373add` |
| **0.2.16 合并镜像（4.2，必须 SWD）** | `build/ota_test/0.2.16/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.15 OTA（2.13）** | `build/ota_test/0.2.15/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `5b73bf7389b2` / i2c1 `a1422443e1e4` |
| **0.2.15 合并镜像（2.13，必须 SWD）** | `build/ota_test/0.2.15/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.15 OTA（4.2）** | `build/ota_test/0.2.15/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `0a84abe4e325` / i2c1 `f9a815e7385b` |
| **0.2.15 合并镜像（4.2，必须 SWD）** | `build/ota_test/0.2.15/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.14 OTA（2.13）** | `build/ota_test/0.2.14/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `e6410c7f67f8` / i2c1 `19f6902df0fe` |
| **0.2.14 合并镜像（2.13，必须 SWD）** | `build/ota_test/0.2.14/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.14 OTA（4.2）** | `build/ota_test/0.2.14/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `f86c2d911adc` / i2c1 `c62aaddd116c` |
| **0.2.14 合并镜像（4.2，必须 SWD）** | `build/ota_test/0.2.14/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.13 OTA（2.13）** | `build/ota_test/0.2.13/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `67f7713f2093` / i2c1 `31d393dc1931` |
| **0.2.13 合并镜像（2.13，必须 SWD）** | `build/ota_test/0.2.13/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| **0.2.13 OTA（4.2）** | `build/ota_test/0.2.13/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `122db48c94e6` / i2c1 `97cc0c92953e` |
| **0.2.13 合并镜像（4.2，必须 SWD）** | `build/ota_test/0.2.13/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| 0.2.12 OTA（2.13，历史） | `build/ota_test/0.2.12/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `f89909b89222` / i2c1 `7e9fe5724cea` |
| 0.2.12 合并镜像（2.13，历史） | `build/ota_test/0.2.12/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| 0.2.12 OTA（4.2，历史） | `build/ota_test/0.2.12/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `75bafbd893e7` / i2c1 `cc07639e4f7b` |
| 0.2.12 合并镜像（4.2，历史） | `build/ota_test/0.2.12/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| 0.2.11 OTA（2.13，历史） | `build/ota_test/0.2.11/board21/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `a9e12ea03323` / i2c1 `cffd8c4bf9a7` |
| 0.2.11 合并镜像（2.13，历史） | `build/ota_test/0.2.11/board21/i2c0` 或 `i2c1` 的 `.bin` | 同上 |
| 0.2.11 OTA（4.2，历史） | `build/ota_test/0.2.11/board42/i2c0` 或 `i2c1` 的 `.ota.bin` | i2c0 `c2c90ad14abd` / i2c1 `ee3d6e0f55b4` |
| 0.2.11 合并镜像（4.2，历史） | `build/ota_test/0.2.11/board42/i2c0` 或 `i2c1` 的 `.bin` | 同上 |

### 安装说明

- **bootloader 必须是 0.2.10 或更新**：0.2.0–0.2.9 的 bootloader 带“安装成功也停住”的
  bug，且 bootloader 不能 OTA 更新。对还没升级过 bootloader 的标签，先 SWD 刷一次 0.2.23
  合并镜像：

  ```powershell
python flash_win.py --image-dir "targets\om6626\build\ota_test\0.2.23\board21\i2c1" --write
  ```

  刷完确认版本 **0.2.23 / build `495d1d4955f0`**（i2c0 为 `74f3eac52348`）。
- **已经刷过 0.2.10 或更新版本的标签**：之后直接 BLE OTA 0.2.23 `.ota.bin`；安装完成后会自动
  重启、跳转，网页/HA 可以重新发现。目标标签 OD-21BNE4-C7F607 的 bootloader 已修复，
  可以直接 OTA 0.2.23。
- **要使用 iOS 微信小程序短帧 OTA**：标签必须先具备 0.2.14（或更新）的短帧命令。0.2.13 及
  更早的应用只能接收旧 38 字节 BEGIN，iOS 小程序仍会拦截；请先用 Android 小程序/网页或
  SWD 升级到 0.2.14，之后 iOS 才能用短帧 OTA。
- **连接后约 60 s 自动恢复广播**：这是 0.2.11 的断链看门狗；正常 OTA 是连续数据，
  不会触发。
- **0.1.x 标签**：先用 0.2.0 修复基线走一次 SWD，再 SWD 刷 0.2.23 合并镜像。
- **4.2 寸**：使用 `board42` 对应目录。

当前源码版本：2.13" 和 4.2" 都是 **0.2.23**。

## 1. Flash 布局

| 地址 | 内容 |
|---|---|
| `0x00400000..0x00403FFF` | 原有 MBR / CPFT / 出厂数据，保持不动 |
| `0x00404000..0x00413FFF` | OTA bootloader（64 KB，链接在 `OTA_BOOT_BASE`） |
| `0x00414000..0x00451FFF` | 应用槽（248 KB，`OTA_APP_BASE`） |
| `0x00452000..0x00455FFF` | 2.13" 图片存储（4.2" 未用），不变 |
| `0x00456000..0x00456FFF` | OTA 暂存区头（一个 4K 扇区） |
| `0x00457000..0x00494FFF` | OTA 暂存区镜像（最大 248 KB） |
| `0x004F0000..` | NVDS，不变 |

布局常量在 `targets/om6626/src/ota_layout.h`，构建脚本
（`.toolchain/build_win.py`）里有相同的地址，改一边必须改另一边。

## 2. 构建产物

`.toolchain/build_win.py --board 21 --i2c 0` 等命令现在会产出：

| 文件 | 用途 |
|---|---|
| `opendisplay-zkc21b-nae4.bin` / `.hex` | **SWD 用合并镜像**：bootloader + 填充 + 应用，写到 `0x404000` |
| `opendisplay-zkc21b-nae4.ota.bin` | **OTA 用应用镜像**：链接在 `0x414000`，从网页/HA/Python 上传这个 |
| `ota-boot.bin` | 单独的 bootloader（调试用，不需要单独刷） |
| `ota.sha256` | OTA 应用镜像的 SHA-256 |
| `ram-flash.bin` | 现有 SWD 烧录器的 RAM 程序，不变 |

`image_bundle.py` 仍然验证合并镜像（`opendisplay-zkc21b-nae4.bin/.hex`）；SWD 烧录流程
不变，只是镜像里现在先是 bootloader、再是应用。

> ⚠️ 不要把 `opendisplay-zkc21b-nae4.bin`（合并镜像）当 OTA 镜像上传：它的复位向量指向
> bootloader，会被固件和客户端拒绝。OTA 一定选 **`.ota.bin`**。

## 3. 首次迁移（只需要一次 SWD）

1. 先按原有流程备份（`tools/flash.py` 会自动保存 before-flash 备份）。
2. 用原来的 SWD 烧录方式刷写合并镜像：

   ```powershell
python flash_win.py --image-dir "targets\om6626\build\ota_test\0.2.0\board21\i2c0" --write
   ```
   （本次测试用 0.2.0 迁移包；如果直接刷 0.2.1/0.2.2 的合并镜像，启动页会直接显示对应
   版本，就测不到 OTA 前后的版本变化。）
   不要设置 `OD_SKIP_BACKUP`（会跳过旧应用备份）；首次迁移需要保留旧应用备份。
   2.13" 之前存过的图片仍在 `0x452000`，不会丢；NVDS/蓝牙地址也不变。
3. 重启后启动页显示 `0.2.0`（本次迁移包），说明新的 bootloader+app 已经在跑。

**验证一次 OTA**：把 `targets/om6626/src/od_board.h` 里的 `OD_FW_PATCH` 改个数字重新构建，
用网页/HA/命令行上传新的 `.ota.bin`。设备重启后启动页和版本查询应显示新版本；也可以对比
版本查询里的 12 位 build SHA 与 `.ota.bin` 里的 SHA。不要只上传和当前版本完全相同的镜像，
那样版本号不变，看不出是否真的换成了新应用。

之后升级应用只需要 BLE OTA。bootloader 本身没有 OTA 入口；以后如果改了 bootloader，
还得再走一次 SWD（重新刷合并镜像）。

## 4. OTA 流程

上位机通过同一个 GATT 特征（`0x2446`）发送厂商指令，应答和图片上传一样是
`[status, opcode_low]` 通知：

| 命令 | 载荷 | 作用 |
|---|---|---|
| `0x00B0` OTA_BEGIN | `size:u32 LE` + `sha256:32B` | 开始，擦暂存头 |
| `0x00B1` OTA_DATA | `offset:u32 LE` + 数据（≤220 B） | 顺序写入暂存区，逐块 ACK（客户端默认 200 B） |
| `0x00B2` OTA_END | 无 | 校验大小/SHA/向量，写暂存头 |
| `0x00B3` OTA_ABORT | 无 | 放弃并擦暂存头 |
| `0x00B4` OTA_BEGIN_SHORT | `size:u32 LE` | 短帧开始（6 字节帧）；随后用两包 SHA_PART 送期望 SHA |
| `0x00B5` OTA_SHA_PART | `index:u8` + 16 字节 SHA 片段 | `index` 0/1；整帧 19 字节；两包凑齐 32 字节 SHA |
| `0x000F` REBOOT | 无 | 重启，bootloader 开始安装 |

### 短帧 OTA（iOS 微信小程序等 20 字节 BLE 主机）

`0x00B0 BEGIN` 整帧是 `2 + 4 + 32 = 38` 字节，iOS 微信小程序默认单包写入上限约 20 字节，
而且 iOS 不支持 `wx.setBLEMTU`，所以不能安全发送。0.2.14 增加短帧路径，每包都不超过
20 字节：

| 步骤 | 命令 | 载荷 | 整帧长度 |
|---|---|---|---|
| 开始 | `0x00B4` OTA_BEGIN_SHORT | `size:u32 LE` | 6 B |
| 期望 SHA 前半 | `0x00B5` OTA_SHA_PART | `index=0` + `sha[0..15]` | 19 B |
| 期望 SHA 后半 | `0x00B5` OTA_SHA_PART | `index=1` + `sha[16..31]` | 19 B |
| 数据 | `0x00B1` OTA_DATA | `offset:u32 LE` + 14 B 数据 | 20 B |
| 完成 | `0x00B2` OTA_END | 无 | 2 B |

每帧都要等设备 ACK `[0x00, opcode_low]` 后再发下一帧。短帧 BEGIN 后、SHA 两包收齐前，
固件会 NACK `OTA_DATA`，避免写入一个校验信息不完整的镜像。`OTA_END` 后仍由应用自动重启，
bootloader 不需要改。

兼容性和升级路径：

- Android/网页/HA 继续用旧的 38 字节 `BEGIN`，不需要改；
- 已有 0.2.13 及更早的标签没有短帧命令，iOS 小程序应继续拦截；先用 Android/网页或 SWD
  升级到 0.2.14，之后 iOS 才能用短帧 OTA；
- 短帧每包只带 14 B 数据，178 KB 镜像约 1.27 万包，耗时明显长于 Android 的 200 B 分包；
- Python 客户端提供 `async_ota(image, short_frames=True)` 方便桌面测试。

应用收到 END 后只写暂存头并 ACK。**0.2.4 起应用会在这之后自己请求重启**（先等 300 ms
让 ACK/ATT 响应发出，再 `drv_pmu_force_reboot()`；BLE baseband reset 在 app 启动时、中断仍
关闭时执行）；0.2.0/0.2.1 仍需要上位机补发 `0x000F`，客户端会继续补发以兼容旧固件。
**真正的自动重启阻塞点是旧 bootloader：它安装成功后误入失败循环，见 §0；0.2.10 及
0.2.11 的 bootloader 在安装、校验成功后正确跳到 app。** 0.2.11 的 bootloader 在启动时先把 BLE
baseband 置于复位并保持，直到安装完成、跳转 app 前才释放。重启时 bootloader：

1. 把 BLE baseband（BB_1/BB_2/BB_2_APB）置于复位，停止热复位后残留的 BLE 活动；
2. 读暂存头（magic `OTA1`、大小、SHA-256）；
3. 对**暂存镜像**做 SHA-256 和向量检查（不通过就不动应用）；
4. 擦除并写入应用槽，再对**应用槽**做 SHA-256 校验；
5. 校验通过后释放 baseband、擦掉暂存头，跳到应用。
   在步骤 4 的任意时刻掉电，下次启动暂存头还在，会自动重试，所以不会因为复制中掉电而变砖。
   如果应用槽校验失败（例如 flash 写入错误），bootloader 会停住等待 SWD 恢复，不会跳进坏镜像。

### 客户端

- **网页工具箱**（`toolbox/index.html`，三个副本同步）：底部“上传固件（OTA）”，选
  `*.ota.bin`。页面用 WebCrypto 计算 SHA-256，逐块等待 ACK；0.2.11+ 由固件自动重启，旧固件
  由网页补发 `0x000F`；`END` 时断开按“可能已重启”处理，并显示失败阶段。需要 HTTPS/安全上下文。
  0.2.14+ 固件支持短帧；页面在 iOS 上默认勾选“短帧 OTA”，桌面/Android 默认完整帧。0.2.13
  及更早固件没有短帧命令，勾选短帧会被页面拦截并提示先用 Android/网页或 SWD 升级。
- **HA 服务** `opendisplay_zk.upload_firmware`：`device_id` + `path`（HA 主机上的
  `*.ota.bin` 路径），返回字节数/块数/耗时/SHA。
- **命令行**：

  ```powershell
  python tools/ota_upload.py --name OD-21 --image path\to\opendisplay-zkc21b-nae4.ota.bin
  ```

### 批量升级（`tools/batch_ota.py`）

批量脚本会扫描范围内的 `OD-…` 标签，**在同一条 BLE 连接里**读型号/版本/构建 SHA，
再决定是否升级：

- 型号：BLE 名字 `OD-21BNE4-*` / `OD-42BNE4-*`，并用 `CMD_READ_IDENT` 的
  `122x250` / `400x300` 复核；`OD-24BTTF-*` 等其它型号不会被刷入。
- 版本：读 `CMD_FIRMWARE_VERSION` 的 `major.minor.patch` 和 build SHA；目标版本默认取
  `build/ota_test` 最新目录（当前 `0.2.23`），可用 `--target-version` 指定。
- 镜像选择：按型号选 `board21`/`board42`；**i2c0/i2c1 变体从当前 build SHA 在
  `build/ota_test` 历史镜像中反查**（例如 0.2.11 的 `cffd8c4bf9a7` 是 2.13 i2c1），
  反查不到时用 `--default-variant`（默认 `i2c1`），也可用 `--variant` 强制。
- 升级策略：
  - 当前版本等于/高于目标：跳过（`--allow-downgrade` 才允许降级）；
  - 当前版本 < 0.2.10：跳过，提示先用 SWD 刷 0.2.23 合并镜像（旧 bootloader 的
    OTA 停止 bug 不能用 OTA 修）；`--allow-legacy-bootloader` 仅用于已知 bootloader
    已被 SWD 修过的 0.2.0–0.2.9 app；
  - 0.1.x 没有 OTA 支持，总是跳过；
  - 本次会话在一条连接上完成 version/ident + OTA，避免 0.2.11 的 60 s 连接看门狗
    在“读版本后断开、再连 OTA”之间把标签变失踪。
- 安全：**默认 dry-run**，加 `--apply` 才写；没有过滤器时扫描到的所有 `OD-…` 都列出
  （不支持的型号会显示 skip）。dry-run 也会连接读版本；0.2.11+ 标签如果断链事件丢失，
  可能约 60 s 后才重新广播，所以紧接着要升级时建议直接 `--apply`（读版本和 OTA 共用
  一条连接），或者等一会儿再重新扫描。

```powershell
# 先看计划，不写入
python tools/batch_ota.py --name-prefix OD-21BNE4-

# 真正升级所有 2.13 标签；--variant i2c1 可强制变体
python tools/batch_ota.py --name-prefix OD-21BNE4- --apply

# 只升一台，指定地址
python tools/batch_ota.py --address C4:F2:41:C7:F6:07 --apply
```

脚本会逐台打印当前版本、目标镜像、进度和 OTA 后的回读校验（`--no-verify` 可关）。
当前标签如果 app >= 0.2.10 但 bootloader 实际仍是旧版（例如 app 是通过旧 bootloader
OTA 上去后又断电启动的），需要先用 SWD 刷一次 0.2.23 合并镜像；脚本无法从 BLE 读
bootloader 版本。

## 5. 注意事项

- OTA 只更新应用；**图片存储、NVDS、bootloader 不变**。
- 4.2"+NFC 的应用 RAM 占用约 97.3%，已经接近上限；加功能前先看构建输出的 RAM 数字。
- 如果设备刷了老固件（0.1.x）或没有 bootloader 布局，OTA 指令会收到 NACK（老固件直接
  忽略/拒绝），必须先走一次 SWD 迁移。
- OTA 不验签（只有 SHA-256 完整性校验），任何能连上 BLE 的主机都可以刷入镜像；这和当前
  无加密的图片/页面服务是同一信任模型，不要在不可信环境里开放。
- 0.1.x 的 `0x00B0..0x00B3` 没有实现，客户端会显示 NACK/超时。
- SWD 恢复入口始终可用：bootloader 在 0x404000，CPFT 在 0x403000，完整出厂备份在
  `backup/`；恢复整片用 `backup/ZKC21B-NAE4_factory_1MiB.bin` 或 `backup/zk42/`。
