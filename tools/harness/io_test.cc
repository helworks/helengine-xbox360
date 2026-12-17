// Offline exercising the exact C++ header from the patch. No emulator required.
#include "xenia/kernel/helworks_io.h"
#include <cassert>
#include <filesystem>
#include <fstream>
#include <limits>

using namespace helworks_io;

void test_deadlines() {
  constexpr auto dvd = Medium::dvd;
  constexpr auto hdd = Medium::hdd;
  assert(classify("\\Device\\Cdrom0") == dvd);
  assert(classify("\\Device\\Cdrom0\\") == dvd);
  assert(classify("\\Device\\Harddisk0\\Partition1") == hdd);
  assert(classify("\\Device\\Content\\16\\") == hdd);
  for (auto ignored : {"\\Device\\Cdrom01", "\\Device\\Harddisk0",
                       "\\Device\\Harddisk0\\Partition11", "\\Device\\Content\\",
                       "\\Device\\Content\\1\\x", "\\Device\\Package_0", "GAME:"}) {
    assert(classify(ignored) == Medium::other);
  }

  Config cfg;
  cfg.dvd_bps = cfg.read_bps = cfg.write_bps = 1000000;
  cfg.seek_us = 80001;
  cfg.dvd_read = 4;
  cfg.dvd_seek = 2;
  cfg.hdd_read = 8;
  cfg.hdd_write = 16;
  Schedule q;
  Time t{};
  assert(q.reserve(cfg, dvd, false, "a", 2, 100, t) == t);
  assert(!q.positioned);
  cfg.paced = true;
  assert(q.reserve(cfg, Medium::other, false, "a", 100, 4, t) == t);
  assert(q.reserve(cfg, dvd, true, "a", 1, 100, t) == t);
  assert(q.reserve(cfg, dvd, false, "a", 1, 0, t) == t);
  assert(q.reserve(cfg, dvd, false, "a", 0, 400, t) == t + Us(100));
  assert(q.reserve(cfg, dvd, false, "a", 400, 401, t) == t + Us(201));
  assert(q.seeks == 0);
  assert(q.reserve(cfg, dvd, false, "a", 0, 4, t) == t + Us(40203));
  assert(q.reserve(cfg, dvd, false, "b", 4, 4, t) == t + Us(80205));
  assert(q.seeks == 2 && q.dvd_bytes == 809);
  assert(q.reserve(cfg, hdd, false, "h", 20, 800, t) == t + Us(100));
  assert(q.reserve(cfg, hdd, true, "h", 240, 800, t) == t + Us(150));
  assert(q.reserve(cfg, hdd, false, "h", 0, 1, t + Us(900)) == t + Us(901));
  assert(q.read_bytes == 801 && q.write_bytes == 800);
  cfg.hdd_seek_us = 12001;
  cfg.hdd_seek = 4;
  assert(q.reserve(cfg, hdd, true, "h", 1, 16, t) == t + Us(902));
  assert(q.reserve(cfg, hdd, true, "h", 0, 16, t) == t + Us(3904));
  assert(q.reserve(cfg, hdd, false, "g", 16, 8, t) == t + Us(6906));
  assert(q.hdd_seeks == 5);
  assert(q.reserve(cfg, dvd, false, "b", 8, 4, t) == t + Us(80206));
  cfg.dvd_mib = 8192;
  cfg.hdd_mib = 131072;
  const Volume host{9000, 8000};
  assert(cfg.volume(dvd, 4, 512, host) == (Volume{4194304, 0}));
  assert(cfg.volume(hdd, 8, 512, host) == (Volume{33554432, 8000}));
  assert(cfg.volume(hdd, 8, 512, {UINT64_MAX, UINT64_MAX}) ==
         (Volume{33554432, 33554432}));
  assert(cfg.volume(hdd, 0, 512, host) == host);
  assert(cfg.volume(Medium::other, 8, 512, host) == host);
  Config bypass = cfg;
  bypass.paced = false;
  assert(bypass.volume(dvd, 4, 512, host) == host);
  cfg.hdd_mib = 0;
  assert(cfg.volume(hdd, 8, 512, host) == host);
  Schedule first;
  assert(first.reserve(cfg, dvd, false, "a", 1, 1, t) == t + Us(40002));
  cfg.dvd_bps = 4000000000u;
  cfg.dvd_read = 16;
  Schedule wide;
  assert(wide.reserve(cfg, dvd, false, "a", 0, UINT32_MAX, t) == t + Us(67109));
}

int main(int argc, char** argv) {
  test_deadlines();
  if (!model().valid()) return 2;
  if (argc > 1) {
    namespace fs = std::filesystem;
    const auto work = fs::canonical(fs::path(argv[1]));
    const auto lease = work.parent_path().parent_path();
    if (!fs::path(argv[1]).is_absolute() || work != fs::current_path() ||
        lease.parent_path() != fs::path("C:/sweet-temp") ||
        !lease.filename().string().starts_with("agent-") ||
        !work.parent_path().filename().string().starts_with("io-check-") ||
        !work.filename().string().starts_with("sample-")) return 3;
    const auto source_path = work / "fixture.bin";
    const auto target_path = work / "target.bin";
    if (!fs::is_directory(work) || fs::exists(source_path) || fs::exists(target_path)) return 3;
    // The fixture lives in the private test directory. These are host file
    // operations on the same timing path as XFile, outside the emulated CPU.
    std::string payload(10001, 'h');
    payload[0] = 'x';
    {
      std::ofstream fixture(source_path, std::ios::binary);
      fixture.write(payload.data(), payload.size());
      assert(fixture.good());
    }
    std::ifstream dvd(source_path, std::ios::binary), hdd(source_path, std::ios::binary);
    std::ofstream target(target_path, std::ios::binary);
    std::string a(10000, 0), b(10000, 0);
    const auto start = Clock::now();
    auto call = model().begin();
    dvd.seekg(1).read(a.data(), a.size());
    assert(dvd.good());
    model().finish(call, "\\Device\\Cdrom0", false, "a", 1, dvd.gcount());
    call = model().begin();
    hdd.read(b.data(), b.size());
    assert(hdd.good());
    model().finish(call, "\\Device\\Harddisk0\\Partition1", false, "b", 0, hdd.gcount());
    call = model().begin();
    target.write(b.data(), b.size()).flush();
    assert(target.good());
    model().finish(call, "\\Device\\Content\\1\\", true, "c", 0, b.size());
    model().finish(model().begin(), "\\Device\\Cdrom0", false, "a", 0, 0);
    const auto elapsed = std::chrono::duration_cast<Us>(Clock::now() - start);
    target.close();
    std::ifstream check(target_path, std::ios::binary);
    std::string saved(10000, 0);
    check.read(saved.data(), saved.size());
    assert(a == payload.substr(1) && b == payload.substr(0, 10000) && saved == b);
    std::printf("%lld\n", static_cast<long long>(elapsed.count()));
  }
}
