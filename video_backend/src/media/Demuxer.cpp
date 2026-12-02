#include "media/Demuxer.hpp"

#include <QDebug>
#include <cstring>
#include <limits>

extern "C" {
#include <libavcodec/avcodec.h>
#include <libavutil/dict.h>
#include <libavutil/error.h>
#include <libavutil/time.h>
}

namespace {

QString ffmpegError(int err)
{
    char buf[AV_ERROR_MAX_STRING_SIZE]{};
    av_strerror(err, buf, sizeof(buf));
    return QString::fromUtf8(buf);
}

constexpr int64_t kStallTimeoutUs = 5'000'000;

} // namespace

Demuxer::Demuxer(PacketQueue* videoQueue, QObject* parent)
    : QObject(parent), m_videoQueue(videoQueue) {}

Demuxer::~Demuxer()
{
    requestStop();
    if (m_formatContext)
        avformat_close_input(&m_formatContext);
}

int Demuxer::interruptCallback(void* opaque)
{
    auto* self = static_cast<Demuxer*>(opaque);
    if (!self || self->abort())
        return 1;
    const int64_t last = self->m_lastVideoPacketUs.load(std::memory_order_relaxed);
    return last > 0 && av_gettime_relative() - last >= kStallTimeoutUs ? 1 : 0;
}

bool Demuxer::open(const QString& url)
{
    m_abort.store(false, std::memory_order_release);
    m_reachedEnd = false;
    m_havePacingOrigin = false;
    m_pacingStartUs = 0;
    m_pacingStartPts = 0.0;
    m_streamInfo = {};
    m_lastVideoPacketUs.store(av_gettime_relative(), std::memory_order_relaxed);

    if (m_formatContext)
        avformat_close_input(&m_formatContext);

    m_formatContext = avformat_alloc_context();
    if (!m_formatContext) {
        emit error(QStringLiteral("Failed to allocate AVFormatContext"));
        return false;
    }
    m_formatContext->interrupt_callback.callback = &Demuxer::interruptCallback;
    m_formatContext->interrupt_callback.opaque = this;

    AVDictionary* opts = nullptr;
    av_dict_set(&opts, "rw_timeout", "3000000", 0);
    av_dict_set(&opts, "probesize", "10000000", 0);
    av_dict_set(&opts, "analyzeduration", "5000000", 0);

    const QByteArray encodedUrl = url.toUtf8();
    const int ret = avformat_open_input(&m_formatContext, encodedUrl.constData(), nullptr, &opts);
    av_dict_free(&opts);
    if (ret < 0) {
        emit error(QStringLiteral("Cannot open %1: %2").arg(url, ffmpegError(ret)));
        avformat_close_input(&m_formatContext);
        return false;
    }

    // Evidence files are local and short: probing is cheap and gives reliable
    // dimensions/duration for still images (JPEG XL, PNG) and MP4 previews.
    if (avformat_find_stream_info(m_formatContext, nullptr) < 0)
        qWarning() << "[media] avformat_find_stream_info failed; continuing with container defaults";

    const int vi = av_find_best_stream(m_formatContext, AVMEDIA_TYPE_VIDEO, -1, -1, nullptr, 0);
    if (vi < 0) {
        emit error(QStringLiteral("No usable video/image stream in %1").arg(url));
        avformat_close_input(&m_formatContext);
        return false;
    }

    AVStream* s = m_formatContext->streams[vi];
    m_streamInfo.videoStreamIndex = vi;
    m_streamInfo.videoTimeBase = s->time_base;
    m_streamInfo.width = s->codecpar->width;
    m_streamInfo.height = s->codecpar->height;
    m_streamInfo.codecName = QString::fromUtf8(avcodec_get_name(s->codecpar->codec_id));
    const char* formatName = m_formatContext->iformat ? m_formatContext->iformat->name : nullptr;
    m_streamInfo.containerName = formatName ? QString::fromUtf8(formatName) : QString();
    m_streamInfo.stillImage = formatName
        && (std::strncmp(formatName, "image", 5) == 0 || std::strstr(formatName, "_pipe") != nullptr);
    if (m_formatContext->duration > 0 && !m_streamInfo.stillImage)
        m_streamInfo.durationSeconds = static_cast<double>(m_formatContext->duration) / AV_TIME_BASE;
    if (s->avg_frame_rate.num > 0 && s->avg_frame_rate.den > 0)
        m_streamInfo.frameRate = av_q2d(s->avg_frame_rate);
    return true;
}

bool Demuxer::seekToStart()
{
    const int seekRet = avformat_seek_file(m_formatContext, -1, std::numeric_limits<int64_t>::min(), 0,
                                           std::numeric_limits<int64_t>::max(), AVSEEK_FLAG_BACKWARD);
    if (seekRet < 0) {
        emit error(QStringLiteral("Seek to start failed: %1").arg(ffmpegError(seekRet)));
        return false;
    }
    m_videoQueue->resetForLoop();
    m_havePacingOrigin = false;
    m_lastVideoPacketUs.store(av_gettime_relative(), std::memory_order_relaxed);
    emit loopReset();
    return true;
}

void Demuxer::run()
{
    if (!m_formatContext) {
        emit error(QStringLiteral("Demuxer::run called without an open input"));
        emit finished();
        return;
    }
    AVPacket* pkt = av_packet_alloc();
    if (!pkt) {
        emit error(QStringLiteral("Failed to allocate packet"));
        emit finished();
        return;
    }

    const bool isImage = m_streamInfo.stillImage;
    while (!abort()) {
        const int ret = av_read_frame(m_formatContext, pkt);

        if (ret == AVERROR_EOF) {
            if (isImage) {
                // A still image is a single packet: tell the decoder to drain,
                // then idle until stopped so the frame stays on screen.
                m_videoQueue->finish();
                while (!abort())
                    av_usleep(100000);
                break;
            }
            if (!m_loop.load(std::memory_order_acquire)) {
                m_videoQueue->finish();
                m_reachedEnd = true;
                emit endOfStream();
                break;
            }
            if (!seekToStart())
                break;
            continue;
        }

        if (ret < 0) {
            if (abort())
                break;
            emit error(QStringLiteral("av_read_frame failed (%1): %2 - restarting from the beginning")
                           .arg(ret).arg(ffmpegError(ret)));
            if (seekToStart()) {
                av_usleep(100000);
                continue;
            }
            break;
        }

        pacePacket(pkt);
        if (!abort() && pkt->stream_index == m_streamInfo.videoStreamIndex) {
            m_lastVideoPacketUs.store(av_gettime_relative(), std::memory_order_relaxed);
            m_videoQueue->push(pkt);
        }
        av_packet_unref(pkt);
    }

    av_packet_free(&pkt);
    if (!abort() && !m_reachedEnd)
        emit finished();
}

void Demuxer::pacePacket(const AVPacket* pkt)
{
    if (!pkt || !m_formatContext || abort() || m_streamInfo.stillImage)
        return;
    if (pkt->stream_index < 0 || pkt->stream_index >= static_cast<int>(m_formatContext->nb_streams))
        return;

    const AVStream* stream = m_formatContext->streams[pkt->stream_index];
    // Pacing follows DTS for reordered codecs such as H.264; presentation order
    // is restored in the decoder via best_effort_timestamp.
    const int64_t ts = pkt->dts != AV_NOPTS_VALUE ? pkt->dts : pkt->pts;
    if (ts == AV_NOPTS_VALUE)
        return;
    const double ptsSeconds = ts * av_q2d(stream->time_base);

    if (!m_havePacingOrigin) {
        m_havePacingOrigin = true;
        const int64_t ext = m_externalStartUs.exchange(-1, std::memory_order_acq_rel);
        m_pacingStartUs = ext >= 0 ? ext : av_gettime_relative();
        m_pacingStartPts = ptsSeconds;
        return;
    }

    const int64_t targetUs = m_pacingStartUs + static_cast<int64_t>((ptsSeconds - m_pacingStartPts) * 1000000.0);
    while (!abort()) {
        const int64_t remaining = targetUs - av_gettime_relative();
        if (remaining <= 0)
            break;
        // Keep the stall watchdog quiet while we intentionally wait.
        m_lastVideoPacketUs.store(av_gettime_relative(), std::memory_order_relaxed);
        av_usleep(static_cast<unsigned int>(remaining < 5000 ? remaining : 5000));
    }
}

void Demuxer::requestStop()
{
    m_abort.store(true, std::memory_order_release);
    if (m_videoQueue)
        m_videoQueue->abort();
}

const MediaStreamInfo& Demuxer::streamInfo() const { return m_streamInfo; }

const AVCodecParameters* Demuxer::videoCodecParameters() const
{
    if (!m_formatContext || m_streamInfo.videoStreamIndex < 0)
        return nullptr;
    return m_formatContext->streams[m_streamInfo.videoStreamIndex]->codecpar;
}
