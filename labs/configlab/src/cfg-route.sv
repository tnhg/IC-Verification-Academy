// The test writes two destinations at the same build-time precedence.
class cfg_route_test extends bench_test;
  `uvm_component_utils(cfg_route_test)
  function new(string name, uvm_component parent);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    put_lane("drv0", p0);
    if (fault) put_lane("*", p1);
    else       put_lane("drv1", p1);
  endfunction

  task run_phase(uvm_phase phase);
    phase.raise_objection(this);
    if (!drv0.read_lane() || !drv1.read_lane())
      `uvm_fatal("LOOKUP", "both drivers require an interface")
    // Separate slots avoid electrical contention even if both drivers select p1.
    #1ns; drv0.send(8'ha5);
    #1ns; drv1.send(8'h3c);
    check_pins(1, 1, 8'ha5, 8'h3c);
    phase.drop_objection(this);
  endtask
endclass
