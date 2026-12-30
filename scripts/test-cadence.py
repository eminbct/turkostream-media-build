"""Exercise the patched C midpoint with a fake queue, no decoder or GPU."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

source = Path(sys.argv[1]).read_text()
for key in ("state", "error", "made", "left-out", "frame-p95-ms", "level", "duplicates"):
    if f'"{key}"' not in source.split("static struct mp_tags *metadata")[1].split("return t;")[0]:
        raise SystemExit("Missing metadata: " + key)

for key in ("factor", "same", "cut", "level", "library", "model", "max-width", "max-height"):
    if f'"{key}"' not in source.split("static const m_option_t vf_opts_fields[]")[1]:
        raise SystemExit("Missing filter option: " + key)

midpoint = re.search(r"static bool midpoint\(.*?\n}", source, re.S)[0]
motion = re.search(r"    \*res = ok && c.cut .*?;", source)[0]
limits = "\n".join(re.findall(r"^#define (?:CUT|GAP) .*$", source, re.M))
harness = """
#include <assert.h>
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#define MP_NOPTS_VALUE (-0x1p+63)
#define mp_mutex_lock(x) ((void)0)
#define mp_mutex_unlock(x) ((void)0)
struct source { void *img; double pts; };
struct job { float t; int level; };
struct options { double same, cut; };
struct priv {
    struct source last;
    void *shown;
    struct options *opts;
    int spent, left_out, duplicates, num_threads;
};
typedef int rife_frame;
static struct job job;
static int copies, made, level;
static double timestamp;
static struct {float cut, brightest;} c;
static bool stale(struct priv *p, int g) { return g != 1; }
static int frame_of(struct priv *p, struct source *s) { return 0; }
static bool moves(struct priv *p, int *a, int *b, bool *res) {
    bool ok = true;
    MOTION_TEST
    return true;
}
static int pick_level(struct priv *p, double len, bool *stays) { return level; }
static struct job *new_job(struct priv *p, struct source *a, struct source *b) { return &job; }
static bool put_source(struct priv *p, int g, struct source *a, double pts) {
    assert(a->img != p->shown);
    copies++;
    timestamp = pts;
    return true;
}
static bool put_job(struct priv *p, int g, struct job *j, double pts) {
    assert(j->t == 0.5f && j->level == level);
    made++;
    timestamp = pts;
    return true;
}
static void note_source_frame(struct priv *p, double len) {}
MIDPOINT
int main(void) {
    struct options opts = {.cut = CUT};
    struct priv p = {.opts = &opts};
    struct source b = {&opts, 0};
    assert(midpoint(&p, 1, &b) && !made && !copies);
    p.last.img = &p;
    for (int i = 0; i < 1000; i++) {
        p.last.pts = b.pts;
        b.pts += i < 500 ? 1001.0 / 24000 : (i % 2 ? 0.023 : 0.066);
        c.cut = i % 3 == 0;
        c.brightest = i % 3 == 1 ? 0 : 0.025f;
        p.shown = p.last.img;
        assert(midpoint(&p, 1, &b));
        assert(made + copies == i + 1);
        assert(fabs(timestamp - (p.last.pts + b.pts) / 2) < 1e-12);
    }
    assert(made == 333 && copies == 667 && copies == p.duplicates && !p.left_out);
    c.cut = 0.5;
    opts.cut = 0.4;
    bool motion;
    assert(moves(&p, NULL, NULL, &motion) && !motion);
    opts.cut = CUT;
    c.brightest = 1;
    assert(moves(&p, NULL, NULL, &motion) && motion);
    c.cut = 0;
    level = -1;
    assert(midpoint(&p, 1, &b) && p.left_out == 1 && copies == 668);
    assert(midpoint(&p, 2, &b));
    b.pts = p.last.pts;
    assert(midpoint(&p, 1, &b));
    b.pts = MP_NOPTS_VALUE;
    assert(midpoint(&p, 1, &b));
    assert(made + copies == 1001);
    puts("Cadence, VFR, cuts, stills, slow pans, unavailable level and seek passed");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / "test.c").write_text(limits + "\n" + harness.replace("MOTION_TEST", motion).replace("MIDPOINT", midpoint))
    if sys.platform == "win32":
        command = ["cl", "/nologo", "/std:c11", "test.c"]
        binary = "test.exe"
    else:
        command = ["cc", "-std=c11", "test.c", "-lm", "-o", "test"]
        binary = "test"
    subprocess.run(command, cwd=path, check=True)
    subprocess.run([path / binary], cwd=path, check=True)
