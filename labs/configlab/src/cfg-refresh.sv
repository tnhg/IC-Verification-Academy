// Handover happens only after the first transfer has ended.
class cfg_refresh_test extends bench_test;
  `uvm_component_utils(cfg_refresh_test)
  function new(string name, uvm_component parent);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    put_lane("drv0", p0);
  endfunction

  task run_phase(uvm_phase phase);
    phase.raise_objection(this);
    if (!drv0.read_lane())
      `uvm_fatal("LOOKUP", "no initial route")
    #1ns; drv0.send(8'ha5);
    fork
      begin
        $display("CFG_WAIT ns=%0d who=%s stage=armed cached=%0d",
                 $time, drv0.get_full_name(), drv0.vif.lane);
        lane_db::wait_modified(drv0, "", "vif");
        $display("CFG_WAIT ns=%0d who=%s stage=wake cached=%0d",
                 $time, drv0.get_full_name(), drv0.vif.lane);
        if (!fault) begin
          if (!drv0.read_lane())
            `uvm_fatal("LOOKUP", "no route after update")
        end
        #1ns; drv0.send(8'h3c);
      end
      begin
        #2ns;
        put_lane("drv0", p1);
      end
    join
    check_pins(1, 1, 8'ha5, 8'h3c);
    phase.drop_objection(this);
  endtask
endclass
