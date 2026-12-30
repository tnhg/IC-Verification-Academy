`timescale 1ns / 1ps
// Two ordinary instances. The second shifts the horizontal pulse one pixel.
module window;
  bit clk;
  always #5ns clk = ~clk;
  bit [1:0] divider;
  wire en = &divider;
  always @(posedge clk) divider <= divider + 1'b1;

  wire h0,v0,de0,h1,v1,de1;
  wire [9:0] x0,y0,x1,y1;
  vga_timing spec(clk,en,h0,v0,de0,x0,y0);
  vga_timing #(.H_FRONT_PORCH(17),.H_BACK_PORCH(47))
      later(clk,en,h1,v1,de1,x1,y1);

  bit enabled,previous_a,previous_b;
  logic [45:0] snapshot;
  integer pixel,col,row,active,holds,vs_low,mismatch,low0,low1,at;
  initial begin
    pixel=0; active=0; holds=0; vs_low=0; mismatch=0;
    low0=0; low1=0; at=-1;
    for (int tick=0; tick<1680004; tick++) begin
      @(posedge clk);
      enabled = en;
      snapshot = {h0,v0,de0,x0,y0,h1,v1,de1,x1,y1};
      previous_a=h0; previous_b=h1;
      #1ps;
      if ((tick%4==3) !== enabled) $fatal(1,"divider");
      if (tick>=2619 && tick<=2635)
        $display("EDGE tick=%0d en=%0b before=%0b%0b after=%0b%0b x=%0d",
                 tick,enabled,previous_a,previous_b,h0,h1,x0);
      if (!enabled) begin
        if (snapshot !== {h0,v0,de0,x0,y0,h1,v1,de1,x1,y1}) $fatal(1,"hold");
        holds++;
      end else begin
        col=pixel%800;
        row=(pixel/800)%525;
        if ($isunknown({h0,v0,de0,x0,y0,h1,v1,de1,x1,y1}) ||
            x0!=col || x1!=col || y0!=row || y1!=row ||
            de0!=(col<640 && row<480) || de1!=de0 ||
            v0!=!(row>=490 && row<492) || v1!=v0 ||
            h0!=!(col>=656 && col<752) || h1!=!(col>=657 && col<753))
          $fatal(1,"bad sample %0d",pixel);
        if (pixel<800)
          $display("COL x=%0d de=%0b h=%0b%0b",x0,de0,h0,h1);
        if (pixel<420000) begin
          active+=de0; vs_low+=!v0;
          low0+=!h0; low1+=!h1;
          if (h0!=h1) begin
            if (at==-1) at=pixel;
            mismatch++;
          end
          if (col==799) begin
            $display("LINE y=%0d vs=%0b base=%0d later=%0d diffs=%0d",y0,v0,low0,low1,mismatch);
            low0=0; low1=0;
          end
        end else $display("WRAP x=%0d y=%0d de=%0b h=%0b%0b v=%0b",x0,y0,de0,h0,h1,v0);
        pixel++;
      end
    end
    if (pixel!=420001 || holds!=1260003 || active!=307200 || vs_low!=1600 ||
        at!=656 || mismatch!=1050) $fatal(1,"totals");
    $display("RESULT accepted=%0d held=%0d visible=%0d vs_low=%0d first=%0d differences=%0d",
             pixel,holds,active,vs_low,at,mismatch);
    $finish;
  end
endmodule
