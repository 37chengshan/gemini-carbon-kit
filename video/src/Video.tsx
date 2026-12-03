import React from 'react';
import {AbsoluteFill, Sequence, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {ConceptScene} from './scenes/ConceptScene';
import {DemoScene} from './scenes/DemoScene';
import {Subtitles} from './components/Subtitles';
import {AmbientBackdrop} from './components/AmbientBackdrop';
import {FONT_MONO, FONT_SANS, LIGHT_PALETTE, SHADOWS, VideoOrientation} from './theme';

export type {VideoOrientation};

export type GeminiCarbonVideoProps = {
  orientation?: VideoOrientation;
};

export const GeminiCarbonVideo: React.FC<GeminiCarbonVideoProps> = ({
  orientation = 'landscape',
}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const isVertical = orientation === 'vertical';

  const progress = interpolate(frame, [0, durationInFrames - 1], [0, 100], {
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill
      style={{
        fontFamily: FONT_SANS,
        color: LIGHT_PALETTE.inkPrimary,
        overflow: 'hidden',
      }}
    >
      {/* Continuous Cross-Scene Light Backdrop */}
      <AmbientBackdrop isVertical={isVertical} />

      {/* Minimal Floating Glass Brand Pill (Top-Left) */}
      <div
        style={{
          position: 'absolute',
          top: isVertical ? 62 : 34,
          left: isVertical ? 68 : 104,
          zIndex: 20,
          display: 'inline-flex',
          alignItems: 'center',
          gap: 12,
          padding: isVertical ? '10px 24px' : '8px 20px',
          borderRadius: 999,
          backgroundColor: 'rgba(255, 255, 255, 0.84)',
          boxShadow: SHADOWS.pill,
        }}
      >
        <span
          style={{
            width: 11,
            height: 11,
            borderRadius: '50%',
            background: 'linear-gradient(135deg, #4285F4, #34A853)',
          }}
        />
        <span
          style={{
            fontFamily: FONT_MONO,
            fontSize: isVertical ? 28 : 24,
            fontWeight: 700,
            color: LIGHT_PALETTE.inkPrimary,
          }}
        >
          gemini-carbon-kit
        </span>
      </div>

      {/* Act I: 0s - 16s (480 frames, 4 rapid 4s beats) */}
      <Sequence from={0} durationInFrames={480}>
        <ConceptScene orientation={orientation} />
      </Sequence>

      {/* Act II: 16s - 48s (960 frames, 9 rapid 2-4s beats) */}
      <Sequence from={480} durationInFrames={960}>
        <DemoScene orientation={orientation} />
      </Sequence>

      {/* Frosted Light Subtitles (40px on 16:9, 48px on 9:16) */}
      <Subtitles orientation={orientation} />

      {/* Sleek Google Blue -> Green -> Purple Bottom Progress Ribbon */}
      <div
        style={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          height: 8,
          width: `${progress}%`,
          background: 'linear-gradient(90deg, #4285F4 0%, #34A853 52%, #8B5CF6 100%)',
          zIndex: 30,
        }}
      />
    </AbsoluteFill>
  );
};
