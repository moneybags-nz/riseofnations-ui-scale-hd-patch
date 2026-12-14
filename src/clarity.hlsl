    // Restore fine contrast in the anti-aliased world before compositing the HUD.
    // Use the same five lookups as FXAA. Leave strong edges alone to avoid halos.
    float hdN = dot(FxaaTexOff(tex, pos, int2(0, -1), rcpFrame).rgb, cLuminanceWeight);
    float hdW = dot(FxaaTexOff(tex, pos, int2(-1, 0), rcpFrame).rgb, cLuminanceWeight);
    float hdE = dot(FxaaTexOff(tex, pos, int2(1, 0), rcpFrame).rgb, cLuminanceWeight);
    float hdS = dot(FxaaTexOff(tex, pos, int2(0, 1), rcpFrame).rgb, cLuminanceWeight);
    float hdM = dot(FxaaTexOff(tex, pos, int2(0, 0), rcpFrame).rgb, cLuminanceWeight);
    float hdMin = min(hdM, min(min(hdW, hdE), min(hdN, hdS)));
    float hdMax = max(hdM, max(max(hdW, hdE), max(hdN, hdS)));
    float hdLuma = dot(OUT.Color.rgb, cLuminanceWeight);
    float hdDetail = hdM - 0.25f * (hdN + hdW + hdE + hdS);
    float hdGain = 0.46f * (1.0f - smoothstep(0.10f, 0.34f, hdMax - hdMin));
    float hdTarget = clamp(hdLuma + hdGain * hdDetail, hdMin - 0.008f, hdMax + 0.008f);
    // Only apply a correction in the direction of detail. Bound the change to 6/255.
    float hdShift = clamp(hdTarget - hdLuma, min(hdGain * hdDetail, 0.0f), max(hdGain * hdDetail, 0.0f));
    OUT.Color.rgb = saturate(OUT.Color.rgb + clamp(hdShift, -0.0235f, 0.0235f));
