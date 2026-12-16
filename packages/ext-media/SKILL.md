# ext-media

MediaElement(tools): probe(path,signal?), audioWav(input,output,sampleRate,channels,maxSeconds,signal?), thumbnail(input,output,maxSide,signal?). Trusted installed FFmpeg/ffprobe and local absolute paths; output is staged, independently probed and committed via no-overwrite same-directory hard link; unsupported filesystems fail explicitly. CLI bounded time/log bytes, input size checked; not a sandbox or decoder-memory limit.

- MediaElement.audioClipWav(input,output,startSeconds,sampleRate,channels,maxSeconds,signal?) and frameAt(input,output,seconds,maxSide,signal?): bounded PCM clip and PNG frame from local media, independent probe and no-overwrite publication. Source tail may shorten clip; no exact frame timestamp claim.

<!-- DH_R4_COMPONENT_SKILL_INDEX -->
## 组件级 Skill（0.11.11）

[按组件选择使用指南](skills/README.md) · [机器可读索引](skills/index.json)。优先加载任务所需叶文件；不一次加载全部 Skill。每个叶包含真实获取、调用、边界、实际声明、成员和示例来源。
