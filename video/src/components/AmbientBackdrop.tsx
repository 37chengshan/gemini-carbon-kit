import React from 'react';
import {AbsoluteFill, interpolate, interpolateColors, useCurrentFrame, useVideoConfig} from 'remotion';
import {LIGHT_PALETTE} from '../theme';

export const AmbientBackdrop: React.FC<{isVertical: boolean}> = ({isVertical}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();

  // Subtle canvas warmth shift across acts (cool alabaster -> warm ivory -> crisp alabaster)
  const bgBase = interpolateColors(
    frame,
    [0, 480, 960, durationInFrames - 1],
    [
      LIGHT_PALETTE.canvasWarm,
      LIGHT_PALETTE.canvasCool,
      '#F6F9F8',
      LIGHT_PALETTE.canvasWarm,
    ]
  );

  // Continuous slow drift of soft Google Blue / Green / Purple ambient light
  const blueX = interpolate(frame, [0, durationInFrames], [18, 34]);
  const blueY = interpolate(frame, [0, durationInFrames], [16, 28]);
  const greenX = interpolate(frame, [0, durationInFrames], [82, 68]);
  const greenY = interpolate(frame, [0, durationInFrames], [76, 62]);
  const purpleX = interpolate(frame, [0, durationInFrames], [76, 52]);
  const purpleY = interpolate(frame, [0, durationInFrames], [20, 36]);

  // Continuous slow grid translation to eliminate static PPT feel
  const gridShiftX = (frame * 0.22) % 64;
  const gridShiftY = (frame * 0.16) % 64;

  return (
    <AbsoluteFill style={{backgroundColor: bgBase, overflow: 'hidden', pointerEvents: 'none'}}>
      {/* Multi-stop non-linear radial glows (zero GPU blur banding) */}
      <AbsoluteFill
        style={{
          inset: '-15%',
          backgroundImage: [
            `radial-gradient(ellipse 52% 46% at ${blueX}% ${blueY}%, rgba(66, 133, 244, 0.12) 0%, rgba(66, 133, 244, 0.05) 42%, rgba(66, 133, 244, 0.012) 70%, rgba(66, 133, 244, 0) 100%)`,
            `radial-gradient(ellipse 50% 44% at ${greenX}% ${greenY}%, rgba(52, 168, 83, 0.10) 0%, rgba(52, 168, 83, 0.045) 42%, rgba(52, 168, 83, 0.01) 70%, rgba(52, 168, 83, 0) 100%)`,
            `radial-gradient(ellipse 46% 42% at ${purpleX}% ${purpleY}%, rgba(139, 92, 246, 0.095) 0%, rgba(139, 92, 246, 0.04) 44%, rgba(139, 92, 246, 0) 100%)`,
          ].join(', '),
        }}
      />

      {/* Masked architectural hairline grid */}
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(to right, rgba(15, 23, 42, 0.036) 1px, transparent 1px), linear-gradient(to bottom, rgba(15, 23, 42, 0.036) 1px, transparent 1px)',
          backgroundSize: isVertical ? '56px 56px' : '64px 64px',
          backgroundPosition: `${gridShiftX}px ${gridShiftY}px`,
          WebkitMaskImage:
            'radial-gradient(ellipse 78% 72% at 50% 46%, rgba(0,0,0,0.9) 35%, rgba(0,0,0,0.2) 78%, transparent 100%)',
          maskImage:
            'radial-gradient(ellipse 78% 72% at 50% 46%, rgba(0,0,0,0.9) 35%, rgba(0,0,0,0.2) 78%, transparent 100%)',
        }}
      />

      {/* Subtle top-down studio key light */}
      <AbsoluteFill
        style={{
          background:
            'linear-gradient(180deg, rgba(255, 255, 255, 0.65) 0%, rgba(255, 255, 255, 0) 32%)',
        }}
      />
    </AbsoluteFill>
  );
};
