// Two storage bytes, but only twelve payload bits.
function int clock_count(int bytes_available, int valid_bits);
  if (fault && scenario == "pck-align")
    return 8 * bytes_available;
  return valid_bits;
endfunction
