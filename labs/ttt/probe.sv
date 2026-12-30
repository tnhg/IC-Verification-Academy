`timescale 1ns/1ps
// Platform probe. Only drive pins, never change DUT state by hierarchy.
module board_scan;
  localparam integer N = 5478;
  reg [39:0] paths [0:N-1];           // 4-bit length, then up to 9 positions
  reg [22:0] truth [0:N*17-1];       // current board followed by 16 next states
  logic clk = 0, rst_n = 1, new_game = 0, move_valid = 0;
  logic [3:0] move_pos = 0;
  wire [8:0] board_x, board_o;
  wire [1:0] winner;
  wire turn, game_over, illegal;
  wire [22:0] result = {board_x, board_o, turn, winner, game_over, illegal};
  ttt_engine dut (.*);

  integer board, pulse, action, i;
  integer anchors = 0, moves = 0, idle = 0, clears = 0, simultaneous = 0;
  integer async_resets = 0, recovery = 0, checks = 0;
  logic [22:0] start_state, target;
  logic [39:0] path;

  task automatic compare(input logic [22:0] wanted);
    if ($isunknown(wanted) || (result !== wanted))
      $fatal(1, "PROBE_FAIL board=%0d pulse=%0d action=%0d got=%h expected=%h",
              board, pulse, action, result, wanted);
    checks++;
  endtask

  // Inputs settle with clk low. Compare after the rising edge and its NBA updates.
  task automatic tick(input bit clear, input bit valid, input logic [3:0] pos);
    new_game = clear;
    move_valid = valid;
    move_pos = pos;
    #4; clk = 1;
    #5; clk = 0;
    #1;
  endtask

  initial begin
    $readmemh("paths.hex", paths);
    $readmemh("truth.hex", truth);
    #1; rst_n = 0;
    #1; compare('0);
    tick(0, 0, 0);
    compare('0);
    rst_n = 1;
    for (board = 0; board < N; board++) begin
      path = paths[board];
      if ($isunknown(path) || path[39:36] > 9) $fatal(1, "PROBE_FAIL bad path");
      for (pulse = 0; pulse <= 1; pulse++) begin
        start_state = truth[board*17];
        start_state[0] = pulse[0];
        for (action = 0; action < 20; action++) begin
          tick(1, 0, 0);
          for (i = 0; i < path[39:36]; i++) tick(0, 1, path[4*i +: 4]);
          if (pulse) tick(0, 1, 15);       // always rejected, same board
          compare(start_state);
          anchors++;
          if (action < 16) begin
            tick(0, 1, action[3:0]);
            target = truth[board*17+1+action];
            moves++;
          end else if (action == 16) begin
            tick(0, 0, 8);
            target = truth[board*17];
            idle++;
          end else if (action == 17) begin
            tick(1, 0, 0);
            target = '0;
            clears++;
          end else if (action == 18) begin
            tick(1, 1, 4);                 // restart has priority
            target = '0;
            simultaneous++;
          end else begin
            #1; rst_n = 0;                 // asynchronous, before any rising edge
            #1; compare('0);
            tick(0, 1, 4);                 // still held in reset
            compare('0);
            async_resets++;
            rst_n = 1;
            tick(0, 1, 4);                 // X takes the center after reset
            target = truth[5];             // empty board, move 4
          end
          compare(target);
          tick(0, 0, 0);
          compare({target[22:1],1'b0});     // illegal is a one-cycle pulse
          recovery++;
        end
      end
    end
    $display("SCAN boards=%0d anchors=%0d moves=%0d idle=%0d clear=%0d both=%0d reset=%0d recovery=%0d checks=%0d",
             N, anchors, moves, idle, clears, simultaneous, async_resets, recovery, checks);
    $finish;
  end
endmodule
