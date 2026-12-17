  // A single owner may retire instructions up to (excluding) the next
  // deadline or quantum. Every lock acquisition, including after a wait,
  // revokes that permission and accounts for exactly the executed prefix.
  // The high word identifies the owner. A CAS races safely with revocation.
  mutable std::atomic<uint64_t> budget_{0};
  mutable uint32_t granted_ = 0;

  void FlushBudget() const {
    if (!granted_) return;
    const uint64_t saved = budget_.exchange(0);
    const uint32_t used = granted_ - uint32_t(saved);
    actors_.at(uint32_t(saved >> 32)).remaining -= used;
    now_ += used;
    granted_ = 0;
  }
  void GrantBudget(Actor& actor, uint64_t deadline) {
    if (actor.remaining <= 1 || deadline <= now_ || deadline - now_ <= 1) return;
    const uint64_t safe = std::min(actor.remaining, deadline - now_) - 1;
    granted_ = uint32_t(std::min<uint64_t>(safe, UINT32_MAX));
    budget_.store((uint64_t(current_) << 32) | granted_);
  }
  struct SchedulerMutex {
    const Scheduler* scheduler;
    std::mutex inner;
    explicit SchedulerMutex(const Scheduler* s) : scheduler(s) {}
    void lock() { inner.lock(); scheduler->FlushBudget(); }
    void unlock() { inner.unlock(); }
  };
  mutable SchedulerMutex mu_{this};
  std::condition_variable_any cv_;
