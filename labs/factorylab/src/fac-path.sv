// The actual bank name passed to create is "env_h".
function void check_path();
  by_type(); // and_tester -> add_tester
  // by_path uses set_inst_override(target, relative_path, this).
  if (fault) by_path(mul_tester::get_type(), "env.left");
  else       by_path(mul_tester::get_type(), "env_h.left");
  // Request and_tester for ctrl under this, then left and right under env_h.
  create_three();
endfunction
