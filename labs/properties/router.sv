module lesson;
  bit clk, fault, active;
  bit [1:0] iv, dest, allow_out;
  bit [15:0] i0, i1;
  bit rst=1;
  int tick;
  always #5 clk = !clk;
  wire [1:0] ir0, ov0, src0, ir1, ov1, src1;
  wire [31:0] out0, out1;
  packet_router original(clk,rst,iv,ir0,dest,{i1,i0},ov0,allow_out,src0,out0);
  fault_router changed(clk,rst,iv,ir1,dest,{i1,i0},ov1,allow_out,src1,out1);
  wire [1:0] ir=fault?ir1:ir0, ov=fault?ov1:ov0, origin=fault?src1:src0;
  wire [31:0] payload=fault?out1:out0;
  wire valid=ov[0], ready=allow_out[0], src=origin[0];
  wire [15:0] data=payload[15:0];
  wire take=|(iv & ir & ~dest);  // any input accepted for output zero
  // ASSERTION
  task automatic drive(input bit [1:0] v,d, input bit [15:0] a,b, input bit [1:0] r);
    @(negedge clk);
    active=1;
    rst=(tick==0);
    iv=v; dest=d; i0=a; i1=b; allow_out=r;
    #1;
    if ((^{ir,ov,origin,payload}) === 1'bx) $fatal(1,"unknown interface");
    $display("TRACE tick=%0d rst=%b iv=%02b ir=%02b dest=%02b i0=%04x i1=%04x ov=%02b or=%02b src=%02b o0=%04x o1=%04x take=%02b send=%02b",
             tick,rst,iv,ir,dest,i0,i1,ov,allow_out,origin & ov,
             valid ? data : 16'b0,ov[1] ? payload[31:16] : 16'b0,iv & ir,ov & allow_out);
    $display("PINS valid=%b ready=%b take=%b src=%b data=%04x",valid,ready,take,src,data);
    @(posedge clk);
    #1; tick++;
  endtask

  initial begin
    fault=$test$plusargs("FAULT");
    $display("BEGIN fault=%b",fault);
    drive(0,0,0,0,3);
    drive(3,0,'ha001,'hb001,3);
    drive(3,1,'ha002,'hb001,0);
    drive(2,0,0,'hb001,2);
    // An accepted packet must be withdrawn even if the acceptance was a bug.
    if(ir[1]) drive(1,1,'ha003,0,0);
    else      drive(3,1,'ha003,'hb001,0);
    if(!fault) begin
      drive(2,0,0,'hb001,1);
      drive(3,2,'ha004,'hb002,3);
      drive(3,2,'ha005,'hb003,0);
      drive(3,2,'ha005,'hb003,2);
      drive(1,0,'ha005,0,1);
      drive(0,0,0,0,3);
      drive(0,0,0,0,3);
    end
    $display("END ticks=%0d",tick);
    $finish;
  end
endmodule
