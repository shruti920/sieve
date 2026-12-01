"use client";

import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";

/** Sieve's 3D hero ring: thin orange strands braided into a ring, turning slowly, seen
 *  at an angle like the rim of a bowl (a sieve). Restrained on purpose: no particles,
 *  no glow, no halo. The only motion is the turn and a slight lean toward the pointer.
 *
 *  Real WebGL (Three.js), loaded only on the page that shows it. It pauses when off
 *  screen or in a background tab, and shows `fallback` instead when WebGL is missing
 *  or the person asked their device for reduced motion. */
export function SieveRing3D({ className = "", fallback = null }: { className?: string; fallback?: ReactNode }) {
  const host = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const el = host.current;
    if (!el || reduced) return;
    let disposed = false;
    let stop = () => {};
    import("three")
      .then((THREE) => {
        if (disposed) return;
        try {
          stop = start(THREE, el);
        } catch {
          setFailed(true); // no WebGL on this device
        }
      })
      .catch(() => setFailed(true));
    return () => {
      disposed = true;
      stop();
    };
  }, [reduced]);

  if (reduced || failed) return <div className={className}>{fallback}</div>;
  return <div ref={host} className={className} aria-hidden="true" />;
}

function useReducedMotion(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
      mq.addEventListener("change", onChange);
      return () => mq.removeEventListener("change", onChange);
    },
    () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    () => false,
  );
}

// ---------------------------------------------------------------- the scene

type Three = typeof import("three");

const R = 2.4;       // ring radius
const STRANDS = 12;
const TWISTS = 3;    // how many times the strands braid around the ring
const TILT = 0.42;   // radians; the ring reads as an ellipse about 0.4 times as tall as wide
// one orange gradient, light to deep, spread across the strands
const FROM = "#ffa040";
const TO = "#e8420a";

/** A point on strand `i` of the braided ring, at angle `theta` (ring lies in the x/z plane). */
function strandPoint(THREE: Three, i: number, theta: number) {
  const phase = (i / STRANDS) * Math.PI * 2;
  const rad = 0.14 + 0.05 * Math.sin(i * 1.7);   // each strand at its own distance
  const a = TWISTS * theta + phase;
  const r = R + rad * Math.cos(a);
  return new THREE.Vector3(r * Math.cos(theta), rad * Math.sin(a), r * Math.sin(theta));
}

function start(THREE: Three, el: HTMLDivElement): () => void {
  // Opaque black canvas blended with "screen": black disappears into the page, the strands
  // only brighten what's behind them, so the title underneath stays crisp.
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setClearColor(0x000000, 1);
  const canvas = renderer.domElement;
  Object.assign(canvas.style, { width: "100%", height: "100%", display: "block", mixBlendMode: "screen" });
  el.appendChild(canvas);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
  const group = new THREE.Group();
  group.rotation.x = TILT;
  scene.add(group);

  const disposables: { dispose(): void }[] = [];
  const from = new THREE.Color(FROM);
  const to = new THREE.Color(TO);
  for (let i = 0; i < STRANDS; i++) {
    const pts = Array.from({ length: 240 }, (_, k) => strandPoint(THREE, i, (k / 240) * Math.PI * 2));
    const geo = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts, true), 480, 0.006 + (i % 3) * 0.003, 6, true);
    const mat = new THREE.MeshBasicMaterial({
      color: from.clone().lerp(to, i / (STRANDS - 1)),
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
    disposables.push(geo, mat);
    group.add(new THREE.Mesh(geo, mat));
  }

  // a slight lean toward the pointer
  const target = { x: 0, y: 0 };
  const onPointer = (e: PointerEvent) => {
    target.x = (e.clientX / window.innerWidth - 0.5) * 0.4;
    target.y = (e.clientY / window.innerHeight - 0.5) * 0.2;
  };
  window.addEventListener("pointermove", onPointer, { passive: true });

  // fit the ring to its box on any screen shape
  const resize = () => {
    const w = Math.max(el.clientWidth, 1);
    const h = Math.max(el.clientHeight, 1);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const half = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    camera.position.z = Math.max(8.5, (R + 0.6) / (half * camera.aspect));
    camera.updateProjectionMatrix();
  };
  const ro = new ResizeObserver(resize);
  ro.observe(el);
  resize();

  // animate only while visible
  let onScreen = true;
  let raf = 0;
  let last = performance.now();
  const frame = (now: number) => {
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    group.rotation.y += dt * 0.16;                                          // the turn
    group.rotation.z += (target.x * 0.5 - group.rotation.z) * 0.04;
    group.rotation.x += (TILT + target.y - group.rotation.x) * 0.04;
    renderer.render(scene, camera);
    raf = onScreen && !document.hidden ? requestAnimationFrame(frame) : 0;
  };
  const loop = () => {
    if (raf === 0 && onScreen && !document.hidden) {
      last = performance.now();
      raf = requestAnimationFrame(frame);
    }
  };
  const io = new IntersectionObserver(([entry]) => {
    onScreen = entry.isIntersecting;
    loop();
  });
  io.observe(el);
  document.addEventListener("visibilitychange", loop);
  loop();

  return () => {
    cancelAnimationFrame(raf);
    raf = -1; // never restart after cleanup
    io.disconnect();
    ro.disconnect();
    window.removeEventListener("pointermove", onPointer);
    document.removeEventListener("visibilitychange", loop);
    disposables.forEach((d) => d.dispose());
    renderer.dispose();
    canvas.remove();
  };
}
