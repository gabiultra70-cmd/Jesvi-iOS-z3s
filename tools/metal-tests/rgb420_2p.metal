#include <metal_stdlib>
using namespace metal;

kernel void rd(texture2d<float, access::read> t [[texture(0)]], device float4 *o [[buffer(0)]],
               uint2 g [[thread_position_in_grid]]) {
    o[g.y * 8 + g.x] = t.read(g);
}

kernel void sm(texture2d<float> t [[texture(0)]], device float4 *o [[buffer(0)]],
               uint2 g [[thread_position_in_grid]]) {
    constexpr sampler s(filter::nearest);
    o[g.y * 8 + g.x] = t.sample(s, (float2(g) + 0.5) / 8.0);
}

kernel void wr(texture2d<float, access::write> t [[texture(0)]], uint2 g [[thread_position_in_grid]]) {
    t.write(float4(float(g.x * 16 + g.y) / 255.0, float(100 + g.x + 8 * g.y) / 255.0,
                   float(200 - g.x - 8 * g.y) / 255.0, 1), g);
}
