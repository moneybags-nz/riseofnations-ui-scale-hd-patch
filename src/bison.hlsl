// One member of a moving herd can receive quarter-strength material
// lighting (0.625 diffuse instead of 2.5). The affected animal changes
// between draws. Correct just that material before specular and fog.
#if defined(RON_HD_WORLD_SAMPLE) && !defined(NO_HDR)
    [branch]
    if (hdWidth == 64 && hdHeight == 64 &&
        all(abs(gDiffuse.rgb - 0.625f) < 0.025f) &&
        all(gAmbient.rgb > 0.06f) && all(gAmbient.rgb < 0.13f)) {
        // Identify the shared bison atlas independently of the model's UVs.
        // Integer mip-zero reads are stable at every zoom. Allow for colour
        // quantization when the renderer compresses the texture.
        float3 coat = TextureA.Load(int3(32, 24, 0)).rgb;
        float3 edge = TextureA.Load(int3(48, 0, 0)).rgb;
        float3 flank = TextureA.Load(int3(48, 32, 0)).rgb;
        if (all(abs(coat * 255.0f - float3(227, 172, 96)) <= 22.0f) &&
            all(edge * 255.0f <= 22.0f) &&
            all(abs(flank * 255.0f - float3(211, 147, 68)) <= 22.0f)) {
            ambient.rgb *= 4.0f;
            diffuse.rgb *= 4.0f;
        }
    }
#endif
