// Direction has already consumed one bit. Both branches consume eleven more.
function void read_fields(uvm_packer packer);
  if (swap_rx) begin
    value = packer.unpack_field_int(8);
    address = packer.unpack_field_int(3);
  end else begin
    address = packer.unpack_field_int(3);
    value = packer.unpack_field_int(8);
  end
endfunction
