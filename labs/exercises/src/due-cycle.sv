module add_one_cycle(
    input logic clk, rst_n, valid, ready,
    input logic [1:0] tag,
    input logic [3:0] a, b,
    output logic rsp_valid,
    output logic [1:0] rsp_tag,
    output logic [4:0] sum);
  always_ff @(posedge clk) begin
    if (!rst_n) begin
      rsp_valid <= 0;
      rsp_tag <= 0;
      sum <= 0;
    end else begin
      rsp_valid <= valid && ready;
      if (valid && ready) begin
        rsp_tag <= tag;
        sum <= {1'b0, a} + {1'b0, b};
      end
    end
  end
endmodule

module experiment;
  bit clk, rst_n, valid, ready;
  bit [1:0] tag;
  bit [3:0] a, b;
  logic rsp_valid;
  logic [1:0] rsp_tag;
  logic [4:0] sum;
  add_one_cycle dut(.*);
  always #5 clk = !clk;

  bit due;
  int want_tag, want_sum, compared, accepted;
  int first[5], errors[5];

  // Inject one change at a time on the observed path, outside the DUT.
  task automatic check(input int n, lane, input logic v,
                       input logic [1:0] id, input logic [4:0] data);
    if ((v !== due) || (due && (id !== want_tag || data !== want_sum))) begin
      if (!errors[lane]) first[lane] = n;
      errors[lane]++;
      $display("DIFF lane=%0d n=%0d due=%b got=%b tag=%0d sum=%0d",lane,n,due,v,id,data);
    end
  endtask

  task automatic drive(input int n, input bit v, r, input bit [1:0] id,
                       input bit [3:0] x, y);
    @(negedge clk);
    rst_n = n > 1;
    valid = v; ready = r; tag = id; a = x; b = y;
    @(posedge clk);
    if (rst_n) begin
      check(n,0,rsp_valid,rsp_tag,sum);
      check(n,1,rsp_valid,rsp_tag,{1'b0,sum[3:0]});
      check(n,2,rsp_valid,(n==4 ? 2'd0 : rsp_tag),sum);
      check(n,3,(n==6 ? 1'b0 : rsp_valid),rsp_tag,sum);
      check(n,4,(n==7 ? 1'b1 : rsp_valid),rsp_tag,sum);
      if (due && rsp_valid) compared++;
    end
    due = rst_n && valid && ready;
    if (due) begin
      accepted++;
      want_tag = tag;
      want_sum = int'(a) + int'(b);
    end
    $display("EDGE n=%0d accepted=%0d compared=%0d pending=%b",n,accepted,compared,due);
  endtask

  initial begin
    drive(1,0,0,0,0,0);
    drive(2,1,0,2,15,1);
    drive(3,1,1,2,15,1);
    drive(4,1,1,0,8,8);
    drive(5,1,1,0,3,4);
    drive(6,0,1,0,0,0);
    drive(7,0,1,0,0,0);
    if (due || accepted != 3 || compared != 3 || errors[0] ||
        errors[1]!=2 || errors[2]!=1 || errors[3]!=1 || errors[4]!=1)
      $fatal(1,"unexpected response history");
    $display("RESULT compared=%0d first=%0d,%0d,%0d,%0d,%0d",
             compared,first[0],first[1],first[2],first[3],first[4]);
    $finish;
  end
  initial #200 $fatal(1,"timeout");
endmodule
