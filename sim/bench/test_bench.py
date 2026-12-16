import time
import cocotb
from cocotb.triggers import Timer

@cocotb.test()
async def bench(dut):
    dut.rst.value = 1
    await Timer(30, "ns")
    dut.rst.value = 0
    for per_frame in (1000, 5000, 20000):
        frames = max(5, 600000 // per_frame)
        t = time.time()
        for _ in range(frames):
            await Timer(per_frame * 10, "ns")                 # 10 нс на такт
            _ = int(dut.dut.core.u_pc.pc.value)               # чтение состояния раз в кадр
        dt = time.time() - t
        dut._log.info(f"BENCH verilog-clock {per_frame:>5} cycles/frame: {frames*per_frame/dt:.0f} cycles/s, {frames/dt:.0f} frames/s (sim only)")
