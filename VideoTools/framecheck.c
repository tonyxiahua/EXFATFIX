/*
 * framecheck.c - part of exFAT 硬盘医生 (ExFAT Doctor).
 *
 * Decodes every picture and sound frame of a video file and says whether it decodes without errors, much like
 * "ffmpeg -v error -i FILE -f null -", but as JSON lines for the app:
 *
 *   framecheck [--probe] FILE
 *   framecheck --version
 *
 *   {"event":"info",...}      what is in the file: container, size, duration and one entry per stream, including how
 *                             many entries of the file's index point past the end of the file (a cut file)
 *   {"event":"progress",...}  about twice a second while decoding: share of the file read, seconds reached
 *   {"event":"done",...}      per stream: packets read, frames decoded, errors and where the first one is; the first
 *                             error messages; "ok" when nothing went wrong
 *
 * --probe only opens the file and prints "info" and "done" (has the file an index? which codec, size, frame rate?).
 * Exit status: 0 nothing wrong · 1 errors found or the file is cut · 2 cannot open the file or nothing to decode ·
 * 3 stopped by SIGTERM / SIGINT ("done" is still printed).
 *
 * The file is only read. Statically linked against FFmpeg (LGPL-2.1-or-later): see licenses/ in the app.
 */
#include <libavformat/avformat.h>
#include <libavcodec/avcodec.h>
#include <libavutil/avutil.h>
#include <libavutil/time.h>
#include <errno.h>
#include <math.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>

#define FRAMECHECK_VERSION "1.0"
#define MAXS 64
#define MAXMSG 12

typedef struct {
    int used;                   /* an audio or video stream we decode */
    AVStream *st;
    AVCodecContext *ctx;
    const char *note;           /* why it is not decoded: no_decoder, cannot_open */
    int64_t packets, frames, errors, corrupt_packets;
    double first_error_at;      /* seconds, NAN if none */
    double last_frame_at;       /* seconds of the last decoded frame, NAN if none */
} Stream;

static Stream S[MAXS];
static volatile sig_atomic_t g_stop = 0;

/* error messages from FFmpeg, counted per kind of stream; filled from decoder threads too */
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static char g_msg[MAXMSG][320];
static int g_nmsg = 0;
static int64_t g_log_err[3];                   /* video, audio, other */
static double g_first_log_err[3] = {NAN, NAN, NAN};
static double g_now = 0;                       /* time of the packet being decoded, for the messages */

static void on_signal(int sig) { (void)sig; g_stop = 1; }

static int kind_of(enum AVMediaType t) { return t == AVMEDIA_TYPE_VIDEO ? 0 : t == AVMEDIA_TYPE_AUDIO ? 1 : 2; }

static void add_msg_locked(const char *text) {
    if (g_nmsg < MAXMSG) snprintf(g_msg[g_nmsg++], sizeof g_msg[0], "%.2f s: %s", g_now, text);
}

static void add_msg(const char *fmt, ...) {
    char text[300];
    va_list vl;
    va_start(vl, fmt);
    vsnprintf(text, sizeof text, fmt, vl);
    va_end(vl);
    pthread_mutex_lock(&g_lock);
    add_msg_locked(text);
    pthread_mutex_unlock(&g_lock);
}

static void log_cb(void *avcl, int level, const char *fmt, va_list vl) {
    if (level > AV_LOG_ERROR) return;
    char text[280];
    vsnprintf(text, sizeof text, fmt, vl);
    size_t n = strlen(text);
    while (n && (text[n - 1] == '\n' || text[n - 1] == '\r' || text[n - 1] == ' ')) text[--n] = 0;
    if (!n) return;
    const AVClass *cls = avcl ? *(const AVClass **)avcl : NULL;
    int k = 2;
    if (cls && cls == avcodec_get_class()) k = kind_of(((AVCodecContext *)avcl)->codec_type);
    char line[300];
    snprintf(line, sizeof line, "%s: %s", cls && cls->item_name ? cls->item_name(avcl) : "ffmpeg", text);
    pthread_mutex_lock(&g_lock);
    g_log_err[k]++;
    if (isnan(g_first_log_err[k])) g_first_log_err[k] = g_now;
    add_msg_locked(line);
    pthread_mutex_unlock(&g_lock);
}

/* ---- JSON output ---- */

static void jstr(const char *s) {
    putchar('"');
    for (const unsigned char *p = (const unsigned char *)(s ? s : ""); *p; p++) {
        switch (*p) {
        case '"': fputs("\\\"", stdout); break;
        case '\\': fputs("\\\\", stdout); break;
        case '\n': fputs("\\n", stdout); break;
        case '\r': fputs("\\r", stdout); break;
        case '\t': fputs("\\t", stdout); break;
        default:
            if (*p < 0x20) printf("\\u%04x", *p); else putchar(*p);
        }
    }
    putchar('"');
}

static void jnum(double v) {
    if (isnan(v) || isinf(v)) fputs("null", stdout); else printf("%.3f", v);
}

static const char *type_name(enum AVMediaType t) {
    switch (t) {
    case AVMEDIA_TYPE_VIDEO: return "video";
    case AVMEDIA_TYPE_AUDIO: return "audio";
    case AVMEDIA_TYPE_DATA: return "data";
    case AVMEDIA_TYPE_SUBTITLE: return "subtitle";
    case AVMEDIA_TYPE_ATTACHMENT: return "attachment";
    default: return "other";
    }
}

static void fourcc(uint32_t tag, char out[5]) {
    for (int i = 0; i < 4; i++) {
        char c = (char)((tag >> (8 * i)) & 0xFF);
        out[i] = (c >= 0x20 && c < 0x7F && c != '"' && c != '\\') ? c : '.';
    }
    out[4] = 0;
    if (!tag) out[0] = 0;
}

static double seconds(int64_t ts, AVRational tb) {
    return ts == AV_NOPTS_VALUE ? NAN : ts * av_q2d(tb);
}

/* Index entries that point past the end of the file, and the time of the last entry that is still inside it. */
static void index_reach(AVStream *st, int64_t file_size, int64_t *entries, int64_t *beyond, double *inside_until) {
    int n = avformat_index_get_entries_count(st);
    *entries = n;
    *beyond = 0;
    *inside_until = NAN;
    int64_t last_ts = AV_NOPTS_VALUE;
    for (int i = 0; i < n; i++) {
        const AVIndexEntry *e = avformat_index_get_entry(st, i);
        if (!e) continue;
        if (e->pos + e->size > file_size) (*beyond)++;
        else if (last_ts == AV_NOPTS_VALUE || e->timestamp > last_ts) last_ts = e->timestamp;
    }
    if (last_ts != AV_NOPTS_VALUE) *inside_until = seconds(last_ts - (st->start_time != AV_NOPTS_VALUE ? st->start_time : 0), st->time_base);
}

static void print_messages(void) {
    pthread_mutex_lock(&g_lock);
    fputs(",\"messages\":[", stdout);
    for (int i = 0; i < g_nmsg; i++) { if (i) putchar(','); jstr(g_msg[i]); }
    putchar(']');
    pthread_mutex_unlock(&g_lock);
}

static void print_info(AVFormatContext *fc, const char *path, int64_t size) {
    fputs("{\"event\":\"info\",\"file\":", stdout); jstr(path);
    printf(",\"size\":%lld,\"format\":", (long long)size); jstr(fc->iformat ? fc->iformat->name : "");
    fputs(",\"duration\":", stdout); jnum(fc->duration == AV_NOPTS_VALUE ? NAN : fc->duration / (double)AV_TIME_BASE);
    printf(",\"bit_rate\":%lld,\"streams\":[", (long long)fc->bit_rate);
    for (unsigned i = 0; i < fc->nb_streams; i++) {
        AVStream *st = fc->streams[i];
        AVCodecParameters *p = st->codecpar;
        char tag[5];
        fourcc(p->codec_tag, tag);
        if (i) putchar(',');
        printf("{\"index\":%u,\"type\":", i); jstr(type_name(p->codec_type));
        fputs(",\"codec\":", stdout); jstr(avcodec_get_name(p->codec_id));
        fputs(",\"tag\":", stdout); jstr(tag);
        if (p->codec_type == AVMEDIA_TYPE_VIDEO) {
            AVRational fr = st->avg_frame_rate.den ? st->avg_frame_rate : st->r_frame_rate;
            printf(",\"width\":%d,\"height\":%d,\"fps\":", p->width, p->height);
            jnum(fr.den ? av_q2d(fr) : NAN);
        } else if (p->codec_type == AVMEDIA_TYPE_AUDIO) {
            printf(",\"sample_rate\":%d,\"channels\":%d", p->sample_rate, p->ch_layout.nb_channels);
        }
        int64_t entries, beyond;
        double until;
        index_reach(st, size, &entries, &beyond, &until);
        printf(",\"frames\":%lld,\"index_entries\":%lld,\"beyond_end\":%lld,\"inside_until\":",
               (long long)st->nb_frames, (long long)entries, (long long)beyond);
        jnum(until);
        fputs(",\"duration\":", stdout); jnum(seconds(st->duration, st->time_base));
        printf(",\"bit_rate\":%lld", (long long)p->bit_rate);
        printf(",\"attached_pic\":%s}", (st->disposition & AV_DISPOSITION_ATTACHED_PIC) ? "true" : "false");
    }
    fputs("]}\n", stdout);
    fflush(stdout);
}

static void note_error(Stream *s, double t) {
    s->errors++;
    if (isnan(s->first_error_at)) s->first_error_at = t;
}

static void drain(Stream *s, AVFrame *frm) {
    for (;;) {
        int r = avcodec_receive_frame(s->ctx, frm);
        if (r == AVERROR(EAGAIN) || r == AVERROR_EOF) return;
        if (r < 0) {
            note_error(s, g_now);
            add_msg("stream %d: %s", s->st->index, av_err2str(r));
            return;
        }
        s->frames++;
        double t = seconds(frm->best_effort_timestamp, s->st->time_base);
        if (s->st->start_time != AV_NOPTS_VALUE && !isnan(t)) t -= seconds(s->st->start_time, s->st->time_base);
        if (frm->decode_error_flags || (frm->flags & AV_FRAME_FLAG_CORRUPT)) {
            if (s->errors == 0) add_msg("stream %d: frame decoded with errors", s->st->index);
            note_error(s, isnan(t) ? g_now : t);
        }
        if (!isnan(t) && (isnan(s->last_frame_at) || t > s->last_frame_at)) s->last_frame_at = t;
        av_frame_unref(frm);
    }
}

static void print_done(AVFormatContext *fc, int64_t size, int probe, int stopped, int64_t read_errors, double elapsed,
                       int *ok_out) {
    int ok = 1, any = 0, cut = 0;
    double reach = NAN, reach_audio = NAN;
    int64_t total_errors = read_errors;
    if (fc) {
        for (unsigned i = 0; i < fc->nb_streams && i < MAXS; i++) {
            Stream *s = &S[i];
            enum AVMediaType t = fc->streams[i]->codecpar->codec_type;
            if (t != AVMEDIA_TYPE_VIDEO && t != AVMEDIA_TYPE_AUDIO) continue;
            if (fc->streams[i]->disposition & AV_DISPOSITION_ATTACHED_PIC) continue;
            int64_t entries, beyond;
            double until;
            index_reach(fc->streams[i], size, &entries, &beyond, &until);
            if (beyond > 0) cut = 1;
            if (!probe) {
                if (s->used && s->frames > 0) any = 1;
                total_errors += s->errors;
                if (t == AVMEDIA_TYPE_VIDEO && !isnan(s->last_frame_at) && (isnan(reach) || s->last_frame_at > reach)) reach = s->last_frame_at;
                if (t == AVMEDIA_TYPE_AUDIO && !isnan(s->last_frame_at) && (isnan(reach_audio) || s->last_frame_at > reach_audio)) reach_audio = s->last_frame_at;
            }
        }
    }
    pthread_mutex_lock(&g_lock);
    total_errors += g_log_err[0] + g_log_err[1] + g_log_err[2];
    pthread_mutex_unlock(&g_lock);
    if (!fc) ok = 0;
    else if (probe) ok = 1;
    else ok = any && total_errors == 0 && !cut && !stopped;
    if (isnan(reach)) reach = reach_audio;

    fputs("{\"event\":\"done\",\"ok\":", stdout); fputs(ok ? "true" : "false", stdout);
    printf(",\"probe\":%s,\"opened\":%s,\"stopped\":%s,\"cut\":%s,\"errors\":%lld,\"read_errors\":%lld,\"decoded_until\":",
           probe ? "true" : "false", fc ? "true" : "false", stopped ? "true" : "false", cut ? "true" : "false",
           (long long)total_errors, (long long)read_errors);
    jnum(probe ? NAN : reach);
    fputs(",\"elapsed\":", stdout); jnum(elapsed);
    fputs(",\"streams\":[", stdout);
    int first = 1;
    if (fc && !probe) {
        for (unsigned i = 0; i < fc->nb_streams && i < MAXS; i++) {
            Stream *s = &S[i];
            enum AVMediaType t = fc->streams[i]->codecpar->codec_type;
            if (t != AVMEDIA_TYPE_VIDEO && t != AVMEDIA_TYPE_AUDIO) continue;
            if (!first) putchar(',');
            first = 0;
            int k = kind_of(t);
            pthread_mutex_lock(&g_lock);
            int64_t logged = g_log_err[k];
            double first_logged = g_first_log_err[k];
            pthread_mutex_unlock(&g_lock);
            double fe = s->first_error_at;
            if (!isnan(first_logged) && (isnan(fe) || first_logged < fe)) fe = first_logged;
            printf("{\"index\":%u,\"type\":", i); jstr(type_name(t));
            fputs(",\"codec\":", stdout); jstr(avcodec_get_name(fc->streams[i]->codecpar->codec_id));
            printf(",\"decoded\":%s,\"packets\":%lld,\"frames\":%lld,\"corrupt_packets\":%lld,\"errors\":%lld,\"logged_errors\":%lld,\"first_error_at\":",
                   s->used ? "true" : "false", (long long)s->packets, (long long)s->frames, (long long)s->corrupt_packets,
                   (long long)s->errors, (long long)logged);
            jnum(fe);
            fputs(",\"last_frame_at\":", stdout); jnum(s->last_frame_at);
            fputs(",\"note\":", stdout); if (s->note) jstr(s->note); else fputs("null", stdout);
            putchar('}');
        }
    }
    putchar(']');
    print_messages();
    fputs("}\n", stdout);
    fflush(stdout);
    *ok_out = ok;
}

int main(int argc, char **argv) {
    int probe = 0;
    const char *path = NULL;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--probe")) probe = 1;
        else if (!strcmp(argv[i], "--version")) { printf("framecheck %s (FFmpeg %s)\n", FRAMECHECK_VERSION, av_version_info()); return 0; }
        else if (argv[i][0] == '-' && argv[i][1]) { fprintf(stderr, "unknown option %s\nusage: framecheck [--probe] FILE\n", argv[i]); return 2; }
        else path = argv[i];
    }
    if (!path) { fprintf(stderr, "usage: framecheck [--probe] FILE\n"); return 2; }
    setvbuf(stdout, NULL, _IOLBF, 0);
    struct sigaction sa;
    memset(&sa, 0, sizeof sa);
    sa.sa_handler = on_signal;
    sigaction(SIGTERM, &sa, NULL);
    sigaction(SIGINT, &sa, NULL);
    av_log_set_level(AV_LOG_ERROR);
    av_log_set_callback(log_cb);
    int64_t t0 = av_gettime_relative();
    for (int i = 0; i < MAXS; i++) { S[i].first_error_at = NAN; S[i].last_frame_at = NAN; }

    struct stat sb;
    int ok = 0;
    if (stat(path, &sb) != 0 || !S_ISREG(sb.st_mode)) {
        add_msg("cannot read the file: %s", stat(path, &sb) != 0 ? strerror(errno) : "not a regular file");
        print_done(NULL, 0, probe, 0, 0, 0, &ok);
        return 2;
    }
    int64_t size = sb.st_size;
    AVFormatContext *fc = NULL;
    int r = avformat_open_input(&fc, path, NULL, NULL);
    if (r < 0) {
        add_msg("cannot open: %s", av_err2str(r));
        print_done(NULL, size, probe, 0, 0, (av_gettime_relative() - t0) / 1e6, &ok);
        return 2;
    }
    if ((r = avformat_find_stream_info(fc, NULL)) < 0) add_msg("stream info: %s", av_err2str(r));
    print_info(fc, path, size);
    if (probe) {
        print_done(fc, size, 1, 0, 0, (av_gettime_relative() - t0) / 1e6, &ok);
        avformat_close_input(&fc);
        return 0;
    }

    int decodable = 0;
    for (unsigned i = 0; i < fc->nb_streams && i < MAXS; i++) {
        AVStream *st = fc->streams[i];
        AVCodecParameters *p = st->codecpar;
        Stream *s = &S[i];
        s->st = st;
        if (p->codec_type != AVMEDIA_TYPE_VIDEO && p->codec_type != AVMEDIA_TYPE_AUDIO) continue;
        if (st->disposition & AV_DISPOSITION_ATTACHED_PIC) continue;
        const AVCodec *c = avcodec_find_decoder(p->codec_id);
        if (!c) { s->note = "no_decoder"; continue; }
        AVCodecContext *ctx = avcodec_alloc_context3(c);
        if (!ctx || avcodec_parameters_to_context(ctx, p) < 0) { s->note = "cannot_open"; avcodec_free_context(&ctx); continue; }
        ctx->pkt_timebase = st->time_base;
        if (p->codec_type == AVMEDIA_TYPE_VIDEO) {
            ctx->thread_count = 0;                                   /* one thread per core */
            ctx->thread_type = FF_THREAD_FRAME | FF_THREAD_SLICE;
            /* the in-loop deblocking filter only smooths a decoded picture and cannot find errors: skipping it
               makes H.264 / HEVC checks faster without changing what is checked in the coded data */
            if (p->codec_id == AV_CODEC_ID_H264 || p->codec_id == AV_CODEC_ID_HEVC) ctx->skip_loop_filter = AVDISCARD_ALL;
        } else {
            ctx->thread_count = 1;
        }
        if ((r = avcodec_open2(ctx, c, NULL)) < 0) {
            s->note = "cannot_open";
            add_msg("stream %u: cannot open the %s decoder: %s", i, c->name, av_err2str(r));
            avcodec_free_context(&ctx);
            continue;
        }
        s->ctx = ctx;
        s->used = 1;
        decodable++;
    }
    if (!decodable) {
        add_msg("no picture or sound stream that can be decoded");
        print_done(fc, size, 0, 0, 0, (av_gettime_relative() - t0) / 1e6, &ok);
        avformat_close_input(&fc);
        return 2;
    }

    AVPacket *pkt = av_packet_alloc();
    AVFrame *frm = av_frame_alloc();
    int64_t read_errors = 0, last_progress = 0;
    int consecutive = 0;
    for (;;) {
        if (g_stop) break;
        r = av_read_frame(fc, pkt);
        if (r == AVERROR_EOF) break;
        if (r < 0) {
            if (r == AVERROR(EAGAIN)) { av_usleep(1000); continue; }
            read_errors++;
            add_msg("read error: %s", av_err2str(r));
            if (++consecutive > 50 || avio_feof(fc->pb)) break;
            continue;
        }
        consecutive = 0;
        Stream *s = pkt->stream_index >= 0 && pkt->stream_index < MAXS ? &S[pkt->stream_index] : NULL;
        if (!s || !s->used) { av_packet_unref(pkt); continue; }
        double t = seconds(pkt->pts != AV_NOPTS_VALUE ? pkt->pts : pkt->dts, s->st->time_base);
        if (s->st->start_time != AV_NOPTS_VALUE && !isnan(t)) t -= seconds(s->st->start_time, s->st->time_base);
        pthread_mutex_lock(&g_lock);
        if (!isnan(t)) g_now = t;
        pthread_mutex_unlock(&g_lock);
        s->packets++;
        if (pkt->flags & AV_PKT_FLAG_CORRUPT) {
            s->corrupt_packets++;
            if (s->corrupt_packets == 1) add_msg("stream %d: incomplete packet (the file ends inside it)", pkt->stream_index);
            note_error(s, t);
        }
        r = avcodec_send_packet(s->ctx, pkt);
        if (r < 0 && r != AVERROR(EAGAIN) && r != AVERROR_EOF) {
            add_msg("stream %d: %s", pkt->stream_index, av_err2str(r));
            note_error(s, t);
        }
        drain(s, frm);
        av_packet_unref(pkt);
        int64_t now = av_gettime_relative();
        if (now - last_progress >= 500000) {
            last_progress = now;
            int64_t pos = avio_tell(fc->pb);
            fputs("{\"event\":\"progress\",\"fraction\":", stdout);
            jnum(size > 0 && pos >= 0 ? (double)(pos > size ? size : pos) / (double)size : NAN);
            fputs(",\"seconds\":", stdout); jnum(t);
            fputs("}\n", stdout);
        }
    }
    int stopped = g_stop ? 1 : 0;
    if (!stopped) {
        for (unsigned i = 0; i < fc->nb_streams && i < MAXS; i++) {
            if (!S[i].used) continue;
            avcodec_send_packet(S[i].ctx, NULL);
            drain(&S[i], frm);
        }
    }
    print_done(fc, size, 0, stopped, read_errors, (av_gettime_relative() - t0) / 1e6, &ok);
    for (unsigned i = 0; i < MAXS; i++) if (S[i].ctx) avcodec_free_context(&S[i].ctx);
    av_frame_free(&frm);
    av_packet_free(&pkt);
    avformat_close_input(&fc);
    return stopped ? 3 : ok ? 0 : 1;
}
