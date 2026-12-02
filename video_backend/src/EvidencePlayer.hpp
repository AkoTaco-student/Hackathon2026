#pragma once

#include "media/MediaSession.hpp"

#include <QElapsedTimer>
#include <QObject>
#include <QPointer>
#include <QString>
#include <QUrl>
#include <QVideoSink>
#include <QtQml/qqmlregistration.h>

// QML-facing evidence player built on the FFmpeg demux/decode/render pipeline.
//
//   import SentinelMedia
//   VideoOutput { id: out }
//   EvidencePlayer { source: "/path/to/clip.mp4"; videoSink: out.videoSink }
//
// Plays video files (looping by default) and still images (JPEG XL, PNG, ...)
// through the same path, so every evidence item the dashboard shows is
// decoded by this backend.
class EvidencePlayer : public QObject
{
    Q_OBJECT
    QML_ELEMENT

    Q_PROPERTY(QString source READ source WRITE setSource NOTIFY sourceChanged)
    Q_PROPERTY(QVideoSink* videoSink READ videoSink WRITE setVideoSink NOTIFY videoSinkChanged)
    Q_PROPERTY(bool loops READ loops WRITE setLoops NOTIFY loopsChanged)
    Q_PROPERTY(bool autoPlay READ autoPlay WRITE setAutoPlay NOTIFY autoPlayChanged)
    Q_PROPERTY(bool playing READ playing NOTIFY stateChanged)
    Q_PROPERTY(QString status READ status NOTIFY stateChanged)
    Q_PROPERTY(QString errorString READ errorString NOTIFY stateChanged)
    Q_PROPERTY(int videoWidth READ videoWidth NOTIFY mediaInfoChanged)
    Q_PROPERTY(int videoHeight READ videoHeight NOTIFY mediaInfoChanged)
    Q_PROPERTY(bool stillImage READ stillImage NOTIFY mediaInfoChanged)
    Q_PROPERTY(QString codecName READ codecName NOTIFY mediaInfoChanged)
    Q_PROPERTY(QString containerName READ containerName NOTIFY mediaInfoChanged)
    Q_PROPERTY(double durationSeconds READ durationSeconds NOTIFY mediaInfoChanged)
    Q_PROPERTY(double nominalFrameRate READ nominalFrameRate NOTIFY mediaInfoChanged)
    Q_PROPERTY(double positionSeconds READ positionSeconds NOTIFY positionChanged)
    Q_PROPERTY(double presentedFps READ presentedFps NOTIFY positionChanged)
    Q_PROPERTY(int framesPresented READ framesPresented NOTIFY positionChanged)

public:
    explicit EvidencePlayer(QObject* parent = nullptr);
    ~EvidencePlayer() override;

    QString source() const { return m_source; }
    void setSource(const QString& source);
    QVideoSink* videoSink() const { return m_sink; }
    void setVideoSink(QVideoSink* sink);
    bool loops() const { return m_loops; }
    void setLoops(bool loops);
    bool autoPlay() const { return m_autoPlay; }
    void setAutoPlay(bool autoPlay);

    bool playing() const { return m_status == QLatin1String("playing"); }
    QString status() const { return m_status; }
    QString errorString() const { return m_error; }
    int videoWidth() const { return m_info.width; }
    int videoHeight() const { return m_info.height; }
    bool stillImage() const { return m_info.stillImage; }
    QString codecName() const { return m_info.codecName; }
    QString containerName() const { return m_info.containerName; }
    double durationSeconds() const { return m_info.durationSeconds; }
    double nominalFrameRate() const { return m_info.frameRate; }
    double positionSeconds() const { return m_position; }
    double presentedFps() const { return m_fps; }
    int framesPresented() const { return m_frames; }

    Q_INVOKABLE void play();
    Q_INVOKABLE void stop();
    Q_INVOKABLE void restart();

signals:
    void sourceChanged();
    void videoSinkChanged();
    void loopsChanged();
    void autoPlayChanged();
    void stateChanged();
    void mediaInfoChanged();
    void positionChanged();
    void ended();

private:
    void setStatus(const QString& status, const QString& error = QString());
    void onFramePresented(double pts);
    static QString toLocalPathOrUrl(const QString& source);

    MediaSession m_session;
    QPointer<QVideoSink> m_sink;
    MediaStreamInfo m_info;
    QString m_source;
    QString m_status = QStringLiteral("idle");
    QString m_error;
    bool m_loops = true;
    bool m_autoPlay = true;
    bool m_haveFirstPts = false;
    double m_firstPts = 0.0;
    double m_position = 0.0;
    double m_fps = 0.0;
    int m_frames = 0;
    int m_framesInWindow = 0;
    QElapsedTimer m_fpsWindow;
};
