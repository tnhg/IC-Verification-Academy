// Classroom variant of VladimirB5 irq_item. See labs/uvm/spi/LICENSE (MIT).
package explicit_pkg;
  timeunit 1ps;
  timeprecision 1ps;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
class explicit_irq extends uvm_object;
  // Data fields
  bit asserted;
  bit deaserted;
  time time_val;

  time timestamp_tolerance = 2us;

  `uvm_object_utils_begin(explicit_irq)
    `uvm_field_int(asserted, UVM_DEFAULT)
    `uvm_field_int(deaserted, UVM_DEFAULT)
    `uvm_field_int(time_val, (UVM_DEFAULT | UVM_NOCOMPARE))
  `uvm_object_utils_end

  function new(string name = "explicit_irq");
    super.new(name);
  endfunction

  virtual function string convert2string();

    return $sformatf(
      "asserted=%b deaserted=%b time_val=%t",
      asserted, deaserted, time_val
    );
  endfunction

  virtual function bit do_compare(uvm_object rhs, uvm_comparer comparer);
    explicit_irq m_explicit_irq;

    if (!$cast(m_explicit_irq, rhs))
      return 0;

    if (m_explicit_irq.asserted != asserted)
      return 0;

    if (m_explicit_irq.deaserted != deaserted)
      return 0;

    if (m_explicit_irq.time_val > time_val) begin
      if ((m_explicit_irq.time_val - time_val) > timestamp_tolerance)
        return 0;
    end else begin
      if ((time_val - m_explicit_irq.time_val) > timestamp_tolerance)
        return 0;
    end

    return 1;
  endfunction
endclass

endpackage
