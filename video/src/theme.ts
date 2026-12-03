export type VideoOrientation = 'landscape' | 'vertical';

export const FONT_SANS =
  '"SF Pro Display", "Inter", "PingFang SC", "HarmonyOS Sans SC", "Microsoft YaHei", "Segoe UI", system-ui, sans-serif';

export const FONT_MONO =
  '"SF Mono", "JetBrains Mono", "Cascadia Code", Consolas, ui-monospace, monospace';

export const LIGHT_PALETTE = {
  // Base canvases (Apple / Linear / Vercel light surfaces)
  canvasCool: '#F7F8FB',
  canvasWarm: '#FAF9F6',
  canvasNeutral: '#F4F5F8',

  // Card surfaces
  surfaceWhite: '#FFFFFF',
  surfaceFrosted: 'rgba(255, 255, 255, 0.88)',
  surfaceSunken: '#F2F5FA',
  surfaceCode: '#F8FAFD',

  // Typography inks (never harsh #000000)
  inkPrimary: '#0F172A',
  inkSecondary: '#475569',
  inkMuted: '#64748B',
  inkSubtle: '#94A3B8',

  // Hairlines
  hairline: 'rgba(15, 23, 42, 0.07)',
  hairlineStrong: 'rgba(15, 23, 42, 0.12)',

  // Soft Google Blue
  blue: '#2563EB',
  blueVivid: '#4285F4',
  blueInk: '#1967D2',
  blueTint: 'rgba(66, 133, 244, 0.09)',
  blueSoft: '#EFF6FF',
  blueRing: 'rgba(66, 133, 244, 0.24)',

  // Soft Google Green
  green: '#16A34A',
  greenVivid: '#34A853',
  greenInk: '#15803D',
  greenTint: 'rgba(52, 168, 83, 0.10)',
  greenSoft: '#ECFDF5',
  greenRing: 'rgba(52, 168, 83, 0.26)',

  // Soft Google / AI Purple
  purple: '#7C3AED',
  purpleVivid: '#8B5CF6',
  purpleInk: '#6D28D9',
  purpleTint: 'rgba(139, 92, 246, 0.09)',
  purpleSoft: '#F5F3FF',
  purpleRing: 'rgba(139, 92, 246, 0.24)',

  // Warm coral for "before / pain point" card face
  coralInk: '#DC2626',
  coralTint: 'rgba(239, 68, 68, 0.08)',
  coralSoft: '#FEF2F2',
  coralRing: 'rgba(239, 68, 68, 0.22)',
} as const;

export const SHADOWS = {
  // Shadow-as-Border 4-layer optical stacks
  sm: [
    'inset 0 1px 0 0 rgba(255, 255, 255, 0.95)',
    '0 0 0 1px rgba(15, 23, 42, 0.06)',
    '0 3px 8px -2px rgba(15, 23, 42, 0.04)',
    '0 12px 26px -6px rgba(15, 23, 42, 0.06)',
  ].join(', '),

  md: [
    'inset 0 1.5px 0 0 #FFFFFF',
    '0 0 0 1px rgba(15, 23, 42, 0.07)',
    '0 6px 14px -3px rgba(15, 23, 42, 0.05)',
    '0 22px 48px -12px rgba(15, 23, 42, 0.08)',
    '0 44px 88px -22px rgba(15, 23, 42, 0.05)',
  ].join(', '),

  hero: [
    'inset 0 2px 0 0 #FFFFFF',
    '0 0 0 1px rgba(15, 23, 42, 0.08)',
    '0 10px 22px -4px rgba(15, 23, 42, 0.06)',
    '0 34px 72px -14px rgba(15, 23, 42, 0.11)',
    '0 68px 128px -26px rgba(15, 23, 42, 0.07)',
  ].join(', '),

  pill: [
    'inset 0 1px 0 0 rgba(255, 255, 255, 0.9)',
    '0 0 0 1px rgba(15, 23, 42, 0.06)',
    '0 4px 12px -2px rgba(15, 23, 42, 0.05)',
  ].join(', '),
} as const;

export interface LayoutMetrics {
  isVertical: boolean;
  // Strictly enforces: 16:9 title >= 88px & body >= 40px; 9:16 body >= 48px
  heroTitleSize: number;
  sceneTitleSize: number;
  cardTitleSize: number;
  bodySize: number;
  codeSize: number;
  badgeSize: number;
  subtitleZhSize: number;
  subtitleEnSize: number;
  padTop: number;
  padBottom: number;
  padX: number;
  cardRadius: number;
}

export const getLayoutMetrics = (orientation: VideoOrientation): LayoutMetrics => {
  const isVertical = orientation === 'vertical';
  if (isVertical) {
    return {
      isVertical: true,
      heroTitleSize: 92,
      sceneTitleSize: 88,
      cardTitleSize: 58,
      bodySize: 48,
      codeSize: 48,
      badgeSize: 34,
      subtitleZhSize: 48,
      subtitleEnSize: 30,
      padTop: 148,
      padBottom: 320,
      padX: 68,
      cardRadius: 34,
    };
  }
  return {
    isVertical: false,
    heroTitleSize: 94,
    sceneTitleSize: 88,
    cardTitleSize: 52,
    bodySize: 42,
    codeSize: 40,
    badgeSize: 30,
    subtitleZhSize: 40,
    subtitleEnSize: 26,
    padTop: 104,
    padBottom: 176,
    padX: 104,
    cardRadius: 30,
  };
};
