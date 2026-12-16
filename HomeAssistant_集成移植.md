# Home Assistant 集成移植说明（OpenDisplay → OM6626B 固件）

> 目标：把 **OpenDisplay 官方 Home Assistant 集成 v4.2** 移植到本仓库这套
> `OpenDisplay-OM6626B` 固件上，提供：**时间校准、传图、切换日历、切换图片、切换首页、
> LED 灯控制**。
>
> 结果位置：`custom_components/opendisplay_zk/`，HA 域为 **`opendisplay_zk`**
> （显示名 “OpenDisplay ZK”；HA 的 domain 不允许连字符，所以不能叫 `opendisplay-zk`）
> 使用说明：见 [`custom_components/opendisplay_zk/README.md`](custom_components/opendisplay_zk/README.md)
> 上游原样备份：`refs/opendisplay_upstream/`（只作参考，不含可运行代码）

## 1. 为什么是重写而不是改几行

拷进来的上游代码有**两处语法错误**（Python 2 风格的 `except A, B:`），本身无法导入：

```
refs/opendisplay_upstream/__init__.py:160       except KeyError, ValueError, TypeError, OpenDisplayError:
refs/opendisplay_upstream/config_flow.py:293    except OSError, TimeoutError:
```

更关键的是它整体依赖 `py-opendisplay>=8.13`（协议 3.x：配置 TLV、AES-CCM 加密会话、
WiFi/TLS 传输、mDNS、OTA、深度睡眠调度），而这套固件是**协议 2.3 的子集 + 两条厂商私有
指令**，两者没有可复用的公共层：

| 上游集成依赖 | 本固件 |
|---|---|
| `py-opendisplay` 的 `connect()` / 配置 TLV / 固件 OTA | 只有 `0x40/0x43/0x44/0x46` 只读指令，无配置写入；OTA 用本工程私有的 `0x00B0..0x00B3`（0.2.x 起），上游 OTA 协议不适用 |
| 加密会话 `0x50` | 固定回 `AUTH_STATUS_NOT_CONFIG`，永远不会加密 |
| 图片 `partial` 局部刷新、etag 差分 | 不支持局部刷新，只能整帧（`0x76` 直接 NACK） |
| 页面/日历/首页 | 厂商私有 `0x00A2`，上游库不认识 |
| LED 由 `LedConfig` 配置驱动 | 同一 `0x0073`，但只有 3 阶段闪灯程序 |

所以移植的做法是：**保留集成的产品形态**（同名域、`device_id` 服务、页面选择、LED 灯
实体、当前画面预览、HACS 品牌图、诊断信息），**重写底层**为这块固件真正实现的指令集。

## 2. 功能 → 固件指令映射

| 需求 | 固件指令 | 线格式要点 | 集成实现 |
|---|---|---|---|
| 时间校准 | `0x00A0` | 10 字节 CTS：`年(LE16) 月 日 时 分 秒 星期 0 0` | `button.校准时间`、`sync_time` 服务、启动即对时 + 每 N 小时自动对时、切日历前自动对时 |
| 传图 | `0x0070` START / `0x0071` DATA / `0x0072` END | 2bpp MSB 在前、行连续、`0=黑 1=白 2=黄 3=红`；每块 ≤230 B，这里用 200 B | `upload_image` 服务 + `image` 实体（Pillow 四色量化 + 抖动） |
| 显示文字 | 同上（本地渲染成帧，无新指令） | 自动换行 + 字号自适应 + 粗体 + 四色 + 横/竖排 | `upload_text` 服务（`text_render.py`） |
| 切换图片 | `0x00A2` → `0` | 需已有图片（2.13" 会刷 flash 里的旧图） | `select.显示页面 = image` |
| 切换日历 | `0x00A2` → `1` | 依赖 `time_valid`，否则画 1970 | `select.显示页面 = calendar`（先对时） |
| 切换首页 | `0x00A2` → `3` | 页面模式切到首页（3）并画启动页（型号/ID/FW + 小程序码 + 二维码）；零点不再重画日历 | `select.显示页面 = home` / `button.显示首页` |
| LED | `0x0073` 12 字节闪灯程序 / `0x0075` 停止 | `mode_brightness` 低 4 位=模式，高 4 位=亮度-1；颜色字节 `RRRGGGBB` | `light.状态指示灯`（RGB+亮度）、`activate_led` 服务（常亮/闪烁/关） |
| 清图（附加） | `0x00A5` | 仅 2.13" 有图片分区，4.2" 直接 NACK | `button.清除已存图片`（只在 2.13" 出现） |
| 诊断（附加） | `0x0043` `0x0044` `0x0046` | 版本、MSD、panel 几何 | 固件/信号/上次对时/上次传图 传感器 + diagnostics |

## 2.1 OTA（0.2.x）

HA 侧新增服务 `opendisplay_zk.upload_firmware`，字段 `device_id` + `path`（HA 主机上的
`*.ota.bin`）。它使用固件的 `0x00B0..0x00B2` 和 `0x000F`，逐块等到 ACK 后发 END，
再发 reboot；tag 重启后由 bootloader 校验并搬运应用。返回字节数、块数、耗时和 SHA-256。

- **前提**：设备必须先是 0.2.x 的 bootloader 布局。首次从 0.1.x 升级必须用 SWD 刷一次
  `targets/om6626/build/boardXX/i2cY/opendisplay-zkc21b-nae4.bin`（合并镜像）；
  之后 OTA 只上传 `opendisplay-zkc21b-nae4.ota.bin`。
- 这不是 HACS 的 `update` 实体：集成不检查在线版本，也不提供回滚。
- OTA 只改应用；图片存储、NVDS、bootloader 不变。bootloader 自身更新仍需 SWD。
- 0.2.11 修复了旧 bootloader 安装成功后误停住的 bug，恢复 0.5 s 广播间隔，并增加连接看门狗
  （断链事件丢失约 60 s 后恢复广播）；旧 bootloader 必须先用 SWD 刷一次 0.2.11 合并镜像。
  0.2.0/0.2.1 需要客户端补发 `0x000F` 或人工断电，只用于兼容旧版。服务会兼容这些情况，
  不会把设备提前复位当成 OTA 失败。
- 详细布局/失败恢复见 [`OpenDisplay-OM6626B/docs/ota.md`](OpenDisplay-OM6626B/docs/ota.md)。

## 3. 关键实现决策

1. **零第三方依赖**：只用 Home Assistant 自带的蓝牙栈
   （`homeassistant.components.bluetooth` + `bleak-retry-connector`）和 Pillow，
   `manifest.json` 的 `requirements` 为空，不需要 `pip` 装任何库。
2. **一次操作 = 一次连接**：固件 0.5 s 广播、常开不深睡；用完即断，避免长期占用唯一的
   BLE 链路（手机网页还能连）。进程级按 MAC 加锁，串行化同一台价签的所有操作。
3. **START 忙重试而不是定时等待**：`0x0070` 在刷屏期间会被 NACK，集成每 1.5 s 重试，
   直到固件空闲；既不猜刷新时长，也不会把面板状态机打断。
4. **必须逐块等 ACK**：固件通知队列只有 18 槽，满了会**静默丢弃**写入；因此每块 200 B
   都等 `0x0071` ACK 再发下一块（与网页版一致）。
5. **END 之后等 `0x0073/0x0074`**：`0x0072` 只代表数据收完，真正的刷屏结果 15–30 s 后
   才以通知返回；服务调用会等到它，所以 `upload_image` 的耗时≈传图+一次整屏刷新。
6. **上传顺序：先传图，END 之后才发 `0x00A2 0`（仅旧固件）**：新固件在 END 收到完整一帧后
   会自己把页面模式拨回「图片」（`cal_note_image_page()`），从日历切过来再传图，零点定时器
   也不会把日历盖回图片。旧固件（0.1.21 / 0.1.2 及更早）上传不改 `mode`，才需要这条指令
   兜底；而且必须放在 END 之后——放在 START 之前会让固件先把 flash 里的**旧图**整屏刷一遍
   （用户先看到旧画面闪一下）；放在 END 之后，`image` 缓冲已是新帧，重启的刷新画的就是新内容。
   并且只在"当前不是图片模式"时才发，连续传图会跳过。固件 0.1.26 / 0.1.7 起还会忽略
   "已是图片模式且面板正忙"的重复 `0x00A2 0`，所以旧集成的补发也不会再多刷一次。
7. **可用性来自广播**：`async_register_callback` / `async_track_unavailable` 跟踪广播，
   实体不靠轮询；信号强度传感器直接用广播 RSSI。
8. **画面持久化**：把最后一帧存在 `.storage/opendisplay_zk/<mac>.frame`，重启后
   `image` 实体仍有预览（4.2" 固件本身不存图，这只是 HA 侧的预览缓存）。

## 4. 目录与测试

```
custom_components/opendisplay_zk/  集成本体（域 opendisplay_zk，详见其中的 README.md）
refs/opendisplay_upstream/         上游 4.2 原样备份（仅供参考）
tools/hardware_smoke.py            不经 Home Assistant 的硬件自检（bleak + 集成代码）
tests/
├── fake_device.py                 按 protocol.c 写的固件模拟器（ACK/NACK/忙/刷新通知）
├── test_protocol.py               帧、CTS、页面、LED 图案、版本/MSD/IDENT 解析
├── test_imaging.py                2bpp 打包顺序、几何、抖动、预览方向
├── test_client.py                 对时/切页/传图(分块+忙重试+刷新等待)/LED/清图
├── test_text_render.py            文字渲染（换行/缩字号/四色/横竖排/字体缺失）
└── test_integration_contract.py   manifest/服务/翻译/图标 一致性
pytest.ini                          asyncio_mode=auto
```

运行（Windows，仓库根目录）：

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install pytest pytest-asyncio pillow pyyaml
.\.venv\Scripts\python -m pytest        # 75 passed
```

固件模拟器让「时序类」bug（块大小、忙重试、刷新通知、CTS 字节序）在没有硬件时也能回归。

## 5. 与上游 4.2 的差异清单

- 服务：`upload_image`（字段更少且平铺）、`set_page`、`sync_time`、`activate_led`、
  `upload_firmware`（0.2.x OTA）；没有 `drawcustom` / `activate_buzzer` / `play_melody` /
  `write_nfc`（固件无对应指令）。
- 实体：只有 `select/button/light/image/sensor`；没有 `update` 实体（OTA 用
  `upload_firmware` 服务，不是 HACS 更新实体）、`event`、`binary_sensor`（无按键上报）、
  `update`/`repairs`/`delivery` 队列（无深睡唤醒窗口）。
- 选项：屏幕型号（21/42，自动识别）、自动对时间隔、LED 默认色/亮度。
- 无加密、无 WiFi 传输、无 mDNS；OTA 仅 BLE 私有指令，且首次必须先 SWD 刷入 bootloader+app
  合并镜像（见 `OpenDisplay-OM6626B/docs/ota.md`）。

## 6. 上机验证（已实测）

> OTA（0.2.x）的上机验证待做；下面记录的是 0.1.21 的既有测试。

2026-12-12 在本机对 **ZKC21B-NAE4 / 固件 0.1.21** 实测通过（`tools/hardware_smoke.py`，
不依赖 Home Assistant，直接跑集成的协议/客户端/图像代码）：

- 读版本 `0.1.21` + sha `06b9f161d965`、MSD（company `0x2446`，battery 未知）、
  IDENT（122×250，panel_ic `0x0407`）；
- `0x00A0` 对时 → ACK；日历页日期正确；
- `0x00A2` `1`/`3`/`0` 切日历/首页/图片 → ACK 并上屏（每次约 20 s）；
- `0x0073` 常亮 + `0x0075` 停止；
- 7625 B 图片 = 39 块 × 200 B，逐块 ACK → `0x0072` ACK → 约 20 s 后 `0x0073` 刷新成功，
  屏上出现黑白黄红测试卡。

同时实测确认了两条固件行为，集成已按此处理：

1. **刷屏期间 LED 指令被 NACK**（`od_panel_busy()`），集成翻译成 `led_busy`；
2. **页面切换没有完成通知**，只能等 15–30 s；传图靠 `0x0073` 判断，切页靠"稍后再操作"
   （若紧接着传图，START 会一直重试到面板空闲）。

```powershell
# 只读 + 对时 + 切页 + LED（不覆盖图片）
.\.venv\Scripts\python tools\hardware_smoke.py --name OD-21
# 额外传一张四色测试卡
.\.venv\Scripts\python tools\hardware_smoke.py --name OD-21 --pattern
```

## 7. 上机验证建议（Home Assistant 内）

1. 把 `custom_components/opendisplay_zk/` 拷进 HA 的 `config/custom_components/`，重启。
2. 应自动发现 `OD-21BNE4-XXXXXX` / `OD-42BNE4-XXXXXX`；没有就手动加蓝牙地址。
3. 先按「校准时间」，再切「日历」——日历页应显示当天日期与农历；切回「图片」应显示
   上次的图或二维码启动页。
4. `upload_image` 传一张图：约 20–60 s 后屏幕出现四色图；`image` 实体预览方向与屏幕一致。
5. LED：`light.turn_on` 红色 → 常亮；`activate_led` `mode: blink` → 闪烁；关灯停止。
6. 若某步报 `panel_busy` / `led_busy`，说明屏幕正在刷新（15–30 s），等一会儿再试。
