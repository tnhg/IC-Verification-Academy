#!/bin/bash
# Bug-injection check: break the RTL one way at a time and confirm the testbench fails.
# Usage: bash scripts/break_apb.sh [directed|random]
#   directed (default): the directed testbench must fail for every bug
#   random            : the random regression (40 seeds) must fail for every bug
cd "$(dirname "$0")/.." || exit 1
mode=${1:-directed}
mkdir -p sim
caught=0
total=0
survived=""

mutate() {
  local name=$1 file=$2 expr=$3
  total=$((total + 1))
  rm -rf sim/mut && mkdir -p sim/mut
  cp rtl/*.sv sim/mut/
  sed -i "$expr" "sim/mut/$file"
  if cmp -s "rtl/$file" "sim/mut/$file"; then
    echo "ERROR: edit for $name changed nothing"
    exit 2
  fi
  local detected=0
  if [ "$mode" = "random" ]; then
    if ! python3 scripts/run_random.py --seeds 40 --rtl-dir sim/mut --stop-on-fail --quiet > sim/mut/out.txt 2>&1; then
      detected=1
    fi
  else
    iverilog -g2012 -o sim/mut/t.vvp sim/mut/*.sv tb/apb_tb.sv 2>/dev/null
    timeout 120 vvp sim/mut/t.vvp > sim/mut/out.txt 2>&1
    if ! grep -q "ALL TESTS PASSED" sim/mut/out.txt; then
      detected=1
    fi
  fi
  if [ "$detected" -eq 1 ]; then
    echo "caught:   $name"
    caught=$((caught + 1))
  else
    echo "SURVIVED: $name"
    survived="$survived $name"
  fi
}

mutate A_latency_is_4_cycles    sram_ctrl.sv "s/cnt == 2'd2/cnt == 2'd3/g"
mutate B_clear_beats_set        apb_regs.sv  "s/if (sram_done)  *done_q <= 1'b1;/if (status_wr \&\& pwdata[1]) done_q <= 1'b0; else if (sram_done) done_q <= 1'b1;/"
mutate C_addr_written_when_busy apb_regs.sv  "s/(widx == A_ADDR)  \&\& !sram_busy/(widx == A_ADDR)/"
mutate D_wdata_written_when_busy apb_regs.sv "s/(widx == A_WDATA) \&\& !sram_busy/(widx == A_WDATA)/"
mutate E_wr_bit_written_when_busy apb_regs.sv "s/if (!sram_busy) wr_q <= pwdata\[2\];/wr_q <= pwdata[2];/"
mutate F_no_err_when_en_off     apb_regs.sv  "s/start_req \&\& (!en_q || sram_busy)/start_req \&\& sram_busy/"
mutate G_no_err_when_busy       apb_regs.sv  "s/start_req \&\& (!en_q || sram_busy)/start_req \&\& !en_q/"
mutate H_start_uses_new_en      apb_regs.sv  "s/assign sram_start = start_req \&\& en_q/assign sram_start = start_req \&\& pwdata[0]/"
mutate I_err_clear_clears_done  apb_regs.sv  "s/else if (status_wr \&\& pwdata\[2\])        err_q  <= 1'b0;/else if (status_wr \&\& pwdata[2])        begin err_q <= 1'b0; done_q <= 1'b0; end/"
mutate J_wrong_id_value         apb_regs.sv  "s/32'hAB1E0001/32'hAB1E0002/"
mutate K_no_pslverr_on_ro_write apb_regs.sv  "s/(!valid_addr || ro_write)/(!valid_addr)/"
mutate L_no_pslverr_on_bad_addr apb_regs.sv  "s/(!valid_addr || ro_write)/(ro_write)/"
mutate M_addr_upper_bit_reads_1 apb_regs.sv  "s/{22'd0, addr_q}/{22'd0, addr_q} | (addr_q[0] ? 32'h400 : 32'h0)/"
mutate N_read_returns_wdata     sram_ctrl.sv "s/if (!wr) rdata <= mem\[addr\];/if (!wr) rdata <= wdata;/"
mutate O_write_to_wrong_word    sram_ctrl.sv "s/mem\[addr\] <= wdata/mem[{addr[9:1],1'b0}] <= wdata/"
mutate Q_done_not_reset         apb_regs.sv  "0,/done_q  <= 1'b0;/s/done_q  <= 1'b0;/done_q  <= done_q;/"
mutate R_busy_bit_stuck_at_0    apb_regs.sv  "s/{29'd0, err_q, done_q, sram_busy}/{29'd0, err_q, done_q, 1'b0}/"
mutate S_rdata_not_reset        sram_ctrl.sv "s/      rdata <= 32'd0;/      rdata <= rdata;/"
mutate T_high_addresses_alias   apb_regs.sv  "s/wire \[5:0\] widx   = paddr\[7:2\];/wire [5:0] widx   = {1'b0, paddr[6:2]};/"
mutate V_err_cannot_clear       apb_regs.sv  "s/else if (status_wr \&\& pwdata\[2\])        err_q  <= 1'b0;//"
mutate W_done_cannot_clear      apb_regs.sv  "s/else if (status_wr \&\& pwdata\[1\])        done_q <= 1'b0;//"
mutate X_read_op_writes_memory  sram_ctrl.sv "s/if (done \&\& wr) mem\[addr\] <= wdata;/if (done) mem[addr] <= wdata;/"

echo "----"
echo "$caught of $total injected bugs detected ($mode testbench)"
if [ "$caught" -ne "$total" ]; then
  echo "SURVIVORS:$survived"
  exit 1
fi
echo "ALL BUGS CAUGHT"
