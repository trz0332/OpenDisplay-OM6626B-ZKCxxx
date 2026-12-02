# Run after init with openocd_om6626_attach_stlink.cfg.
proc om26_hold {} {
    poll off
    halt 500
    set cpuid [lindex [read_memory 0xe000ed00 32 1] 0]
    if {$cpuid != 0x410fc241} {
        error [format "Unexpected CPUID 0x%08x" $cpuid]
    }
    set dhcsr [lindex [read_memory 0xe000edf0 32 1] 0]
    if {($dhcsr & 0x00020000) == 0} {
        error [format "Core is not halted (DHCSR 0x%08x)" $dhcsr]
    }
    echo [format "OM26_HALTED CPUID=0x%08x DHCSR=0x%08x" $cpuid $dhcsr]
}

