// Preserve the native coverage and silhouettes, including alpha-tested leaves.
// Move only the colour lookup towards texel centres on magnified surfaces.
// The unwarped derivatives keep anisotropic filtering stable as the camera moves.
#if !defined(TRANSFORM_SCREEN_SPACE) && !defined(POINT_SPRITE) && !defined(NUKE_FLASH) && !defined(ANIMATE_WATER_NORMALS) && !defined(HAS_SCREEN_REFLECTIONS)
#define RON_HD_WORLD_SAMPLE
    uint hdWidth, hdHeight;
    TextureA.GetDimensions(hdWidth, hdHeight);
    float2 hdSize = max(float2(hdWidth, hdHeight), 1.0f);
    float2 hdDx = ddx(T0UV), hdDy = ddy(T0UV);
    float2 hdFootprint = (abs(hdDx) + abs(hdDy)) * hdSize;
    float2 hdWeight = 0.7f * saturate((1.0f - hdFootprint) * 2.0f);
    float2 hdF = frac(T0UV * hdSize - 0.5f);
    float2 hdUV = T0UV + (smoothstep(0.0f, 1.0f, hdF) - hdF) * hdWeight / hdSize;
    // About one third of a mip level finer when minified.
    float4 hdFine = TextureA.SampleGrad(SamplerA, hdUV, hdDx * 0.8f, hdDy * 0.8f);
    tex1.rgb = lerp(tex1.rgb, hdFine.rgb, saturate(min(tex1.a, hdFine.a) * 8.0f - 7.0f));
#endif
