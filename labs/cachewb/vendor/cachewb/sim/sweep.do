# ============================================================================
#  sweep.do -- run the same testbench across associativities
#
#  Total capacity is held constant at 4 KB (256 lines), so only the
#  organization changes:
#      1-way  = 256 sets     2-way = 128 sets
#      4-way  =  64 sets     8-way =  32 sets
#
#  The random phase issues an identical address sequence in every config,
#  which makes its hit rate an apples-to-apples associativity comparison.
#
#  Run from this directory:
#      vsim -c -do sweep.do
# ============================================================================

if {[file isdirectory work]} {
    catch {vdel -all}
}
vlib work
vmap work work

vlog -work work ../rtl/cache_controller.v
vlog -work work -sv ../tb/main_memory.sv
vlog -work work -sv ../tb/tb_cache_controller.sv

foreach ways {1 2 4 8} {
    # -onfinish stop keeps $finish from tearing down the whole simulator,
    # so the loop can continue to the next configuration.
    vsim -c -onfinish stop -voptargs=+acc -gNUM_WAYS=$ways work.tb_cache_controller
    run -all
    quit -sim
}

quit -f
