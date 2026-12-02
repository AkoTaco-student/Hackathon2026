#include "EvidencePlayer.hpp"

#include <QFileInfo>
#include <QMetaObject>

extern "C" {
#include <libavutil/time.h>
}

EvidencePlayer::EvidencePlayer(QObject* parent) : QObject(parent)
{
    connect(&m_session, &MediaSession::error, this, [this](const QString& message) {
        // Recoverable read errors are reported but playback continues (loop restart).
        if (m_status != QLatin1String("playing"))
            setStatus(QStringLiteral("error"), message);
        else {
            m_error = message;
            emit stateChanged();
        }
    });
    connect(&m_session, &MediaSession::failed, this, [this]() {
        setStatus(QStringLiteral("error"), m_error.isEmpty() ? QStringLiteral("Playback stopped unexpectedly") : m_error);
    });
    connect(&m_session, &MediaSession::endOfStream, this, [this]() {
        setStatus(QStringLiteral("ended"));
        emit ended();
    });
    connect(m_session.videoRenderer(), &VideoRenderer::framePresented, this, &EvidencePlayer::onFramePresented);
}

EvidencePlayer::~EvidencePlayer()
{
    m_session.stop();
}

QString EvidencePlayer::toLocalPathOrUrl(const QString& source)
{
    const QUrl url(source);
    if (url.isLocalFile())
        return url.toLocalFile();
    if (url.scheme().isEmpty() || QFileInfo(source).isAbsolute())
        return source;
    return source; // http(s), rtsp, ... handled by FFmpeg directly
}

void EvidencePlayer::setSource(const QString& source)
{
    if (source == m_source)
        return;
    m_source = source;
    emit sourceChanged();
    stop();
    m_info = {};
    emit mediaInfoChanged();
    if (m_source.isEmpty()) {
        setStatus(QStringLiteral("idle"));
        return;
    }
    if (m_autoPlay)
        QMetaObject::invokeMethod(this, &EvidencePlayer::play, Qt::QueuedConnection);
}

void EvidencePlayer::setVideoSink(QVideoSink* sink)
{
    if (sink == m_sink)
        return;
    m_sink = sink;
    m_session.videoRenderer()->setSink(sink);
    emit videoSinkChanged();
}

void EvidencePlayer::setLoops(bool loops)
{
    if (loops == m_loops)
        return;
    m_loops = loops;
    m_session.setLooping(loops);
    emit loopsChanged();
}

void EvidencePlayer::setAutoPlay(bool autoPlay)
{
    if (autoPlay == m_autoPlay)
        return;
    m_autoPlay = autoPlay;
    emit autoPlayChanged();
}

void EvidencePlayer::play()
{
    if (m_source.isEmpty())
        return;
    if (m_session.isPlaying())
        return;
    setStatus(QStringLiteral("loading"));
    m_session.setLooping(m_loops);
    if (!m_session.open(toLocalPathOrUrl(m_source))) {
        if (m_status != QLatin1String("error"))
            setStatus(QStringLiteral("error"), m_error.isEmpty() ? QStringLiteral("Could not open media") : m_error);
        return;
    }
    m_info = m_session.streamInfo();
    emit mediaInfoChanged();
    m_haveFirstPts = false;
    m_position = 0.0;
    m_frames = 0;
    m_framesInWindow = 0;
    m_fps = 0.0;
    m_fpsWindow.restart();
    emit positionChanged();
    m_session.setPacingStartUs(av_gettime_relative());
    m_session.play();
    setStatus(QStringLiteral("playing"));
}

void EvidencePlayer::stop()
{
    m_session.stop();
    if (m_status == QLatin1String("playing") || m_status == QLatin1String("loading"))
        setStatus(QStringLiteral("stopped"));
}

void EvidencePlayer::restart()
{
    m_session.stop();
    play();
}

void EvidencePlayer::setStatus(const QString& status, const QString& error)
{
    if (status == m_status && error == m_error)
        return;
    m_status = status;
    m_error = error;
    emit stateChanged();
}

void EvidencePlayer::onFramePresented(double pts)
{
    if (!m_haveFirstPts) {
        m_haveFirstPts = true;
        m_firstPts = pts;
    }
    if (pts < m_firstPts)   // loop restarted
        m_firstPts = pts;
    m_position = pts - m_firstPts;
    ++m_frames;
    ++m_framesInWindow;
    const qint64 elapsed = m_fpsWindow.elapsed();
    if (elapsed >= 1000) {
        m_fps = m_framesInWindow * 1000.0 / static_cast<double>(elapsed);
        m_framesInWindow = 0;
        m_fpsWindow.restart();
    }
    emit positionChanged();
}
