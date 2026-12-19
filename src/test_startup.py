"""Emulate the patched WinMain call up to entry into the original Main::main."""
import struct

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, x86_const as r

import build
from test_scale import check_package


def exercise(exe, delta):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    with pefile.PE(data=exe, fast_load=True) as pe:
        assert pe.FILE_HEADER.Characteristics == 0x0122  # i386, executable, large address aware
        pe.parse_data_directories(directories=[5])
        base = pe.OPTIONAL_HEADER.ImageBase + delta
        cpu.mem_map(base, pe.OPTIONAL_HEADER.SizeOfImage)
        cpu.mem_write(base, pe.get_memory_mapped_image(ImageBase=base))

    module, export, random = 0x2000000, 0x2000010, 0x2000020
    handle, stack = 0x70000000, 0x2002000
    cpu.mem_map(module, 0x3000)
    cpu.mem_write(0xAC50B0 + delta, struct.pack("<I", module))
    cpu.mem_write(0xC8DC2C + delta, struct.pack("<I", export))

    def external(uc, address, size, user):
        calls.append(address)
        args = uc.reg_read(r.UC_X86_REG_ESP) + 4
        if address == module:
            name, = struct.unpack("<I", uc.mem_read(args, 4))
            assert uc.mem_read(name, 11).lower() == b"bcrypt.dll\0"
            result = 0 if failure == module else handle
        elif address == export:
            dll, name = struct.unpack("<II", uc.mem_read(args, 8))
            assert dll == handle and uc.mem_read(name, 16) == b"BCryptGenRandom\0"
            result = 0 if failure == export else random
        else:
            alg, buf, count, flags = struct.unpack("<4I", uc.mem_read(args, 16))
            assert (alg, count, flags) == (0, 4, 2)
            assert args + 16 <= buf <= stack - 8
            result = 0xC0000001 if failure == random else 0
            if not result:
                uc.mem_write(buf, b"test")
        uc.reg_write(r.UC_X86_REG_EAX, result)
        uc.reg_write(r.UC_X86_REG_ECX, 0xCCCCCCCC)
        uc.reg_write(r.UC_X86_REG_EDX, 0xDDDDDDDD)

    for addr, pop in ((module, 4), (export, 8), (random, 16)):
        cpu.mem_write(addr, bytes([0xC2, pop, 0]))  # stdcall
        cpu.hook_add(UC_HOOK_CODE, external, begin=addr, end=addr)

    saved = (r.UC_X86_REG_EAX, r.UC_X86_REG_ECX, r.UC_X86_REG_EDX,
             r.UC_X86_REG_EBX, r.UC_X86_REG_EBP,
             r.UC_X86_REG_ESI, r.UC_X86_REG_EDI)
    for failure, count in ((None, 3), (module, 1), (export, 2), (random, 3)):
        calls = []
        for i, register in enumerate(saved):
            cpu.reg_write(register, 100 + i)
        cpu.reg_write(r.UC_X86_REG_ESP, stack)
        cpu.mem_write(stack, struct.pack("<II", 123, 456))
        cpu.emu_start(0x5609D0 + delta, 0x560CF0 + delta, count=200)
        assert calls == [module, export, random][:count]
        assert cpu.reg_read(r.UC_X86_REG_EIP) == 0x560CF0 + delta
        assert cpu.reg_read(r.UC_X86_REG_ESP) == stack - 4
        assert cpu.mem_read(stack - 4, 12) == struct.pack("<3I", 0x5609D5 + delta, 123, 456)
        assert all(cpu.reg_read(reg) == 100 + i for i, reg in enumerate(saved))


def test_startup():
    for hd in (False, True):
        exe = check_package(hd)[build.EXE]
        for delta in (0, 0x4000000, 0x80000000):
            exercise(exe, delta)
    print("Large address flag, startup calls and fallbacks passed for both modes at three bases.")


if __name__ == "__main__":
    test_startup()
