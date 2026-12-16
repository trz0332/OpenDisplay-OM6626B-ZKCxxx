import pathlib
p=pathlib.Path(r"D:/Seafile/OM6626B/ZKC21B_Clock/targets/om6626/src/clock.c")
t=p.read_text(encoding="utf-8")
start=t.index("void clock_poll(uint32_t now)")
end=len(t)
new='''void clock_poll(uint32_t now)
{
    if (od_panel_busy()) return;
    if (refreshing) refreshing = false;
    if (force_refresh || (int32_t)(now - next_refresh) >= 0) {
        force_refresh = false;
        next_refresh = now + 60000u;   /* one full refresh per minute */
        render();
    }
}
'''
t=t[:start]+new
# declarations: replace last_minute with next_refresh
t=t.replace("static uint32_t last_minute = 0xffffffffu;","static uint32_t next_refresh;")
t=t.replace("""void od_refresh_complete(bool success)
{
    (void)success;
    refreshing = false;
    last_minute = now_epoch() / 60u;
}""","""void od_refresh_complete(bool success)
{
    (void)success;
    refreshing = false;
}""")
t=t.replace("""    time_valid = false;
    force_refresh = true;
    last_minute = 0xffffffffu;""","""    time_valid = false;
    force_refresh = true;
    next_refresh = board_now();""")
p.write_text(t,encoding="utf-8")
print("clock_poll rewritten")
