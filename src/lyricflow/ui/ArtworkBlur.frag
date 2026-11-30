#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform Parameters {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 texelStep;
    float sigma;
    float feather;
} params;

layout(binding = 1) uniform sampler2D source;

void main()
{
    vec2 uv = qt_TexCoord0;
    vec4 sum = texture(source, uv);
    float totalWeight = 1.0;
    // Both passes narrow the kernel as the sample approaches the bottom edge.
    float profile = pow(clamp(1.0 - uv.y, 0.0, 1.0), 1.4);
    float sigma = max(params.sigma * profile, 0.01);
    float radius = min(45.0, ceil(3.0 * sigma));
    float first = exp(-0.5 / (sigma * sigma));
    float ratioStep = first * first;
    float ratio = first * ratioStep;

    // Step through Gaussian weights using their successive ratios.
    // Bilinear filtering combines adjacent taps, halving texture fetches.
    for (int i = 1; i <= 45; i += 2) {
        float position = float(i);
        if (position > radius)
            break;
        float second = position + 1.0 <= radius ? first * ratio : 0.0;
        float weight = first + second;
        if (weight < 0.000001)
            break;
        vec2 offset = params.texelStep * (position + second / weight);
        sum += (texture(source, uv - offset) + texture(source, uv + offset)) * weight;
        totalWeight += 2.0 * weight;
        first *= ratio * ratio * ratioStep;
        ratio *= ratioStep * ratioStep;
    }

    float opacity = mix(1.0, 1.0 - smoothstep(0.0, 1.0, uv.y), params.feather);
    fragColor = sum * (params.qt_Opacity * opacity / totalWeight);
}
