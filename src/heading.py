"""Expand the English upgrades heading without replacing any language tables."""

SHORT = "UPGRADES AVAIL."
FULL = "UPGRADES AVAILABLE"


def build(exe):
    # StatWin::setup_entries calls add_line once for the mode 5 heading.
    # Use String::str and a length-bounded case-sensitive comparison so
    # translations and customized labels keep their exact text.
    exe.hook(0x7EE249, 0xFB4B00, bytes.fromhex("e8 12 24 00 00"), "call")
    exe.add(0xFB4C00, (SHORT + "\0").encode("utf-16le"))
    exe.add(0xFB4C20, (FULL + "\0").encode("utf-16le"))
    # [ebp+4] is the relocated return address, [ebp-12] the StatWin pointer.
    # The constructor borrows a process-lifetime UTF-16 literal. add_line copies
    # the String value, so the temporary view can close as soon as it returns.
    exe.asm(0xFB4B00, f"""
        push ebp
        mov ebp, esp
        push esi
        push edi
        push ecx
        mov ecx, dword ptr [ebp + 12]
        cmp word ptr [ecx + 8], {len(SHORT)}
        jne original
        call 0xa1f0a0
        test eax, eax
        jz original
        mov esi, eax
        mov edi, dword ptr [ebp + 4]
        add edi, {0xFB4C00 - 0x7EE24E}
        mov ecx, {len(SHORT)}
        repe cmpsw
        jne original

        sub esp, 20
        mov ecx, esp
        mov eax, dword ptr [ebp + 4]
        add eax, {0xFB4C20 - 0x7EE24E}
        push eax
        call 0xa1edd0
        push dword ptr [ebp + 24]
        push dword ptr [ebp + 20]
        push dword ptr [ebp + 16]
        push eax
        push dword ptr [ebp + 8]
        mov ecx, dword ptr [ebp - 12]
        call 0x7f0660
        mov ecx, esp
        call 0xa1cf40
        add esp, 20
        pop ecx
        pop edi
        pop esi
        pop ebp
        ret 20
    original:
        pop ecx
        pop edi
        pop esi
        pop ebp
        jmp 0x7f0660
    """)
    # StatWin::on_redraw uses this x coordinate for right-aligned text and
    # computes each clickable area from the actual left edge of that text.
    # The normal score table follows a separate path.
    exe.replace(0x7F0F7D, bytes.fromhex("8d 78 fd"), bytes.fromhex("8d 78 f8"))


def exercise(cpu, delta):
    """Run the original heading call site and native add_line using test_scale's CPU."""
    import struct
    from unicorn.x86_const import (
        UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_ECX, UC_X86_REG_EDI,
        UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP,
    )

    def put(address, number):
        cpu.mem_write(address, struct.pack("<I", number))

    def get(address):
        return struct.unpack("<I", cpu.mem_read(address, 4))[0]

    def run(start, end):
        cpu.emu_start(start + delta, end + delta, count=2000)
        assert cpu.reg_read(UC_X86_REG_EIP) == end + delta

    graph = get(0xE335A0 + delta)
    win, entries, frame, stack = graph + 0x7000, graph + 0x7800, graph + 0xA000, graph + 0xE000
    source, storage, text = graph + 0x8000, graph + 0x8100, graph + 0x8200
    cpu.mem_map(0, 0x1000)  # x86 exception chain
    put(0xC8CD00 + delta, source - 0x10D24)
    put(win + 0x478, 8)
    put(win + 0x480, entries)
    samples = (SHORT, "MEJORAS DISPON.", "upgrades avail.", "UPGRADES AVAIL!",
               "CUSTOM", "WEITERENTWICKLUNGEN VERFÜGB.", FULL, SHORT)
    for index, label in enumerate(samples):
        # Check both a heap-backed source with a substring offset and a
        # non-owning String. The game uses both representations.
        borrowed = index != 0
        cpu.mem_write(text, (" " + label + "\0").encode("utf-16le"))
        put(storage, text)
        put(storage + 4, len(label) + 1)
        cpu.mem_write(source, struct.pack(
            "<IHHHBBII", text if borrowed else storage, len(label) + 1,
            1, len(label), int(borrowed), 0, 0, 0))
        cpu.reg_write(UC_X86_REG_EBP, frame)
        cpu.reg_write(UC_X86_REG_ESP, stack)
        cpu.reg_write(UC_X86_REG_EDI, win)
        cpu.reg_write(UC_X86_REG_ESI, 0x12345678)
        cpu.reg_write(UC_X86_REG_ECX, 5)
        run(0x7EE1F4, 0x7EE24E)
        assert cpu.reg_read(UC_X86_REG_ESP) == stack
        assert cpu.reg_read(UC_X86_REG_EBP) == frame
        assert cpu.reg_read(UC_X86_REG_EDI) == win
        assert cpu.reg_read(UC_X86_REG_ESI) == 0x12345678
        assert get(win + 0x474) == index + 1
        entry = entries + index * 0x2C
        assert get(entry + 0x24) == 0xFFFFFFFF
        offset, length = struct.unpack("<HH", cpu.mem_read(entry + 6, 4))
        address = get(entry) + 2 * offset
        expected = FULL if label == SHORT else label
        assert cpu.mem_read(address, length * 2).decode("utf-16le") == expected
        if label == SHORT:
            assert address == 0xFB4C20 + delta
    cpu.mem_unmap(0, 0x1000)
    cpu.reg_write(UC_X86_REG_EAX, 500)
    run(0x7F0F7D, 0x7F0F80)
    assert cpu.reg_read(UC_X86_REG_EDI) == 492
    print(f"{len(samples)} heading cases passed at relocation delta {delta:#x}")
