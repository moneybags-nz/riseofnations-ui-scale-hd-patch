"""Build a small, version-locked delta. Never write to the installed game."""
import base64
import hashlib
import json
from pathlib import Path
import struct

import keystone
import pefile

import ronmenu
import diplomacy
import heading
import hd_counters
import bloom

OUT = Path(__file__).resolve().parents[1]
ROOT = OUT.parent
EXE, DLL, XML = "riseofnations.exe", "d3dgl.dll", "Data/optionswin.xml"
WORLD, FXAA = "shaders/ps_global.hlsl", "shaders/ps_fxaa.hlsl"
STOCK = {
    EXE: "30478A44B577CB11EBCBBBF53D3E93BA02FD2AACF3BDEFA6552C9B6449625079",
    DLL: "D1ADDB9096CF9DD0F8F7D54C8F1A80F19B22E58B92C9AF4089689E1500F036DA",
    XML: "CA92401198A294BEBAA986A4D78CD73591F7A4F90E1D421FA821E84E32B02F2D",
    WORLD: "D06CBD0AFC66D9DDCB83AB86343B2AF5351471AEDB367270C12194F497DAD0FC",
    FXAA: "383204E4D0DBD1F77FFB60788D57CDB9F4CAB17B61874D38BAAE1F5CB476F096",
}
PREVIOUS = {
    EXE: ["0532ABFF6F7FDE379D1E3794466793C91D50180558B451833BD8586E7866D4F1",
          "A72B4BB52ECF0C50EB326F56B6D6A0AD831074A73B7AE7FE2FC4707DC426F0D6",
          "C4009409FD88D9E4B6DE5B330C45B5869E0208A03746B8944238792372212A97",
          "22E9C07BECCB018A0BB8EA21C665904D6A1E78667A82C351B5E0CDAAF33D618B",
          "DC08E63E489AA9159C8300B48BDE6D353B0F586D1E46712D1D820F5E9D536169",
          "0AB1DCB3B797A00887E4DC93C4B6BBDD6F7B01B0572717A2D3DF614B705956A0",
          "600CD59AD250DA9E606D20D109EF7AF3243E21E13BAAB8C7132741E0BF4B3C1A",
          "BEACEACC9959A7B4C86132E7257FD386A591E2BE2C18A4AE5D048B26EB31E2FB",
          "22D93ACDF98980195776AE82A9AFF7E80C5984DDC17A026BC6ABD1AB1155694B",
          "8C91F8EFB3B2264B80D08B4666D4C7DD938CDE6FD4D6C999F118B830776AF8E5",
          "875F2CEF691246B6248422F316214816745A9FC520528BE7251ACD8D00E15DF1",
          "AD0A5813D735FBBEBB077CEC4D56FA729C0F4207AFB65DDE4139B64E795996AB",
          "8FE5A20A25CE26195FA982867AB1C93A0D8EAB0E99693E95758AD9472D98134E",
          "1AFFF688196BD5CF65CC948875FE19A0D1239D28814F8FDE2EB338081EC87270"],
    DLL: ["3548A925B34528C8C9E79D8B785CE8DEEB812A88784B112FD45FD233C5F69F06",
          "12D5E853B4989E5FAAC61F0C8D4E4F5C9C729FC2612D41ACA5EFCB998148999D",
          "E143292AE9EE2E3644AB91194D1586DFF26E138ABA2EC40FF8BC5F2C34C5E38B",
          "2D7AB5859D1AEB0CC34C89A9AEB11CD2DDD75C88B7BC4D15775F0EF272A865FF"],
    XML: ["9000EDDDCFB8F82BED0AD2A42336DCB75CD4F4757B9CE76196D7B42ECC790C88"],
    WORLD: ["0C1E96622A887B462B615CD4D3BCF63075A2DFAF7B9D880444B27C480F0C17D3"],
}
SCALES = (100, 125, 150, 175, 200)
KEY = "UI Scale\0".encode("utf-16le")


def digest(data):
    return hashlib.sha256(data).hexdigest().upper()


def original(name):
    for f in (ROOT / name, OUT / "original" / name):
        if f.is_file():
            data = f.read_bytes()
            if digest(data) == STOCK[name]:
                return data
    raise ValueError(f"Expected the original June 2024 Steam file {name}")


def align(n, unit):
    return (n + unit - 1) // unit * unit


class Image:
    """Append one read/execute section and redirect only verified instructions.

    Addresses below use the preferred bases from the shipping link maps.
    Relative branches and call/pop references work with ASLR. No changes
    to import tables, base relocations or existing section permissions.
    """
    def __init__(self, name, start):
        self.data = bytearray(original(name))
        self.pe = p = pefile.PE(data=bytes(self.data), fast_load=True)
        opt = p.OPTIONAL_HEADER
        self.base = opt.ImageBase
        self.start = start
        self.changes = []
        self.code = bytearray()
        self.used = set()
        self.ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
        p.parse_data_directories(directories=[5])
        self.relocs = {self.base + e.rva for page in p.DIRECTORY_ENTRY_BASERELOC
                       for e in page.entries if e.type}
        if (start != self.base + opt.SizeOfImage or p.FILE_HEADER.Machine != 0x14C
                or opt.DATA_DIRECTORY[4].Size or p.get_overlay_data_start_offset()):
            raise ValueError("Unexpected PE layout")

    def add(self, va, binary):
        i = va - self.start
        region = range(i, i + len(binary))
        if i < 0 or region.stop > 4096 or self.used.intersection(region):
            raise ValueError(f"Overlapping section data at {va:x}")
        self.used.update(region)
        if region.stop > len(self.code):
            self.code.extend(bytes(region.stop - len(self.code)))
        self.code[i:region.stop] = binary

    def asm(self, va, source):
        binary, _ = self.ks.asm(source, va, as_bytes=True)
        if not binary:
            raise ValueError(f"Assembly failed at {va:x}")
        self.add(va, binary)

    def edit(self, offset, data):
        if offset < 0 or offset > len(self.data):
            raise ValueError("Offset out of range")
        self.data[offset:offset + len(data)] = data
        self.changes.append((offset, bytes(data)))

    def replace(self, va, old, new):
        offset = self.pe.get_offset_from_rva(va - self.base)
        if (len(old) != len(new) or self.data[offset:offset + len(old)] != old
                or self.relocs.intersection(range(va - 3, va + len(new)))):
            raise ValueError(f"Unexpected bytes or relocation at {va:x}")
        self.edit(offset, new)

    def hook(self, address, target, original, kind="jmp"):
        branch = {"jmp": b"\xe9", "call": b"\xe8"}[kind]
        ins = branch + struct.pack("<i", target - address - 5)
        self.replace(address, original, ins.ljust(len(original), b"\x90"))

    def finish(self):
        p = self.pe
        opt, header = p.OPTIONAL_HEADER, p.FILE_HEADER
        pos = p.sections[-1].get_file_offset() + 40
        if pos + 40 > opt.SizeOfHeaders or any(self.data[pos:pos+40]):
            raise ValueError("No unused section header")
        size = align(len(self.code), opt.FileAlignment)
        rva = self.start - self.base
        section = struct.pack("<8s8I", b".uiscale", len(self.code), rva, size,
                              len(self.data), 0, 0, 0, 0x60000020)
        self.edit(pos, section)
        self.edit(header.get_field_absolute_offset("NumberOfSections"),
                  struct.pack("<H", header.NumberOfSections + 1))
        self.edit(opt.get_field_absolute_offset("SizeOfCode"),
                  struct.pack("<I", opt.SizeOfCode + size))
        self.edit(opt.get_field_absolute_offset("SizeOfImage"),
                  struct.pack("<I", align(rva + len(self.code), opt.SectionAlignment)))
        self.edit(len(self.data), self.code.ljust(size, b"\0"))
        built = pefile.PE(data=bytes(self.data), fast_load=True)
        if built.sections[-1].get_data()[:len(self.code)] != self.code:
            raise ValueError("Failed PE section round trip")
        return bytes(self.data), sorted(self.changes)


def read_index(image, addr, key, constructor, get):
    # String(wchar_t const*) is a non-owning 20-byte view. The two
    # prefs2_get builds take ECX = key, EDX = default. Disable writing on
    # read. An invalid/missing percent must resolve to the native scale.
    image.add(key, KEY)
    image.asm(addr, f"""
        call {addr + 5}
        pop eax
        add eax, {key - addr - 5}
        sub esp, 20
        mov ecx, esp
        push eax
        call {constructor}
        mov ecx, esp
        mov edx, 100
        push 0
        push 0
        call {get}
        add esp, 28
        sub eax, 100
        cmp eax, 100
        ja invalid
        xor edx, edx
        mov ecx, 25
        div ecx
        test edx, edx
        jnz invalid
        ret
    invalid:
        xor eax, eax
        ret
    """)


# ECX = GraphSys. Compute the largest index fitting a 1024 by 720 UI.
# A 25% step needs 256 more horizontal and 180 more vertical pixels.
MAX_INDEX = """
    mov eax, dword ptr [ecx + 0x2fc]
    mov ecx, dword ptr [ecx + 0x2f8]
    xor edx, edx
    shr ecx, 8
    push ecx
    mov ecx, 180
    div ecx
    pop ecx
    cmp eax, ecx
    cmova eax, ecx
    sub eax, 4
    jnb positive
    xor eax, eax
positive:
    mov edx, 4
    cmp eax, edx
    cmova eax, edx
    ret
"""


def prepare_startup(exe):
    """Initialize the Windows RNG before Steam and Party workers can race."""
    # WinMain calls Main::main here. The latter starts crossplay and Steam
    # immediately. Their first simultaneous uses of the random provider can
    # deadlock in the Windows loader. Make one ordinary call on the main
    # thread first, outside DLL initialization. Discard the four bytes.
    site, entry, module, function = 0x5609D0, 0xFB4E00, 0xFB4E80, 0xFB4E90
    after = site + 5
    exe.hook(site, entry, bytes.fromhex("e81b030000"), "call")
    exe.add(module, b"bcrypt.dll\0")
    exe.add(function, b"BCryptGenRandom\0")
    # Use the game's GetModuleHandleA import and GetProcAddress thunk.
    # Party already imports bcrypt. Never load a new DLL by name. If a
    # lookup or the optional call fails, continue into the original main.
    # EBX holds the original return address for ASLR-relative references.
    exe.asm(entry, f"""
        push eax
        push ecx
        push edx
        push ebx
        mov ebx, dword ptr [esp + 16]
        lea eax, [ebx + {module - after}]
        push eax
        call dword ptr [ebx + {0xAC50B0 - after}]
        test eax, eax
        jz done
        lea edx, [ebx + {function - after}]
        push edx
        push eax
        call dword ptr [ebx + {0xC8DC2C - after}]
        test eax, eax
        jz done
        push 0
        mov edx, esp
        push 2
        push 4
        push edx
        push 0
        call eax
        add esp, 4
    done:
        pop ebx
        pop edx
        pop ecx
        pop eax
        jmp 0x560cf0
    """)


def game(hd=False):
    exe = Image(EXE, 0xFB4000)
    # Long sessions can approach the 2 GiB address limit while Direct3D
    # still needs contiguous space for staging textures. On 64-bit Windows
    # IMAGE_FILE_LARGE_ADDRESS_AWARE lets the game use the upper 2 GiB.
    header = exe.pe.FILE_HEADER
    if header.Characteristics != 0x0102:
        raise ValueError("Unexpected game executable characteristics")
    exe.edit(header.get_field_absolute_offset("Characteristics"),
             struct.pack("<H", header.Characteristics | 0x0020))
    prepare_startup(exe)
    # The screen surface already reports logical bounds. Converting them
    # again clips help text at 1/scale of the screen in both axes. Keep the
    # game's native path at 100% and in low-resolution modes. Child windows
    # with an explicit parent clip take a separate path before this point.
    exe.hook(0xA50253, 0xFB4EC0, bytes.fromhex("f30f598158030000"))
    exe.asm(0xFB4EC0, """
        cmp dword ptr [ecx + 0x350], 0x3f800000
        ja 0xa502c0
        mulss xmm0, dword ptr [ecx + 0x358]
        jmp 0xa5025b
    """)
    read_index(exe, 0xFB4000, 0xFB4180, 0xA1EDD0, 0xA2B2A0)
    assert all(len(label) == 15 for label in ronmenu.LABELS)
    exe.add(0xFB4200, "".join(label + "\0" for label in ronmenu.LABELS).encode("utf-16le"))
    # OptionsWinGraphics::do_save has finished validating the actual display
    # mode. Recheck the available space in case both settings changed.
    # The null-pane, no-confirmation call follows do_soft_reset's existing
    # path for rebuilding at the current resolution, once per changed scale.
    exe.asm(0xFB4080, """
        push esi
        mov esi, eax
        call 0xfb4100
        cmp esi, eax
        cmova esi, eax
        call 0xfb4000
        cmp eax, esi
        je done
        call 0xfb4150
        sub esp, 20
        mov ecx, esp
        push eax
        call 0xa1edd0
        mov ecx, esp
        imul edx, esi, 25
        add edx, 100
        push 0
        call 0xa2b050
        add esp, 24
        call 0xfb4000
        cmp eax, esi
        jne done
        xor ecx, ecx
        xor edx, edx
        push 0
        call 0x82dab0
        add esp, 4
    done:
        pop esi
        ret
    """)
    exe.asm(0xFB4100, f"""
        call 0xfb4105
        pop ecx
        mov ecx, dword ptr [ecx - {0xFB4105 - 0xE335A0}]
    """ + MAX_INDEX)
    exe.asm(0xFB4150, f"""
        call 0xfb4155
        pop eax
        add eax, {0xFB4180 - 0xFB4155}
        ret
    """)
    ronmenu.build(exe.asm, exe.hook)

    # Base the camera's distance table and reference width on physical pixels.
    # Preserve the native virtual width for legacy modes below 1024x720.
    exe.asm(0xFB4300, """
        mov eax, dword ptr [edx + 0x360]
        cmp eax, dword ptr [edx + 0x2f8]
        cmovb eax, dword ptr [edx + 0x2f8]
        ret
    """)
    for site in (0x590CBD, 0x590D18):
        exe.hook(site, 0xFB4300, bytes.fromhex("8b8260030000"), "call")

    # Building sprites pass through the scaled screen-space renderer. Their
    # depth meshes are in world space. Keep the original logical numerator
    # for the sprite multiplier at Game+0x928 to cancel the later UI scaling.
    exe.hook(0x590CDF, 0xFB4F00, bytes.fromhex("660f6ec80f5bc9"), "call")
    exe.asm(0xFB4F00, """
        movd xmm1, dword ptr [edx + 0x360]
        cvtdq2ps xmm1, xmm1
        ret
    """)

    # The final terrain layer drawn at 0x854754 stalled in a WRITE_DISCARD
    # Map. Select the renderer's DEFAULT + UpdateSubresource path when
    # creating that stream, both on reset and on demand. The grow routine
    # inherits usage from the existing stream. Preserve all counts and FVF.
    for site, stub, index, owner in (
        (0x8B1503, 0xFB4F20, "edi", "ebx"),
        (0x8B2A5F, 0xFB4F60, "dword ptr [ebp + 8]", "esi"),
    ):
        exe.hook(site, stub, bytes.fromhex("6a006a0152"))
        exe.asm(stub, f"""
            push 0
            cmp edx, 0x02010005
            jne dynamic
            mov eax, {index}
            inc eax
            cmp eax, dword ptr [{owner} + 0xc]
            jne dynamic
            push 0
            jmp submit
        dynamic:
            push 1
        submit:
            push edx
            jmp {site + 5}
        """)

    # IFaceRenderManager::flush_all. Linear sampling at enlarged tile edges
    # mixes the magenta padding into the HUD. Request the game's point filter
    # only for its interface atlas, restoring the original state immediately.
    exe.hook(0x51FCC2, 0xFB4900, bytes.fromhex("ff75ec8b01ff5024"))
    exe.asm(0xFB4900, f"""
        call 0xfb4905
        pop edx
        mov edx, dword ptr [edx - {0xFB4905 - 0xE335A0}]
        mov eax, dword ptr [ebp - 0x14]
        push eax
        push dword ptr [eax + 0x50]
        cmp dword ptr [edx + 0x350], 0x3f800000
        jbe submit
        or dword ptr [eax + 0x50], 0x400000
    submit:
        push eax
        mov eax, dword ptr [ecx]
        call dword ptr [eax + 0x24]
        pop edx
        pop ecx
        mov dword ptr [ecx + 0x50], edx
        jmp 0x51fcca
    """)
    # At 200% the CPU's legacy half-pixel offset becomes a full pixel
    # while the screen-space vertex shader still adds only half a pixel.
    exe.hook(0x51B95C, 0xFB4980, bytes.fromhex("0f28d48b4518"), "call")
    exe.asm(0xFB4980, f"""
        mov eax, dword ptr [esp]
        mov eax, dword ptr [eax + {0xE335A0 - 0x51B961}]
        cmp dword ptr [eax + 0x350], 0x40000000
        jb normal
        mulss xmm0, xmm0
    normal:
        movaps xmm2, xmm4
        mov eax, dword ptr [ebp + 0x18]
        ret
    """)
    minimap_backing(exe)
    diplomacy.build(exe)
    heading.build(exe)
    if hd:
        hd_counters.build(exe)
    return exe.finish()


def minimap_backing(exe):
    """Seal the stepped transparent opening behind the in-game minimap."""
    # IFaceMiniMap::on_redraw passes the 339x197 TEX_CIV frame to add_smooth.
    # Submit an opaque black quad in the same batch first. Sample one solid
    # texel shared by the stock skins. Leave the artwork and live map alone.
    # The position array is at Texture+0x68 + 28*(9*batch+render_type).
    # Type 1 is the frame's own pass. Only reshape the four added vertices.
    exe.hook(0x815354, 0xFB4320, bytes.fromhex("e8a763d0ff"), "call")
    exe.asm(0xFB4320, """
        cmp dword ptr [edx + 4], 0x020000ad
        jne frame
        cmp dword ptr [edx + 8], 0x0200013b
        jne frame
        push ebx
        mov ebx, dword ptr [edx + 0xc]
        cmp ebx, dword ptr [ecx + 8]
        jae restore
        mov eax, dword ptr [ecx + 0x14]
        mov eax, dword ptr [eax + ebx*4]
        test eax, eax
        jz restore
        imul ebx, dword ptr [ecx], 0xfc
        lea ebx, [eax + ebx + 0x84]
        push ecx
        push dword ptr [ebx + 4]
        sub esp, 16
        movups xmm0, xmmword ptr [edx]
        movups xmmword ptr [esp], xmm0
        mov dword ptr [esp + 4], 0x00ba00b9
        mov dword ptr [esp + 8], 0x015c015b
        mov eax, esp
        push 1
        push 0xff000000
        push 0x43200000
        push 0x43a00000
        push eax
        mov eax, 9
        cvtsi2ss xmm2, eax
        mov eax, 26
        cvtsi2ss xmm3, eax
        call 0x51b700
        add esp, 16
        pop eax
        pop ecx
        add eax, 4
        cmp dword ptr [ebx + 4], eax
        jne done
        shl eax, 4
        add eax, dword ptr [ebx + 0x10]
        call 0xfb4420
    done:
        xorps xmm2, xmm2
        xorps xmm3, xmm3
    restore:
        pop ebx
    frame:
        jmp 0x51b700
    """)
    # Move TL, TR, BR, BL to the edge midpoints. Derive the centre from
    # unchanged coordinates so replaying a cached quad is idempotent.
    # Relative corners are (169,26), (329,106), (169,186), (9,106).
    exe.asm(0xFB4420, """
        mov edx, 0x3f000000
        movd xmm1, edx
        movss xmm0, dword ptr [eax - 16]
        addss xmm0, dword ptr [eax - 48]
        mulss xmm0, xmm1
        movss dword ptr [eax - 64], xmm0
        movss dword ptr [eax - 32], xmm0
        movss xmm0, dword ptr [eax - 60]
        addss xmm0, dword ptr [eax - 28]
        mulss xmm0, xmm1
        movss dword ptr [eax - 44], xmm0
        movss dword ptr [eax - 12], xmm0
        ret
    """)


def renderer(hd=False):
    dll = Image(DLL, 0x10116000)
    # A whole-buffer UpdateSubresource reads the full GPU ByteWidth. Use
    # the saved, 16-byte-aligned descriptor size for the CPU copy as well.
    # This also matches the byte counts used during growth and device reset.
    dll.replace(0x10045FF2, bytes.fromhex("8b47240faf4720"),
                bytes.fromhex("8b474090909090"))
    # add_clear_rect emits the black backing of the resource panel. It
    # pre-scales all four corners, then VertStream::copy scales them again.
    # Keep the vertices logical until the common copy step.
    for site, reg, axis in [
        (0x1002C44E, 0, 0x50), (0x1002C470, 0, 0x54),
        (0x1002C4A5, 0, 0x50), (0x1002C4B2, 1, 0x54),
        (0x1002C4DA, 3, 0x50), (0x1002C505, 0, 0x54),
        (0x1002C528, 2, 0x50), (0x1002C53A, 1, 0x54),
    ]:
        mulss = bytes([0xf3, 0x0f, 0x59, 0x81 + reg * 8, axis, 3, 0, 0])
        dll.replace(site, mulss, b"\x90" * 8)
    read_index(dll, 0x10116100, 0x10116180, 0x10004A90, 0x100B2E90)
    dll.asm(0x10116200, MAX_INDEX)
    # D3D11Context::change_resolution runs after the intro even when skipped,
    # and on every confirmed display change. Keep the swap chain at the real
    # resolution. Use GraphSys' existing logical viewport and inverse mapping.
    # ECX = GraphSys, EDX = width, ESI = height, XMM3 = 1.0.
    dll.hook(0x1001B643, 0x10116000, bytes.fromhex("8991f8020000"))
    dll.asm(0x10116000, """
        mov dword ptr [ecx + 0x2f8], edx
        mov dword ptr [ecx + 0x2fc], esi
        movss dword ptr [ecx + 0x350], xmm3
        movss dword ptr [ecx + 0x354], xmm3
        push ebx
        push edi
        mov ebx, ecx
        call 0x10116200
        mov edi, eax
        call 0x10116100
        cmp eax, edi
        cmova eax, edi
        mov ecx, ebx
        pop edi
        pop ebx
        mov edx, dword ptr [ecx + 0x2f8]
        test eax, eax
        jnz scale
        movss xmm3, dword ptr [ecx + 0x350]
        jmp 0x1001b649
    scale:
        add eax, 4
        cvtsi2ss xmm3, eax
        mov eax, 4
        cvtsi2ss xmm2, eax
        divss xmm3, xmm2
        mov eax, edx
        call 0x10116280
        add ecx, 4
        mov eax, esi
        call 0x10116280
        sub ecx, 4
        jmp 0x1001b7d5
    """)
    # Compute each axis independently to fit every physical pixel even
    # when the requested multiplier doesn't divide the resolution exactly.
    # Buffer sizing truncates physical * reciprocal. Round the reciprocal
    # upward by one float ULP only if that truncation would lose a pixel.
    dll.asm(0x10116280, """
        cvtsi2ss xmm0, eax
        movaps xmm1, xmm0
        divss xmm1, xmm3
        cvttss2si eax, xmm1
        mov dword ptr [ecx + 0x360], eax
        cvtsi2ss xmm1, eax
        movaps xmm2, xmm0
        divss xmm2, xmm1
        movss dword ptr [ecx + 0x350], xmm2
        divss xmm1, xmm0
        movss dword ptr [ecx + 0x358], xmm1
        mulss xmm0, xmm1
        cvttss2si eax, xmm0
        cmp eax, dword ptr [ecx + 0x360]
        jae exact
        inc dword ptr [ecx + 0x358]
    exact:
        ret
    """)
    bloom.build(dll)
    if hd:
        import hd_font
        hd_font.build(dll)
    return dll.finish()


def menu():
    data = original(XML)
    changed = ronmenu.xml(data)
    i = changed.index(b'      <COMBOBOX name="ui_scale"')
    insert = changed[i:i + len(changed) - len(data)]
    if data[:i] + insert + data[i:] != changed:
        raise ValueError("Expected a single menu insertion")
    return changed, [(i, insert)]


def shader(path):
    data = original(path)

    def source(name):
        text = Path(__file__).with_name(name).read_text(encoding="ascii").strip("\n")
        return (text + "\n").replace("\n", "\r\n").encode("ascii")

    def at(anchor):
        assert data.count(anchor) == 1
        return data.index(anchor)

    if path == WORLD:
        sample = b"tex1 = TextureA.Sample(SamplerA, T0UV);\r\n"
        lighting = b"diffuse = max(0.0f, diffuse);\r\n"
        edits = [(at(lighting) + len(lighting), source("bison.hlsl")),
                 (at(sample) + len(sample), source("world.hlsl"))]
    elif path == FXAA:
        edits = [(at(b"\treturn OUT;"), source("clarity.hlsl")),
                 (at(b'#include "Fxaa3_11.inc"'), b"#define FXAA_PRESET 4\r\n")]
    else:
        raise ValueError(path)
    for pos, buf in edits:
        data = data[:pos] + buf + data[pos:]
    return data, edits


def variant(data, edits):
    blocks = [{"offset": pos, "data": base64.b64encode(buf).decode("ascii")}
              for pos, buf in edits]
    return dict(patched=digest(data), size=len(data), blocks=blocks)


def manifest():
    files = []
    for path, build in ((EXE, game), (DLL, renderer), (XML, menu), (WORLD, None), (FXAA, None)):
        regular = variant(*build()) if build else variant(original(path), [])
        hd = None
        if path == EXE:
            hd = variant(*game(hd=True))
        elif path == DLL:
            hd = variant(*renderer(hd=True))
        elif path in (WORLD, FXAA):
            hd = variant(*shader(path))
        files.append(dict(path=path, original=STOCK[path], previous=PREVIOUS.get(path, []),
                          hd=hd, **regular))
    return {"files": files}


if __name__ == "__main__":
    (OUT / "patch.json").write_text(json.dumps(manifest(), indent=2) + "\n", encoding="ascii")
