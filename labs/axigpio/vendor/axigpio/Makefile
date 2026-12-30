RTL_SRCS := rtl/gpio_core.v rtl/timer_core.v rtl/axi4l_gpio_timer.v
TB_SRCS  := tb/axi4l_protocol_checker.sv tb/tb_axi4l_gpio_timer.sv
TOP_RTL  := axi4l_gpio_timer
TOP_TB   := tb_axi4l_gpio_timer
BUILD    := build

.PHONY: all sim wave lint synth clean

all: lint sim synth

$(BUILD):
	mkdir -p $(BUILD)

sim: $(BUILD)
	iverilog -g2012 -Wall -s $(TOP_TB) -o $(BUILD)/sim.vvp $(RTL_SRCS) $(TB_SRCS)
	vvp $(BUILD)/sim.vvp

wave: $(BUILD)
	iverilog -g2012 -Wall -s $(TOP_TB) -o $(BUILD)/sim.vvp $(RTL_SRCS) $(TB_SRCS)
	vvp $(BUILD)/sim.vvp +VCD

lint:
	verilator --lint-only -Wall --top-module $(TOP_RTL) $(RTL_SRCS)
	verilator --lint-only -Wall --top-module $(TOP_RTL) -GADDR_WIDTH=12 -GGPIO_WIDTH=32 $(RTL_SRCS)
	verilator --lint-only -Wall --top-module $(TOP_RTL) -GADDR_WIDTH=8  -GGPIO_WIDTH=8  $(RTL_SRCS)

synth: $(BUILD)
	yosys -p "read_verilog $(RTL_SRCS); hierarchy -check -top $(TOP_RTL); proc; opt; check -assert; stat" > $(BUILD)/yosys_stat.txt
	tail -n 30 $(BUILD)/yosys_stat.txt

clean:
	rm -rf $(BUILD)
