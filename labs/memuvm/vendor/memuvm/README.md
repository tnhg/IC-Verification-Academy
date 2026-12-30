# UVM verification cho RAM đồng bộ 16 × 8 bit

RAM có một cổng đọc/ghi. Driver đặt request ở cạnh xuống, DUT xử lý ở cạnh lên và monitor lấy mẫu phản hồi sau 1 ps. [Scoreboard](tb/mem_pkg.sv) so sánh `rdata` với mảng 16 byte, kiểm tra `rvalid` và phát hiện dữ liệu thay đổi trong chu kỳ idle hoặc ghi.

## Chạy với Verilator

Cần Verilator, trình biên dịch C++, Bash, Make, Git và ripgrep. [Cấu hình UVM](DEPENDENCIES.md) dùng bản của CHIPS Alliance.

```bash
make setup
make run SEED=1
make seed SEED=17
make seed SEED=42
```

`make setup` tải UVM một lần. Nếu đã có thư viện, đặt `UVM_HOME` trỏ tới thư mục chứa `src/uvm_pkg.sv`. Sau khi sửa RTL hoặc testbench, dùng `make run` để biên dịch lại.

Mỗi seed có **138 request** gồm 16 lần ghi, 16 lần đọc, 4 thao tác ghi đè và đọc lại địa chỉ biên, 100 thao tác ngẫu nhiên và 2 lần đọc sau reset.

Trong reset, driver thử ghi giá trị đảo bit vào địa chỉ 0. Lần ghi này phải bị bỏ qua nên được đếm riêng. Sau reset, hai ô 0 và 15 phải giữ giá trị cũ. Xem [đặc tả](SPEC.md), [test plan](TESTPLAN.md) và [kết quả](results/VALIDATION.md).

## EDA Playground

Chọn SystemVerilog, VCS và UVM trên [EDA Playground](https://www.edaplayground.com/). Dán [design.sv](eda_playground/design.sv) và [testbench.sv](eda_playground/testbench.sv) vào hai ô tương ứng. Chạy `make export` để tạo lại hai file này từ `rtl/` và `tb/`.
