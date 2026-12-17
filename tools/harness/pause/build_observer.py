"""Add two exact PowerPC observation points and an explicit RAM export to the sealed JIT build."""
from pathlib import Path
import os

import private
from observer import instrument

HERE = Path(__file__).resolve().parent
ORIGINAL = instrument.render
replace = instrument.replace


def render(sequence, application):
    staged = ORIGINAL(sequence, application)
    seq = replace(staged[instrument.SEQ], "pc == 0x82032858 || pc == 0x8203285c",
                  "pc == 0x82032858 || pc == 0x8203285c || pc == 0x8201b2fc || pc == 0x8201b300")
    app = staged[instrument.APP]
    app = replace(app, "CubeObserver cube_observer;",
                  "CubeObserver cube_observer;\n" + (HERE / "draw.inc").read_text())
    app = replace(app, "class XeniaBackend : public emucap_producer::Backend {",
                  (HERE / "physical.inc").read_text() + "\nclass XeniaBackend : public emucap_producer::Backend {")
    app = replace(app, "pc != 0x82032858 && pc != 0x8203285c",
                  "pc != 0x82032858 && pc != 0x8203285c && pc != 0x8201b2fc && pc != 0x8201b300")
    app = replace(app, "  cube_observer.record(ctx,", """
  if (pc == 0x8201b2fc || pc == 0x8201b300) {
    draw_observer.observe(ctx, pc, word, current_frame(), thread->thread_id(), ctx->r[31]);
    return 0;
  }
  cube_observer.record(ctx,""")
    app = replace(app, instrument.PUBLISH, instrument.PUBLISH.replace("cube_observer.publish",
                  "draw_observer.publish(s);\n                  export_physical(s);\n                  cube_observer.publish"))
    return {instrument.SEQ: seq, instrument.APP: app}


if __name__ == "__main__":
    instrument.render = render
    if os.environ.get("X360_POLL_BUDGET") in ("1", "2"):
        import budget
        budget.install()
        budget.build(private)
    else:
        private.build()
