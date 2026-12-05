/* Host tool for build_disc.py: greedy copy/insert delta from a Japanese file to
 * the fan English file. Prints one op per line, covering the English file in
 * order:  C <en_off> <jp_off> <len>   or   L <en_off> <len>
 * A copy continues at the current JP-EN offset when it can; otherwise a
 * 24-byte hash lookup proposes a new source. Matches under 32 bytes are
 * literal. usage: delta JP EN */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#define K 24
#define MINM 32
static uint8_t *rd(const char *p, size_t *n)
{
    FILE *f = fopen(p, "rb"); uint8_t *b;
    if (!f) { perror(p); exit(1); }
    fseek(f, 0, SEEK_END); *n = (size_t)ftell(f); fseek(f, 0, SEEK_SET);
    b = malloc(*n + 1);
    if (fread(b, 1, *n, f) != *n) { perror(p); exit(1); }
    fclose(f); return b;
}
static uint64_t h(const uint8_t *p)
{
    uint64_t x = 1469598103934665603ULL; int i;
    for (i = 0; i < K; i++) { x ^= p[i]; x *= 1099511628211ULL; }
    return x;
}
int main(int c, char **v)
{
    size_t nj, ne, tb = 1, p = 0, lit0 = 0, i;
    uint8_t *jp, *en; int32_t *tab; long delta = 0; int inlit = 0;
    if (c != 3) { fprintf(stderr, "usage: delta JP EN\n"); return 2; }
    jp = rd(v[1], &nj); en = rd(v[2], &ne);
    while (tb < nj * 2 + 16) tb <<= 1;
    tab = malloc(tb * sizeof *tab); memset(tab, 0xff, tb * sizeof *tab);
    if (nj >= K)
        for (i = 0; i + K <= nj; i++) {
            uint64_t x = h(jp + i) & (tb - 1); int tries = 0;
            while (tab[x] >= 0 && tries < 4) { x = (x + 1) & (tb - 1); tries++; }
            if (tab[x] < 0) tab[x] = (int32_t)i;
        }
    while (p < ne) {
        size_t best = 0; long bq = -1, q = (long)p + delta;
        if (q >= 0 && (size_t)q < nj) {
            size_t l = 0;
            while (p + l < ne && q + l < nj && en[p + l] == jp[q + l]) l++;
            if (l >= MINM) { best = l; bq = q; }
        }
        if (!best && p + K <= ne && nj >= K) {
            uint64_t x = h(en + p) & (tb - 1); int t;
            for (t = 0; t < 5 && tab[x] >= 0; t++, x = (x + 1) & (tb - 1)) {
                size_t qq = (size_t)tab[x], l = 0;
                while (p + l < ne && qq + l < nj && en[p + l] == jp[qq + l]) l++;
                if (l >= MINM && l > best) { best = l; bq = (long)qq; }
            }
        }
        if (best) {
            if (inlit) { printf("L %zu %zu\n", lit0, p - lit0); inlit = 0; }
            printf("C %zu %ld %zu\n", p, bq, best);
            delta = bq - (long)p; p += best;
        } else {
            if (!inlit) { lit0 = p; inlit = 1; }
            p++;
        }
    }
    if (inlit) printf("L %zu %zu\n", lit0, p - lit0);
    return 0;
}
