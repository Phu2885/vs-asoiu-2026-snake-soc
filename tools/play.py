#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
play.py — интерактивный мост «клавиатура -> SoC (RTL в Icarus Verilog) -> терминал» (оценка 5).

Запуск (из корня проекта):
    python3 tools/play.py                 # Змейка (asm/snake.asm), управление W A S D или стрелки
    python3 tools/play.py washing         # стиральная машина (asm/washing.asm), пробел = «Старт»
    python3 tools/play.py snake --fps 30  # быстрее обновление (скорость игры в тактах не меняется)
    python3 tools/play.py --gui           # то же в окне pygame (pip3 install pygame), см. tools/play_gui.py

Что происходит. Скрипт при необходимости собирает программу ассемблером (tools/assembler.py) и
тестбенч (iverilog), затем запускает `vvp` и общается с ним через стандартные ввод/вывод:
каждый кадр (по умолчанию 1/20 с) скрипт посылает один символ — нажатую клавишу или '.', а тестбенч
tb/tb_play.v выставляет её на вход KEYS, гоняет процессор 1280 тактов (= 5 тиков = 1/20 с «модельного»
времени при 100 тиках в секунду) и отвечает строкой «F <VRAM> <LED> <TICK>». Скрипт рисует кадр
в терминале ANSI-цветами. Процессор — именно RTL из rtl/*.v; Python ничего не знает о правилах игры.

Режимы без терминала (для проверок):  --keys "dddwww..." — по символу на кадр, затем --extra N кадров
без клавиш; печатает итоговый кадр (и все кадры с --print-frames); --fps 0 — без пауз.
"""
import argparse, collections, os, select, subprocess, sys, time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))

PROGRAMS = {
    "snake":   dict(asm="asm/snake.asm",   title="ЗМЕЙКА",            leds="счёт (длина − 3)"),
    "washing": dict(asm="asm/washing.asm", title="СТИРАЛЬНАЯ МАШИНА",  leds="этапы"),
}
WASHING_LABELS = ["налив", "стирка", "слив", "отжим", "", "", "", "готово"]
X_PATTERN = 0x8142241818244281                       # картинка «X» на экране конца игры


# ------------------------------- сборка ---------------------------------------
def newer(src, dst):
    return not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst)


def build(prog):
    from assembler import assemble_file
    asm_path = os.path.join(ROOT, PROGRAMS[prog]["asm"])
    prefix = asm_path[:-4]
    if newer(asm_path, prefix + ".bin") or newer(os.path.join(ROOT, "tools/assembler.py"), prefix + ".bin"):
        a, rom, ram = assemble_file(asm_path, prefix)
        print("ассемблер: %s -> %d слов кода" % (PROGRAMS[prog]["asm"], len(rom)), file=sys.stderr)
    rtl = [os.path.join(ROOT, "rtl", f) for f in sorted(os.listdir(os.path.join(ROOT, "rtl"))) if f.endswith(".v")]
    tb = os.path.join(ROOT, "tb", "tb_play.v")
    vvp = os.path.join(ROOT, "sim", "out", "tb_play.vvp")
    os.makedirs(os.path.dirname(vvp), exist_ok=True)
    if any(newer(s, vvp) for s in rtl + [tb]):
        print("iverilog: сборка RTL + tb_play.v", file=sys.stderr)
        subprocess.run(["iverilog", "-g2012", "-o", vvp, tb] + rtl, check=True, cwd=ROOT)
    return vvp, prefix


class Sim:
    """Запущенный vvp: send(ch) -> (vram, led, tick)."""
    def __init__(self, vvp, prefix, cpf):
        args = ["vvp", vvp, "+rom=" + os.path.relpath(prefix + ".bin", ROOT), "+cpf=%d" % cpf]
        if os.path.exists(prefix + ".data.bin"):
            args.append("+ram=" + os.path.relpath(prefix + ".data.bin", ROOT))
        self.apple = None
        self.p = subprocess.Popen(args, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL)
        while True:                                   # ждём READY (предупреждения $readmemb пропускаем)
            ln = self.p.stdout.readline()
            if not ln:
                raise RuntimeError("vvp завершился при запуске")
            if ln.startswith(b"READY"):
                break

    def send(self, ch):
        try:
            self.p.stdin.write(ch.encode())
            self.p.stdin.flush()
        except BrokenPipeError:
            raise RuntimeError("симулятор остановился")
        while True:
            ln = self.p.stdout.readline()
            if not ln:
                raise RuntimeError("симулятор остановился")
            if ln.startswith(b"F "):
                f = ln.split()
                self.apple = int(f[4], 16) if len(f) > 4 else None   # ячейка яблока (RAM[6] змейки)
                return int(f[1], 16), int(f[2], 16), int(f[3], 16)

    def close(self):
        try:
            self.p.stdin.write(b"q"); self.p.stdin.flush()
        except Exception:
            pass
        try:
            self.p.wait(timeout=2)
        except Exception:
            self.p.kill()


# ------------------------------- рисование ------------------------------------
def render(prog, vram, led, tick, frame, note="", ansi=True, apple=None):
    on  = "\x1b[48;5;46m  \x1b[0m" if ansi else "██"
    apple_px = "\x1b[48;5;196m  \x1b[0m" if ansi else "◆◆"
    off = "\x1b[48;5;236m  \x1b[0m" if ansi else "··"
    if ansi and vram == X_PATTERN:
        on = "\x1b[48;5;196m  \x1b[0m"
    lines = ["  %s   (16-битное ядро + MMIO, RTL в Icarus)" % PROGRAMS[prog]["title"], ""]
    if prog == "snake":
        lines.append("  ┌" + "──" * 8 + "┐")
        for y in range(8):
            row = (vram >> (8 * y)) & 0xFF
            lines.append("  │" + "".join(
                (apple_px if apple == 8 * y + x and vram != X_PATTERN else on) if row >> x & 1 else off
                for x in range(8)) + "│")
        lines.append("  └" + "──" * 8 + "┘")
        lines.append("")
    on_led, off_led = ("\x1b[92m●\x1b[0m", "\x1b[90m○\x1b[0m") if ansi else ("*", ".")
    lines.append("  LED: " + " ".join(on_led if led >> b & 1 else off_led for b in range(7, -1, -1)) +
                 "   = %3d" % led)
    if prog == "washing":
        lines.append("  этапы: " + ", ".join("%s %s" % (WASHING_LABELS[b], "●" if led >> b & 1 else "○")
                                         for b in (0, 1, 2, 3, 7)))
    lines.append("  TICK = %5d (%.2f с),  кадр %d" % (tick, tick / 100.0, frame))
    lines.append("")
    if prog == "snake":
        lines.append("  W A S D / стрелки — ход, q — выход;  в конце игры любая клавиша начинает новую")
    else:
        lines.append("  пробел — «Старт»/«Отмена», q — выход")
    lines.append("  " + note)
    return lines


# ---------------------------- ввод с клавиатуры -------------------------------
CYR = {"ц": "w", "ф": "a", "ы": "s", "в": "d", "й": "q"}      # русская раскладка


def parse_keys(data):
    """Байты терминала -> символы протокола ('w','a','s','d',' ') и 'q'."""
    s = data.decode("utf-8", "ignore") if isinstance(data, bytes) else data
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\x1b" and s[i + 1:i + 2] == "[" and i + 2 < len(s):
            out.append({"A": "w", "B": "s", "C": "d", "D": "a"}.get(s[i + 2], "."))
            i += 3
            continue
        ch = c.lower()
        ch = CYR.get(ch, ch)
        if ch in "wasd ":
            out.append(ch)
        elif ch in "xk\r":
            out.append(" ")
        elif ch in "q\x03\x04":
            out.append("q")
        elif ch == "\x1b":
            out.append("q")
        i += 1
    return out


def play_tty(args, sim, prog):
    import termios, tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    queue = collections.deque(maxlen=4)
    frame, period = 0, (1.0 / args.fps)
    out = sys.stdout
    try:
        tty.setcbreak(fd)
        out.write("\x1b[?1049h\x1b[?25l\x1b[2J")
        nxt = time.monotonic()
        while True:
            # забираем всё, что нажато к началу кадра
            while select.select([fd], [], [], 0)[0]:
                chunk = os.read(fd, 64)
                if not chunk:
                    break
                for k in parse_keys(chunk):
                    if k == "q":
                        return
                    queue.append(k)
            ch = queue.popleft() if queue else "."
            vram, led, tick = sim.send(ch)
            frame += 1
            out.write("\x1b[H" + "\n".join(l + "\x1b[K" for l in render(prog, vram, led, tick, frame, apple=sim.apple)) + "\n")
            out.flush()
            nxt += period
            dt = nxt - time.monotonic()
            if dt > 0:
                time.sleep(dt)
            else:
                nxt = time.monotonic()
    finally:
        out.write("\x1b[?25h\x1b[?1049l")
        out.flush()
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def play_headless(args, sim, prog):
    keys = args.keys + "." * args.extra
    last = None
    for n, ch in enumerate(keys, 1):
        last = sim.send(ch if ch in "wasd x" else ".")
        if args.print_frames:
            print("F %016x %02x %04x" % last)
    vram, led, tick = last
    print("\n".join(render(prog, vram, led, tick, len(keys), ansi=False, apple=sim.apple)))
    return last


def main():
    ap = argparse.ArgumentParser(description="Интерактивный мост клавиатура -> SoC -> терминал")
    ap.add_argument("prog", nargs="?", default="snake", choices=sorted(PROGRAMS))
    ap.add_argument("--fps", type=float, default=20.0, help="кадров в секунду (по умолчанию 20; 0 — без пауз)")
    ap.add_argument("--keys", help="без терминала: по символу на кадр (w a s d пробел, '.' — нет клавиши)")
    ap.add_argument("--extra", type=int, default=0, help="после --keys ещё столько кадров без клавиш")
    ap.add_argument("--print-frames", action="store_true", help="с --keys: печатать все кадры")
    ap.add_argument("--gui", action="store_true", help="графическое окно pygame вместо терминала")
    ap.add_argument("--mono", action="store_true", help="с --gui: не подсвечивать яблоко (чистая одноцветная матрица)")
    args = ap.parse_args()
    fps_eff = args.fps if args.fps > 0 else 20.0
    cpf = int(round(25600 / fps_eff))             # 100 тиков/с * 256 тактов/тик / fps
    vvp, prefix = build(args.prog)
    sim = Sim(vvp, prefix, cpf)
    try:
        if args.keys is not None:
            play_headless(args, sim, args.prog)
        elif args.gui:
            try:
                import play_gui
                import pygame  # noqa: F401
            except ImportError:
                sys.exit("для окна нужен pygame:  pip3 install pygame   (терминальный режим работает и без него:"
                         "  python3 tools/play.py)")
            info = dict(title=PROGRAMS[args.prog]["title"], x_pattern=X_PATTERN)
            play_gui.run(sim, info, args.prog, fps=fps_eff, mono=args.mono)
        else:
            if not sys.stdin.isatty():
                sys.exit("нужен терминал (stdin не tty); для проверок используйте --keys")
            args.fps = fps_eff
            play_tty(args, sim, args.prog)
    except RuntimeError as e:
        sys.exit("ошибка: %s" % e)
    finally:
        sim.close()


if __name__ == "__main__":
    main()
