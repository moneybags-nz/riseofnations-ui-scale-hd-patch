"""Compile representative shader permutations with the Windows D3D compiler."""
import ctypes as c
import os
from pathlib import Path

import build


def compile_ps(path, src, defines=b""):
    # Load the matching system DLL for this Python process. The game ships x86 DLLs.
    system = Path(os.environ["SystemRoot"]) / "System32"
    compiler = c.WinDLL(str(system / "d3dcompiler_47.dll"))
    fn = compiler.D3DCompile
    bytecode, errors = c.c_void_p(), c.c_void_p()
    fn.argtypes = [c.c_char_p, c.c_size_t, c.c_char_p, c.c_void_p, c.c_void_p,
                   c.c_char_p, c.c_char_p, c.c_uint, c.c_uint,
                   c.POINTER(c.c_void_p), c.POINTER(c.c_void_p)]
    fn.restype = c.c_int32
    data = defines + src
    name = str(build.ROOT / path).encode("mbcs")
    hr = fn(data, len(data), name, None, 1, b"PS", b"ps_4_0", 0x8000, 0,
            c.byref(bytecode), c.byref(errors))

    def take(obj):
        if not obj:
            return b""
        vtable = c.cast(obj, c.POINTER(c.POINTER(c.c_void_p)))[0]

        def call(index, result):
            return c.WINFUNCTYPE(result, c.c_void_p)(vtable[index])(obj)
        try:
            return c.string_at(call(3, c.c_void_p), call(4, c.c_size_t))
        finally:
            call(2, c.c_ulong)
    output = take(bytecode)
    diagnostics = take(errors)
    assert hr == 0 and output.startswith(b"DXBC"), (hex(hr), diagnostics)
    return output


def test_shaders():
    default = build.original(build.WORLD)
    enhanced, _ = build.shader(build.WORLD)
    options = [
        ("", True),
        ("ENABLE_LIGHTING USE_NORMAL_MAP USE_SPEC_MAP", True),
        ("ENABLE_LIGHTING ENABLE_ALPHA_TEST USE_SPEC_MAP DIFFUSE_AS_SPEC", True),
        ("ENABLE_VERTEX_COLOR_DIFFUSE TL_FAKE_LIGHT", True),
        ("ENABLE_LIGHTING USE_UV1 TEX0_UV1 DELTA_UV", True),
        ("ENABLE_LIGHTING USE_NORMAL_MAP ANIMATE_WATER_NORMALS", False),
        ("TRANSFORM_SCREEN_SPACE ENABLE_VERTEX_COLOR_DIFFUSE NO_HDR", False),
        ("TRANSFORM_SCREEN_SPACE ENABLE_ALPHA_TEST", False),
        ("POINT_SPRITE", False), ("NUKE_FLASH", False), ("TEX0_NOT_BOUND", False),
    ]
    for switches, changes in options:
        flags = "PHOENIX_SHADER_COMPILE USE_UV0 HAS_TEX0 " + switches
        macros = "".join(f"#define {name} 1\n" for name in flags.split())
        macros += ("#define TS_STAGES 1\n#define TS1_COLOROP (vDiff * tex1)\n"
                   "#define TS1_ALPHAOP tex1\n#define ALPHA_TEST_FUNC TEST_GREATER\n")
        old, new = [compile_ps(build.WORLD, s, macros.encode("ascii")) for s in (default, enhanced)]
        assert (old != new) == changes, switches
    old = compile_ps(build.FXAA, build.original(build.FXAA))
    new = compile_ps(build.FXAA, build.shader(build.FXAA)[0])
    assert old != new
    print(f"{len(options) + 1} pairs of shader permutations compiled, HUD bytecode unchanged.")


if __name__ == "__main__":
    test_shaders()
