import QtQuick
import QtMultimedia
import LyricFlow 1.0

Item {
    id: backdrop
    clip: true
    readonly property bool shouldPlay: !!parent && parent.shouldPlay
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software
    readonly property bool showingVideo: !!player && player.hasVideo && player.error === MediaPlayer.NoError
                                         && (!software || (!!softwareFrame && softwareFrame.hasFrame))

    onShouldPlayChanged: {
        if (shouldPlay)
            player.play()
        else if (player.playbackState === MediaPlayer.PlayingState)
            player.pause()
    }

    MediaPlayer {
        id: player
        objectName: "albumVideoPlayer"
        source: backdrop.parent ? backdrop.parent.videoSource : ""
        videoOutput: output
        loops: MediaPlayer.Infinite
        onSourceChanged: if (backdrop.shouldPlay) play()
        Component.onCompleted: if (backdrop.shouldPlay) play()
    }

    Item {
        id: videoLayer
        anchors.fill: parent
        visible: backdrop.showingVideo && !backdrop.software
        VideoOutput {
            id: output
            anchors.fill: parent
            fillMode: VideoOutput.PreserveAspectCrop
        }
    }
    SoftwareVideoFrame {
        id: softwareFrame
        anchors.fill: parent
        visible: backdrop.showingVideo && backdrop.software
        sink: backdrop.software && supported && output ? output.videoSink : null
    }
}
