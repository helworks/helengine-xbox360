// Compile in the isolated build with and without the private scheduler changes.
#include <atomic>
#include <cassert>
#include <thread>
#include "emucap_xenia_scheduler.h"

using emucap_xenia::Scheduler;

int main() {
  Scheduler s(17);
  s.Register(4, 0, 8, true);
  s.Enter(4);
  s.Poll();
#ifdef CHECK_CREDITS
  assert(s.PendingBudgetForTest() == 15);
#endif
  s.Poll();
  assert(s.Now() == 2);
  std::vector<uint64_t> arrivals;
  auto event = s.Schedule(7, 5, [&] { arrivals.push_back(s.Now()); }, {123});
  for (unsigned i = 0; i < 48; ++i) s.Poll();
  assert(s.Now() == 50);
  assert(arrivals == std::vector<uint64_t>({7,12,17,22,27,32,37,42,47}));
  s.Poll();
  s.Poll();
  s.Poll();
  s.Poll();
  std::thread publisher([&] {
    assert(s.Now() == 54);
    s.Poll();  // foreign, no token
    auto id = s.ReservePublication(Scheduler::Forever, {42});
    s.Publish(id, [&] { arrivals.push_back(s.Now()); });
  });
  publisher.join();
  s.Poll();
  assert(arrivals.back() == 55);
  s.EnterHostCritical();
  for (int i = 0; i < 3; ++i) s.Poll();
  assert(arrivals.back() == 55);
  s.LeaveHostCritical();
  assert(arrivals.back() == 58);
  for (unsigned i = 0; i < 4096; ++i) {
    if (i % 123 == 0) s.Poll(3);
    else s.Poll();
    if (!(i % 57)) for (auto w : s.SemanticWords()) std::printf("%llu ", (unsigned long long)w);
  }
  for (auto w : s.SemanticWords()) std::printf("%llu ", (unsigned long long)w);
  for (auto w : arrivals) std::printf("%llu ", (unsigned long long)w);
  s.Cancel(event);
  s.Leave(4);
}
