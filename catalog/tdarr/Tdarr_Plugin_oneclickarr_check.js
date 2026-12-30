// Made by OneClickarr. The new file has to be smaller and just as long, or the old one stays.

const details = () => ({
  id: 'Tdarr_Plugin_oneclickarr_check',
  Stage: 'Pre-processing',
  Name: 'OneClickarr: check the new file',
  Type: 'Video',
  Operation: 'Transcode',
  Description: 'Compares the new file with the old one. If it is not smaller, much too small, or not as long, the old one stays.',
  Version: '1.0',
  Tags: '',
  Inputs: [],
});

const long = (f) => Number(f.ffProbeData && f.ffProbeData.format && f.ffProbeData.format.duration) || 0;
const count = (f, kind) => ((f.ffProbeData && f.ffProbeData.streams) || []).filter((s) => s.codec_type === kind).length;

const plugin = (file, librarySettings, inputs, otherArguments) => {
  const say = { processFile: false, preset: '', container: `.${file.container}`, handBrakeMode: false, FFmpegMode: true, reQueueAfter: false, infoLog: '' };
  const old = otherArguments && otherArguments.originalLibraryFile;
  if (!old || old._id === file._id) return say;
  const part = file.file_size / old.file_size;
  if (part > 0.95) throw new Error(`The new file is not smaller (${Math.round(part * 100)}% of the old one). The old one stays.`);
  if (part < 0.05) throw new Error(`The new file is much too small (${Math.round(part * 100)}% of the old one). The old one stays.`);
  if (long(old) && Math.abs(long(old) - long(file)) > Math.max(2, long(old) * 0.002)) throw new Error(`The new file is ${Math.round(long(file))} seconds long instead of ${Math.round(long(old))}. The old one stays.`);
  for (const kind of ['audio', 'subtitle']) if (count(file, kind) < count(old, kind)) throw new Error(`The new file lost a ${kind} track. The old one stays.`);
  say.infoLog += `The new file is ${Math.round(part * 100)}% of the old one, and just as long.\n`;
  return say;
};

module.exports.details = details;
module.exports.plugin = plugin;
