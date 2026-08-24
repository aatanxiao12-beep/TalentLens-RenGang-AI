/** 整段录音：16k 单声道 WAV，录完 POST /api/asr。 */

const TARGET_SAMPLE_RATE = 16000;

export type SpeechInputHandle = {
  start(): Promise<void>;
  stop(): Promise<Blob>;
  isRecording(): boolean;
  /** 正在启动麦克风或录音中 */
  isBusy(): boolean;
  dispose(): void;
};

export function speechInputSupported(): boolean {
  return Boolean(
    typeof navigator !== "undefined" &&
      navigator.mediaDevices &&
      typeof navigator.mediaDevices.getUserMedia === "function" &&
      typeof AudioContext !== "undefined",
  );
}

export function speechInputHint(): string {
  if (typeof location === "undefined") {
    return "";
  }
  if (
    location.protocol !== "https:" &&
    location.hostname !== "localhost" &&
    location.hostname !== "127.0.0.1"
  ) {
    return "麦克风需要 HTTPS 或 localhost。";
  }
  if (!speechInputSupported()) {
    return "当前浏览器不支持录音，请使用 Chrome / Edge。";
  }
  return "";
}

function resample(input: Float32Array, fromRate: number, toRate: number): Float32Array {
  if (fromRate === toRate) {
    return input;
  }
  const ratio = fromRate / toRate;
  const newLen = Math.max(1, Math.round(input.length / ratio));
  const output = new Float32Array(newLen);
  for (let i = 0; i < newLen; i++) {
    const pos = i * ratio;
    const left = Math.floor(pos);
    const right = Math.min(left + 1, input.length - 1);
    const frac = pos - left;
    output[i] = input[left] * (1 - frac) + input[right] * frac;
  }
  return output;
}

function floatTo16(samples: Float32Array): Int16Array {
  const out = new Int16Array(samples.length);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return out;
}

function encodeWav(pcm: Int16Array, sampleRate: number): Blob {
  const dataSize = pcm.length * 2;
  const buffer = new ArrayBuffer(44 + dataSize);
  const view = new DataView(buffer);
  const writeStr = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) {
      view.setUint8(offset + i, text.charCodeAt(i));
    }
  };
  writeStr(0, "RIFF");
  view.setUint32(4, 36 + dataSize, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, dataSize, true);
  let offset = 44;
  for (let i = 0; i < pcm.length; i++) {
    view.setInt16(offset, pcm[i], true);
    offset += 2;
  }
  return new Blob([buffer], { type: "audio/wav" });
}

/** 创建一段录音会话；输出 WAV，讯飞 / OpenAI 兼容 ASR 均可用。 */
export function createSpeechInput(): SpeechInputHandle {
  let audioCtx: AudioContext | null = null;
  let source: MediaStreamAudioSourceNode | null = null;
  let processor: ScriptProcessorNode | null = null;
  let mute: GainNode | null = null;
  let stream: MediaStream | null = null;
  let chunks: Float32Array[] = [];
  let recording = false;
  let starting = false;

  const teardown = () => {
    chunks = [];
    processor?.disconnect();
    source?.disconnect();
    mute?.disconnect();
    processor = null;
    source = null;
    mute = null;
    if (audioCtx) {
      void audioCtx.close();
      audioCtx = null;
    }
    if (stream) {
      stream.getTracks().forEach((track) => track.stop());
      stream = null;
    }
  };

  const dispose = () => {
    recording = false;
    starting = false;
    teardown();
  };

  return {
    async start() {
      if (recording || starting) {
        return;
      }
      const hint = speechInputHint();
      if (hint) {
        throw new Error(hint);
      }
      starting = true;
      teardown();
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
        });
        audioCtx = new AudioContext();
        source = audioCtx.createMediaStreamSource(stream);
        processor = audioCtx.createScriptProcessor(4096, 1, 1);
        mute = audioCtx.createGain();
        mute.gain.value = 0;
        chunks = [];
        processor.onaudioprocess = (event) => {
          if (!recording) {
            return;
          }
          chunks.push(new Float32Array(event.inputBuffer.getChannelData(0)));
        };
        source.connect(processor);
        processor.connect(mute);
        mute.connect(audioCtx.destination);
        recording = true;
      } catch (err) {
        recording = false;
        teardown();
        throw err;
      } finally {
        starting = false;
      }
    },

    stop() {
      return new Promise<Blob>((resolve, reject) => {
        if (starting) {
          reject(new Error("麦克风正在启动，请稍候"));
          return;
        }
        if (!recording || !audioCtx) {
          reject(new Error("当前没有在录音"));
          return;
        }
        recording = false;
        const sampleRate = audioCtx.sampleRate;
        const total = chunks.reduce((sum, part) => sum + part.length, 0);
        const merged = new Float32Array(total);
        let offset = 0;
        for (const part of chunks) {
          merged.set(part, offset);
          offset += part.length;
        }
        chunks = [];
        teardown();
        if (!merged.length) {
          reject(new Error("没有录到声音"));
          return;
        }
        const resampled = resample(merged, sampleRate, TARGET_SAMPLE_RATE);
        const pcm = floatTo16(resampled);
        resolve(encodeWav(pcm, TARGET_SAMPLE_RATE));
      });
    },

    isRecording() {
      return recording;
    },

    isBusy() {
      return recording || starting;
    },

    dispose,
  };
}
