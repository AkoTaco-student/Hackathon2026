#pragma once

#include "media/Demuxer.hpp"
#include "media/MediaTypes.hpp"
#include "media/PacketQueue.hpp"
#include "media/VideoDecoder.hpp"
#include "media/VideoRenderer.hpp"

#include <QObject>
#include <QPointer>
#include <QThread>

// Owns one demux thread + one decode thread feeding a GUI-thread renderer.
class MediaSession : public QObject
{
    Q_OBJECT

public:
    explicit MediaSession(QObject* parent = nullptr);
    ~MediaSession() override;

    bool open(const QString& url);
    void play();
    void stop();
    void setLooping(bool loop);
    void setPacingStartUs(int64_t startUs);
    bool isOpen() const { return m_opened; }
    bool isPlaying() const { return m_playing; }
    MediaStreamInfo streamInfo() const { return m_info; }
    VideoRenderer* videoRenderer();

signals:
    void error(const QString& message);
    void failed();
    void endOfStream();

private slots:
    void onLoopReset();

private:
    PacketQueue m_videoQueue;
    QThread m_demuxThread;
    QThread m_videoThread;
    QPointer<Demuxer> m_demuxer;
    QPointer<VideoDecoder> m_videoDecoder;
    VideoRenderer m_videoRenderer;
    MediaStreamInfo m_info;
    bool m_loop = true;
    bool m_opened = false;
    bool m_playing = false;
};
