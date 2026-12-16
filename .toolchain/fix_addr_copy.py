import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/OpenDisplay-OM6626B/targets/om6626/src/main.c")
t=p.read_text(encoding="utf-8")
old='''    memcpy(g_bd_addr, address, 6);
    if (!load_address(address) || omble_init(&stack) != OB_ERROR_NO_ERR ||
        !od_ble_init(address)) {
        for (;;) __WFI();
    }'''
new='''    if (!load_address(address)) {
        for (;;) __WFI();
    }
    memcpy(g_bd_addr, address, 6);
    if (omble_init(&stack) != OB_ERROR_NO_ERR || !od_ble_init(address)) {
        for (;;) __WFI();
    }'''
assert old in t
t=t.replace(old,new)
p.write_text(t,encoding="utf-8")
print("address copy after load")
