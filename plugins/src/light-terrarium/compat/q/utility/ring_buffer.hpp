// Copyright 2021-2026 Paulo Mateus
// SPDX-License-Identifier: Apache-2.0
//
// Part of the LV2 port of terrarium-poly-octave: what util/Multirate.h uses of cycfi::q::ring_buffer (the Q library,
// MIT, needs C++20), with the same behaviour: push() adds the latest element and [0] is the latest one.
#pragma once
#include <cstddef>
#include <vector>

namespace cycfi {
namespace q {
template <class T>
class ring_buffer {
public:
    explicit ring_buffer(std::size_t size)
    {
        std::size_t power = 1;
        while (power < size)
            power *= 2;
        _data.assign(power, T());
        _mask = power - 1;
    }
    void push(T value)
    {
        _pos = (_pos - 1) & _mask;
        _data[_pos] = value;
    }
    const T &operator[](std::size_t index) const { return _data[(_pos + index) & _mask]; }

private:
    std::vector<T> _data;
    std::size_t _mask = 0;
    std::size_t _pos = 0;
};
}
}
