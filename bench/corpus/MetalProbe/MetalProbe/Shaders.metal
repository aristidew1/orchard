// MetalProbe shaders, compiled by the build into the app's default.metallib.

#include <metal_stdlib>
using namespace metal;

// MARK: - compute

/// out_sum[i] = a[i] + b[i], out_product[i] = a[i] * b[i] (no fused multiply-add: two separate results).
kernel void add_multiply(device const float *a [[buffer(0)]],
                         device const float *b [[buffer(1)]],
                         device float *out_sum [[buffer(2)]],
                         device float *out_product [[buffer(3)]],
                         constant uint &count [[buffer(4)]],
                         uint id [[thread_position_in_grid]]) {
    if (id >= count) {
        return;
    }
    out_sum[id] = a[id] + b[id];
    out_product[id] = a[id] * b[id];
}

/// Integer work that must be bit-exact everywhere: a per-element xorshift hash and an atomic sum.
kernel void hash_reduce(device const uint *input [[buffer(0)]],
                        device uint *hashes [[buffer(1)]],
                        device atomic_uint *total [[buffer(2)]],
                        uint id [[thread_position_in_grid]]) {
    uint x = input[id] * 2654435761u + 1u;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    hashes[id] = x;
    atomic_fetch_add_explicit(total, input[id], memory_order_relaxed);
}

// MARK: - render

struct VertexOut {
    float4 position [[position]];
    float4 color;
};

vertex VertexOut triangle_vertex(uint vid [[vertex_id]],
                                 constant float2 *positions [[buffer(0)]],
                                 constant float4 *colors [[buffer(1)]]) {
    VertexOut out;
    out.position = float4(positions[vid], 0.0, 1.0);
    out.color = colors[vid];
    return out;
}

fragment float4 triangle_fragment(VertexOut in [[stage_in]]) {
    return in.color;
}

/// A flat color, so that coverage (rasterization rules) can be checked independently of interpolation.
fragment float4 solid_fragment(VertexOut in [[stage_in]], constant float4 &color [[buffer(0)]]) {
    return color;
}
