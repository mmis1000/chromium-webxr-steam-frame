# Hardware video decoding

This build uses Steam Frame's Qualcomm Iris decoder through V4L2. The
launcher enables `AcceleratedVideoDecoder` alongside `OpenXR`. The build
selects V4L2 exclusively, so it needs no VA-API driver or backend preference
flag. Chromium retains its software decoders for fallback.

## Build settings

`build/build.sh` writes these settings on every prepare run:

```gn
use_v4l2_codec = true
use_vaapi = false
use_av1_hw_decoder = true
use_v4l2_stateless_av1_decoder = false
```

The final setting is introduced by patch 0003. It defaults to the previous
stateless behavior when V4L2 and hardware AV1 are enabled, and this recipe
overrides it for Iris. It gates the stateless delegate, request controls,
logging, test tool and advertised stateless AV1 format. Stateful `AV01`
discovery and profile mapping remain enabled. The Linux sysroot lacks the
stateless AV1 API definitions; disabling all hardware AV1 would also remove
the stateful path needed by Iris.

Patch 0002 supplies `config.coded_size()` when configuring the compressed
input queue. Iris uses those dimensions to size its session buffers and
rejects allocation when Chromium supplies `0 x 0`.

Patch 0004 recycles empty CAPTURE buffers without presenting them. Iris
returns these between AV1 display frames. Presenting their previous pixel
contents caused blinking and inflated Chromium's decoded/dropped counters.
The existing LAST-buffer handling still runs before the empty-buffer check.

## Driver requirements

On the tested SteamOS 0.5.6 installation, `/dev/video-dec0` points to
`/dev/video22`, driven by `iris_driver`. The `steamos` account can access it.
Chromium discovers numbered `/dev/video*` devices on Linux.

| Codec | Driver requirement | Validation |
|---|---|---|
| H.264 | Stock driver exposing `H264` | Chromium 156 and 157: 1080p60 hardware playback passed |
| HEVC | Driver exposing `HEVC` and a supported profile | Playback not tested |
| VP9 | Driver exposing `VP90` and a supported profile | Chromium 157: YouTube 4K stream used V4L2 in native WebXR |
| AV1 | Corrected backport exposing `AV01` and linear `NV12` | Chromium 156 hardware playback works with patch 0004; see runtime results below |

The [experimental Iris AV1 backport](https://github.com/mmis1000/steamframe-iris-av1-poc)
adds AV1 to the tested kernel `6.18.0-g83913f38113c`. Its separate build and
temporary-load instructions describe the matching kernel requirement and
rollback. This browser installer installs only Chromium and its launcher.
Loading a different driver requires restarting Chromium to refresh codec
discovery.

When the driver is absent or does not advertise AV1, Chromium selects its
dav1d software decoder. Hardware AV1 support does not remove that decoder.
A driver that advertises support and then silently stops producing frames
can stall playback: the decoder error fallback path requires an error,
and a lack of frames alone does not trigger a timeout-based software switch.
To force software decoding for a session, close Chromium and launch it with
`chromium-xr --disable-accelerated-video-decode`.

The backport's direct V4L2 tests decoded 4K60 for 120 seconds (7,200 frames)
and 8K30 for 120 seconds (3,600 frames), with no missing frames, buffer
errors or sampled-pixel mismatches. These used looped 8-bit synthetic clips.
8K60 stalled at decoder startup in that direct test. The browser results
below use a separate playback path. 10-bit/HDR and film grain remain untested.

## Vulkan playback configuration (November 25, 2026)

On SteamOS 0.5.10 preview with kernel `7.2.0-g04c7e99cb73a`, the updated stock Iris driver exposes AV1 to the existing Chromium 157.0.8103.15 build. The former ANGLE OpenGL configuration converted decoded NV12 to AR24 using a CPU LibYUV image processor; an 8K60 file advanced at roughly 0.47× speed.

The launcher now enables Vulkan for Skia and ANGLE, while explicitly disabling `VulkanFromANGLE` and `DefaultANGLEVulkan`. Separate Vulkan devices permit direct NV12 video-texture import. With `VulkanFromANGLE` enabled, direct WebGL imports failed with `Importing textures with external sampling into GL is not possible`.

The same offline AV1 clip, [NIO-zSgWkgQ](https://www.youtube.com/watch?v=NIO-zSgWkgQ), sustained 59.95 presented fps in native VR over 40.17 seconds, with two dropped frames and no buffering. Automated measurements recorded both eye views and advancing XR callbacks. No new browser binary, firmware or kernel module was required.

`AudioVideoTracks` remains experimental in Chromium 158 and is enabled through `--enable-features`. It exposes the video-track API used by browser video applications. The installed live YouTube test ran at 0.99964× speed with maximum sampled drift of 18.85 ms. It still dropped 362 of 2,418 frames; live playback is not frame-perfect 8K60. See the [full validation record](https://github.com/mmis1000/youtubeWebXr/blob/main/docs/steam-frame-8k-validation.md).

To update an existing installation, copy `frame/chromium-xr` to `~/.local/bin/chromium-xr` and restart Chromium. Keep the existing executable permission. The new launcher flags are sufficient for the tested binary.

## Validation record

The current recipe pins Chromium 158.0.8127.88. Its three decoding patches
pass application and full-stack reverse checks. Device measurements below
were recorded with Chromium 156/157; a Chromium 158 device build has not
been validated here.

- November 5, 2026: installed Chromium 157.0.8103.15 from release
  `build-41088533362` (source commit `4ef3b341d2591ea92ea81630f241a4da237b7d77`)
  on SteamOS 0.5.7, build `20261103.6153824`, kernel `7.2.0-g9a8c8ea46950`.
  The launcher no longer passes `--disable-seccomp-filter-sandbox`.
  The installed XR service reported `Seccomp: 2` and `NoNewPrivs: 1`;
  native WebXR returned both eye views over 1,257 callbacks in the combined
  codec smoke test. The runtime reported `visible-blurred`.
  Local H.264 1080p60 selected `V4L2VideoDecoder`, reported platform decoding,
  and produced 321 frames with zero drops in the post-install sample.
  YouTube `yVLssFEqKmo`, itag 315 (VP9 3840 × 2160 at 60 fps), also selected
  V4L2 and rendered in native WebXR. Its initial 10-second sample included
  synchronization seeks and 118 dropped frames out of 620; this verifies
  integration, not sustained 4K60 performance. A low-bitrate synthetic VP9
  file selected libvpx instead, so decoder selection was checked per player.
  The stock driver advertised H.264, HEVC and VP9; the AV1 sample correctly
  fell back to dav1d. The GPU process separately reported unsandboxed.
  The previous browser is retained on this test Frame at
  `/home/steamos/chromium-xr-before-157-20261105`, with its launcher at
  `/home/steamos/chromium157-upgrade-20261105/launcher-before`.
- October 26, 2026: Chromium 156.0.8071.0 with V4L2 enabled and patch 0002
  displayed 682 frames of H.264 1080p60 with zero reported drops. Media
  diagnostics identified `V4L2VideoDecoder` with platform decoding enabled.
  A YouTube stereo stream also used V4L2, and native WebXR produced both eye
  poses while playback advanced at about 60 fps in the measured sample.
- October 30, 2026: the headset was reachable with its stock driver and
  advertised H.264, HEVC and VP9. AV1 was absent, as expected after reboot.
- October 30, 2026: a complete ARM64 Chromium 156.0.8071.0 build with the
  AV1 changes was tested on the headset with the temporary Iris AV1 module.
  Hardware decoder selection succeeded, but playback stalled before the
  first frame. The measurements and output-format issue are recorded below.
- The October recipe targeted Chromium 157.0.8103.15. Its compilation and
  on-device playback are now covered by the November 5 record above.
- At the time of the October tests, all four patches applied and passed
  their reverse checks against the then-pinned 157 sources. Launcher checks preserved the WebXR and decoding
  features, a URL containing spaces and the software-decoding override.

Run `python3 build/check-patches.py` to repeat the source check. An optional
version argument checks another release. The Check recipe workflow runs
this check and shell syntax validation on pushes and pull requests.

## Chromium AV1 runtime test: October 30, 2026

The test used SteamOS 0.5.6, kernel `6.18.0-g83913f38113c`, Chromium
156.0.8071.0 and the temporary Iris AV1 backport. The browser was staged
separately from the installed browser. Media was stored on the headset to
exclude network throughput. The pinned Chromium 157 build was still
running when these results were recorded.

Hardware attempts reported `V4L2VideoDecoder` and
`kIsPlatformVideoDecoder=true` in Chromium's media diagnostics:

| AV1 input | Hardware browser result |
|---|---|
| Synthetic 3840×2160, 60 fps | Zero displayed frames; startup timed out after 20 seconds |
| Synthetic 7680×4320, 30 fps | Zero displayed frames; startup timed out after 20 seconds |
| YouTube `yVLssFEqKmo`, itag 401, 3840×2160 at 60 fps | Same startup failure |
| YouTube `yVLssFEqKmo`, itag 571, 7680×4320 at 60 fps | Same startup failure |

All four attempts received a V4L2 resolution-change event. Chromium then
enumerated only `Q08C` for CAPTURE and reached image-processor setup without
producing a frame. This establishes decoder discovery and startup progress;
sustained hardware playback and hardware WebXR performance remain unmeasured.

The backport's `platform_sm8550.c` contains:

```c
{PIX_FMTS, DEC, AV1, FMT_NV12, FMT_TP10C, FMT_NV12C},
```

The sixth field is `step_or_mask`, so AV1 format enumeration advertises
only compressed `FMT_NV12C` (`Q08C`). Setting the input format to AV1 and
then running `v4l2-ctl --list-formats` reproduced this independently of
Chromium. A newly opened device defaults to H.264 and lists additional
formats, so listing formats before selecting AV1 misses the issue.
The earlier direct decoder probe explicitly selected linear NV12 and
bypassed this enumeration mismatch. The follow-up fix adds linear NV12 to
the AV1 capability mask and supplies the omitted default value. This
initial test used the old module; corrected-module results are recorded
separately below.

For comparison, the previous Chromium 156 binary used `Dav1dVideoDecoder`
for these software baselines:

| Local AV1 input | Measured wall time | Video time advanced | Dropped / total frames | Mean Chromium CPU cores |
|---|---:|---:|---:|---:|
| Synthetic 4K60 | 30.19 s | 30.18 s | 8 / 1,811 (0.44%) | 1.97 |
| Synthetic 8K30 | 30.30 s | 30.30 s | 0 / 910 (0%) | 3.27 |
| Synthetic 8K60 | 30.31 s | 30.23 s | 81 / 1,815 (4.46%) | 6.46 |
| YouTube 4K60 | 60.41 s | 60.40 s | 8 / 3,626 (0.22%) | 2.52 |
| YouTube 8K60 | 60.69 s | 51.99 s | 362 / 3,121 (11.60%) | 6.88 |

The real 8K60 clip generated 80 waiting events during measurement. A
30.26-second software test of the real 4K60 clip through the project's
WebGL preview, using its two embedded eye meshes, reported zero drops
across 1,816 frames and 3.00 CPU cores. This was a desktop eye preview;
native immersive WebXR was not measured in this session.

Dropped-frame counts come from `getVideoPlaybackQuality()`. CPU cores are
summed Chromium process CPU seconds divided by elapsed wall time. These
short playback samples do not measure whole-device power consumption.

Test browser SHA-256:
`5b5cb5e0b1ac9c22b63edc26ad15ff59b63751754ec45333112aaadc0b8d176c`.
Temporary driver SHA-256:
`be6371e243489ed04350a257ca93636dc518a313a0653f9e7fa640535d077028`.
The installed stock driver file retained its original checksum.
After testing, a normal reboot restored the stock H.264/HEVC/VP9 formats
and the active `iris-driver-rebind.service`; AV1 was absent again.

## Corrected driver and browser: October 30–31, 2026

The driver PoC now advertises `FMT_NV12 | FMT_NV12C | FMT_TP10C` for AV1
and sets `FMT_NV12C` as its default value. Its temporary loader selects
AV1 before checking that linear NV12 is enumerated. A clean module build,
shell syntax checks, ShellCheck and the live loader checks passed.

With that module, Chromium started playing AV1 but presented empty CAPTURE
buffers as video frames. The user observed blinking. The real 4K60 clip
reported about 89 decoded frames per second for a 60 fps source and about
33% dropped frames. Patch 0004 skips buffers whose first plane contains no
payload. A short diagnostic run logged 384 skipped empty buffers and then
measured 607 frames with zero drops over 10.10 seconds. This confirms the
empty-buffer path was exercised.

The following measurements use both fixes, Chromium 156.0.8071.0, local
media and `V4L2VideoDecoder` with platform decoding enabled:

| AV1 input | Wall time | Video time advanced | Presented frames/s | Dropped / total frames | Mean Chromium CPU cores |
|---|---:|---:|---:|---:|---:|
| YouTube 4K60 | 60.39 s | 60.39 s | 59.88 | 8 / 3,625 (0.22%) | 0.98 |
| Synthetic 8K30 | 121.04 s | 121.04 s | 30.01 | 0 / 3,632 (0%) | 1.23 |
| YouTube 8K60 | 120.72 s | 59.54 s | 29.61 | 257 / 3,576 (7.19%) | 1.23 |

Presented frame rates use the change in `requestVideoFrameCallback`
metadata's `presentedFrames`, rather than callback invocation counts.
The 8K60 run had 258 waiting events and played at approximately half speed.
Chromium selected linear NV12 and `LibYUVImageProcessor`; the remaining
8K60 throughput bottleneck has not been isolated. These results establish
working 4K60 and synthetic 8K30 playback, with 8K60 still below real time.

H.264 1080p60 still used V4L2, reached the end of the 12-second clip and had
zero drops in the measured interval. Its WebGL preview also passed.

A 4K AV1 WebGL preview initially failed with GL error 1281 and
`OzoneImageBacking::ProduceSkiaGanesh` / incompatible-backing errors.
Restarting Chromium cleared the failure. Fresh 4K previews and an
8K-to-4K switch then passed without a further code change. The trigger for
this intermittent texture-import failure remains unresolved; restart the
browser if it occurs. Ordinary video playback success alone does not
establish that a particular session's WebGL upload path is healthy.

The initial automated native WebXR request stayed pending for 120 seconds.
A later preview-to-VR session recorded both eye poses.
The stable final 14.10 seconds of that session produced 1,015 XR callbacks
(72.00 Hz), advanced 14.10 seconds of video and reported zero additional
drops across 845 video frames. The full preview-to-VR interval includes the
permission transition, so its aggregate drop count is not a steady VR metric.
A separate follow-up session produced only one XR callback and was stopped;
the runtime/session-state cause was not established. Sustained immersive
performance and repeated session entry therefore need further validation.
All four browser patches apply and reverse-check on pinned Chromium
157.0.8103.15. Runtime validation used the cached 156 build; the running
157 CI build predates patch 0004 and will need that patch before AV1 use.

Corrected browser SHA-256:
`954b5d623699f333ba4aef898ea9b3727cc5b0858c7c2bd5da49d5e03cfc9c5d`.
Corrected temporary driver SHA-256:
`0edd298e68b9544952d294151b3b639a838dd9d7f5df9f2b1a35de1bded76b8b`.

## Check a new build

1. Install the archive with the matching launcher using `frame/install.sh`.
2. Inspect the loaded driver's formats:

   ```sh
   v4l2-ctl -d /dev/video-dec0 --list-formats-out
   ```

3. Open `chrome://media-internals`, then play a known local H.264 clip.
   Inspect its player entry for `V4L2VideoDecoder` and platform decoding.
   Check playback progress and dropped frames. `chrome://gpu` listing
   video decoding as enabled only establishes feature availability.
4. With an AV1-capable driver loaded and Chromium restarted, repeat with a
   small 8-bit AV1 clip before testing 4K60, 8K30 and WebXR. Check the actual
   decoder selection for each stream; successful playback can use software.

For logs, launch with:

```sh
chromium-xr --enable-logging=stderr \
  --vmodule='v4l2*=3,video_decoder_pipeline=3,gpu_mojo_media_client_linux=3'
```

To compare software playback, add `--disable-accelerated-video-decode`.
If supplying your own `--enable-features`, include both `OpenXR` and
`AcceleratedVideoDecoder` in that list.
