`timescale 1ns/1ps
module apb_gap;
 logic clk=0,rst=1,rx=1,PSEL=0,PENABLE=0,PWRITE=0;
 logic [3:0] PADDR=0;
 logic [31:0] PWDATA=0;
 wire tx,PREADY;
 wire [31:0] PRDATA;
 logic [7:0] decoded;
 apb_uart_top dut(.*);
 always #5 clk=!clk;
 task write_apb(input [3:0] addr,input [31:0] data);
   @(negedge clk);PSEL=1;PWRITE=1;PADDR=addr;PWDATA=data;
   @(negedge clk);PENABLE=1;
   @(posedge clk);if(PREADY!==1'b1)$fatal(1,"PREADY");
   $display("ACCESS time=%0t addr=%h data=%h",$time,addr,PWDATA);
   @(negedge clk);PSEL=0;PENABLE=0;PWRITE=0;
   if(!$test$plusargs("hold")) PWDATA=8'hc3;
 endtask
 initial begin
   repeat(3) @(negedge clk); rst=0;
   write_apb(4'hc,2);
   write_apb(4'h4,8'h5a);
   $display("IDLE time=%0t psel=%b data=%h",$time,PSEL,PWDATA);
   @(negedge tx);
   repeat(48) @(negedge clk);
   for(int i=0;i<8;i++)begin decoded[i]=tx;repeat(32)@(negedge clk);end
   $display("TX time=%0t stop=%b decoded=%h expected=5a",$time,tx,decoded);
   if(tx!==1'b1||decoded!==8'h5a)$fatal(1,"previous transfer not retained");
   $finish;
 end
 initial #12000 $fatal(1,"timeout");
endmodule
