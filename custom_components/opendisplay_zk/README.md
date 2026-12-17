# OpenDisplay ZK（OM6626B / ZKONG 价签）Home Assistant 集成

> 集成名称：**OpenDisplay ZK**；HA 域：**`opendisplay_zk`**。
> 注意 HA 的 domain 只允许 `[a-z0-9_]`，**不能用连字符**，所以不能命名为 `opendisplay-zk`，
> 目录/域统一为 `opendisplay_zk`（显示名仍是 OpenDisplay ZK）。

把 [OpenDisplay 官方 Home Assistant 集成](../refs/opendisplay_upstream) **移植**到
`OpenDisplay-OM6626B` 这套固件（ZKC21B-NAE4 2.13" / ZKC42B-NE4 4.2"，四色墨水屏）。
原版基于 `py-opendisplay` 库、协议 2.x/3.x、加密与 WiFi 传输；本移植**不依赖任何第三方
库**，直接用 Home Assistant 的蓝牙 API 与这块固件通信，只实现它真正支持的指令。

## 1. 支持的功能

| 功能 | 固件指令 | Home Assistant 里的入口 |
|---|---|---|
| **对时 / 时间校准** | `0x00A0`（10 字节 CTS） | `button.校准时间`、`opendisplay_zk.sync_time`、启动时 & 每 N 小时自动对时 |
| **传图** | `0x0070/0x0071/0x0072`（2bpp 四色） | `image.当前画面` + `opendisplay_zk.upload_image` |
| **显示文字** | 无新指令：本地渲染成 2bpp，再走传图通道 | `opendisplay_zk.upload_text`（见 §10.6） |
| **切换图片页** | `0x00A2`，mode `0` | `select.显示页面` 选「图片」 |
| **切换日历页** | `0x00A2`，mode `1`（先自动对时） | `select.显示页面` 选「日历」 |
| **切换首页（启动页）** | `0x00A2`，mode `3` | `select.显示页面` 选「首页」、`button.显示首页`、`opendisplay_zk.set_page` |
| **LED 灯控制** | `0x0073` / `0x0075` | `light.状态指示灯`、`opendisplay_zk.activate_led` |
| 清除已存图片（仅 2.13"） | `0x00A5` | `button.清除已存图片` |
| 只读诊断 | `0x0043` `0x0044` `0x0046` | 固件版本 / 信号强度 / 上次对时 / 上次传图 传感器 |

固件里还有「刻度测试页」（`0x00A2` mode `2`），也放在 `select` 里，方便调屏。

## 2. 安装

1. 把本目录整体拷到 Home Assistant 的 `config/custom_components/opendisplay_zk/`
   （即 `config/custom_components/opendisplay_zk/manifest.json` 存在，**目录名必须与域名一致**）。
2. 重启 Home Assistant。
3. 设备会自动被发现（广播里带 MSD company id `0x2446` 和 service UUID `0x2446`）。
   也可以「添加集成 → **OpenDisplay ZK**」手动输入蓝牙地址。

> 从旧名字升级：之前如果装过域为 `opendisplay` 的版本，请在「设置 → 设备与服务」里先删除
> 旧的 OpenDisplay 条目、把旧目录 `config/custom_components/opendisplay/` 移走，再装本目录。
> 域改名后 HA 不会自动迁移配置条目，删掉重加一次即可（实体 id 会按新设备名重新生成）。

要求：Home Assistant 2024.8 及以上（使用 `entry.runtime_data`、`ConfigFlowResult`
等新 API），Python 3.12+，以及可用的蓝牙适配器或 ESPHome Bluetooth Proxy。

> 不需要在 `configuration.yaml` 里加任何东西；服务会自动注册。

## 3. 实体

| 实体 | 说明 |
|---|---|
| `select.<tag>_显示页面` | 图片 / 日历 / 首页 / 刻度。切到日历时会先把时间写给价签 |
| `button.<tag>_校准时间` | 立刻对时 |
| `button.<tag>_显示首页` | 显示启动页（型号/ID/FW + 小程序码 + 二维码） |
| `button.<tag>_清除已存图片` | 擦掉 2.13" flash 里保存的图片（4.2" 没有该分区，故不出现） |
| `light.<tag>_状态指示灯` | RGB + 亮度（1–16），关灯即停止闪烁程序 |
| `image.<tag>_当前画面` | 最近一次上传画面的预览（按屏幕实际方向渲染） |
| `sensor.<tag>_固件版本` / `_电池电压` / `_信号强度` / `_上次校准时间` / `_上次传图` | 诊断信息（信号强度默认隐藏；电池电压从 MSD scan response 更新，10 mV 分辨率） |

同名的中文/英文名称由 `translations/zh-Hans.json`、`translations/en.json` 提供。

## 4. 服务

### `opendisplay_zk.upload_image`

```yaml
service: opendisplay_zk.upload_image
target:
  device_id: 0f1e2d...
data:
  image:
    media_content_id: media-source://media_source/local/photo.jpg
    media_content_type: image/jpeg
  fit: contain          # contain / cover / stretch
  rotation: 0           # 0 / 90 / 180 / 270
  dither: floyd-steinberg   # none / ordered / floyd-steinberg / burkes / atkinson / stucki
  invert: false
  switch_page: true     # 传图后把页面模式置回图片（见 §6）
```

`image` 支持：媒体库里的图片、`media-source://camera/<entity_id>`（会抓一帧快照）、
`media-source://image/<entity_id>`、或直接一个 `http(s)://` URL。

> 界面里怎么点、怎么在仪表盘放一个按钮：见 §10「传图速查」。

### `opendisplay_zk.upload_text`

```yaml
service: opendisplay_zk.upload_text
target:
  device_id: 0f1e2d...
data:
  text: |-
    特价
    9.9 元
  font: /config/fonts/NotoSansSC.ttf   # 可选，省略则自动找字体
  font_size: 40        # 起始字号，放不下会自动缩小
  bold: true
  ink: black           # black / white / red / yellow
  background: auto     # auto / white / black（auto：白字自动配黑底）
  align: center        # left / center / right
  valign: middle       # top / middle / bottom
  orientation: landscape   # landscape（屏幕正立）/ portrait（侧向 90°）
  line_spacing: 1.25
  switch_page: true
```

文字在 Home Assistant 本地用 Pillow 渲染成四色 2bpp 帧（自动换行 + 自动缩字号），
然后走和传图完全相同的通道，所以耗时、`panel_busy` 等行为和传图一致。

> **中文需要字体**：HA 的 Docker/OS 镜像不一定带中文字体。把一个 `.ttf/.ttc`
> （例如 Windows 的 `msyh.ttc`、开源 `NotoSansSC-Regular.otf`）放到 `/config/fonts/`，
> 集成会自动使用；也可以在「选项 → 文字字体」里指定完整路径，或每次调用时传 `font`。
> 没有中文字体时调用会报错并提示放字体（不会画出一堆方块）。

### `opendisplay_zk.set_page`

```yaml
service: opendisplay_zk.set_page
target:
  device_id: 0f1e2d...
data:
  page: calendar        # image / calendar / home / ruler
```

### `opendisplay_zk.sync_time`

```yaml
service: opendisplay_zk.sync_time
target:
  device_id: 0f1e2d...
data:
  datetime: "2026-12-12 21:30:00"   # 可省略，默认现在
```

### `opendisplay_zk.activate_led`

```yaml
service: opendisplay_zk.activate_led
target:
  device_id: 0f1e2d...
data:
  mode: blink           # solid / blink / off
  color: [0, 255, 0]
  brightness: 8         # 1..16
  repeats: 255          # 255 = 一直重复，直到关灯
```

### `opendisplay_zk.upload_firmware`（0.2.x OTA）

```yaml
service: opendisplay_zk.upload_firmware
target:
  device_id: 0f1e2d...
data:
  path: /config/firmware/opendisplay-zkc21b-nae4.ota.bin
```

上传 `*.ota.bin`（不是 SWD 用的合并镜像）。固件校验 SHA-256 后重启，bootloader 再校验并
搬运到应用槽。需要设备已经是 0.2.x 的 bootloader 布局（首次从 0.1.x 迁移要 SWD 刷一次合并
镜像，见 `OpenDisplay-OM6626B/docs/ota.md`）。这是服务，不是 HACS 的 `update` 实体。
0.2.11 修复了旧 bootloader 安装成功后误停住的 bug，恢复 0.5 s 广播间隔，并增加连接看门狗
（断链事件丢失约 60 s 后恢复广播）；旧 bootloader 必须先用 SWD 刷一次 0.2.11 合并镜像。
0.2.0/0.2.1 末尾的 `0x000F` 或人工断电只用于兼容旧版。

## 5. 自动化示例

每天 7 点显示图片、23 点显示日历：

```yaml
automation:
  - alias: 价签早上显示图片
    triggers:
      - trigger: time
        at: "07:00:00"
    actions:
      - action: opendisplay_zk.upload_image
        target:
          device_id: 0f1e2d...
        data:
          image:
            media_content_id: media-source://media_source/local/morning.png
            media_content_type: image/png

  - alias: 价签晚上显示日历
    triggers:
      - trigger: time
        at: "23:00:00"
    actions:
      - action: select.select_option
        target:
          entity_id: select.zkc21b_nae4_display_page
        data:
          option: calendar
```

`sync_time` 默认每 6 小时自动跑一次（选项里可改 0/1/3/6/12/24 小时，0 = 关闭）。

## 6. 固件行为与实现要点

### 无线协议

- 服务/特征值都是 16 位 UUID `0x2446`（公司 ID），一个特征值同时承载写入和通知。
  请求 = `[cmd_hi][cmd_lo][payload]`，应答 = `[status][cmd_lo][data]`，
  `0x00` ACK / `0xFF` NACK / `0xFE` 需要加密会话。
- 图片：整帧 `宽*高/4` 字节，2bpp，MSB 在前，行连续，`0=黑 1=白 2=黄 3=红`；
  2.13" 是 122×250 = 7625 字节，4.2" 是 400×300 = 30000 字节。
- 每次操作单独连接（价签 0.5 s 广播一次、常开不深睡），一条 BLE 链路不会被长期占用。

### 上传顺序：和网页版一样，只有传输

```
START (0x70) → 数据块… (0x71) → END (0x72) → 等 0x73/0x74
```

默认**不发**任何页面指令（`switch_page: false`），和 `toolbox/tag.html` 完全一致：
屏幕只会在 END 之后刷新一次。

固件还有一条独立的页面模式（`0x00A2`）。**新固件**在 END 收到完整一帧后会自己把页面模式
拨回「图片」（`cal_note_image_page()`），所以从日历切过来再传图，零点定时器不会再重画日历。

**旧固件**（0.1.21 / 0.1.2 及更早）上传不改这个模式，`cal_set_time()` 武装的零点定时器会在
零点把日历重新画在图片上。需要在旧固件上兜底时再显式打开 `switch_page: true`：

- 指令放在 END **之后**——此时 `image` 缓冲已是新帧，`od_show_saved_image()` 重启的
  刷新画的是新内容（不会刷旧图）；
- 代价是固件会重启面板刷新过程（多约 1 秒），在个别价签上看起来像"闪两次"；
- 放在 START 之前是 0.2.1 的旧做法：会先把旧画面整屏刷一遍，**已废弃**。

也就是说：**只传图/文字、不切日历 → 保持默认 `switch_page: false`，永远只刷一次**；
旧固件上确实需要防止午夜日历覆盖 → 打开它，或干脆先 `select.显示页面 = 图片`。

固件 0.1.26 / 0.1.7 起还会忽略“已经是图片模式且面板正在刷新”时的重复 `0x00A2 0`
（正是旧集成在 END 后补发的那条），不会重启刷新；所以 `switch_page: true` 也不会
多刷一次，只是多一次无意义的 BLE 往返。

### 刷新通知与耗时

`0x0072 END` 会立刻 ACK，真正的刷屏结果要等 15–30 秒，以 `0x0073`（成功）或
`0x0074`（超时）通知回来。集成会一直等到这条通知再结束服务调用。

2.13" 实测时间线（7625 字节，`switch_page: true`）：

| 阶段 | 耗时 | 屏幕表现 |
|---|---|---|
| 连接 + START | ~1.5 s | 还是旧画面（没有任何指令会改屏） |
| 传数据（39 块，流水线深度 3） | ~5 s | 还是旧画面，固件此时只是在收数据 |
| 刷屏（END → `0x0073`） | ~21 s | **先看到旧画面**，随后整屏翻转，最后出现新内容 |

合计约 **25–30 s**，其中**只有一次刷屏**。

**怎么确认顺序？** 每次上传后，`image.<设备>_当前画面` 的属性里有
`last_upload_sequence`（例如 `START → DATA×39 → END → PAGE=0 → REFRESH_OK`）和
`last_upload_seconds`；`upload_text` 的返回值里也有 `upload_sequence`。
真实固件上跑出来的就是 `… END → PAGE=0 → REFRESH_OK`，页面指令在 END 之后。
如果看到的是 `PAGE=0 → START → …`，说明装的是 0.2.1 及以前的 `client.py`。

> 为什么刷屏时还能看到旧图？墨水屏整屏刷新的波形本来就是「把旧内容反复翻转/清屏，
> 最后才落到新内容」，前几秒看到旧图是电子墨水的物理过程，不是集成又刷了一遍。
> 如果**看到的是一次完整独立的旧图刷新（动作总耗时 50–60 s）**，说明跑的还是旧的
> `client.py`（0.2.1 及以前会先发 `0x00A2 0`）——确认集成页面显示 0.2.4，并重启 HA。
> 想验证这一点，可以把 `switch_page` 设为 `false` 再调一次：耗时不变、仍然只闪一次，
> 说明刷屏次数一直是一次。

页面切换（`0x00A2` 0/1/2/3）**没有**完成通知，所以切页后要等一会儿再发下一条指令；
紧接着传图时由 START 重试兜底。

### 首页（启动页）

`0x00A2 3` 会把页面模式切到「首页」并画启动页（型号/ID/FW + 小程序码 + 二维码）。
新固件（0.1.25 / 0.1.6 起）首页也纳入页面模式，之前停过日历也不会在零点被重画；
旧固件（0.1.24 / 0.1.5 及更早）不改模式，零点定时器仍可能把日历画回来。

### 与上游集成的差异

| 上游 `opendisplay` 4.2 | 本移植 |
|---|---|
| 依赖 `py-opendisplay`、`epaper-dithering`、`odl-renderer` | 零第三方依赖（只用 Home Assistant 自带 API + Pillow） |
| 配置 TLV 读写、加密握手、WiFi/TLS、深度睡眠调度 | 不需要：这套固件没有这些指令 |
| 上游 OTA / HACS `update` 实体 | 0.2.x 用私有 `0x00B0..0x00B3` + `upload_firmware` 服务，没有 `update` 实体 |
| `drawcustom` 富排版、蜂鸣器、NFC 写入、旋律 | 固件未实现，未移植 |
| 图片累积/断点、partial（局部刷新） | 固件不支持局部刷新，全帧传输 |
| 传图服务名 `upload_image`（字段 `additional_fields`） | 同名服务，字段更少且平铺 |

## 7. 目录

```text
custom_components/opendisplay_zk/
├── __init__.py        集成入口、平台转发
├── manifest.json      零依赖；按 MSD company id / service UUID 自动发现
├── config_flow.py     蓝牙发现 + 手动添加 + 选项（型号、对时间隔、LED 默认值）
├── const.py           常量
├── protocol.py        纯协议层（帧、CTS、页面、LED 图案、响应解析）
├── errors.py          翻译过的异常类型
├── ble.py             BLE 传输（连接+订阅，失败重试一次）
├── client.py          指令时序（分块、忙重试、刷新等待），可注入传输层
├── runtime.py         运行状态、广播可用性、画面持久化、自动对时
├── entity.py          实体基类
├── select.py          page 选择
├── button.py          对时 / 首页 / 清图
├── light.py           LED
├── image.py           当前画面预览
├── sensor.py          固件 / 电池电压 / RSSI / 对时 / 传图
├── services.py        upload_image / upload_text / set_page / sync_time / activate_led / upload_firmware
├── services.yaml
├── strings.json + translations/{en,zh-Hans}.json
├── icons.json
├── diagnostics.py
└── brand/             HACS 品牌图
```

单元测试在仓库根目录的 `tests/`：协议、图像管线，以及用「固件模拟器」
（`tests/fake_device.py`）跑通的对时/传图/切页/LED 时序。

```powershell
.\.venv\Scripts\python -m pytest
```

## 8. 硬件验证（已实测）

用仓库里的 `tools/hardware_smoke.py`（不依赖 Home Assistant，直接用 bleak 跑本集成的
`protocol.py` / `client.py` / `imaging.py` / `text_render.py`）对一台 **ZKC21B-NAE4、固件 0.1.21**
实测通过：

| 项目 | 实测结果 |
|---|---|
| 广播识别 | `OD-21BNE4-XXXXXX` + service UUID `00002446-…` + MSD company `9286` |
| 读版本 | `0.1.21` sha `06b9f161d965` |
| 读 MSD / IDENT | `122×250`、panel_ic `0x0407`（JD79661 四色） |
| 对时 | `0x00A0` ACK，日历页显示正确日期 |
| 切日历 / 首页 / 图片 | `0x00A2` `1` / `3` / `0` 均 ACK 并上屏 |
| LED | `0x0073` 常亮、`0x0075` 停止；刷新期间会 NACK（见下） |
| 传图 | 7625 B / 39 块（200 B/块）逐块 ACK，`0x0072` ACK，约 20 s 后 `0x0073` 刷新成功 |
| 显示文字 | 「特价 / 9.9 元」40 px 粗体渲染成 7625 B 帧上传成功，排版与预览一致 |

```powershell
.\.venv\Scripts\python -m pip install bleak pillow
.\.venv\Scripts\python tools\hardware_smoke.py --name OD-21            # 读+对时+切页+LED
.\.venv\Scripts\python tools\hardware_smoke.py --name OD-21 --pattern  # 再传一张四色测试卡
```

实测还复现了固件的一个行为：**刷屏期间 `0x0073` 会被 NACK**（`protocol.c` 里
`od_panel_busy()` 的判断）。集成把这种 NACK 翻译成 `led_busy` 错误，提示「屏幕刷新期间
不能改变 LED」；等 15–30 s 刷完即可。

> 注：Windows 上连续快速重连时，偶发 `start_notify` 被 WinRT 中止（`E_ABORT`）。
> `ble.py` 对「连接+订阅」整体重试一次；扫描本身也可能漏掉某台价签（信号弱时），
> Home Assistant 侧用的是缓存的广播信息，不会每次都扫描。

## 9. 排错

| 现象 | 处理 |
|---|---|
| 自动发现没有出现 | 价签要在蓝牙适配器/代理范围内；也可手动加地址。2.13" 名称形如 `OD-21BNE4-D5D040` |
| 添加后立刻 `ConfigEntryNotReady` | 价签正忙或在刷新；HA 会自动重试 |
| `panel_busy` | 屏幕正在刷新（约 15–30 s），稍后重试 |
| `led_busy` | 同上：固件在刷新期间会拒绝 LED 指令 |
| 日历页时间是 1970 | 没对时成功（或价签掉电后没重新对时），按一下「校准时间」 |
| 传图很慢 | 全帧刷新本来就 15–30 s；连续传图不会再有额外的旧图刷新（见 §6） |
| 文字报 `font_required` / `text_not_rendered` | 调用 `opendisplay_zk.list_fonts`（带 `text`）看 `existing_dirs` / `fonts` / `draws_text`，再按 §10.6 放字体 |

## 10. 传图速查

三种入口，效果完全一样，都是调用 `opendisplay_zk.upload_image`。

### 10.1 界面里点（最省事）

1. **开发者工具 → 动作**（旧版叫“服务”）。
2. 搜索 `opendisplay_zk`，选 **OpenDisplay ZK: Upload image**。
3. **目标**：选你的价签设备（例如 `OD-21BNE4-D5D040`）。
4. **Image**：点开媒体选择器 → 可以
   - 「上传」直接传一张本地图片（jpg/png/heic…），
   - 或从「我的媒体 / 本地媒体」里选，
   - 或选一个 `camera.*` / `image.*` 实体抓当前一帧。
5. 其它保持默认（`fit: contain`、`dither: floyd-steinberg`、`switch_page: true`），
   点 **执行动作**。
6. 等 20–60 秒（对话框会一直转圈，**别关**）：传完自动整屏刷新，服务返回时屏幕已经换好。
   刷新完成后可看 `image.<设备>_当前画面` 确认内容与方向。

### 10.2 脚本 / 自动化

```yaml
# A. 媒体库里的固定文件
action: opendisplay_zk.upload_image
target:
  device_id: 0f1e2d3c4b5a...
data:
  image:
    media_content_id: media-source://media_source/local/shop-price.png
    media_content_type: image/png
  fit: contain
```

```yaml
# B. 摄像头抓一帧（例如门铃、天气卡片）
action: opendisplay_zk.upload_image
target:
  device_id: 0f1e2d3c4b5a...
data:
  image:
    media_content_id: media-source://camera/camera.front_door
    media_content_type: image/jpeg
```

```yaml
# C. 直接给 URL（放 /config/www/ 下的文件走 /local/，无需登录）
action: opendisplay_zk.upload_image
target:
  device_id: 0f1e2d3c4b5a...
data:
  image: http://homeassistant.local:8123/local/price.png
  fit: cover
  dither: ordered
```

```yaml
# D. 每 30 分钟把某个传感器的数值画成图？建议先在 HA 里生成图片文件/实体，
#    再用 A/B/C 的方式引用（本集成只负责“把图送到价签”，不做排版）。
```

### 10.3 仪表盘放一个按钮

```yaml
type: button
name: 刷新价签图片
icon: mdi:image-sync
tap_action:
  action: perform-action          # HA 2024.8+；旧版写 action: call-service
  perform_action: opendisplay_zk.upload_image
  target:
    device_id: 0f1e2d3c4b5a...
  data:
    image:
      media_content_id: media-source://media_source/local/shop-price.png
      media_content_type: image/png
```

也可以用 `script` 包一层，再在仪表盘里用 `script.turn_on` 调用。

### 10.4 图片参数怎么选

| 参数 | 取值 | 说明 |
|---|---|---|
| `fit` | `contain` / `cover` / `stretch` | 保持比例留白 / 填满裁切 / 拉伸变形 |
| `rotation` | `0` / `90` / `180` / `270` | 顺时针旋转后再缩放 |
| `dither` | `none` / `ordered` / `floyd-steinberg` / `burkes` / `atkinson` / `stucki` | 只有 4 种颜色时如何近似灰度/渐变；照片用 `floyd-steinberg`，色块/文字用 `none` 更锐 |
| `invert` | `true` / `false` | 反色（深色底图变浅） |
| `switch_page` | `true`（默认） | 传图后把页面模式置回图片，避免午夜日历把图盖掉（不会先刷旧图） |

原始尺寸不必精确：2.13" 目标 122×250、4.2" 400×300，其它尺寸会自动缩放。四色是
**黑/白/黄/红**，其它颜色会被量化到最接近的一种。

### 10.5 注意

- 服务调用期间价签在传图/刷屏，**不要同时发** `set_page`、LED 等指令（会得到
  `panel_busy` / `led_busy`）。
- 2.13" 如果之前停在日历页，传图会先刷一次 flash 里的旧图（约 20 s）再传新图；
  4.2" 没有图片存储，掉电后画面不会保留，需要重新传。
- 一次只能连一台价签；多台请逐台调用（可以放进同一个 `script` 顺序执行）。

### 10.6 显示文字（`upload_text`）

对应 toolbox `tag.html` 的「文字」卡片：支持换行、自动换行、字号自适应、粗体、
四色、左/中/右对齐、横排/竖排。

**界面**：开发者工具 → 动作 → **OpenDisplay ZK: Upload text** → 选设备 → 填 `text`
（可多行）→ 需要时调 `font_size` / `ink` / `align` / `orientation` → 执行。

**YAML：**

```yaml
# 价格牌：两行，粗体，居中
action: opendisplay_zk.upload_text
target:
  device_id: 0f1e2d3c4b5a...
data:
  text: |-
    特价
    9.9 元
  font_size: 40
  bold: true
```

```yaml
# 红字、左对齐、两行
action: opendisplay_zk.upload_text
target:
  device_id: 0f1e2d3c4b5a...
data:
  text: |-
    新鲜鸡蛋 30 枚
    ¥ 19.90
  ink: red
  align: left
  font_size: 28
```

```yaml
# 白字黑底（电子价签反白效果）
action: opendisplay_zk.upload_text
target:
  device_id: 0f1e2d3c4b5a...
data:
  text: 限时抢购
  ink: white        # background 默认 auto → 自动黑底
  bold: true
  font_size: 56
```

```yaml
# 竖排（相对屏幕横放时旋转 90°，等同 toolbox 的“竖排”）
action: opendisplay_zk.upload_text
target:
  device_id: 0f1e2d3c4b5a...
data:
  text: |-
    速冻水饺
    第 2 件半价
  orientation: portrait
  font_size: 32
```

参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `text` | 必填 | 多行文本，`\n` 换行 |
| `font` | 自动 | `.ttf/.ttc/.otf` 路径；中文必须用带中文字形的字体 |
| `font_size` | `28` | 起始字号（8–160），放不下会逐像素缩小到最小 8 |
| `bold` | `false` | 用描边模拟粗体 |
| `ink` | `black` | `black` / `white` / `red` / `yellow` |
| `background` | `auto` | `auto`（白字→黑底）/ `white` / `black` |
| `align` | `center` | 水平对齐 |
| `valign` | `middle` | 垂直对齐 |
| `orientation` | `landscape` | `landscape` 屏幕正立；`portrait` 侧向 90° |
| `line_spacing` | `1.25` | 行高倍数（0.8–3.0） |
| `switch_page` | `true` | 传图后把页面模式置回图片（避免午夜日历覆盖） |

**中文字体**（最常见的问题）：

1. 把字体文件放到 **`/config/fonts/`**（Docker 里 `/config` 就是映射出来的配置目录，
   放进去就相当于宿主机 `config/fonts/`；例如从 Windows 复制 `msyh.ttc`，或下载
   `NotoSansSC-Regular.otf`）。集成会自动扫描并优先选含 CJK 的字体；
2. 也可以放到**集成自己的 `fonts/` 目录**：`/config/custom_components/opendisplay_zk/fonts/`；
3. 或者在「集成 → 选项 → 文字字体」里填路径；
4. 或者每次调用时传 `font`：
   - 绝对路径：`font: /config/fonts/msyh.ttc`
   - 相对路径：`font: fonts/msyh.ttc`（会依次按 `/config/fonts/...`、
     组件目录、当前目录解析，Docker 里最省事）

字体扫描结果缓存 10 秒，**拷进去 10 秒后重试即可，不用重启 HA**。

**到底找到了哪些字体？** 调用诊断服务（无副作用）：

```yaml
action: opendisplay_zk.list_fonts
data:
  text: 特价 9.9 元
return_response: true
# → {dirs: [...], existing_dirs: [...], fonts: [{path, name, covers_text, draws_text}, ...]}
```

- `existing_dirs` 为空 = 那些目录在容器里都不存在（路径写错 / 没挂载进容器）；
- `fonts: []` 但目录存在 = 目录里没有 `.ttf/.ttc/.otf`，或文件名被当成图标字体过滤了；
- `covers_text: false` = 字体没有这些汉字（中文常见）；
- `covers_text: true, draws_text: false` = 字体能映射但画不出（损坏/变体字体）。

同样的信息也会出现在「下载诊断信息」里（`text_fonts` 字段）。

没有可用中文字体时，`upload_text` 会直接报错并提示放字体，而不是画出一堆方块。
英文/数字不需要额外字体（Pillow 内置可缩放字体）。

**排错：传完是白屏 / 文字没出来**

- 集成现在会**逐个尝试字体直到画出内容**，并把"一个像素都没画出来"的字体（图标字体、
  Material Design Icons / Font Awesome 的 webfont、不含对应字形的字体）跳过；
  全都画不出来时直接报 `text_not_rendered`（而不是上传一张白图）。
- 所以先看服务是否报错：报错就按提示补字体；没报错但仍然白屏，说明**发出去的帧本身
  有内容**——在 HA 里打开 `image.<设备>_当前画面`，它的预览就是刚发出去的那一帧
  （属性里还有 `text_font` / `text_size` 告诉你用了哪个字体、多大字号）。
- 如果预览正常但屏幕白：多半是刷屏被打断或价签掉电——重发一次，并确认调用期间没有
  其它动作（`panel_busy` / `led_busy`）。
- `/config/www` 里常放 Lovelace 用的图标字体，它们不会再被自动选中；`/config/fonts`
  里的普通字体仍会被优先使用。
- 想确认到底用了哪个字体/几行，用带返回值的调用（界面里勾「返回响应」）：

  ```yaml
  action: opendisplay_zk.upload_text
  data: {device_id: ..., text: "hello word", font_size: 42, ink: red}
  return_response: true
  # → {font: "/config/fonts/xxx.ttf" 或 "built-in", font_size: 42, line_count: 2, lines: [...]}
  ```

- `image.<设备>_当前画面` 的属性里也有 `text_font` / `text_size`，一眼就能看出上次
  用的字体和字号。

**方向别选错**：`orientation: landscape`（默认）是「屏幕正立」时的正常文字；
`portrait` 会把文字转 90°（侧向，等同 toolbox 的「竖排」）。如果只想要正常横排文字，
不要传 `portrait`。

**中文字形覆盖**：选中文字体前会检查它是否真的映射了这些汉字（拿私有区码位的
`.notdef` 位图做对比），不含中文字形的字体会被跳过，全部不含时直接报
`font_required`，而不是画出一排方块。

**验证过**：2.13" 实测上传「特价 / 9.9 元」（40 px 粗体）与 4.2" 的红色促销文案，
排版、对齐、四色都正常。
