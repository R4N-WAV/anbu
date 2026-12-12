// Sub-at-high-PR lab (Data Pack §3). Runs the real v1 AnbuCore at base rate (os=1; LF behaviour is
// unaffected by the half-band filters) with harness-only interventions. Not shipping code.
// usage: sub_lab <core-header-dir-define> f probe_dB pr color mode [carrier_dB] [intervention]
//   mode: tone (single tone) | carrier (997 Hz carrier + probe in same channel) | xcarrier (carrier L, probe R)
//   intervention: none | freezeG (G from carrier-only run replayed) | novc | nodG | capw1
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <string>
#include <cmath>
#include "AnbuCore_v1_lab.h"   // 1.0.0 core with harness-only switches (not shipping code)
using namespace anbu;

struct Fit { double amp; };
static double fitAmp(const std::vector<float>& y, double f, double fs, size_t from) {
    double ss = 0, sc = 0, s2 = 0, c2 = 0, cs = 0, sm = 0, cm = 0, m = 0; size_t n = 0;
    // least squares y = a sin + b cos + d
    double Sss=0,Scc=0,Ssc=0,Ss=0,Sc=0,S1=0,Ys=0,Yc=0,Y1=0;
    for (size_t i = from; i < y.size(); ++i) {
        const double w = 2*kPi*f*(double)i/fs, s = std::sin(w), c = std::cos(w), v = y[i];
        Sss+=s*s; Scc+=c*c; Ssc+=s*c; Ss+=s; Sc+=c; S1+=1; Ys+=v*s; Yc+=v*c; Y1+=v;
    }
    // solve 3x3
    double M[3][4] = {{Sss,Ssc,Ss,Ys},{Ssc,Scc,Sc,Yc},{Ss,Sc,S1,Y1}};
    for (int i=0;i<3;i++){int p=i;for(int r=i+1;r<3;r++) if(std::fabs(M[r][i])>std::fabs(M[p][i]))p=r; for(int k=0;k<4;k++) std::swap(M[i][k],M[p][k]);
        for(int r=0;r<3;r++) if(r!=i){double q=M[r][i]/M[i][i]; for(int k=0;k<4;k++) M[r][k]-=q*M[i][k];}}
    const double a = M[0][3]/M[0][0], b = M[1][3]/M[1][1];
    (void)ss;(void)sc;(void)s2;(void)c2;(void)cs;(void)sm;(void)cm;(void)m;(void)n;
    return std::sqrt(a*a+b*b);
}

int main(int argc, char** argv) {
    if (const char* e = getenv("LAB")) { std::string v = e; gLabEsc = v.find("esc") != std::string::npos; gLabDet = v.find("det") != std::string::npos; if (const char* o = getenv("ON")) gLabOn = atof(o); if (const char* o = getenv("SPAN")) gLabSpan = atof(o); if (const char* o = getenv("BETA")) gLabBeta = atof(o); }
    if (argc < 6) { std::fprintf(stderr, "usage\n"); return 1; }
    const double f = atof(argv[1]), probeDb = atof(argv[2]), pr = atof(argv[3]), color = atof(argv[4]) / 100.0;
    const std::string mode = argv[5]; const double carDb = argc > 6 ? atof(argv[6]) : -12;
    const std::string iv = argc > 7 ? argv[7] : "none";
    const bool limit = argc > 8 && std::string(argv[8]) == "limit";
    const double fs = 48000.0; const double secs = 12.0; const size_t N = (size_t)(secs * fs);
    const double pa = std::pow(10.0, probeDb / 20.0), ca = std::pow(10.0, carDb / 20.0);
    std::vector<float> L(N), R(N), Lc(N), Rc(N);
    for (size_t i = 0; i < N; ++i) {
        const double t = i / fs, p = pa * std::sin(2*kPi*f*t), c = ca * std::sin(2*kPi*997.0*t);
        if (mode == "tone") { L[i] = R[i] = (float)p; Lc[i] = Rc[i] = 0; }
        else if (mode == "carrier") { L[i] = R[i] = (float)(p + c); Lc[i] = Rc[i] = (float)c; }
        else { L[i] = (float)c; R[i] = (float)p; Lc[i] = (float)c; Rc[i] = 0; }
    }
    Settings s; s.peakReduction = pr; s.color = color; s.limit = limit;
    auto runCtl = [&](const std::vector<float>& a, const std::vector<float>& b, std::vector<double>& G, std::vector<double>& Gs, std::vector<double>& cw) {
        OptoControl ctl; ctl.prepare(fs); ctl.setSettings(s, colorTone(color));
        G.resize(N); Gs.resize(N); cw.resize(N);
        for (size_t i = 0; i < N; i += 32) { const int m = (int)std::min<size_t>(32, N - i); ctl.process(a.data()+i, b.data()+i, m, G.data()+i, Gs.data()+i, cw.data()+i); }
    };
    std::vector<double> G, Gs, cw; runCtl(L, R, G, Gs, cw);
    if (iv == "freezeG") { // replay G from a run with only the 1 kHz reference at the probe's level (tone) or the carrier alone
        std::vector<float> a(N), b(N);
        for (size_t i = 0; i < N; ++i) { const double v = (mode == "tone" ? pa : 0.0) * std::sin(2*kPi*1000.0*i/fs); a[i] = (float)(v + Lc[i]); b[i] = (float)(v + Rc[i]); }
        std::vector<double> G2, Gs2, cw2; runCtl(a, b, G2, Gs2, cw2); G = G2; Gs = Gs2; cw = cw2;
    }
    if (iv == "freezeCapW" || iv == "capw1") for (auto& v : cw) v = (iv == "capw1") ? 1.0 : 1e-4;
    AudioPath ap; ap.prepare(fs, 1); ap.setSettings(s, colorTone(color), colorKappa(color), colorSilk(color));
    std::vector<float> oL = L, oR = R;
    for (size_t i = 0; i < N; i += 32) { const int m = (int)std::min<size_t>(32, N - i); ap.process(oL.data()+i, oR.data()+i, m, G.data()+i, Gs.data()+i, cw.data()+i, nullptr, iv.c_str()); }
    const size_t from = N - (size_t)(2 * fs);
    const std::vector<float>& yo = (mode == "xcarrier") ? oR : oL;
    const double bout = fitAmp(yo, f, fs, from);
    double gmean = 0; for (size_t i = from; i < N; ++i) gmean += Gs[i]; gmean /= (N - from);
    double dc = 0; for (size_t i = from; i < N; ++i) dc += yo[i]; dc /= (N - from);
    // 1 kHz carrier gain where present
    double cg = mode != "tone" ? 20*std::log10(fitAmp(oL, 997.0, fs, from) / ca) : 0.0;
    std::printf("%g %g %g %g %s %s T=%.3f carrierT=%.3f GRslow=%.2f dc=%.2e\n", f, probeDb, pr, color*100, mode.c_str(), iv.c_str(),
                20*std::log10(bout / pa), cg, 20*std::log10(1 + gmean), dc);
    return 0;
}
