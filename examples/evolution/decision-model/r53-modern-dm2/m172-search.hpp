#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
namespace m172 {
using Coordinates = std::array<float,4>;
struct Step { Coordinates next{}, gradient{}; std::array<double,4> plus{}, minus{}; double candidateCE{}; bool accepted{}; };
template<class Loss> Step step(const Coordinates& current, double best, Loss&& loss) {
    if (!std::isfinite(best)) throw std::runtime_error("NONFINITE_BASE");
    Step s; s.next=current;
    for (int i=0;i<4;i++) {
        if (!std::isfinite(current[i]) || std::abs(current[i])>4.f) throw std::runtime_error("COORDINATE_BOUND");
        auto a=current,b=current; a[i]+=1.f; b[i]-=1.f;
        s.plus[i]=loss(a); s.minus[i]=loss(b);
        if (!std::isfinite(s.plus[i]) || !std::isfinite(s.minus[i])) throw std::runtime_error("NONFINITE_PROBE");
        s.gradient[i]=float((s.plus[i]-s.minus[i])/2.);
        if (!std::isfinite(s.gradient[i])) throw std::runtime_error("NONFINITE_GRADIENT");
        s.next[i]=std::clamp(current[i]-(s.gradient[i]>0?.5f:s.gradient[i]<0?-.5f:0.f),-4.f,4.f);
    }
    s.candidateCE=loss(s.next);
    if (!std::isfinite(s.candidateCE)) throw std::runtime_error("NONFINITE_CANDIDATE");
    s.accepted=s.candidateCE<best;
    return s;
}
}
