import QtQuick

Item {
    id: ambient
    objectName: "ambientGradient"
    property color background
    property var coverColors: []
    property bool light: false
    property bool motion: true
    property bool drift: false
    property var spectrumLevels: []
    property vector3d energy: Qt.vector3d(0, 0, 0)
    property real intensity: 0.24
    property real softness: 0.75
    property real phase: 0
    property int driftPeriod: 22000
    property int textureEdge: 384
    property int driftInterval: 55

    property color first: coverColors[0] || background
    property color second: coverColors[1] || first
    property color third: coverColors[2] || second
    Behavior on first { ColorAnimation { duration: ambient.motion ? 650 : 0 } }
    Behavior on second { ColorAnimation { duration: ambient.motion ? 650 : 0 } }
    Behavior on third { ColorAnimation { duration: ambient.motion ? 650 : 0 } }

    Rectangle {
        anchors.fill: parent
        color: ambient.background
    }

    component Bloom: Canvas {
        id: bloom
        required property color tint
        required property real centerX
        required property real centerY
        required property real radius

        width: 128
        height: width
        x: centerX - radius
        y: centerY - radius
        transform: Scale {
            xScale: 2 * bloom.radius / bloom.width
            yScale: 2 * bloom.radius / bloom.height
        }

        onTintChanged: requestPaint()
        onVisibleChanged: if (visible) requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            const center = width / 2
            ctx.clearRect(0, 0, width, height)
            const glow = ctx.createRadialGradient(center, center, 0, center, center, center)
            glow.addColorStop(0, tint)
            glow.addColorStop(0.44, Qt.rgba(tint.r, tint.g, tint.b, 0.52))
            glow.addColorStop(1, Qt.rgba(tint.r, tint.g, tint.b, 0))
            ctx.fillStyle = glow
            ctx.fillRect(0, 0, width, height)
        }
    }

    // Animate the bloom geometry in the scene graph. The textures only need
    // painting again when their colors change.
    Item {
        id: field
        width: ambient.textureEdge
        height: Math.round(Math.max(width * 0.375, Math.min(width, ambient.height * width / Math.max(1, ambient.width))))
        visible: ambient.intensity > 0 && ambient.coverColors.length > 0
        readonly property real strength: Math.min(1, ambient.intensity * (ambient.light ? 0.66 : 1.08))
        readonly property real baseRadius: width * (0.59 + ambient.softness * 0.24)
        readonly property real sine: Math.sin(ambient.phase)
        readonly property real cosine: Math.cos(ambient.phase)
        transform: Scale {
            xScale: ambient.width / field.width
            yScale: ambient.height / field.height
        }
        clip: true

        Bloom {
            tint: ambient.first
            centerX: field.width * (0.16 + 0.13 * field.sine + 0.22 * ambient.energy.x)
            centerY: field.height * (0.29 + 0.17 * field.cosine + 0.14 * ambient.energy.x)
            radius: field.baseRadius * (1 + 0.24 * ambient.energy.x)
            opacity: field.strength
        }

        Bloom {
            tint: ambient.second
            centerX: field.width * (0.82 + 0.15 * field.cosine - 0.19 * ambient.energy.y)
            centerY: field.height * (0.81 + 0.21 * field.sine - 0.22 * ambient.energy.y)
            radius: field.baseRadius * (0.82 + 0.18 * ambient.energy.y)
            opacity: field.strength * 0.67
        }

        Bloom {
            tint: ambient.third
            centerX: field.width * (0.58 - 0.19 * field.sine + 0.15 * ambient.energy.z)
            centerY: field.height * (-0.12 + 0.14 * field.cosine + 0.24 * ambient.energy.z)
            radius: field.baseRadius * (0.71 + 0.2 * ambient.energy.z)
            opacity: field.strength * 0.57
        }
    }

    function bandEnergy(start, end) {
        let peak = 0
        let total = 0
        for (let i = start; i < end; ++i) {
            peak = Math.max(peak, spectrumLevels[i])
            total += spectrumLevels[i]
        }
        return end > start ? 0.55 * peak + 0.45 * total / (end - start) : 0
    }

    function easeEnergy(current, target) {
        return current + (target - current) * (target > current ? 0.64 : 0.25)
    }

    Timer {
        interval: ambient.spectrumLevels.length ? 55 : ambient.driftInterval
        repeat: true
        running: ambient.drift && ambient.motion && field.visible
        onTriggered: {
            const count = ambient.spectrumLevels.length
            const low = Math.ceil(count * 0.2)
            const high = Math.ceil(count * 0.55)
            const previous = ambient.energy
            ambient.energy = Qt.vector3d(
                ambient.easeEnergy(previous.x, ambient.bandEnergy(0, low)),
                ambient.easeEnergy(previous.y, ambient.bandEnergy(low, high)),
                ambient.easeEnergy(previous.z, ambient.bandEnergy(high, count)))
            ambient.phase = (ambient.phase + Math.PI * 2 * interval / ambient.driftPeriod) % (Math.PI * 2)
        }
    }
}
