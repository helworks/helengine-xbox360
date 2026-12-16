// Offline exercising the exact C++ header from the patch. No emulator required.
#include "xenia/kernel/helworks_io.h"
#include <cassert>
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
  Schedule first;
  assert(first.reserve(cfg, dvd, false, "a", 1, 1, t) == t + Us(40002));
  cfg.dvd_bps = 4000000000u;
  cfg.dvd_read = 16;
  Schedule wide;
  assert(wide.reserve(cfg, dvd, false, "a", 0, UINT32_MAX, t) == t + Us(67109));
}

int main(int argc, char**) {
  test_deadlines();
  if (!model().valid()) return 2;
  if (argc > 1) {
    const auto start = Clock::now();
    model().finish(model().begin(), "\\Device\\Cdrom0", false, "a", 1, 10000);
    model().finish(model().begin(), "\\Device\\Harddisk0\\Partition1", false,
                   "b", 0, 10000);
    model().finish(model().begin(), "\\Device\\Content\\1\\", true, "c", 0, 10000);
    model().finish(model().begin(), "\\Device\\Cdrom0", false, "a", 0, 0);
    const auto elapsed = std::chrono::duration_cast<Us>(Clock::now() - start);
    std::printf("%lld\n", static_cast<long long>(elapsed.count()));
  }
}
