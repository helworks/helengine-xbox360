// Capture operands, integer arguments and HUD setter strings from PresentCode.
// All guest values are observed before dispatch of their corresponding instruction.
struct CodeObserver {
  std::mutex lock;
  std::atomic<bool> invalid{false};
  const void* context = nullptr;
  uint64_t frame = 0, thread = 0, hits = 0;
  unsigned at = 0;
  uint32_t li = 0, shift = 0, gain = 0, tick = 0, product = 0, result = 0;
  std::string label, value;

  void observe(const void* raw, const uint8_t* mem, uint32_t pc, uint32_t word,
               uint64_t f, uint64_t tid, uint32_t arg, uint32_t r21, uint32_t r28) {
    std::unique_lock<std::mutex> guard(lock, std::try_to_lock);
    constexpr uint32_t sites[] = {0x8201e758, 0x8201e78c, 0x8201e950, 0x8201e9d4,
                                  0x8201e9e8, 0x8201ea38, 0x8201ea58};
    if (!guard || invalid.load() || pc != sites[at] ||
        (at && (context != raw || frame != f || thread != tid))) {
      invalid.store(true);
      return;
    }
    auto read = [&](uint32_t p) {
      return (uint32_t(mem[p]) << 24) | (uint32_t(mem[p+1]) << 16) |
             (uint32_t(mem[p+2]) << 8) | uint32_t(mem[p+3]);
    };
    auto text = [&]() -> std::string {
      if (arg < 65536 || arg > 0xfffffff0 || arg % 4) return {};
      const auto p = read(arg), n = read(arg+4);
      if (p < 65536 || p > 0xffffffc0 || !n || n > 48) return {};
      return std::string(reinterpret_cast<const char*>(mem+p), n);
    };
    switch (at) {
      case 0: context = raw; frame = f; thread = tid; li = word; break;
      case 1: gain = arg; break;
      case 2: label = text(); break;
      case 3: shift = word; tick = r21; break;
      case 4: product = r28; break;
      case 5: result = arg; break;
      case 6: value = text(); ++hits; break;
    }
    at = (at+1) % 7;
  }

  void publish(emucap_producer::CpuState& state) {
    std::unique_lock<std::mutex> guard(lock, std::try_to_lock);
    if (!guard) return;
    auto put = [&](const std::string& key, uint64_t v) {
      state.registers.emplace_back("cpu.code."+key, v);
    };
    auto packed = [&](const std::string& key, const std::string& s) {
      put(key, s.size());
      for (size_t i = 0; i < s.size(); i += 8) {
        uint64_t part = 0;
        for (size_t j = i; j < s.size() && j < i+8; ++j)
          part |= uint64_t(uint8_t(s[j])) << (8*(j-i));
        put(key+"."+std::to_string(i), part);
      }
    };
    put("valid", !invalid.load() && !at);
    put("frame", frame); put("thread", thread); put("hits", hits);
    put("li", li); put("shift", shift); put("gain", gain); put("tick", tick);
    put("product", product); put("result", result);
    packed("label", label); packed("value", value);
  }
};
CodeObserver code_observer;
