// Fast square roots of terrarium-poly-octave (util/FastSqrt.h), Copyright (c) 2024 Steven Schulteis, MIT License (see
// LICENSE of the project, plugins/external/terrarium-poly-octave).
//
// Changed for the LV2 port, because the compilers of the MOD units have no C++20 std::bit_cast: the bits are copied with
// memcpy, so the functions are no longer constexpr. The numbers are the same.
#pragma once

#include <cstdint>
#include <cstring>
#include <limits>

// https://en.wikipedia.org/wiki/Fast_inverse_square_root
static inline float fastInvSqrt(float x) noexcept
{
    static_assert(std::numeric_limits<float>::is_iec559, "IEEE 754 floats are needed");
    std::uint32_t bits;
    std::memcpy(&bits, &x, sizeof(bits));
    bits = 0x5F1FFFF9 - (bits >> 1);
    float y;
    std::memcpy(&y, &bits, sizeof(y));
    return y * (0.703952253f * (2.38924456f - (x * y * y)));
}

static inline float fastSqrt(float x)
{
    return fastInvSqrt(x) * x;
}
