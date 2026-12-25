"use client";

import { useEffect, useRef, type PointerEvent, type ReactNode } from "react";

const VERTEX = "attribute vec2 at; void main() { gl_Position = vec4(at, 0.0, 1.0); }";

// Folds the plane with a few sine waves, then colours the folds: sapphire everywhere, lotus
// and saffron only on the side away from the text (right, or the bottom of a tall panel).
const FRAGMENT = `
precision mediump float;
uniform vec2 size;
uniform float time;
void main() {
  vec2 at = gl_FragCoord.xy / size;
  float away = size.x > size.y ? at.x : 1.0 - at.y;
  vec2 p = vec2(at.x * size.x / size.y, at.y) * 1.1;
  for (float i = 1.0; i < 5.0; i++) {
    p.x += 0.5 / i * sin(i * 1.6 * p.y + time * 0.30 + i);
    p.y += 0.4 / i * cos(i * 1.4 * p.x + time * 0.24);
  }
  float fold = 0.5 + 0.5 * sin(p.x * 1.3 + p.y * 1.8);
  float ridge = 0.5 + 0.5 * cos(p.x * 1.5 - p.y * 1.1);
  vec3 color = mix(vec3(0.04, 0.06, 0.32), vec3(0.11, 0.23, 1.0), smoothstep(0.0, 0.7, fold));
  color = mix(color, vec3(1.0, 0.24, 0.55), smoothstep(0.25, 0.9, ridge) * smoothstep(0.35, 0.8, away));
  color = mix(color, vec3(1.0, 0.67, 0.18), smoothstep(0.45, 1.0, ridge * fold) * smoothstep(0.5, 0.95, away));
  gl_FragColor = vec4(color, 1.0);
}`;

const SHRINK = 4; // the gradient is smooth, so a sixteenth of the pixels is enough
const FRAME_MS = 33;

/** A panel with a slowly moving gradient. Its children can lean towards the pointer. */
export function Stage({ className = "", children }: { className?: string; children?: ReactNode }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => paint(canvas.current!), []);

  function lean({ currentTarget, clientX, clientY }: PointerEvent<HTMLDivElement>) {
    const { left, top, width, height } = currentTarget.getBoundingClientRect();
    currentTarget.style.setProperty("--x", String(((clientX - left) / width) * 2 - 1));
    currentTarget.style.setProperty("--y", String(((clientY - top) / height) * 2 - 1));
  }

  return (
    <div
      onPointerMove={lean}
      className={`stage relative isolate overflow-hidden rounded-[2rem] text-white sm:rounded-[2.5rem] ${className}`}
    >
      <canvas ref={canvas} aria-hidden className="absolute inset-0 -z-10 size-full" />
      <div aria-hidden className="scrim absolute inset-0 -z-10" />
      {children}
    </div>
  );
}

/** Draws the gradient while the canvas is on screen; one still frame for reduced motion.
 * Without WebGL nothing is drawn, and the panel keeps its CSS gradient. */
function paint(canvas: HTMLCanvasElement): (() => void) | undefined {
  const gl = canvas.getContext("webgl", { antialias: false });
  if (!gl) return;
  const program = gl.createProgram();
  for (const [type, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, FRAGMENT],
  ] as const) {
    const shader = gl.createShader(type)!;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(gl.getAttribLocation(program, "at"), 2, gl.FLOAT, false, 0, 0);
  const size = gl.getUniformLocation(program, "size");
  const time = gl.getUniformLocation(program, "time");

  let frame = 0;
  let last = 0;
  const draw = (now: number) => {
    last = now;
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.uniform2f(size, canvas.width, canvas.height);
    gl.uniform1f(time, 8 + now / 1000);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
  const loop = (now: number) => {
    if (now - last >= FRAME_MS) draw(now);
    frame = requestAnimationFrame(loop);
  };

  const resized = new ResizeObserver(() => {
    canvas.width = Math.ceil(canvas.clientWidth / SHRINK);
    canvas.height = Math.ceil(canvas.clientHeight / SHRINK);
    draw(last);
  });
  resized.observe(canvas);
  const seen = new IntersectionObserver(([entry]) => {
    cancelAnimationFrame(frame);
    if (entry.isIntersecting) frame = requestAnimationFrame(loop);
  });
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches) seen.observe(canvas);
  return () => {
    cancelAnimationFrame(frame);
    resized.disconnect();
    seen.disconnect();
  };
}
