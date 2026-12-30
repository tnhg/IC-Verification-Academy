@echo off
REM ===========================================================================
REM  run.bat -- batch simulation with Intel FPGA ModelSim ASE
REM
REM    run.bat        -> console mode, prints the PASS/FAIL summary
REM    run.bat gui    -> opens the ModelSim GUI with waveforms
REM ===========================================================================

set MSIM=C:\intelFPGA_pro\21.2\modelsim_ase\win32aloem

cd /d "%~dp0"

if /i "%1"=="gui" (
    "%MSIM%\vsim.exe" -do run.do
) else (
    "%MSIM%\vsim.exe" -c -do run.do
)
