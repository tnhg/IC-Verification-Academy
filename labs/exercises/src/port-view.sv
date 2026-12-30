interface link_if;
  logic valid, ready;
  logic [7:0] data;
  modport mon(input valid, ready, data);
endinterface

module observer(link_if.mon bus, output logic [7:0] sample);
  always_comb begin
    sample = 0;
    if (bus.valid && bus.ready) sample = bus.data;
  end
endmodule

module experiment;
  link_if link();
  logic [7:0] sample, waiting;
  observer watch(link, sample);

  initial begin
    link.valid = 1;
    link.ready = 0;
    link.data = 8'd73;
    #1;
    waiting = sample;
    link.ready = 1;
    #1;
    $display("RESULT waiting=%0d ready=%0d", waiting, sample);
    $finish;
  end
endmodule
