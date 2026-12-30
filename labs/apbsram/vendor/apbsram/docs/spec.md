# APB register block + SRAM controller: specification

## Interface (APB3 slave)
PCLK, PRESETn (active low, asynchronous assert), PSEL, PENABLE, PWRITE,
PADDR[7:0] (byte address), PWDATA[31:0], PRDATA[31:0], PREADY, PSLVERR.
No PSTRB. PREADY is always 1 (zero wait states). The SRAM operation latency is internal.

## Register map (32-bit, word aligned)
| Offset | Name   | Access | Description |
|--------|--------|--------|-------------|
| 0x00   | CTRL   | RW     | [0] EN, [1] START (write 1 to start; self-clearing, reads 0), [2] WR (1 = write op, 0 = read op) |
| 0x04   | STATUS | RO/W1C | [0] BUSY (RO), [1] DONE (write 1 to clear), [2] ERR (write 1 to clear) |
| 0x08   | ADDR   | RW     | [9:0] SRAM word address; bits [31:10] are not implemented and read 0 |
| 0x0C   | WDATA  | RW     | data to write to the SRAM |
| 0x10   | RDATA  | RO     | data read from the SRAM by the last read operation |
| 0x14   | ID     | RO     | constant 0xAB1E0001 |

Reset values: all registers 0, except ID.

## Behaviour
1. START written as 1 while EN=1 and BUSY=0 begins an operation. BUSY=1 for exactly 3 clock cycles, then BUSY=0 and DONE=1.
   A write op stores WDATA at SRAM[ADDR]. A read op loads SRAM[ADDR] into RDATA when it completes.
2. START written as 1 while EN=0 or BUSY=1 sets ERR and starts nothing.
3. Writes to ADDR, WDATA and CTRL.WR while BUSY=1 are ignored (no PSLVERR).
4. If DONE would be set and cleared in the same cycle, set wins.
5. Access to an offset above 0x14, or a write to RDATA or ID: PSLVERR=1 during the access phase,
   the write is ignored, and a read returns 0.
6. SRAM: 1024 x 32 bits. Contents are not reset, and reads of never-written words are not checked.
7. PADDR[1:0] are ignored: every access is treated as word aligned.
8. START is judged against the value of EN before the write. Writing EN=1 and START=1 together while EN was 0 sets ERR and starts nothing.
9. BUSY is 1 for the three clock cycles after the START write is accepted. DONE becomes 1 in the cycle after BUSY falls.
10. A read that signals PSLVERR returns 0.
