"""Exercise the patched renderer, game's hit testing and camera reads on x86."""
import base64
import json
import struct

import pefile
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
from unicorn.x86_const import (
    UC_X86_REG_EAX as A, UC_X86_REG_ECX as C, UC_X86_REG_EDX as D,
    UC_X86_REG_EBX as B, UC_X86_REG_EDI as DI,
    UC_X86_REG_EBP as BP, UC_X86_REG_ESI as SI, UC_X86_REG_ESP as SP,
    UC_X86_REG_EIP as IP, UC_X86_REG_XMM0 as X0,
    UC_X86_REG_XMM2 as X2, UC_X86_REG_XMM3 as X3,
)

import build


def viewport_checker(cpu, delta, graph, card, stack, put, get, run):
    """Run the game's four tone mapper calls, stopping at the D3D device."""
    ctx, device, table = graph + 0x4F0, graph + 0x4000, graph + 0x4100
    flush, submit, rect = graph + 0x4300, graph + 0x4310, graph + 0x4320
    put(graph, 0x100E5084 + delta)
    put(graph + 0x840, 0x100E5C78 + delta)
    put(0x100FB39C + delta, card)
    put(get(card) + 0x18, flush)
    put(ctx + 0x14, device)
    put(device, table)
    put(table + 0xB0, submit)
    cpu.mem_write(flush, b"\xc3")
    cpu.mem_write(submit, b"\xc2\x0c\x00")
    calls = []

    def capture(uc, addr, size, user):
        if addr == flush:
            assert uc.reg_read(C) == card
            calls.append("flush")
        else:
            sp = uc.reg_read(SP)
            assert (get(sp + 4), get(sp + 8)) == (device, 1)
            calls.append(struct.unpack("<6f", uc.mem_read(get(sp + 12), 24)))

    for addr in (flush, submit):
        cpu.hook_add(UC_HOOK_CODE, capture, begin=addr, end=addr)

    def check(w, h, lw, lh):
        cpu.mem_write(graph + 0x868, struct.pack("<4h", 0, lw, 0, lh))
        cpu.mem_write(ctx + 0x2F4, struct.pack("<4h", 0, w, 0, h))
        # Retain the viewport cache across passes, including at 200%.
        for start, stop, frame_size, width, height in (
            (0x10044B30, 0x10044B7E, 0x24, 512, 512),
            (0x10044CA0, 0x10044CDF, 0x20, w, h),
            (0x10044DE0, 0x10044E48, 0x2C, w // 2, h // 2),
            (0x10045040, 0x1004507E, 0x18, w, h),
        ):
            calls.clear()
            cpu.reg_write(C, graph + 0x4400)
            run(start, stop)
            assert cpu.reg_read(SP) == stack - frame_size
            assert calls == ["flush", (0, 0, width, height, 0, 1)], (
                hex(start), w, h, lw, lh, calls)

        # A regular caller must still get logical clipping and the game's
        # one-pixel expansion on scaled rectangles.
        calls.clear()
        cpu.mem_write(rect, struct.pack("<4h", 0, 64, 0, 64))
        put(stack, 0x1001A660 + delta)
        put(stack + 4, rect)
        cpu.reg_write(C, ctx)
        cpu.reg_write(X2, 0)
        cpu.reg_write(X3, 0x3F800000)
        run(0x1001A350, 0x1001A660)
        assert cpu.reg_read(SP) == stack + 8
        sx, sy = struct.unpack("<ff", cpu.mem_read(graph + 0x350, 8))
        pad = int(sx != 1 and sy != 1)
        assert calls == ["flush", (0, 0, int(64*sx) + pad, int(64*sy) + pad, 0, 1)]

    return check


def check_package(hd):
    manifest = json.loads((build.OUT / "patch.json").read_text(encoding="ascii"))
    assert manifest == build.manifest()
    result = {}
    for f in manifest["files"]:
        name = f["path"]
        if hd and f["hd"]:
            f = f["hd"]
        data = bytearray(build.original(name))
        for block in f["blocks"]:
            i = block["offset"]
            patch = base64.b64decode(block["data"])
            data[i:i + len(patch) if name in (build.EXE, build.DLL) else i] = patch
        assert len(data) == f["size"] and build.digest(data) == f["patched"]
        result[name] = bytes(data)
    return result


def check_terrain(cpu, delta, base, frame, stack, put, get, run):
    """Follow the two EXE creation paths through the D3D11 upload decision."""
    stream, owner, renderer, context = (base + n for n in (0xB000, 0xB200, 0xC000, 0xC800))
    previous = get(0x100FB3A0 + delta)
    put(owner + 0xC, 44)
    put(stream, 0x100E784C + delta)
    put(0x100FB3A0 + delta, renderer)
    put(renderer + 0x47C, context)
    put(context, context + 0x100)
    target = 0x02010005
    reg = cpu.reg_read
    for start, call, count in ((0x8B1503, 0x8B150F, 5000), (0x8B2A5F, 0x8B2A69, 5688)):
        for slot, fmt, dynamic in ((43, target, 0), (42, target, 1), (43, 0x02030005, 1)):
            for register, value in ((C, stream), (D, fmt), (B, owner), (SI, owner), (DI, slot)):
                cpu.reg_write(register, value)
            put(frame + 8, slot)
            put(frame - 12, count)
            run(start, call)
            assert reg(SP) == stack - 16 and reg(C) == stream
            assert get(reg(A) + 12) == 0x10045CF0 + delta
            assert struct.unpack("<4I", cpu.mem_read(stack - 16, 16)) == (count, fmt, dynamic, 0)

            # Recreate at the capacity observed during the hang. Generate
            # the real descriptor and stop just before the device call.
            cpu.reg_write(DI, stream)
            cpu.reg_write(SI, fmt)
            put(frame + 8, 33575)
            put(frame + 16, dynamic)
            run(0x10045DC0, 0x10045E1F)
            desc = bytes(cpu.mem_read(frame - 0x28, 24))
            stride = get(stream + 0x20)
            width = build.align(33575 * stride, 16)
            assert struct.unpack("<6I", desc) == (width, 2 * dynamic, 1, dynamic << 16, 0, 0)
            if fmt == target:
                assert stride == 44 and width == 1477312
            cpu.mem_write(stream + 0x40, desc)
            put(stream + 0x24, 33575)
            put(stream + 0x28, 33575)
            run(0x10045FF2, 0x10045FFA)
            assert get(stack - 4) == width

            # Reuse with fewer visible vertices. Geometry growth must carry
            # the original usage, even when the active count changes.
            put(stream + 0x24, count)
            cpu.reg_write(SI, stream)
            put(frame + 8, 36000)
            run(0x1004628D, 0x100462A2)
            assert struct.unpack("<4I", cpu.mem_read(stack - 16, 16)) == (36000, fmt, dynamic, 0)
            put(stream + 0x14, base + 0x8100)
            put(stream + 0x18, 0)
            put(stream + 0x1C, base + 0x8200)
            put(stream + 0x34, 4)
            run(0x1004658B, 0x100465E8 if dynamic else 0x100465BD)
            if dynamic:
                assert get(stack - 12) == 4  # Map WRITE_DISCARD
            else:
                assert struct.unpack("<7I", cpu.mem_read(stack - 28, 28)) == (
                    context, base + 0x8100, 0, 0, base + 0x8200, count * stride, 0)
    put(0x100FB3A0 + delta, previous)


def check_minimap_coverage(corners):
    """Cover every outer texel of the stock frame's transparent diamond."""
    # Only the first and last texels in each row need checking for a
    # convex backing. Use the texture's logical pixel edges, including
    # fractional samples when the interface is scaled.
    edges = tuple(zip(corners, corners[1:] + corners[:1]))
    for row in range(27, 185):
        left = max(222 - 2 * row, 2 * row - 200)
        right = min(537 - 2 * row, 115 + 2 * row) + 1
        for u in (left, right):
            for v in (row, row + 1):
                assert all((u - x) * (b - y) < (v - y) * (a - x)
                           for (x, y), (a, b) in edges), (row, u, v)


def check_minimap(cpu, delta, graph, stack, put, get, run):
    """Exercise IFaceMiniMap, including the game's real HUD vertex builder."""
    manager = 0xEBD1C0 + delta
    scratch = graph + 0x20000
    tex, table, atlas, verts = (scratch + i for i in (0, 0x100, 0x1000, 0x3000))
    cpu.mem_map(scratch, 0x4000)
    cpu.mem_map(0, 4096)  # x86 exception chain
    put(graph + 0x350, 0x3FC00000)  # 150% UI scale
    put(manager + 8, 5)
    put(manager + 0x14, table)
    put(manager + 0x1194, 316)
    put(manager + 0x1198, 764)
    put(0xE33544 + delta, 0)
    put(table + 16, atlas)
    frame = struct.pack("<I4HI", 0, 173, 512, 315, 512, 4)
    cpu.mem_write(tex, frame)

    def resume(start, stop):
        cpu.emu_start(start + delta, stop + delta, count=500)
        assert cpu.reg_read(IP) == stop + delta

    for batch in (0, 1):
        put(manager, batch)
        put(manager + 0x11A8, 0)
        positions = atlas + 0x84 + batch * 0xFC
        put(positions + 4, 4)
        put(positions + 8, 16)
        put(positions + 16, verts)
        cpu.mem_write(verts, b"!" * 192)
        cpu.reg_write(D, tex)
        cpu.reg_write(SI, 0xFFFFFFFF)
        cpu.ctl_remove_cache(0x51B700 + delta, 0x51BE72 + delta)
        run(0x815315, 0x51B700)
        sp = cpu.reg_read(SP)
        assert get(sp + 4) != tex
        assert struct.unpack("<4HI", cpu.mem_read(get(sp + 4) + 4, 12)) == (185, 186, 347, 348, 4)
        assert struct.unpack("<ffII", cpu.mem_read(sp + 8, 16)) == (320, 160, 0xFF000000, 1)
        # Stop after the four positions. Bypass texture and index submission.
        resume(0x51B700, 0x51BAE6)
        assert get(positions + 4) == 8
        # Stop at the tail jump. The target is also the translated block
        # used to build the backing above.
        resume(0x51BE5E, 0xFB43C2)
        assert cpu.reg_read(SP) == stack - 24 and cpu.reg_read(C) == manager
        assert struct.unpack("<IIffII", cpu.mem_read(stack - 24, 24)) == (
            0x815359 + delta, tex, 339, 197, 0xFFFFFFFF, 1)
        assert bytes(cpu.mem_read(tex, 16)) == frame
        assert bytes(cpu.mem_read(verts, 64)) == bytes(cpu.mem_read(verts + 128, 64)) == b"!" * 64
        corners = []
        for i, (x, y) in enumerate(((169, 26), (329, 106), (169, 186), (9, 106))):
            px, py, _, w = struct.unpack("<4f", cpu.mem_read(verts + 64 + i * 16, 16))
            assert (px, py, w) == (316 + x - 0.5, 764 + y - 0.5, 1)
            corners.append((px - 316 + 0.5, py - 764 + 0.5))
        check_minimap_coverage(corners)

    # Leave other atlas layouts alone.
    put(tex + 4, 0x01FF00AD)
    cpu.reg_write(D, tex)
    run(0x815315, 0xFB43C2)
    assert get(cpu.reg_read(SP) + 4) == tex
    cpu.ctl_remove_cache(0x51B700 + delta, 0x51BE72 + delta)
    cpu.mem_unmap(0, 4096)
    cpu.mem_unmap(scratch, 0x4000)


def exercise(package, delta, hd):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    reg, setreg = cpu.reg_read, cpu.reg_write
    for name in (build.EXE, build.DLL):
        p = pefile.PE(data=package[name], fast_load=True)
        p.parse_data_directories(directories=[5])
        base = p.OPTIONAL_HEADER.ImageBase + delta
        cpu.mem_map(base, p.OPTIONAL_HEADER.SizeOfImage)
        cpu.mem_write(base, p.get_memory_mapped_image(ImageBase=base))
        p.close()

    # Exercise high-bit pointers to renderer objects and scratch buffers too.
    graph = 0x02000000 + (delta & 0x80000000)
    buf, point, frame, stack = graph + 0x1800, graph + 0x2000, graph + 0x5000, graph + 0xE000
    cpu.mem_map(graph, 0x10000)

    def put(addr, n):
        cpu.mem_write(addr, struct.pack("<I", n & 0xFFFFFFFF))

    def get(addr):
        return struct.unpack("<I", cpu.mem_read(addr, 4))[0]

    def run(start, stop, bp=frame):
        setreg(SP, stack)
        setreg(BP, bp)
        cpu.emu_start(start + delta, stop + delta, count=2000)
        assert reg(IP) == stop + delta, hex(reg(IP))

    for pointer in (0xE335A0, 0x100FB360, 0x100FB3A0):
        put(pointer + delta, graph)

    screen, window, clip_frame = graph + 0x840, graph + 0x6000, graph + 0x7000
    put(graph + 0x468, graph + 0x1400)  # Back buffer attachment.
    put(0xED8040 + delta, screen)
    put(window + 8, 1)  # Visible.
    put(clip_frame + 8, window)
    put(clip_frame + 12, point)

    def check_window_clips(lw, lh):
        # The surface bounds are already logical. Applying the inverse scale
        # again clips the right and bottom of tooltips on enlarged interfaces.
        full = struct.pack("<4h", 0, lw, 0, lh)
        parent = struct.pack("<4h", 31, lw - 17, 49, lh - 13)
        assert cpu.mem_read(screen + 0x28, 8) == full
        cpu.mem_write(point, parent)
        for flags, expected in ((0, full), (0x20, parent)):
            put(window + 4, flags)
            # Compute the window clip, then apply it through the real DLL
            # surface vtable just before the window draws its contents.
            run(0xA501F7, 0xA502D5, clip_frame)
            assert cpu.mem_read(window + 0x13E, 8) == expected, (lw, lh, flags)
            setreg(SI, window)
            run(0x51A709, 0x51A734, clip_frame)
            assert reg(SP) == stack
            assert cpu.mem_read(screen + 0x20, 8) == expected, (lw, lh, flags)

    # Only stub the renderer's file access. Run the real string constructor.
    def prefs(uc, addr, size, user):
        assert cpu.mem_read(get(reg(C)), len(build.KEY)) == build.KEY
        assert reg(D) == 100 and get(reg(SP) + 4) == get(reg(SP) + 8) == 0
        setreg(A, pref & 0xFFFFFFFF)
        setreg(C, 0)
        setreg(D, 0)

    reader = 0x100B2E90 + delta
    cpu.mem_write(reader, b"\xc3")
    cpu.hook_add(UC_HOOK_CODE, prefs, begin=reader, end=reader)
    # Stand in for set_render_state(this, state). Check flags during and
    # after submission. The patch must leave the shared state unchanged.
    card, vtable, state, submit = graph + 0x3000, graph + 0x3400, graph + 0x3800, graph + 0x3C00
    put(card, vtable)
    put(vtable + 0x24, submit)
    put(state + 0x50, 0x84)
    put(frame - 0x14, state)
    cpu.mem_write(submit, b"\xc2\x04\x00")
    def check_state(uc, addr, size, user):
        assert reg(C) == card and get(reg(SP) + 4) == state
        assert get(state + 0x50) == (0x400084 if scale > 100 else 0x84)
    cpu.hook_add(UC_HOOK_CODE, check_state, begin=submit, end=submit)
    check_viewports = viewport_checker(cpu, delta, graph, card, stack, put, get, run)
    n = 0
    for w, h in [(1024, 720), (1280, 899), (1280, 900), (1366, 768), (1600, 900),
                 (1920, 1080), (2240, 1260), (2560, 1440), (3440, 1440), (3840, 2160),
                 (5120, 2880), (1537, 1081), (2573, 1451), (7680, 4320)]:
        for pref in (0, -25, 125, 150, 175, 200, 100, 152, 9999):
            n += 1
            desired = pref if pref in build.SCALES else 100
            scale = min(desired, w // 256 * 25, h // 180 * 25)
            lw, lh = w * 100 // scale, h * 100 // scale
            setreg(C, graph)
            setreg(D, w)
            setreg(SI, h)
            run(0x1001B63B, 0x1001B7D5)
            assert reg(SP) == stack and reg(SI) == h
            assert (get(graph + 0x2F8), get(graph + 0x2FC)) == (w, h)
            assert (get(graph + 0x360), get(graph + 0x364)) == (lw, lh)
            put(frame - 0xCC, screen)
            put(frame - 0xD8, w)
            run(0x1001B91A, 0x1001B9E1)
            assert (get(screen + 0x14), get(screen + 0x18)) == (lw, lh)
            check_window_clips(lw, lh)
            setreg(C, card)
            run(0x51FCC2, 0x51FCCA)
            assert get(state + 0x50) == 0x84 and reg(SP) == stack
            run(0x51B954, 0x51B962)
            assert reg(X0) & 0xFFFFFFFF == (0x3E800000 if scale == 200 else 0x3F000000)
            # Black HUD background stays in logical coordinates until copy.
            put(0x10107890 + delta, buf + 0x100)
            cpu.mem_write(point, struct.pack("<4h", 17, 147, 22, 146))
            setreg(A, point)
            run(0x1002C41C, 0x1002C562)
            assert [struct.unpack("<ff", cpu.mem_read(buf + 0x100 + i*16, 8))
                    for i in range(4)] == [(17,22),(147,22),(17,146),(147,146)]
            # Run the camera's sprite-size calculation. A screen-space
            # building and its world-space depth geometry must agree.
            game = graph + 0x9000
            setreg(D, graph)
            setreg(DI, game)
            setreg(B, 1280)
            run(0x590CBD, 0x590D18)
            ratio, = struct.unpack("<f", cpu.mem_read(game + 0x928, 4))
            sx, sy = struct.unpack("<ff", cpu.mem_read(graph + 0x350, 8))
            assert abs(ratio * sx - w / max(w, 1280)) < 1e-6
            assert abs(ratio * sy - w / max(w, 1280)) < 0.002
            assert reg(D) == graph and reg(SP) == stack - 8
            run(0x590D18, 0x590D1E)
            assert reg(A) == w and reg(SP) == stack

            # D3D11VertStream::copy and SysMessageHandler::OnLButtonDown.
            for x, y in [(0, 0), (lw // 2, lh // 2), (lw - 1, lh - 1)]:
                cpu.mem_write(point, struct.pack("<ff", x + 0.5, y + 0.5))
                setreg(D, point)
                setreg(SI, point + 20)
                put(frame - 0x18, -4)
                run(0x10047271, 0x100472A9)
                px, py = struct.unpack("<ff", cpu.mem_read(point + 16, 8))
                assert 0 <= px < w and 0 <= py < h
                put(frame + 12, int(px))
                put(frame + 16, int(py))
                run(0x549635, 0x54966C)
                assert (get(frame + 12), get(frame + 16)) == (x, y)
            put(frame + 12, w - 1)
            put(frame + 16, h - 1)
            run(0x549635, 0x54966C)
            assert (get(frame + 12), get(frame + 16)) == (lw - 1, lh - 1)
            check_viewports(w, h, lw, lh)
    check_terrain(cpu, delta, graph, frame, stack, put, get, run)
    check_minimap(cpu, delta, graph, stack, put, get, run)
    print(f"{n} renderer/clip/input/bloom cases and terrain/minimap checks passed at relocation delta {delta:#x}")
    build.diplomacy.exercise(cpu, delta)
    build.heading.exercise(cpu, delta)
    if hd:
        import hd_font
        hd_font.exercise(cpu, delta)


def test_scale():
    for hd in (False, True):
        package = check_package(hd)
        for delta in (0, 0x4000000, 0x80000000):
            exercise(package, delta, hd)


if __name__ == "__main__":
    test_scale()
