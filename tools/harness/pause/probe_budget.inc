// Clang on Linux x86-64. The thunk saves flags, RAX, RDI and R11.
// This integer-only leaf must not construct the scheduler, take a lock or
// dispatch guest callbacks. All other work goes through the original thunk.
__attribute__((noinline, preserve_all))
static bool TryInstructionBudget(emucap_xenia::Scheduler* scheduler) noexcept {
  return scheduler->TryInstruction();
}
