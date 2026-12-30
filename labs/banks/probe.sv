// Check only public pins. The oracle never sees RTL state, grants or memory arrays.
module probe;
  logic clk=0, rst_n=1;
  logic [3:0] req_valid, req_ready, req_we, resp_valid, resp_ready;
  logic [31:0] req_addr, perf_accepts, perf_conflict_cycles, perf_resp_stall_cycles;
  logic [127:0] req_wdata,resp_rdata;
  scratchpad_top dut(.*);

  logic [3:0] expected_gnt,expected_rv;
  logic [127:0] expected_data,actual;
  logic [31:0] accepts,conflicts,stalls;
  int file, fields, tick, grants, drains, cancelled, pending;
  initial begin
    file=$fopen("vectors.txt","r");
    if (file==0) $fatal(1,"No vectors");
    tick=0;
    grants=0;
    drains=0;
    cancelled=0;
    forever begin
      #1;
      pending=(tick==0) ? 0 : $countones(resp_valid);
      fields=$fscanf(file,"%h %h %h %h %h %h %h %h %h %h %h %h\n",
                rst_n,req_valid,req_we,req_addr,req_wdata,resp_ready,expected_gnt,
                expected_rv,expected_data,accepts,conflicts,stalls);
      if (fields<=0 && $feof(file)) break;
      if (fields!=12) $fatal(1,"Malformed vector %0d",tick);
      #4;
      // Capture before the rising edge. Ignore invalid response payload only.
      actual=0;
      for (int i=0;i<4;i++)
        if (resp_valid[i]) actual[32*i+:32]=resp_rdata[32*i+:32];
      if (tick<13)
        $display("TRACE tick=%0d rst_n=%0d valid=%04b we=%04b addr=%08x wdata=%032x rr=%04b rv=%04b rdata=%032x grant=%04b expect=%04b",
                 tick,rst_n,req_valid,req_we,req_addr,req_wdata,resp_ready,resp_valid,actual,req_ready,expected_gnt);
      if (resp_valid!==expected_rv || actual!==expected_data)
        $fatal(1,"BANKS_RETURN tick=%0d valid=%b expected=%b data=%h expected=%h",
               tick,resp_valid,expected_rv,actual,expected_data);
      if (req_ready!==expected_gnt) begin
        if ((resp_valid[0] && !resp_ready[0]) && req_valid[0] && req_ready[0])
          $fatal(1,"BANKS_SLOT tick=%0d C0 grant=%b expected=%b stalled=%b",
                 tick,req_ready,expected_gnt,resp_valid & ~resp_ready);
        $fatal(1,"BANKS_GRANT tick=%0d grant=%b expected=%b",tick,req_ready,expected_gnt);
      end
      if (!rst_n) cancelled+=pending;
      grants+=$countones(req_valid & req_ready);
      drains+=$countones(resp_valid & resp_ready);
      clk=1;
      #1;
      if (tick<13)
        $display("AFTER tick=%0d accepts=%0d conflict=%0d stall=%0d",
                 tick,perf_accepts,perf_conflict_cycles,perf_resp_stall_cycles);
      if (perf_accepts!==accepts || perf_conflict_cycles!==conflicts || perf_resp_stall_cycles!==stalls)
        $fatal(1,"BANKS_COUNT tick=%0d",tick);
      #4;
      clk=0;
      tick++;
    end
    $fclose(file);
    if (tick!=5266 || grants!=8121 || drains!=8120 || cancelled!=1 || resp_valid!=0)
      $fatal(1,"Reference accounting failure");
    $display("ORACLE PASS cycles=%0d grants=%0d drains=%0d cancelled=%0d",tick,grants,drains,cancelled);
    $finish;
  end
endmodule
