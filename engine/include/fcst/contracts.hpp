// SPDX-License-Identifier: MIT OR Apache-2.0
#pragma once
#include <cstddef>
#include <iosfwd>
#include <string>
#include <string_view>
#include "fcst/contract_types.hpp"
namespace fcst {
inline constexpr std::size_t message_json_bytes = 1u << 20;
inline constexpr std::size_t model_json_bytes = 1u << 30;
// Bounded JSON input, safe diagnostic output. No Python or solver dependency.
std::string inspect_contract(std::string_view kind, std::string_view input);
std::string inspect_model_stream(std::string_view operation, std::istream& input);
int run_worker(const std::string& root, const std::string& job_id);
}
