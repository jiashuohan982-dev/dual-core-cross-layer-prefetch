/* Standalone RV64 Linux workloads. Build one kernel per executable. */
#include <stdint.h>
#include <stdio.h>

#if defined(JACOBI)
enum { N = 384 };
static int32_t a[N][N], b[N][N];

static uint64_t kernel(void)
{
    for (unsigned i = 0; i < N; ++i)
        for (unsigned j = 0; j < N; ++j)
            a[i][j] = (13 * i + 17 * j) % 64;
    for (int round = 0; round < 7; ++round) {
        for (unsigned i = 1; i < N - 1; ++i)
            for (unsigned j = 1; j < N - 1; ++j)
                b[i][j] = (a[i][j] + a[i-1][j] + a[i+1][j] +
                    a[i][j-1] + a[i][j+1]) / 5;
        for (unsigned i = 1; i < N - 1; ++i)
            for (unsigned j = 1; j < N - 1; ++j)
                a[i][j] = b[i][j];
    }
    uint64_t sum = 0;
    for (unsigned i = 0; i < N; ++i)
        for (unsigned j = 0; j < N; ++j)
            sum += a[i][j];
    return sum;
}
#elif defined(BFS)
enum { N = 32768, EDGES = 12 };
static uint32_t adjacency[N][EDGES], visited[N], queue[N];

static uint64_t kernel(void)
{
    uint32_t state = 4001;
    for (unsigned u = 0; u < N; ++u) {
        adjacency[u][0] = (u + 1) % N;
        for (unsigned e = 1; e < EDGES; ++e) {
            state ^= state << 13;
            state ^= state >> 17;
            state ^= state << 5;
            adjacency[u][e] = state % N;
        }
    }
    uint64_t sum = 0;
    for (unsigned trial = 1; trial <= 4; ++trial) {
        unsigned tail = 1;
        unsigned start = (509 * trial) % N;
        queue[0] = start;
        visited[start] = trial;
        for (unsigned head = 0; head < tail; ++head) {
            unsigned u = queue[head];
            sum += (uint64_t)(head + 1) * u;
            for (unsigned e = 0; e < EDGES; ++e) {
                unsigned v = adjacency[u][e];
                if (visited[v] != trial) {
                    visited[v] = trial;
                    queue[tail++] = v;
                }
            }
        }
        if (tail != N)
            return 0;
    }
    return sum;
}
#elif defined(INTERLEAVE) || defined(PHASE)
enum { LINES = 32768, WORDS = 8 };
static volatile uint64_t data[LINES][WORDS] __attribute__((aligned(4096)));

static uint64_t kernel(void)
{
    uint64_t sum = 0;
    for (unsigned line = 0; line < LINES; ++line)
        data[line][0] = line + 1;
    for (unsigned round = 0; round < 8; ++round) {
#if defined(INTERLEAVE)
        for (unsigned line = 0; line + 2 < LINES; line += 4) {
            sum += data[line][0];
            sum += data[line+2][0];
        }
#else
        unsigned stride = (round == 3 || round == 4) ? 257 : (round % 2 ? 9 : 1);
        for (unsigned i = 0; i < LINES; ++i)
            sum += data[(i * stride) % LINES][0];
#endif
    }
    return sum;
}
#endif

int main(void)
{
    uint64_t result = kernel();
    printf("CHECKSUM %llu\n", (unsigned long long)result);
    return result == 0;
}
