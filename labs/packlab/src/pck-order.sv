// XSim UVM 1.2. The same policy is used for both pack and unpack.
function void configure(uvm_packer policy);
  policy.use_metadata = 0;
  policy.big_endian = !(fault && scenario == "pck-order");
endfunction
