`timescale 1ns/1ps
module fixture;
  import uvm_pkg::*;
  import irq_pkg::*;
  import explicit_pkg::*;
  `include "uvm_macros.svh"

  // Internal command representation. The SPI driver inverts write on MOSI.
  class command extends uvm_object;
    bit write;
    bit [2:0] address;
    bit [7:0] value, stamp;
    function new(string name="tx");
      super.new(name);
    endfunction
    function void init();
      write=1; address=2; value='ha5; stamp='h11;
    endfunction
  endclass

  class normal_item extends command;
    `uvm_object_utils_begin(normal_item)
      `uvm_field_int(write, UVM_DEFAULT)
      `uvm_field_int(address, UVM_DEFAULT)
      `uvm_field_int(value, UVM_DEFAULT)
      `uvm_field_int(stamp, (UVM_DEFAULT | UVM_NOCOMPARE | UVM_NOPRINT | UVM_NOPACK))
    `uvm_object_utils_end
    function new(string name="tx");
      super.new(name);
    endfunction
  endclass
  `include "fld-compare.sv"
  `include "fld-print.sv"
  `include "fld-pack.sv"

  // Isolated probe for the XSim UVM 1.2 field-macro convention.
  class legacy_stamp extends uvm_object;
    bit [7:0] stamp;
    `uvm_object_utils_begin(legacy_stamp)
      `uvm_field_int(stamp, UVM_NOCOMPARE)
    `uvm_object_utils_end
    function new(string name="probe");
      super.new(name);
    endfunction
  endclass

  `include "flags.svh"

  class field_test extends uvm_test;
    `uvm_component_utils(field_test)
    string scenario;
    bit fault;
    command base, candidate;
    int n_compare, n_print, n_pack, mismatches, first_bad, width;
    function new(string name, uvm_component parent);
      super.new(name,parent);
    endfunction

    function command make_item();
      normal_item a;
      compare_item b;
      print_item c;
      pack_item d;
      if (!fault) begin a = new(); return a; end
      case (scenario)
        "fld-compare": begin b = new(); return b; end
        "fld-print": begin c = new(); return c; end
        "fld-pack": begin d = new(); return d; end
        default: return null;
      endcase
    endfunction

    function void version_probe();
      legacy_stamp a=new(), b=new();
      bit equal, stream[];
      int bits;
      a.stamp = 'h5a;
      b.stamp = 'hcc;
      equal = a.compare(b);
      bits = a.pack(stream);
      b.copy(a);
      $display("FLD_LEGACY ns=%0d source=%02h copied=%02h equal=%0d bits=%0d",
               $time,a.stamp,b.stamp,equal,bits);
      migration_probe();
    endfunction

    task run_phase(uvm_phase phase);
      uvm_comparer cmp = new();
      uvm_line_printer printer = new();
      uvm_packer packer = new();
      bit bits[], reference_bits[];
      bit same, same_text, same_bits, expected, actual;
      string reference_text, rendered, stream, edit;
      int count;
      phase.raise_objection(this);
      if (!$value$plusargs("CASE=%s",scenario)) `uvm_fatal("SETUP","missing case")
      fault=$test$plusargs("FAULT");
      base=make_item(); candidate=make_item();
      if (base==null || candidate==null || base==candidate) `uvm_fatal("SETUP","bad objects")
      $display("FLD_BEGIN ns=%0d case=%s fault=%0d",$time,scenario,fault);
      version_probe();
      printer.knobs.reference=0;
      printer.knobs.type_name=0;
      printer.knobs.size=0;
      cmp.verbosity=UVM_HIGH;
      // Use each library's default bit layout.
      base.init();
      reference_text=base.sprint(printer);
      width=base.pack(reference_bits,packer);
      $display("FLD_BASE ns=%0d write=%0d addr=%0d value=%02h stamp=%02h",
               $time,base.write,base.address,base.value,base.stamp);
      $display("FLD_PRINT ns=0 n=0 text=%s",reference_text);
      for (int n=1; n<=5; n++) begin
        #1ns;
        candidate.init();
        case(n)
          1: edit="none";
          2: begin edit="stamp";   candidate.stamp='h22; end
          3: begin edit="address"; candidate.address=5; end
          4: begin edit="value";   candidate.value='h5a; end
          5: begin edit="write";   candidate.write=0; end
        endcase
        expected=({base.write,base.address,base.value} ==
                  {candidate.write,candidate.address,candidate.value});
        same=base.compare(candidate,cmp);
        rendered=candidate.sprint(printer);
        same_text=(rendered==reference_text);
        count=candidate.pack(bits,packer);
        if (bits.size()!=reference_bits.size() || count!=width) `uvm_fatal("WIDTH","width changed")
        stream="";
        same_bits=1;
        foreach (bits[i]) begin
          stream={stream,(bits[i] ? "1" : "0")};
          if (bits[i]!=reference_bits[i]) same_bits=0;
        end
        n_compare+=same; n_print+=same_text; n_pack+=same_bits;
        case(scenario)
          "fld-compare": actual=same;
          "fld-print":   actual=same_text;
          "fld-pack":    actual=same_bits;
        endcase
        if (actual!=expected) begin
          mismatches++;
          if (first_bad==0) first_bad=n;
        end
        $display("FLD_INPUT ns=%0d n=%0d edit=%s write=%0d addr=%0d value=%02h stamp=%02h",
                 $time,n,edit,candidate.write,candidate.address,candidate.value,candidate.stamp);
        $display("FLD_PRINT ns=%0d n=%0d text=%s",$time,n,rendered);
        $display("FLD_VIEW ns=%0d n=%0d equal=%0d text_equal=%0d packed_equal=%0d bits=%0d stream=%s",
                 $time,n,same,same_text,same_bits,width,stream);
        $display("FLD_CHECK ns=%0d n=%0d want=%0d got=%0d bad=%0d",$time,n,expected,actual,actual!=expected);
      end
      phase.drop_objection(this);
    endtask
    function void check_phase(uvm_phase phase);
      $display("RESULT rows=5 equal=%0d text_equal=%0d packed_equal=%0d bits=%0d mismatches=%0d first=%0d end_ns=%0d",
               n_compare,n_print,n_pack,width,mismatches,first_bad,$time);
      if (mismatches)
        `uvm_error("FLD_CHECK",$sformatf("field policy disagrees for %s",scenario))
    endfunction
  endclass
  initial run_test("field_test");
  initial #20ns $fatal(1,"WATCHDOG");
endmodule
