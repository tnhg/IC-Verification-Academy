`timescale 1ns/1ps
module sweep;
  logic [7:0] address;
  wire [7:0] bank [0:9];
  wire [7:0] row  [0:9];
  for (genvar i=0; i<10; i++) begin : config_i
    localparam int B = i % 5;
    localparam int MODE = i / 5;
    wire [(B>0 ? B : 1)-1:0] bank_id;
    wire [7-B:0] row_id;
    bank_mapper #(.WORDS(256), .N_BANKS(1<<B), .MAP_MODE(MODE))
      dut(.addr(address), .bank(bank_id), .row(row_id));
    assign bank[i] = bank_id;
    assign row[i] = row_id;
  end

  // Check for repeated physical words without implementing the mapping formula.
  int first [0:9][0:255];
  int collisions, unique_words;
  initial begin
    for (int cfg=0; cfg<10; cfg++)
      for (int k=0; k<256; k++) first[cfg][k]=-1;
    for (int a=0; a<256; a++) begin
      address = a[7:0];
      #1ns;
      for (int cfg=0; cfg<10; cfg++) begin
        int n, id;
        n=1<<(cfg%5);
        if ($isunknown({bank[cfg],row[cfg]}) || bank[cfg]>=n || row[cfg]>=256/n)
          $fatal(1,"invalid word location");
        id = row[cfg]*n+bank[cfg];
        $display("MAP a=%0d n=%0d mode=%0d bank=%0d row=%0d first=%0d",
                 a,n,cfg/5,bank[cfg],row[cfg],first[cfg][id]);
        if (first[cfg][id]>=0) collisions++;
        else begin
          first[cfg][id]=a;
          unique_words++;
        end
      end
    end
    $display("RESULT locations=%0d distinct=%0d aliases=%0d",
             unique_words+collisions,unique_words,collisions);
    $finish;
  end
endmodule
