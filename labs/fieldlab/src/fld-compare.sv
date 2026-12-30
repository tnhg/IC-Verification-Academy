// Baseline: address uses UVM_DEFAULT.
// Baseline: stamp uses UVM_DEFAULT | UVM_NOCOMPARE | UVM_NOPRINT | UVM_NOPACK.
// Fault: also exclude the address from compare().
class compare_item extends command;
  `uvm_object_utils_begin(compare_item)
    `uvm_field_int(write, UVM_DEFAULT)
    `uvm_field_int(address, (UVM_DEFAULT | UVM_NOCOMPARE))
    `uvm_field_int(value, UVM_DEFAULT)
    `uvm_field_int(stamp, (UVM_DEFAULT | UVM_NOCOMPARE | UVM_NOPRINT | UVM_NOPACK))
  `uvm_object_utils_end
  function new(string name="tx");
    super.new(name);
  endfunction
endclass
