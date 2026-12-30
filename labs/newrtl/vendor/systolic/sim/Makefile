RTL := $(wildcard ../rtl/*.v)

.PHONY: unit sim clean

# Verilog-only unit + integration tests (fast, no Python toolchain needed)
unit: sim

sim:
	cd .. && iverilog -o sim/tb_pe.vvp rtl/pe.v tb/tb_pe.v && vvp sim/tb_pe.vvp
	cd .. && iverilog -o sim/tb_pe_array.vvp rtl/pe.v rtl/pe_array.v tb/tb_pe_array.v && vvp sim/tb_pe_array.vvp
	cd .. && iverilog -o sim/tb_systolic_array.vvp $(RTL:../%=%) tb/tb_systolic_array.v && vvp sim/tb_systolic_array.vvp

clean:
	rm -f *.vvp
