// SPDX-License-Identifier: MIT OR Apache-2.0
#include "fcst/thermal_steady.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <numeric>

int main() {
  using namespace fcst::thermal;
  using Clock=std::chrono::steady_clock;
  constexpr std::size_t nodes=100000, neighbors=10, links=nodes*neighbors;
  std::vector<Entry> conductors;
  conductors.reserve(links);
  for (std::size_t a=0;a<nodes;++a)
    for (std::size_t d=1;d<=neighbors && a+d<nodes;++d) conductors.push_back({a,a+d});
  // The missing 55 links at the right boundary are added inside the first
  // 21 nodes. This keeps the matrix banded and the graph connected.
  for (std::size_t a=0;a<neighbors;++a)
    for (std::size_t b=a+neighbors+1;b<=2*neighbors;++b) conductors.push_back({a,b});
  if (conductors.size()!=links) return 1;
  std::vector<Entry> entries;
  entries.reserve(nodes+2*links);
  for (std::size_t a=0;a<nodes;++a) entries.push_back({a,a});
  for (const auto& [a,b]:conductors) {
    entries.push_back({a,b});
    entries.push_back({b,a});
  }
  SparseMatrix matrix(std::make_shared<Sparsity>(nodes,std::move(entries)));
  std::vector<double> rhs(nodes), expected(nodes);
  for (std::size_t a=0;a<nodes;++a) expected[a]=300+static_cast<double>(a%17);
  // Each node has a unit conductance to a prescribed reservoir. The links
  // are reciprocal and the manufactured temperatures give an exact RHS.
  for (std::size_t a=0;a<nodes;++a) {
    matrix.add({a,a},1);
    rhs[a]=expected[a];
  }
  for (const auto& [a,b]:conductors) {
    matrix.add({a,a},1);
    matrix.add({b,b},1);
    matrix.add({a,b},-1);
    matrix.add({b,a},-1);
    const auto flow=expected[a]-expected[b];
    rhs[a]+=flow;
    rhs[b]-=flow;
  }
  if (matrix.sparsity()->nonzeros()!=nodes+2*links) return 1;
  const auto start=Clock::now();
  SparseLuSettings settings;
  settings.maximum_nonzeros=4'000'000;
  auto result=solve_linear(SparseLuBackend(settings),matrix,rhs);
  const auto end=Clock::now();
  if (result.status!=SolveStatus::converged || result.solution.size()!=nodes) return 1;
  double error=0;
  for (std::size_t a=0;a<nodes;++a) {
    if (!std::isfinite(result.solution[a])) return 1;
    error=std::max(error,std::abs(result.solution[a]-expected[a]));
  }
  if (error>1e-8) return 1;
  std::cout<<std::setprecision(17)<<"{\"nodes\":"<<nodes<<",\"links\":"<<links
           <<",\"nonzeros\":"<<matrix.sparsity()->nonzeros()
           <<",\"maximum_error_K\":"<<error<<",\"solve_seconds\":"
           <<std::chrono::duration<double>(end-start).count()<<"}\n";
}
