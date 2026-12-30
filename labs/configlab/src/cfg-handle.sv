// Only the payload comes from the shared object. The route stays on lane 0.
class cfg_handle_test extends bench_test;
  `uvm_component_utils(cfg_handle_test)
  profile owner;

  function new(string name, uvm_component parent);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    put_lane("drv0", p0);
    owner = new(8'h31);
    profile_db::set(this, "drv0", "profile", owner);
    $display("CFG_SET ns=%0d who=%s target=drv0 key=profile kind=object value=%02h",
             $time, get_full_name(), owner.token);
  endfunction

  task run_phase(uvm_phase phase);
    profile cached, fresh;
    bit [7:0] saved;
    phase.raise_objection(this);
    if (!drv0.read_lane() || !profile_db::get(drv0, "", "profile", cached))
      `uvm_fatal("LOOKUP", "initial configuration missing")
    saved = cached.token;
    $display("CFG_GET ns=%0d who=%s key=profile kind=object ok=1 cached=%02h",
             $time, drv0.get_full_name(), saved);
    #1ns;
    if (fault) begin
      owner = new(8'h72);
      profile_db::set(this, "drv0", "profile", owner);
      $display("CFG_SET ns=%0d who=%s target=drv0 key=profile kind=object value=%02h",
               $time, get_full_name(), owner.token);
    end else begin
      owner.token = 8'h72;
      $display("CFG_EDIT ns=%0d who=%s key=profile kind=object value=%02h",
               $time, get_full_name(), owner.token);
    end
    if (!profile_db::get(drv0, "", "profile", fresh))
      `uvm_fatal("LOOKUP", "cannot sample current profile")
    $display("CFG_VIEW ns=%0d saved=%02h cached=%02h fresh=%02h same=%0d",
             $time, saved, cached.token, fresh.token, cached == fresh);
    drv0.send(cached.token);
    check_pins(1, 0, 8'h72, 8'h00);
    phase.drop_objection(this);
  endtask
endclass
