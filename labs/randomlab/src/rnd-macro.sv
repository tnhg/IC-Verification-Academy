// UVM 1.2 macro syntax. Both runs require exactly one byte 3c.
class macro_seq extends byte_seq;
  task body();
    packet p;
    if (fault) begin
      $display("RND_TRY ns=%0d mode=macro want=f2", $time);
      `uvm_do_with(p, { data == 8'hf2; })
    end else begin
      $display("RND_TRY ns=%0d mode=macro want=3c", $time);
      `uvm_do_with(p, { data == 8'h3c; })
    end
  endtask
endclass
