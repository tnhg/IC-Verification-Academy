// ctrl uses the type rule. Under env_h, left needs MUL and right needs XOR.
function void check_order();
  by_type(); // and_tester -> add_tester
  if (fault) begin
    by_path(xor_tester::get_type(), "env_h.*");
    by_path(mul_tester::get_type(), "env_h.left");
  end else begin
    by_path(mul_tester::get_type(), "env_h.left");
    by_path(xor_tester::get_type(), "env_h.*");
  end
  // Request and_tester for ctrl under this, then left and right under env_h.
  create_three();
endfunction
