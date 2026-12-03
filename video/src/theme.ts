import {interpolate, InterpolateOptions} from 'remotion';

export type VideoOrientation = 'landscape' | 'vertical';

export const STAGE_WIDTH = 1920;
export const STAGE_HEIGHT = 1080;

export const FONT_SANS =
  '-apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Inter", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", system-ui, sans-serif';

export const FONT_MONO =
  '"SF Mono", "JetBrains Mono", "Menlo", "Cascadia Code", "Consolas", ui-monospace, monospace';

export const DESKTOP_THEME = {
  // Light Studio Wallpaper Palette (Screen Studio / Sequoia light aesthetic)
  wallpaperBase: '#EEF1F6',
  wallpaperWarm: '#F4F1EA',
  wallpaperBlueGlow: 'rgba(147, 184, 248, 0.34)',
  wallpaperPeachGlow: 'rgba(246, 214, 198, 0.30)',
  wallpaperMintGlow: 'rgba(167, 226, 204, 0.22)',

  // Window & Chrome Surfaces
  windowBg: 'rgba(255, 255, 255, 0.96)',
  windowBgTranslucent: 'rgba(255, 255, 255, 0.88)',
  titlebarActive: 'rgba(248, 250, 252, 0.90)',
  titlebarInactive: 'rgba(241, 245, 249, 0.86)',
  sidebarBg: '#F6F8FB',
  editorGutterBg: '#F8FAFC',
  terminalBg: '#FAFBFE',
  terminalHeaderBg: '#F1F5F9',
  codeBlockBg: '#F4F6FA',

  // Typography Inks (Realistic macOS UI contrast)
  inkPrimary: '#0F172A',
  inkSecondary: '#334155',
  inkMuted: '#64748B',
  inkSubtle: '#94A3B8',

  // Hairlines & Borders
  borderSubtle: 'rgba(15, 23, 42, 0.07)',
  borderStrong: 'rgba(15, 23, 42, 0.12)',

  // macOS Traffic Lights
  trafficRed: '#FF5F57',
  trafficYellow: '#FEBC2E',
  trafficGreen: '#28C840',
  trafficMuted: 'rgba(15, 23, 42, 0.14)',

  // Semantic Functional Accents
  blue: '#2563EB',
  blueSoft: 'rgba(37, 99, 235, 0.09)',
  blueBorder: 'rgba(37, 99, 235, 0.22)',

  green: '#16A34A',
  greenVivid: '#22C55E',
  greenSoft: 'rgba(22, 163, 74, 0.10)',
  greenBorder: 'rgba(22, 163, 74, 0.25)',

  amber: '#D97706',
  amberSoft: 'rgba(217, 119, 6, 0.10)',

  purple: '#7C3AED',
  purpleSoft: 'rgba(124, 58, 237, 0.09)',
} as const;

export const MAC_SHADOWS = {
  windowActive: [
    'inset 0 1px 0 0 rgba(255, 255, 255, 0.85)',
    '0 0 0 1px rgba(15, 23, 42, 0.08)',
    '0 8px 20px -6px rgba(15, 23, 42, 0.09)',
    '0 28px 68px -14px rgba(15, 23, 42, 0.18)',
    '0 56px 116px -28px rgba(15, 23, 42, 0.12)',
  ].join(', '),

  windowInactive: [
    'inset 0 1px 0 0 rgba(255, 255, 255, 0.75)',
    '0 0 0 1px rgba(15, 23, 42, 0.065)',
    '0 4px 12px -3px rgba(15, 23, 42, 0.05)',
    '0 16px 38px -10px rgba(15, 23, 42, 0.10)',
  ].join(', '),

  dock: [
    'inset 0 1px 0 0 rgba(255, 255, 255, 0.82)',
    '0 0 0 1px rgba(15, 23, 42, 0.08)',
    '0 10px 28px -6px rgba(15, 23, 42, 0.14)',
  ].join(', '),

  notification: [
    'inset 0 1px 0 0 rgba(255, 255, 255, 0.90)',
    '0 0 0 1px rgba(15, 23, 42, 0.09)',
    '0 12px 32px -6px rgba(15, 23, 42, 0.16)',
  ].join(', '),

  captionPill: [
    'inset 0 1px 0 0 rgba(255, 255, 255, 0.14)',
    '0 0 0 1px rgba(15, 23, 42, 0.24)',
    '0 8px 24px -4px rgba(15, 23, 42, 0.22)',
  ].join(', '),
} as const;

const EPS = 1e-4;

/**
 * Hardened wrapper around Remotion's interpolate():
 * 1. Guards against NaN / empty / mismatched array lengths.
 * 2. Enforces strictly monotonically increasing inputRange.
 * 3. Clamps both ends by default.
 */
export function safeInterpolate(
  input: number,
  rawInputRange: readonly number[],
  outputRange: readonly number[],
  options?: InterpolateOptions
): number {
  const len = Math.min(rawInputRange.length, outputRange.length);
  if (len === 0 || !Number.isFinite(input)) {
    return 0;
  }
  if (len === 1) {
    return outputRange[0] ?? 0;
  }

  const sanitized: number[] = [rawInputRange[0]];
  for (let i = 1; i < len; i++) {
    const prev = sanitized[i - 1];
    const curr = rawInputRange[i];
    sanitized.push(curr <= prev ? prev + EPS : curr);
  }

  return interpolate(input, sanitized, outputRange.slice(0, len), {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    ...options,
  });
}

/**
 * Safe fade-in -> hold -> fade-out envelope with guaranteed monotonic inputRange.
 */
export function safeEnvelope(
  frame: number,
  startFrame: number,
  inFrames: number,
  outFrames: number,
  endFrame: number
): number {
  if (!Number.isFinite(frame)) {
    return 0;
  }
  const total = Math.max(endFrame - startFrame, EPS * 4);
  const reqIn = Math.max(inFrames, EPS);
  const reqOut = Math.max(outFrames, EPS);
  const sum = reqIn + reqOut;
  const scale = sum >= total - EPS ? (total - EPS * 2) / sum : 1;

  const t0 = startFrame;
  const t1 = startFrame + reqIn * scale;
  const t2 = Math.max(t1 + EPS, endFrame - reqOut * scale);
  const t3 = Math.max(t2 + EPS, endFrame);

  return interpolate(frame, [t0, t1, t2, t3], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
}
