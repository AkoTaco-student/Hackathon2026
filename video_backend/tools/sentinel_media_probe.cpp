// Headless check that the FFmpeg pipeline can decode and present a file.
//   sentinel-media-probe <file> [seconds]
// Prints JSON with stream info and presented frame count; exit code 0 when at
// least one frame was presented.
#include "media/MediaSession.hpp"

#include <QCoreApplication>
#include <QGuiApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTimer>
#include <cstdio>

extern "C" {
#include <libavutil/time.h>
}

int main(int argc, char* argv[])
{
    if (qEnvironmentVariableIsEmpty("QT_QPA_PLATFORM"))
        qputenv("QT_QPA_PLATFORM", "offscreen");
    QGuiApplication app(argc, argv);
    if (argc < 2) {
        std::fprintf(stderr, "usage: sentinel-media-probe <file> [seconds]\n");
        return 2;
    }
    const double seconds = argc > 2 ? QString::fromLocal8Bit(argv[2]).toDouble() : 3.0;
    MediaSession session;
    QString lastError;
    int frames = 0;
    QObject::connect(&session, &MediaSession::error, [&](const QString& m) { lastError = m; });
    QObject::connect(session.videoRenderer(), &VideoRenderer::framePresented, [&](double) { ++frames; });
    session.setLooping(false);
    const bool opened = session.open(QString::fromLocal8Bit(argv[1]));
    if (opened) {
        session.setPacingStartUs(av_gettime_relative());
        session.play();
    }
    QTimer::singleShot(opened ? static_cast<int>(seconds * 1000) : 0, &app, &QCoreApplication::quit);
    app.exec();
    const MediaStreamInfo info = session.streamInfo();
    session.stop();
    QJsonObject out{{"file", QString::fromLocal8Bit(argv[1])}, {"opened", opened}, {"codec", info.codecName},
                    {"container", info.containerName}, {"width", info.width}, {"height", info.height},
                    {"still_image", info.stillImage}, {"duration_s", info.durationSeconds},
                    {"nominal_fps", info.frameRate}, {"frames_presented", frames},
                    {"presented_fps", info.stillImage ? 0.0 : frames / seconds}, {"error", lastError}};
    std::printf("%s\n", QJsonDocument(out).toJson(QJsonDocument::Compact).constData());
    return frames > 0 ? 0 : 1;
}
