`ifdef FORMAL
    always @(posedge clk) begin
        c0_cold: cover(rst_n && $past(rst_n && state[0] == ST_I && cpu_read[0] && !other_has_line[0]));
        c0_shared: cover(rst_n && $past(rst_n && state[0] == ST_I && cpu_read[0] && other_has_line[0]));
        c0_write_I: cover(rst_n && $past(rst_n && state[0] == ST_I && cpu_write[0]));
        c0_write_S: cover(rst_n && $past(rst_n && state[0] == ST_S && cpu_write[0]));
        c0_write_E: cover(rst_n && $past(rst_n && state[0] == ST_E && cpu_write[0]));
        c0_write_M: cover(rst_n && $past(rst_n && state[0] == ST_M && cpu_write[0]));
        c0_invalidate_I: cover(rst_n && $past(rst_n && state[0] == ST_I && snoop_readex_in[0]));
        c0_invalidate_S: cover(rst_n && $past(rst_n && state[0] == ST_S && snoop_readex_in[0]));
        c0_invalidate_E: cover(rst_n && $past(rst_n && state[0] == ST_E && snoop_readex_in[0]));
        c0_invalidate_M: cover(rst_n && $past(rst_n && state[0] == ST_M && snoop_readex_in[0]));
        c0_downgrade_E: cover(rst_n && $past(rst_n && state[0] == ST_E && snoop_read_in[0]));
        c0_downgrade_M: cover(rst_n && $past(rst_n && state[0] == ST_M && snoop_read_in[0]));
        c1_cold: cover(rst_n && $past(rst_n && state[1] == ST_I && cpu_read[1] && !other_has_line[1]));
        c1_shared: cover(rst_n && $past(rst_n && state[1] == ST_I && cpu_read[1] && other_has_line[1]));
        c1_write_I: cover(rst_n && $past(rst_n && state[1] == ST_I && cpu_write[1]));
        c1_write_S: cover(rst_n && $past(rst_n && state[1] == ST_S && cpu_write[1]));
        c1_write_E: cover(rst_n && $past(rst_n && state[1] == ST_E && cpu_write[1]));
        c1_write_M: cover(rst_n && $past(rst_n && state[1] == ST_M && cpu_write[1]));
        c1_invalidate_I: cover(rst_n && $past(rst_n && state[1] == ST_I && snoop_readex_in[1]));
        c1_invalidate_S: cover(rst_n && $past(rst_n && state[1] == ST_S && snoop_readex_in[1]));
        c1_invalidate_E: cover(rst_n && $past(rst_n && state[1] == ST_E && snoop_readex_in[1]));
        c1_invalidate_M: cover(rst_n && $past(rst_n && state[1] == ST_M && snoop_readex_in[1]));
        c1_downgrade_E: cover(rst_n && $past(rst_n && state[1] == ST_E && snoop_read_in[1]));
        c1_downgrade_M: cover(rst_n && $past(rst_n && state[1] == ST_M && snoop_read_in[1]));
        c2_cold: cover(rst_n && $past(rst_n && state[2] == ST_I && cpu_read[2] && !other_has_line[2]));
        c2_shared: cover(rst_n && $past(rst_n && state[2] == ST_I && cpu_read[2] && other_has_line[2]));
        c2_write_I: cover(rst_n && $past(rst_n && state[2] == ST_I && cpu_write[2]));
        c2_write_S: cover(rst_n && $past(rst_n && state[2] == ST_S && cpu_write[2]));
        c2_write_E: cover(rst_n && $past(rst_n && state[2] == ST_E && cpu_write[2]));
        c2_write_M: cover(rst_n && $past(rst_n && state[2] == ST_M && cpu_write[2]));
        c2_invalidate_I: cover(rst_n && $past(rst_n && state[2] == ST_I && snoop_readex_in[2]));
        c2_invalidate_S: cover(rst_n && $past(rst_n && state[2] == ST_S && snoop_readex_in[2]));
        c2_invalidate_E: cover(rst_n && $past(rst_n && state[2] == ST_E && snoop_readex_in[2]));
        c2_invalidate_M: cover(rst_n && $past(rst_n && state[2] == ST_M && snoop_readex_in[2]));
        c2_downgrade_E: cover(rst_n && $past(rst_n && state[2] == ST_E && snoop_read_in[2]));
        c2_downgrade_M: cover(rst_n && $past(rst_n && state[2] == ST_M && snoop_read_in[2]));
    end
`endif
