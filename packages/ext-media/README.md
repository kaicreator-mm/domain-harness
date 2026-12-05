# @kaicreator/dh-ext-media

Optional bounded local FFmpeg media tools

MediaElement(tools): probe(path,signal?), audioWav(input,output,sampleRate,channels,maxSeconds,signal?), thumbnail(input,output,maxSide,signal?). Trusted installed FFmpeg/ffprobe and local absolute paths; output is staged, independently probed and committed via no-overwrite same-directory hard link; unsupported filesystems fail explicitly. CLI bounded time/log bytes, input size checked; not a sandbox or decoder-memory limit.
