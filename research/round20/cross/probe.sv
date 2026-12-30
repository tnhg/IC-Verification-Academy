// Direct check against the unedited sync_fifo.v at DEPTH=2, rd_en=0.
module probe;
  bit clk, rst_n, wr;
  wire full, empty;
  wire [1:0] count;
  wire [7:0] data;
  int n, bound, mask;
  sync_fifo #(.DATA_W(8),.DEPTH(2)) dut(
    .clk(clk),.rst_n(rst_n),.wr_en(wr),.wr_data(8'h5a),.rd_en(1'b0),
    .rd_data(data),.full(full),.empty(empty),.count(count));
  always #5 clk = !clk;
  initial begin
    for (bound=2; bound<=4; bound++) begin
      for (mask=0; mask<(1<<bound); mask++) begin
        rst_n = 0;
        wr = 0;
        @(negedge clk);
        rst_n = 1;
        for (n=1; n<=bound; n++) begin
          wr = mask[bound-n];
          @(posedge clk);
          $display("PIN h=%0d mask=%0d n=%0d wr=%0d count=%0d full=%0d empty=%0d",
                   bound,mask,n,wr,count,full,empty);
          #1;
          $display("AFTER h=%0d mask=%0d n=%0d count=%0d full=%0d empty=%0d",
                   bound,mask,n,count,full,empty);
          @(negedge clk);
        end
      end
    end
    $finish;
  end
  initial #1500 $fatal(1,"timeout");
endmodule
