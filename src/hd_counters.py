"""Use scalable text for the HUD's tiny bitmap counters."""
import struct


# IFaceRenderManager::write takes a String&, x, y, Color by value and a style.
# Patch only the resource panel's 15-pixel rows. The main window draws its
# top-right counters in a different pass and keeps its own sprite writer.
ROWS = (0x818B2C, 0x818B90, 0x818C78)  # stock, slash, rate
INFRA = (0x81819A, 0x8181EE, 0x818220)
CAP = 0x819644
WRITE = 0x51F660
GET_FONT, SPACED, DRAW = 0xFB4C60, 0xFB4CC0, 0xFB4D20


def build(exe):
    def redirect(site, old, new):
        exe.hook(site, new, b"\xe8" + struct.pack("<i", old - site - 5), "call")

    for site in (ROWS[0], INFRA[0], CAP):
        redirect(site, WRITE, DRAW)
    for site in (*ROWS[1:], *INFRA[1:]):
        redirect(site, WRITE, SPACED)

    # FontFamily::get(12, BOLD) resolves to the game's Arial Bold face for
    # both standard font sets. Reacquire it after any resolution change.
    # Only select the new path if both the screen surface and font are live.
    exe.asm(GET_FONT, f"""
        call {GET_FONT + 5}
        pop ecx
        add ecx, {0xED8160 - GET_FONT - 5}
        xor eax, eax
        cmp dword ptr [ecx - {0xED8160 - 0xED8040}], 0
        je done
        push 1
        push 12
        call 0x522810
        test eax, eax
        jz done
        cmp dword ptr [eax], 0
        jne done
        xor eax, eax
    done:
        ret
    """)
    # Arial's slash is narrower than the original sprite. Add one logical
    # pixel on each side, only when the new font will actually draw.
    exe.asm(SPACED, f"""
        call {GET_FONT}
        test eax, eax
        jz native
        inc dword ptr [esp + 8]
        jmp {DRAW + 16}
    native:
        jmp {WRITE}
    """)
    exe.asm(DRAW, f"""
        call {GET_FONT}
        test eax, eax
        jnz {DRAW + 16}
        jmp {WRITE}
    """)

    # Window::screen is already attached to the active render target. Use
    # its state on the stack so the HUD cannot change later widgets' font,
    # shadow or colour. Only the rendering surface itself stays shared.
    # The stock Resource panel passes the returned x straight to the next
    # field. Convert it back to local units once, even on a moved panel.
    exe.asm(DRAW + 16, """
        push ebp
        mov ebp, esp
        push ebx
        push esi
        push edi
        sub esp, 0x110
        mov ebx, eax
        call anchor
    anchor:
        pop esi
        sub esi, anchor
        lea edx, [esi + 0xed8010]
        mov edi, esp
        push esi
        mov esi, edx
        mov ecx, 0x44
        rep movsd dword ptr es:[edi], dword ptr [esi]
        pop esi
        mov edi, esp
        mov byte ptr [edi + 0x53], 0
        mov dword ptr [edi + 0x38], 0
        push 0
        push 0
        push ebx
        mov ecx, edi
        call 0x50dab0
        lea eax, [ebp + 0x14]
        cmp dword ptr [eax], 0xff808080
        jne color
        lea eax, [esi + 0xc8d23c]
    color:
        push 1
        push 1
        lea edx, [esi + 0xebea04]
        push edx
        push eax
        mov ecx, edi
        call 0x50daf0
        mov ecx, [ebx]
        mov edx, [ecx]
        call dword ptr [edx + 0x20]
        mov edx, 16
        sub edx, eax
        sar edx, 1
        add edx, [ebp + 0x10]
        add edx, [esi + 0xebe358]
        mov ebx, [esi + 0xebe354]
        mov eax, [ebp + 0xc]
        add eax, ebx
        push edx
        push eax
        push dword ptr [ebp + 8]
        mov ecx, edi
        call 0x46f830
        sub eax, ebx
        add esp, 0x110
        pop edi
        pop esi
        pop ebx
        pop ebp
        ret 0x1c
    """)
