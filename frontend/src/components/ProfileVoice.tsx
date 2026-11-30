import { useEffect, useId, useRef, useState } from "react";
import type { VoicePrompt } from "@/types/api";

const rate = 16_000;

async function makeWav(samples: Float32Array, inputRate: number) {
  if (inputRate !== rate) {
    const length = Math.min(30 * rate, Math.max(1, Math.round(samples.length * rate / inputRate)));
    const offline = new OfflineAudioContext(1, length, rate);
    const buffer = offline.createBuffer(1, samples.length, inputRate);
    buffer.getChannelData(0).set(samples);
    const source = offline.createBufferSource();
    source.buffer = buffer;
    source.connect(offline.destination);
    source.start();
    samples = (await offline.startRendering()).getChannelData(0);
  }
  const bytes = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(bytes);
  for (const [offset, label] of [[0, "RIFF"], [8, "WAVEfmt "], [36, "data"]] as const) {
    [...label].forEach((character, index) => view.setUint8(offset + index, character.charCodeAt(0)));
  }
  view.setUint32(4, bytes.byteLength - 8, true);
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, index) => {
    const clamped = Math.max(-1, Math.min(1, sample));
    view.setInt16(44 + index * 2, clamped * (clamped < 0 ? 32768 : 32767), true);
  });
  return new Blob([bytes], { type: "audio/wav" });
}

export function VoicePlayback({ url, title = "Voice prompt", preview = false }: {
  url: string; title?: string; preview?: boolean;
}) {
  const [loaded, setLoaded] = useState(preview);
  const [failed, setFailed] = useState(false);
  const [speed, setSpeed] = useState(1);
  const audio = useRef<HTMLAudioElement>(null);
  const id = useId();

  return <div className="voice-playback">
    {!loaded && <button type="button" className="interaction-button" onClick={() => {
      setFailed(false);
      setLoaded(true);
    }}>{failed ? "Retry audio" : `Load ${title.toLowerCase()}`}</button>}
    {loaded && <>
      <audio ref={audio} aria-label={title} aria-describedby={id} controls preload="metadata" src={url}
        onLoadedMetadata={() => { if (audio.current) audio.current.playbackRate = speed; }}
        onError={() => { setFailed(true); setLoaded(false); }} />
      <label>Playback speed
        <select value={speed} onChange={event => {
          const next = Number(event.target.value);
          if (audio.current) audio.current.playbackRate = next;
          setSpeed(next);
        }}>
          {[0.75, 1, 1.25, 1.5, 2].map(value => <option key={value} value={value}>{value}×</option>)}
        </select>
      </label>
    </>}
    <p id={id} role="status" className={failed ? undefined : "sr-only"}>{failed ? "Audio could not load. The recording may be unavailable." : ""}</p>
  </div>;
}

export function VoiceEditor({ voice, busy, onSave, onDelete }: {
  voice?: VoicePrompt | null; busy: boolean; onSave: (audio: Blob) => Promise<boolean>; onDelete: () => void;
}) {
  const [state, setState] = useState<"idle" | "waiting" | "starting" | "recording" | "processing">("idle");
  const [preview, setPreview] = useState<{ url: string; audio: Blob }>();
  const [error, setError] = useState("");
  const stopped = useRef<() => void>(() => {});
  const cleanup = useRef<() => void>(() => {});
  const request = useRef(0);
  const supported = window.isSecureContext && !!navigator.mediaDevices?.getUserMedia &&
    typeof AudioContext !== "undefined" && typeof AudioWorkletNode !== "undefined" && typeof OfflineAudioContext !== "undefined";

  useEffect(() => () => { request.current++; cleanup.current(); }, []);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview.url); }, [preview]);

  async function start() {
    const attempt = ++request.current;
    setError("");
    setState("waiting");
    let context: AudioContext | undefined;
    let microphone: MediaStream | undefined;
    let timer: number | undefined;
    let recorder: AudioWorkletNode | undefined;

    function release() {
      window.clearTimeout(timer);
      microphone?.getTracks().forEach(track => track.stop());
      recorder?.port.close();
      if (context && context.state !== "closed") void context.close().catch(() => {});
    }

    cleanup.current = release;
    try {
      microphone = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
      if (request.current !== attempt) { release(); return; }
      context = new AudioContext();
      const inputRate = context.sampleRate;
      await context.audioWorklet.addModule("/profile-voice-worklet.js");
      if (request.current !== attempt) { release(); return; }

      const worklet = new AudioWorkletNode(context, "profile-voice-recorder", {
        channelCount: 1, channelCountMode: "explicit",
      });
      recorder = worklet;
      worklet.port.onmessage = async ({ data }: MessageEvent<Float32Array | "started">) => {
        if (request.current !== attempt) return;
        if (data === "started") {
          setState("recording");
          return;
        }
        release();
        if (!data.length) {
          setState("idle");
          setError("No audio was captured. Try recording again.");
          return;
        }
        setState("processing");
        try {
          const audio = await makeWav(data, inputRate);
          if (request.current === attempt) setPreview({ url: URL.createObjectURL(audio), audio });
        } catch {
          if (request.current === attempt) setError("Could not prepare the recording. Try recording again.");
        } finally {
          if (request.current === attempt) setState("idle");
        }
      };
      worklet.addEventListener("processorerror", () => {
        release();
        setState("idle");
        setError("Recording stopped unexpectedly. Try again.");
      });
      await context.resume();
      if (request.current !== attempt) { release(); return; }
      setState("starting");
      timer = window.setTimeout(() => worklet.port.postMessage("stop"), 30_000);
      stopped.current = () => worklet.port.postMessage("stop");
      context.createMediaStreamSource(microphone).connect(worklet).connect(context.destination);
    } catch (failure) {
      release();
      if (request.current !== attempt) return;
      setState("idle");
      setError(failure instanceof DOMException && failure.name === "NotAllowedError"
        ? "Microphone permission was denied. You can change it in your browser settings."
        : "Microphone recording is unavailable. You can still add written and photo prompts.");
    }
  }

  return <div className="rich-editor">
    {voice && <VoicePlayback key={voice.id} url={voice.url} />}
    {!supported && <p>Microphone recording is unavailable in this browser. You can add a written prompt instead.</p>}
    <p role="status">{error || (state === "waiting" ? "Waiting for microphone permission…" :
      state === "starting" ? "Starting microphone…" :
      state === "recording" ? "Recording. AfterClass stops automatically at 30 seconds." :
      state === "processing" ? "Preparing recording preview…" : "Record up to 30 seconds.")}</p>
    {preview && <VoicePlayback key={preview.url} url={preview.url} title="Recording preview" preview />}
    <div className="profile-actions">
      {supported && state === "idle" && <button type="button" className="interaction-button" disabled={busy} onClick={() => void start()}>
        {voice || preview ? "Record replacement" : "Record voice prompt"}
      </button>}
      {state === "recording" && <button type="button" className="interaction-button" onClick={() => stopped.current()}>Stop recording</button>}
      {preview && state === "idle" && <>
        <button type="button" className="interaction-button primary" disabled={busy}
          onClick={() => void onSave(preview.audio).then(saved => { if (saved) setPreview(undefined); })}>Publish recording</button>
        <button type="button" className="interaction-button" disabled={busy} onClick={() => setPreview(undefined)}>Discard preview</button>
      </>}
      {voice && state === "idle" && <button type="button" className="interaction-button" disabled={busy} onClick={onDelete}>Delete voice prompt</button>}
    </div>
  </div>;
}
