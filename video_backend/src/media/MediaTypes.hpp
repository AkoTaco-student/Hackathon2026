#pragma once

#include <QMetaType>
#include <QString>
#include <QVideoFrame>

extern "C" {
#include <libavutil/rational.h>
}

struct MediaStreamInfo
{
    int videoStreamIndex = -1;
    AVRational videoTimeBase{1, 1};

    int width = 0;
    int height = 0;
    bool stillImage = false;

    QString codecName;          // e.g. "h264", "jpegxl"
    QString containerName;      // e.g. "mov,mp4,m4a,3gp,3g2,mj2", "image2"
    double durationSeconds = 0; // 0 when unknown / still image
    double frameRate = 0;       // nominal (avg_frame_rate), 0 when unknown
};

// Decoded frame: QVideoFrame wraps the QImage via implicit sharing.
// The decoder re-uses a fixed pool of QImage buffers; a frame must be released
// by the renderer/sink before that slot can be reused.
struct DecodedVideoFrame
{
    QVideoFrame frame;
    double      ptsSeconds = 0.0;
};

Q_DECLARE_METATYPE(DecodedVideoFrame)
