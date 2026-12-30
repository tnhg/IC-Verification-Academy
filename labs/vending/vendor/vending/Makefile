#===============================================================================
# Smart Vending Machine Controller - build & simulation Makefile
#
# Targets:
#   make sim     compile and run the full testbench
#   make lint    compile sources with all warnings enabled (no run)
#   make wave    run the simulation and open the waveform in GTKWave
#   make clean   remove all generated artifacts
#
# Requirements: Icarus Verilog (iverilog/vvp), optional GTKWave.
# On Windows use mingw32-make.
#===============================================================================

IVERILOG ?= iverilog
VVP      ?= vvp
GTKWAVE  ?= gtkwave

SRC := src/vending_machine_top.v \
       src/main_controller.v \
       src/change_calculator.v \
       src/bcd_converter.v \
       src/debouncer.v \
       src/price_rom.v \
       src/stock_ram.v

TB    := sim/tb_vending_machine.v
OUT   := sim/tb.out
WAVE  := sim/tb_vending_machine.vcd

ifeq ($(OS),Windows_NT)
  RM      = del /Q /F
  winpath = $(subst /,\,$1)
else
  RM      = rm -f
  winpath = $1
endif

.PHONY: all sim lint wave clean

all: sim

sim: $(OUT)
	cd sim && $(VVP) tb.out

$(OUT): $(SRC) $(TB)
	$(IVERILOG) -g2012 -Wall -o $(OUT) $(SRC) $(TB)

lint:
	$(IVERILOG) -g2012 -Wall -o $(OUT) $(SRC) $(TB)

wave: $(WAVE)
	$(GTKWAVE) $(WAVE)

$(WAVE): $(OUT)
	cd sim && $(VVP) tb.out

clean:
	$(RM) $(call winpath,$(OUT)) $(call winpath,$(WAVE))
