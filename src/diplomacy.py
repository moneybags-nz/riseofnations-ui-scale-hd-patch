"""Scale the dimmed background behind Diplomacy and Negotiations."""


def build(exe):
    # IFaceDiploBase::draw_scrim uses a fixed 1920 x 1080 background.
    # IFaceRenderManager::add_smooth adds the dialog's origin to XMM2/3.
    # Cancel that translation, then replace the two size arguments with the
    # logical viewport. ECX is the relocated address of iface_render_manager.
    exe.hook(0x800F6B, 0xFB4A00, bytes.fromhex("e8 90 a7 d1 ff"), "call")
    exe.asm(0xFB4A00, f"""
        mov eax, dword ptr [ecx + 0x1194]
        neg eax
        cvtsi2ss xmm2, eax
        mov eax, dword ptr [ecx + 0x1198]
        neg eax
        cvtsi2ss xmm3, eax
        mov eax, dword ptr [ecx - {0xEBD1C0 - 0xE335A0}]
        cvtsi2ss xmm0, dword ptr [eax + 0x360]
        movss dword ptr [esp + 8], xmm0
        cvtsi2ss xmm0, dword ptr [eax + 0x364]
        movss dword ptr [esp + 12], xmm0
        jmp 0x51b700
    """)


def exercise(cpu, delta):
    """Run draw_scrim through add_smooth's origin calculation in test_scale."""
    import struct
    from unicorn.x86_const import (
        UC_X86_REG_EBP, UC_X86_REG_ECX, UC_X86_REG_EIP, UC_X86_REG_ESP,
        UC_X86_REG_XMM4, UC_X86_REG_XMM5,
    )

    graph, = struct.unpack("<I", cpu.mem_read(0xE335A0 + delta, 4))
    origin = 0xEBD1C0 + delta + 0x1194
    dialog, stack = graph + 0x6000, graph + 0xE000
    sizes = ((1024, 720), (1920, 1080), (2048, 1152), (3840, 2160), (2593, 1319))
    cpu.mem_map(0, 0x1000)  # x86 exception chain for add_smooth
    for width, height in sizes:
        cpu.mem_write(graph + 0x360, struct.pack("<II", width, height))
        cpu.mem_write(origin, struct.pack("<ii", (width - 800) // 2, (height - 675) // 2))
        cpu.reg_write(UC_X86_REG_ECX, dialog)
        cpu.reg_write(UC_X86_REG_ESP, stack)
        cpu.emu_start(0x800F10 + delta, 0x51B75C + delta, count=150)
        assert cpu.reg_read(UC_X86_REG_EIP) == 0x51B75C + delta
        for reg in (UC_X86_REG_XMM4, UC_X86_REG_XMM5):
            assert cpu.reg_read(reg) & 0x7FFFFFFF == 0
        frame = cpu.reg_read(UC_X86_REG_EBP)
        assert struct.unpack("<ff", cpu.mem_read(frame + 12, 8)) == (width, height)
    cpu.mem_unmap(0, 0x1000)
    print(f"{len(sizes)} Diplomacy viewport cases passed at relocation delta {delta:#x}")
