`timescale 1ns/1ps
// XSim UVM 1.2. One 32-bit IRQ_EN in the original APB I2S module.
// Test a single register. The engine stays off and no serial stream runs.
module bitlab;
  import uvm_pkg::*;
  `include "uvm_macros.svh"

  bit clk, sel, en, wr;
  bit rst_n=1;
  bit [6:0] addr;
  bit [3:0] strb;
  bit [31:0] wdata;
  wire [31:0] rdata;
  wire ready, err, req, irq, mclk, bclk, ws, sd;
  always #5 clk=~clk;
  apb_i2s dut(.pclk_i(clk),.presetn_i(rst_n),.pclk_en_o(req),
    .psel_i(sel),.penable_i(en),.paddr_i(addr),.pwrite_i(wr),
    .pwdata_i(wdata),.pstrb_i(strb),.pprot_i(3'b001),.psmode_i(1'b0),.pmaster_i(4'h1),
    .prdata_o(rdata),.pready_o(ready),.pslverr_o(err),
    .i2s_mclk_o(mclk),.i2s_bclk_o(bclk),.i2s_lrck_o(ws),.i2s_sd_o(sd),
    .i2s_sd_i(1'b0),.irq_o(irq));

  string scenario, stage_name;
  int pin_count, bash_writes, bash_reads;
  logic [31:0] write_union;
  // Only count transfers observed on the pins at the ACCESS completion edge.
  always @(posedge clk) begin
    if (rst_n && sel && en) begin
      if ({req,ready,err} !== 3'b110 || addr !== 7'h14 || strb !== (wr ? 4'hf : 4'h0))
        $fatal(1,"Unexpected APB access");
      if ((^rdata === 1'bx) || (bclk !== 1'b0))
        $fatal(1,"Unstable APB response or running engine");
      pin_count++;
      if (stage_name=="BASH") begin
        if (wr) begin bash_writes++; write_union=write_union|wdata; end
        else bash_reads++;
      end
      $display("BASH_PIN ns=%0d n=%0d source=%s wr=%b addr=%02h strb=%h data=%08h",
               $time,pin_count,stage_name,wr,addr,strb,wr?wdata:rdata);
    end
  end

  task automatic apb(input bit is_wr, input bit [31:0] data, output logic [31:0] rb);
    @(negedge clk);
    addr=7'h14; wr=is_wr; wdata=is_wr?data:0;
    strb=is_wr?4'hf:4'h0; sel=1; en=0;
    @(negedge clk); en=1;
    @(posedge clk); rb=rdata;
    @(negedge clk);
    sel=0; en=0; wr=0; strb=0; addr=0; wdata=0;
  endtask

  class bus_item extends uvm_sequence_item;
    `uvm_object_utils(bus_item)
    bit is_wr;
    uvm_reg_addr_t address;
    bit [31:0] data;
    function new(string name="bus_item"); super.new(name); endfunction
  endclass

  typedef bus_item bitlab_packet;
  class apb_adapter extends uvm_reg_adapter;
    function new();
      super.new("adapter");
      provides_responses=0;
      supports_byte_enable=0;
    endfunction
    virtual function uvm_sequence_item reg2bus(const ref uvm_reg_bus_op rw);
      bus_item b=new();
      b.is_wr=(rw.kind==UVM_WRITE);
      b.address=rw.addr;
      b.data=rw.data[31:0];
      return b;
    endfunction
    virtual function void bus2reg(uvm_sequence_item bus_item,ref uvm_reg_bus_op rw);
      bitlab_packet b;
      if (!$cast(b,bus_item)) `uvm_fatal("TYPE","Wrong item")
      rw.kind=b.is_wr?UVM_WRITE:UVM_READ;
      rw.addr=b.address;
      rw.data=b.data;
      rw.byte_en='1;
      rw.status=UVM_IS_OK;
    endfunction
  endclass

  class apb_driver extends uvm_driver #(bus_item);
    function new(string name,uvm_component parent);super.new(name,parent);endfunction
    virtual task run_phase(uvm_phase phase);
      bus_item b;
      logic [31:0] rb;
      forever begin
        seq_item_port.get_next_item(b);
        if (b.address!='h14) `uvm_fatal("ADDR","Expected IRQ_EN")
        apb(b.is_wr,b.data,rb);
        if (!b.is_wr) b.data=rb;
        seq_item_port.item_done();
      end
    endtask
  endclass

  class irq_enable extends uvm_reg;
    uvm_reg_field flags[6];
    uvm_reg_field unused_high;
    function new();
      super.new("irq_en",32,UVM_NO_COVERAGE);
    endfunction
    function void build(bit mask_two);
      for (int i=0;i<6;i++) begin
        flags[i]=new($sformatf("enable_%0d",i));
        flags[i].configure(this,1,i,"RW",0,0,1,0,0);
      end
      unused_high=new("unused_high");
      unused_high.configure(this,26,6,"RO",0,0,1,0,0);
      unused_high.set_compare(UVM_NO_CHECK);
      if (mask_two) flags[2].set_compare(UVM_NO_CHECK);
    endfunction
  endclass

  class one_reg_block extends uvm_reg_block;
    irq_enable irq_en;
    function new(bit mask_two);
      super.new("sound",UVM_NO_COVERAGE);
      irq_en=new();
      irq_en.configure(this);
      irq_en.build(mask_two);
      default_map=create_map("apb",0,4,UVM_LITTLE_ENDIAN,1);
      default_map.add_reg(irq_en,'h14,"RW");
      lock_model();
      reset();
    endfunction
  endclass

  class bash_test extends uvm_test;
    `uvm_component_utils(bash_test)
    uvm_sequencer #(bus_item) sqr;
    apb_driver drv;
    apb_adapter adapter;
    one_reg_block model;
    bit mask_two, skip_zero, preload;
    function new(string name,uvm_component parent);super.new(name,parent);endfunction
    virtual function void build_phase(uvm_phase phase);
      super.build_phase(phase);
      if (!$value$plusargs("CASE=%s",scenario))
        `uvm_fatal("CASE","Expected a fixed mode")
      mask_two=(scenario=="masked" || scenario=="preload");
      skip_zero=(scenario=="resource");
      preload=(scenario=="preload");
      sqr=new("sqr",this);
      drv=new("drv",this);
      adapter=new();
      model=new(mask_two);
      if (skip_zero)
        uvm_resource_db#(bit)::set({"REG::",model.irq_en.get_full_name()},
          "NO_REG_BIT_BASH_TEST",0,this);
    endfunction
    virtual function void connect_phase(uvm_phase phase);
      super.connect_phase(phase);
      drv.seq_item_port.connect(sqr.seq_item_export);
      model.default_map.set_sequencer(sqr,adapter);
      model.default_map.set_auto_predict(1);
      model.default_map.set_check_on_read(0);
    endfunction
    virtual task run_phase(uvm_phase phase);
      uvm_reg_single_bit_bash_seq seq;
      logic [31:0] rb;
      uvm_reg_data_t init_val,final_val;
      uvm_report_server server;
      phase.raise_objection(this);
      write_union=0;
      #2 rst_n=0;
      repeat(4) @(negedge clk);
      rst_n=1;
      repeat(3) @(negedge clk);
      model.reset();
      stage_name="SETUP";
      if (preload) begin
        apb(1,4,rb);
        apb(0,0,rb);
        if (rb!==4 || !model.irq_en.predict(rb))
          `uvm_fatal("SETUP","Failed to initialize bit 2")
      end
      init_val=model.irq_en.get();
      $display("BASH_START case=%s mask_bit2=%b resource_zero=%b initial=%08h",
               scenario,mask_two,skip_zero,init_val[31:0]);
      stage_name="BASH";
      seq=new("walk");
      seq.rg=model.irq_en;
      seq.start(null);
      server=uvm_report_server::get_server();
      final_val=model.irq_en.get();
      $display("BASH_END writes=%0d reads=%0d write_or=%08h desired=%08h errors=%0d",
               bash_writes,bash_reads,write_union,final_val[31:0],server.get_severity_count(UVM_ERROR));
      // Deliberately bypass RAL for an independent full-word check.
      stage_name="DIRECT";
      apb(1,4,rb);
      apb(0,0,rb);
      $display("BASH_DIRECT expected=00000004 actual=%08h match=%b total=%0d",rb,rb===32'h4,pin_count);
      phase.drop_objection(this);
    endtask
  endclass

  initial run_test("bash_test");
  initial #100000 $fatal(1,"Unexpected timeout");
endmodule
