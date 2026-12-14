// Copyright 2026 Google LLC
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

import AVFoundation
import CoreGraphics
import CoreText
import Foundation
import ImageIO

struct CursorSpec: Codable {
    let enabled: Bool
    let from_x: Double
    let from_y: Double
    let to_x: Double
    let to_y: Double
    let move_start_offset: Double
    let move_duration: Double
    let click_at_offset: Double
}

struct HighlightSpec: Codable {
    let enabled: Bool
    let x: Double
    let y: Double
    let w: Double
    let h: Double
    let start_offset: Double
    let duration: Double
}

struct VisualSegment: Codable {
    let beat_id: String
    let scene_index: Int
    let start_sec: Double
    let end_sec: Double
    let frame_before_path: String
    let frame_after_path: String
    let switch_offset_sec: Double
    let cursor: CursorSpec
    let highlight: HighlightSpec
    let persona_badge: String
    let pill_tag: String
    let pill_title: String
    let pill_subtitle: String
    let pill_position: String
}

struct VisualTimeline: Codable {
    let fps: Int
    let total_duration_sec: Double
    let audio_m4a_path: String
    let segments: [VisualSegment]
}

func clamp(_ v: Double, _ lo: Double, _ hi: Double) -> Double {
    return min(max(v, lo), hi)
}

func easeInOutCubic(_ t: Double) -> Double {
    let x = clamp(t, 0.0, 1.0)
    return x < 0.5 ? 4.0 * x * x * x : 1.0 - pow(-2.0 * x + 2.0, 3.0) / 2.0
}

func easeOutCubic(_ t: Double) -> Double {
    let x = clamp(t, 0.0, 1.0)
    return 1.0 - pow(1.0 - x, 3.0)
}

class ImageCache {
    private var cache: [String: CGImage] = [:]
    private let targetW: Int
    private let targetH: Int

    init(width: Int, height: Int) {
        self.targetW = width
        self.targetH = height
    }

    func get(_ path: String) -> CGImage? {
        if let existing = cache[path] {
            return existing
        }
        let url = URL(fileURLWithPath: path)
        guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
              let raw = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
            return nil
        }
        // Pre-scale once to exact target canvas dimensions so per-frame blits are instant
        let colorSpace = CGColorSpaceCreateDeviceRGB()
        let bitmapInfo = CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
        guard let ctx = CGContext(
            data: nil,
            width: targetW,
            height: targetH,
            bitsPerComponent: 8,
            bytesPerRow: targetW * 4,
            space: colorSpace,
            bitmapInfo: bitmapInfo
        ) else {
            return raw
        }
        ctx.interpolationQuality = .high
        ctx.draw(raw, in: CGRect(x: 0, y: 0, width: targetW, height: targetH))
        let scaled = ctx.makeImage() ?? raw
        if cache.count > 16 {
            cache.removeAll(keepingCapacity: true)
        }
        cache[path] = scaled
        return scaled
    }
}

func makeFont(name: String, fallback: String, size: CGFloat, bold: Bool = false) -> CTFont {
    let traits: [CFString: Any] = bold ? [kCTFontWeightTrait: 0.4] : [:]
    let attrs: [CFString: Any] = [
        kCTFontFamilyNameAttribute: name,
        kCTFontTraitsAttribute: traits
    ]
    let desc = CTFontDescriptorCreateWithAttributes(attrs as CFDictionary)
    return CTFontCreateWithFontDescriptor(desc, size, nil)
}

func measureLine(_ text: String, font: CTFont, color: CGColor) -> (CTLine, CGFloat, CGFloat, CGFloat) {
    let attrs: [CFString: Any] = [
        kCTFontAttributeName: font,
        kCTForegroundColorAttributeName: color
    ]
    let attrStr = CFAttributedStringCreate(nil, text as CFString, attrs as CFDictionary)!
    let line = CTLineCreateWithAttributedString(attrStr)
    var ascent: CGFloat = 0
    var descent: CGFloat = 0
    var leading: CGFloat = 0
    let width = CGFloat(CTLineGetTypographicBounds(line, &ascent, &descent, &leading))
    return (line, width, ascent, descent)
}

func drawRoundedRect(_ ctx: CGContext, rect: CGRect, radius: CGFloat, fill: CGColor, stroke: CGColor? = nil, lineWidth: CGFloat = 1.0) {
    let path = CGPath(roundedRect: rect, cornerWidth: radius, cornerHeight: radius, transform: nil)
    ctx.saveGState()
    ctx.addPath(path)
    ctx.setFillColor(fill)
    ctx.fillPath()
    if let sc = stroke {
        ctx.addPath(path)
        ctx.setStrokeColor(sc)
        ctx.setLineWidth(lineWidth)
        ctx.strokePath()
    }
    ctx.restoreGState()
}

func drawMacPointer(_ ctx: CGContext, tipX: CGFloat, tipY: CGFloat, scale: CGFloat, pressed: Bool) {
    let s = scale * (pressed ? 0.90 : 1.0)
    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 2.0 * s, height: -3.0 * s), blur: 7.0 * s, color: CGColor(red: 0, green: 0, blue: 0, alpha: 0.42))

    // Classic macOS pointer arrow vertices relative to tip (0,0) with +Y downward converted to CG (-Y)
    let pts: [(CGFloat, CGFloat)] = [
        (0, 0),
        (0, -26 * s),
        (6.2 * s, -20.2 * s),
        (10.8 * s, -29.8 * s),
        (15.2 * s, -27.7 * s),
        (10.6 * s, -18.2 * s),
        (18.5 * s, -18.2 * s)
    ]

    let path = CGMutablePath()
    path.move(to: CGPoint(x: tipX + pts[0].0, y: tipY + pts[0].1))
    for i in 1..<pts.count {
        path.addLine(to: CGPoint(x: tipX + pts[i].0, y: tipY + pts[i].1))
    }
    path.closeSubpath()

    ctx.addPath(path)
    ctx.setFillColor(CGColor(red: 0.07, green: 0.09, blue: 0.14, alpha: 0.98))
    ctx.fillPath()

    ctx.addPath(path)
    ctx.setStrokeColor(CGColor(red: 1.0, green: 1.0, blue: 1.0, alpha: 0.98))
    ctx.setLineWidth(2.1 * s)
    ctx.setLineJoin(.round)
    ctx.strokePath()
    ctx.restoreGState()
}

func drawClickRipple(_ ctx: CGContext, x: CGFloat, y: CGFloat, progress: Double, scale: CGFloat) {
    let p = clamp(progress, 0.0, 1.0)
    let eased = easeOutCubic(p)
    let r1 = CGFloat(10.0 + 38.0 * eased) * scale
    let alpha1 = CGFloat(1.0 - p) * 0.78
    ctx.saveGState()
    ctx.setStrokeColor(CGColor(red: 0.15, green: 0.49, blue: 0.96, alpha: alpha1))
    ctx.setLineWidth(3.2 * scale)
    ctx.strokeEllipse(in: CGRect(x: x - r1, y: y - r1, width: r1 * 2, height: r1 * 2))

    let r2 = CGFloat(5.0 + 22.0 * eased) * scale
    ctx.setFillColor(CGColor(red: 0.23, green: 0.56, blue: 0.98, alpha: alpha1 * 0.28))
    ctx.fillEllipse(in: CGRect(x: x - r2, y: y - r2, width: r2 * 2, height: r2 * 2))
    ctx.restoreGState()
}

func drawGlassmorphicPill(
    _ ctx: CGContext,
    tag: String,
    title: String,
    subtitle: String,
    position: String,
    alpha: Double,
    canvasW: CGFloat,
    canvasH: CGFloat,
    scale: CGFloat
) {
    if tag.isEmpty && title.isEmpty {
        return
    }
    let a = CGFloat(clamp(alpha, 0.0, 1.0))
    let tagFont = makeFont(name: "Helvetica Neue", fallback: "Helvetica", size: 11.5 * scale, bold: true)
    let titleFont = makeFont(name: "Helvetica Neue", fallback: "Helvetica", size: 15.0 * scale, bold: true)
    let subFont = makeFont(name: "Helvetica Neue", fallback: "Helvetica", size: 12.5 * scale, bold: false)

    let whiteColor = CGColor(red: 0.98, green: 0.99, blue: 1.0, alpha: a)
    let subColor = CGColor(red: 0.76, green: 0.82, blue: 0.91, alpha: a)

    let (tagLine, tagW, tagAsc, tagDesc) = measureLine(tag, font: tagFont, color: whiteColor)
    let (titleLine, titleW, titleAsc, _) = measureLine(title, font: titleFont, color: whiteColor)
    let (subLine, subW, subAsc, _) = measureLine(subtitle, font: subFont, color: subColor)

    let padX = 16.0 * scale
    let padY = 12.0 * scale
    let badgePadX = 10.0 * scale
    let badgeH = (tagAsc + tagDesc) + 8.0 * scale
    let badgeW = tagW + badgePadX * 2.0
    let gapX = 13.0 * scale

    let rightColW = max(titleW, subW)
    let boxW = padX * 2.0 + badgeW + gapX + rightColW
    let boxH = max(badgeH + padY * 2.0, 56.0 * scale)

    let slideOffset = CGFloat(1.0 - easeOutCubic(alpha)) * (-14.0 * scale)
    var boxX = 34.0 * scale
    var boxY = 36.0 * scale + slideOffset
    if position == "bottom_right" {
        boxX = canvasW - boxW - 34.0 * scale
    } else if position == "top_right" {
        boxX = canvasW - boxW - 34.0 * scale
        boxY = canvasH - boxH - 72.0 * scale - slideOffset
    } else if position == "bottom_center" {
        boxX = (canvasW - boxW) / 2.0
    }

    let boxRect = CGRect(x: boxX, y: boxY, width: boxW, height: boxH)

    ctx.saveGState()
    ctx.setShadow(offset: CGSize(width: 0, height: -6.0 * scale), blur: 18.0 * scale, color: CGColor(red: 0.02, green: 0.04, blue: 0.10, alpha: 0.42 * a))
    drawRoundedRect(
        ctx,
        rect: boxRect,
        radius: 13.0 * scale,
        fill: CGColor(red: 0.06, green: 0.10, blue: 0.20, alpha: 0.93 * a),
        stroke: CGColor(red: 0.25, green: 0.48, blue: 0.88, alpha: 0.55 * a),
        lineWidth: 1.3 * scale
    )
    ctx.restoreGState()

    // Left Google-Blue tag chip
    let chipRect = CGRect(
        x: boxX + padX,
        y: boxY + (boxH - badgeH) / 2.0,
        width: badgeW,
        height: badgeH
    )
    drawRoundedRect(
        ctx,
        rect: chipRect,
        radius: 7.0 * scale,
        fill: CGColor(red: 0.10, green: 0.45, blue: 0.91, alpha: 0.98 * a)
    )

    ctx.saveGState()
    ctx.textMatrix = .identity
    ctx.textPosition = CGPoint(
        x: chipRect.minX + badgePadX,
        y: chipRect.minY + (badgeH - (tagAsc + tagDesc)) / 2.0 + tagDesc
    )
    CTLineDraw(tagLine, ctx)

    let textX = chipRect.maxX + gapX
    ctx.textPosition = CGPoint(
        x: textX,
        y: boxY + boxH - padY - titleAsc + 1.0 * scale
    )
    CTLineDraw(titleLine, ctx)

    ctx.textPosition = CGPoint(
        x: textX,
        y: boxY + padY + 2.0 * scale + (subAsc * 0.1)
    )
    CTLineDraw(subLine, ctx)
    ctx.restoreGState()
}

func renderFrameToBuffer(
    pool: CVPixelBufferPool,
    width: Int,
    height: Int,
    seg: VisualSegment,
    prevSeg: VisualSegment?,
    relSec: Double,
    imgCache: ImageCache
) -> CVPixelBuffer? {
    var pixelBufferOut: CVPixelBuffer?
    let status = CVPixelBufferPoolCreatePixelBuffer(nil, pool, &pixelBufferOut)
    guard status == kCVReturnSuccess, let pb = pixelBufferOut else {
        return nil
    }

    CVPixelBufferLockBaseAddress(pb, [])
    defer { CVPixelBufferUnlockBaseAddress(pb, []) }

    let colorSpace = CGColorSpaceCreateDeviceRGB()
    let bitmapInfo = CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
    guard let ctx = CGContext(
        data: CVPixelBufferGetBaseAddress(pb),
        width: width,
        height: height,
        bitsPerComponent: 8,
        bytesPerRow: CVPixelBufferGetBytesPerRow(pb),
        space: colorSpace,
        bitmapInfo: bitmapInfo
    ) else {
        return nil
    }

    let W = CGFloat(width)
    let H = CGFloat(height)
    let scale = W / 1920.0
    let fullRect = CGRect(x: 0, y: 0, width: W, height: H)

    ctx.setFillColor(CGColor(red: 0.04, green: 0.06, blue: 0.11, alpha: 1.0))
    ctx.fill(fullRect)

    // Choose base image (before vs after click with 0.22s dissolve)
    let imgBefore = imgCache.get(seg.frame_before_path)
    let imgAfter = imgCache.get(seg.frame_after_path)
    let switchDur = 0.22

    if seg.frame_before_path == seg.frame_after_path || relSec <= seg.switch_offset_sec {
        if let im = imgBefore {
            ctx.draw(im, in: fullRect)
        }
    } else if relSec < seg.switch_offset_sec + switchDur {
        if let im1 = imgBefore {
            ctx.draw(im1, in: fullRect)
        }
        if let im2 = imgAfter {
            ctx.saveGState()
            ctx.setAlpha(CGFloat((relSec - seg.switch_offset_sec) / switchDur))
            ctx.draw(im2, in: fullRect)
            ctx.restoreGState()
        }
    } else {
        if let im2 = imgAfter ?? imgBefore {
            ctx.draw(im2, in: fullRect)
        }
    }

    // Scene transition cross-dissolve (first 0.30s when scene_index changes)
    let sceneFadeDur = 0.30
    if let pSeg = prevSeg, pSeg.scene_index != seg.scene_index, relSec < sceneFadeDur {
        if let prevImg = imgCache.get(pSeg.frame_after_path) {
            ctx.saveGState()
            ctx.setAlpha(CGFloat(1.0 - easeInOutCubic(relSec / sceneFadeDur)))
            ctx.draw(prevImg, in: fullRect)
            ctx.restoreGState()
        }
    }

    // Animated blue focus/text-selection highlight box
    if seg.highlight.enabled && relSec >= seg.highlight.start_offset {
        let hp = clamp((relSec - seg.highlight.start_offset) / max(0.15, seg.highlight.duration), 0.0, 1.0)
        let sweep = CGFloat(easeOutCubic(hp))
        let hx = CGFloat(seg.highlight.x) * W
        let hh = CGFloat(seg.highlight.h) * H
        let hy = (1.0 - CGFloat(seg.highlight.y) - CGFloat(seg.highlight.h)) * H
        let hw = CGFloat(seg.highlight.w) * W * sweep
        let hRect = CGRect(x: hx, y: hy, width: hw, height: hh)
        drawRoundedRect(
            ctx,
            rect: hRect,
            radius: 8.0 * scale,
            fill: CGColor(red: 0.15, green: 0.49, blue: 0.96, alpha: 0.13),
            stroke: CGColor(red: 0.22, green: 0.56, blue: 0.98, alpha: 0.88),
            lineWidth: 2.2 * scale
        )
    }

    // Floating glassmorphic callout pill
    if !seg.pill_tag.isEmpty || !seg.pill_title.isEmpty {
        let pillIn = clamp((relSec - 0.15) / 0.40, 0.0, 1.0)
        let segLen = seg.end_sec - seg.start_sec
        let pillOut = clamp((segLen - relSec) / 0.30, 0.0, 1.0)
        let pillAlpha = min(pillIn, pillOut)
        if pillAlpha > 0.01 {
            drawGlassmorphicPill(
                ctx,
                tag: seg.pill_tag,
                title: seg.pill_title,
                subtitle: seg.pill_subtitle,
                position: seg.pill_position,
                alpha: pillAlpha,
                canvasW: W,
                canvasH: H,
                scale: scale
            )
        }
    }

    // Animated macOS pointer + click ripple
    if seg.cursor.enabled {
        let moveProg: Double
        if relSec <= seg.cursor.move_start_offset {
            moveProg = 0.0
        } else {
            moveProg = easeInOutCubic((relSec - seg.cursor.move_start_offset) / max(0.15, seg.cursor.move_duration))
        }
        let cx = CGFloat(seg.cursor.from_x + (seg.cursor.to_x - seg.cursor.from_x) * moveProg) * W
        let cy = CGFloat(1.0 - (seg.cursor.from_y + (seg.cursor.to_y - seg.cursor.from_y) * moveProg)) * H

        let rippleDur = 0.58
        if seg.cursor.click_at_offset > 0 && relSec >= seg.cursor.click_at_offset && relSec <= seg.cursor.click_at_offset + rippleDur {
            drawClickRipple(
                ctx,
                x: cx,
                y: cy,
                progress: (relSec - seg.cursor.click_at_offset) / rippleDur,
                scale: scale
            )
        }
        let isPressed = seg.cursor.click_at_offset > 0 && abs(relSec - seg.cursor.click_at_offset) < 0.09
        drawMacPointer(ctx, tipX: cx, tipY: cy, scale: scale, pressed: isPressed)
    }

    return pb
}

func isSegmentSettled(seg: VisualSegment, prevSeg: VisualSegment?, relSec: Double) -> Bool {
    let segLen = seg.end_sec - seg.start_sec
    if relSec < 0.65 || (segLen - relSec) < 0.35 {
        return false
    }
    if prevSeg != nil && relSec < 0.35 {
        return false
    }
    if seg.frame_before_path != seg.frame_after_path {
        if relSec >= seg.switch_offset_sec - 0.05 && relSec <= seg.switch_offset_sec + 0.30 {
            return false
        }
    }
    if seg.cursor.enabled {
        let moveEnd = seg.cursor.move_start_offset + seg.cursor.move_duration + 0.08
        let clickEnd = seg.cursor.click_at_offset > 0 ? seg.cursor.click_at_offset + 0.65 : 0.0
        if relSec <= max(moveEnd, clickEnd) {
            return false
        }
    }
    if seg.highlight.enabled {
        let hlEnd = seg.highlight.start_offset + seg.highlight.duration + 0.08
        if relSec >= seg.highlight.start_offset - 0.05 && relSec <= hlEnd {
            return false
        }
    }
    return true
}

func muxVideoAndAudio(videoURL: URL, audioURL: URL, outputURL: URL) throws {
    if FileManager.default.fileExists(atPath: outputURL.path) {
        try FileManager.default.removeItem(at: outputURL)
    }
    let comp = AVMutableComposition()
    let vAsset = AVURLAsset(url: videoURL)
    let aAsset = AVURLAsset(url: audioURL)

    guard let vSrc = vAsset.tracks(withMediaType: .video).first else {
        throw NSError(domain: "Compositor", code: 10, userInfo: [NSLocalizedDescriptionKey: "Missing video track"])
    }
    guard let aSrc = aAsset.tracks(withMediaType: .audio).first else {
        throw NSError(domain: "Compositor", code: 11, userInfo: [NSLocalizedDescriptionKey: "Missing audio track"])
    }

    let vComp = comp.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid)!
    try vComp.insertTimeRange(CMTimeRange(start: .zero, duration: vAsset.duration), of: vSrc, at: .zero)

    let aComp = comp.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid)!
    let audioDur = CMTimeMinimum(vAsset.duration, aAsset.duration)
    try aComp.insertTimeRange(CMTimeRange(start: .zero, duration: audioDur), of: aSrc, at: .zero)

    guard let exporter = AVAssetExportSession(asset: comp, presetName: AVAssetExportPresetPassthrough) else {
        throw NSError(domain: "Compositor", code: 12, userInfo: [NSLocalizedDescriptionKey: "Failed to create AVAssetExportSession"])
    }
    exporter.outputURL = outputURL
    exporter.outputFileType = .mp4
    exporter.shouldOptimizeForNetworkUse = true

    let sem = DispatchSemaphore(value: 0)
    exporter.exportAsynchronously {
        sem.signal()
    }
    sem.wait()

    if exporter.status != .completed {
        let errDesc = exporter.error?.localizedDescription ?? "Unknown mux error"
        throw NSError(domain: "Compositor", code: 13, userInfo: [NSLocalizedDescriptionKey: errDesc])
    }
}

func main() throws {
    let args = CommandLine.arguments
    guard args.count >= 6 else {
        fputs("Usage: video_compositor <visual_timeline.json> <output.mp4> <width> <height> <bitrate_bps>\n", stderr)
        exit(2)
    }

    let jsonPath = args[1]
    let outputPath = args[2]
    let width = Int(args[3]) ?? 1920
    let height = Int(args[4]) ?? 1080
    let bitrate = Int(args[5]) ?? 4_000_000

    let data = try Data(contentsOf: URL(fileURLWithPath: jsonPath))
    let timeline = try JSONDecoder().decode(VisualTimeline.self, from: data)

    let fps = timeline.fps
    let totalFrames = Int(ceil(timeline.total_duration_sec * Double(fps)))

    let tempVideoURL = URL(fileURLWithPath: outputPath + ".video_only.mp4")
    if FileManager.default.fileExists(atPath: tempVideoURL.path) {
        try FileManager.default.removeItem(at: tempVideoURL)
    }

    let writer = try AVAssetWriter(outputURL: tempVideoURL, fileType: .mp4)
    let kfInterval = width <= 1920 ? (fps * 10) : (fps * 4)
    let compressionProps: [String: Any] = [
        AVVideoAverageBitRateKey: bitrate,
        AVVideoMaxKeyFrameIntervalKey: kfInterval,
        AVVideoMaxKeyFrameIntervalDurationKey: width <= 1920 ? 10.0 : 4.0,
        AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel,
        AVVideoExpectedSourceFrameRateKey: fps
    ]
    let videoSettings: [String: Any] = [
        AVVideoCodecKey: AVVideoCodecType.h264,
        AVVideoWidthKey: width,
        AVVideoHeightKey: height,
        AVVideoCompressionPropertiesKey: compressionProps
    ]

    let writerInput = AVAssetWriterInput(mediaType: .video, outputSettings: videoSettings)
    writerInput.expectsMediaDataInRealTime = false

    let pbAttrs: [String: Any] = [
        kCVPixelBufferPixelFormatTypeKey as String: Int(kCVPixelFormatType_32BGRA),
        kCVPixelBufferWidthKey as String: width,
        kCVPixelBufferHeightKey as String: height,
        kCVPixelBufferCGImageCompatibilityKey as String: true,
        kCVPixelBufferCGBitmapContextCompatibilityKey as String: true
    ]
    let adaptor = AVAssetWriterInputPixelBufferAdaptor(
        assetWriterInput: writerInput,
        sourcePixelBufferAttributes: pbAttrs
    )

    writer.add(writerInput)
    guard writer.startWriting() else {
        throw writer.error ?? NSError(domain: "Compositor", code: 1, userInfo: nil)
    }
    writer.startSession(atSourceTime: .zero)

    guard let pool = adaptor.pixelBufferPool else {
        throw NSError(domain: "Compositor", code: 2, userInfo: [NSLocalizedDescriptionKey: "No pixelBufferPool"])
    }

    let imgCache = ImageCache(width: width, height: height)
    var segIdx = 0
    var settledBuffer: CVPixelBuffer? = nil
    var settledSegId: String = ""
    var settledPhaseAfterSwitch: Bool = false

    for f in 0..<totalFrames {
        while !writerInput.isReadyForMoreMediaData {
            Thread.sleep(forTimeInterval: 0.002)
        }
        let t = Double(f) / Double(fps)
        while segIdx + 1 < timeline.segments.count && t >= timeline.segments[segIdx].end_sec {
            segIdx += 1
        }
        let seg = timeline.segments[segIdx]
        let prevSeg: VisualSegment? = segIdx > 0 ? timeline.segments[segIdx - 1] : nil
        let relSec = max(0.0, t - seg.start_sec)
        let afterSwitch = (seg.frame_before_path == seg.frame_after_path) || (relSec > seg.switch_offset_sec + 0.30)

        let pb: CVPixelBuffer
        if isSegmentSettled(seg: seg, prevSeg: prevSeg, relSec: relSec),
           settledSegId == seg.beat_id,
           settledPhaseAfterSwitch == afterSwitch,
           let cached = settledBuffer {
            pb = cached
        } else {
            guard let rendered = renderFrameToBuffer(
                pool: pool,
                width: width,
                height: height,
                seg: seg,
                prevSeg: prevSeg,
                relSec: relSec,
                imgCache: imgCache
            ) else {
                throw NSError(domain: "Compositor", code: 3, userInfo: [NSLocalizedDescriptionKey: "Frame render failed at \(f)"])
            }
            pb = rendered
            if isSegmentSettled(seg: seg, prevSeg: prevSeg, relSec: relSec) {
                settledBuffer = rendered
                settledSegId = seg.beat_id
                settledPhaseAfterSwitch = afterSwitch
            }
        }

        let pts = CMTime(value: CMTimeValue(f), timescale: CMTimeScale(fps))
        if !adaptor.append(pb, withPresentationTime: pts) {
            throw writer.error ?? NSError(domain: "Compositor", code: 4, userInfo: [NSLocalizedDescriptionKey: "Append failed at frame \(f)"])
        }
    }

    writerInput.markAsFinished()
    let writeSem = DispatchSemaphore(value: 0)
    writer.finishWriting {
        writeSem.signal()
    }
    writeSem.wait()

    if writer.status != .completed {
        throw writer.error ?? NSError(domain: "Compositor", code: 5, userInfo: nil)
    }

    let outURL = URL(fileURLWithPath: outputPath)
    let audioURL = URL(fileURLWithPath: timeline.audio_m4a_path)
    try muxVideoAndAudio(videoURL: tempVideoURL, audioURL: audioURL, outputURL: outURL)
    try? FileManager.default.removeItem(at: tempVideoURL)

    let attrs = try FileManager.default.attributesOfItem(atPath: outputPath)
    let sizeBytes = (attrs[.size] as? NSNumber)?.int64Value ?? 0
    print("{\"status\":\"OK\",\"output\":\"\(outputPath)\",\"frames\":\(totalFrames),\"size_bytes\":\(sizeBytes)}")
}

do {
    try main()
} catch {
    fputs("ERROR: \(error.localizedDescription)\n", stderr)
    exit(1)
}
