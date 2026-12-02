#pragma once

#include "media/MediaTypes.hpp"
#include "media/PacketQueue.hpp"

#include <QObject>
#include <QString>
#include <atomic>
#include <cstdint>

extern "C" {
#include <libavformat/avformat.h>
}

// Reads packets from a file/URL in its own thread and paces them in real time
// (DTS based) into the video packet queue. Loops at EOF when looping is on.
class Demuxer : public QObject
{
    Q_OBJECT

public:
    explicit Demuxer(PacketQueue* videoQueue, QObject* parent = nullptr);
    ~Demuxer() override;

    bool open(const QString& url);
    void run();
    void requestStop();

    bool abort() const noexcept { return m_abort.load(std::memory_order_acquire); }

    void setLooping(bool loop) { m_loop.store(loop, std::memory_order_release); }
    void setPacingStartUs(int64_t us) { m_externalStartUs.store(us, std::memory_order_release); }

    const MediaStreamInfo&   streamInfo() const;
    const AVCodecParameters* videoCodecParameters() const;

signals:
    void loopReset();     // emitted (from the demux thread) after an EOF seek
    void endOfStream();   // EOF reached with looping disabled
    void finished();      // terminal error (not emitted after a clean endOfStream or stop)
    void error(const QString& message);

private:
    static int interruptCallback(void* opaque);
    void       pacePacket(const AVPacket* packet);
    bool       seekToStart();

    PacketQueue*     m_videoQueue    = nullptr;
    AVFormatContext* m_formatContext = nullptr;
    MediaStreamInfo  m_streamInfo;

    std::atomic_bool     m_abort{false};
    std::atomic_bool     m_loop{true};
    std::atomic<int64_t> m_externalStartUs{-1};
    std::atomic<int64_t> m_lastVideoPacketUs{0};
    bool                 m_reachedEnd = false;

    bool    m_havePacingOrigin = false;
    int64_t m_pacingStartUs    = 0;
    double  m_pacingStartPts   = 0.0;
};
