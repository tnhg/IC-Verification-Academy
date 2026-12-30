module lesson;
  bit clk, fault, active, rst_n;
  bit sv, sl, mr;
  bit [31:0] sd;
  int tick, accepted;
  always #5 clk = !clk;
  wire sr0,mv0,ml0,sr1,mv1,ml1;
  wire [31:0] md0, sm0, rn0, md1, sm1, rn1;
  wire [7:0] mc0, mc1;
  trace_rle32 original(clk,rst_n,sd,sl,sv,sr0,md0,mc0,ml0,mv0,mr,sm0,rn0);
  fault_rle32 changed (clk,rst_n,sd,sl,sv,sr1,md1,mc1,ml1,mv1,mr,sm1,rn1);
  wire sr=fault?sr1:sr0, mv=fault?mv1:mv0, ml=fault?ml1:ml0;
  wire [31:0] md=fault?md1:md0, samples=fault?sm1:sm0, runs=fault?rn1:rn0;
  wire [7:0] mc=fault?mc1:mc0;
  // ASSERTION
  initial begin
    fault=$test$plusargs("FAULT");
    $display("BEGIN fault=%b",fault);
    for(tick=0;tick<(fault?258:265);tick++) begin
      @(negedge clk);
      active=1;
      rst_n=tick!=0;
      sv=rst_n && accepted<257;
      sl=sv && accepted>=255;
      sd=sv ? 32'ha5a55a5a : 0;
      mr=tick!=257 && tick!=258;
      #1;
      if ((^{sr,mv,md,mc,ml,samples,runs}) === 1'bx) $fatal(1,"unknown interface");
      $display("TRACE tick=%0d rst_n=%b sv=%b sr=%b sd=%08x sl=%b mv=%b mr=%b md=%08x mc=%0d ml=%b take=%b send=%b samples=%0d runs=%0d",
        tick,rst_n,sv,sr,sd,sl,mv,mr,md,mc,ml,sv && sr,mv && mr,samples,runs);
      @(posedge clk);
      if(sv && sr) accepted++;
      #1;
    end
    $display("END ticks=%0d",tick);
    $finish;
  end
endmodule
