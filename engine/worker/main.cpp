// SPDX-License-Identifier: MIT OR Apache-2.0
#include "fcst/build_info.hpp"
#include "fcst/diagnostic.hpp"
#include "fcst/contracts.hpp"
#include "fcst/thermal.hpp"
#include "fcst/thermal_steady.hpp"
#include "fcst/thermal_transient.hpp"
#include "fcst/radiation.hpp"
#include "fcst/environment.hpp"
#include "fcst/spatial.hpp"
#include "fcst/fluid.hpp"
#include "offline_probe.hpp"
#include "sparse_steady.hpp"
#include <algorithm>
#include <array>
#include <iostream>
#include <string>
#include <string_view>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
int main(int argc, char* argv[]) {
  if (argc==4 && std::string_view(argv[1])=="--offline-probe") return offline_probe(argv[2],argv[3]);
  if (argc==2 && std::string_view(argv[1])=="--runtime-dependencies") return runtime_dependencies();
  if (argc == 4 && std::string_view(argv[1]) == "--worker") {
#ifdef _WIN32
    if (_setmode(_fileno(stdin), _O_BINARY) == -1 || _setmode(_fileno(stdout), _O_BINARY) == -1) return 2;
#endif
    return fcst::run_worker(argv[2], argv[3]);
  }
  const std::string_view operation=argc>=2?argv[1]:"";
  if (argc==2 && operation=="--thermal-sparse-steady") {
#ifdef _WIN32
    if (_setmode(_fileno(stdin), _O_BINARY)==-1 || _setmode(_fileno(stdout), _O_BINARY)==-1) return 2;
#endif
    return fcst::bulk::solve();
  }
  if ((argc == 3 && operation == "--contract") ||
      (argc == 2 && (operation == "--environment-transient" || operation == "--spatial-evaluate" ||
       operation == "--radiation-evaluate" || operation == "--radiation-steady" || operation == "--radiation-beam" ||
       operation == "--fluid-duct" || operation == "--fluid-heated-stream" || operation == "--fluid-vessel" ||
       operation == "--fluid-vessel-network" ||
       operation == "--heat-pipe-capillary" || operation == "--heat-pipe-grooved" || operation == "--heat-pipe-transient" ||
       operation == "--thermal-prepare" || operation == "--thermal-steady" || operation == "--thermal-transient"))) {
#ifdef _WIN32
    if (_setmode(_fileno(stdin), _O_BINARY) == -1) return 2;
#endif
    if (argc == 2 || std::string_view(argv[2]) == "model") {
      auto result=fcst::inspect_model_stream(operation,std::cin);
      if (result.size()>fcst::model_json_bytes) {
        std::cout << R"({"status":"failed","code":"output_limit"})" << '\n';
        return 1;
      }
      std::cout << result << '\n';
      return result.find("\"status\":\"passed\"")!=std::string::npos ? 0 : 1;
    }
    const auto limit = fcst::message_json_bytes;
    // Keep one byte beyond the limit so a valid prefix can never pass as a complete input.
    std::string input;
    std::array<char, 16384> block{};
    while (input.size() <= limit && std::cin) {
      const auto count = (std::min)(block.size(), limit + 1 - input.size());
      std::cin.read(block.data(), static_cast<std::streamsize>(count));
      input.append(block.data(), static_cast<std::size_t>(std::cin.gcount()));
    }
    if (std::cin.bad() || input.size() > limit) {
      std::cout << R"({"status":"failed","code":"invalid_json"})" << '\n';
      return 1;
    }
    auto result = fcst::inspect_contract(argv[2], input);
    std::cout << result << '\n';
    return result.find("\"status\":\"passed\"") != std::string::npos ? 0 : 1;
  }
  if (argc == 2 && std::string_view(argv[1]) == "--build-info") {
    std::cout << "{\"engine\":\"fcst_native\",\"version\":\"" << FCST_VERSION
              << "\",\"compiler\":\"" << FCST_COMPILER
              << "\",\"compiler_version\":\"" << FCST_COMPILER_VERSION
              << "\",\"source_revision\":\"" << FCST_SOURCE_REVISION
              << "\",\"cxx_standard\":20,\"solver_available\":false,\"steady_available\":true,\"transient_available\":true,\"protocol_version\":1}\n";
    return 0;
  }
  if (argc==2 && std::string_view(argv[1])=="--thermal-capabilities") {
    std::cout<<fcst::thermal::inspect_thermal_capabilities()<<'\n';return 0;
  }
  if (argc == 2 && std::string_view(argv[1]) == "--self-test") {
    return fcst::code_name(fcst::DiagnosticCode::invalid_argument) == "invalid_argument" ? 0 : 1;
  }
  // Never echo untrusted arguments or claim an unimplemented solve succeeded.
  std::cerr << "{\"code\":\"not_implemented\",\"message\":\"Requested solve operation is not implemented\"}\n";
  return 2;
}
