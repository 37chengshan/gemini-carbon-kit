import React from 'react';
import {spring} from 'remotion';
import {STAGE_HEIGHT, STAGE_WIDTH, VideoOrientation, safeEnvelope} from '../theme';

export interface CameraKeyframe {
  atFrame: number;
  fx: number; // Focus X in 1920x1080 desktop world coordinates
  fy: number; // Focus Y in 1920x1080 desktop world coordinates
  scale: number;
}

// Critically damped Screen Studio camera spring (zeta >= 1.0, zero bounce)
const CAMERA_SPRING = {
  mass: 1.05,
  stiffness: 118,
  damping: 22.5,
  overshootClamping: false,
};

/**
 * 16:9 Landscape Camera Choreography (1920x1080):
 * Alternates between full macOS desktop context (1.0x) and crisp Screen Studio local focus (1.44x - 1.76x).
 */
export const LANDSCAPE_CAMERA_TRACK: CameraKeyframe[] = [
  {atFrame: 0, fx: 960, fy: 540, scale: 1.0},
  {atFrame: 32, fx: 520, fy: 268, scale: 1.62},
  {atFrame: 148, fx: 545, fy: 325, scale: 1.56},
  {atFrame: 210, fx: 1160, fy: 345, scale: 1.44},
  {atFrame: 294, fx: 1280, fy: 380, scale: 1.56},
  {atFrame: 435, fx: 1255, fy: 665, scale: 1.68},
  {atFrame: 564, fx: 1275, fy: 675, scale: 1.76},
  {atFrame: 660, fx: 515, fy: 350, scale: 1.66},
  {atFrame: 780, fx: 530, fy: 378, scale: 1.72},
  {atFrame: 855, fx: 1520, fy: 160, scale: 1.52},
  {atFrame: 900, fx: 970, fy: 470, scale: 1.58},
  {atFrame: 1035, fx: 1006, fy: 484, scale: 1.42},
  // Centered directly on GitHub PR #128 green Checks bar & Merge button (y=477..531)
  {atFrame: 1104, fx: 1035, fy: 505, scale: 1.62},
  {atFrame: 1194, fx: 960, fy: 540, scale: 1.0},
];

/**
 * 9:16 Vertical Camera Choreography (1080x1920):
 * Chromium-verified bounds: scale >= 1.80 guarantees 1920/scale <= 1067px <= 1080px (zero top/bottom seam),
 * and smooth left->right pans keep every prompt, JSON receipt, status.json, gemwatch log, Orca step, and PR check unclipped.
 */
export const PORTRAIT_CAMERA_TRACK: CameraKeyframe[] = [
  {atFrame: 0, fx: 380, fy: 490, scale: 1.80},
  {atFrame: 32, fx: 390, fy: 490, scale: 1.84},
  {atFrame: 96, fx: 565, fy: 490, scale: 1.84},
  {atFrame: 148, fx: 405, fy: 492, scale: 1.80},
  {atFrame: 210, fx: 995, fy: 492, scale: 1.82},
  {atFrame: 282, fx: 1265, fy: 492, scale: 1.80},
  {atFrame: 365, fx: 1510, fy: 492, scale: 1.80},
  {atFrame: 435, fx: 1335, fy: 500, scale: 1.82},
  {atFrame: 560, fx: 1365, fy: 502, scale: 1.80},
  {atFrame: 660, fx: 395, fy: 490, scale: 1.80},
  {atFrame: 780, fx: 445, fy: 490, scale: 1.80},
  {atFrame: 855, fx: 1620, fy: 490, scale: 1.80},
  {atFrame: 900, fx: 895, fy: 496, scale: 1.80},
  {atFrame: 992, fx: 1050, fy: 496, scale: 1.80},
  {atFrame: 1035, fx: 855, fy: 496, scale: 1.80},
  {atFrame: 1110, fx: 1155, fy: 500, scale: 1.80},
  {atFrame: 1194, fx: 960, fy: 500, scale: 1.80},
];

export function evaluateCameraRig(
  orientation: VideoOrientation,
  frame: number,
  fps: number,
  viewportWidth: number,
  viewportHeight: number
): {fx: number; fy: number; scale: number; tx: number; ty: number; motionBlurPx: number} {
  const track = orientation === 'vertical' ? PORTRAIT_CAMERA_TRACK : LANDSCAPE_CAMERA_TRACK;
  const anchorX = 0.5;
  const anchorY = orientation === 'vertical' ? 0.46 : 0.5;

  const minScale =
    orientation === 'vertical'
      ? Math.max(viewportWidth / STAGE_WIDTH, viewportHeight / STAGE_HEIGHT) * 1.012
      : Math.max(viewportWidth / STAGE_WIDTH, viewportHeight / STAGE_HEIGHT);

  const sampleAt = (f: number) => {
    const init = track[0];
    let fx = init.fx;
    let fy = init.fy;
    let logScale = Math.log(init.scale);

    for (let i = 1; i < track.length; i++) {
      const prev = track[i - 1];
      const curr = track[i];
      const dt = f - curr.atFrame;
      if (dt <= 0) continue;

      const p = spring({
        frame: dt,
        fps,
        config: CAMERA_SPRING,
      });
      fx += (curr.fx - prev.fx) * p;
      fy += (curr.fy - prev.fy) * p;
      logScale += (Math.log(curr.scale) - Math.log(prev.scale)) * p;
    }

    const scale = Math.max(Math.exp(logScale), minScale);

    // Unified viewport clamping across both 16:9 and 9:16 prevents exposing stage boundaries
    const minFx = (anchorX * viewportWidth) / scale;
    const maxFx = STAGE_WIDTH - ((1 - anchorX) * viewportWidth) / scale;
    const minFy = (anchorY * viewportHeight) / scale;
    const maxFy = STAGE_HEIGHT - ((1 - anchorY) * viewportHeight) / scale;
    if (minFx <= maxFx) fx = Math.min(Math.max(fx, minFx), maxFx);
    if (minFy <= maxFy) fy = Math.min(Math.max(fy, minFy), maxFy);

    const tx = anchorX * viewportWidth - scale * fx;
    const ty = anchorY * viewportHeight - scale * fy;
    return {fx, fy, scale, tx, ty};
  };

  const now = sampleAt(frame);
  const prev = sampleAt(Math.max(0, frame - 1));
  const velocity = Math.hypot(now.tx - prev.tx, now.ty - prev.ty);
  const motionBlurPx = Math.min(2.4, velocity * 0.045);

  return {...now, motionBlurPx};
}

/* -------------------------------------------------------------------------- */
/* Simulated macOS Pointer Cursor + Velocity Tilt + Concentric Click Ripples  */
/* -------------------------------------------------------------------------- */
export interface CursorWaypoint {
  atFrame: number;
  x: number;
  y: number;
}

export interface CursorClick {
  atFrame: number;
  x: number;
  y: number;
}

// Chromium DOM-measured button centers with 18-20 frame spring arrival lead times (residual <= 0.13px)
export const CURSOR_WAYPOINTS: CursorWaypoint[] = [
  {atFrame: 0, x: 640, y: 420},
  {atFrame: 14, x: 318, y: 238},
  {atFrame: 56, x: 430, y: 310},
  {atFrame: 196, x: 836, y: 224},
  {atFrame: 315, x: 1210, y: 368},
  {atFrame: 424, x: 1186, y: 512},
  {atFrame: 566, x: 1222, y: 595},
  {atFrame: 640, x: 672, y: 168},
  {atFrame: 784, x: 560, y: 388},
  {atFrame: 862, x: 1680, y: 74},
  {atFrame: 904, x: 1015, y: 465},
  {atFrame: 1008, x: 1275, y: 356},
  {atFrame: 1106, x: 1360, y: 504},
  {atFrame: 1210, x: 1120, y: 550},
];

export const CURSOR_CLICKS: CursorClick[] = [
  {atFrame: 32, x: 318, y: 238},
  {atFrame: 214, x: 836, y: 224},
  {atFrame: 442, x: 1186, y: 512},
  {atFrame: 660, x: 672, y: 168},
  {atFrame: 1026, x: 1275, y: 356},
  {atFrame: 1124, x: 1360, y: 504},
];

const CURSOR_SPRING = {
  mass: 0.78,
  stiffness: 210,
  damping: 25,
};

export function evaluateCursorState(frame: number, fps: number) {
  const samplePos = (f: number) => {
    let x = CURSOR_WAYPOINTS[0].x;
    let y = CURSOR_WAYPOINTS[0].y;
    for (let i = 1; i < CURSOR_WAYPOINTS.length; i++) {
      const prev = CURSOR_WAYPOINTS[i - 1];
      const curr = CURSOR_WAYPOINTS[i];
      const dt = f - curr.atFrame;
      if (dt <= 0) continue;
      const p = spring({frame: dt, fps, config: CURSOR_SPRING});
      x += (curr.x - prev.x) * p;
      y += (curr.y - prev.y) * p;
    }
    return {x, y};
  };

  const now = samplePos(frame);
  const prev = samplePos(Math.max(0, frame - 1));
  const vx = now.x - prev.x;
  const tiltDeg = Math.max(-7, Math.min(7, vx * 0.22));

  let pressScale = 1;
  for (const c of CURSOR_CLICKS) {
    const dt = frame - c.atFrame;
    if (dt >= 0 && dt <= 8) {
      const squish = safeEnvelope(dt, 0, 2.5, 4.5, 8);
      pressScale = Math.min(pressScale, 1 - 0.16 * squish);
    }
  }

  return {x: now.x, y: now.y, tiltDeg, pressScale};
}

export const MacCursorLayer: React.FC<{
  frame: number;
  fps: number;
  cameraScale: number;
  staticPos?: {x: number; y: number; rippleProgress?: number};
}> = ({frame, fps, cameraScale, staticPos}) => {
  const state = staticPos
    ? {x: staticPos.x, y: staticPos.y, tiltDeg: 0, pressScale: 1}
    : evaluateCursorState(frame, fps);

  const compensatedScale =
    ((1.38 * Math.pow(Math.max(1, cameraScale), 0.58)) / Math.max(1, cameraScale)) *
    state.pressScale;

  const rippleDuration = 16;

  return (
    <div style={{position: 'absolute', inset: 0, pointerEvents: 'none', zIndex: 90}}>
      {!staticPos &&
        CURSOR_CLICKS.map((c, idx) => {
          const dt = frame - c.atFrame;
          if (dt < 0 || dt > rippleDuration) return null;
          const p = dt / rippleDuration;
          const r1 = 6 + 34 * (1 - Math.pow(1 - p, 3));
          const alpha1 = 0.52 * Math.pow(1 - p, 1.7);
          const r2 = 4 + 20 * (1 - Math.pow(1 - p, 2.4));
          const alpha2 = 0.32 * Math.pow(1 - p, 2.0);

          return (
            <React.Fragment key={idx}>
              <div
                style={{
                  position: 'absolute',
                  left: c.x - r1,
                  top: c.y - r1,
                  width: r1 * 2,
                  height: r1 * 2,
                  borderRadius: '50%',
                  border: `${(1.8 / cameraScale).toFixed(2)}px solid rgba(37, 99, 235, ${alpha1.toFixed(3)})`,
                  backgroundColor: `rgba(37, 99, 235, ${(alpha1 * 0.14).toFixed(3)})`,
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  left: c.x - r2,
                  top: c.y - r2,
                  width: r2 * 2,
                  height: r2 * 2,
                  borderRadius: '50%',
                  border: `${(1.2 / cameraScale).toFixed(2)}px solid rgba(255, 255, 255, ${alpha2.toFixed(3)})`,
                }}
              />
            </React.Fragment>
          );
        })}

      {staticPos?.rippleProgress !== undefined && (
        <div
          style={{
            position: 'absolute',
            left: staticPos.x - 24,
            top: staticPos.y - 24,
            width: 48,
            height: 48,
            borderRadius: '50%',
            border: '2px solid rgba(37, 99, 235, 0.36)',
            backgroundColor: 'rgba(37, 99, 235, 0.08)',
          }}
        />
      )}

      <div
        style={{
          position: 'absolute',
          left: state.x,
          top: state.y,
          transformOrigin: '2px 2px',
          transform: `scale(${compensatedScale.toFixed(4)}) rotate(${state.tiltDeg.toFixed(2)}deg)`,
          filter: 'drop-shadow(0 3px 6px rgba(15, 23, 42, 0.28))',
        }}
      >
        <svg width={26} height={32} viewBox="0 0 26 32" fill="none">
          <path
            d="M2.2 2.2L2.2 24.4L7.8 19.1L11.8 28.2L15.6 26.5L11.6 17.5L19.6 17.5L2.2 2.2Z"
            fill="#0F172A"
            stroke="#FFFFFF"
            strokeWidth={2.1}
            strokeLinejoin="round"
          />
        </svg>
      </div>
    </div>
  );
};
