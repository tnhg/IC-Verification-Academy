# ============================================================================
#  run.do -- ModelSim / Questa compile + simulate script
#
#  Run from this directory:
#      vsim -c -do run.do          (batch, prints the pass/fail summary)
#      vsim -do run.do             (GUI, opens waves and stops at the end)
# ============================================================================

if {[file isdirectory work]} {
    catch {vdel -all}
}
vlib work
vmap work work

# --- RTL: plain Verilog-2001 ------------------------------------------------
vlog -work work ../rtl/cache_controller.v

# --- Verification: SystemVerilog -------------------------------------------
vlog -work work -sv ../tb/main_memory.sv
vlog -work work -sv ../tb/tb_cache_controller.sv

# -voptargs=+acc keeps hierarchical names visible so the scoreboard can peek
# at u_mem.mem and the waveform shows internal signals.
vsim -voptargs=+acc work.tb_cache_controller

if {![batch_mode]} {
    add wave -divider {CPU side}
    add wave -radix hex  /tb_cache_controller/clk
    add wave -radix hex  /tb_cache_controller/rst_n
    add wave -radix hex  /tb_cache_controller/cpu_req
    add wave -radix hex  /tb_cache_controller/cpu_we
    add wave -radix hex  /tb_cache_controller/cpu_addr
    add wave -radix hex  /tb_cache_controller/cpu_wdata
    add wave -radix hex  /tb_cache_controller/cpu_be
    add wave -radix hex  /tb_cache_controller/cpu_rdata
    add wave -radix hex  /tb_cache_controller/cpu_ready

    add wave -divider {Controller internals}
    add wave -radix unsigned /tb_cache_controller/dut/state
    add wave -radix hex      /tb_cache_controller/dut/req_tag
    add wave -radix unsigned /tb_cache_controller/dut/req_index
    add wave -radix unsigned /tb_cache_controller/dut/req_woff
    add wave -radix binary   /tb_cache_controller/dut/way_hit
    add wave -radix hex      /tb_cache_controller/dut/hit
    add wave -radix unsigned /tb_cache_controller/dut/hit_way
    add wave -radix unsigned /tb_cache_controller/dut/burst_cnt

    add wave -divider {Replacement}
    add wave -radix binary   /tb_cache_controller/dut/plru_cur
    add wave -radix unsigned /tb_cache_controller/dut/plru_way
    add wave -radix hex      /tb_cache_controller/dut/have_invalid
    add wave -radix unsigned /tb_cache_controller/dut/victim_way
    add wave -radix hex      /tb_cache_controller/dut/victim_tag
    add wave -radix hex      /tb_cache_controller/dut/victim_dirty

    add wave -divider {Memory side}
    add wave -radix hex /tb_cache_controller/mem_req
    add wave -radix hex /tb_cache_controller/mem_we
    add wave -radix hex /tb_cache_controller/mem_addr
    add wave -radix hex /tb_cache_controller/mem_wdata
    add wave -radix hex /tb_cache_controller/mem_rdata
    add wave -radix hex /tb_cache_controller/mem_ack

    add wave -divider {Stats}
    add wave -radix unsigned /tb_cache_controller/stat_hits
    add wave -radix unsigned /tb_cache_controller/stat_misses
    add wave -radix unsigned /tb_cache_controller/stat_writebacks

    configure wave -timelineunits ns
}

run -all

if {![batch_mode]} {
    wave zoom range 0ns 3000ns
} else {
    quit -f
}
