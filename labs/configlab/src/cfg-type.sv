// The old interface is a real handle but cannot authorize this transfer.
class cfg_type_test extends bench_test;
  `uvm_component_utils(cfg_type_test)
  function new(string name, uvm_component parent);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    drv0.vif = p0;
    $display("CFG_CACHE ns=%0d who=%s cached=%0d", $time, drv0.get_full_name(), drv0.vif.lane);
    if (fault) begin
      $display("CFG_SET ns=%0d who=%s target=drv0 key=vif kind=int value=1",
               $time, get_full_name());
      uvm_config_db#(int)::set(this, "drv0", "vif", 1);
    end else put_lane("drv0", p1);
  endfunction

  task run_phase(uvm_phase phase);
    bit has_lane, has_int, ok;
    phase.raise_objection(this);
    has_lane = lane_db::exists(drv0, "", "vif");
    has_int = uvm_config_db#(int)::exists(drv0, "", "vif");
    $display("CFG_EXISTS ns=%0d who=%s key=vif lane=%0d int=%0d",
             $time, drv0.get_full_name(), has_lane, has_int);
    ok = drv0.read_lane();
    #1ns;
    if (ok) drv0.send(8'h3c);
    else begin
      $display("CFG_BLOCK ns=%0d who=%s reason=GET_MISS", $time, drv0.get_full_name());
      #9ns;
    end
    check_pins(0, 1, 8'h00, 8'h3c);
    phase.drop_objection(this);
  endtask
endclass
