"""Higher resolution FreeType glyphs for the June 2024 d3dgl renderer.

The two SGLFont instances in D3D11GLFont have separate jobs. Leave the
measurement face at +0x28 alone and increase only the atlas face at +0x90.
CharacterInfo still reports the original line height, width and advance.
"""
import struct


SIDE = 0x10116400
INVERSE = SIDE + 4
UV_READERS = (0x10029CD7, 0x10029CEB, 0x1004ABB3, 0x1004ABCA)
PIXEL_READERS = (0x1004A989, 0x1004A99A, 0x1004AE99, 0x1004AF34,
                 0x1004B168, 0x1004B89C)
VERTEX_SITES = (0x100291EB, 0x10028CC4)


def _u32(value):
    return struct.pack("<I", value)


def _redirect(dll, site, old, new):
    # Keep the original HIGHLOW relocation at this absolute operand. Several
    # non-font renderers also reference the old shared constants.
    offset = dll.pe.get_offset_from_rva(site - dll.base)
    if site not in dll.relocs or dll.data[offset:offset + 4] != _u32(old):
        raise ValueError(f"Unexpected font constant reference at {site:x}")
    dll.edit(offset, _u32(new))


def build(dll):
    """Add HD font changes to a build.Image before finalizing the DLL."""
    # Double the page dimensions to retain roughly the original page capacity.
    # Coordinates and dirty bounds are 16-bit. Page numbers remain bytes.
    # The staging surface and GPU texture both supply their own row pitch.
    dll.add(SIDE, struct.pack("<ff", 512.0, 1.0 / 512))
    for site in UV_READERS:
        _redirect(dll, site, 0x100E81DC, INVERSE)
    for site in PIXEL_READERS:
        _redirect(dll, site, 0x100E8238, SIDE)
    for site in (0x1004AA5D, 0x1004AA62, 0x1004AE2D, 0x1004AE32):
        dll.replace(site, b"\x68" + _u32(256), b"\x68" + _u32(512))
    for site in (0x1004B3FA, 0x1004B44F, 0x1004B4AF, 0x1004B5F0, 0x1004B84E):
        dll.replace(site, b"\xbe" + _u32(255), b"\xbe" + _u32(511))
    for site in (0x1004B456, 0x1004B494):
        dll.replace(site + 6, _u32(255 << 16), _u32(511 << 16))

    # Both font creation paths. Bound the extra raster work for large titles
    # and leave very small, sentinel and already-large sizes untouched. The
    # renderer keeps its original 4096-byte per-glyph scratch size guard.
    for site, arg, helper in ((0x10026CFA, 0x14, 0x10116410),
                              (0x10026F2B, 0x10, 0x10116450)):
        dll.hook(site, helper, bytes.fromhex(f"8b45{arg:02x}8d8f90000000"), "call")
        dll.asm(helper, f"""
            mov eax, [ebp+{arg}]
            cmp eax, 6
            jl done
            cmp eax, 36
            jge done
            add eax, eax
            mov ecx, 36
            cmp eax, ecx
            cmovg eax, ecx
        done:
            lea ecx, [edi+0x90]
            ret
        """)

    # The stock width is already measured on the raster face. Fetch its
    # matching ascender-to-descender height *before* adding outline borders.
    # Save the final texel height in the padding byte of the 24-byte record.
    dll.hook(0x10029CB6, 0x10116490, bytes.fromhex("f6878c01000010"), "call")
    dll.asm(0x10116490, """
        mov ecx, [edi+0xbc]
        mov ecx, [ecx+0x14]
        test byte ptr [edi+0x18c], 0x10
        ret
    """)
    dll.hook(0x10029CC8, 0x101164B0, bytes.fromhex("660f6ec00f5bc0"), "call")
    dll.asm(0x101164B0, """
        mov byte ptr [esi+0x17], cl
        movd xmm0, eax
        cvtdq2ps xmm0, xmm0
        ret
    """)

    # FontRenderManager::render_pendings uploads only dirty rectangles. Use
    # actual texel extents in the single-row and both wrapped-row cases.
    for site in (0x1004B3F9, 0x1004B44E, 0x1004B486):
        dll.replace(site, b"\x14", b"\x17")
    dll.hook(0x1004AF80, 0x101164D0, bytes.fromhex("0fbe46138d8da4efffff"), "call")
    dll.asm(0x101164D0, """
        movss xmm0, [esi+8]
        mulss xmm0, xmm1
        cvttss2si eax, xmm0
        lea ecx, [ebp-0x105c]
        ret
    """)

    # vs_global adds half a physical pixel. Undo it on both axes in logical
    # units for ordinary and clipped text, including nonuniform scales.
    for site, helper in zip(VERTEX_SITES, (0x10116500, 0x10116540)):
        dll.hook(site, helper, bytes.fromhex("f30f5cc1f30f58d0"), "call")
        dll.asm(helper, f"""
            push eax
            mov eax, [esp+4]
            mov eax, [eax+{0x100FB360 - (site + 5)}]
            movaps xmm3, xmm1
            mulss xmm3, [eax+0x358]
            mulss xmm1, [eax+0x35c]
            pop eax
            subss xmm0, xmm3
            addss xmm2, xmm0
            ret
        """)

    # Keep extreme bearings within their allocated cells. Some stock Arial
    # and Courier accents exceed the face ascender or descender by more than
    # the atlas's four-pixel margin. Move them just enough to fit, cropping
    # only if the bitmap itself is larger than the cell. Keep the source pitch.
    dll.hook(0x1004B0BB, 0x10116580, bytes.fromhex("2b8568eaffff"), "call")
    dll.asm(0x10116580, """
        sub eax, [ebp-0x1598]
        mov ecx, [ebp-0x1530]
        movzx ecx, byte ptr [ecx+0x17]
        cmp [ebp-0x15a8], ecx
        jle rows_fit
        mov [ebp-0x15a8], ecx
    rows_fit:
        sub ecx, [ebp-0x15a8]
        cmp eax, ecx
        cmovg eax, ecx
        xor ecx, ecx
        test eax, eax
        cmovs eax, ecx
        mov ecx, [ebp-0x1558]
        sub ecx, edi
        cmp [ebp-0x15a4], ecx
        jle width_fits
        mov [ebp-0x15a4], ecx
    width_fits:
        ret
    """)


def exercise(cpu, delta):
    """Run patched instructions on the supplied mapped DLL in Unicorn."""
    from unicorn import x86_const as r

    graph, face, font, glyph, manager, frame, stack = (
        0x3000000 + offset for offset in (0, 0x1000, 0x2000, 0x3000, 0x4000, 0x6000, 0xE000)
    )
    cpu.mem_map(graph, 0x10000)
    put = cpu.reg_write
    get = cpu.reg_read

    def write(at, value):
        cpu.mem_write(at, _u32(value))

    def read(at, fmt="<I"):
        return struct.unpack(fmt, cpu.mem_read(at, struct.calcsize(fmt)))

    def run(start, end, pushed=0):
        put(r.UC_X86_REG_EBP, frame)
        put(r.UC_X86_REG_ESP, stack)
        cpu.emu_start(start + delta, end + delta, count=400)
        assert get(r.UC_X86_REG_EIP) == end + delta
        assert get(r.UC_X86_REG_ESP) == stack - pushed

    for sites, dest in ((UV_READERS, INVERSE), (PIXEL_READERS, SIDE)):
        for site in sites:
            assert read(site + delta) == (dest + delta,)
    for site in (0x1004AA5D, 0x1004AE2D):
        run(site, site + 10, 8)
        assert read(stack - 8, "<II") == (512, 512)
    for site, arg in ((0x10026CFA, 0x14), (0x10026F2B, 0x10)):
        for size, expected in ((4, 4), (6, 12), (10, 20), (14, 28), (18, 36),
                               (22, 36), (36, 36), (40, 40)):
            put(r.UC_X86_REG_EDI, font)
            write(frame + arg, size)
            run(site, site + 9)
            assert get(r.UC_X86_REG_EAX) == expected
            assert get(r.UC_X86_REG_ECX) == font + 0x90

    # A descender, with and without a one-texel outline. Keep the logical
    # geometry unchanged while the texture uses the larger raster bounds.
    write(font + 0xBC, face)
    write(face + 0x14, 34)
    write(manager + 0x20, 1)
    for offset, value in ((0x18, 9), (0x20, 7), (0x3C, 17), (0x2C, 15), (8, ord("g"))):
        write(frame - offset, value)
    for outline in (0, 1):
        width, height = 15 + 2 * outline, 34 + 2 * outline
        write(font + 0x18C, outline << 4)
        put(r.UC_X86_REG_EDI, font)
        put(r.UC_X86_REG_ESI, glyph)
        run(0x10029C82, 0x10029CF4)
        assert read(glyph + 0x12, "<BBB") == (9 + outline, 7 + 2 * outline, 17 + 2 * outline)
        assert read(glyph + 0x17, "<B") == (height,)
        assert read(glyph + 8, "<ff") == (width / 512, height / 512)
        put(r.UC_X86_REG_EBX, glyph)
        run(0x1004A980, 0x1004A9A8)
        assert read(frame - 0x14, "<ii") == (height, width)
        for cursor, x, y in ((320, 320, 300), (500, 4, 301 + height)):
            write(manager + 0x58, cursor | (300 << 16))
            put(r.UC_X86_REG_ESI, manager)
            put(r.UC_X86_REG_EAX, 512)
            run(0x1004AB83, 0x1004ABE2)
            assert read(glyph, "<ff") == (x / 512, y / 512)
            assert read(manager + 0x58, "<hh") == (x + width + 1, y)
            put(r.UC_X86_REG_ESI, glyph)
            run(0x1004AE95, 0x1004AE9D)
            write(frame - 0x1528, 0xFFFFFFFF)
            write(frame - 0x1530, glyph)
            run(0x1004AF42, 0x1004AF9A, 8)
            assert read(frame - 0x1558, "<ii") == (x + width, y)
            for start_x, start_y in ((x, y), (0, 250), (350, 250)):
                write(frame - 0x1528, start_x)
                put(r.UC_X86_REG_ESI, start_y)
                put(r.UC_X86_REG_EAX, manager)
                put(r.UC_X86_REG_EDI, 0)
                run(0x1004B3D6, 0x1004B4E9)
                rect = read(frame - 0x1034, "<12h")
                if start_y == y:
                    assert rect[:4] == (x, x + width, y, y + height)
                elif start_x == 0:
                    assert rect[:4] == (0, 511, start_y, y + height)
                else:
                    assert rect[:4] == (start_x, 511, start_y, start_y + height)
                    assert rect[4:8] == (0, 511, start_y + height, y)
                    assert rect[8:] == (0, x + width, y, y + height)

    # Simulate ordinary ascenders, excessive accents, a deep descender on
    # the last row and a bitmap that would otherwise touch its neighbours.
    cpu.mem_write(glyph + 0x17, bytes([41]))
    write(frame - 0x1530, glyph)
    write(frame - 0x1558, 507)
    write(frame - 0x15A0, 28)
    for y, top, rows, cols, expected in ((4, 25, 32, 17, 12), (4, 40, 40, 20, 4),
                                         (466, -8, 7, 18, 500), (466, 34, 43, 24, 466)):
        write(frame - 0x1554, y)
        write(frame - 0x1598, top & 0xFFFFFFFF)
        write(frame - 0x15A8, rows)
        write(frame - 0x15A4, cols)
        put(r.UC_X86_REG_EDI, 487)
        put(r.UC_X86_REG_EAX, 33)
        run(0x1004B0BB, 0x1004B0CD)
        assert get(r.UC_X86_REG_EAX) == expected
        assert read(frame - 0x15A8, "<iii") == (min(rows, 41), min(cols, 20), 28)

    saved = cpu.mem_read(0x100FB360 + delta, 4)
    write(0x100FB360 + delta, graph)
    regs = (r.UC_X86_REG_XMM0, r.UC_X86_REG_XMM1, r.UC_X86_REG_XMM2)
    for site in VERTEX_SITES:
        for sx, sy in ((1, 1), (1.25, 1.25), (1.5, 1.501), (1.75, 1.75), (2, 2)):
            cpu.mem_write(graph + 0x358, struct.pack("<ff", 1 / sx, 1 / sy))
            for reg, value in zip(regs, (100, 0.5, 7)):
                put(reg, int.from_bytes(struct.pack("<f", value), "little"))
            put(r.UC_X86_REG_EAX, 199)
            run(site, site + 8)
            x, bias, right = (struct.unpack("<f", _u32(get(reg)))[0] for reg in regs)
            assert abs((x - 100) * sx + 0.5) < 1e-5
            assert abs(bias * sy - 0.5) < 1e-5
            assert right == x + 7 and get(r.UC_X86_REG_EAX) == 199
    cpu.mem_write(0x100FB360 + delta, bytes(saved))
    cpu.mem_unmap(graph, 0x10000)


if __name__ == "__main__":
    import build as patch
    import pefile
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32

    image = patch.Image(patch.DLL, 0x10116000)
    build(image)
    data, _ = image.finish()
    for delta in (0, 0x4000000):
        with pefile.PE(data=data, fast_load=True) as pe:
            pe.parse_data_directories(directories=[5])
            base = pe.OPTIONAL_HEADER.ImageBase + delta
            cpu = Uc(UC_ARCH_X86, UC_MODE_32)
            cpu.mem_map(base, pe.OPTIONAL_HEADER.SizeOfImage)
            cpu.mem_write(base, pe.get_memory_mapped_image(ImageBase=base))
            exercise(cpu, delta)
    print("HD glyph metrics, atlas placement, dirty bounds and alignment passed at both bases.")
