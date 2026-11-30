import QtQuick

Item {
    id: blur
    required property Item backdrop
    required property real sigma
    required property color tint

    ShaderEffectSource {
        id: input
        visible: false
        sourceItem: blur.backdrop
        sourceRect: Qt.rect(0, 0, blur.width, blur.height)
        textureSize: Qt.size(Math.max(1, Math.ceil(blur.width / 4)),
                             Math.max(1, Math.ceil(blur.height / 4)))
        smooth: true
    }

    ShaderEffect {
        id: horizontal
        visible: false
        width: input.textureSize.width
        height: input.textureSize.height
        layer.enabled: true
        layer.smooth: true
        layer.textureSize: input.textureSize

        property var source: input
        property vector2d texelStep: Qt.vector2d(1 / width, 0)
        property real sigma: blur.sigma * width / Math.max(1, blur.width)
        property real feather: 0
        fragmentShader: "ArtworkBlur.frag.qsb"
    }

    ShaderEffect {
        anchors.fill: parent
        layer.enabled: true
        layer.smooth: true
        layer.textureSize: input.textureSize

        property var source: horizontal
        property vector2d texelStep: Qt.vector2d(0, 1 / input.textureSize.height)
        property real sigma: blur.sigma * input.textureSize.height / Math.max(1, blur.height)
        property real feather: 1
        fragmentShader: "ArtworkBlur.frag.qsb"
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.rgba(blur.tint.r, blur.tint.g, blur.tint.b, 0.18) }
            GradientStop { position: 0.45; color: Qt.rgba(blur.tint.r, blur.tint.g, blur.tint.b, 0.07) }
            GradientStop { position: 1.0; color: Qt.rgba(blur.tint.r, blur.tint.g, blur.tint.b, 0) }
        }
    }
}
