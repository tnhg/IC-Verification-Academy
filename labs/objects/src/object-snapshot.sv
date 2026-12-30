`timescale 1ns/1ps
module experiment;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  // Header owns the inherited field. A subclass must chain to super.
  class header extends uvm_object;
    bit [3:0] tag;
    function new(string name="header");
      super.new(name);
    endfunction
    virtual function void do_copy(uvm_object rhs);
      header other;
      if (rhs == null || !$cast(other, rhs)) `uvm_fatal("COPY_TYPE", "expected header")
      super.do_copy(rhs);
      tag = other.tag;
    endfunction
    virtual function bit do_compare(uvm_object rhs, uvm_comparer comparer);
      header other;
      bit ok;
      if (rhs == null || !$cast(other, rhs)) return 0;
      ok = super.do_compare(rhs, comparer);
      ok &= comparer.compare_field_int("tag", tag, other.tag, 4, UVM_HEX);
      return ok;
    endfunction
  endclass

  class byte_cell extends uvm_object;
    bit [7:0] data;
    function new(string name="payload");
      super.new(name);
    endfunction
    virtual function void do_copy(uvm_object rhs);
      byte_cell other;
      if (rhs == null || !$cast(other, rhs)) `uvm_fatal("COPY_TYPE", "expected byte_cell")
      super.do_copy(rhs);
      data = other.data;
    endfunction
  endclass

  class frame extends header;
    `uvm_object_utils(frame)
    bit [7:0] addr;
    byte_cell payload;
    function new(string name="frame");
      super.new(name);
      payload = new();
    endfunction

    virtual function void do_copy(uvm_object rhs);
      frame other;
      byte_cell fresh;
      if (rhs == null || !$cast(other, rhs)) `uvm_fatal("COPY_TYPE", "expected frame")
      super.do_copy(rhs);
      addr = other.addr;
      if (other.payload == null) `uvm_fatal("PAYLOAD", "payload required")
      if ($test$plusargs("FAULT")) begin
        payload = other.payload;             // Broken: share a mutable child.
      end else begin
        fresh = new();
        fresh.copy(other.payload);
        payload = fresh;
      end
    endfunction

    virtual function bit do_compare(uvm_object rhs, uvm_comparer comparer);
      frame other;
      bit ok;
      if (rhs == null || !$cast(other, rhs)) return 0;
      if (payload == null || other.payload == null) return 0;
      ok = super.do_compare(rhs, comparer);
      ok &= comparer.compare_field_int("addr", addr, other.addr, 8, UVM_HEX);
      ok &= comparer.compare_field_int("data", payload.data, other.payload.data, 8, UVM_HEX);
      return ok;
    endfunction
  endclass

  class replacement extends frame;
    `uvm_object_utils(replacement)
    function new(string name="replacement");
      super.new(name);
    endfunction
  endclass

  class history extends uvm_subscriber #(frame);
    frame raw[$], snapshots[$];
    function new(string name, uvm_component parent);
      super.new(name, parent);
    endfunction
    virtual function void write(frame t);
      frame snap;
      uvm_object obj;
      raw.push_back(t);                      // Deliberate alias for comparison.
      obj = t.clone();
      if (obj == null || !$cast(snap, obj)) `uvm_fatal("CLONE_TYPE", "expected frame")
      snapshots.push_back(snap);
      $display("WRITE ns=%0d tag=%0d addr=%02h data=%02h", $time, t.tag, t.addr, t.payload.data);
    endfunction
  endclass

  class snapshot_test extends uvm_test;
    `uvm_component_utils(snapshot_test)
    uvm_analysis_port #(frame) ap;
    history sink;
    function new(string name, uvm_component parent);
      super.new(name, parent);
      ap = new("ap", this);
      sink = new("sink", this);
    endfunction
    function void connect_phase(uvm_phase phase);
      super.connect_phase(phase);
      ap.connect(sink.analysis_export);
    endfunction

    task run_phase(uvm_phase phase);
      frame src, saved, selected, wrong, first, second;
      uvm_comparer cmp;
      bit equal, same_after_edit;
      int changed;
      phase.raise_objection(this);
      src = new("monitor");
      src.tag = 1; src.addr = 'h10; src.payload.data = 'h11;
      saved = new("archive");
      saved.copy(src);
      cmp = new();
      cmp.show_max = 1;
      equal = saved.compare(src, cmp);
      $display("COPY src=%s dst=%s tag=%0d addr=%02h data=%02h equal=%0d",
               src.get_name(), saved.get_name(), saved.tag, saved.addr, saved.payload.data, equal);
      if (!equal || saved == src || saved.tag != 1 || saved.addr != 'h10 || saved.payload.data != 'h11)
        `uvm_fatal("COPY", "initial values or outer identity")

      frame::type_id::set_type_override(replacement::get_type());
      selected = frame::type_id::create("factory");
      ap.write(src);
      first = sink.snapshots[0];
      $display("CREATE factory=%s clone=%s name=%s same_outer=%0d same_child=%0d",
               selected.get_type_name(), first.get_type_name(), first.get_name(),
               first == src, first.payload == src.payload);
      if (selected.get_type_name() != "replacement" || first.get_type_name() != "frame" ||
          first.get_name() != "monitor" || first == src)
        `uvm_fatal("CREATE", "unexpected instance creation")

      #1ns;
      src.payload.data = 'h22;                // Change only the nested field.
      same_after_edit = saved.compare(src, cmp);
      changed = cmp.result;
      $display("EDIT ns=%0d archived=%02h current=%02h equal=%0d differences=%0d",
               $time, saved.payload.data, src.payload.data, same_after_edit, changed);
      src.tag = 2; src.addr = 'h20;
      ap.write(src);
      if (sink.raw.size() != 2 || sink.snapshots.size() != 2)
        `uvm_fatal("DELIVERY", "expected two writes")
      second = sink.snapshots[1];
      $display("HISTORY raw_same=%0d raw=%02h/%02h clone_same=%0d snapshots=%02h/%02h",
               sink.raw[0] == sink.raw[1], sink.raw[0].payload.data, sink.raw[1].payload.data,
               first == second, first.payload.data, second.payload.data);

      #1ns;
      wrong = new("wrong");
      wrong.tag = src.tag; wrong.addr = 'h10; wrong.payload.data = 'ha2;
      equal = src.compare(wrong, cmp);
      $display("POLICY limit=%0d equal=%0d differences=%0d", cmp.show_max, equal, cmp.result);
      if (equal || cmp.result != 2) `uvm_fatal("POLICY", "addr and data must both differ")
      equal = src.compare(second, cmp);
      $display("RECHECK equal=%0d differences=%0d", equal, cmp.result);
      if (!equal || cmp.result != 0 || first == second || first.tag != 1 || first.addr != 'h10)
        `uvm_fatal("RECHECK", "unexpected frame contents")

      $display("RESULT archived=%02h first=%02h second=%02h end_ns=%0d",
               saved.payload.data, first.payload.data, second.payload.data, $time);
      if (first.payload.data != 'h11 || saved.payload.data != 'h11 || second.payload.data != 'h22 ||
          same_after_edit || changed != 1 || first.payload == second.payload)
        `uvm_error("SNAPSHOT", "a later edit changed the first snapshot")
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("snapshot_test");
  initial #100ns $fatal(1, "WATCHDOG object test did not finish");
endmodule
