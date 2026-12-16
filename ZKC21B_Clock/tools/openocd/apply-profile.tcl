if {[catch {
    om26_hold
    set model_words [read_memory 0x004a7000 32 8]
    if {[llength $model_words] != 8 || [lindex $model_words 0] != 0x000006b8 ||
        [lindex $model_words 2] != 0x0f10ff16 || [lindex $model_words 3] != 0x07031415 ||
        [lindex $model_words 5] != 0x32434b5a || [lindex $model_words 6] != 0x4e2d4236 ||
        ([lindex $model_words 7] & 0x00ffffff) != 0x00344541} {
        error "Board profile does not match the ZKC26B-NAE4 target"
    }
    echo "OM26_MATCH ZKC26B-NAE4"
    if {![info exists om26_uart]} {set om26_uart keep}
    echo "OM26_PROFILE_APPLIED [om26_profile_apply $om26_uart]"
    set began [clock milliseconds]
    set wdt_first [expr {[om26_profile_read 0x400e0094] >> 12}]
    foreach delay_ms {150 1500 5000 17000} {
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
