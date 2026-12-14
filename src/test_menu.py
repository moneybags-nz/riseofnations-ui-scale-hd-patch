"""Run with Python, pefile, keystone-engine and Unicorn. No game launch or writes.

Apply patch.json in memory and exercise the shipped x86 code at two bases.
Stub the preference store, screen rebuild, CRT heap and towlower.
"""

import base64
import json
import struct
from xml.etree import ElementTree

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX,
    UC_X86_REG_EDI, UC_X86_REG_EDX,
    UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP,
)

import build


LABELS = tuple(f"UI Scale ({n}%)" for n in (100, 125, 150, 175, 200))
GRAPH, ALLOC, LOWER = 0x1010000, 0x1000000, 0x1000010
PANE, COMBO, PARENT, ARRAY = 0x1020000, 0x1030000, 0x1040000, 0x1050000
STACK, STOP = 0x12F0000, 0x403000


def patched(name):
    manifest = json.loads((build.OUT / "patch.json").read_text(encoding="ascii"))
    item, = (entry for entry in manifest["files"] if entry["path"] == name)
    data = bytearray(build.original(name))
    assert build.digest(data) == item["original"]
    for block in item["blocks"]:
        start = block["offset"]
        payload = base64.b64decode(block["data"], validate=True)
        assert 0 <= start <= len(data)
        end = start if name == build.XML else start + len(payload)
        data[start:end] = payload
    assert len(data) == item["size"] and build.digest(data) == item["patched"]
    return bytes(data)


def exercise(delta, exe, layout):
    pe = pefile.PE(data=exe, fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_BASERELOC"]])
    base += delta
    buf = pe.get_memory_mapped_image(ImageBase=base)
    size = pe.OPTIONAL_HEADER.SizeOfImage
    pe.close()
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(0, 0x1000)  # 32-bit exception chain
    cpu.mem_map(base, size)
    cpu.mem_write(base, buf)
    cpu.mem_map(0x1000000, 0x300000)

    def get(address):
        return struct.unpack("<I", cpu.mem_read(address, 4))[0]

    def put(address, value):
        cpu.mem_write(address, struct.pack("<I", value))

    def run(start, stop=STOP):
        cpu.emu_start(start + delta, stop + delta, count=200000)
        assert cpu.reg_read(UC_X86_REG_EIP) == stop + delta, hex(start)

    def method(start, obj, *args):
        cpu.reg_write(UC_X86_REG_ECX, obj)
        cpu.reg_write(UC_X86_REG_ESP, STACK)
        put(STACK, STOP + delta)
        for index, value in enumerate(args, 1):
            put(STACK + 4 * index, value)
        run(start)
        assert cpu.reg_read(UC_X86_REG_ESP) == STACK + 4 * (len(args) + 1)

    def epilogue(start):
        cpu.reg_write(UC_X86_REG_EBP, STACK + 100)
        cpu.reg_write(UC_X86_REG_EDI, PANE)
        cpu.reg_write(UC_X86_REG_EBX, PANE)
        cpu.reg_write(UC_X86_REG_ESP, STACK)
        put(STACK, 11)
        put(STACK + 4, 22)
        run(start, start + 5)
        assert cpu.reg_read(UC_X86_REG_ESP) == STACK + 8
        assert cpu.reg_read(UC_X86_REG_EDI) == 11
        assert cpu.reg_read(UC_X86_REG_ESI) == 22

    # Emulate the game ABI at the external boundaries of the menu patch.
    # Writes can be suppressed to test failed storage and readback.
    heap = 0x1100000
    saved = None
    allow_write = True
    events = []

    def external(uc, address, size, user_data):
        nonlocal heap, saved
        sp = uc.reg_read(UC_X86_REG_ESP)
        ecx = uc.reg_read(UC_X86_REG_ECX)
        edx = uc.reg_read(UC_X86_REG_EDX)
        if address == ALLOC:
            assert get(sp + 4) == 0x40
            uc.reg_write(UC_X86_REG_EAX, heap)
            heap += 0x40
        elif address == LOWER:
            uc.reg_write(UC_X86_REG_EAX, ord(chr(get(sp + 4)).lower()))
        elif address == 0x82DAB0 + delta:
            assert ecx == edx == get(sp + 4) == 0
            events.append(("rebuild", saved))
        else:
            assert get(ecx + 8) & 0xFFFF == len("UI Scale")
            assert uc.mem_read(get(ecx), 18).decode("utf-16-le") == "UI Scale\0"
            assert get(sp + 4) == 0
            if address == 0xA2B2A0 + delta:
                assert edx == 100 and get(sp + 8) == 0
                value = edx if saved is None else saved
                events.append(("read", value))
                uc.reg_write(UC_X86_REG_EAX, value & 0xFFFFFFFF)
            else:
                assert address == 0xA2B050 + delta and edx in (100, 125, 150, 175, 200)
                events.append(("write", edx))
                if allow_write:
                    saved = edx

    put(0xAC54F0 + delta, ALLOC)
    put(0xAC5690 + delta, LOWER)
    cpu.mem_write(0x55D055 + delta, b"\xc3")  # heap free
    for addr in (ALLOC, LOWER, 0xA2B2A0 + delta, 0xA2B050 + delta, 0x82DAB0 + delta):
        cpu.mem_write(addr, b"\xc3")  # return to caller after handling the stub
        cpu.hook_add(UC_HOOK_CODE, external, begin=addr, end=addr)

    def screen(width, height):
        put(0xE335A0 + delta, GRAPH)
        put(GRAPH + 0x2F8, width)
        put(GRAPH + 0x2FC, height)

    pane = layout.find("./OPTIONSWIN/GRAPHICSPANE")
    combo = pane.find('./COMBOBOX[@name="ui_scale"]')
    combo_id = int(combo.get("id"))
    assert len(pane.findall(f'.//*[@id="{combo_id}"]')) == 1
    # Same left edge as the right-hand checkboxes, same center as Anti-Aliasing.
    assert [int(combo.get(k)) for k in ("left","top","width","height")] == [530,88,220,22]

    # Supply just the fields used by the original pane and combo methods.
    put(PANE, 0xB2E384 + delta)
    put(PANE + 4, 0x400000)
    put(PANE + 0x74, PARENT)
    put(PARENT, 0xB3918C + delta)
    put(PANE + 0x278, 1)
    put(PANE + 0x284, ARRAY)
    put(ARRAY, COMBO)
    put(COMBO, 0xB52AC4 + delta)
    put(COMBO + 0xC, combo_id)
    put(COMBO + 0x74, PANE)
    put(COMBO + 0x278, 8)
    put(COMBO + 0x280, ARRAY + 16)
    put(COMBO + 0x504, 5)
    put(COMBO + 0x510, ARRAY + 1000)

    def select(i):
        put(COMBO + 0x524, i)
        put(ARRAY + 1000 + 64 * i + 0x34, i)
        method(0x527BB0, COMBO, 0)  # ComboBox::on_pulldown_modal_end
        assert get(COMBO + 0x568) == i
        assert not events

    def save(percent):
        before = saved
        epilogue(0x82FD08)
        expected = [("read", before)]
        if before != percent:
            expected += [("write", percent), ("read", percent), ("rebuild", percent)]
        assert events == expected and saved == percent
        events.clear()

    for limit, resolution in enumerate(((1024, 768), (1280, 1024), (1920, 1080),
                                        (1792, 1344), (3840, 2160))):
        screen(*resolution)
        for pref in range(5):
            saved = 100 + pref * 25
            epilogue(0x82F301)
            assert events == [("read", saved)]
            events.clear()
            assert get(COMBO + 0x568) == min(limit, pref)
            assert get(COMBO + 0x274) == limit + 1
            for i in range(limit + 1):
                entry = get(ARRAY + 16 + 4 * i)
                assert get(entry + 0x18) == i
                assert cpu.mem_read(get(entry + 0x24), 30).decode("utf-16-le") == LABELS[i]
                select(i)
                save(100 + 25 * i)
            epilogue(0x82EB73)
            assert get(COMBO + 0x568) == 0 and not events
            save(100)

    for saved in (None, -1, 0, 99, 124, 181, 201, 0x7FFFFFFF):
        epilogue(0x82F301)
        assert get(COMBO + 0x568) == 0
        assert events == [("read", 100 if saved is None else saved)]
        events.clear()

    # A smaller display mode can take effect between opening Graphics and OK.
    saved = 100
    select(4)
    screen(1920, 1080)
    save(150)
    save(150)
    select(1)
    allow_write = False
    epilogue(0x82FD08)
    assert events == [("read", 150), ("write", 125), ("read", 150)]
    print(f"Menu tests passed at image base {base:#x}")


def test_menu():
    exe = patched(build.EXE)
    layout = ElementTree.fromstring(patched(build.XML))
    for delta in (0, 0x4000000):
        exercise(delta, exe, layout)


if __name__ == "__main__":
    test_menu()
