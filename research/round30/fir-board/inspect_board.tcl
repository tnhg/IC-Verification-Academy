# Second independent run. Set a thread cap before sourcing the original build.
set_param general.maxThreads 2
puts "THREADS [get_param general.maxThreads]"
source fpga/basys3/build.tcl
# No directives are changed and no design edits are performed. Capture after write_bitstream.
puts "INSPECTION_BEGIN"
set dest build/basys3
set rule [get_drc_checks REQP-1839]
puts "RULE_BEFORE $rule [get_property SEVERITY $rule] [get_property MAX_MESSAGES $rule]"
set_property MAX_MESSAGES 1000 $rule
puts "RULE_VERBOSE $rule [get_property SEVERITY $rule] [get_property MAX_MESSAGES $rule]"
report_drc -checks $rule -file $dest/drc_async.rpt
set fp [open $dest/fanout.txt w]
foreach cell [get_cells -hierarchical -filter {ASYNC_REG == TRUE}] {
    foreach pin [get_pins -of_objects $cell -filter {DIRECTION == OUT}] {
        foreach endpoint [lsort [all_fanout -flat -endpoints_only -from $pin]] {
            set sink [get_cells -quiet -of_objects [get_pins -quiet $endpoint]]
            if {[llength $sink]} {
                puts $fp "FANOUT $pin $endpoint [get_property REF_NAME $sink]"
            }
        }
    }
}
close $fp
report_route_status -file $dest/routes.rpt
report_timing_summary -delay_type min_max -report_unconstrained -check_timing_verbose -max_paths 4 -file $dest/coverage.rpt
report_exceptions -file $dest/exceptions.rpt
report_io -file $dest/io.rpt
report_clocks -file $dest/clocks.rpt
set fp [open $dest/board.txt w]
puts $fp "PART [get_property PART [current_design]]"
foreach prop {CONFIG_VOLTAGE CFGBVS BITSTREAM.CONFIG.UNUSEDPIN} {
    puts $fp "CONFIG $prop [get_property $prop [current_design]]"
}
foreach port [lsort [get_ports]] {
    puts $fp "IO $port [get_property DIRECTION [get_ports $port]] [get_property PACKAGE_PIN [get_ports $port]] [get_property IOSTANDARD [get_ports $port]]"
}
foreach clock [get_clocks] {
    puts $fp "CLOCK $clock [get_property PERIOD $clock] [get_property WAVEFORM $clock]"
}
foreach cell [get_cells -hierarchical -filter {ASYNC_REG == TRUE}] {
    puts $fp "ASYNC $cell [get_property REF_NAME $cell] [get_property LOC $cell]"
}
close $fp
set fp [open $dest/bram.txt w]
foreach ram [get_cells -hierarchical -filter {REF_NAME =~ RAMB*}] {
    puts $fp "RAM $ram [get_property REF_NAME $ram] [get_property LOC $ram]"
    foreach prop [lsort [list_property $ram]] {
        if {[regexp {^(INIT[P]?_[A-F0-9][A-F0-9]|READ_WIDTH_[AB]|WRITE_WIDTH_[AB]|RAM_MODE|DO[AB]_REG)$} $prop]} {
            puts $fp "PROP $prop [get_property $prop $ram]"
        }
    }
    foreach pin [get_pins -of_objects $ram] {
        set p [get_property REF_PIN_NAME $pin]
        if {[regexp {^(DO|ADDR|EN|WE|CLK)} $p]} {
            set net [get_nets -quiet -of_objects $pin]
            if {[llength $net]>0} { puts $fp "WIRE $p $net" }
        }
    }
}
close $fp
puts "INSPECTION_DONE"
