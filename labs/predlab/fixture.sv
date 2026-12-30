`timescale 1ns/1ps
// XSim precompiled UVM 1.2. All five runs share the same APB pins and unchanged RTL.
// Only WDATA is in the RAL map. CTRL updates the independent acceptance timeline.
module pred_top;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  bit pclk, psel, penable, pwrite;
  bit presetn=1;
  bit [7:0] paddr;
  bit [31:0] pwdata;
  wire [31:0] prdata;
  wire pready, pslverr;
  apb_top dut(.*);
  always #5 pclk=~pclk;

  string scenario;
  bit normalize, guard_busy, check_reads, sync_reset;
  int seqno, hooks, reports, stale_reads, resets;

  class data_reg extends uvm_reg;
    uvm_reg_field payload;
    function new();
      super.new("wdata",32,UVM_NO_COVERAGE);
    endfunction
    function void build();
      payload=new("payload");
      payload.configure(this,32,0,"RW",0,0,1,0,0);
    endfunction
  endclass
  class short_block extends uvm_reg_block;
    data_reg data;
    function new();
      super.new("sram",UVM_NO_COVERAGE);
      data=new();
      data.configure(this);
      data.build();
      default_map=create_map("apb",0,4,UVM_LITTLE_ENDIAN,1);
      default_map.add_reg(data,'h0c,"RW");
      lock_model();
      reset();
      default_map.set_auto_predict(0);
      default_map.set_check_on_read(check_reads);
    endfunction
  endclass
  short_block model;
  function automatic bit [31:0] mirror_now();
    return model.data.get_mirrored_value();
  endfunction

  class bus_sample extends uvm_sequence_item;
    `uvm_object_utils(bus_sample)
    bit [7:0] addr;
    bit [31:0] data;
    bit wr,blocked;
    function new(string name="bus_sample"); super.new(name); endfunction
  endclass
  class bus_adapter extends uvm_reg_adapter;
    function new();super.new("to_reg");endfunction
    virtual function uvm_sequence_item reg2bus(const ref uvm_reg_bus_op rw);
      `uvm_fatal("DIR","Passive predictor never initiates a bus transfer")
      return null;
    endfunction
    virtual function void bus2reg(uvm_sequence_item bus_item,ref uvm_reg_bus_op rw);
      bus_sample sample;
      if (!$cast(sample,bus_item)) `uvm_fatal("TYPE","Unexpected APB type")
      rw.kind=sample.wr?UVM_WRITE:UVM_READ;
      // This particular DUT ignores both low address bits, even for a noncanonical byte offset.
      rw.addr=normalize?(sample.addr & 8'hfc):sample.addr;
      rw.data=sample.data;
      rw.status=UVM_IS_OK;
      rw.byte_en='1;
      $display("PRED_MAP n=%0d addr=%02h data=%08h",seqno,rw.addr[7:0],rw.data[31:0]);
    endfunction
  endclass

  class watched_predictor extends uvm_reg_predictor #(bus_sample);
    bit hold;
    function new(string name,uvm_component parent);super.new(name,parent);endfunction
    virtual function void write(bus_sample tr);
      // write() is synchronous. Save the sideband only for this one transaction.
      hold=tr.blocked;
      super.write(tr);
      hold=0;
    endfunction
    virtual function void pre_predict(uvm_reg_item rw);
      bit [31:0] raw=rw.value[0];
      bit keep=guard_busy && hold && rw.kind==UVM_WRITE;
      if (keep) rw.value[0]=mirror_now();
      hooks++;
      $display("PRED_HOOK n=%0d raw=%08h keep=%0b value=%08h before=%08h",seqno,raw,keep,rw.value[0][31:0],mirror_now());
    endfunction
  endclass

  class observed extends uvm_subscriber #(uvm_reg_item);
    function new(string name,uvm_component parent);super.new(name,parent);endfunction
    virtual function void write(uvm_reg_item t);
      reports++;
      $display("PRED_PUB n=%0d wr=%0b value=%08h mirror=%08h",seqno,t.kind==UVM_WRITE,t.value[0][31:0],mirror_now());
    endfunction
  endclass

  class pin_monitor extends uvm_monitor;
    uvm_analysis_port #(bus_sample) ap;
    bit enabled;
    int due_ns;
    function new(string name,uvm_component parent);
      super.new(name,parent);
      ap=new("ap",this);
    endfunction
    virtual task run_phase(uvm_phase phase);
      fork
        forever begin
          bit [31:0] saved;
          bit sync;
          @(negedge presetn);
          resets++;
          saved=mirror_now();
          enabled=0;due_ns=0;
          sync=(resets==1 || sync_reset);
          if (sync) model.reset();
          $display("PRED_RESET ns=%0d index=%0d sync=%b before=%08h after=%08h",$time,resets,sync,saved,mirror_now());
        end
        forever begin
          bus_sample tr;
          bit busy, stale;
          bit [31:0] old;
          int count_before;
          @(posedge pclk);
          if (presetn && psel && penable) begin
            if ({pready,pslverr}!==2'b10 || ^prdata===1'bx)
              `uvm_fatal("PIN","APB access did not complete cleanly")
            seqno++;
            tr=new();
            tr.addr=paddr;tr.wr=pwrite;tr.data=pwrite?pwdata:prdata;
            // A START accepted at t leaves the DUT busy through the edge t+30 ns.
            busy=($time<=due_ns);
            tr.blocked=busy && pwrite && paddr[7:2]==3;
            if (pwrite && paddr[7:2]==0) begin
              if (pwdata[1] && enabled && !busy) due_ns=$time+30;
              enabled=pwdata[0];
            end
            old=mirror_now();
            stale=!pwrite && paddr[7:2]==3 && old!=tr.data;
            if (stale) stale_reads++;
            count_before=reports;
            $display("PRED_PIN ns=%0d n=%0d wr=%b addr=%02h data=%08h ready=%b err=%b busy=%b before=%08h stale=%b",$time,seqno,pwrite,paddr,tr.data,pready,pslverr,busy,old,stale);
            ap.write(tr);
            $display("PRED_AFTER n=%0d published=%0d after=%08h",seqno,reports-count_before,mirror_now());
          end
        end
      join
    endtask
  endclass

  task automatic transfer(input bit wr,input bit [7:0] addr,input bit [31:0] data);
    @(negedge pclk);
    psel=1;penable=0;pwrite=wr;paddr=addr;pwdata=wr?data:0;
    @(negedge pclk);penable=1;
    @(posedge pclk);
    if (!wr && prdata!==data) $fatal(1,"Unexpected RTL readback");
    #1;
    psel=0;penable=0;pwrite=0;paddr=0;pwdata=0;
  endtask

  class prediction_test extends uvm_test;
    `uvm_component_utils(prediction_test)
    watched_predictor predictor;
    pin_monitor mon;
    observed sink;
    bus_adapter adapter;
    function new(string name,uvm_component parent);super.new(name,parent);endfunction
    virtual function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      if (!$value$plusargs("CASE=%s",scenario)) `uvm_fatal("CASE","Missing mode")
      normalize=(scenario!="alias");
      guard_busy=(scenario!="busy" && scenario!="quiet");
      check_reads=(scenario!="quiet");
      sync_reset=(scenario!="reset");
      model=new();
      predictor=new("predictor",this);
      mon=new("mon",this);
      sink=new("sink",this);
      adapter=new();
    endfunction
    virtual function void connect_phase(uvm_phase phase);
      super.connect_phase(phase);
      predictor.map=model.default_map;
      predictor.adapter=adapter;
      mon.ap.connect(predictor.bus_in);
      predictor.reg_ap.connect(sink.analysis_export);
    endfunction
    virtual task run_phase(uvm_phase phase);
      uvm_report_server server;
      phase.raise_objection(this);
      $display("PRED_START case=%s normalize=%b guard=%b check=%b sync=%b",scenario,normalize,guard_busy,check_reads,sync_reset);
      #2 presetn=0;repeat(2) @(negedge pclk);presetn=1;
      transfer(1,'h0f,'h11223344); // 1. DUT alias for WDATA
      transfer(0,'h0c,'h11223344); // 2. canonical read
      transfer(1,'h00,1);          // 3. enable
      transfer(1,'h00,7);          // 4. start SRAM write
      transfer(1,'h0c,'hfeedface); // 5. successful APB, ignored WDATA
      transfer(0,'h0c,'h11223344); // 6. read after completion
      transfer(1,'h0c,'h55667788); // 7. accepted WDATA
      transfer(1,'h00,7);          // 8. start, then asynchronously reset
      #2 presetn=0;repeat(2) @(negedge pclk);presetn=1;
      transfer(0,'h0c,0);          // 9. read after reset
      transfer(0,'h0c,0);          // 10. second read sees the repaired mirror
      server=uvm_report_server::get_server();
      $display("PRED_END pins=%0d hooks=%0d published=%0d stale_reads=%0d errors=%0d final=%08h",seqno,hooks,reports,stale_reads,server.get_severity_count(UVM_ERROR),mirror_now());
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("prediction_test");
  initial #10000 $fatal(1,"Unexpected timeout");
endmodule
