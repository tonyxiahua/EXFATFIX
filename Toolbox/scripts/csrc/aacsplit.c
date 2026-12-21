/* aacsplit - find the frame boundaries inside chunks of raw AAC audio (as stored in MP4/MOV) with libavcodec's
   AAC decoder.  A raw AAC frame carries no length; it ends with its END element.  The shortest prefix of the data
   that decodes without error is therefore exactly one frame (shorter prefixes run out of bits before END).
   Read-only.
     aacsplit ASC_HEX FILE      stdin: lines "offset length"
     stdout per line: "offset OK n size1 size2 ..."  or  "offset ERR bytes_done n size1 ..." */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libavcodec/avcodec.h>
#include <libavutil/log.h>

static AVCodecContext *ctx;
static AVPacket *pkt;
static AVFrame *frm;

static int decodes(const uint8_t *d, long n) {
    av_packet_unref(pkt);
    if (av_new_packet(pkt, (int)n) < 0) return 0;
    memcpy(pkt->data, d, n);
    int ok = 0;
    if (avcodec_send_packet(ctx, pkt) == 0) {
        if (avcodec_receive_frame(ctx, frm) == 0) ok = 1;
        av_frame_unref(frm);
    }
    avcodec_flush_buffers(ctx);
    return ok;
}

int main(int argc, char **argv) {
    if (argc != 3) { fprintf(stderr, "usage: aacsplit ASC_HEX FILE < 'offset length' lines\n"); return 2; }
    av_log_set_level(AV_LOG_QUIET);
    int asclen = (int)strlen(argv[1]) / 2;
    uint8_t *asc = av_mallocz(asclen + AV_INPUT_BUFFER_PADDING_SIZE);
    for (int i = 0; i < asclen; i++) sscanf(argv[1] + 2 * i, "%2hhx", &asc[i]);
    const AVCodec *codec = avcodec_find_decoder(AV_CODEC_ID_AAC);
    ctx = avcodec_alloc_context3(codec);
    ctx->extradata = asc; ctx->extradata_size = asclen;
    if (avcodec_open2(ctx, codec, NULL) < 0) { fprintf(stderr, "cannot open the AAC decoder\n"); return 1; }
    pkt = av_packet_alloc(); frm = av_frame_alloc();
    FILE *f = fopen(argv[2], "rb");
    if (!f) { perror(argv[2]); return 1; }
    long long off; long len; uint8_t *buf = NULL; long cap = 0;
    static int sizes[200000];
    while (scanf("%lld %ld", &off, &len) == 2) {
        if (len <= 0) { printf("%lld ERR 0 0\n", off); continue; }
        if (len > cap) { buf = realloc(buf, len + 64); cap = len; }
        fseeko(f, off, SEEK_SET);
        if ((long)fread(buf, 1, len, f) != len) { printf("%lld ERR 0 0\n", off); fflush(stdout); continue; }
        long pos = 0; int nf = 0, err = 0;
        while (pos < len && nf < 200000) {
            long rest = len - pos, hi = rest > 16384 ? 16384 : rest;
            if (hi == rest && decodes(buf + pos, hi) && (hi == 1 || !decodes(buf + pos, hi - 1))) {
                sizes[nf++] = (int)hi; pos += hi; break;          /* the rest is exactly one frame */
            }
            if (!decodes(buf + pos, hi)) { err = 1; break; }
            long lo = 1;
            while (lo < hi) { long mid = (lo + hi) / 2; if (decodes(buf + pos, mid)) hi = mid; else lo = mid + 1; }
            sizes[nf++] = (int)hi; pos += hi;
            long z = pos; while (z < len && buf[z] == 0) z++;
            if (z == len && z > pos) { sizes[nf - 1] += (int)(len - pos); pos = len; }   /* zero padding after the last frame */
        }
        printf("%lld %s", off, err ? "ERR" : "OK");
        if (err) printf(" %ld", pos);
        printf(" %d", nf);
        for (int i = 0; i < nf; i++) printf(" %d", sizes[i]);
        printf("\n"); fflush(stdout);
    }
    return 0;
}
