#include "m172-search.hpp"
#include <cassert>
#include <iostream>
#include <limits>
using namespace m172;
int main(){
    int calls=0; auto quadratic=[&](Coordinates x){++calls;double v=0;for(auto a:x)v+=(a-1)*(a-1);return v;};
    Coordinates zero{};auto s=step(zero,4.,quadratic);assert(s.accepted&&s.candidateCE==1.&&calls==9);assert((s.next==Coordinates{.5f,.5f,.5f,.5f}));std::cout<<"PASS quadratic descent and nine calls\n";
    auto t=step(s.next,s.candidateCE,quadratic);assert(t.accepted&&t.candidateCE==0.&&calls==18);std::cout<<"PASS two rounds eighteen train panels\n";
    auto flat=step(zero,1.,[](Coordinates){return 1.;});assert(!flat.accepted&&flat.next==zero);std::cout<<"PASS flat loss no update\n";
    int n=0;auto reject=step(zero,1.,[&](Coordinates){return ++n==9?2.:double(n%2);});assert(!reject.accepted&&n==9);std::cout<<"PASS worse candidate rejected\n";
    auto bound=step(Coordinates{4.f,4.f,4.f,4.f},-16.,[](Coordinates x){double z=0;for(auto a:x)z-=a;return z;});assert((bound.next==Coordinates{4.f,4.f,4.f,4.f}));assert(!bound.accepted);std::cout<<"PASS committed coordinate bound\n";
    auto bad=[](Coordinates){return std::numeric_limits<double>::quiet_NaN();};bool caught=false;try{step(zero,1.,bad);}catch(const std::runtime_error&){caught=true;}assert(caught);std::cout<<"PASS nonfinite probe rejected\n";
    n=0;caught=false;try{step(zero,1.,[&](Coordinates){return ++n==9?std::numeric_limits<double>::infinity():1.;});}catch(const std::runtime_error&){caught=true;}assert(caught);std::cout<<"PASS nonfinite candidate rejected\n";
    caught=false;try{step(Coordinates{5.f,0,0,0},1.,quadratic);}catch(const std::runtime_error&){caught=true;}assert(caught);std::cout<<"PASS invalid committed input rejected\n";
}
