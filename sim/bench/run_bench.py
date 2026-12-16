"""Замер скорости симуляции Icarus + cocotb (pip install cocotb).
Запуск из корня проекта:  PYTHONPATH=sim/bench python3 sim/bench/run_bench.py
Результат (песочница, 2 vCPU): такт из cocotb.Clock ~55 тыс. тактов/с,
такт из Verilog (wrap.v) ~400 тыс. тактов/с."""
from pathlib import Path
from cocotb_tools.runner import get_runner
proj = Path(__file__).resolve().parents[2]
r = get_runner("icarus")
r.build(sources=sorted(str(p) for p in (proj/"rtl").glob("*.v")) + [str(proj/"sim/bench/wrap.v")],
        hdl_toplevel="wrap", build_dir=str(proj/"sim/out/bench_build"), always=True, timescale=("1ns","1ps"))
r.test(hdl_toplevel="wrap", test_module="test_bench", test_dir=str(proj/"sim/bench"),
       build_dir=str(proj/"sim/out/bench_build"))
