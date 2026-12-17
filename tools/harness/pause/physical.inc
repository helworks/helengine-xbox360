// One immutable export per explicit request. No file is opened for write on
// ordinary register reads. The guest is already frozen at a swap boundary.
static void export_physical(emucap_producer::CpuState& cpu) {
  static std::mutex mutex;
  static uint64_t serial = 1;
  std::lock_guard<std::mutex> guard(mutex);
  const auto prefix = "/trial/samples/" + std::to_string(serial);
  if (access((prefix + ".request").c_str(), F_OK) != 0) return;
  auto* emu = emulator();
  if (!emu || !emu->memory()) return;
  auto* file = std::fopen((prefix + ".bin").c_str(), "wbx");
  if (!file) return;
  const auto frame = current_frame();
  emucap_xenia_replay::Digest digest;
  std::string error;
  const bool ok = digest.memory(emu->memory()->TranslatePhysical(0), kPhysicalSize, error, file);
  if (std::fclose(file) != 0 || !ok || frame != current_frame()) return;
  cpu.registers.emplace_back("cpu.export.serial", serial++);
  cpu.registers.emplace_back("cpu.export.frame", frame);
  cpu.registers.emplace_back("cpu.export.bytes", kPhysicalSize);
  cpu.registers.emplace_back("cpu.export.digest", digest.value);
}
