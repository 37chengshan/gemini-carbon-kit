import React from 'react';
import {AbsoluteFill, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {
  DESKTOP_THEME,
  FONT_MONO,
  FONT_SANS,
  MAC_SHADOWS,
  VideoOrientation,
  safeInterpolate,
} from '../theme';

export const OutroOverlay: React.FC<{
  orientation: VideoOrientation;
  startFrame: number;
}> = ({orientation, startFrame}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const isVertical = orientation === 'vertical';

  if (frame < startFrame) {
    return null;
  }

  const localFrame = frame - startFrame;
  const veilAlpha = safeInterpolate(localFrame, [0, 18], [0, 1]);
  const cardSpring = spring({
    frame: localFrame,
    fps,
    config: {mass: 0.95, stiffness: 150, damping: 22},
  });

  const translateY = safeInterpolate(cardSpring, [0, 1], [14, 0]);
  const scale = safeInterpolate(cardSpring, [0, 1], [0.97, 1]);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: `rgba(242, 245, 250, ${(0.88 * veilAlpha).toFixed(3)})`,
        backdropFilter: `blur(${(18 * veilAlpha).toFixed(1)}px) saturate(160%)`,
        WebkitBackdropFilter: `blur(${(18 * veilAlpha).toFixed(1)}px) saturate(160%)`,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 95,
        opacity: veilAlpha,
        fontFamily: FONT_SANS,
      }}
    >
      <div
        style={{
          transform: `translate3d(0, ${translateY}px, 0) scale(${scale})`,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          gap: isVertical ? 18 : 14,
          padding: isVertical ? '36px 44px' : '32px 48px',
          borderRadius: 20,
          backgroundColor: 'rgba(255, 255, 255, 0.92)',
          boxShadow: MAC_SHADOWS.windowActive,
          textAlign: 'center',
        }}
      >
        {/* Minimal App Mark */}
        <div
          style={{
            width: isVertical ? 52 : 44,
            height: isVertical ? 52 : 44,
            borderRadius: 12,
            background: 'linear-gradient(135deg, #EFF6FF 0%, #DBEAFE 100%)',
            boxShadow: 'inset 0 1px 0 #FFF, 0 0 0 1px rgba(37, 99, 235, 0.16)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <svg width={24} height={24} viewBox="0 0 24 24">
            <path
              d="M12 2.5C12.7 8.1 15.9 11.3 21.5 12C15.9 12.7 12.7 15.9 12 21.5C11.3 15.9 8.1 12.7 2.5 12C8.1 11.3 11.3 8.1 12 2.5Z"
              fill="#2563EB"
            />
          </svg>
        </div>

        {/* Clean Repository Name */}
        <div
          style={{
            fontFamily: FONT_MONO,
            fontSize: isVertical ? 34 : 30,
            fontWeight: 700,
            color: DESKTOP_THEME.inkPrimary,
            letterSpacing: '-0.02em',
          }}
        >
          gemini-carbon-kit
        </div>

        {/* Clean GitHub URL Pill */}
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 9,
            padding: isVertical ? '9px 18px' : '7px 16px',
            borderRadius: 10,
            backgroundColor: '#F1F5F9',
            border: `1px solid ${DESKTOP_THEME.borderStrong}`,
            fontFamily: FONT_MONO,
            fontSize: isVertical ? 19 : 16.5,
            fontWeight: 550,
            color: DESKTOP_THEME.inkSecondary,
          }}
        >
          <svg width={16} height={16} viewBox="0 0 24 24" fill={DESKTOP_THEME.inkPrimary}>
            <path d="M12 .5C5.65.5.5 5.65.5 12c0 5.09 3.29 9.4 7.86 10.93.58.1.79-.25.79-.56v-2.02c-3.2.7-3.87-1.39-3.87-1.39-.52-1.33-1.28-1.68-1.28-1.68-1.05-.72.08-.7.08-.7 1.16.08 1.77 1.19 1.77 1.19 1.03 1.76 2.7 1.25 3.36.96.1-.75.4-1.25.73-1.54-2.55-.29-5.24-1.28-5.24-5.68 0-1.26.45-2.28 1.18-3.09-.12-.29-.51-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11.02 11.02 0 0 1 5.78 0c2.2-1.49 3.16-1.18 3.16-1.18.63 1.59.24 2.76.12 3.05.74.81 1.18 1.83 1.18 3.09 0 4.41-2.69 5.38-5.26 5.67.42.36.78 1.06.78 2.14v3.17c0 .31.21.67.8.56A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5Z" />
          </svg>
          <span>github.com/37chengshan/gemini-carbon-kit</span>
        </div>

        <div
          style={{
            fontSize: isVertical ? 14.5 : 13,
            color: DESKTOP_THEME.inkMuted,
            fontWeight: 450,
          }}
        >
          MIT License · Python 3.10+ · Zero External Dependencies
        </div>
      </div>
    </AbsoluteFill>
  );
};
