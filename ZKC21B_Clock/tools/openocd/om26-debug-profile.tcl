# Source in an active OM6626B OpenOCD session. Sourcing does not write the target.

proc om26_profile_read {address} {
    return [lindex [read_memory $address 32 1] 0]
}

proc om26_profile_require_halt {} {
    set cpuid [om26_profile_read 0xe000ed00]
    if {$cpuid != 0x410fc241} {error "Unexpected Cortex-M4 CPUID"}
    set dhcsr [om26_profile_read 0xe000edf0]
    if {($dhcsr & 0x00020000) == 0} {error "Halt the OM6626B before changing the profile"}
}

proc om26_profile_read_wdt_key {} {
    set value [om26_profile_read 0x400e00e8]
    # This OM6626B returned the 16-bit pause key in both halfwords.
    if {$value == 0x66666666} {return 0x6666}
    return [expr {$value & 0x000fffff}]
}

proc om26_profile_saved_wdt_mode {} {
    set key [om26_profile_read_wdt_key]
    if {$key == 0 || $key == 0x6666} {return $key}

    # A running application can leave a noncanonical value in the key mirror.
    # Restore the operating mode, not a previous key with a side effect.
    set before [expr {[om26_profile_read 0x400e0094] >> 12}]
    sleep 25
    set after [expr {[om26_profile_read 0x400e0094] >> 12}]
    if {$after < $before} {return 0}
    error [format "Cannot determine watchdog mode: key=0x%05x counter=%d->%d" $key $before $after]
}

proc om26_profile_wdt_key {key} {
    for {set attempt 0} {$attempt < 50} {incr attempt} {
        if {([om26_profile_read 0x400e0094] & 1) == 0} {
            write_memory 0x400e00e8 32 [list $key]
            for {set settle 0} {$settle < 50} {incr settle} {
                if {([om26_profile_read 0x400e0094] & 1) == 0 &&
                        [om26_profile_read_wdt_key] == $key} {return}
                sleep 2
            }
            error "Watchdog key readback did not match"
        }
        sleep 2
    }
    error "Watchdog key register stayed busy"
}

proc om26_profile_uart_mux {fields} {
    set mask 0x003f3f00
    set original [om26_profile_read 0x40000084]
    set updated [expr {($original & ~$mask) | $fields}]
    if {$original != $updated} {write_memory 0x40000084 32 [list $updated]}
    if {([om26_profile_read 0x40000084] & $mask) != $fields} {
        error "GPIO5/6 UART mux readback did not match"
    }
}

proc om26_profile_status {} {
    set swd [om26_profile_read 0x40000080]
    set uart [om26_profile_read 0x40000084]
    set wdt [om26_profile_read 0x400e0094]
    return [format "dhcsr=0x%08x gpio0=%d gpio1=%d gpio5=%d gpio6=%d wdt_key=0x%05x remaining=%d" \
        [om26_profile_read 0xe000edf0] [expr {$swd & 0x3f}] [expr {($swd >> 8) & 0x3f}] \
        [expr {($uart >> 8) & 0x3f}] [expr {($uart >> 16) & 0x3f}] \
        [om26_profile_read_wdt_key] [expr {$wdt >> 12}]]
}

proc om26_profile_rollback {} {
    global om26_profile_saved
    if {![info exists om26_profile_saved]} {error "No profile baseline in this OpenOCD session"}
    om26_profile_require_halt
    lassign $om26_profile_saved saved_uart saved_wdt restore_uart restore_wdt
    if {$restore_uart} {om26_profile_uart_mux $saved_uart}
    if {$restore_wdt} {om26_profile_wdt_key $saved_wdt}
    unset om26_profile_saved
    return [om26_profile_status]
}

proc om26_profile_apply {{uart keep}} {
    global om26_profile_saved
    if {[info exists om26_profile_saved]} {error "Roll back the existing profile before applying another"}
    om26_profile_require_halt
    if {([om26_profile_read 0x40000080] & 0x00003f3f) != 0} {
        error "GPIO0/1 are not both in SWD mode"
    }
    set saved_uart [expr {[om26_profile_read 0x40000084] & 0x003f3f00}]
    switch -- $uart {
        keep {set desired_uart $saved_uart}
        uart0 {set desired_uart 0x00050400}
        uart1 {set desired_uart 0x000f1000}
        default {error "UART profile must be keep, uart0 or uart1"}
    }
    set saved_wdt [om26_profile_saved_wdt_mode]
    set restore_uart [expr {$saved_uart != $desired_uart}]
    set restore_wdt [expr {$saved_wdt != 0x6666}]
    set om26_profile_saved [list $saved_uart $saved_wdt $restore_uart $restore_wdt]
    if {[catch {
        if {$restore_wdt} {om26_profile_wdt_key 0x6666}
        if {$restore_uart} {om26_profile_uart_mux $desired_uart}
        set status [om26_profile_status]
    } reason]} {
        if {[catch {om26_profile_rollback} rollback_error]} {
            error "$reason. Rollback failed: $rollback_error"
        }
        error $reason
    }
    return $status
}
