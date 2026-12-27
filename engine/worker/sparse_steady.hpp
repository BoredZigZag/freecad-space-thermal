// SPDX-License-Identifier: MIT OR Apache-2.0
#pragma once
#include "fcst/thermal_steady.hpp"
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <numeric>

// Fixed width SI records. Check the header before allocation. No paths or
// external references cross this boundary, including for large networks.
namespace fcst::bulk {
struct Header { std::array<char,8> magic; std::uint32_t nodes, links; };
struct Node { std::array<double,3> position; double power, sink, reservoir; };
struct Link { std::uint32_t a,b; double conductance; };
static_assert(std::endian::native == std::endian::little && sizeof(Header)==16 &&
              sizeof(Node)==48 && sizeof(Link)==16);

template<class T> bool read(T* data, std::size_t count) {
  return static_cast<bool>(std::cin.read(reinterpret_cast<char*>(data),
                                        static_cast<std::streamsize>(count*sizeof(T))));
}

inline int solve() try {
  using namespace thermal;
  Header h{};
  if (!read(&h,1) || std::string_view(h.magic.data(),8)!="FCSTNET1" ||
      h.nodes==0 || h.nodes>100000 || h.links>1000000) return 1;
  std::vector<Node> nodes(h.nodes);
  std::vector<Link> links(h.links);
  if (!read(nodes.data(),nodes.size()) || (!links.empty() && !read(links.data(),links.size())) ||
      std::cin.peek()!=std::char_traits<char>::eof() || std::cin.bad()) return 1;

  std::vector<Entry> entries;
  entries.reserve(h.nodes+2*h.links);
  std::vector<double> rhs(h.nodes);
  std::vector<std::size_t> parent(h.nodes);
  std::iota(parent.begin(),parent.end(),0);
  auto root=[&](std::size_t i) {
    while (parent[i]!=i) { parent[i]=parent[parent[i]]; i=parent[i]; }
    return i;
  };
  for (std::size_t i=0;i<nodes.size();++i) {
    const auto& node=nodes[i];
    for (double v:node.position) if (!std::isfinite(v)) return 1;
    if (!std::isfinite(node.power) || !std::isfinite(node.sink) || node.sink<0 ||
        !std::isfinite(node.reservoir) || node.reservoir<0) return 1;
    rhs[i]=node.power+node.sink*node.reservoir;
    if (!std::isfinite(rhs[i])) return 1;
    entries.push_back({i,i});
  }
  for (std::size_t i=0;i<links.size();++i) {
    const auto& edge=links[i];
    if (edge.a>=edge.b || edge.b>=h.nodes || !std::isfinite(edge.conductance) || edge.conductance<=0 ||
        (i && (edge.a<links[i-1].a || (edge.a==links[i-1].a && edge.b<=links[i-1].b)))) return 1;
    parent[root(edge.b)]=root(edge.a);
    entries.push_back({edge.a,edge.b});
    entries.push_back({edge.b,edge.a});
  }
  // Reject floating components even if roundoff leaves a nonzero last pivot.
  std::vector<bool> anchored(h.nodes,false);
  for (std::size_t i=0;i<nodes.size();++i) if (nodes[i].sink>0) anchored[root(i)]=true;
  for (std::size_t i=0;i<nodes.size();++i) if (!anchored[root(i)]) return 1;

  SparseMatrix matrix(std::make_shared<Sparsity>(h.nodes,std::move(entries)));
  for (std::size_t i=0;i<nodes.size();++i) matrix.add({i,i},nodes[i].sink);
  for (const auto& [a,b,g]:links) {
    matrix.add({a,a},g); matrix.add({b,b},g);
    matrix.add({a,b},-g); matrix.add({b,a},-g);
  }
  SparseLuSettings settings;
  settings.maximum_nonzeros=4'000'000;
  const auto result=solve_linear(SparseLuBackend(settings),matrix,rhs);
  if (result.status!=SolveStatus::converged || result.solution.size()!=nodes.size()) return 1;
  for (double t:result.solution) if (!std::isfinite(t) || t<0) return 1;
  std::cout.write("FCSTSOL1",8);
  std::cout.write(reinterpret_cast<const char*>(result.solution.data()),
                  static_cast<std::streamsize>(nodes.size()*sizeof(double)));
  return std::cout ? 0 : 1;
} catch (...) { return 1; }
} // namespace fcst::bulk
