// Streaming PeakGuard vs the offline oracle (Data Pack §6.2): raw float32 stereo in -> out, random block sizes.
// usage: GuardOracle fs in.f32 out.f32
#include "DSP/PeakGuard.h"
#include <cstdio>
#include <cstdlib>
#include <vector>
int main(int argc, char** argv) {
    const double fs = atof(argv[1]);
    std::vector<float> x; { FILE* f = fopen(argv[2], "rb"); float b[4096]; size_t r; while ((r = fread(b, 4, 4096, f)) > 0) x.insert(x.end(), b, b + r); fclose(f); }
    const int n = (int) x.size() / 2;
    anbu::PeakGuard g; g.prepare(fs, -1.0);
    const int N = g.latency();
    std::vector<float> L(n + N, 0.f), R(n + N, 0.f), d(n + N, 1.f);
    for (int i = 0; i < n; ++i) { L[i] = x[2 * i]; R[i] = x[2 * i + 1]; }
    srand(7);
    for (int p = 0; p < n + N;) { int m = 1 + rand() % 700; if (p + m > n + N) m = n + N - p; g.process(L.data() + p, R.data() + p, d.data() + p, m); p += m; }
    FILE* o = fopen(argv[3], "wb");
    for (int i = 0; i < n; ++i) { float s[2] = { L[i + N], R[i + N] }; fwrite(s, 4, 2, o); }
    fclose(o); printf("N=%d\n", N); return 0;
}
