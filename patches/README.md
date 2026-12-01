# Patches

Local changes applied on top of the Chromium release that `build/build.sh`
builds (`CHROMIUM_VERSION`), in file-name order. SteamOS 0.5.7 and newer
work with Chromium's upstream XR sandbox policy; the old SO_PEERCRED patch
has been removed.

- `0002-v4l2-stateful-set-coded-size.patch`: passes the video's coded size
  when configuring the compressed input queue. Iris rejects input-buffer
  allocation after Chromium's previous `0 x 0` configuration.
- `0003-v4l2-stateful-av1-build.patch`: separates stateless AV1 compilation
  from stateful AV1 support and supplies the AV1 profile constants missing
  from older Linux sysroot headers. The build enables stateful AV1 and
  disables the stateless AV1 path, whose request controls are absent from
  that sysroot. Runtime codec discovery still follows the loaded driver.

- `0004-v4l2-stateful-skip-empty-capture.patch`: recycles empty CAPTURE
  buffers without displaying their previous contents, fixing the AV1
  blinking path while preserving LAST-buffer handling.

The patches target the pinned Chromium 158.0.8127.88 release. Runtime
measurements were recorded with Chromium 156 and 157 on Steam Frame. See
[video-decoding.md](../docs/video-decoding.md) for validation details.

These patches modify Chromium source and are under
[Chromium's BSD-style license](https://chromium.googlesource.com/chromium/src/+/main/LICENSE),
Copyright The Chromium Authors.
