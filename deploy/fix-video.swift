// Re-save a 1080x1920 reel so the platforms play it: exactly 30 frames per second, continuous
// audio, no B-frames, no edit lists, index at the front. macOS only.
// With a 1080x1920 COVER image, it becomes the first 0.1 s: the platforms take the first frame as
// the cover when none is chosen.
//   swift deploy/fix-video.swift INPUT.mp4 OUTPUT.mp4 [COVER.png]
import AVFoundation
import ImageIO

func picture(_ path: String) -> CVPixelBuffer {
  guard let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
        let image = CGImageSourceCreateImageAtIndex(source, 0, nil),
        image.width == 1080, image.height == 1920 else { fatalError("cover must be a 1080x1920 image") }
  var buffer: CVPixelBuffer?
  CVPixelBufferCreate(nil, 1080, 1920, kCVPixelFormatType_32BGRA, nil, &buffer)
  CVPixelBufferLockBaseAddress(buffer!, [])
  let context = CGContext(data: CVPixelBufferGetBaseAddress(buffer!), width: 1080, height: 1920, bitsPerComponent: 8,
    bytesPerRow: CVPixelBufferGetBytesPerRow(buffer!), space: CGColorSpaceCreateDeviceRGB(),
    bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)!
  context.draw(image, in: CGRect(x: 0, y: 0, width: 1080, height: 1920))
  CVPixelBufferUnlockBaseAddress(buffer!, [])
  return buffer!
}
let args = CommandLine.arguments
let cover = args.count > 3 ? picture(args[3]) : nil
let asset = AVURLAsset(url: URL(fileURLWithPath: args[1]))
let out = URL(fileURLWithPath: args[2])
let video = asset.tracks(withMediaType: .video)[0], audio = asset.tracks(withMediaType: .audio)[0]
let reader = try AVAssetReader(asset: asset)
let vOut = AVAssetReaderTrackOutput(track: video, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange])
let aOut = AVAssetReaderAudioMixOutput(audioTracks: [audio], audioSettings: [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: 44100, AVNumberOfChannelsKey: 2])
reader.add(vOut); reader.add(aOut)
let writer = try AVAssetWriter(outputURL: out, fileType: .mp4)
writer.shouldOptimizeForNetworkUse = true
let vIn = AVAssetWriterInput(mediaType: .video, outputSettings: [AVVideoCodecKey: AVVideoCodecType.h264,
  AVVideoWidthKey: 1080, AVVideoHeightKey: 1920,
  AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: 6_000_000, AVVideoMaxKeyFrameIntervalKey: 30,
    AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel, AVVideoExpectedSourceFrameRateKey: 30, AVVideoAllowFrameReorderingKey: false]])
let aIn = AVAssetWriterInput(mediaType: .audio, outputSettings: [AVFormatIDKey: kAudioFormatMPEG4AAC,
  AVSampleRateKey: 44100, AVNumberOfChannelsKey: 2, AVEncoderBitRateKey: 128000])
let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: vIn, sourcePixelBufferAttributes: nil)
writer.add(vIn); writer.add(aIn)
guard reader.startReading(), writer.startWriting() else { fatalError("cannot start") }
writer.startSession(atSourceTime: .zero)
let total = Int((video.timeRange.end.seconds * 30).rounded())
var current = vOut.copyNextSampleBuffer()!, next = vOut.copyNextSampleBuffer()
let group = DispatchGroup()
var frame = 0
group.enter()
vIn.requestMediaDataWhenReady(on: DispatchQueue(label: "v")) {
  while vIn.isReadyForMoreMediaData {
    if frame >= total { vIn.markAsFinished(); group.leave(); return }
    let t = Double(frame) / 30
    while let n = next, CMSampleBufferGetPresentationTimeStamp(n).seconds <= t { current = n; next = vOut.copyNextSampleBuffer() }
    adaptor.append(frame < 3 && cover != nil ? cover! : CMSampleBufferGetImageBuffer(current)!, withPresentationTime: CMTime(value: CMTimeValue(frame), timescale: 30))
    frame += 1
  }
}
group.enter()
aIn.requestMediaDataWhenReady(on: DispatchQueue(label: "a")) {
  while aIn.isReadyForMoreMediaData {
    guard let s = aOut.copyNextSampleBuffer() else { aIn.markAsFinished(); group.leave(); return }
    aIn.append(s)
  }
}
group.wait()
let done = DispatchSemaphore(value: 0)
writer.finishWriting { done.signal() }
done.wait()
print(writer.status == .completed ? "written \(frame) frames" : "FAILED \(String(describing: writer.error))")
guard writer.status == .completed else { exit(1) }

// Turn each moov/trak/edts box (edit list) into a same-sized "free" box, so no offsets move.
var data = try Data(contentsOf: out)
func strip(_ start: Int, _ end: Int) {
  var at = start
  while at + 8 <= end {
    let size = data[at..<at+4].reduce(0) { $0 << 8 | Int($1) }
    if size < 8 { break }
    let kind = String(decoding: data[at+4..<at+8], as: UTF8.self)
    if kind == "edts" { data.replaceSubrange(at+4..<at+8, with: Data("free".utf8)) }
    if kind == "moov" || kind == "trak" { strip(at + 8, at + size) }
    at += size
  }
}
strip(0, data.count)
try data.write(to: out)

// The writer can leave its temporary copy (OUTPUT.sb-*) next to the output.
let folder = out.deletingLastPathComponent()
for name in try FileManager.default.contentsOfDirectory(atPath: folder.path)
where name.hasPrefix(out.lastPathComponent + ".sb-") {
  try FileManager.default.removeItem(at: folder.appendingPathComponent(name))
}
