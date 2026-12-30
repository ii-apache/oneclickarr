// Made by OneClickarr. It makes large videos smaller, and leaves everything alone where that would not help.
// Sound, subtitles, chapters, the name and the kind of file stay as they are.

const details = () => ({
  id: 'Tdarr_Plugin_oneclickarr_smaller',
  Stage: 'Pre-processing',
  Name: 'OneClickarr: make large videos smaller',
  Type: 'Video',
  Operation: 'Transcode',
  Description: 'Turns old kinds of video (such as H.264) into HEVC. Files that are HEVC, AV1 or VP9 already, and files that are small already, are left alone.',
  Version: '1.0',
  Tags: 'pre-processing,ffmpeg,video only,h265',
  Inputs: [
    { name: 'quality', type: 'number', defaultValue: 21, inputUI: { type: 'text' }, tooltip: 'Lower looks better and is larger. 21 is hard to tell from the original.' },
  ],
});

// Below this many Mbit/s there is not much to win. [height, Mbit/s]
const ENOUGH = [[600, 1.2], [800, 2], [1200, 3.5], [9999, 12]];

const plugin = (file, librarySettings, inputs) => {
  const say = { processFile: false, preset: '', container: `.${file.container}`, handBrakeMode: false, FFmpegMode: true, reQueueAfter: false, infoLog: '' };
  const leave = (why) => { say.infoLog += `${why} Left alone.\n`; return say; };
  const kind = String(file.container || '').toLowerCase();
  if (file.fileMedium !== 'video') return leave('This is not a video.');
  if (!['mkv', 'mp4', 'm4v', 'mov'].includes(kind)) return leave(`Files of the kind ${kind} can lose something on the way.`);
  const streams = file.ffProbeData.streams || [];
  const picture = streams.find((s) => s.codec_type === 'video' && !(s.disposition && s.disposition.attached_pic) && !['mjpeg', 'png'].includes(s.codec_name));
  if (!picture) return leave('It has no picture.');
  if (['hevc', 'av1', 'vp9'].includes(picture.codec_name)) return leave(`It is ${picture.codec_name} already.`);
  if (['smpte2084', 'arib-std-b67'].includes(picture.color_transfer)) return leave('It has HDR colours, which could get lost.');
  const seconds = Number(file.ffProbeData.format && file.ffProbeData.format.duration) || Number(file.meta && file.meta.Duration) || 0;
  if (seconds < 5) return leave('Its length is not known.');
  const speed = (file.file_size * 8 * 1.048576) / seconds; // Mbit/s, everything in the file together
  const enough = ENOUGH.find((e) => (picture.height || 0) <= e[0])[1];
  if (speed < enough) return leave(`It is small already, with ${speed.toFixed(1)} Mbit/s.`);
  const number = streams.filter((s) => s.codec_type === 'video').indexOf(picture);
  const quality = Math.min(28, Math.max(16, Number(inputs && inputs.quality) || 21));
  const deep = /10le|10be|12le/.test(picture.pix_fmt || '') ? 'yuv420p10le' : 'yuv420p';
  const tag = kind === 'mkv' ? '' : ' -tag:v:0 hvc1 -movflags +faststart';
  say.preset = `<io> -map 0 -map -0:d? -c copy -c:v:${number} libx265 -preset medium -crf ${quality} -pix_fmt:v:${number} ${deep} -x265-params log-level=error${tag} -max_muxing_queue_size 9999`;
  say.processFile = true;
  say.reQueueAfter = true;
  say.infoLog += `It is ${picture.codec_name} with ${speed.toFixed(1)} Mbit/s, so it is made smaller.\n`;
  return say;
};

module.exports.details = details;
module.exports.plugin = plugin;
