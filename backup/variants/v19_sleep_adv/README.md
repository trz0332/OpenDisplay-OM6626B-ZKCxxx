# V19 — 空闲深睡 + 广播间隔自适应（2026-12-11，已实测）

## 目标

- 不干活时进 **retention deep sleep**（数据手册 ~1.2 µA），靠 BLE 事件 / PMU 定时器唤醒；
- **断开（或开机）后 120 s 内用 0.5 s 快广播**，之后降到 **5 s**；下次断开重新给 120 s 快窗口。

## 实现

### 1. 深睡（`main.c`）

```c
while (1) {
    evt_schedule();
    now = board_now();
    od_panel_poll(now); cal_tick(now); pending = od_ble_poll(now);

    bool busy = od_panel_busy() || pending;      /* 面板 / BLE 有待处理 */
    if (busy) 每 10 ms 一个 evt_timer 节拍（面板状态机是轮询推进的）;
    bool can_sleep = !busy && 开机满 30 s && ble_allows_sleep();
    pm_sleep_prevent/allow(PM_ID_USER0, !can_sleep);
    pm_power_manage();                            /* 允许就深睡，否则只 WFI */
}
```

**关键坑**：BLE 协议栈在 `rom_lib` 里，用的是 ROM 版 `rom_pm_sleep_prevent/allow`，
状态位实测在 `0x20013F28`（`PM_ID_NUM=64` → 2 个字）；本工程链接的 SDK `pm.c` 是另一份
实现、`pm_env` 不共享。主循环直接读 ROM 那两个字（`ble_allows_sleep()`），
BLE 一占用就只 WFI、绝不深睡。

上电后 30 s 内不深睡（`AWAKE_AFTER_BOOT_MS`），方便 SWD 连接/刷机。

### 2. 广播自适应（`ble.c`）

- `ADV_FAST_INTV=800`（0.5 s）/ `ADV_SLOW_INTV=8000`（5 s）/ `ADV_FAST_WINDOW_MS=120000`；
- 开机和每次断开都会重置 `fast_adv_until = now + 120 s` 并回到快广播；
- 窗口到点：`ob_gap_adv_stop(0)` → 下一轮用 5 s 参数重开；
- `volatile uint16_t od_adv_intv` 暴露当前间隔，方便 SWD 查。

## 实测（SWD 读回）

| 检查 | 结果 |
|---|---|
| I-CACHE | `0xE0042000`：`CONFIG=0`、`STATUS.CSTS=1` → 已启用 |
| 120 s 快窗口 | 上电 3 s：`fast_adv_until - awake_until` ≈ 117.5 s（RC32K 偏差 ~2%） |
| 切 5 s 广播 | 125 s 后：`fast_adv_until=0`、`od_adv_intv=0x1F40=8000`、`od_adv_err=0`、`od_adv_tries=2` |
| 深睡 | `od_loops` 5 s 只涨 **5 圈 = 1 次/秒**（面板刷新期间约 100 次/秒，空转几十万次/秒） |
| 时间基准 | 深睡期间 PMU 定时器照走（120 s 窗口准时到点）→ 日历零点调度不受影响 |
| 面板 | 刷新照常完成（`written=8000`，状态回 IDLE） |
| 刷机 | 深睡状态下 SWD 仍能 attach（连续多次首连成功） |

## 补丁：广播 120 s 后消失（2026-12-11）

- ob_gap_adv_stop() 是异步的，原来 stop 后立刻 start 会失败 → 改成 **100 ms 后**再开；
- 新增 OB_GAP_EVT_ADV_STATE_CHANGED 处理：广播一旦被停（超时/意外）且没连着，
  就安排重开，**不会再永久静默**；
- 兜底：非预期停止累计 3 次 → od_sleep_block=1，放弃深睡保证可被发现；
- 诊断量：od_adv_running / od_adv_stops / od_adv_intv / od_sleep_block。

## 待真机验证

- **BLE 连接 + 传图**：本机没有 BLE 适配器，深睡下连接是否稳、上传是否断流要你测。
  出问题先把 `main.c` 里 `can_sleep` 的条件改掉（或把 `AWAKE_AFTER_BOOT_MS` 拉大）再排查。

## 产物

| 变体 | 大小 | SHA-256 |
|---|---|---|
| `i2c0` | 171,544 B | `98935594…96d412` |
| `i2c1`（带 NFC） | 174,936 B | `395d5842…106815` |

