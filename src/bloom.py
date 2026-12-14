"""Keep the tone mapper's render targets in physical pixels."""


def build(dll):
    # D3D11Context::set_viewport receives logical rectangles from the UI,
    # but D3D11ToneMapper already supplied pixel sizes for luminance (512)
    # and blur (half the back buffer). Scaling the latter moves the bloom
    # twice, once per blur direction. Identify just these callers by their
    # return PCs, adjusted for the DLL's actual load address.
    entry = 0x10116600
    anchor = entry + 7
    luminance, blur = 0x10044B7E, 0x10044E48
    tonemap, blend = 0x10044CDF, 0x1004507E
    # At this point the rectangle, aspect and depth range are on the stack.
    # Physical passes still flush queued draws and use the game's device
    # submission and cache update. Full-screen passes need a cache miss:
    # at 200% the previous physical half-size matches the logical full size.
    dll.hook(0x1001A3E8, entry, bytes.fromhex("663b87fc020000"))
    dll.asm(entry, f"""
        push eax
        push ecx
        call {anchor}
        pop ecx
        sub ecx, {anchor}
        mov eax, dword ptr [ebp + 4]
        sub eax, ecx
        cmp eax, {luminance}
        je physical
        cmp eax, {blur}
        je physical
        cmp eax, {tonemap}
        je fullscreen
        cmp eax, {blend}
        je fullscreen
        pop ecx
        pop eax
        cmp ax, word ptr [edi + 0x2fc]
        jmp 0x1001a3ef
    physical:
        mov ecx, dword ptr [ecx + 0x100fb39c]
        add esp, 8
        mov eax, dword ptr [ecx]
        call dword ptr [eax + 0x18]
        jmp 0x1001a53a
    fullscreen:
        pop ecx
        pop eax
        jmp 0x1001a431
    """)
