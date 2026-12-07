#version 440

layout(location = 0) in vec2 vUv;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 uDims;        // x=width, y=height, z=reserved, w=accentStrength
    vec4 uRadii;       // x=topRadius, y=bottomRadius, z=squircleExp, w=reserved
    vec4 uTopColor;    // card stock top
    vec4 uBottomColor; // card stock bottom
    vec4 uBorderColor; // hairline rule
    vec4 uAccentColor; // stamp accent rgba
};

// Asymmetric superellipse rounded box SDF supporting capsules and top notches.
float shapedSdf(vec2 p, vec2 halfSize, float rTop, float rBot, float expN) {
    float r = (p.y < 0.0) ? rTop : rBot;
    r = min(r, min(halfSize.x, halfSize.y));
    vec2 inner = max(halfSize - vec2(r), vec2(0.0));
    vec2 dxy = abs(p) - inner;
    vec2 q = max(dxy, vec2(0.0));
    float outside = (q.x > 0.0 || q.y > 0.0)
        ? pow(pow(max(q.x, 1e-4), expN) + pow(max(q.y, 1e-4), expN), 1.0 / expN)
        : 0.0;
    return min(max(dxy.x, dxy.y), 0.0) + outside - r;
}

// Cheap per-pixel paper grain.
float grain(vec2 p) {
    return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453);
}

void main() {
    vec2 size = max(uDims.xy, vec2(2.0));
    float rTop = max(0.0, uRadii.x);
    float rBot = max(2.0, uRadii.y);
    float expN = clamp(uRadii.z, 2.0, 4.0);
    float isNotch = 1.0 - step(0.5, rTop);

    // Extend the top bound on notches so the bezel seam disappears.
    float topY = mix(-size.y * 0.5 + 1.0, -size.y * 0.5 - 2.5, isNotch);
    float botY = size.y * 0.5 - 1.0;
    float centerY = 0.5 * (topY + botY);
    vec2 halfSize = vec2(size.x * 0.5 - 1.0, 0.5 * (botY - topY));
    vec2 pos = vec2((vUv.x - 0.5) * size.x, (vUv.y - 0.5) * size.y - centerY);

    float dist = shapedSdf(pos, halfSize, rTop, rBot, expN);
    float edgeMask = 1.0 - smoothstep(-0.75, 0.75, dist);
    if (edgeMask <= 0.001) {
        fragColor = vec4(0.0);
        return;
    }

    float gradT = clamp(vUv.y, 0.0, 1.0);
    vec3 col = mix(uTopColor.rgb, uBottomColor.rgb, gradT);
    float alpha = mix(uTopColor.a, uBottomColor.a, gradT);

    // Fine achromatic grain plus a slow paper fiber.
    float noise = grain(gl_FragCoord.xy) - 0.5;
    float fiber = sin(gl_FragCoord.y * 0.9) * 0.004;
    col += vec3(noise * 0.012 + fiber);

    // Soft accent stamp bleed along the left edge.
    float bleed = smoothstep(0.18, 0.0, vUv.x) * uAccentColor.a * 0.10 * uDims.w;
    col = mix(col, uAccentColor.rgb, clamp(bleed, 0.0, 0.12));

    // Crisp 1px hairline border, no specular rim.
    float hairline = 1.0 - smoothstep(0.0, 1.0, abs(dist + 0.5));
    col = mix(col, uBorderColor.rgb, clamp(hairline * uBorderColor.a, 0.0, 1.0));

    // Inner top rule ~4px below the edge; skip zero-radius notch tops.
    float topRule = (1.0 - smoothstep(0.0, 1.0, abs(vUv.y * size.y - 4.0)))
        * step(2.0, rTop);
    col = mix(col, uBorderColor.rgb, clamp(topRule * uBorderColor.a * 0.6, 0.0, 1.0));

    // Darker 1px inner bottom edge reads as sheet thickness.
    float bottomEdge = 1.0 - smoothstep(0.0, 1.0, abs(vUv.y * size.y - (size.y - 2.0)));
    col *= 1.0 - 0.20 * bottomEdge;

    float outAlpha = clamp(alpha * edgeMask, 0.0, 1.0);
    fragColor = vec4(col * outAlpha, outAlpha) * qt_Opacity;
}
