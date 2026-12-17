// hel_core_draw+8 loads 0x842a into r31's high word. Observe the
// signed result before the next instruction uses it to form &g_frames-24.
struct DrawObserver {
  std::mutex mutex;
  std::atomic<bool> invalid{false};
  const void* pending = nullptr;
  uint64_t frame = 0, thread = 0, hits = 0, result = 0;
  uint32_t first = 0, second = 0;

  void observe(const void* context, uint64_t pc, uint32_t word, uint64_t f,
               uint64_t tid, uint64_t r31) {
    std::unique_lock<std::mutex> guard(mutex, std::try_to_lock);
    if (!guard || !context || !tid || invalid.load()) {
      invalid.store(true);
      return;
    }
    if (pc == 0x8201b2fc && word == 0x3fe0842a && !pending) {
      pending = context;
      frame = f;
      thread = tid;
      first = word;
    } else if (pc == 0x8201b300 && word == 0x3bff33c4 && pending == context &&
               frame == f && thread == tid && r31 == 0xffffffff842a0000ULL) {
      ++hits;
      second = word;
      result = r31;
      pending = nullptr;
    } else {
      invalid.store(true);
    }
  }

  void publish(emucap_producer::CpuState& state) {
    std::unique_lock<std::mutex> guard(mutex, std::try_to_lock);
    if (!guard) return;
    auto put = [&](const char* name, uint64_t value) {
      state.registers.emplace_back(std::string("cpu.draw.") + name, value);
    };
    put("valid", !invalid.load() && !pending);
    put("pc", hits ? 0x8201b2fc : 0);
    put("word", first);
    put("next", hits ? 0x8201b300 : 0);
    put("successor", second);
    put("result", result);
    put("frame", frame);
    put("thread", thread);
    put("hits", hits);
  }
};
DrawObserver draw_observer;
