// Private deterministic Xenia. One synchronous PM4 command processor per run.
// No command payload, addresses, indices, guest memory or pixels are stored.
struct HelworksPm4 {
  FILE* stream = std::fopen("/trial/pm4.tsv", "wx");
  unsigned swap = 0;
  unsigned packets = 0;
  unsigned long long words = 0;
  unsigned draws = 0;
  unsigned long long indices = 0;
  unsigned errors = 0;
  unsigned histogram[128] = {};

  void draw(unsigned primitive, unsigned n, bool indexed, bool accepted) {
    if (!stream || swap >= 361) return;
    ++draws;
    indices += n;
    errors += !accepted;
    std::fprintf(stream, "D\t%u\t%u\t%u\t%u\t%u\t%u\n",
                 swap + 1, draws, primitive, n, unsigned(indexed), unsigned(accepted));
  }

  void packet(unsigned opcode, unsigned count, bool ok) {
    if (!stream || swap >= 361) return;
    ++packets;
    ++histogram[opcode];
    words += count + 1;
    errors += !ok;
    if (opcode != 0x64) return;
    ++swap;
    std::fprintf(stream, "S\t%u\t%u\t%llu\t%u\t%llu\t%u",
                 swap, packets, words, draws, indices, errors);
    for (unsigned i = 0; i < 128; ++i) {
      if (histogram[i]) std::fprintf(stream, "\t%u=%u", i, histogram[i]);
      histogram[i] = 0;
    }
    std::fputc('\n', stream);
    std::fflush(stream);
    packets = draws = errors = 0;
    words = indices = 0;
  }
};
static HelworksPm4& helworks_pm4() {
  static HelworksPm4 data;
  return data;
}
