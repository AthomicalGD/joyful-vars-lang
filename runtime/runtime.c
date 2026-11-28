/*
 * Runtime da linguagem Joyful Vars.
 * Ligado ao objeto gerado pelo compilador (gcc/clang prog.o runtime.c).
 *
 * Convenções: string = char* terminada em '\0' (malloc, sem coleta);
 * bool trafega como int32 (0/1); chr como char.
 */
#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#endif

static const char *nn(const char *s) { return s ? s : ""; }

static void rt_fail(int32_t line, const char *fmt, const char *arg) {
    fflush(stdout);
    if (line > 0)
        fprintf(stderr, "erro em tempo de execucao (linha %d): ", line);
    else
        fprintf(stderr, "erro em tempo de execucao: ");
    fprintf(stderr, fmt, arg);
    fputc('\n', stderr);
    exit(1);
}

static char *rt_dup(const char *s, size_t n) {
    char *r = (char *)malloc(n + 1);
    if (!r) rt_fail(0, "%s", "memoria esgotada");
    memcpy(r, s, n);
    r[n] = '\0';
    return r;
}

void rt_init(void) {
#ifdef _WIN32
    SetConsoleOutputCP(CP_UTF8);
    SetConsoleCP(CP_UTF8);
#endif
}

void rt_exit(void) { fflush(stdout); }

/* ------------------------------------------------------------ strings */
char *rt_concat(const char *a, const char *b) {
    a = nn(a); b = nn(b);
    size_t la = strlen(a), lb = strlen(b);
    char *r = (char *)malloc(la + lb + 1);
    if (!r) rt_fail(0, "%s", "memoria esgotada");
    memcpy(r, a, la);
    memcpy(r + la, b, lb + 1);
    return r;
}

int32_t rt_strcmp(const char *a, const char *b) {
    int c = strcmp(nn(a), nn(b));
    return c < 0 ? -1 : (c > 0 ? 1 : 0);
}

int32_t rt_strlen(const char *s) { return (int32_t)strlen(nn(s)); }

char *rt_substr(const char *s, int32_t i, int32_t n, int32_t line) {
    s = nn(s);
    int32_t len = (int32_t)strlen(s);
    if (i < 0 || i > len || n < 0) {
        char buf[96];
        snprintf(buf, sizeof buf, "substr(s, %d, %d) com len(s) = %d", i, n, len);
        rt_fail(line, "%s", buf);
    }
    if (n > len - i) n = len - i;
    return rt_dup(s + i, (size_t)n);
}

/* ------------------------------------------------------------ conversões para texto */
char *rt_int_to_str(int32_t v) {
    char buf[16];
    int n = snprintf(buf, sizeof buf, "%d", v);
    return rt_dup(buf, (size_t)n);
}

/* Menor representação que preserva o valor, no formato do repr() do Python:
   3.5, 0.1, 98.0, 1e+20, 1e-05. */
char *rt_fp_to_str(double v) {
    char buf[64];
    if (isnan(v)) return rt_dup("nan", 3);
    if (isinf(v)) return v > 0 ? rt_dup("inf", 3) : rt_dup("-inf", 4);
    int prec;
    for (prec = 1; prec <= 17; prec++) {
        snprintf(buf, sizeof buf, "%.*e", prec - 1, v);
        if (strtod(buf, NULL) == v) break;
    }
    /* buf = [-]d.ddde[+-]XX ; separa dígitos e expoente */
    char digits[32];
    int nd = 0, neg = 0;
    const char *p = buf;
    if (*p == '-') { neg = 1; p++; }
    for (; *p && *p != 'e'; p++)
        if (*p >= '0' && *p <= '9') digits[nd++] = *p;
    int exp10 = atoi(p + 1);
    while (nd > 1 && digits[nd - 1] == '0') nd--;
    digits[nd] = '\0';

    char out[64];
    int k = 0;
    if (neg) out[k++] = '-';
    if (exp10 >= -4 && exp10 < 16) {
        if (exp10 < 0) {
            out[k++] = '0'; out[k++] = '.';
            for (int z = 0; z < -exp10 - 1; z++) out[k++] = '0';
            for (int d = 0; d < nd; d++) out[k++] = digits[d];
        } else {
            for (int d = 0; d <= exp10; d++) out[k++] = d < nd ? digits[d] : '0';
            out[k++] = '.';
            if (nd > exp10 + 1)
                for (int d = exp10 + 1; d < nd; d++) out[k++] = digits[d];
            else
                out[k++] = '0';
        }
        out[k] = '\0';
    } else {
        out[k++] = digits[0];
        if (nd > 1) {
            out[k++] = '.';
            for (int d = 1; d < nd; d++) out[k++] = digits[d];
        }
        k += snprintf(out + k, sizeof out - k, "e%c%02d", exp10 < 0 ? '-' : '+', abs(exp10));
    }
    return rt_dup(out, strlen(out));
}

char *rt_bool_to_str(int32_t b) { return b ? rt_dup("true", 4) : rt_dup("false", 5); }

char *rt_chr_to_str(char c) { return rt_dup(&c, 1); }

/* ------------------------------------------------------------ conversões a partir de texto */
static const char *skip_ws(const char *s) {
    while (*s == ' ' || *s == '\t') s++;
    return s;
}

static int only_ws(const char *s) { return *skip_ws(s) == '\0'; }

int32_t rt_str_to_int(const char *s, int32_t line) {
    s = nn(s);
    char *end;
    errno = 0;
    long long v = strtoll(skip_ws(s), &end, 10);
    if (end == skip_ws(s) || !only_ws(end) || errno == ERANGE || v > INT32_MAX || v < INT32_MIN)
        rt_fail(line, "nao foi possivel converter \"%s\" para int", s);
    return (int32_t)v;
}

double rt_str_to_fp(const char *s, int32_t line) {
    s = nn(s);
    char *end;
    double v = strtod(skip_ws(s), &end);
    if (end == skip_ws(s) || !only_ws(end))
        rt_fail(line, "nao foi possivel converter \"%s\" para fp", s);
    return v;
}

int32_t rt_str_to_bool(const char *s, int32_t line) {
    s = nn(s);
    const char *b = skip_ws(s);
    if (strncmp(b, "true", 4) == 0 && only_ws(b + 4)) return 1;
    if (strncmp(b, "false", 5) == 0 && only_ws(b + 5)) return 0;
    rt_fail(line, "nao foi possivel converter \"%s\" para bool", s);
    return 0;
}

char rt_str_to_chr(const char *s, int32_t line) {
    s = nn(s);
    if (*s == '\0') rt_fail(line, "%s", "linha vazia nao pode ser convertida para chr");
    return s[0];
}

/* ------------------------------------------------------------ entrada e saída */
char *rt_read_line(void) {
    fflush(stdout);
    size_t cap = 64, n = 0;
    char *buf = (char *)malloc(cap);
    int c;
    if (!buf) rt_fail(0, "%s", "memoria esgotada");
    while ((c = getchar()) != EOF && c != '\n') {
        if (n + 1 >= cap) {
            cap *= 2;
            buf = (char *)realloc(buf, cap);
            if (!buf) rt_fail(0, "%s", "memoria esgotada");
        }
        buf[n++] = (char)c;
    }
    if (n > 0 && buf[n - 1] == '\r') n--;
    buf[n] = '\0';
    return buf;
}

void rt_out_str(const char *s) { fputs(nn(s), stdout); }
void rt_out_int(int32_t v) { printf("%d", v); }
void rt_out_fp(double v) {
    char *s = rt_fp_to_str(v);
    fputs(s, stdout);
    free(s);
}
void rt_out_bool(int32_t b) { fputs(b ? "true" : "false", stdout); }
void rt_out_chr(char c) { putchar(c); }
void rt_out_nl(void) { putchar('\n'); }

/* ------------------------------------------------------------ aritmética e vetores */
int32_t rt_ipow(int32_t b, int32_t e, int32_t line) {
    if (e < 0) {
        char buf[64];
        snprintf(buf, sizeof buf, "%d ^ %d: expoente negativo em potencia int", b, e);
        rt_fail(line, "%s", buf);
    }
    uint32_t r = 1, base = (uint32_t)b;
    while (e > 0) {
        if (e & 1) r *= base;
        base *= base;
        e >>= 1;
    }
    return (int32_t)r;
}

void rt_div_zero(int32_t line) { rt_fail(line, "%s", "divisao por zero"); }

void rt_index_error(int32_t idx, int64_t len, int32_t line) {
    char buf[96];
    snprintf(buf, sizeof buf, "indice %d fora do vetor de tamanho %lld", idx, (long long)len);
    rt_fail(line, "%s", buf);
}

void *rt_alloc_array(int32_t n, int64_t elem_size, int32_t line) {
    if (n <= 0) {
        char buf[64];
        snprintf(buf, sizeof buf, "tamanho de vetor invalido: %d", n);
        rt_fail(line, "%s", buf);
    }
    void *p = calloc((size_t)n, (size_t)(elem_size > 0 ? elem_size : 1));
    if (!p) rt_fail(line, "%s", "memoria esgotada");
    return p;
}
