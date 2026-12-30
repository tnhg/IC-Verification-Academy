# Kết quả mô phỏng

Verilator 5.054, CHIPS Alliance UVM `5d72b66`. Log của mỗi lần chạy nằm ở `results/run_seed_<seed>.log`.

| Seed | Ghi | Đọc | Request đã kiểm tra | UVM_ERROR | UVM_FATAL |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 77 | 61 | 138 | 0 | 0 |
| 17 | 66 | 72 | 138 | 0 | 0 |
| 42 | 67 | 71 | 138 | 0 | 0 |

Mỗi lần chạy có 5 cạnh lên trong reset và 1 lần thử ghi khi reset đang bật.

## Kiểm tra khả năng phát hiện lỗi

Trên bản sao của DUT, thêm `if (req && we) mem[addr] <= wdata;` vào nhánh reset của `sync_memory.sv` và chạy seed 1.
Scoreboard báo lỗi `RDATA` tại địa chỉ 0 (cần `0x58`, nhận `0xA7`) và lỗi `HOLD` ở chu kỳ idle tiếp theo. Script trả mã lỗi 1.

Các số liệu trên lấy từ Verilator. Hai file gộp cho EDA Playground chưa được chạy trên VCS.
