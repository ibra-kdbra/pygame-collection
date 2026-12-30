"""What the windows of the House of Hours look out on: dawn over the mountains, noon by the sea, a harbour at dusk, the northern
lights, the stars, and the two minutes of a total eclipse.

Everything is worked out for each pixel on the graphics card, so it is as sharp in a 4K window as in a small one, and it moves:
mist drifts, water glitters, curtains of light wave.

    outside = Vista(ctx, "dawn")
    outside.time = seconds
    renderer.backdrop = outside                      # after begin(), in every frame

``Vista.share`` is how much of the eclipse is over (0-1); the other hours have no use for it.
"""

from __future__ import annotations

from ...engine.renderer3d import FRAME_BLOCK, FULLSCREEN_VS, VERSION
from . import art3d

HEAD = VERSION + FRAME_BLOCK + """
in vec2 v_uv;
uniform float time;
uniform float share;
uniform float light;
out vec4 out_color;
const float PI = 3.14159265;

float hash(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x * 7.13); }
float noise(vec2 p) {
    vec2 i = floor(p), f = p - i;
    f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
const mat2 TURN = mat2(0.80, 0.60, -0.60, 0.80);
float fbm(vec2 p, int n) {
    float a = 0.5, s = 0.0;
    for (int i = 0; i < n; i++) { s += a * noise(p); p = TURN * p * 2.03 + 11.7; a *= 0.5; }
    return s;
}
float crests(vec2 p, int n) {                                 // sharp ridges
    float a = 0.5, s = 0.0, w = 1.0;
    for (int i = 0; i < n; i++) {
        float r = 1.0 - abs(noise(p) * 2.0 - 1.0);
        r *= r * w; w = clamp(r * 1.6, 0.0, 1.0);
        s += a * r; p = TURN * p * 2.07 + 5.3; a *= 0.5;
    }
    return s;
}
vec3 rgb(float r, float g, float b) { return pow(vec3(r, g, b) / 255.0, vec3(2.2)); }

// stars drawn for each pixel: always sharp
vec3 stars(vec2 at, float many, float px) {
    vec2 sc = at * 9.0, cell = floor(sc);
    float h = hash(cell);
    if (h > many) return vec3(0.0);
    vec2 middle = vec2(hash(cell + 3.1), hash(cell + 7.7)) * 0.7 + 0.15;
    float d = length(fract(sc) - middle) / max(px * 9.0, 1e-4), b = hash(cell + 1.7);
    vec3 tint = mix(vec3(0.70, 0.80, 1.0), vec3(1.0, 0.86, 0.70), hash(cell + 5.3));
    float twinkle = 0.8 + 0.2 * sin(time * (2.0 + 3.0 * b) + b * 40.0);
    return tint * (0.10 + 2.6 * b * b * b * b) * twinkle * exp(-d * d * (1.5 - b * 0.7));
}
"""

# at: degrees from straight ahead (x) and from the horizon (y), as seen from the camera; px: how many of them a pixel covers
VIEWS = ["""
// ---- dawn: ranges of mountains behind each other, and mist in the valleys between them
float ridge(float x, float seed) {                            // a skyline of peaks: straight slopes, broken by smaller ones
    float s = 0.0, a = 0.5;
    for (int i = 0; i < 6; i++) {
        float n = abs(fract(x + 0.31 * noise(vec2(x * 1.7, seed + float(i)))) - 0.5) * 2.0;       // (0 in a saddle's middle, 1 on a peak)
        s += a * n * (0.55 + 0.9 * hash(vec2(floor(x + 0.5), seed + 3.0 * float(i))));
        x = x * 2.13 + 3.7;
        a *= 0.46;
    }
    return s;
}
vec3 outside(vec2 at, float px) {
    vec2 sun = vec2(-14.5, 5.2);
    float to_sun = length((at - sun) * vec2(1.0, 1.25));
    float up = clamp((at.y + 1.0) / 17.0, 0.0, 1.0);
    vec3 c = mix(rgb(255, 190, 140), rgb(226, 150, 160), smoothstep(0.0, 0.34, up));
    c = mix(c, rgb(120, 128, 190), smoothstep(0.28, 1.0, up));
    c += rgb(255, 200, 130) * 1.6 * exp(-to_sun * 0.22) + rgb(255, 236, 200) * 7.0 * smoothstep(1.55, 1.42, to_sun);
    // long thin clouds, lit from below
    float cl = fbm(vec2(at.x * 0.10 + time * 0.010, at.y * 0.55), 5);
    float veil = smoothstep(0.50, 0.74, cl) * smoothstep(2.0, 6.0, at.y);
    c = mix(c, mix(rgb(255, 170, 130), rgb(196, 140, 170), smoothstep(4.0, 12.0, at.y)) * 1.25, veil * 0.75);
    for (int i = 0; i < 5; i++) {
        float k = float(i) / 4.0, far = 1.0 - k;                    // 0 the furthest, 1 the nearest
        float wide = mix(0.150, 0.062, k);
        float tall = mix(1.4, -4.6, k) + ridge(at.x * wide + float(i) * 7.37 + 0.2, float(i)) * mix(6.2, 8.6, k);
        float d = tall - at.y;
        if (d > 0.0) {
            // the slopes: ribs that run down from the crests, snow where it is steep and high
            float rib = crests(vec2(at.x * wide * 7.0 + d * 0.30, d * 0.42 + float(i) * 9.0), 5);
            float side = clamp(0.5 + (rib - 0.42) * 1.9 + (sun.x < at.x ? -0.08 : 0.08), 0.0, 1.0);
            vec3 rock = mix(rgb(66, 62, 104), rgb(178, 122, 124), side);
            vec3 snow = mix(rgb(128, 134, 196), rgb(255, 214, 186), side);
            float white = smoothstep(4.6, 0.6, d + rib * 2.4) * (1.0 - k * 0.8);
            vec3 m = mix(rock, snow, white) * mix(0.95, 0.42, k);
            float mist = 1.0 - exp(-d * mix(0.34, 0.16, k) * (0.6 + 0.8 * fbm(vec2(at.x * 0.16 - time * 0.02 * (1.0 + k), at.y * 0.4 + float(i)), 4)));
            vec3 air = mix(rgb(255, 186, 150), rgb(188, 150, 184), clamp(to_sun / 18.0, 0.0, 1.0)) * 1.05;
            m = mix(m, air, clamp(far * 0.55 + mist * mix(0.75, 0.55, k), 0.0, 0.96));
            c = mix(c, m, smoothstep(0.0, px * 1.4, d));
        }
    }
    return c;
}
""", """
// ---- noon: the sea, a white town on its headland, and tall clouds
float house(vec2 q, float seed) {                                    // a flat-roofed box, 0 outside, or how it is lit
    float w = 0.34 + 0.12 * hash(vec2(seed, 1.0)), h = 0.45 + 0.8 * hash(vec2(seed, 2.0));
    if (abs(q.x) > w || q.y > h || q.y < 0.0) return 0.0;
    float lit = q.x < w * 0.25 ? 1.0 : 0.70;
    vec2 win = vec2(fract((q.x + w) / 0.26), fract(q.y / 0.34));
    if (hash(floor(vec2((q.x + w) / 0.26, q.y / 0.34)) + seed) > 0.45 && abs(win.x - 0.5) < 0.17 && abs(win.y - 0.55) < 0.24) lit *= 0.42;
    return lit;
}
vec3 outside(vec2 at, float px) {
    float up = clamp(at.y / 17.0, 0.0, 1.0);
    vec3 c = mix(rgb(186, 224, 240), rgb(70, 150, 224), pow(up, 0.62));
    // cumulus: billows with light on their tops
    vec2 q = vec2(at.x * 0.115 + time * 0.006, at.y * 0.17);
    float base = fbm(q + vec2(3.0, 0.0), 6), upper = fbm(q + vec2(3.0, 0.16) + vec2(-0.05, 0.0), 6);
    float there = smoothstep(0.47, 0.60, base + 0.10 * smoothstep(9.0, 3.0, at.y) - 0.06) * smoothstep(0.6, 2.4, at.y);
    float lit = clamp(0.62 + (base - upper) * 5.0, 0.0, 1.0);
    c = mix(c, mix(rgb(150, 176, 206), rgb(255, 252, 244), lit) * 1.12, there);
    if (at.y < 0.0) {
        // the sea, in perspective: rows of small waves, green over the sand
        float far = 1.0 / max(-at.y, 0.02);
        vec2 w = vec2(at.x * far * 0.42, far * 5.0);
        float wave = fbm(w * vec2(1.6, 2.2) + vec2(time * 0.10, time * 0.35), 4);
        float deep = smoothstep(0.0, 7.0, -at.y);
        vec3 water = mix(rgb(24, 104, 176), rgb(38, 176, 184), deep);
        water = mix(water, c, 0.30 * exp(at.y * 0.8)) * (0.78 + 0.5 * wave);
        float glint = pow(noise(w * vec2(9.0, 8.0) + vec2(time * 0.9, -time * 1.3)), 14.0) * smoothstep(9.0, 0.0, abs(at.x + 13.0));
        c = water + vec3(1.0, 0.97, 0.88) * glint * 6.0;
        float surf = smoothstep(0.05, 0.0, abs(at.y + 7.3 + 0.35 * sin(at.x * 0.8 + sin(time * 0.5) * 0.8) + 0.3 * wave));
        c = mix(c, vec3(1.0), surf * 0.7);
    }
    // the headland, with its town going up in steps and a lighthouse on top
    float land = 3.6 * exp(-pow((at.x - 15.5) / 3.9, 2.0)) + 0.7 * exp(-pow((at.x - 10.5) / 2.4, 2.0)) + 0.35 * (fbm(vec2(at.x * 0.9, 4.0), 4) - 0.5) - 0.12;
    float back = 2.1 * exp(-pow((at.x + 17.0) / 6.0, 2.0)) + 0.9 * (fbm(vec2(at.x * 0.3, 8.0), 4) - 0.5) - 0.25;
    if (at.y > 0.0) c = mix(c, mix(rgb(120, 160, 186), rgb(150, 190, 206), at.y / 2.0), smoothstep(0.0, px, back - at.y) * 0.85);
    if (at.y > -0.02) {
        float g = fbm(at * vec2(2.2, 3.0), 4);
        c = mix(c, mix(rgb(72, 104, 62), rgb(176, 156, 108), g) * (0.65 + 0.5 * g), smoothstep(0.0, px, land - at.y));
        for (int row = 5; row >= 0; row--) {
            float y0 = 0.18 + float(row) * 0.52, step_ = 0.62, i = floor(at.x / step_ + 0.5 * float(row));
            for (int s = 0; s < 1; s++) {
                float mid = (i + 0.5 - 0.5 * float(row)) * step_, seed = i * 7.0 + float(row) * 31.0;
                float ground = 3.6 * exp(-pow((mid - 15.5) / 3.9, 2.0)) - 0.12;
                if (ground < y0 + 0.10 || hash(vec2(seed, 9.0)) > 0.86) continue;
                float lit2 = house(at - vec2(mid, y0), seed);
                if (lit2 > 0.0) c = mix(rgb(250, 244, 230), rgb(246, 214, 176), step(0.72, hash(vec2(seed, 4.0)))) * lit2 * vec3(1.0, 0.99, 0.97) * 1.05;
            }
        }
        // white, with two red bands; its lamp waits for the night
        vec2 q = at - vec2(15.6, 3.30);
        float lw = 0.34 - 0.075 * q.y, shade = q.x < 0.10 ? 1.0 : 0.72;
        if (q.y > -0.4 && q.y < 2.0 && abs(q.x) < lw) c = (abs(q.y - 0.55) < 0.17 || abs(q.y - 1.35) < 0.17 ? rgb(206, 66, 48) : rgb(252, 246, 234)) * shade;
        if (abs(q.y - 2.04) < 0.05 && abs(q.x) < 0.30) c = rgb(60, 66, 76);
        if (q.y > 2.09 && q.y < 2.42 && abs(q.x) < 0.17) c = abs(fract(q.x / 0.113 + 0.5) - 0.5) < 0.10 ? rgb(60, 66, 76) : rgb(255, 240, 196) * 1.15;
        if (q.y >= 2.42 && q.y < 2.66 && abs(q.x) < 0.22 * (1.0 - (q.y - 2.42) / 0.26)) c = rgb(186, 56, 42) * shade;
    }
    return c;
}
""", """
// ---- dusk: a harbour full of ships and chimneys, against a low red sun
float roofs(float x, float seed, float wide, float low, float high) {
    float i = floor(x / wide), f = fract(x / wide), h = hash(vec2(i, seed));
    float top = mix(low, high, h * h);
    if (hash(vec2(i, seed + 3.0)) > 0.55) top += 0.55 * wide * (0.5 - abs(f - 0.5));                    // a gable
    if (hash(vec2(i, seed + 5.0)) > 0.76 && abs(f - 0.72) < 0.055) top += high * 0.55;                  // a chimney
    return top;
}
vec3 sky_at(vec2 at) {
    vec2 sun = vec2(15.0, 2.6);
    float up = clamp(at.y / 17.0, 0.0, 1.0), to_sun = length(at - sun);
    vec3 c = mix(rgb(255, 156, 72), rgb(232, 88, 84), smoothstep(0.0, 0.30, up));
    c = mix(c, rgb(120, 62, 120), smoothstep(0.24, 0.62, up));
    c = mix(c, rgb(46, 44, 96), smoothstep(0.56, 1.0, up));
    c += rgb(255, 170, 80) * 1.3 * exp(-to_sun * 0.24);
    float bands = fbm(vec2(at.x * 0.07 - time * 0.006, at.y * 0.9), 6);
    float veil = smoothstep(0.48, 0.62, bands) * smoothstep(0.8, 3.0, at.y);
    c = mix(c, mix(rgb(255, 128, 72), rgb(92, 48, 96), smoothstep(0.40, 0.75, bands + at.y * 0.02)) * 1.1, veil * 0.8);
    float disc = smoothstep(1.92, 1.80, to_sun);
    c = mix(c, rgb(255, 206, 120) * 7.0, disc * (1.0 - veil * 0.75));
    return c;
}
vec3 outside(vec2 at, float px) {
    bool water = at.y < 0.0;
    vec2 p = at;
    float ripple = 0.0;
    if (water) {
        float far = 1.0 / max(-at.y, 0.03);
        ripple = fbm(vec2(at.x * far * 0.9, far * 9.0 + time * 0.35), 4) - 0.47;
        p = vec2(at.x + ripple * 1.1, -at.y * 0.92 + ripple * 0.9);
        p.y = max(p.y, 0.01);
    }
    vec3 c = sky_at(p);
    // three rows of the town, each nearer and darker
    for (int i = 0; i < 3; i++) {
        float k = float(i) / 2.0, seed = float(i) * 13.0 + 2.0;
        float top = roofs(p.x + float(i) * 3.7, seed, mix(1.1, 1.7, k), mix(0.7, 0.3, k), mix(3.4, 2.0, k));
        float tx = p.x + 14.2;                                                              // the harbour's clock tower, with a flat roof
        bool tower = i == 1 && abs(tx) < (p.y > 5.15 && p.y < 5.42 ? 0.62 : 0.48);
        if (tower) top = max(top, 5.42);
        vec3 wall = mix(rgb(150, 72, 78), rgb(34, 22, 36), k);
        vec2 cell = floor(p * vec2(7.0, 6.0) / mix(0.8, 1.2, k)), f = fract(p * vec2(7.0, 6.0) / mix(0.8, 1.2, k));
        if (hash(cell + seed) > 0.72 && abs(f.x - 0.5) < 0.28 && abs(f.y - 0.5) < 0.32) wall = rgb(255, 190, 92) * (0.8 + 1.0 * hash(cell + 2.0));
        if (tower && p.y > 3.6) {
            vec2 q = vec2(tx, p.y - 4.52);
            float r = length(q), t = atan(q.x, q.y);
            wall = rgb(92, 48, 60);
            if (r < 0.37) wall = rgb(255, 214, 132) * 1.5;
            if (r < 0.35 && r > 0.29 && abs(fract(t * 6.0 / PI + 0.5) - 0.5) < 0.14) wall = rgb(70, 34, 40);
            // twenty past eight, as on the dial in the window
            vec2 h = vec2(sin(4.363), cos(4.363)), m = vec2(sin(2.094), cos(2.094));
            if (dot(q, h) > 0.0 && dot(q, h) < 0.19 && abs(dot(q, vec2(-h.y, h.x))) < 0.030) wall = rgb(50, 24, 32);
            if (dot(q, m) > 0.0 && dot(q, m) < 0.29 && abs(dot(q, vec2(-m.y, m.x))) < 0.022) wall = rgb(50, 24, 32);
        }
        c = mix(c, wall, smoothstep(0.0, px, top - p.y));
    }
    // cranes on the quay
    for (int i = 0; i < 3; i++) {
        float x = p.x - (i == 0 ? 11.4 : i == 1 ? 20.6 : -18.0), s = i == 1 ? -0.8 : 1.0;
        float mast = smoothstep(px, 0.0, abs(x) - 0.07) * step(p.y, 6.6);
        float arm = smoothstep(px, 0.0, abs(p.y - 5.6 - s * x * 0.42) - 0.05) * step(-1.3, s * x) * step(s * x, 3.6);
        float tie = smoothstep(px, 0.0, abs(p.y - 6.6 - s * x * 0.16) - 0.022) * step(-1.3, s * x) * step(s * x, 3.6);
        float rope = smoothstep(px, 0.0, abs(s * x - 3.4) - 0.02) * step(4.0, p.y) * step(p.y, 7.0);
        c = mix(c, rgb(26, 18, 32), clamp(mast + arm + tie + rope, 0.0, 1.0));
    }
    // smoke that leans with the wind
    for (int i = 0; i < 2; i++) {
        vec2 q = p - vec2(i == 0 ? -12.0 : 16.8, 2.4);
        float lean = q.x - q.y * 0.55 - 0.5 * sin(q.y * 0.8 - time * 0.4);
        float puff = fbm(vec2(q.x * 0.9, q.y * 0.7 - time * 0.30) + float(i) * 9.0, 5);
        float thick = smoothstep(0.34, 0.62, puff) * smoothstep(0.25 + q.y * 0.28, 0.0, abs(lean)) * smoothstep(0.0, 0.5, q.y) * smoothstep(9.0, 2.0, q.y);
        c = mix(c, mix(rgb(84, 48, 68), rgb(255, 150, 96), puff * 0.8), thick * 0.75);
    }
    if (water) {
        c = c * mix(vec3(0.62, 0.52, 0.58), vec3(0.85), clamp(-at.y / 8.0, 0.0, 1.0)) * (0.85 + ripple * 1.6);
        vec2 hull = at - vec2(-15.6, -2.3 + 0.04 * sin(time * 0.9));
        float body = step(abs(hull.x) - 0.35 * hull.y, 2.0) * step(-0.75, hull.y) * step(hull.y, 0.0);
        c = mix(c, rgb(28, 18, 30), body);
    }
    // and the ship's masts stand up into the sky
    vec2 m = at - vec2(-15.6, -2.3 + 0.04 * sin(time * 0.9));
    if (m.y > -0.05 && m.y < 6.0) {
        float rig = smoothstep(px, 0.0, abs(m.x + 0.75) - 0.05) + smoothstep(px, 0.0, abs(m.x - 0.75) - 0.05) * step(m.y, 5.0)
                  + smoothstep(px, 0.0, abs(abs(m.x + 0.75) * 3.2 + m.y - 5.9) - 0.03) + smoothstep(px, 0.0, abs(abs(m.x - 0.75) * 3.2 + m.y - 4.9) - 0.03);
        vec2 sail = vec2(abs(m.x + 0.75), m.y - 2.2);
        rig += 0.92 * step(sail.x, 0.62 + 0.10 * sin(m.y * 2.0)) * step(0.0, sail.y) * step(sail.y, 2.4) * step(0.05, abs(sail.y - 1.2));
        c = mix(c, rgb(40, 24, 38), clamp(rig, 0.0, 1.0));
    }
    return c;
}
""", """
// ---- the northern lights over a frozen sea
vec3 curtain(vec2 at) {
    vec3 sum = vec3(0.0);
    for (int i = 0; i < 3; i++) {
        float k = float(i);
        float x = at.x * (0.10 + 0.03 * k) + k * 5.0;
        float fold = 3.4 + 2.3 * k + 2.6 * (fbm(vec2(x * 0.9 + time * 0.020, k + time * 0.012), 4) - 0.5) * 2.0 + 0.9 * sin(x * 1.7 + time * 0.10 + k);
        float h = at.y - fold;
        float rays = 0.35 + 0.65 * noise(vec2(x * 16.0 + sin(at.y * 0.12) * 0.8 + time * 0.10, time * 0.25 + k * 7.0));
        rays *= 0.55 + 0.75 * noise(vec2(x * 46.0 - time * 0.2, time * 0.4 + k));
        float body = smoothstep(-0.30, 0.35, h) * exp(-max(h, 0.0) * (0.24 + 0.05 * k)) * rays;
        vec3 tint = mix(rgb(70, 255, 170), rgb(70, 150, 255), smoothstep(0.5, 6.5, h));
        tint = mix(tint, rgb(206, 80, 240), smoothstep(4.0, 11.0, h) * 0.8);
        tint = mix(rgb(210, 90, 170), tint, smoothstep(-0.2, 0.5, h) * 0.55 + 0.45);
        sum += tint * body * (1.55 - 0.35 * k);
    }
    return sum;
}
vec3 outside(vec2 at, float px) {
    bool water = at.y < -0.6;
    vec2 p = at;
    float ripple = 0.0;
    if (water) {
        float far = 1.0 / max(-at.y - 0.55, 0.04);
        ripple = fbm(vec2(at.x * far * 0.5, far * 4.0), 3) - 0.45;
        p = vec2(at.x + ripple * 0.7, -at.y - 1.2 + ripple * 0.5);
    }
    float up = clamp(p.y / 17.0, 0.0, 1.0);
    vec3 c = mix(rgb(34, 72, 112), rgb(12, 20, 54), pow(up, 0.6));
    if (!water) c += stars(at, 0.05, px) * (0.35 + 0.65 * up);
    c += curtain(p);
    // ice mountains, with the light of the sky on their snow
    for (int i = 0; i < 2; i++) {
        float k = float(i);
        float tall = mix(2.2, 0.7, k) + (crests(vec2(p.x * mix(0.17, 0.12, k) + 9.0 * k + 40.0, 1.0 + k), 5) - 0.35) * mix(5.5, 4.0, k);
        float d = tall - p.y;
        if (d > 0.0 && p.y > -0.7) {
            float rib = crests(vec2(p.x * 0.8 + d * 0.35, d * 0.45 + k * 5.0), 5);
            vec3 snow = mix(rgb(22, 44, 86), rgb(120, 206, 206), clamp((rib - 0.22) * 1.7, 0.0, 1.0)) * mix(1.0, 0.72, k);
            c = mix(c, mix(snow, rgb(40, 96, 128), 0.40 - 0.25 * k), smoothstep(0.0, px, d));
        }
    }
    if (water) {
        c *= 0.62;
        // floes: pale plates with dark water between
        float far = 1.0 / max(-at.y - 0.5, 0.05);
        vec2 q = vec2(at.x * far * 0.55, far * 5.5);
        float plate = smoothstep(0.50, 0.56, fbm(q * 1.3 + vec2(time * 0.01, 0.0), 4)) * smoothstep(-0.8, -2.0, at.y);
        c = mix(c, rgb(120, 190, 210) * (0.32 + 0.35 * noise(q * 6.0)), plate * 0.85);
    }
    return c;
}
""", """
// ---- the stars: the river of them, a great ringed world, and a small moon
vec3 outside(vec2 at, float px) {
    vec3 c = mix(rgb(10, 10, 34), rgb(6, 6, 20), clamp(at.y / 16.0, 0.0, 1.0));
    float s = 0.86, k = 0.51;                                         // the river runs up to the right
    vec2 q = vec2(at.x * s + at.y * k, -at.x * k + at.y * s);
    float across = q.y + 5.4 + 2.0 * (fbm(vec2(q.x * 0.10, 3.0), 3) - 0.5);
    float river = exp(-across * across * 0.030);
    float gas = fbm(q * vec2(0.16, 0.24) + vec2(time * 0.003, 0.0), 6), dust = fbm(q * vec2(0.24, 0.40) + 20.0, 6);
    vec3 glow = mix(rgb(98, 92, 200), rgb(236, 150, 186), smoothstep(0.35, 0.65, gas));
    glow = mix(glow, rgb(255, 214, 170), exp(-across * across * 0.16) * 0.7);
    c += glow * river * (0.20 + 1.5 * gas * gas) * smoothstep(0.62, 0.36, dust * exp(-across * across * 0.02));
    c += rgb(60, 150, 190) * 0.5 * smoothstep(0.52, 0.8, fbm(at * 0.17 + 7.0, 5));
    c += stars(at, 0.035 + 0.15 * river, px) + stars(at * 2.3 + 31.0, 0.02 + 0.16 * river, px * 2.3) * 0.5;
    // the ringed world, lit from the right
    vec2 p = at - vec2(15.0, 6.2);
    vec3 sun = normalize(vec3(0.72, 0.42, 0.42));
    float big = 2.7, r = length(p);
    float tilt = 0.34, lean = -0.38;
    vec2 e = vec2(p.x * cos(lean) - p.y * sin(lean), p.x * sin(lean) + p.y * cos(lean));
    float ring = length(vec2(e.x, e.y / tilt)) / big;
    float bands = smoothstep(1.32, 1.38, ring) * smoothstep(2.28, 2.20, ring) * (0.35 + 0.65 * noise(vec2(ring * 26.0, 1.0))) * (1.0 - 0.9 * smoothstep(0.03, 0.0, abs(ring - 1.86)));
    if (r < big) {
        vec3 n = vec3(p / big, sqrt(max(1.0 - r * r / (big * big), 0.0)));
        float lat = n.y * cos(lean) + n.x * sin(lean);
        float belts = fbm(vec2(lat * 7.0 + 0.4 * fbm(vec2(n.x * 5.0 + time * 0.01, lat * 9.0), 4), 2.0), 5);
        vec3 body = mix(rgb(206, 132, 88), rgb(255, 226, 180), smoothstep(0.25, 0.70, belts));
        float lit = smoothstep(-0.12, 0.9, dot(n, sun));
        float shade = 1.0 - 0.6 * smoothstep(0.10, 0.02, abs(lat - 0.20));
        vec3 world = body * lit * shade * 1.35 + rgb(120, 140, 255) * 0.30 * pow(1.0 - n.z, 3.0) * smoothstep(-0.3, 0.5, dot(n, sun));
        c = mix(c, world, smoothstep(big, big - px * 1.5, r));
    } else {
        c += rgb(255, 190, 140) * 0.10 * exp(-(r - big) * 1.6);
    }
    bool before = e.y < 0.0 || r > big;
    float hidden = step(0.0, -dot(p, sun.xy)) * smoothstep(big, big * 0.96, abs(p.x * sun.y - p.y * sun.x) / length(sun.xy)) * step(0.0, e.y);
    if (before) c = mix(c, rgb(240, 206, 166) * 1.1 * (1.0 - 0.85 * hidden), bands * 0.82);
    // and its moon
    vec2 m = at - vec2(-15.2, 8.4);
    float mr = length(m) / 1.15;
    if (mr < 1.0) {
        vec3 n = vec3(m / 1.15, sqrt(1.0 - mr * mr));
        float holes = fbm(n.xy * 4.0 + 3.0, 5);
        c = mix(c, mix(rgb(120, 124, 160), rgb(226, 226, 240), holes) * smoothstep(-0.05, 0.8, dot(n, sun)) * 1.1, smoothstep(1.0, 0.98, mr));
    }
    // now and then one falls
    float when = floor(time / 5.0), part = fract(time / 5.0) * 5.0;
    vec2 from = vec2(mix(-20.0, 20.0, hash(vec2(when, 1.0))), 12.0 - 3.0 * hash(vec2(when, 2.0))), way = normalize(vec2(0.85, -0.5));
    vec2 t = at - from - way * part * 22.0;
    float along = dot(t, -way), off = abs(dot(t, vec2(way.y, -way.x)));
    if (part < 0.8) c += vec3(0.8, 0.9, 1.0) * 2.5 * step(0.0, along) * exp(-along * 0.9) * smoothstep(px * 1.5, 0.0, off);
    return c;
}
""", """
// ---- the eclipse: a black sun with its crown, a red horizon all round, and flat hills of red stone in the desert
vec3 outside(vec2 at, float px) {
    vec2 sun = vec2(14.9, 6.6);
    float up = clamp(at.y / 17.0, 0.0, 1.0);
    vec3 c = mix(rgb(255, 128, 60) * 0.9, rgb(120, 62, 92), smoothstep(0.0, 0.16, up));
    c = mix(c, rgb(30, 38, 84), smoothstep(0.12, 0.42, up));
    c = mix(c, rgb(12, 16, 44), smoothstep(0.40, 1.0, up));
    c += stars(at, 0.03, px) * smoothstep(4.0, 9.0, at.y);
    float haze = fbm(vec2(at.x * 0.08 + time * 0.005, at.y * 0.8), 5);
    c = mix(c, rgb(190, 84, 74) * 0.6, smoothstep(0.50, 0.70, haze) * smoothstep(6.5, 1.0, at.y) * 0.7);
    vec2 p = at - sun;
    float big = 1.72, r = length(p) / big, a = atan(p.y, p.x);
    if (r > 0.94) {
        // the crown: streamers that reach far out along the sun's middle, and fine threads
        float far = r - 1.0;
        float reach = 0.55 + 0.55 * pow(abs(cos(a - 0.35)), 3.0) + 0.45 * fbm(vec2(a * 2.2 + 9.0, 1.0), 4);
        float thread = 0.55 + 0.9 * fbm(vec2(a * 13.0, r * 0.9 - time * 0.03), 4);
        float crown = exp(-max(far, 0.0) / (0.24 * reach + 0.02)) * thread * 1.9 + exp(-max(far, 0.0) * 9.0) * 1.6 + 0.10 * exp(-max(far, 0.0) * 0.9);
        c += vec3(0.92, 0.95, 1.0) * crown * smoothstep(0.985, 1.0, r);
        // flames at its edge
        float flame = pow(noise(vec2(a * 5.0 + 2.0, 4.0)), 5.0) * 1.6;
        c += rgb(255, 72, 90) * 5.0 * smoothstep(0.02 + 0.16 * flame, 0.0, far) * smoothstep(0.99, 1.0, r) * step(0.02, flame);
    }
    if (r < 1.0) {
        c = mix(rgb(8, 8, 18), rgb(24, 26, 46), 0.35 * fbm(p * 1.6, 4) * smoothstep(1.0, 0.2, r));
        // when time runs out the sun comes back: one bead of it at the edge
    }
    float last = smoothstep(0.90, 1.0, share);
    vec2 bead = p - big * vec2(cos(2.45), sin(2.45));
    c += rgb(255, 246, 226) * last * (40.0 * exp(-dot(bead, bead) * 26.0) + 5.0 * exp(-length(bead) * 1.7));
    // flat hills and dunes against the glow
    for (int i = 0; i < 4; i++) {
        vec2 q = at - (i == 0 ? vec2(-22.0, 0.0) : i == 1 ? vec2(20.8, 0.0) : i == 2 ? vec2(-13.6, 0.0) : vec2(11.6, 0.0));
        float high = i == 0 ? 3.3 : i == 1 ? 2.7 : i == 2 ? 4.6 : 1.7, wide = i == 0 ? 3.6 : i == 1 ? 3.2 : i == 2 ? 1.15 : 1.5;
        float rag = 0.34 * (fbm(vec2(q.y * 1.3 + float(i) * 7.0, float(i)), 4) - 0.5), top = high + 0.22 * (fbm(vec2(at.x * 0.9, float(i) + 5.0), 4) - 0.5);
        float foot = 1.5 * pow(clamp(1.0 - q.y / (high * 0.62), 0.0, 1.0), 1.6);                       // what has fallen off them lies at their feet
        float in_ = min(wide + foot + rag - abs(q.x), top - q.y);
        if (q.y >= -0.2 && in_ > 0.0) {
            float beds = fbm(vec2(at.x * 0.10, q.y * 3.4 + float(i)), 4), gully = fbm(vec2(q.x * 2.4 + float(i) * 3.0, q.y * 0.25), 4);
            vec3 stone = mix(rgb(44, 24, 36), rgb(128, 58, 50), 0.55 * beds + 0.35 * smoothstep(2.0, 0.0, q.y) + 0.20 * gully);
            c = mix(c, stone * (0.62 + 0.55 * gully), smoothstep(0.0, px, in_));
        }
    }
    float dune = 0.5 * fbm(vec2(at.x * 0.22, 3.0), 3) - 0.1;
    if (at.y < dune) {
        float g = fbm(vec2(at.x * 0.5, at.y * 2.6), 5);
        c = mix(rgb(104, 48, 44), rgb(26, 16, 28), clamp(-at.y / 5.0 + 0.25, 0.0, 1.0)) * (0.6 + 0.8 * g);
    }
    return c;
}
"""]

MAIN = """
void main() {
    vec4 p = inv_view_proj * vec4(v_uv * 2.0 - 1.0, 1.0, 1.0);
    vec3 d = normalize(p.xyz / p.w - camera.xyz);
    vec2 at = vec2(atan(d.x, -d.z), asin(clamp(d.y, -1.0, 1.0))) * 180.0 / PI;
    float px = max(length(vec2(dFdx(at.y), dFdy(at.y))), 1e-4);
    out_color = vec4(max(outside(at, px), 0.0) * light, 1.0);
}
"""


class Vista:
    """One hour of the day, for ``Renderer3D.backdrop``."""

    def __init__(self, ctx, hall: str, light: float = 1.0):
        self.hall = hall
        self.time = 0.0
        self.share = 0.0
        self.light = light
        self.prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=HEAD + VIEWS[art3d.LOOKS[hall].vista] + MAIN)
        self.vao = ctx.vertex_array(self.prog, [])

    def paint(self, renderer, mirrored: bool = False) -> None:
        """Called by the renderer with its frame's view bound, behind everything solid."""
        for name, value in (("time", self.time), ("share", self.share), ("light", self.light)):
            if name in self.prog:
                self.prog[name].value = float(value)
        self.vao.render(vertices=3)

    def release(self) -> None:
        self.vao.release()
        self.prog.release()
