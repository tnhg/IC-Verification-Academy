"""Predict each APB event and the model state without reading simulator output."""
PKG="<uvm>/xlnx_uvm_package.sv"
# APB address and write data. None denotes a read. Times are derived from the fixed edges.
SEQ=((15,0x11223344),(12,None),(0,1),(0,7),(12,0xfeedface),
     (12,None),(12,0x55667788),(0,7),(12,None),(12,None))


def expected(mode):
    align=int(mode!="alias")
    guard=int(mode not in ("busy","quiet"))
    check=int(mode!="quiet")
    sync=int(mode!="reset")
    rows=[f"PRED_START case={mode} normalize={align} guard={guard} check={check} sync={sync}",
          "PRED_RESET ns=2 index=1 sync=1 before=00000000 after=00000000"]
    hardware=mirror=enabled=until=pub=errors=stale_count=0
    for n,(addr,wdata) in enumerate(SEQ,1):
        if n==9:
            # A reset is external to APB, and can abort the in-flight operation.
            enabled=until=hardware=0
            old=mirror
            if sync:mirror=0
            rows.append(f"PRED_RESET ns=188 index=2 sync={sync} before={old:08x} after={mirror:08x}")
        ns=45+20*(n-1)+(20 if n>=9 else 0)
        wr=int(wdata is not None)
        busy=int(ns<=until)
        idx=addr//4
        if idx==0 and wr:
            if enabled and not busy and wdata&2:until=ns+30
            enabled=wdata&1
        if idx==3 and wr and not busy:hardware=wdata
        data=wdata if wr else hardware
        old=mirror
        stale=int(not wr and old!=data)
        stale_count+=stale
        rows.append(f"PRED_PIN ns={ns} n={n} wr={wr} addr={addr:02x} data={data:08x} ready=1 err=0 busy={busy} before={old:08x} stale={stale}")
        offset=idx*4 if align else addr
        rows.append(f"PRED_MAP n={n} addr={offset:02x} data={data:08x}")
        hit=int(offset==12)
        if hit:
            # get_check_on_read is consulted before the user pre_predict hook.
            if stale and check:
                errors+=1
                rows.extend([
                    f'UVM_ERROR {PKG}(30835) @ {ns*1000}: reporter [RegModel] Register "sram.wdata" value read from DUT (0x{data:016x}) does not match mirrored value (0x{old:016x})',
                    f"UVM_INFO {PKG}(30846) @ {ns*1000}: reporter [RegModel] Field payload (sram.wdata[31:0]) mismatch read=32'h{data:x} mirrored=32'h{old:x} "])
            keep=int(wr and busy and guard)
            value=old if keep else data
            rows.append(f"PRED_HOOK n={n} raw={data:08x} keep={keep} value={value:08x} before={old:08x}")
            mirror=value
            pub+=1
            rows.append(f"PRED_PUB n={n} wr={wr} value={value:08x} mirror={mirror:08x}")
        rows.append(f"PRED_AFTER n={n} published={hit} after={mirror:08x}")

    rows.extend([
        f"PRED_END pins=10 hooks={pub} published={pub} stale_reads={stale_count} errors={errors} final={mirror:08x}",
        f"UVM_INFO {PKG}(19968) @ 246000: reporter [TEST_DONE] 'run' phase is ready to proceed to the 'extract' phase",
        f"UVM_INFO {PKG}(13673) @ 246000: reporter [UVM/REPORT/SERVER] ",
        "--- UVM Report Summary ---","","** Report counts by severity",
        f"UVM_INFO :    {4+errors}","UVM_WARNING :    0",f"UVM_ERROR :    {errors}","UVM_FATAL :    0",
        "** Report counts by id","[RNTST]     1"])
    if errors:rows.append(f"[RegModel]     {errors*2}")
    rows.extend(["[TEST_DONE]     1","[UVM/COMP/NAMECHECK]     1","[UVM/RELNOTES]     1","",
                 f'$finish called at time : 246 ns : File "{PKG}" Line 18699',"exit"])
    return rows,f"PASS {mode} | APB=10 published={pub} stale_reads={stale_count} UVM_ERROR={errors} final={mirror:08x}"
