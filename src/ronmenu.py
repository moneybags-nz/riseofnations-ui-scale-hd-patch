"""Native UI scale control for Rise of Nations Extended Edition, June 2024 build."""

from xml.etree import ElementTree


CONTROL_ID = 29042
LABELS = tuple(f"UI Scale ({percent}%)" for percent in (100, 125, 150, 175, 200))


def xml(data: bytes) -> bytes:
    """Match the right checkbox column and the third row at left."""
    anchor = b'      <POSITIONING x="263" y="140">'
    if data.count(anchor) != 1 or b'name="ui_scale"' in data:
        raise ValueError("Unrecognized or already modified Graphics menu")
    element = (
        f'      <COMBOBOX name="ui_scale" id="{CONTROL_ID}" left="530" top="88" '
        'width="220" height="22"/>\n'
    ).encode("utf-8")
    if b"\r\n" in data:
        element = element.replace(b"\n", b"\r\n")
    modified = data.replace(anchor, element + anchor)
    pane = ElementTree.fromstring(modified).find("./OPTIONSWIN/GRAPHICSPANE")
    if (pane is None or pane.find('./COMBOBOX[@name="ui_scale"]') is None
            or len(pane.findall(f'.//*[@id="{CONTROL_ID}"]')) != 1):
        raise ValueError("UI scale control is missing or has a conflicting ID")
    return modified


def build(asm, hook):
    """Use the game's own ComboBox. All new references are relative for ASLR."""
    # GraphicWinXML::find_combobox(EMPTY_STRING, CONTROL_ID, nullptr) searches
    # by numeric ID alone. ECX holds the pane, EAX returns the control or null.
    asm(0xFB4400, f"""
        call 0xfb4405
        pop eax
        sub eax, {0xFB4405 - 0xEB437C}
        push 0
        push {CONTROL_ID}
        push eax
        call 0x517b60
        ret
    """)

    # OptionsWinGraphics::do_load common exit. EDI is the graphics pane.
    # The first call obtains the relocation delta in EBX. The native String
    # constructor borrows one fixed-width UTF-16 label (15 chars plus NUL).
    # ComboBox::item takes a String&, index, two Color values and two ints.
    # Use the same colors as the other dropdowns in setup_combos.
    asm(0xFB4500, """
        call 0xfb4505
        pop ebx
        sub ebx, 0xfb4505
        mov ecx, edi
        call 0xfb4400
        test eax, eax
        jz done
        mov edi, eax
        mov ecx, edi
        call 0x526cd0
        call 0xfb4100
        cmp eax, 4
        jbe max_ok
        xor eax, eax
    max_ok:
        push eax
        xor esi, esi
        sub esp, 0x14
    add_item:
        imul eax, esi, 32
        lea eax, [ebx + eax + 0xfb4200]
        mov ecx, esp
        push eax
        call 0xa1edd0
        push 0
        push 0
        push dword ptr [ebx + 0xebea0c]
        push dword ptr [ebx + 0xebea08]
        push dword ptr [ebx + 0xebea04]
        push dword ptr [ebx + 0xebea0c]
        push dword ptr [ebx + 0xebea08]
        push dword ptr [ebx + 0xebea04]
        push esi
        push eax
        mov ecx, edi
        call 0x526fa0
        mov ecx, esp
        call 0xa1cf40
        inc esi
        cmp esi, dword ptr [esp + 0x14]
        jbe add_item
        add esp, 0x14
        call 0xfb4000
        pop ecx
        cmp eax, ecx
        cmova eax, ecx
        mov dword ptr [edi + 0x568], eax
    done:
        mov ecx, dword ptr [ebp - 0xc]
        pop edi
        pop esi
        jmp 0x82f306
    """)
    hook(0x82F301, 0xFB4500, bytes.fromhex("8b 4d f4 5f 5e"))

    # ComboBox::on_pulldown_modal_end writes +0x568 only if both parent
    # callbacks approve. The stock numeric callback rejects unknown IDs.
    # Approve our five indices only and leave all other controls untouched.
    asm(0xFB4600, f"""
        cmp dword ptr [esp + 4], {CONTROL_ID}
        jne stock
        push 0xb4
        call 0x97f770
        xor eax, eax
        cmp dword ptr [esp + 8], 4
        setbe al
        ret 8
    stock:
        push ebp
        mov ebp, esp
        and esp, -8
        jmp 0x82fd26
    """)
    hook(0x82FD20, 0xFB4600, bytes.fromhex("55 8b ec 83 e4 f8"))

    # OptionsWinGraphics::do_save exits with EBX still pointing to the pane.
    # Only OK reaches this routine. Changing the dropdown never writes to disk.
    asm(0xFB4700, """
        mov ecx, ebx
        call 0xfb4400
        test eax, eax
        jz done
        mov eax, dword ptr [eax + 0x568]
        cmp eax, 4
        ja done
        call 0xfb4080
    done:
        mov ecx, dword ptr [ebp - 0xc]
        pop edi
        pop esi
        jmp 0x82fd0d
    """)
    hook(0x82FD08, 0xFB4700, bytes.fromhex("8b 4d f4 5f 5e"))

    # do_reset calls do_load internally. Update the pending selection only
    # after that reload, so Cancel also discards a reset to the 100% default.
    asm(0xFB4800, """
        mov ecx, edi
        call 0xfb4400
        test eax, eax
        jz done
        mov dword ptr [eax + 0x568], 0
    done:
        mov ecx, dword ptr [ebp - 0xc]
        pop edi
        pop esi
        jmp 0x82eb78
    """)
    hook(0x82EB73, 0xFB4800, bytes.fromhex("8b 4d f4 5f 5e"))
