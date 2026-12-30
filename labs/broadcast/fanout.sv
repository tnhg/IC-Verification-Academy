`timescale 1ns/1ps
module fanout;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  // Deliberately only one scalar field, so this copy is complete.
  class packet extends uvm_object;
    bit [7:0] data;
    function new(string name="packet");
      super.new(name);
    endfunction
    virtual function void do_copy(uvm_object rhs);
      packet p;
      if (!$cast(p,rhs)) `uvm_fatal("TYPE","expected packet")
      super.do_copy(rhs);
      data=p.data;
    endfunction
  endclass

  class envelope;
    packet body;
    function new(packet p);
      body=p;
    endfunction
  endclass

  // These module variables only instrument the classroom example.
  // The publisher never reuses or edits a delivered packet.
  packet published;
  int number, calls;
  string action;

  class tap extends uvm_component;
    uvm_analysis_imp #(packet,tap) sink;
    bit editor;
    int count;
    packet raw[$], snaps[$];
    envelope boxes[$];
    function new(string name,uvm_component parent);
      super.new(name,parent);
      sink=new("sink",this);
    endfunction

    function void write(input packet t);
      packet local_copy;
      envelope box;
      string role;
      role=editor ? "edit" : "read";
      count++;
      calls++;
      $display("FAN_IN ns=%0d n=%0d call=%0d role=%s tap=%s same=%0d data=%02h",
               $time,number,calls,role,get_name(),t==published,t.data);
      if (editor) begin
        // Only the two 'mutate' branches violate the subscriber contract.
        case(action)
          "rebind": begin
            t=new();
            t.data='he7;
          end
          "private_copy": begin
            local_copy=new();
            local_copy.copy(t);
            t=local_copy;
            t.data=~t.data;
          end
          "mutate": t.data=~t.data;
          "mutate_rebind": begin
            t.data=~t.data;
            t=new();
            t.data='he7;
          end
          default: `uvm_fatal("MODE","unknown classroom action")
        endcase
      end else begin
        // Capture all three values during this one callback.
        local_copy=new();
        local_copy.copy(t);
        box=new(t);
        raw.push_back(t);
        boxes.push_back(box);
        snaps.push_back(local_copy);
      end
      $display("FAN_OUT ns=%0d n=%0d call=%0d role=%s same=%0d local=%02h published=%02h",
               $time,number,calls,role,t==published,t.data,published.data);
    endfunction
  endclass

  class fanout_test extends uvm_test;
    `uvm_component_utils(fanout_test)
    uvm_analysis_port #(packet) ap;
    tap edit, reader;
    bit read_named_first, read_wired_first, fault;
    int bad,first_bad;
    function new(string name,uvm_component parent);
      super.new(name,parent);
    endfunction

    function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      read_named_first=$test$plusargs("READ_NAME");
      read_wired_first=$test$plusargs("READ_WIRE");
      fault=$test$plusargs("FAULT");
      ap=new("ap",this);
      if (read_named_first) begin
        edit=new("zz",this);
        reader=new("aa",this);
      end else begin
        edit=new("aa",this);
        reader=new("zz",this);
      end
      edit.editor=1;
    endfunction

    function void connect_phase(uvm_phase phase);
      super.connect_phase(phase);
      if (read_wired_first) begin
        ap.connect(reader.sink);
        ap.connect(edit.sink);
      end else begin
        ap.connect(edit.sink);
        ap.connect(reader.sink);
      end
    endfunction

    task send_one(bit [7:0] original);
      packet frozen, queued;
      envelope wrapped;
      bit changed;
      published=new();
      published.data=original;
      number++;
      calls=0;
      $display("FAN_SEND ns=%0d n=%0d action=%s data=%02h",$time,number,action,original);
      ap.write(published);
      $display("FAN_RETURN ns=%0d n=%0d calls=%0d data=%02h",$time,number,calls,published.data);
      if (calls!=2 || reader.count!=number || edit.count!=number) `uvm_fatal("CALLS","missing callback")
      #1ns;
      if (reader.raw.size()!=1 || reader.boxes.size()!=1 || reader.snaps.size()!=1)
        `uvm_fatal("COUNT","wrong queue depth")
      queued=reader.raw.pop_front();
      wrapped=reader.boxes.pop_front();
      frozen=reader.snaps.pop_front();
      $display("FAN_SAVE ns=%0d n=%0d raw=%02h child=%02h snap=%02h same_raw=%0d same_child=%0d same_snap=%0d",
               $time,number,queued.data,wrapped.body.data,frozen.data,
               queued==published,wrapped.body==published,frozen==published);
      changed=(published.data!=original);
      $display("FAN_CHECK ns=%0d n=%0d want=%02h got=%02h changed=%0d",
               $time,number,original,published.data,changed);
      if (changed) begin
        bad++;
        if (!first_bad) first_bad=number;
        `uvm_error("READ_ONLY",$sformatf("packet %0d changed by subscriber",number))
      end
    endtask

    task run_phase(uvm_phase phase);
      uvm_port_base #(uvm_tlm_if_base #(packet,packet)) p0,p1;
      phase.raise_objection(this);
      if (ap.size()!=2) `uvm_fatal("SIZE","expected two direct subscribers")
      p0=ap.get_if(0);
      p1=ap.get_if(1);
      $display("FAN_LINK fault=%0d read_name=%0d read_wire=%0d edit=%s read=%s size=%0d if0=%s if1=%s",
               fault,read_named_first,read_wired_first,edit.get_name(),reader.get_name(),ap.size(),
               p0.get_full_name(),p1.get_full_name());
      #5ns;
      if (fault) action="mutate"; else action="rebind";
      send_one('ha5);
      #4ns;
      if (fault) action="mutate_rebind"; else action="private_copy";
      send_one('h3c);
      $display("RESULT sent=%0d edit=%0d read=%0d changed=%0d first=%0d end_ns=%0d",
               number,edit.count,reader.count,bad,first_bad,$time);
      phase.drop_objection(this);
    endtask
  endclass
  initial run_test("fanout_test");
  initial #20ns $fatal(1,"WATCHDOG");
endmodule
