// ctrl must keep AND. Both later creations must use the ADD override.
function void check_type();
  ctrl = and_tester::type_id::create("ctrl", this);
  show(ctrl);
  by_type(); // and_tester -> add_tester
  if (fault) begin
    left = new("left", env_h);
    show(left, "new");
  end else begin
    left = and_tester::type_id::create("left", env_h);
    show(left);
  end
  right = and_tester::type_id::create("right", env_h);
  show(right);
endfunction
