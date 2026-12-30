`timescale 1ns/1ps
// Use the original non-formal models and read state through observation only.
module probe;
  reg clk=0, rst_n=1;
  reg [2:0] rd=0, wr=0;
  reg [1:0] sn=0;
  wire [1:0] line;
  mesi_line one(.clk(clk),.rst_n(rst_n),.cpu_read(rd[0]),.cpu_write(wr[0]),
                .snoop_read(sn[0]),.snoop_readex(sn[1]),.state(line));
  mesi_multi_cache dut(.clk(clk),.rst_n(rst_n),.cpu_read(rd),.cpu_write(wr));
  wire [5:0] group={dut.state[0],dut.state[1],dut.state[2]};
  wire [2:0] bus_r={dut.issue_busrd[2],dut.issue_busrd[1],dut.issue_busrd[0]};
  wire [2:0] bus_w={dut.issue_busrdx[2],dut.issue_busrdx[1],dut.issue_busrdx[0]};

  function automatic [7:0] letter(input [1:0] v);
    case (v)
      0: letter="I";
      1: letter="S";
      2: letter="E";
      3: letter="M";
      default: letter="?";
    endcase
  endfunction
  function automatic [23:0] state_name(input [5:0] v);
    state_name={letter(v[5:4]),letter(v[3:2]),letter(v[1:0])};
  endfunction

  integer file,rows,i,kind,count,peers,trace;
  reg [5:0] pre,post;
  reg [2:0] want_r,want_w,sampled_r,sampled_w;
  wire [5:0] actual=peers ? group : {4'b0,line};
  initial begin
    if (!$value$plusargs("rows=%d",rows) || rows<1) $fatal(1,"no rows");
    file=$fopen("vectors.txt","r");
    if (!file) $fatal(1,"missing vectors");
    trace=$test$plusargs("trace");
    peers=$test$plusargs("peers");
    count=0;
    for (i=0;i<rows;i=i+1) begin
      #1;
      if ($fscanf(file,"%d %d %d %d %b %b %d %d\n",kind,rd,wr,sn,pre,post,want_r,want_w)!=8)
        $fatal(1,"bad row %0d",i);
      rst_n=(kind!=0);
      #3;
      if (actual!==pre || (peers && ({bus_r,bus_w}!=={want_r,want_w})))
        $fatal(1,"unexpected pre-state or transaction row=%0d",i);
      if (trace)
        $display("TRACE tick=%0d rst_n=%b rd=%03b wr=%03b state=%s BusRd=%03b BusRdX=%03b",
                 i,rst_n,rd,wr,state_name(group),bus_r,bus_w);
      sampled_r=bus_r; sampled_w=bus_w; clk=1;
      #1; // after nonblocking state updates
      if (trace)
        $display("AFTER tick=%0d state=%s expected=%s",i,state_name(group),state_name(post));
      if (actual!==post)
        $fatal(1,"NEXT_STATE tick=%0d expected=%s actual=%s",i,state_name(post),state_name(actual));
      if (kind==2 && peers && !trace)
        $display("EDGE state=%s rd=%03b wr=%03b BusRd=%03b BusRdX=%03b next=%s",
                 state_name(pre),rd,wr,sampled_r,sampled_w,state_name(group));
      if (kind==2) count=count+1;
      #5; clk=0;
    end
    if ($fgetc(file)!=-1) $fatal(1,"unexpected data after last vector");
    $fclose(file);
    $display("PROBE PASS peers=%0d trace=%0d rows=%0d checks=%0d",peers,trace,rows,count);
    $finish;
  end
endmodule
