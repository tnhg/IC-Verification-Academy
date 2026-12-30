  // The legacy_stamp declaration comes from fieldlab. All classes have
  // the same 8-bit field, the same name and no user data-method hooks.
  `define DECL_STAMP(TYPE, FLAGS) \
  class TYPE extends uvm_object; \
    bit [7:0] stamp; \
    `uvm_object_utils_begin(TYPE) \
      `uvm_field_int(stamp, FLAGS) \
    `uvm_object_utils_end \
    function new(string name="probe"); \
      super.new(name); \
    endfunction \
  endclass

  `DECL_STAMP(explicit_stamp, (UVM_DEFAULT | UVM_NOCOMPARE))
  `DECL_STAMP(default_stamp, UVM_DEFAULT)
  `DECL_STAMP(compare_stamp, UVM_COMPARE)
  `DECL_STAMP(copy_stamp, UVM_COPY)
  `DECL_STAMP(zero_stamp, 0)
  `undef DECL_STAMP

  class empty_stamp extends uvm_object;
    `uvm_object_utils(empty_stamp)
    function new(string name="probe");
      super.new(name);
    endfunction
  endclass

  // Compare and pack BEFORE copying. The destination is deliberately
  // pre-filled, so a skipped copy is visible as cc, not an ambiguous 00.
  `define CHECK_STAMP(TYPE) \
    begin \
      TYPE a=new(), b=new(); \
      bit equal, stream[]; \
      int bits; \
      a.stamp = 'h5a; \
      b.stamp = 'hcc; \
      equal = a.compare(b); \
      bits = a.pack(stream); \
      b.copy(a); \
      $display("FB_FLAG kind=%s source=%02h start=cc equal=%0d copied=%02h bits=%0d size=%0d delta=%0d", \
               `"TYPE`",a.stamp,equal,b.stamp,bits,stream.size(),bits-base); \
    end

  // The original SPI irq_item has its own do_compare time tolerance.
  // The second type is a teaching variant, explicitly enabling operations
  // on time_val and then masking compare only. It is not an upstream fix.
  `define CHECK_IRQ(TYPE, EXTRA) \
    begin \
      TYPE a=new(), b=new(); \
      bit before_copy, after_copy; \
      a.time_val=2_000_001+EXTRA; b.time_val=1; \
      a.asserted=1; b.asserted=1; \
      before_copy=a.compare(b); \
      b.asserted=0; \
      b.copy(a); \
      after_copy=a.compare(b); \
      $display("FB_IRQ kind=%s tol=%0d source=%0d start=1 before=%0d copied=%0d asserted=%0d after=%0d", \
               `"TYPE`",a.timestamp_tolerance,a.time_val,before_copy,b.time_val,b.asserted,after_copy); \
    end

  function automatic void migration_probe();
    empty_stamp empty=new();
    bit stream[];
    int base;
    base=empty.pack(stream);
    $display("FB_BASE version=%s bits=%0d size=%0d",uvm_revision_string(),base,stream.size());
    `CHECK_STAMP(legacy_stamp)
    `CHECK_STAMP(explicit_stamp)
    `CHECK_STAMP(default_stamp)
    `CHECK_STAMP(compare_stamp)
    `CHECK_STAMP(copy_stamp)
    `CHECK_STAMP(zero_stamp)
    `CHECK_IRQ(irq_item, 0)
    `CHECK_IRQ(irq_item, 1)
    `CHECK_IRQ(explicit_irq, 0)
    `CHECK_IRQ(explicit_irq, 1)
  endfunction
  `undef CHECK_STAMP
  `undef CHECK_IRQ
