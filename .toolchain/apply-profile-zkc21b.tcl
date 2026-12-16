# Test-only profile application for a ZKC21B-NAE4 board (OM6626B).
# Same as tools/openocd/apply-profile.tcl, but WITHOUT the ZKC26B-NAE4 model check.
if {[catch {
    om26_hold
    echo "OM26_MATCH ZKC21B-NAE4 (model check disabled for test build)"
    if {![info exists om26_uart]} {set om26_uart keep}
    echo "OM26_PROFILE_APPLIED [om26_profile_apply $om26_uart]"
    set began [clock milliseconds]
    set wdt_first [expr {[om26_profile_read 0x400e0094] >> 12}]
    foreach delay_ms {150 1500 5000} {
        set remaining [expr {$delay_ms - ([clock milliseconds] - $began)}]
        if {$remaining > 0} {sleep $remaining}
        om26_profile_require_halt
        set wdt [expr {[om26_profile_read 0x400e0094] >> 12}]
        if {$wdt != $wdt_first || [om26_profile_read_wdt_key] != 0x6666} {
            error "Watchdog pause did not persist"
        }
    }
    echo "OM26_READY [om26_profile_status]"
} reason]} {
    echo "OM26_NOT_READY $reason"
    if {[info exists om26_profile_saved] && [catch {om26_profile_rollback} rollback_error]} {
        echo "OM26_ROLLBACK_FAILED $rollback_error"
    }
    shutdown error
}
