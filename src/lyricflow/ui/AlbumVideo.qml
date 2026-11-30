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
    Loader {
        id: topBlur
        objectName: "artworkTopBlur"
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        height: parent.height * 0.58
        // Sigma is in logical pixels. The midpoint applies a 30 px blur.
        readonly property real sigma: backdrop.parent ? 60 * backdrop.parent.progressiveBlurStrength : 0
        active: backdrop.showingVideo && !backdrop.software && !!backdrop.parent
                && !!backdrop.parent.progressiveBlur && sigma > 0 && width > 0 && height > 0
        sourceComponent: Item {
            ShaderEffectSource {
                id: blurInput
                visible: false
                sourceItem: videoLayer
                sourceRect: Qt.rect(0, 0, topBlur.width, topBlur.height)
                textureSize: Qt.size(Math.max(1, Math.ceil(topBlur.width / 4)),
                                     Math.max(1, Math.ceil(topBlur.height / 4)))
            }
            ShaderEffect {
                id: horizontalBlur
                visible: false
                width: blurInput.textureSize.width
                height: blurInput.textureSize.height
                layer.enabled: true
                layer.smooth: true

                property var source: blurInput
                property vector2d texelStep: Qt.vector2d(1 / width, 0)
                property real sigma: topBlur.sigma * width / topBlur.width
                property real feather: 0
                fragmentShader: "ArtworkBlur.frag.qsb"
            }
            ShaderEffect {
                anchors.fill: parent
                layer.enabled: true
                layer.smooth: true
                layer.textureSize: blurInput.textureSize

                property var source: horizontalBlur
                property vector2d texelStep: Qt.vector2d(0, 1 / blurInput.textureSize.height)
                property real sigma: topBlur.sigma * blurInput.textureSize.height / topBlur.height
                property real feather: 1
                fragmentShader: "ArtworkBlur.frag.qsb"
            }
        }
    }
    SoftwareVideoFrame {
        id: softwareFrame
        anchors.fill: parent
        visible: backdrop.showingVideo && backdrop.software
        sink: backdrop.software && supported && output ? output.videoSink : null
    }
}
