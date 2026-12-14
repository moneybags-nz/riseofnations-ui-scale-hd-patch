"""Exercise the game's real string, font selection, buffer and layout code."""
import base64
import json
import struct

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, x86_const as r

import build
import hd_counters as hud


def exercise(delta):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    files = json.loads((build.OUT / "patch.json").read_text(encoding="ascii"))["files"]
    for item in files:
        if item["path"] not in (build.EXE, build.DLL):
            continue
        original = build.original(item["path"])
        data = bytearray(original)
        for block in item["hd"]["blocks"]:
            payload = base64.b64decode(block["data"])
            i = block["offset"]
            data[i:i + len(payload)] = payload
        assert build.digest(data) == item["hd"]["patched"]
        with pefile.PE(data=bytes(data), fast_load=True) as p:
            if item["path"] == build.EXE:
                # Leave the main HUD's population, cities and rare resource
                # totals and their aligned widths on the native path.
                for site in (0x8102C9, 0x81032C, 0x80FF06, 0x80FF69, 0x80F1DC, 0x80F228):
                    i = p.get_offset_from_rva(site - p.OPTIONAL_HEADER.ImageBase)
                    assert data[i:i+5] == original[i:i+5]
            p.parse_data_directories(directories=[5])
            base = p.OPTIONAL_HEADER.ImageBase + delta
            cpu.mem_map(base, p.OPTIONAL_HEADER.SizeOfImage)
            cpu.mem_write(base, p.get_memory_mapped_image(ImageBase=base))

    cpu.mem_map(0, 4096)
    cpu.mem_map(0x3000000, 0x20000)
    graph, surface, face, font, fonts = 0x3000000, 0x3001000, 0x3002000, 0x3003000, 0x3004000
    strings, source, stack = 0x3005000, 0x3008000, 0x301E000
    screen, family = 0xED8010 + delta, 0xED8160 + delta
    reg, setreg = cpu.reg_read, cpu.reg_write

    def put(at, *values):
        cpu.mem_write(at, struct.pack("<" + "I"*len(values), *values))

    def get(at):
        return struct.unpack("<I", cpu.mem_read(at, 4))[0]

    def string(at, text):
        raw = (text + "\0").encode("utf-16le")
        cpu.mem_write(at + 32, raw)
        cpu.mem_write(at, struct.pack("<IHHHBBII", at+32, len(text), 0, len(text), 1, 0, 0, 0))

    def read_string(at):
        ptr, _, offset, length = struct.unpack("<IHHH", cpu.mem_read(at, 10))
        return cpu.mem_read(ptr + 2*offset, 2*length).decode("utf-16le")

    put(0x100FB360 + delta, graph)
    put(0xE335A0 + delta, graph)
    put(screen + 0x30, surface)
    put(screen + 0x7C, 1, 2, 3)
    put(surface, 0x100E5C78 + delta)
    put(family + 0xC, 2)
    put(family + 0x18, fonts)
    put(fonts + 0x28, 0, 14, 1)
    put(fonts + 0x34 + 0x28, font, 12, 1)
    put(font, face)
    put(face, 0x100E596C + delta)
    put(face + 0x17C, 14)
    put(face + 0x194, 0x3F800000)
    put(0xC06378 + delta, strings)
    put(strings + 0x10, strings + 0x100)
    string(strings + 0x18C0, "<icon")
    # The test strings only contain figures and signs, never markup. Simulate
    # the CRT's wcsstr import returning null for the inline icon marker.
    put(0xAC5430 + delta, 0x3009000)
    cpu.mem_write(0x3009000, b"\x31\xc0\xc3")
    before = cpu.mem_read(screen, 0x110)
    drawn = []

    def advance(text):
        return sum(3 if char == "/" else 7 for char in text)

    # Stub the final font width and GPU submission. The game's
    # FontFamily::get, Buffer::write and D3D11GLBuffer::write_text run as shipped.
    def metrics(uc, addr, length, user):
        sp = reg(r.UC_X86_REG_ESP)
        assert reg(r.UC_X86_REG_ECX) == face
        if addr == 0x10027430 + delta:
            text = read_string(get(sp+4))
            assert get(sp+8) == len(text) and get(sp+12) == 0
            setreg(r.UC_X86_REG_EAX, advance(text))
        else:
            assert get(sp+4) == surface
            text = read_string(get(sp+16))
            assert get(sp+20) == len(text)
            drawn.append((text, get(sp+8), get(sp+12), get(sp+24)))
            setreg(r.UC_X86_REG_EAX, 0)

    for address, size in ((0x10027430, 12), (0x10027A20, 28)):
        cpu.mem_write(address + delta, bytes([0xC2, size, 0]))
        cpu.hook_add(UC_HOOK_CODE, metrics, begin=address+delta, end=address+delta)

    def run(site, *args, stop=None):
        put(stack, *args)
        setreg(r.UC_X86_REG_ESP, stack)
        saved = [r.UC_X86_REG_EBP, r.UC_X86_REG_EBX, r.UC_X86_REG_ESI, r.UC_X86_REG_EDI]
        for i, register in enumerate(saved):
            setreg(register, 100+i)
        end = (stop or site+5) + delta
        cpu.emu_start(site + delta, end, count=12000)
        assert reg(r.UC_X86_REG_EIP) == end, hex(reg(r.UC_X86_REG_EIP))
        assert reg(r.UC_X86_REG_ESP) == (stack - 4 if stop else stack + len(args)*4)
        assert [reg(register) for register in saved] == list(range(100,104))
        assert cpu.mem_read(screen, 0x110) == before
        return reg(r.UC_X86_REG_EAX)

    white, grey, black, green = 0xFFFFFFFF, 0xFF808080, 0xFF000000, 0xFF00FF00
    for ox, oy in ((0, 0), (17, 6), (341, 540)):
        put(0xEBE354+delta, ox, oy)

        def check(site, text, x, color):
            string(source, text)
            out = run(site, source, x, 26, color, 0, 2, 0)
            x += int(site in (*hud.ROWS[1:], *hud.INFRA[1:]))
            assert out == x + advance(text), (text, out)
            ink = 0xFFB4B4B4 if color == grey else color
            assert drawn.pop() == (text, ox+x, oy+26+1+14, ink)
            assert not drawn
            return out

        for row in (hud.ROWS, hud.INFRA):
            x = check(row[0], "2185", 32, white)
            x = check(row[1], "/", x, grey)
            assert check(row[2], "+40", x, grey) == 86
            check(row[0], "0", 32, black)
        x = check(hud.ROWS[0], "99999", 32, white)
        x = check(hud.ROWS[1], "/", x, grey)
        assert check(hud.ROWS[2], "+1000", x, white) <= 111
        check(hud.CAP, "+500", 64, green)

    put(family + 0xC, 0)
    run(hud.CAP, source, 10, 5, white, 0, 2, 0, stop=hud.WRITE)
    run(hud.ROWS[1], source, 10, 5, grey, 0, 2, 0, stop=hud.WRITE)
    assert get(stack + 4) == 10
    print(f"Counter widths, alignment, colours and fallback passed at delta {delta:#x}")


if __name__ == "__main__":
    for delta in (0, 0x4000000):
        exercise(delta)
