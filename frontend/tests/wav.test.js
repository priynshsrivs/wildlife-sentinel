import { test } from "node:test";
import assert from "node:assert/strict";
import {
  concatChunks,
  encodeWav,
  microphoneErrorMessage,
  resample,
  rms,
} from "../src/utils/wav.js";

test("encodeWav writes a valid 16-bit mono header", () => {
  const samples = new Float32Array([0, 0.5, -0.5, 1, -1]);
  const view = new DataView(encodeWav(samples, 16000));
  const tag = (o) =>
    String.fromCharCode(...[0, 1, 2, 3].map((i) => view.getUint8(o + i)));
  assert.equal(tag(0), "RIFF");
  assert.equal(tag(8), "WAVE");
  assert.equal(view.getUint16(22, true), 1);
  assert.equal(view.getUint32(24, true), 16000);
  assert.equal(view.getUint32(40, true), samples.length * 2);
  assert.equal(view.getInt16(44 + 6, true), 32767);
  assert.equal(view.getInt16(44 + 8, true), -32768);
});

test("resample changes length by the rate ratio", () => {
  const input = new Float32Array(48000).fill(0.25);
  const out = resample(input, 48000, 16000);
  assert.equal(out.length, 16000);
  assert.ok(Math.abs(out[100] - 0.25) < 1e-6);
});

test("rms and concat", () => {
  assert.equal(rms(new Float32Array([0, 0])), 0);
  assert.ok(Math.abs(rms(new Float32Array([1, -1])) - 1) < 1e-9);
  const joined = concatChunks([new Float32Array([1]), new Float32Array([2, 3])]);
  assert.deepEqual(Array.from(joined), [1, 2, 3]);
});

test("microphone errors map to actionable guidance", () => {
  assert.match(microphoneErrorMessage({ name: "NotAllowedError" }), /permission/);
  assert.match(microphoneErrorMessage({ name: "NotFoundError" }), /No microphone/);
  assert.match(microphoneErrorMessage({ name: "NotReadableError" }), /in use/);
});
