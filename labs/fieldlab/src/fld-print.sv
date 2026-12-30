// Baseline: address uses UVM_DEFAULT.
// Baseline: stamp uses UVM_DEFAULT | UVM_NOCOMPARE | UVM_NOPRINT | UVM_NOPACK.
// Fault: the address disappears from sprint(), but compare() still uses it.
class print_item extends command;
  `uvm_object_utils_begin(print_item)
    `uvm_field_int(write, UVM_DEFAULT)
    `uvm_field_int(address, (UVM_DEFAULT | UVM_NOPRINT))
    `uvm_field_int(value, UVM_DEFAULT)
    `uvm_field_int(stamp, (UVM_DEFAULT | UVM_NOCOMPARE | UVM_NOPRINT | UVM_NOPACK))
  `uvm_object_utils_end
  function new(string name="tx");
    super.new(name);
  endfunction
endclass
