import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/protocol.c")
t=p.read_text(encoding="utf-8")
old='''    .power = {
        .power_mode = OD_POWER_MODE_BATTERY,
        .battery_sense_pin = OD_PIN_UNUSED,
        .battery_sense_enable_pin = OD_PIN_UNUSED,
    },'''
new='''    .power = {
        .power_mode = OD_POWER_MODE_BATTERY,
        .battery_capacity_mah = {220, 0, 0},          /* CR2032 典型容量 */
        .battery_sense_pin = OD_PIN_UNUSED,
        .battery_sense_enable_pin = OD_PIN_UNUSED,
        .capacity_estimator = OD_CAPACITY_EST_LITHIUM_PRIMARY,  /* 锂锰纽扣电池曲线 */
    },'''
assert old in t
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")
print("capacity estimator set")
